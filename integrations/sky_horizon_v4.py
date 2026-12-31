"""V4 browser study. Preserve the V3 face masks and cover additional exposed soil.

The primary sampler traces vertical slope intervals at fixed azimuths. Independent
double-precision rays supply residual evidence from two earlier camera studies.
Outputs are private sidecars under the ignored horizon review directory.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter

from integrations import sky_horizon as h
from integrations import sky_horizon_depth as depth
from integrations import sky_horizon_moving as moving
from integrations import sky_horizon_probe as probe
from integrations import sky_horizon_raster as raster
from integrations import sky_horizon_v3 as guard
from touge.project import sha

FILE = "lab-horizon-v4.json"
PIN = "bcf67fdd911e9f8d2c732afd420759ffa43fc0d7a5abc4199853b44817f089ba"
MASK = "d17f96684651e785a368bb0454a2198aed6f0e03f9c65e8b4f76822d869d865e"
WORLD = "62c9bceeed8b489bb17044f4666d3049c25cf89c508d98ebc40155824934b950"
# Pose bytes, then raw additions. Fail closed on a changed camera or sampler.
RUNS = {
    "grid0": (
        "2d78aaf7de4a4cb2c84aaca8ee40a33afa10843a6e78b2d6a302ebdf6080ff78",
        "343e743b165fbc132c1db3cbfa841da2cd5949ca5632242bf692e9379a1cab8f",
    ),
    "grid1": (
        "e7226383e0ee6009eacfe41a44b66ccffc957179badcfaeaf2f772d4e554a9e6",
        "704891d78c9993bc2638e7d58f9d84600bbad276a3a780854bd91249da0b40c3",
    ),
    "grid2": (
        "36d85939c4c64ce034e500d70b1ce68d849365ea8006c6eaf6cb0bd54324c94e",
        "22cadbe167443aeb88f1d4ae502d31eb67a22890bdd0a123f4faa3c21374ec4f",
    ),
    "flanks": (
        "1a23f73c3586e4242e65cde3750410e98bcac26fd9dabcdbfa2c5c21057cc213",
        "74946d8fd36b4d3e0295f38d0e1f715cc03d02348b3b88eaefe7d63615ec8e64",
    ),
}
# Guide offsets, right-positive lateral offset, road-relative eye height (metres).
GRID = [
    (-24.8, -3.4, 1.3),
    (-17, 3.5, 2.95),
    (-8.3, 1.5, 0.8),
    (0, -3.1, 2.8),
    (8.3, 3.7, 1.6),
    (17, -1.9, 1.2),
    (24.8, 2.5, 2.5),
]
FLANKS = [(-9, 3.75, 0.67), (-4, 3.66, 1.95), (8, -3.75, 1.05), (14, -3.55, 2.6)]
# Former holdouts only. Each seed maps (request index, pixel y) to pixel x
# values in a 982 x 552 camera. No geometry or presumed ownership is stored.
WATCH = {
    6202601: {
        (24, 288): [934],
        (114, 199): [253, 254],
        (114, 200): [252, 253],
        (114, 201): [251],
        (259, 303): [86],
        (400, 328): [530],
        (554, 290): [894],
        (560, 269): [436],
        (799, 358): [539, 540],
        (799, 359): [536, 537, 538, 539, 540],
        (799, 360): [537, 538, 539, 540, 541],
        (799, 361): [542],
        (803, 229): [674],
        (803, 230): [676],
        (833, 248): [302, 303, 304],
        (869, 215): [687, 688],
        (1217, 286): [670],
        (1225, 252): [940, 941],
        (1225, 253): [941, 942],
        (1231, 280): [690, 691, 692],
        (1407, 223): [260],
        (1407, 230): [271],
        (1407, 231): [272],
        (1465, 208): [496],
        (1465, 209): [504],
        (1576, 230): [981],
        (1576, 232): [974, 975],
        (1576, 239): [923],
        (1597, 286): [761],
        (1850, 132): [181],
        (1850, 133): [179, 180],
        (1850, 134): [177, 178],
        (1850, 135): [177],
    },
    336475: {
        (723, 202): [620, 621],
        (723, 203): [621, 622, 623],
        (723, 204): [622, 623, 624, 625],
        (723, 205): [625, 626, 627, 628],
        (723, 206): [627, 628],
        (723, 210): [639],
        (813, 247): [221],
    },
}


def stations(drive, samples):
    rows = []
    for band in range(282):
        for offset, lateral, height in samples:
            t = float(np.interp(band * h.STEP + offset, drive[:, 0], drive[:, 4]))
            if 0 <= t <= 13596.88:
                rows.append(
                    {
                        "m": t,
                        "lateral": lateral,
                        "yaw": 0,
                        "pitch": 0,
                        "height": height,
                        "fov": 81,
                    }
                )
    return rows


def cameras(folder, scene, name, requests):
    source = folder / f"{name}.requests.json"
    source.write_bytes(json.dumps(requests).encode())
    result = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", moving.POSES, str(source)],
            input=h.trace.packet(scene["drive"]),
        )
    )
    h.require(len(result) == len(requests), "Unexpected horizon pose count")
    raster.cameras(folder / f"{name}.poses", result)
    return result


def compile_sampler(folder, name, source):
    (folder / f"{name}.csproj").write_text(raster.PROJECT, encoding="utf8")
    (folder / f"{name}.cs").write_text(source, encoding="utf8")
    raster.run(
        folder,
        [
            "build",
            f"{name}.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
    )


def sample(folder, base, scene, drive, boxes, v3, reuse):
    """A frozen private study may replay the signed raw hit arrays instead."""
    if reuse is None:
        source = (
            Path(__file__).with_name("SkyHorizonCurtain.cs").read_text(encoding="utf8")
        )
        compile_sampler(folder, "Curtain", source)
    grid = stations(drive, GRID)
    flanks = stations(drive, FLANKS)
    h.require((len(grid), len(flanks)) == (1905, 1088), "Unexpected camera lattice")
    runs = [grid[:635], grid[635:1270], grid[1270:], flanks]
    result = np.zeros_like(v3)
    for (key, (pose_id, hit_id)), requests in zip(RUNS.items(), runs, strict=True):
        views = cameras(folder, scene, key, requests)
        h.require(sha(folder / f"{key}.poses") == pose_id, "Changed V4 view")
        bands, distance = depth.ranges(views, boxes)
        if reuse is None:
            selected = v3[bands]
            selected[distance <= h.OLD_END] = 65535
            selected.tofile(folder / f"{key}.mask")
            raster.run(
                folder,
                [
                    "out/Curtain.dll",
                    (base / "world.bin").resolve(),
                    key + ".poses",
                    key + ".hits",
                    key + ".mask",
                    1792 if key == "flanks" else 2048,
                    0.000003,
                ],
            )
        hits = (reuse or folder) / f"{key}.hits"
        h.require(sha(hits) == hit_id, "Changed V4 raw horizon selection")
        data = np.fromfile(hits, "<u2").reshape(len(views), len(boxes), 16)
        np.bitwise_or.at(result, bands, data)
    return result


def nearest(tiles, rays):
    """Re-intersect the archived pixel rays against unchanged V9 terrain."""
    found = [None] * len(rays)
    limit = np.full(len(rays), 20000.0)

    def intersects(i, bounds):
        eye, direction, _ = rays[i]
        return len(h.trace.inside(eye, direction, bounds, limit[i : i + 1]))

    for tile, desc in enumerate(tiles):
        candidates = [i for i in range(len(rays)) if intersects(i, desc["box"])]
        if not candidates:
            continue
        for part, v, faces, _ in h.parts(desc, h.trace.packet(desc)):
            if part[0] not in (*h.GROUND, 38):
                continue
            use = [i for i in candidates if intersects(i, part[3:])]
            if not use:
                continue
            a, b, c = v[faces].transpose(1, 0, 2).astype(float)
            for i in use:
                eye, direction, band = rays[i]
                hit = h.trace.project(eye, direction[0], a, b, c, limit[i])
                if hit is None:
                    continue
                face, limit[i], _ = hit
                if desc["id"] == "sky":
                    found[i] = None
                    continue
                cell = int(raster.bins(v, faces[face : face + 1], desc["id"])[0])
                found[i] = (band, tile, cell)
    h.require(
        all(x is not None for x in found) and limit.min() > h.OLD_END,
        "Tracked pixel no longer reaches distant local terrain",
    )
    return found


def tracked(folder, scene, drive, tiles, sky):
    rays = []
    for seed, spots in WATCH.items():
        full = moving.requests(drive, seed)
        views = cameras(folder, scene, f"watch-{seed}", [full[i] for i, _ in spots])
        for view, ((_, y), xs) in zip(views, spots.items(), strict=True):
            band = int(np.floor(view["guide"] / h.STEP + 0.5))
            rays.extend((*probe.ray(view, x, y), band) for x in xs)
    h.require(len(rays) == 71, "Incomplete ray study")
    return nearest([*tiles, sky], rays)


def combine(previous, additions, marks):
    """Apply a one-cell buffer within the owner tile. No wrapping or re-binning."""
    h.require(
        previous.shape == additions.shape
        and previous.ndim == 3
        and previous.shape[2] == 16
        and previous.dtype == additions.dtype == np.dtype("<u2"),
        "Unexpected coverage mask",
    )
    extra = additions.copy()
    n, k, _ = extra.shape
    for band, tile, cell in marks:
        h.require(
            0 <= band < n and 0 <= tile < k and 0 <= cell < 256, "Wrong ray address"
        )
        extra[max(0, band - 1) : band + 2, tile, cell // 16] |= 1 << (cell % 16)
    a, b = np.nonzero(extra.any(2))
    if len(a):
        visible = np.unpackbits(
            extra[a, b].view("u1"), axis=1, bitorder="little"
        ).reshape(-1, 16, 16)
        buffered = maximum_filter(visible, size=(1, 3, 3), mode="nearest")
        extra[a, b] = (
            np.packbits(buffered, axis=2, bitorder="little").view("<u2").reshape(-1, 16)
        )
    return previous | extra


def encode(v1, parent, tiles, earlier, mask):
    h.require(not (earlier & ~mask).any(), "Lost an existing V3 group")
    h.require(
        hashlib.sha256(mask.tobytes()).hexdigest() == MASK, "Unregistered V4 visibility"
    )
    doc = depth.record(v1, tiles, mask)
    doc.update(
        schema=4,
        predecessor=moving.CANDIDATE,
        depth=parent["predecessor"],
        original=parent["original"],
        certificate=parent["certificate"],
        eye_bounds=parent["eye_bounds"],
        curtains=2993,
        rays=71,
    )
    data = (json.dumps(doc, separators=(",", ":")) + "\n").encode()
    h.require(hashlib.sha256(data).hexdigest() == PIN, "Unexpected V4 index")
    return data


def audit(folder, base, scene, drive, boxes, old, v3, v4, seed):
    h.require(seed not in WATCH and seed >= 0, "Select an independent camera seed")
    folder.mkdir()
    views = cameras(folder, scene, "sample", moving.requests(drive, seed))
    moving.masks_for(views, boxes, old, v3, v4).tofile(folder / "masks.bin")
    compile_sampler(folder, "Compare", moving.compare_source())
    raster.run(
        folder,
        [
            "out/Compare.dll",
            (base / "world.bin").resolve(),
            "sample.poses",
            "pixels.bin",
            "masks.bin",
        ],
    )
    counts = np.fromfile(folder / "pixels.bin", "<i4").reshape(
        len(views), len(moving.METRICS)
    )
    h.require(
        len(views) == 2192
        and (counts[:, 0] > 0).all()
        and not counts[:, [6, 13]].any(),
        "Invalid raster or lost V3 coverage",
    )
    # Existing comparator channels two and three correspond to V3 and V4 here.
    result = {
        "seed": seed,
        "views": len(views),
        "terrain_pixels": int(counts[:, 0].sum()),
        "views_sha": sha(folder / "sample.poses"),
        "pixels_sha": sha(folder / "pixels.bin"),
    }
    for i, key in [
        (2, "v3_missing"),
        (3, "v4_missing"),
        (6, "lost"),
        (9, "v3_nearest_missing"),
        (10, "v4_nearest_missing"),
        (13, "nearest_lost"),
    ]:
        x = counts[:, i]
        result[key] = {
            "pixels": int(x.sum()),
            "views": int((x > 0).sum()),
            "peak": int(x.max()),
        }
    result["open"] = [
        {"index": int(i), "timed_m": views[i]["m"], "pixels": int(counts[i, 3])}
        for i in np.flatnonzero(counts[:, 3])
    ]
    return result


def build(folder, base, previous, reuse=None, seed=None):
    h.require(
        sha(base / "world.bin") == WORLD
        and sha(previous / guard.FILE) == moving.CANDIDATE,
        "Expected original V9 geometry and guarded V3 index",
    )
    scene, tiles, sky, drive = h.registered()
    v1, old = depth.old_plan(tiles)
    parent = json.loads((previous / guard.FILE).read_bytes())
    v3 = depth.decode(parent, tiles)
    boxes = np.asarray([t["box"] for t in tiles])
    folder.mkdir(parents=True, exist_ok=False)
    selected = sample(folder, base, scene, drive, boxes, v3, reuse)
    marks = tracked(folder, scene, drive, tiles, sky)
    mask = combine(v3, selected, marks)
    data = encode(v1, parent, tiles, v3, mask)
    results = {
        "sha256": PIN,
        "bytes": len(data),
        "predecessor": moving.CANDIDATE,
        "raw_hits": RUNS,
        "curtains": 2993,
        "rays": len(marks),
        "groups_added": int(np.unpackbits((mask & ~v3).view("u1")).sum()),
    }
    centre, _ = depth.observed(base, "centre")
    results["costs"] = depth.summary(tiles, centre, boxes, old, mask)
    if seed is not None:
        results["audit"] = audit(
            folder / f"moving-{seed}", base, scene, drive, boxes, old, v3, mask, seed
        )
    with (folder / "fit-v4.json").open("xb") as out:
        out.write((json.dumps(results, indent=2) + "\n").encode())
    with (folder / FILE).open("xb") as out:
        out.write(data)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label", type=guard.study_folder)
    parser.add_argument("--base", type=guard.study_folder, default="depth02")
    parser.add_argument("--parent", type=guard.study_folder, default="guard01")
    parser.add_argument("--reuse", type=guard.study_folder)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    result = build(args.label, args.base, args.parent, args.reuse, args.seed)
    print(result["sha256"], result["groups_added"], result.get("audit"))
