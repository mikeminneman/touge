"""Subdivide the actual road surface at surveyed stripe locations for ACR.

The original Stage IR is untouched. New vertices interpolate the serialized
triangle planes. The paint primitive keeps the same tarmac physics as the road.
"""

import argparse
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.interpolate import CubicSpline

from . import acr, terrain_ir
from .acr import _require

PAINT = "RoadLine"


def stripe_edges(grid, samples, reverse=False):
    """Six cuts in lateral grid units, in ascending order from right to left."""
    rows, columns = grid.shape[:2]
    s = np.linspace(0, samples["arc"][-1], rows)
    edges = CubicSpline(samples["arc"], samples["edges"])(s)
    lines = CubicSpline(samples["arc"], samples["line"])(s)
    if reverse:
        edges, lines = edges[::-1, ::-1], lines[::-1, ::-1]
    width = edges.sum(axis=1)
    # On long descents the two GLB endpoints can each round by half a
    # float32 step. Bound their combined effect locally before subtracting.
    ends = grid[:, [0, -1]][:, :, [0, 2]]
    span = np.linalg.norm(np.diff(ends.astype(float), axis=1)[:, 0], axis=1)
    rounding = np.linalg.norm(abs(np.spacing(ends)).sum(axis=1) / 2, axis=1)
    tolerance = np.clip(rounding + 1e-9, 0.00015, 0.001)
    _require(np.all(abs(span - width) <= tolerance), "Stale road width samples")
    centres = edges[:, :1] + np.column_stack(
        (-lines[:, 0], np.zeros(rows), lines[:, 1])
    )
    # Nominal widths, not surveyed thicknesses. Clip a line at a conservative
    # edge instead of silently moving an entire stripe onto the driving surface.
    half = np.array([0.075, 0.10, 0.075])
    cuts = (centres[:, :, None] + half[None, :, None] * [-1, 1]).reshape(rows, 6)
    if "single_lane" in samples:
        station = np.interp(s, samples["arc"], samples["s"])
        if reverse:
            station = station[::-1]
        for start, end in samples["single_lane"]:
            # Collapse only the middle stripe through a one-way channel.
            mask = (station >= start) & (station <= end)
            cuts[mask, 2:4] = centres[mask, 1:2]
    cuts = np.clip(cuts, 0, width[:, None])
    step = width[:, None] / (columns - 1)
    cuts = cuts / step
    nearest = np.rint(cuts)
    snap = abs(cuts - nearest) * step < 0.005
    # Preserve the two terminal cross-sections' boundary edges as well as both sides.
    snap[[0, -1]] = True
    cuts[snap] = nearest[snap]
    _require(np.all(np.diff(cuts, axis=1) >= 0), "Overlapping or invalid road lines")
    return cuts


def _split(vertices, faces, delta):
    """Clip to either side of one contour. Adjacent faces share the new index."""
    d = delta[faces]
    below = d.min(axis=1) < 0
    above = d.max(axis=1) > 0
    crossing = faces[below & above]
    low, high = [faces[~above]], [faces[above & ~below]]
    if not len(crossing):
        return vertices, low[0], high[0]
    values = delta[crossing]
    negative = values < 0
    lone = negative.sum(1) == 1
    start = np.where(lone, negative.argmax(1), (values > 0).argmax(1))
    a, b, c = crossing[
        np.arange(len(start))[:, None], (start[:, None] + np.arange(3)) % 3
    ].T
    i = np.r_[a, a]
    j = np.r_[b, c]
    # Exact vertex hits require no insertion. Reuse the edge endpoint.
    pairs, inverse = np.unique(
        np.sort(np.column_stack((i, j)), axis=1), axis=0, return_inverse=True
    )
    u, v = pairs.T
    create = (delta[u] != 0) & (delta[v] != 0)
    ids = np.where(delta[u] == 0, u, v)
    ids[create] = len(vertices) + np.arange(create.sum())
    u, v = u[create], v[create]
    ratio = delta[u] / (delta[u] - delta[v])
    extra = vertices[u] + ratio[:, None] * (vertices[v] - vertices[u])
    p, q = np.split(ids[inverse.ravel()], 2)
    small = np.column_stack((a, p, q))
    rest1 = np.column_stack((p, b, c))
    rest2 = np.column_stack((p, c, q))
    for group, inside in [(low, lone), (high, ~lone)]:
        group.extend(
            [
                small[inside],
                rest1[~inside & (p != b)],
                rest2[~inside & (c != q) & (p != c)],
            ]
        )
    return np.vstack((vertices, extra)), np.vstack(low), np.vstack(high)


def divide(grid, faces, cuts, *, track_stripes=False):
    """Optionally return the source row interval and stripe of each paint face."""
    rows, cols = grid.shape[:2]
    coords = np.indices((rows, cols)).reshape(2, -1).T
    vertices = np.column_stack((grid.reshape(-1, 3), coords))
    groups = []
    for i, line in enumerate(cuts.T):
        delta = vertices[:, 4] - np.interp(vertices[:, 3], np.arange(rows), line)
        delta[abs(delta) < 1e-9] = 0
        vertices, lower, faces = _split(vertices, faces, delta)
        groups.append(lower)
    groups.append(faces)
    road = np.vstack(groups[::2]).astype("<u4")
    paint = np.vstack(groups[1::2]).astype("<u4")
    xyz = vertices[:, :3].astype("<f4")
    acr._check_faces(xyz, road)
    acr._check_faces(xyz, paint)
    if track_stripes:
        # Each original triangle belongs to one longitudinal interval. Every
        # descendant keeps that interval even if a cut crosses the diagonal.
        intervals = np.floor(vertices[paint, 3].mean(axis=1)).astype(int)
        stripes = np.repeat(np.arange(3), [len(group) for group in groups[1::2]])
        return xyz, road, paint, intervals, stripes
    return xyz, road, paint


def verify_edges(faces, shape):
    """All split edges must be paired except the exact original perimeter."""
    rows, cols = shape
    ids = np.arange(rows * cols).reshape(rows, cols)
    ring = np.r_[ids[:-1, 0], ids[-1, :-1], ids[:0:-1, -1], ids[0, :0:-1]]
    size = int(faces.max()) + 1

    def directed(a, b):
        return a.astype(np.int64) * size + b

    a = faces.ravel()
    b = np.roll(faces, -1, axis=1).ravel()
    start = np.r_[a, np.roll(ring, -1)]
    end = np.r_[b, ring]
    forward = np.sort(directed(start, end))
    _require(
        np.all(np.diff(forward) > 0)
        and np.array_equal(forward, np.sort(directed(end, start))),
        "Paint seam or changed perimeter",
    )
    return (len(a) - len(ring)) // 2


def _encode(doc, data, vertices, road, paint):
    primitives = doc["meshes"][0]["primitives"]
    original = primitives[0]
    doc["materials"].append({"name": PAINT, "doubleSided": False})
    primitives.append(
        {"mode": 4, "material": len(doc["materials"]) - 1, "attributes": {}}
    )

    def append(values, code, kind):
        nonlocal data
        doc["accessors"].append(
            {
                "componentType": code,
                "type": kind,
                "count": len(values),
                "bufferView": len(doc["bufferViews"]),
                **terrain_ir._bounds(values),
            }
        )
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": values.nbytes}
        )
        data += values.tobytes()
        return len(doc["accessors"]) - 1

    shared = append(vertices, 5126, "VEC3")
    for prim, indices in [(original, road), (primitives[-1], paint)]:
        prim["attributes"]["POSITION"] = shared
        prim["indices"] = append(indices.reshape(-1, 1), 5125, "SCALAR")
    doc["buffers"][0]["byteLength"] = len(data)
    header = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    return (
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(header) + len(data), len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def add_paint(target: Path, folder: Path, reverse=False):
    stage, doc, data = terrain_ir._read(target)
    _require(
        len(doc["meshes"][0]["primitives"]) == 2, "Expected checked road and terrain"
    )
    road, faces = terrain_ir._arrays(doc, data, 0, acr.CODE)
    cols = stage["validation"]["columns"]
    grid = road.reshape(-1, cols, 3)
    with np.load(folder / "mesh.npz") as mesh, np.load(folder / "road.npz") as samples:
        reference = mesh["vertices"].reshape(grid.shape)
        if reverse:
            reference = reference[::-1, ::-1]
        expected = reference[:, :, [0, 2, 1]] * [1, 1, -1] + [0, mesh["origin"][2], 0]
        _require(np.array_equal(grid, expected.astype("<f4")), "Stale road frame")
        cuts = stripe_edges(grid, samples, reverse)
    xyz, tarmac, paint = divide(grid, faces, cuts)
    col = stage["collision"]
    col["triangles"] += len(tarmac) + len(paint) - len(faces)
    col["meshes"][0]["triangles"] = stage["surfaces"][0]["triangles"] = len(tarmac)
    col["meshes"].append(
        {**col["meshes"][0], "gltf_material": PAINT, "triangles": len(paint)}
    )
    stage["surfaces"].append(
        {**stage["surfaces"][0], "code": PAINT, "triangles": len(paint)}
    )
    check = {
        "paint_triangles": len(paint),
        "road_triangles": len(tarmac),
        "added_vertices": len(xyz) - len(road),
        "clipped_rows": [
            int((cuts[:, 0] == 0).sum()),
            int((cuts[:, -1] == cols - 1).sum()),
        ],
        "position_sha256": acr._position_digest(xyz),
    }
    payload = _encode(doc, data, xyz, tarmac, paint)
    with TemporaryDirectory(dir=target) as tmp:
        tmp = Path(tmp)
        (tmp / "collision.glb").write_bytes(payload)
        (tmp / "stage.json").write_text(
            json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
        _, doc2, data2 = terrain_ir._read(tmp)
        v, f = terrain_ir._arrays(doc2, data2, 0, acr.CODE)
        pv, pf = terrain_ir._arrays(doc2, data2, 2, PAINT)
        _require(
            np.array_equal(v, pv)
            and np.array_equal(v, xyz)
            and np.array_equal(v[: len(road)], road),
            "Changed paint positions",
        )
        _require(
            np.array_equal(f, tarmac) and np.array_equal(pf, paint),
            "Changed paint indices",
        )
        check["paired_edges"] = verify_edges(np.vstack([f, pf]), grid.shape[:2])
        stage["validation"]["paint"] = check
        (tmp / "stage.json").write_text(
            json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
        for name in ("collision.glb", "stage.json"):
            (tmp / name).replace(target / name)
    return check


def verify_finish(report: dict) -> dict:
    """Check the builder's baked paint counts and corresponding visual slots."""
    visuals = report.get("cell", {}).get("visuals", {})
    sections = visuals.get("sections", [])
    materials = visuals.get("materials", [])
    _require(
        isinstance(sections, list)
        and isinstance(materials, list)
        and len(sections) == len(materials),
        "Expected matching visual section and material lists",
    )
    for section, material in (
        ("terrain:lining_paint", "MI_lining_paint"),
        ("posts", "MI_posts"),
    ):
        _require(
            sections.count(section) == 1
            and materials[sections.index(section)] == material,
            f"Expected one {section} section using {material}",
        )
    triangles = report.get("baked", {}).get("dr2_triangles_per_material", {}).get(PAINT)
    _require(
        type(triangles) is int and triangles > 0,
        "Missing baked RoadLine triangles",
    )
    # The builder retains a hidden placeholder section when posts are disabled.
    posts = visuals.get("edge_posts")
    _require(
        report.get("options", {}).get("visuals_edge_posts", True) is True
        and type(posts) is int
        and posts > 0
        and posts % 2 == 0,
        "Expected paired roadside posts",
    )
    return {
        "paint_triangles": triangles,
        "paint_material": materials[sections.index("terrain:lining_paint")],
        "edge_posts": posts,
        "post_material": materials[sections.index("posts")],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Check painted road lines and roadside posts in an additive stage report."
    )
    parser.add_argument("report", type=Path)
    data = json.loads(parser.parse_args().report.read_text(encoding="utf-8-sig"))
    print(json.dumps(verify_finish(data), indent=2, allow_nan=False))
