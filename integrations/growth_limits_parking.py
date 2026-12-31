"""Preview-only R8 material masks over registered station terrain slots 1 and 12."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_limits as gl
from integrations import growth_limits_lawn_sites as survey_data
from integrations import growth_limits_selective as selective
from integrations import growth_limits_source as civil
from integrations.dash_evidence import ortho_path
from touge import survey
from touge.acr import _require
from touge.project import sha

ROOT = gl.ROOT.parent / "parking"
PIXEL = 0.10
SLOTS = (1, 12)
BLACKTOP = 128
WHITE = 255
IMAGE = {
    "08MF7047": "17fa195f0df6ceb5a225130b6f336cf1b3d0b421a007296bbfb3e8c4db473e2d",
    "08MF7057": "3934ac5e93601ac7d89b30b80cf4285c957ec5aa546b7b04c0651428031734c8",
    "08NF0105": "3b3009d9dabe7c1d2c4af80ac661824e622510e2d8a05a894c60b34efc7362a9",
}
# Inner edges observed on FY2019 orthophotos, in local forward/left metres.
# Each strip joins the road on the land side of the existing apron.
PATCHES = {
    "hakone": (
        715,
        {
            "A": [
                (-48.8, 4.8),
                (-48.1, 6.2),
                (-41.7, 15.46),
                (-23.65, 14.35),
                (-19.2, 11.5),
                (-16.3, 11.35),
                (-16.3, 5.48),
                (-20.55, 5.59),
                (-21.7, 6.19),
                (-22.98, 6.25),
                (-23.14, 3.92),
                (-44.2, 4.76),
            ],
            "B": [
                (-15.1, -9.8),
                (-14.6, -14.45),
                (-9.9, -17.94),
                (-5.06, -20.95),
                (3.1, -21.35),
                (9.35, -16.45),
                (11.0, -14.02),
                (12.6, -12.45),
                (12.6, -10.41),
            ],
        },
    ),
    "minami": (
        12939,
        {
            "F_G": [
                (0.2, 4.1),
                (0.2, 14.81),
                (13.15, 14.69),
                (18.39, 14.67),
                (19.8, 13.64),
                (23.1, 13.43),
                (26.15, 13.4),
                (30.83, 12.29),
                (40.3, 11.61),
                (48.95, 9.89),
                (54.4, 8.1),
                (58.3, 6.69),
                (59.6, 4.3),
                (59.6, -0.5),
                (37, 0.52),
                (10, 3.44),
            ]
        },
    ),
}
# Two unoccluded stretches of the same visible white boundary. Do not
# connect across the parked vehicle or extrapolate the remaining bays.
STROKES = [((14.2, 9.891), (20, 9.614)), ((24.1, 9.481), (31.3, 9.133))]


def frame(anchor, path):
    c = civil._xy(path, anchor)
    t = civil._xy(path, anchor + 2) - civil._xy(path, anchor - 2)
    t /= np.linalg.norm(t)
    return c, np.stack([t, [-t[1], t[0]]])


def private_holds():
    doc = json.loads(gl._verified(gl.ROOT / "manifest.json", gl.MANIFEST))
    _require(
        doc["mesh"] == civil.MESH and doc["frame"] == gl.FRAME, "Wrong parking frame"
    )
    reserve = []
    closed = []
    for layer in doc["layers"]:
        if layer["reason"] not in (
            "turnout",
            "building",
            "fixture",
            "event",
            "gantry",
            "kerb",
            "post",
            "pole",
            "toll",
            "wall",
            "gutter",
            "delineator",
            "mapped_roof",
            "water",
            "low_rail",
            "rail",
        ):
            continue
        raw = gl._verified(gl.ROOT / layer["file"], layer["sha256"])
        shapes = sh.from_wkb(
            [bytes.fromhex(k) for k in raw.decode("ascii").splitlines()]
        )
        (reserve if layer["reason"] == "turnout" else closed).extend(shapes)
    _, openings, _ = selective.profile()
    return np.asarray(reserve), np.asarray(closed), openings


def draw_grid(poly):
    x, y, u, v = poly.bounds
    origin = np.floor([x, y]) - 1
    width, height = (
        (np.ceil((np.ceil([u, v]) + 1 - origin) / PIXEL).astype(int) + 3) // 4 * 4
    )
    i, j = np.meshgrid(np.arange(width), np.arange(height))
    xy = origin + PIXEL * (np.stack([i, j], axis=-1) + 0.5)
    return origin, xy


def pixels(mask, origin):
    """Exact pixel footprint using horizontal runs, including internal voids."""
    _require(mask.dtype == bool and mask.ndim == 2, "Expected a binary footprint")
    rows, cols = np.nonzero(
        np.diff(np.pad(mask.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    )
    j = rows[::2]
    x0, y0 = origin
    return sh.union_all(
        sh.box(
            x0 + cols[::2] * PIXEL,
            y0 + j * PIXEL,
            x0 + cols[1::2] * PIXEL,
            y0 + (j + 1) * PIXEL,
        )
    )


def ring_list(shape):
    return [
        {
            "outer": np.asarray(p.exterior.coords).tolist(),
            "holes": [np.asarray(r.coords).tolist() for r in p.interiors],
        }
        for p in sh.get_parts(shape)
        if p.geom_type == "Polygon" and p.area > 1.0e-8
    ]


def sources(codes):
    output = []
    for code in sorted(codes):
        p = ortho_path(Path("data/processed/skyline"), code)
        _require(code in IMAGE and sha(p) == IMAGE[code], "Changed reference image")
        output.append(p)
    return output


def white_lines(c, basis, xy, mask, images):
    # The 20 cm source does not resolve a statutory line width. Flag only
    # the measured bright core of uninterrupted, straight sections.
    local = (xy - c) @ basis.T
    report = []
    for a, z in STROKES:
        p = np.linspace(a, z, 145)
        row = np.arange(-0.65, 0.651, 0.025)
        samples = p[:, None] + row[None, :, None] * [0, 1]
        rgb = survey.orthophoto(
            images, samples @ basis + c + civil.art_control.ORIGIN[:2]
        )
        luma = rgb.mean(axis=2)
        diff = luma[:, np.abs(row) < 0.15].max(axis=1) - np.maximum(
            np.median(luma[:, row < -0.34], axis=1),
            np.median(luma[:, row > 0.34], axis=1),
        )
        _require((diff >= 12).all(), "Unverified line contrast")
        v = np.subtract(z, a)
        length = np.linalg.norm(v)
        along = (local - a) @ (v / length)
        off = (local - a) @ (v[::-1] * [-1, 1] / length)
        take = (along >= 0) & (along <= length) & (off >= -0.03) & (off <= 0.10)
        _require(
            (mask[take] == BLACKTOP).all() and take.any(), "Line outside measured apron"
        )
        # Verify each output centre against both shoulders and the source
        # colour. An unresolved gap or non-neutral sample rejects the stroke.
        across = v[::-1] * [-1, 1] / length @ basis
        section = xy[take, None] + np.arange(-12, 13)[None, :, None] * 0.05 * across
        rgb = survey.orthophoto(images, section + civil.art_control.ORIGIN[:2])
        luma = rgb.mean(axis=2)
        contrast = luma[:, 12] - np.maximum(
            np.median(luma[:, :6], axis=1), np.median(luma[:, -6:], axis=1)
        )
        chroma = np.ptp(rgb[:, 12], axis=1)
        _require(
            contrast.min() >= 15 and luma[:, 12].min() >= 150 and chroma.max() <= 20,
            "Unverified paint pixel",
        )
        mask[take] = WHITE
        report.append(
            {
                "start_uv": a,
                "end_uv": z,
                "length_m": length,
                "min_contrast": diff.min(),
                "min_pixel_contrast": contrast.min(),
                "min_pixel_brightness": luma[:, 12].min(),
                "max_pixel_chroma": int(chroma.max()),
                "pixels": int(take.sum()),
            }
        )
    return report


def raster(name, path, holds):
    guide, parts = PATCHES[name]
    c, b = frame(guide, path)
    study = sh.union_all([sh.Polygon(np.array(p) @ b + c) for p in parts.values()])
    reserve, closed, openings = holds
    p = sh.Point(*c)
    available = sh.union_all(reserve[sh.dwithin(reserve, p, 90)])
    blocks = sh.union_all(closed[sh.dwithin(closed, p, 90)])
    # Stay inside both the original and the selective nonplantable area.
    area = ((study & available) - openings) - blocks.buffer(0.10)
    interior = area.buffer(-0.072)
    _require(area.is_valid and interior.area > 20, "Empty or displaced service area")
    origin, xy = draw_grid(area)
    pick = sh.contains_xy(interior, xy[:, :, 0], xy[:, :, 1])
    hits, classes, codes = survey_data.materials(study)
    ground = hits[classes == 2]
    _require(len(ground) >= 5, "Missing parking ground returns")
    images = sources(codes)
    distance, _ids = cKDTree(ground[:, :2]).query(xy[pick], k=5)
    # Use a neighbourhood test under parked cars, never fill unsupported holes.
    supported = distance[:, -1] <= 1.2
    _require(supported.any(), "Unsupported parking footprint")
    mask = np.zeros(pick.shape, dtype="u1")
    mask[pick] = np.where(supported, BLACKTOP, 0)
    lines = white_lines(c, b, xy, mask, images) if name == "minami" else []
    shape = pixels(mask != 0, origin)
    _require(
        shape.is_valid
        and shape.within(area)
        and shape.disjoint(openings)
        and shape.disjoint(blocks),
        "Mask leaked from confirmed region",
    )
    _require(
        abs(shape.area - np.count_nonzero(mask) * PIXEL**2) < 1.0e-7,
        "Mask ring mismatch",
    )
    return (
        mask,
        shape,
        {
            "guide_m": guide,
            "anchor_xy": c.tolist(),
            "forward_left": b.tolist(),
            "patches": list(parts),
            "origin_xy": origin.tolist(),
            "width": mask.shape[1],
            "height": mask.shape[0],
            "pixel_m": PIXEL,
            "file": name + ".r8",
            "sha256": hashlib.sha256(mask.tobytes()).hexdigest(),
            "pixel_counts": {
                str(v): int((mask == v).sum()) for v in (0, BLACKTOP, WHITE)
            },
            "survey_sheets": codes,
            "ground_points": len(ground),
            "max_fifth_ground_m": distance[supported, -1].max(),
            "unconfirmed_samples_held": int((~supported).sum()),
            "area_m2": shape.area,
            "strokes": lines,
            "rings": ring_list(shape),
        },
    )


def slots(shapes):
    result = {k: {} for k in shapes}
    with civil.native() as raw:
        for slot in SLOTS:
            vertices, faces = civil.mesh(raw, slot)
            for name, shape in shapes.items():
                x, y, u, v = shape.bounds
                cells = []
                for start in range(0, len(faces), 50000):
                    tri = vertices[faces[start : start + 50000], :2]
                    touches = ((tri.max(1) > [x, y]) & (tri.min(1) < [u, v])).all(1)
                    if touches.any():
                        cells.append(civil.project(tri[touches]))
                if not cells:
                    result[name][str(slot)] = {"faces": 0, "area_m2": 0.0}
                    continue
                planes = np.concatenate(cells)
                parts = sh.intersection(planes, shape)
                valid = sh.area(parts) > 1e-10
                result[name][str(slot)] = {
                    "faces": int(valid.sum()),
                    "area_m2": float(sh.area(parts).sum()),
                }
    for name, shape in shapes.items():
        area = sum(s["area_m2"] for s in result[name].values())
        _require(0 < area <= shape.area + 0.001, "Displaced or overlapping terrain")
    return result


def generate(dest):
    _require(not dest.exists(), "Private parking destination exists")
    path = civil.art_control.path()
    holds = private_holds()
    output = {name: raster(name, path, holds) for name in PATCHES}
    shapes = {name: p[1] for name, p in output.items()}
    for name, (mask, _, info) in output.items():
        if (mask == WHITE).any():
            shapes[name + "_paint"] = pixels(mask == WHITE, info["origin_xy"])
    costs = slots(shapes)
    summary = {
        "frame": gl.FRAME,
        "mesh": civil.MESH,
        "slots": SLOTS,
        "values": {"off": 0, "pavement": BLACKTOP, "paint": WHITE},
        "projection": "B43 local EN metres, lower-left outer origin_xy. Row 0 south, col 0 west. R8 nearest, no wrap or mips.",
        "scope": "Optional visual material on slots 1 and 12 only. Zero edits to native faces, bindings, collision, planting or reserves.",
        "source": "Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID (CC BY 4.0). Guide and mapped features © OpenStreetMap contributors (ODbL).",
        "civil_sha256": gl.MANIFEST,
        "ortho_pixel_m": 0.2,
        "ortho_sha256": IMAGE,
        "lp_index_sha256": survey_data.hills.av.SHEETS,
        "stations": {},
    }
    dest.mkdir(parents=True, exist_ok=False)
    for name, (mask, _, record) in output.items():
        file = dest / record["file"]
        file.write_bytes(mask.tobytes())
        _require(sha(file) == record["sha256"], "Corrupt material mask")
        record["slot_coverage"] = costs[name]
        record["paint_coverage"] = costs.get(name + "_paint", {})
        flagged = sum(s["area_m2"] for s in record["paint_coverage"].values())
        _require(
            abs(flagged - (mask == WHITE).sum() * PIXEL**2) < 0.001,
            "Paint outside terrain",
        )
        record["terrain_area_m2"] = sum(s["area_m2"] for s in costs[name].values())
        record["outside_terrain_m2"] = record["area_m2"] - record["terrain_area_m2"]
        summary["stations"][name] = record
        print(name, {k: v for k, v in record.items() if k != "rings"}, flush=True)
    manifest = dest / "parking.json"
    manifest.write_text(
        json.dumps(summary, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print("parking", sha(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="parking")
    name = parser.parse_args().name
    _require(name.isascii() and name.replace("-", "").isalnum(), "Invalid folder")
    generate(ROOT.parent / name)
