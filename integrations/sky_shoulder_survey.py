"""Read-only Detailed verge survey. Local ENU metres, add ORIGIN for FY19 LAS."""

import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_sites as sites
from integrations import sky_verge as verge
from integrations import sky_verge_route as route
from integrations import sky_verge_survey as src
from touge.acr import _require
from touge.project import sha

HOME = Path(".work/skyline/lab/shoulder")
CROP = Path("data/processed/skyline/cloud.json")
SHEETS = "25b92822b72389efa64d39e5ec18c44ae605eb0d88a9f38cbacbe61aaeab3be3"
ORTHO = "5f86eda512debad13bf9d455f65ace74f826b5f9bbbe667d19fcc507fe346b10"
# Avoid cut cells and every duplicate of their vertices, in all modes.
HELD = ("-1_-10", "0_-10", "25_-66")
RIM = np.array([89, 89, 255, 89], "u1")


def meshes(index):
    for cell in index["terrain"]:
        if cell["id"] == "sky":
            continue
        offset = 0
        buf = src.packet(cell)
        for s, n, k, *_ in cell["parts"]:
            corner = offset + n * 28
            if s in (1, 11, 12, 13, 14):
                v = np.frombuffer(buf, src.gv.VERTEX, n, offset)
                t = np.frombuffer(buf, "<u4", k, corner).reshape(-1, 3)
                _require((v["slot"] == s).all() and t.max() < n, "Material register")
                yield s, cell["id"], v.copy(), t.copy()
            offset = corner + k * 4
        _require(offset == len(buf), "Invalid parent packet")


def exact(points, targets):
    """Exact float32 joins only. No across-gap nearest material assignment."""
    d, j = cKDTree(targets).query(points, distance_upper_bound=0.00001)
    return d == 0, j


def register(index):
    rows = list(meshes(index))
    parts = [(key, v, t) for s, key, v, t in rows if s == 12]
    nodes = np.concatenate([v for _, v, _ in parts])
    _require(len(nodes) == 182758 and not nodes["bgra"].any(), "Unexpected weights")
    xyz, ids = np.unique(nodes["xyz"], axis=0, return_inverse=True)
    ids = ids.ravel()
    _require(len(xyz) == 150718 and np.isfinite(xyz).all(), "Changed verge vertices")
    offset = 0
    faces, records = [], {}
    for key, v, t in parts:
        rows_here = ids[offset : offset + len(v)]
        _require(key not in records, "Repeated verge part")
        records[key] = rows_here
        faces.append(rows_here[t])
        offset += len(v)
    mixed = np.concatenate([v for s, _, v, _ in rows if s == 1])
    # Test all neighbours including multiple owners of a cell boundary.
    near, first = exact(mixed["xyz"], xyz)
    rim = np.zeros(len(xyz), bool)
    rim[first[near]] = True
    _require(rim.sum() == 65421 and (mixed["bgra"][near] == RIM).all(), "Changed seam")
    links = []
    at = 0
    for s, _, v, t in rows:
        if s != 1:
            continue
        pairs = t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2) + at
        links.append(first[pairs[near[pairs].all(axis=1)]])
        at += len(v)
    links = np.unique(np.sort(np.vstack(links), axis=1), axis=0)
    edge, dirt = [
        exact(xyz, np.vstack([v["xyz"] for s, _, v, _ in rows if s in slots]))[0]
        for slots in ((11,), (13, 14))
    ]
    held = np.zeros(len(xyz), bool)
    for key in HELD:
        held[records[key]] = True
    return {
        "xyz": xyz,
        "faces": np.vstack(faces),
        "rim": rim,
        "edge": edge,
        "dirt": dirt,
        "held": held,
        "links": links,
    }, records


def aerial(xy):
    """Nearest TFW pixel in the registered sheet. No copying pictures to the viewer."""
    _require(sha(CROP) == SHEETS, "Changed route sheets")
    images = [
        src.ortho_path(CROP.parent, code)
        for code in sorted(json.loads(CROP.read_bytes()))
    ]
    pins = {p.stem: sha(p) for p in images}
    tag = hashlib.sha256(json.dumps(pins, sort_keys=True).encode()).hexdigest()
    _require(tag == ORTHO, "Changed FY19 imagery")
    return src.survey.orthophoto(images, xy[:, None, :])[:, 0]


def probes(xyz):
    grid, field = sites.read_evidence()
    points = xyz.astype(float) + src.ac.ORIGIN
    xy = points[:, :2]
    obs = sites.ground_art.sample(grid, field, xy)
    delta = xy - np.floor(xy) - 0.5
    z = obs["height"] + obs["u"] * delta[:, 0] + obs["v"] * delta[:, 1]
    return {"survey": obs, "dz": points[:, 2] - z, "rgb": aerial(xy)}


def holds(xyz, faces, pads):
    """Reject the whole incident face fan, not just vertices inside a mask."""
    groups = verge.holds()
    route.verify_bounds(groups, pads)
    boxes = sh.union_all([sh.box(*box) for box in route.RESERVES])
    shapes = sh.polygons(xyz[faces, :2].astype(float))
    # Exact narrow road interfaces share the verge boundary. These other slots
    # are never painting targets. Include adjacent slots in the audit instead.
    reserved = sh.dwithin(shapes, boxes, 0.04)
    blocked = np.zeros(len(faces), bool)
    contacts = {}
    for name, tree in groups.items():
        if name in ("road", "edge"):
            continue
        margin = 2 if name in ("event", "gantry", "parking") else 0.04
        take = np.unique(tree.query(shapes, predicate="dwithin", distance=margin)[0])
        blocked[take] = True
        contacts[name] = len(take)
    return {
        "protected": blocked,
        "reserve": reserved,
        "contacts": np.array(json.dumps(contacts, sort_keys=True)),
    }


def measure():
    index, _, pads = src.registered()
    d, _ = register(index)
    xyz = d["xyz"]
    d.update(probes(xyz))
    d.update(holds(xyz, d["faces"], pads))
    path = np.frombuffer(src.packet(index["drive"]), "<f8").reshape(-1, 6)
    station = src.art_boundary.station(xyz, src.ac.path())
    d.update(
        timed=np.interp(station.guide, path[:, 0], path[:, 4]), left=station.left > 0
    )
    return d
