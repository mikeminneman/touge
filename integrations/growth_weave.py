"""An irregular layer of low foliage for the preview. Retain V3 controls.

A second sampling direction (seeded within survey cells) breaks up banding
when the first anchors are seen against a steep bank. Only measured terrain
is eligible. The sampling is independent of the audit's fixed camera lattice.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_banks as banks
from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_mats as art
from integrations import growth_mix as mix
from integrations import growth_mow as mow
from integrations import growth_sites as sites
from integrations.growth_surface import HOME, open_surface
from touge import art_boundary
from touge.project import sha

OUT = HOME / "weave"
KIT = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"
V3 = "f04e30b06f731acd9ec544a73973981807a4aaf5be4a436b2ba80b411c72acbe"
START = HOME.parent / "growth-start/start.jsonl"
START_PIN = "58ea156436cee7873f590db72fd728aa57df676d15b6ea324094aae6c8e15246"
require = sites.require


def survey(path):
    grid, obs = sites.read_evidence()
    ids = np.flatnonzero(obs["ok"])
    en = grid.centres(ids)
    # Independent position per absolute metre. An added survey tile cannot
    # move any existing proposal. Sampling chooses a root, never a species.
    noise = banks.hills.noise
    en += np.c_[noise(en, 183), noise(en, 184)] * 0.94 - 0.47
    xy = (en - field.control.ORIGIN[:2]).round(5)
    line = field.control.path()
    d = cKDTree(line[:, 1:3]).query(xy)[0]
    xy = xy[(d < 30.1) & (d >= 3.7)]
    station = art_boundary.station(np.c_[xy, np.zeros(len(xy))], line)
    mapping = field.control.WEB / "timing.json"
    require(
        sha(mapping) == sites.TIMING and sha(field.gf.ZONES) == sites.brush_survey.MOE,
        "Wrong survey",
    )
    timed = np.interp(
        station.guide, *np.asarray(json.loads(mapping.read_bytes())["samples"]).T
    )
    left = station.left > 0
    ok = (station.distance < 30) & field.brush.guard(
        station.guide, timed, np.zeros(len(timed)), left, []
    )
    with open_surface(directory=OUT / "sampler") as query:
        ground = query(xy, full=True)
    ok &= (
        np.isfinite(ground).all(1)
        & (ground[:, 3] <= 2)
        & (np.linalg.norm(ground[:, 1:3], axis=1) < 1.428)
    )
    idx = np.flatnonzero(ok)
    absolute = xy[idx] + field.control.ORIGIN[:2]
    residual, obs = sites.observations(
        absolute, ground[idx, 0] + field.control.ORIGIN[2], grid, obs
    )
    names = sites.brush_survey.labels(json.loads(field.gf.ZONES.read_bytes()), absolute)
    habitat = field.palette.habitat_groups(names)
    keep = (abs(residual) < 0.3) & (obs[:, 0] >= 4)
    keep &= ~np.isin(habitat, ["managed", "unknown"]) | (obs[:, 1:3].max(1) >= 4)
    idx = idx[keep]
    print("Eligible before civil", len(idx), flush=True)
    civil = gl.load().query(xy[idx])
    np.savez_compressed(
        path,
        xy=xy[idx],
        terrain=ground[idx],
        guide=station.guide[idx],
        timed=timed[idx],
        left=left[idx],
        habitat=habitat[keep],
        obs=obs[keep],
        residual=residual[keep],
        hard_m=civil.hard_m,
        soft_m=civil.soft_m,
        pavement_m=civil.pavement_m,
        version=gl.VERSION,
    )
    print("Evidence", sha(path), flush=True)


def models():
    root = art.KIT
    manifest = root / "hashes.json"
    require(sha(manifest) == KIT, "Unknown mat geometry")
    for name, pin in json.loads(manifest.read_bytes()).items():
        require(sha(root / name) == pin, "Changed mat kit")
    return {
        name: np.unique(
            np.vstack(
                [
                    json.loads((root / name / f"grass-{i}.json").read_bytes())["pos"]
                    for i in range(3)
                ]
            ),
            axis=0,
        )
        * 0.01
        for name in art.PLANTS
    }


def shape(data, idx, step):
    """Choose ochre patches in the swale, mown edges and leafy bank interiors."""
    xy = data["xy"][idx]
    x, y = xy.T
    pick = banks.hills.noise(xy * 27, 192)
    patch = (
        0.48
        + 0.23 * np.sin(0.7 * x + 0.14 * y)
        + 0.17 * np.cos(0.37 * y - 0.42 * x)
        + 0.12 * np.sin(0.16 * y + 0.34 * x)
    )
    yaw = banks.hills.noise(xy * 91, 71) * np.pi * 2
    edge = data["pavement_m"][idx]
    hard = data["hard_m"][idx]
    soft = data["soft_m"][idx]
    timed = data["timed"][idx]
    grade = np.linalg.norm(data["terrain"][idx, 1:3], axis=1)
    # A request for cut grass or a hold governs all later attempts at this root.
    short = (soft < 0.83) | (hard < 0.64) | (edge < 1.19)
    swale = (
        (timed > 11241 + patch * 3)
        & (timed < 11278 + pick * 3)
        & data["left"][idx]
        & (edge > 1.0)
        & (edge < 6.1)
    )
    dry = (
        swale
        | ((edge < 3.6) & (patch > 0.79) & (pick > 0.22))
        | ((patch < 0.145) & (pick > 0.29))
    )
    textured = ((data["obs"][idx, 2] >= 3) & (patch + pick * 0.45 > 0.48)) | (
        (data["habitat"][idx] == "wood") & (pick > 0.14)
    )
    leaf = ~short & textured & ~dry & (step == 0)
    kind = np.where(dry, "Straw", np.where(leaf, "Leaf", "Skirt"))
    # The three TIN queries below, not this estimate, determine fit.
    width = 0.94 + 0.27 * pick + 0.22 * patch
    width = np.where(short, 0.55 + 0.24 * pick, width)
    width = np.minimum(width, np.maximum(0.13, hard - 0.085))
    width = np.where(step == 0, width, width * 0.61)
    vertical = np.where(
        leaf, 0.84 + 0.6 * pick, np.where(short, 0.67 + 0.21 * pick, 1.13 + 0.67 * pick)
    )
    if step:
        vertical *= 0.75
    # Keep enough room for a real footprint when the bank tilts towards
    # a protected strip. The final oriented top must still pass R1.
    width = np.where(
        short,
        np.minimum(width, 0.084 / np.maximum(0.10, grade / np.hypot(1.0, grade))),
        width,
    )
    return kind, width, vertical, yaw


def fit_mats(query, xyz, xy, w, scale, yaw, base, *, across=None):
    # Four support directions cover the maximum contact footprint. Reject
    # multi-valued ground, unsupported ends and over-buried patches.
    ring = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [0.0, -1.0]])
    r = w * 0.32
    samples = xy[:, None, :] + r[:, None, None] * ring
    heights = query(samples.reshape(-1, 2)).reshape(-1, 4)
    floor = base[:, 0]
    g = np.nan_to_num(heights - floor[:, None]) @ ring / (2 * r[:, None])
    rot = field.gf.tangent(g, yaw)
    transform = rot * np.c_[w, w if across is None else across, scale][:, None, :]
    shallow, deep = field.fit.contact(query, xy, floor, transform, xyz[xyz[:, 2] < 0])
    sink = np.maximum(0.0015, 0.008 - shallow)
    pivot = floor - sink
    ok = np.isfinite(heights).all(1) & (np.linalg.norm(g, axis=1) < 1.428)
    ok &= (
        (sink <= 0.067) & (deep + sink < 0.173) & (shallow + sink > 0.005) & (w > 0.095)
    )
    extents = np.empty((len(xy), 3))
    for a in range(0, len(xy), 1250):
        s = slice(a, a + 1250)
        points = xyz @ transform[s].transpose(0, 2, 1)
        extents[s, 0] = np.linalg.norm(points[:, :, :2], axis=2).max(1) + 0.015
        extents[s, 1] = points[:, :, 2].min(1) - 0.015
        extents[s, 2] = points[:, :, 2].max(1) + 0.015
        # If a whole arc is below ground in the support plane the patch
        # provides no useful cover. This is a necessary, not sufficient, test.
    ok &= sink < xyz[:, 2].max() * scale * 0.50
    return (
        ok,
        pivot,
        Rotation.from_matrix(rot).as_quat(),
        extents,
        shallow + sink,
        deep + sink,
    )


def fit_group(query, kit, data, ids, *, distribution=shape):
    rows = np.zeros(len(ids), dtype=field.fit.ROW)
    rows["site"] = ids
    good = np.zeros(len(ids), bool)
    for step in range(2):
        missing = np.flatnonzero(~good)
        names, width, scale, yaw = distribution(data, ids[missing], step)
        for key, points in kit.items():
            which = np.flatnonzero(names == key)
            if not len(which):
                continue
            group = missing[which]
            index = ids[group]
            res = fit_mats(
                query,
                points,
                data["xy"][index],
                width[which],
                scale[which],
                yaw[which],
                data["terrain"][index],
            )
            ok, pivot, q, limits, lo, hi = res
            rows["role"][group] = key
            rows["width"][group] = width[which]
            rows["scale"][group] = scale[which]
            rows["pivot"][group] = pivot
            rows["quat"][group] = q
            rows["radius"][group] = limits[:, 0]
            rows["low"][group] = pivot + limits[:, 1]
            rows["high"][group] = pivot + limits[:, 2]
            rows["embed_min"][group] = lo
            rows["embed_max"][group] = hi
            local = group[ok]
            if not len(local):
                continue
            q = gl.Clearance(
                *(data[k][ids[local]] for k in ("hard_m", "soft_m", "pavement_m"))
            )
            good[local] = field.qualified(q, data, rows[local], ids[local])
    return rows[good]


def spatial_select(data, old):
    """Keep a low carpet under open stems, break up obvious planting ranks."""
    state, _, _, _ = field.eligible(data, data["hard_m"])
    xy = data["xy"]
    ids = np.flatnonzero(state == 0)
    near = data["pavement_m"][ids]
    d = cKDTree(old).query(xy[ids])[0]
    choose = d > np.minimum(0.31 + 0.008 * near, 0.56)
    state[ids[~choose]] = field.REASONS.index("existing")
    return state


def register(tag, query, kit, source, old):
    if tag == "carpet":
        with np.load(source) as f:
            require(
                f["version"].item() == gl.VERSION and sha(source) == BANK,
                "Changed ground contact study",
            )
            data = dict(f)
        state = spatial_select(data, old)
    else:
        if tag == "mown":
            with np.load(mow.CACHE) as f:
                require(sha(mow.CACHE) == mow.PIN, "Stale mowing mask")
                data = dict(f)
        elif tag == "skirt":
            data = field.read_sites()
            with np.load(HOME / "limits.npz") as f:
                data.update({k: f[k] for k in ("hard_m", "soft_m", "pavement_m")})
        else:
            raise ValueError("Unexpected weave mode")
        with np.load(source) as f:
            ids = f["rows"]["site"]
        state = np.full(len(data["xy"]), field.REASONS.index("existing"), np.uint8)
        state[ids] = 0
    idx = np.flatnonzero(state == 0)
    print(tag, "roots before contact", len(idx), flush=True)
    rows = np.concatenate(
        [
            fit_group(query, kit, data, idx[i : i + 9000])
            for i in range(0, len(idx), 9000)
        ]
    )
    state[idx] = field.REASONS.index("contact")
    ids = rows["site"]
    state[ids] = 0
    print(tag, "contact", len(ids), flush=True)
    return data, rows, state


def save(tag, data, rows, output):
    file = output / (tag + ".jsonl")
    with file.open("x", encoding="utf8", newline="\n") as out:
        for row in rows:
            item = field.fit.pack_row(
                row, data["xy"][row["site"]], field.control.ORIGIN[2]
            )
            item[0] = tag + "-" + item[0][7:]
            item[1] = "touge_mat_" + str(row["role"]).lower()
            item[14:] = ["grass", tag]
            out.write(json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n")
    return file


def combine(paths, output):
    require(
        sha(HOME / "v3/ticket.json") == V3 and sha(START) == START_PIN,
        "Earlier verified layers changed",
    )
    issued = json.loads((HOME / "v3/ticket.json").read_bytes())
    layers = issued["layers"]
    for a in layers:
        require(sha(Path(a["file"])) == a["sha256"], "Wrong parent layers")
    require(
        [a["name"] for a in layers[-2:]] == ["infill0", "infill1"], "Unknown low layer"
    )
    del layers[-2:]
    layers.append(mix.layer("start", START, {}))
    for tag, file in paths:
        layers.append(mix.layer(tag, file, {"mat": [70, 105]}))
    ticket = output / "ticket.json"
    mix.put(ticket, dict(**issued, mat_kit_sha256=KIT))
    print("Preview", ticket, sha(ticket), flush=True)
    return ticket


BANK = "eeeab8ec12a1104fc9810bae43677833f07349e754361a32a1a5525c9a84e012"


def generate(output):
    output.mkdir(parents=True, exist_ok=False)
    prev = json.loads((HOME / "v3/ticket.json").read_bytes())
    locations = [mix.positions(Path(a["file"])) for a in prev["layers"]]
    old = np.vstack([*locations, mix.positions(START)])
    kit = models()
    files = []
    with open_surface(directory=OUT / "sampler") as query:
        for tag, path in (
            ("mown", HOME / "infill/lip.npz"),
            ("skirt", HOME / "infill/under.npz"),
            ("carpet", OUT / "bank.npz"),
        ):
            data, rows, state = register(tag, query, kit, path, old)
            rows = field.protect(data, rows, state)
            np.savez_compressed(
                output / (tag + ".npz"),
                rows=rows,
                state=state,
                xy=data["xy"][rows["site"]],
            )
            files.append((tag, save(tag, data, rows, output)))
            if tag != "carpet":
                # Retain the first pass in its own layer if the new silhouette
                # exceeds a viewing or safety envelope.
                source = "lip" if tag == "mown" else "under"
                with np.load(path) as previous:
                    keep = state[previous["rows"]["site"]] != 0
                dest = output / (source + ".jsonl")
                count = mix.subset(path.with_suffix(".jsonl"), dest, keep)
                if count:
                    files.append((source, dest))
            print(tag, len(rows), flush=True)
            del data, rows, state
    return combine(files, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--output", type=Path, default=HOME / "v4")
    args = parser.parse_args()
    if args.survey:
        OUT.mkdir(exist_ok=True, parents=True)
        survey(OUT / "bank.npz")
    else:
        generate(args.output)
