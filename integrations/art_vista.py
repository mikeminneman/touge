"""Private, optional regional material review for the registered Skyline release.

Use a new output file only. The prepared directory and historical archive are
always read-only. The caller of this study has no packaging or game hooks.
"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from PIL import Image
from scipy.spatial import cKDTree

from integrations import art_control as control
from integrations import art_review, valley_trial
from scripts import art_hills, ground_survey
from scripts.ground_survey import require
from touge import hill_art, horizon, visual_relief
from touge.project import region_path, sha

SOURCE = "8207ff1651890735b4a098195f175b9df887105ca64ddce01b1d86fa798ebff8"
STAGE = "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f"
VISTA = "dde4c33730d04ae4fa275372564fa1e2e080f9cb75aa0b2b786bdb97bf2488e3"
SHORE = "af3ea2108e20c2f9d69efc380c85c2b8d31ec39ac32af68ed2849e4a1ed8fe1d"
HOME = ground_survey.folder("skyline") / "hills"
WEB = control.WEB / "art-hills"
REACH = 330.0
SHEETS = "d14309c8dd763207928ff9b57dfae552810d6a466941408fd2ed78379445cfe7"


def coverage(register, expected):
    require(sorted(register) == sorted(expected), "Incomplete set of survey sheets")
    result = []
    for code, item in register.items():
        file = HOME / f"{code}.npz"
        require(sha(file) == item["cache"], "Drift in regional survey samples")
        with np.load(file) as f:
            require(
                f["schema"].item() == 1
                and f["sha"].item() == item["raw"]
                and f["returns"].item() == item["returns"],
                "Changed canopy registration",
            )
            cells = f["data"]
        require(
            cells.shape == (*art_hills.GRID, 4)
            and cells.sum(axis=(0, 1)).tolist() == item["samples"],
            "Wrong tile populations",
        )
        result.append((art_hills.origin(code), cells))
    return hill_art.Mosaic.join(result)


def register():
    baseline, digest, _ = control.RECORDS[control.RELEASE]
    ir = Path(art_review.pinned(baseline, digest)["stage"])
    info = art_review.pinned(ir / "stage.json", STAGE)["validation"]["horizon"]
    texture = ir / "render/touge_vista.dds"
    water = region_path(Path("routes/skyline"), ".lake.geojson")
    require(
        sha(texture) == SOURCE == info["albedo_sha256"]
        and sha(ir / "render/vista.glb") == VISTA == info["vista_sha256"]
        and sha(water) == SHORE == info["lake_sha256"],
        "Regional control changed",
    )
    lake, _, _ = horizon.read_lake(water, np.zeros(2))
    scene = art_review.pinned(
        art_review.B43 / "index.json",
        "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    )
    entry = next(m for m in scene["meshes"] if m["name"] == "touge_vista")
    mesh = art_review.B43 / entry["file"]
    image = art_review.B43 / entry["texture"]
    require(
        sha(mesh) == entry["sha256"]
        and sha(image) == entry["texture_sha256"]
        and tuple(scene["origin"]) == control.ORIGIN,
        "Wrong preview geometry",
    )
    points = np.fromfile(mesh, dtype="<f4", count=entry["vertices"] * 8).reshape(-1, 8)
    with Image.open(image) as f:
        rgb = np.asarray(f.convert("RGB"))
    require(rgb.shape == (2048, 2048, 3), "Unexpected regional atlas")
    return texture.read_bytes(), info, lake, points, rgb


def addresses(points, info, mosaic, n):
    rel = info["relief"]
    origin = np.asarray(control.ORIGIN[:2])
    center = rel["center_en_m"] + origin
    q = (np.arange(n) + 0.5) / n
    axes = center + visual_relief.offsets(q[:, None], rel) * [1, -1]
    edges = center + visual_relief.offsets((np.arange(n + 1) / n)[:, None], rel) * [
        1,
        -1,
    ]
    extent = np.abs(np.diff(edges, axis=0))
    valid = (axes >= mosaic.origin) & (
        axes < mosaic.origin + np.array(mosaic.data.shape[:2])
    )
    y, x = np.nonzero(valid[:, None, 1] & valid[None, :, 0])
    centres = np.column_stack([axes[x, 0], axes[y, 1]])
    lengths = np.column_stack([extent[x, 0], extent[y, 1]])
    reg = visual_relief.uv(points[:, :2], rel)
    require(
        np.max(abs(reg - points[:, 6:8])) < 1.0e-6
        and len(centres) > 0
        and np.all(np.diff(axes[:, 0]) >= 0)
        and np.all(np.diff(axes[:, 1]) <= 0),
        "Invalid atlas orientation or registration",
    )
    # Protect every near chart vertex including the bent UV at the rim.
    invert = center + visual_relief.offsets(points[:, 6:8].astype(float), rel) * [1, -1]
    inside = (
        cKDTree(control.path()[:, 1:3]).query(points[:, :2], distance_upper_bound=600)[
            0
        ]
        < 600
    )
    error = np.linalg.norm(invert[inside] - points[inside, :2] - origin, axis=1)
    require(
        len(error) > 0 and np.max(error) < 0.004, "Regional chart is not registered"
    )
    return y, x, centres, lengths, float(np.max(error))


def build(output):
    data, info, lake, points, baseline = register()
    tiles = art_review.pinned(HOME / "sheets.json", SHEETS)
    mosaic = coverage(tiles, info["foothills"]["sheets"])
    codec = valley_trial._encoder().__globals__
    decode = codec["decode_bc1"]
    size, head, end = hill_art.layouts(data)[0]
    current = decode(data[head:end], size, size)
    require(
        np.max(abs(current.astype(int) - baseline)) <= 1, "Display and source disagree"
    )
    y, x, xy, lengths, error = addresses(points, info, mosaic, size)
    path = control.path()
    origin = np.array(control.ORIGIN[:2])
    cells, d = hill_art.footprint(xy, lengths, path[:, 1:3] + origin, REACH, mosaic)
    # No touch on the now-vetted Nagao grove or the surveyed water. Avoid
    # any cell with potentially submerged corners or a heavy bridge across a gap.
    box = np.asarray(info["canopy_shade"]["box_en_m"])
    exclusion = sh.box(*box)
    protected = sh.union_all([lake.buffer(25), exclusion.buffer(12)])
    margin = sh.distance(sh.points(xy), protected)
    radius = np.linalg.norm(lengths, axis=1) * 0.5
    available = (margin > radius + 3) & (d < REACH) & (cells[:, 0] > 0.28)
    zone = np.zeros((size, size), dtype=bool)
    zone[y, x] = available
    # Use only regional triangles, with a narrow bleed into the covered rim.
    rim = points[: info["rim_vertices"], :2].astype(float)
    land = sh.Polygon(rim + origin)
    require(land.is_valid and land.area > 1000, "Invalid rim")
    inside = sh.contains_xy(land.buffer(-14), xy[:, 0], xy[:, 1])
    target, weight = hill_art.suggest(current[y, x], cells, d, REACH)
    active = available & ~inside & (weight > 0)
    change = np.zeros_like(current, dtype=np.float32)
    change[y[active], x[active]] = (
        target[active].astype(float) - current[y[active], x[active]]
    )
    edited, levels = hill_art.apply(
        data, change, zone, codec["encode_bc1"], decode, max_levels=3
    )
    counts = hill_art.verify(data, edited, zone)
    require(
        counts[0] > 0 and counts[:3] == [v["changed"] for v in levels],
        "No valid BC1 blocks or verification mismatch",
    )
    candidate = decode(edited[head:end], size, size)
    changed = (candidate != current).any(axis=2)
    # Match the existing preview decoder rounding on all untouched pixels.
    display = baseline.copy()
    display[changed] = candidate[changed]
    require(not np.any(changed[~zone]), "Protected terrain changed")
    dds = output / "foothills.dds"
    png = output / "foothills.png"
    (output / "source.dds").write_bytes(data)
    dds.write_bytes(edited)
    Image.fromarray(display).save(png)
    chosen = changed[y, x]
    digest = sha(dds)
    stats = {
        "version": 1,
        "id": digest[:16],
        "frame": control.FRAME,
        "release": control.RELEASE,
        "parent": SOURCE,
        "texture": digest,
        "display": sha(png),
        "mesh": VISTA,
        "raw": len(tiles),
        "returns": sum(v["returns"] for v in tiles.values()),
        "excluded_border": sum(v["outside"] for v in tiles.values()),
        "inputs": sha(HOME / "sheets.json"),
        "origin": control.ORIGIN,
        "yx_mapping_error_m": error,
        "corridor_m": REACH,
        "levels": levels,
        "changed_blocks": counts,
        "size": len(edited),
        "bytes_added": len(edited) - len(data),
        "changed_pixels": int(changed.sum()),
        "suggested": int(active.sum()),
        "changed_off_mask": int(np.sum(changed & ~np.any(change != 0, axis=2))),
        "min_reserve_m": float(np.min(margin[chosen] - radius[chosen])),
        "peak_shift": int(np.max(abs(candidate.astype(float) - current))),
        "mean_before": np.mean(current[changed], axis=0).round(2).tolist(),
        "mean_after": np.mean(candidate[changed], axis=0).round(2).tolist(),
        "max_distance": round(float(d[chosen].max()), 3),
        "credit": "Virtual Shizuoka FY2019 LP, Shizuoka Prefecture via AIGID. Contains modified Copernicus Sentinel data 2023. Terrain via Mapzen. Guide and lake © OpenStreetMap contributors.",
    }
    (output / "index.json").write_text(
        json.dumps(stats, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return stats


def publish():
    WEB.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=WEB) as temp:
        src = Path(temp)
        stats = build(src)
        dest = WEB / stats["id"]
        dest.mkdir(exist_ok=True)
        for file in src.iterdir():
            path = dest / file.name
            if path.exists():
                require(sha(file) == sha(path), "Changed frozen material study")
            else:
                os.replace(file, path)
        update = src / "active.json"
        update.write_bytes((dest / "index.json").read_bytes())
        os.replace(update, WEB / "index.json")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    publish()
