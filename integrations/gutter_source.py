"""Repeat the registered LP tests for extra lining. Local, read-only sources only."""

import json
import re
import tomllib
import zipfile
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

import laspy
import numpy as np
import shapely as sh

from integrations import gutter_evidence
from touge import drainage_review as dr
from touge import gutters, project, road, survey, width
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]


def settings(stage, mode):
    key = stage["id"]
    _require(
        re.fullmatch("[a-z0-9_-]+", key)
        and mode in ("section", "both")
        and stage["direction"] == "forwards"
        and stage["coordinates"]["origin"]["crs"] == "EPSG:6676",
        "Wrong gutter stage, direction, coordinates or mode",
    )
    file = ROOT / "routes" / (key + ".gutter-extension.toml")
    cfg = tomllib.loads(file.read_text(encoding="utf8"))
    entries = cfg["runs"]
    _require(
        cfg["schema"] == 1
        and set(entries) == {"section", "connector"}
        and entries["section"]["id"] != entries["connector"]["id"]
        and entries["connector"]["section"] == "junctions",
        "Unregistered extra lining",
    )
    return (
        cfg,
        project.sha(file),
        [entries["section"]] + ([entries["connector"]] if mode == "both" else []),
    )


def fingerprint(data):
    raw = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def _fit(folder, stage, cfg):
    src = folder / "scenery.geojson"
    _require(
        folder.name == stage["id"]
        and project.sha(src) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale extra gutter scenery",
    )
    origin = stage["coordinates"]["origin"]
    xy = np.array([origin["easting"], origin["northing"]])
    with np.load(folder / "mesh.npz") as mesh:
        _require(np.array_equal(mesh["origin"][:2], xy), "Moved survey origin")
    with np.load(folder / "road.npz") as d:
        fit = {
            k: d[k]
            for k in ("arc", "s", "xy", "z", "bank", "crown", "edges", "line", "flags")
        }
    fit["frame"] = width.frame_id(fit)
    _require(fit["frame"] == cfg["frame"], "Stale extra gutter frame")
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    features = {
        r["id"]: r["properties"] for r in json.loads(src.read_bytes())["features"]
    }
    return fit, features, xy


def _offset(d):
    """Pick the deepest supported trough in the training set. Ties favor the inner bin."""
    p = d[(d[:, 3] == 2) & (d[:, 5] == 0)]
    best = None
    for center in np.arange(3, 18) * 0.05:
        local = p.copy()
        local[:, 1] -= center
        dip = dr._dip(local, 3)
        if dip is None or dip < 0.04:
            continue
        floor = np.median(local[(local[:, 1] >= -0.1) & (local[:, 1] < 0.1), 2])
        if -0.30 < floor < -0.025 and (best is None or dip > best[1]):
            best = center, dip
    return None if best is None else best[0]


def _search(fit, source, k, limits):
    """Use arc-zero 1.5 m bins in an uncovered guide interval. No gap extrapolation."""
    a, b = np.interp(limits, fit["s"], fit["arc"])
    edges = np.arange(np.ceil(a / 1.5), np.floor(b / 1.5) + 1) * 1.5
    use = (fit["arc"] >= a) & (fit["arc"] <= b)
    xy = fit["xy"][use] + (2 * k - 1) * fit["normal"][use] * (
        fit["edges"][use, k, None] + 0.52
    )
    cloud = dr._near(source, xy)
    i, ds, lat = road.project(fit["xy"], cloud)
    s = fit["arc"][i] + ds
    u = (2 * k - 1) * lat - fit["edges"][i, k]
    dz = (
        cloud[:, 2]
        - fit["z"][i]
        - fit["grade"][i] * ds
        - fit["bank"][i] * lat
        - fit["crown"][i] * (lat * lat - np.maximum(u, 0) ** 2)
    )
    section = np.c_[s, u, dz, cloud[:, 3:5], road.holdout(cloud)]
    offsets = [_offset(section[(s >= x) & (s < y)]) for x, y in pairwise(edges)]
    breaks = [
        j
        for j in range(1, len(offsets))
        if offsets[j] is None
        or offsets[j - 1] is None
        or abs(offsets[j] - offsets[j - 1]) > 0.1500000001
    ]
    for group in np.split(np.arange(len(offsets)), breaks):
        if len(group) < 2:
            continue
        inside = (
            (fit["arc"] >= max(a + 1.5, edges[group[0]]))
            & (fit["arc"] < edges[group[-1] + 1])
            & (fit["arc"] <= b - 1.5)
        )
        if not inside.any():
            continue
        offset = np.full_like(fit["edges"], np.nan)
        offset[inside, k] = fit["edges"][inside, k] + np.interp(
            fit["arc"][inside], edges[group] + 0.75, [offsets[j] for j in group]
        )
        rows = gutters.measure(fit, cloud[:, :3], cloud[:, 3], offset)
        for _, run in gutters.runs(list(rows)):
            yield np.asarray([r[1] for r in run]).round(4)


def _trace(fit, features, folder, run):
    section = run["section"]
    _require(
        re.fullmatch("[a-z0-9_-]+", section) and run["side"] in ("left", "right"),
        "Invalid gutter source name or side",
    )
    if section != "junctions":
        src = folder.parent / section
        props = features[run["id"]]
        with np.load(src / "road.npz") as d:
            _require(
                props["category"] == "drainage_channel"
                and props.get("source_project") == section
                and props["source_frame"] == width.frame_id(d)
                and props["side"] == run["side"]
                and not props.get("override")
                and not props.get("skip"),
                "Edited or stale registered gutter",
            )
        return props, src / "cloud.npz"
    src = folder / "junctions/cloud.npz"
    lo, hi = run["extent_m"]
    for prop in features.values():
        if (
            prop.get("category") != "drainage_channel"
            or prop.get("side") != run["side"]
        ):
            continue
        stations = np.asarray(prop.get("samples", []), float)
        _require(
            stations.ndim == 2
            and len(stations) > 1
            and (stations[-1, 0] + 0.025 < lo or stations[0, 0] - 0.025 > hi),
            "Connector overlaps an existing or edited trace",
        )
    matches = [
        s
        for s in _search(fit, src, int(run["side"] == "left"), run["search_guide_m"])
        if s[0, 0] <= lo and hi <= s[-1, 0]
    ]
    _require(
        len(matches) == 1
        and sha256(matches[0].astype("<f8").tobytes()).hexdigest()
        == run["samples_sha256"],
        "Connector search shifted or found a gap",
    )
    return {
        "frame": fit["frame"],
        "side": run["side"],
        "samples": matches[0].tolist(),
    }, src


def _flight(run, cloud):
    """Require exact XYZ, class and intensity before attaching the LAS strip ID."""
    tile = run["tile"]
    _require(re.fullmatch(r"08[A-Z]{2}[0-9]{4}", tile), "Invalid gutter tile")
    archive = (
        ROOT
        / survey.RAW
        / "2019/LP/Ground"
        / tile[:2]
        / tile[2:4]
        / tile[4:6]
        / (tile + ".zip")
    )
    _require(project.sha(archive) == run["archive_sha256"], "Changed local LP archive")
    lo = cloud[:, :2].min(0)
    hi = cloud[:, :2].max(0)
    strips = {}
    counts = {}
    with (
        zipfile.ZipFile(archive).open(tile + ".las") as stream,
        laspy.open(stream) as reader,
    ):
        for chunk in reader.chunk_iterator(300000):
            x, y = np.asarray(chunk.x), np.asarray(chunk.y)
            selected = np.flatnonzero(
                (x >= lo[0]) & (x <= hi[0]) & (y >= lo[1]) & (y <= hi[1])
            )
            if len(selected):
                for item in np.c_[
                    x[selected],
                    y[selected],
                    np.asarray(chunk.z)[selected],
                    chunk.classification[selected],
                    chunk.intensity[selected],
                    chunk.point_source_id[selected],
                ]:
                    key = tuple(item[:5])
                    _require(
                        strips.setdefault(key, int(item[5])) == item[5],
                        "Ambiguous LP strip",
                    )
                    counts[key] = counts.get(key, 0) + 1
    found = []
    for sample in cloud:
        key = tuple(sample)
        _require(counts.get(key, 0) > 0, "Unmatched extra gutter sample")
        counts[key] -= 1
        found.append(strips[key])
    return np.asarray(found)


def _support(run, p, ids, knots):
    """Repeat the profile on each individual flightline in the fixed footprint."""
    out = []
    _require(
        len(run["strips"]) >= 2 and np.array_equal(np.unique(ids), run["strips"]),
        "Unexpected acquisition strips",
    )
    for label in run["strips"]:
        ground = p[ids == label]
        half = dr._profile(ground)
        dip = dr._dip(ground, 3)
        bins = [
            dr._dip(
                ground[(ground[:, 0] >= knots[j]) & (ground[:, 0] < knots[j + 1])], 2
            )
            for j in run["bins"]
        ]
        _require(
            half is not None
            and 0.18 <= half[1] - half[0] <= 0.55
            and min([dip or 0, *[d or 0 for d in bins]]) >= 0.04,
            "Unconfirmed extra gutter in a flightline or individual bin",
        )
        out.append(
            {
                "strip": label,
                "ground": len(ground),
                "half_depth_m": list(map(float, half)),
                "dip_m": dip,
                "bins_m": bins,
            }
        )
    span = np.ptp([x["half_depth_m"] for x in out], axis=0)
    _require(max(span) <= 0.08, "Flightline gutter positions disagree")
    return out


def _observations(fit, props, origin, source, run, *, profiles=False):
    frame = dr._frame(fit, props)
    cloud = dr._near(source, frame["xy"])
    section = dr._section(fit, frame, cloud)
    _, centres, floor, record = gutter_evidence.measure(
        run, frame, props["samples"], section, origin
    )
    _require(
        record["trace_edge_review_samples"] == run["flags"],
        "Changed original shoulder warnings",
    )
    # Retain exact LP observation positions for a second, pointwise height test.
    i, ds, lat = road.project(fit["xy"], cloud)
    s = fit["arc"][i] + ds
    x = frame["sign"] * lat - np.interp(s, frame["s"], frame["distance"])
    a, b = frame["s"][[0, -1]]
    points = cloud[(s >= a - 0.25) & (s <= b + 0.25) & (abs(x) <= 1.3)]
    _require(
        len(points) == len(section) and np.array_equal(points[:, 3:5], section[:, 3:5]),
        "Unregistered gutter points",
    )
    knots = np.linspace(a - 0.25, b + 0.25, dr._geometry(section, a, b)["bins"] + 1)
    active = (
        (section[:, 3] == 2)
        & (section[:, 0] >= knots[run["bins"][0]])
        & (section[:, 0] < knots[run["bins"][-1] + 1])
    )
    support = _support(run, section[active], _flight(run, points[active]), knots)
    lo, hi = run["extent_m"]
    take = (
        active
        & (section[:, 5] == 1)
        & (section[:, 0] >= lo)
        & (section[:, 0] < hi)
        & (section[:, 1] >= -0.1)
        & (section[:, 1] < 0.1)
    )
    probe = points[take, :3].copy()
    probe[:, :2] = (probe[:, :2] - origin) * [1, -1]
    _require(len(probe) >= 8, "Sparse held floor observations")
    payload = {
        "record": record,
        "centre_xz": centres.tolist(),
        "floor_z": floor.tolist(),
        "held_xzy": probe[np.lexsort(probe.T)].tolist(),
        "support": support,
        "guide_m": np.interp([lo, hi], fit["arc"], fit["s"]).tolist(),
    }
    if profiles:
        return payload, (frame, section, points)
    return payload


def restore(payload, runs):
    """Only exact reviewed source records may be replayed without local LP archives."""
    masks = []
    for row, run in zip(payload, runs, strict=True):
        _require(
            fingerprint(row) == run["review_sha256"],
            "Unregistered extra gutter evidence",
        )
        record = row["record"].copy()
        masks.append(
            (
                sh.Polygon(record["outline_ir_xz"]),
                np.asarray(row["centre_xz"]),
                np.asarray(row["floor_z"]),
                record,
            )
        )
    return masks


def measure(folder, stage, cfg, runs):
    fit, features, origin = _fit(Path(folder), stage, cfg)
    rows = []
    for run in runs:
        props, source = _trace(fit, features, Path(folder), run)
        rows.append(_observations(fit, props, origin, source, run))
    restore(rows, runs)
    return rows
