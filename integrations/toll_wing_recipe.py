"""Rebuild the optional Hakone wing selection from the registered B43 meshes.

The station axes are forward and left in the horizontal survey grid (metres).
Only residual grass may be split, with weights on each ordered source face.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation
from shapely.affinity import affine_transform

from integrations import apron, stage_preview, toll_checks, toll_paving, verge_sites
from touge import acr, project, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

SHA256 = "ffbd7bf0e6ccb50a3db904acaa3eb3d0317fa29780c44a6cb4ace159eb425bf1"
MODEL_SHA256 = "d68d7b56655b40f686236095419945f65604a38e2e5d01e7777748ac7073f859"
FRAME_SHA256 = "e139c023001583880d94646227356b1aaa6c6a21e410a849a8922e76e981d2c2"
ARCHIVE_SHA256 = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
# The reviewed frame has an 18.88 m wing centred 7.76 m to the right.
# Terminate under the 216 mm wall, 40 mm beyond its centre line.
TIP, WALL = 9.44, 7.80
INSIDE = sh.box(-TIP, -7.652, TIP, -5)


def _read(path, digest):
    raw = path.read_bytes()
    _require(
        hashlib.sha256(raw).hexdigest() == digest, f"Changed wing input {path.name}"
    )
    return json.loads(raw)


def _ids(ranges):
    return np.concatenate([np.arange(a, b) for a, b in ranges])


def _mask(v):
    """End the cuts on existing edge vertices just past the wall tips."""
    local = v[
        (v[:, :, 0].min(1) < 11)
        & (v[:, :, 0].max(1) > -11)
        & (v[:, :, 1].max(1) > -8)
        & (v[:, :, 1].min(1) < -6)
    ]
    xy, inv = np.unique(local.reshape(-1, 2), axis=0, return_inverse=True)
    faces = inv.reshape(-1, 3)
    edge = np.stack((faces, np.roll(faces, 1, axis=1)), axis=2).reshape(-1, 2)
    pair, count = np.unique(np.sort(edge, axis=1), axis=0, return_counts=True)
    border = xy[np.unique(pair[count == 1])]
    lip = border[(border[:, 1] > -7.55) & (border[:, 1] < -6.7)]

    def end(sign):
        candidates = lip[lip[:, 0] * sign >= TIP]
        _require(len(candidates) > 0, "Missing Hakone paving lip")
        anchor = candidates[0 if sign > 0 else -1]
        foot = np.array([sign * TIP, -WALL])
        _require(abs(anchor[0] - foot[0]) < 0.1, "Hakone wing tip missed its anchor")
        return foot + (WALL - 6) * (anchor - foot) / (anchor[1] + WALL)

    return sh.Polygon([end(-1), (-TIP, -WALL), (TIP, -WALL), end(1)])


def _twice_area(v):
    u, w = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
    return u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]


def _split(uv, mask):
    """Clip in station space, preserving face order and winding in both materials."""
    faces = sh.polygons(uv)
    take = np.flatnonzero(sh.area(sh.intersection(faces, mask)) > 1.0e-10)
    corners, owner, paved = [], [], []
    for i, face in enumerate(faces[take]):
        for finish, piece in ((True, face & mask), (False, face - mask)):
            if piece.area < 1.0e-10:
                continue
            for tri in sh.get_parts(sh.constrained_delaunay_triangles(piece)):
                if tri.area >= 1.0e-10:
                    corners.append(tri.exterior.coords[:3])
                    owner.append(i)
                    paved.append(finish)
    _require(len(owner) > 0, "Empty Hakone wing cut")
    xy = np.asarray(corners)
    row = np.array(owner)
    pieces = uv[take][row]
    reverse = _twice_area(xy) * _twice_area(pieces) < 0
    xy[reverse] = xy[reverse, ::-1, :]
    _require(
        np.all(_twice_area(xy) * _twice_area(pieces) > 0)
        and np.allclose(
            np.bincount(row, abs(_twice_area(xy)), minlength=len(take)),
            abs(_twice_area(uv[take])),
            rtol=1.0e-6,
            atol=5.0e-10,
        ),
        "Incomplete or degenerate wing partition",
    )
    offsets = (xy - pieces[:, :1]) @ np.linalg.inv(pieces[:, 1:] - pieces[:, :1])
    weights = np.concatenate([1 - offsets.sum(2, keepdims=True), offsets], axis=2)
    weights[abs(weights) < 1e-8] = 0
    weights[abs(weights - 1) < 1e-8] = 1
    _require(
        np.all(weights >= 0) and np.allclose(weights.sum(2), 1, atol=1e-7, rtol=0),
        "Wing escaped its parent plane",
    )
    return take, row, weights, np.array(paved)


def _boundary(xyz):
    """Cancel opposite edges at actual binary32 positions, without a tolerance."""
    pairs = Counter(
        (tuple(a), tuple(b))
        for tri in xyz
        for a, b in zip(tri, np.roll(tri, -1, axis=0), strict=True)
    )
    _require(
        all(n == 1 and a != b for (a, b), n in pairs.items()), "Repeated wing edge"
    )
    return {(a, b) for a, b in pairs if (b, a) not in pairs}


def _geometry(prior, row, weights):
    """Evaluate the ordered IR triangles. The engine rounds in its own frame."""
    before = prior[row]
    after = (weights @ before).astype("<f4").astype(float)
    before_edges = _boundary(prior)
    original = set(map(tuple, prior.reshape(-1, 3)))
    output = set(map(tuple, after.reshape(-1, 3)))
    _require(
        original <= output and before_edges == _boundary(after),
        "Wing perimeter or vertex changed",
    )
    normal = np.cross(before[:, 1] - before[:, 0], before[:, 2] - before[:, 0])
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    delta = abs(((after - before[:, :1]) * normal[:, None, :]).sum(2)).max()
    _require(
        delta < 0.00005
        and np.all(
            _twice_area(after[:, :, [0, 2]]) * _twice_area(before[:, :, [0, 2]]) > 0
        ),
        "Reversed or displaced wing face",
    )
    stats = {
        "stationary_vertices": len(original),
        "new_vertices": len(output - original),
        "outer_edges": len(before_edges),
        "min_edge_m": float(
            np.linalg.norm(after - np.roll(after, 1, axis=1), axis=2).min()
        ),
        "max_plane_error_m": float(delta),
        "extra_triangles": len(row) - len(prior),
        "transfer_ground": len(prior),
    }
    return after, stats


def _kerb(stage, origin):
    boxes = []
    for item in stage["objects"]["instances"]:
        if item.get("id") in ("touge_plaza_0064", "touge_plaza_0066"):
            t = item["transform"]
            line = stage["objects"]["templates"][item["template"]]["acr_strip"]["line"]
            pts = Rotation.from_quat(t["rotation"]).apply(line) + t["position"]
            boxes.append(sh.Polygon(pts[:, [0, 2]] * [1, -1] + origin[:2]))
    _require(len(boxes) == 2, "Expected both exit kerbs")
    return boxes


def _rows(ground, surface, row, paved, weights):
    for j, (g, s) in enumerate(zip(ground, surface, strict=True)):
        at = np.flatnonzero(row == j)
        item = {"surface": int(s), "ground": int(g)}
        if len(at) == 1:
            _require(
                paved[at[0]] and np.all(np.sort(weights[at[0]], axis=1) == [0, 0, 1]),
                "Partial whole-face transfer",
            )
        else:
            item["pieces"] = [[int(paved[i]), weights[i].tolist()] for i in at]
        yield item


def _register(prepared, preview, stations):
    """Read the original display controls independently of the optional output."""
    scene = _read(preview / "index.json", ARCHIVE_SHA256)
    model = _read(stations / "index.json", MODEL_SHA256)
    review = _read(
        preview.parent.parent / "toll-paving.json", toll_paving.REVIEW_SHA256
    )
    station = model["stations"]["hakone"]
    parent = review["inputs"]
    _require(
        all(
            project.sha(prepared / k) == scene["hashes"][k] == v
            for k, v in parent.items()
        )
        and model["archive_sha256"] == ARCHIVE_SHA256
        and scene["origin"] == model["origin"] == review["origin"]
        and scene["frame"] == model["frame"] == review["frame"]
        and project.sha(stations / "toll_hakone_frame.bin") == FRAME_SHA256,
        "Unexpected paving, frame, display or collision parent",
    )
    return scene, model, review, station


def generate(prepared: Path, preview: Path, stations: Path) -> bytes:
    """Return a separate immutable selection for B43 with the Hakone station.

    Pass the unchanged IR parent, history/b43 and the toll-models directory.
    The original toll-paving.json lives beside the history directory.
    """
    scene, model, review, station = _register(prepared, preview, stations)
    origin = np.array(scene["origin"])
    centre = origin + station["origin"]
    basis = np.array([station["forward"], station["left"]])

    def local(poly):
        return affine_transform(poly, [*basis[0], *basis[1], *(-basis @ centre[:2])])

    frame, indices = verge_sites._mesh(stations, station, "toll_hakone_frame")
    low = frame[indices] + origin
    frame = sh.union_all(
        toll_checks.project(low[(low[:, :, 2] - centre[2]).min(1) < 3.5])
    )
    region = sh.box(*frame.buffer(4).bounds)
    ground = verge_sites._mesh(preview, scene, "ground")
    ids, faces = toll_paving._local(ground, region, origin)
    keep = (
        (sh.area(faces) > 0)
        & sh.intersects(faces, region)
        & ~np.isin(ids, _ids(review["ground"]))
    )
    ids = ids[keep]
    grass = local(sh.union_all(faces[keep]))
    xyz = ground[0][ground[1][ids]]
    uv = (xyz[:, :, :2] + origin[:2] - centre[:2]) @ basis.T
    mask = _mask(uv)
    take, row, weights, paved = _split(uv, mask)
    _require(
        len(take) == 756 and len(row) == 1056 and paved.sum() == 850,
        "Unexpected wing counts",
    )

    stage = json.loads((prepared / "stage.json").read_bytes())
    surface = apron.glb(prepared / toll_paving.SURFACE)
    points, triangles = terrain_ir._arrays(*surface, 1, terrain_ir.GRASS)
    enu = stage_preview.local(points, origin[2]).astype("<f4")
    choice = toll_paving.match_faces(enu, triangles, xyz[take])
    _require(
        not np.intersect1d(choice, _ids(review["surface"])).size,
        "Wing overlaps island paving",
    )
    after, stats = _geometry(points[triangles[choice]].astype(float), row, weights)
    # The registered extended GLB keeps the entire compact road grid first.
    road, _ = terrain_ir._arrays(*surface, 0, acr.CODE)
    columns = stage["validation"]["columns"]
    edge = perimeter(road[: 16_990 * columns].reshape(16_990, columns, 3))
    deck = local(sh.Polygon(edge[:, [0, 2]] * [1, -1] + origin[:2]) & region)
    caps = sh.union_all([local(box) for box in _kerb(stage, origin)])
    prior = sh.union_all(sh.polygons(uv[take]))
    cut_uv = (after[:, :, [0, 2]] * [1, -1] + origin[:2] - centre[:2]) @ basis.T
    extension = sh.union_all(sh.polygons(cut_uv[paved]))
    remaining = (grass - prior) | sh.union_all(sh.polygons(cut_uv[~paved]))
    _require(
        (remaining & INSIDE).area < 1e-7
        and (remaining & extension).area < 1e-7
        and (extension - sh.box(-9.537, -7.801, 9.537, -6.8)).area < 1e-7
        and caps.distance(prior) > 13
        and extension.distance(deck) > 10,
        "Wing crossed the verge, lane or kerb, or left interior grass",
    )
    stats.update(
        out_apron=int(paved.sum()),
        out_grass=int((~paved).sum()),
        extended_m2=extension.area,
        grass_seen_in_plan=((grass & INSIDE) - local(frame)).area,
        protected_kerb_m=caps.distance(prior),
        deck_m=extension.distance(deck),
    )
    plan = {
        "schema": "touge/private-hakone-wing/1",
        "status": "optional study only",
        "frame": scene["frame"],
        "origin": scene["origin"],
        "axes": "IR X east, Y survey elevation, Z south. Metres. Absolute height datum unchanged.",
        "parent": review["inputs"],
        "layers": review["layers"],
        "prior_paving_sha256": toll_paving.REVIEW_SHA256,
        "model_manifest_sha256": MODEL_SHA256,
        "footprint_sha256": model["footprints_sha256"],
        "crop_local_uv_m": list(mask.exterior.coords),
        "notes": (
            "Only when the new Hakone frame is present after the baseline paving. "
            "No original vertex removal. Child triangles follow the parent's ordered indices. "
            "Interpolate coefficients on each face in double then emit float32. "
            "1=apron, 0=remaining ground."
        ),
        "preserved_collision_sha256": review["inputs"]["collision.glb"],
        "stats": stats,
        "rows": list(_rows(ids[take], choice, row, paved, weights)),
    }
    raw = (
        json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    _require(hashlib.sha256(raw).hexdigest() == SHA256, "Changed Hakone wing recipe")
    return raw
