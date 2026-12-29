"""Measure the envelope of a reviewed pavement inscription in a pair of airborne passes.

Inputs are local projections in metres. Shape and meaning are a manual review,
not automatic recognition. The original fit, flags and collision are read-only.
"""

import argparse
import hashlib
import json
import re
import tomllib
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
import shapely as sh
from scipy import ndimage
from scipy.optimize import least_squares

from . import project, road, survey, width


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def outline(glyph, pose=None):
    """Buffer authored strokes on the survey plane, preserving internal holes."""
    u, v, h, w, shear, thickness = glyph["pose"] if pose is None else pose
    _check(
        np.isfinite([u, v, h, w, shear, thickness]).all()
        and 0 < thickness < min(h, w)
        and 0.5 < w < 2
        and 1 < h < 3
        and abs(shear) < 0.5,
        "Invalid lettering envelope",
    )
    parts = []
    for stroke in glyph["strokes"]:
        xy = np.asarray(stroke, float)
        _check(
            xy.ndim == 2
            and xy.shape[1] == 2
            and len(xy) >= 2
            and ((xy >= 0) & (xy <= 100)).all()
            and (np.linalg.norm(np.diff(xy, axis=0), axis=1) > 0).all(),
            "Invalid authored stroke",
        )
        x, y = xy.T * 0.01 - 0.5
        path = np.column_stack((u - h * y, v - w * x + shear * y))
        parts.append(
            sh.buffer(
                sh.LineString(path),
                thickness * 0.5,
                cap_style="flat",
                join_style="mitre",
                mitre_limit=1.5,
            )
        )
    result = sh.union_all(parts)
    _check(result.is_valid and result.area > 0, "Empty or invalid inscription")
    return result


def read(path):
    """Read a route register. The order on the road is far to near."""
    cfg = tomllib.loads(path.read_text(encoding="utf8"))
    glyphs = cfg["glyph"]
    _check(
        cfg["schema"] == 1
        and cfg["confidence"] == "estimated"
        and cfg["surface"] == "plaza"
        and len(set(cfg["passes"])) == len(cfg["passes"]) == 2
        and re.fullmatch(r"08[A-Z]{2}[0-9]{4}", cfg["sheet"])
        and re.fullmatch("[a-z0-9-]+", cfg["id"])
        and bool(cfg["source"])
        and 0 < len(glyphs) <= 24
        and "".join(g["character"] for g in glyphs) == cfg["label"],
        "Invalid inscription register",
    )
    v0, v1 = cfg["across_m"]
    prior = float("inf")
    for g in glyphs:
        a, b = g["window"]
        _check(
            -100 < a < b <= prior and -5 < v0 < v1 < 5 and len(g["character"]) == 1,
            "Overlapping or reversed inscription",
        )
        window = sh.box(a, v0, b, v1)
        for pose in ("seed", "pose"):
            _check(
                window.contains_properly(outline(g, g[pose])),
                "Inscription outside review",
            )
        prior = a
    return cfg


def _projection(folder, cfg):
    with np.load(folder / "road.npz") as f:
        g = {
            k: f[k]
            for k in ("s", "arc", "xy", "z", "crown", "bank", "flags", "single_lane")
        }
    a, b = cfg["single_lane_m"]
    s = cfg["station_m"]
    i = np.flatnonzero(g["s"] == s)
    _check(
        folder.name == cfg["stage"]
        and width.frame_id(g) == cfg["frame"]
        and len(i) == 1
        and [a, b] in g["single_lane"].tolist()
        and a < s + cfg["glyph"][-1]["window"][0]
        and s + cfg["glyph"][0]["window"][1] < b,
        "Stale inscription survey or plaza extent",
    )
    return g, g["xy"][i[0]], np.vstack([x[i[0]] for x in road.frame(g["xy"])])


def _files(folder, cfg):
    tile = cfg["sheet"]
    paths = []
    for kind in ("Ground", "Ortho"):
        archive = (
            folder.parents[1]
            / "raw"
            / "2019"
            / "LP"
            / kind
            / tile[:2]
            / tile[2:4]
            / tile[4:6]
            / (tile + ".zip")
        )
        _check(
            project.sha(archive) == cfg[kind.lower() + "_sha256"],
            "Different inscription survey",
        )
        paths.append(archive)
    return paths


def _samples(file, region, guide):
    batches = []
    a, b, c, d = region.bounds
    with (
        zipfile.ZipFile(file) as z,
        z.open(file.stem + ".las") as stream,
        laspy.open(stream) as las,
    ):
        for r in las.chunk_iterator(350000):
            sel = (
                (r.x >= a)
                & (r.x <= c)
                & (r.y >= b)
                & (r.y <= d)
                & (r.classification == 2)
            )
            if sel.any():
                batches.append(
                    np.column_stack(
                        [
                            k[sel]
                            for k in (r.x, r.y, r.z, r.intensity, r.point_source_id)
                        ]
                    )
                )
    _check(batches, "No classified ground on inscription")
    p = np.vstack(batches)
    k, ds, x = road.project(guide["xy"], p)
    z = guide["z"]
    slope = np.gradient(z, guide["arc"])
    dz = p[:, 2] - (
        z[k] + slope[k] * ds + guide["bank"][k] * x + guide["crown"][k] * x**2
    )
    return p[(abs(ds) < 0.37) & (abs(dz) < 0.13)]


def _response(glyph):
    """A blurred silhouette is a fitting weight, not an estimate of laser accuracy."""
    h, w, _, stroke = glyph["seed"][2:]
    m = outline(glyph, [0, 0, h, w, 0, stroke])
    v, u = np.meshgrid(np.arange(-125, 126) * 0.01, np.arange(-200, 201) * 0.01)
    values = sh.contains_xy(m, u, v).astype(float)
    blurred = ndimage.gaussian_filter(values, 9.5)

    def sample(t, x, y):
        du = x - t[0]
        coords = np.array(
            [
                200 + du * (100 * h / t[2]),
                125 + (y - t[1] + t[4] * du / t[2]) * (100 * w / t[3]),
            ]
        )
        return ndimage.map_coordinates(blurred, coords, order=1, mode="constant")

    return sample


def _fit(seed, sample, points):
    x, y, signal = points
    prior = np.asarray(seed[:5])
    span = np.array([0.24, 0.21, 0.28, 0.21, 0.19])

    def error(t):
        raw = sample(t, x, y)
        amplitude = min(2, (raw @ signal) / (raw @ raw + 1e-9))
        return np.r_[
            raw * amplitude - signal, (t - prior) / [0.4, 0.24, 0.5, 0.38, 0.25]
        ]

    fit = least_squares(error, prior, bounds=(prior - span, prior + span))
    _check(fit.success and not fit.active_mask.any(), "Inscription fit hit a bound")
    return fit.x


def _compare(sample, t, points):
    x, y, signal = points

    def corr(y):
        raw = sample(t, x, y)
        _check(
            np.std(raw) > 1e-6 and np.std(signal) > 1e-6, "Missing inscription contrast"
        )
        return float(np.corrcoef(raw, signal)[0, 1])

    score = corr(y)
    displaced = max(corr(y + 0.36), corr(y - 0.36))
    _check(
        score > 0.7 and score - displaced > 0.25,
        "Insufficient support on the other pass",
    )
    return [round(score, 4), round(displaced, 4)]


def measure(glyph, passes, across, points):
    """Fit separately on each flightline, score each result on the opposite one."""
    sample = _response(glyph)
    a, b = glyph["window"]
    u, v, intensity, flight = points.T
    inside = (u > a) & (u < b) & (v > across[0]) & (v < across[1])
    _check(set(flight[inside]) == set(passes), "Missing or unreviewed flightline")
    data = []
    fits = []
    for code in passes:
        use = inside & (flight == code)
        signal = np.clip((intensity[use] - 6500) / 13800, 0, 1.0)
        _check(
            len(signal) >= 80 and np.count_nonzero(signal > 0.45) >= 10,
            "Too few bright ground returns",
        )
        data.append((u[use], v[use], signal))
        fits.append(_fit(glyph["seed"], sample, data[-1]))
    _check(
        (np.abs(fits[0] - fits[1]) < [0.16, 0.08, 0.20, 0.11, 0.18]).all(),
        "Passes disagree",
    )
    _check(
        (
            np.abs(np.mean(fits, axis=0) - glyph["pose"][:5])
            < [0.04, 0.04, 0.05, 0.05, 0.06]
        ).all()
        and glyph["pose"][-1] == glyph["seed"][-1],
        "Unreviewed change of stroke position",
    )
    return {
        "character": glyph["character"],
        "count": [len(row[0]) for row in data],
        "fits": np.round(fits, 4).tolist(),
        "checks": [_compare(sample, t, data[1 - i]) for i, t in enumerate(fits)],
    }


def _photo(glyph, uv, tone):
    m = outline(glyph)
    u, v = uv.T
    middle = sh.contains_xy(m, u, v)
    outside = sh.contains_xy(m.buffer(0.55).difference(m.buffer(0.28)), u, v)
    _check(
        middle.sum() >= 6
        and outside.sum() >= 15
        and np.min(tone[middle | outside]) > 0,
        "Insufficient aerial coverage",
    )
    value = float(np.median(tone[middle]) - np.median(tone[outside]))
    _check(value >= 32, "Insufficient aerial contrast")
    return value


def _pixel_centres(path, at, basis, region):
    with zipfile.ZipFile(path) as z:
        a, d, b, e, x, y = map(float, z.read(path.stem + ".tfw").split())
    transform = np.array([[a, d], [b, e]])
    ij = (sh.get_coordinates(region) - [x, y]) @ np.linalg.inv(transform)
    lo = np.floor(ij.min(0)).astype(int)
    hi = np.ceil(ij.max(0)).astype(int)
    _check(0 < np.prod(hi - lo) < 250000, "Unexpected aerial scale")
    coords = np.mgrid[lo[0] : hi[0], lo[1] : hi[1]].reshape(2, -1).T @ transform + [
        x,
        y,
    ]
    coords = coords[sh.contains_xy(region, *coords.T)]
    uv = (coords - at) @ basis.T
    return uv, survey.orthophoto([path], coords).min(1)


def evaluate(folder, cfg):
    """Verify ground, flag count, elevation, imagery and both flight IDs."""
    guide, at, basis = _projection(folder, cfg)
    ground, ortho = _files(folder, cfg)
    near = cfg["glyph"][-1]["window"][0]
    far = cfg["glyph"][0]["window"][1]
    l, h = cfg["across_m"]
    window = sh.box(near - 0.6, l - 0.65, far + 0.6, h + 0.65)
    region = sh.transform(window, lambda xy: xy @ basis + at)
    _check(
        list(survey.tiles(region)) == [cfg["sheet"]],
        "Notice spans an unregistered sheet",
    )
    rows = _samples(ground, region, guide)
    uv = (rows[:, :2] - at) @ basis.T
    samples = np.c_[uv, rows[:, 3:]][sh.contains_xy(window, *uv.T)]
    centres, tone = _pixel_centres(ortho, at, basis, region)
    offset = guide["s"] - cfg["station_m"]
    mask = (offset >= near) & (offset <= far)
    audit = {
        "frame": cfg["frame"],
        "station_m": cfg["station_m"],
        "origin": at.tolist(),
        "axes": basis.tolist(),
        "flags": hashlib.sha256(guide["flags"].tobytes()).hexdigest(),
        "rows": int(mask.sum()),
        "flagged": int(guide["flags"][mask].sum()),
        "measurements": [
            {
                **measure(g, cfg["passes"], cfg["across_m"], samples),
                "tone_delta": _photo(g, centres, tone),
            }
            for g in cfg["glyph"]
        ],
    }
    return audit, samples, centres, tone


def _review(cfg, audit, samples, centres, tone):
    """A local display of evidence and the independent drawing, in guide metres."""
    return {
        "schema": 1,
        "id": cfg["id"],
        "passes": cfg["passes"],
        "label": cfg["label"],
        "meaning": cfg["meaning"],
        "confidence": cfg["confidence"],
        "source": cfg["source"],
        "evidence": audit,
        "outlines": [sh.geometry.mapping(outline(g)) for g in cfg["glyph"]],
        "windows": [g["window"] for g in cfg["glyph"]],
        "hits": np.round(samples, 4).tolist(),
        "photo": np.round(np.c_[centres, tone], 4).tolist(),
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage")
    cli.add_argument("--site", action="store_true")
    args = cli.parse_args(argv)
    _check(re.fullmatch("[a-z0-9_-]+", args.stage), "Invalid route name")
    folder = Path("data/processed") / args.stage
    cfg = read(Path("routes") / (args.stage + ".inscription.toml"))
    results = evaluate(folder, cfg)
    if args.site:
        out = Path("site/generated/projects") / args.stage / "inscription"
        out.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out) as t:
            file = Path(t) / "index.json"
            survey.write_json(file, _review(cfg, *results))
            file.replace(out / file.name)
    print(json.dumps(results[0], indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
