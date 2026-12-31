"""Registered read-only V9 sampling for two private civil verge studies."""

import json
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import art_control as ac
from integrations import growth_limits as gl
from integrations import growth_limits_lawn_sites as lawn
from integrations import growth_limits_parking as parking
from integrations import growth_start as start
from integrations.dash_evidence import ortho_path
from scripts import growth_view as gv
from touge import art_boundary, survey
from touge.acr import _require
from touge.project import sha

HOME = Path(".work/skyline/lab/verge")
V9 = Path(".work/skyline/growth-view/v9")
FILES = {
    "index.json": "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    "surface.json": "816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87",
    "hardstanding.json": "ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521",
}
IMAGES = {
    **parking.IMAGE,
    "08MF7058": "df50ba958ceec6f742afdc0d2cf40c0675d955e2618d3d63a6ccd309c2ef2840",
}
WINDOWS = {"nagao": (250, (-8, 2, 57, 19)), "hakone": (715, (12, 1, 66, 23))}
PIXEL = 0.10


def registered():
    idx, field, pads = [json.loads(gv.checked(V9 / k, pin)) for k, pin in FILES.items()]
    _require(
        all(
            doc["frame"] == gl.FRAME and doc["mesh"] == gv.MESH
            for doc in (idx, field, pads)
        )
        and idx["id"] == "bceeb93f22d4a11d"
        and field["ticket"] == idx["ticket"],
        "Changed verge control",
    )
    return idx, field, pads


def packet(part, folder=gv.SITE):
    path = folder / part["file"]
    raw = gv.checked(path, path.stem)
    data = zlib.decompress(raw) if part["compressed"] else raw
    _require(
        len(raw) == part["bytes"] and len(data) == part["size"], "Corrupt V9 packet"
    )
    return data


def field_values(doc, xy):
    """Bilinear V9 field lookup, including neighbours across tile seams."""
    dim = doc["n"]
    px = xy * dim / doc["cell"] - 0.5
    origin = np.floor(px).astype(int)
    fraction = px - origin
    layers = {tuple(row["xy"]): row for row in doc["cells"]}
    loaded = {}
    out = np.zeros((len(xy), 3))
    for a, b in ((0, 0), (0, 1), (1, 0), (1, 1)):
        query = origin + [a, b]
        weight = (fraction[:, 0] if a else 1 - fraction[:, 0]) * (
            fraction[:, 1] if b else 1 - fraction[:, 1]
        )
        tile = query // dim
        for key in np.unique(tile, axis=0):
            pair = tuple(key)
            if pair not in layers:
                continue
            if pair not in loaded:
                loaded[pair] = np.frombuffer(packet(layers[pair]), "u1").reshape(
                    dim, dim, 3
                )
            mask = np.all(tile == key, axis=1)
            x, y = (query[mask] % dim).T
            out[mask] += loaded[pair][y, x] * weight[mask, None] / 255
    return out


def rectangles(xy, areas):
    on = np.zeros(len(xy), bool)
    for row in areas["areas"]:
        w, h = row["size"]
        a = np.frombuffer(packet(row["packet"]), "u1").reshape(h, w)
        q = np.floor((xy - row["origin"]) / areas["cell"]).astype(int)
        good = ((q >= 0) & (q < [w, h])).all(1)
        on[good] |= a[q[good, 1], q[good, 0]] > 0
    return on


def overlaps(bounds, extent):
    x, y, u, v = bounds
    return extent[0] < u and extent[1] < v and extent[3] > x and extent[4] > y


def triangles(index, bounds, slots=None):
    for row in index["terrain"]:
        if not overlaps(bounds, row["box"]):
            continue
        raw = packet(row)
        offset = 0
        for slot, nv, ni, *box in row["parts"]:
            a = offset + nv * gv.VERTEX.itemsize
            if (slots is None or slot in slots) and overlaps(bounds, box):
                v = np.frombuffer(raw, gv.VERTEX, nv, offset)
                f = np.frombuffer(raw, "<u4", ni, a).reshape(-1, 3)
                _require(np.all(v["slot"] == slot) and f.max() < nv, "V9 part mismatch")
                pos = v["xyz"][f, :2]
                take = ((pos.max(1) > bounds[:2]) & (pos.min(1) < bounds[2:])).all(1)
                if take.any():
                    yield slot, v, f[take]
            offset = a + ni * 4
        _require(offset == len(raw), "V9 part length")


def interpolate(xy, tri):
    """Interpolate XYZ and material shares on displayed, unmodified triangles."""
    plane = sh.polygons(tri[:, :, :2])
    p, t = sh.STRtree(plane).query(sh.points(xy), predicate="within")
    unique = np.bincount(p, minlength=len(xy))[p] == 1
    p, t = p[unique], t[unique]
    v = tri[t]
    diff = v[:, 1:] - v[:, :1]
    matrix = diff[:, :, :2]
    ok = abs(np.linalg.det(matrix)) > 1e-10
    p = p[ok]
    inv = np.linalg.inv(matrix[ok])
    bary = np.einsum("ij,ijk->ik", xy[p] - v[ok, 0, :2], inv)
    out = np.full((len(xy), tri.shape[-1]), np.nan)
    out[p, 2:] = v[ok, 0, 2:] + np.einsum("ij,ijk->ik", bary, diff[ok, :, 2:])
    out[p, :2] = np.einsum("ijk,ik->ij", inv, diff[ok, :, 2])
    return out


def surface(idx, xy, bounds):
    parts = []
    for slot, v, f in triangles(idx, bounds, {1, 12}):
        pts = np.c_[v["xyz"].astype(float), v["bgra"] / 255, np.full(len(v), slot)]
        parts.append(pts[f])
    _require(bool(parts), "Missing terrain")
    return interpolate(xy, np.concatenate(parts))


def support(xy, ground, raised):
    """Class-2 plane and local vegetation indicators with no surface correction."""
    d, j = cKDTree(ground[:, :2]).query(xy, k=32, distance_upper_bound=0.85)
    hit = np.isfinite(d)
    n = hit.sum(1)
    pad = ground[np.where(hit, j, 0)] - np.c_[xy, np.zeros(len(xy))][:, None]
    z = pad[:, :, 2].copy()
    pad[:, :, 2] = 1
    pad *= hit[:, :, None]
    mt = pad.transpose(0, 2, 1)
    cov = mt @ pad
    plane = np.linalg.solve(cov + np.eye(3) * 1.0e-10, mt @ z[:, :, None])[:, :, 0]
    rms = np.sqrt(
        np.square((z - np.einsum("ijk,ik->ij", pad, plane)) * hit).sum(1)
        / np.maximum(1, n)
    )
    sectors = (pad[:, :, 0] > 0) + 2 * (pad[:, :, 1] > 0)
    around = sum(((sectors == q) & hit).any(1) for q in range(4))
    rh, idx = cKDTree(raised[:, :2]).query(xy, k=48, distance_upper_bound=0.78)
    rel = raised[np.where(np.isfinite(rh), idx, 0)] - np.c_[xy, plane[:, 2]][:, None]
    heights = rel[:, :, 2] - np.einsum("ijk,ik->ij", rel[:, :, :2], plane[:, :2])
    low = ((heights >= 0.075) & (heights <= 0.75) & np.isfinite(rh)).sum(1)
    upper = ((heights > 0.75) & (heights < 4.0) & np.isfinite(rh)).sum(1)
    return np.c_[d[:, 0], n, around, np.linalg.det(cov), plane, rms, low, upper]


def measure(name, documents):
    idx, field, pads = documents
    g, box = WINDOWS[name]
    path = ac.path()
    c, b = parking.frame(g, path)
    bounds = sh.transform(sh.box(*box), lambda p: p @ b + c)
    origin, grid = parking.draw_grid(bounds)
    valid = sh.contains_xy(bounds, grid[..., 0], grid[..., 1])
    xy = grid[valid]
    plane = surface(idx, xy, bounds.bounds)
    cloud, classes, codes = lawn.materials(bounds)
    files = []
    for code in codes:
        f = ortho_path(Path("data/processed/skyline"), code)
        _require(sha(f) == IMAGES[code], "Changed ortho")
        files.append(f)
    rgb = survey.orthophoto(files, (xy + ac.ORIGIN[:2])[:, None, :])[:, 0]
    soil = cloud[classes == 2]
    above = cloud[classes == 1]
    _require(len(soil) > 100 and len(above) > 100, "Missing survey")
    lp = np.concatenate([support(part, soil, above) for part in np.array_split(xy, 10)])
    _require(
        sha(start.BENCH) == start.PINS[start.BENCH]
        and sha(start.TIMING) == start.PINS[start.TIMING],
        "Changed hollow reference",
    )
    timing = np.array(json.loads(start.TIMING.read_bytes())["samples"])
    mark = art_boundary.station(np.c_[xy, np.nan_to_num(plane[:, 2])], path)
    timed = np.interp(mark.guide, *timing.T)
    gap, sight, _ = start.hollow(xy)
    return {
        "xy": xy,
        "uv": (xy - c) @ b.T,
        "axis": b,
        "centre": c,
        "origin": origin,
        "valid": valid,
        "plane": plane,
        "lp": lp,
        "rgb": rgb,
        "timed": timed,
        "near": gap,
        "sight": sight,
        "field": field_values(field, xy),
        "parking": rectangles(xy, pads),
        "codes": np.array(codes),
    }


def prepare(folder):
    _require(not folder.exists(), "Fresh survey directory required")
    docs = registered()
    folder.mkdir(parents=True)
    for name in WINDOWS:
        data = measure(name, docs)
        path = folder / (name + ".npz")
        np.savez_compressed(path, **data)
        print(
            name,
            len(data["xy"]),
            data["valid"].shape,
            data["codes"],
            sha(path),
            flush=True,
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="survey")
    label = parser.parse_args().name
    _require(label.isascii() and label.replace("-", "").isalnum(), "Invalid study name")
    prepare(HOME / label)
