"""Local event-scenery survey on the archived two-gate packed mesh.

Build local analysis files with python -m integrations.event_ground.
load("start").query((east, north), (forward_e, forward_n), length, width)
checks a particular footprint in local B43 EN metres, original survey Z.
No placement, asset or build is written by the survey.
"""

import argparse
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation

from integrations import stage_preview, sward_field, toll_grass, toll_kerb
from touge import terrain_ir
from touge.acr import _require
from touge.project import sha

ROOT = Path(".work/skyline/event-ground")
SITE = Path("site/generated/projects/skyline")
PREVIEW = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
FIELD = "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"
TIMING = "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc"
# Section boundaries from the original packed trial, relative to visual export 882.
OFFSETS = (
    21,
    340,
    80663593,
    150470307,
    151514528,
    151514847,
    155124432,
    180850599,
    185906482,
    185949823,
    186740172,
    186892129,
    226799710,
    255240636,
    262703948,
    265361226,
    266197549,
    266198410,
    266372839,
    266384900,
    266800917,
    266934930,
    267179791,
    267201804,
    267261417,
    267394214,
    267422947,
    268020022,
    268028275,
    268057008,
    268081645,
    269603370,
    290300967,
    293774916,
    296825313,
    306271198,
    310838635,
    310852618,
    311169855,
    334763166,
)
LAYERS = {
    "surface": (1, 5, 7, 12, 13, 14, 19, 36),
    "road": (2, 6, 9, 10, 11),
    "drain": (8,),
    "cable": (31, 34),
    "wall": (30, 32, 33),
    "marker": (3, 16, 17, 18),
    "structure": (20, 22, 23, 24, 25, 26, 27, 28, 29, 35),
    "grove": (15,),
}
SIZES = {"person": (0.8, 0.8, 2.0), "tent": (3.0, 3.0, 3.0), "car": (5.0, 2.5, 2.0)}
_BOUNDS = {
    "start": (-30, 40),
    "finish": (-40, 40),
    "stop": (90, 140),
    "layby": (10920, 10990),
}


def _windows(timing):
    finish = timing["length_m"]
    axis = np.asarray(timing["samples"])
    return {
        k: np.interp(v, *axis.T)
        if k == "layby"
        else np.array(v) + (0 if k == "start" else finish)
        for k, v in _BOUNDS.items()
    }


def _position(ue):
    """Undo the reviewed placement of a packed XYZ centimetre record."""
    p = toll_kerb.PLACEMENT
    a = math.radians(p["theta_deg"])
    c, s = math.cos(a), math.sin(a)
    x, y, z = (ue / 100).T
    x = x - p["tx"]
    y = y - p["tz"]
    return np.column_stack(
        (c * x - s * y + p["cx"], -(s * x + c * y + p["cz"]), z - p["dy"])
    )


def _section(raw):
    """Position fields from this writer's variable-length ProcMesh records."""
    _require(
        raw[:3] == bytes.fromhex("800b08") and raw[-2:] == b"\1\1",
        "Changed section flags",
    )
    count = struct.unpack_from("<I", raw, 3)[0]
    offset = 7
    xyz = np.empty((count, 3))
    # Zero masks suppress missing UV channels. Full four-channel records omit the mask.
    read = struct.Struct("<3d").unpack_from
    for i in range(count):
        if raw[offset] == 0:
            xyz[i] = read(raw, offset + 2)
            offset += 145
        else:
            mask = raw[offset + 2]
            xyz[i] = read(raw, offset + 3)
            offset += 146 - 16 * mask.bit_count()
    n = struct.unpack_from("<I", raw, offset)[0]
    _require(
        n % 3 == 0 and offset + 4 + n * 4 + 50 == len(raw) and np.isfinite(xyz).all(),
        "Bad visual section length",
    )
    idx = np.frombuffer(raw, "<u4", count=n, offset=offset + 4).reshape(-1, 3).copy()
    _require(idx.max() < count, "Invalid packed vertex reference")
    return _position(xyz), idx


def _crop(output, boxes, key, points, faces):
    """Retain full triangles intersecting each study box, including broad faces."""
    for start in range(0, len(faces), 65536):
        batch = faces[start : start + 65536]
        tri = points[batch, :2]
        lo = tri.min(1)
        hi = tri.max(1)
        for name, (a, b) in boxes.items():
            hit = (lo <= b).all(1) & (hi >= a).all(1)
            if hit.any():
                output[name].setdefault(key, []).append(points[batch[hit]])


def _terrain(output, boxes, folder):
    with toll_grass._read(folder) as (data, index):
        base, _, table, _, _ = toll_grass._cell(data, index, 1866)
        off, n, _ = table[882]
        with memoryview(data)[base + off : base + off + n] as export:
            _require(
                hashlib.sha256(export).hexdigest() == toll_grass.TOLL_MESH,
                "Unregistered packed terrain",
            )
            for key, slots in LAYERS.items():
                for i in slots:
                    with export[OFFSETS[i] : OFFSETS[i + 1]] as section:
                        xyz, faces = _section(section)
                    _crop(output, boxes, key, xyz, faces)
                    if i == 7:
                        _crop(output, boxes, "apron", xyz, faces)


def _sward():
    """Conservative horizontal reach and actual highest vertex of all three LODs."""
    doc = sward_field.pinned(sward_field.OUTPUT / "field.json", FIELD)
    models, _ = sward_field.load_models()
    out = []
    for name, lods in models.items():
        rows = np.array(
            [
                sward_field.row(item)
                for item in doc["instances"]
                if item["template"] == "touge_susuki_" + name.lower()
            ]
        )
        verts = np.vstack([lod["pos"] for lod in lods]) / 100
        for chunk in np.array_split(rows, 12):
            frame = Rotation.from_quat(chunk[:, 3:7]).as_matrix()
            xyz = (chunk[:, None, 7:] * verts) @ frame.transpose(0, 2, 1)
            radius = np.linalg.norm(xyz[:, :, :2], axis=2).max(1) + 0.015
            out.append(np.c_[chunk[:, :3], radius, xyz[:, :, 2].max(1) + 0.015])
    return np.vstack(out)


def _plants(preview):
    z = preview["origin"][2]
    result = {}
    for key, source in [("trees", preview["trees"]), ("brush", preview["cover"])]:
        a = np.array(source)
        result[key] = np.c_[a[:, :2], a[:, 2] + z, a[:, 4], a[:, 3]]
    result["sward"] = _sward()
    return result


def prepare():
    preview = sward_field.pinned(SITE / "history/b43/index.json", PREVIEW)
    timing = sward_field.pinned(SITE / "timing.json", TIMING)
    reg = gf_read(toll_grass.TICKET)
    stage_dir = Path(reg["stage"])
    _require(
        sha(stage_dir / "stage.json")
        == timing["stage_sha256"]
        == preview["hashes"]["stage.json"]
        and sha(stage_dir / "collision.glb")
        == timing["collision_sha256"]
        == preview["hashes"]["collision.glb"],
        "Wrong physical or clock register",
    )
    stage, doc, payload = terrain_ir._read(stage_dir)
    mesh_file = Path("data/processed/skyline/mesh.npz")
    _require(sha(mesh_file) == preview["hashes"]["mesh.npz"], "Different road path")
    with np.load(mesh_file) as mesh:
        path, finish = stage_preview.station_path(stage, mesh)
    _require(abs(finish - timing["length_m"]) < 1e-6, "Different flying finish")
    road, _ = terrain_ir._arrays(doc, payload, 0, "TSD+")
    grid = road[: len(path) * stage["validation"]["columns"]].reshape(len(path), -1, 3)
    left = grid[:, -1, ::2] * [1, -1]
    right = grid[:, 0, ::2] * [1, -1]
    stations = np.c_[path[:, 0], path[:, 1:3], left, right]
    limits = _windows(timing)
    output = {}
    boxes = {}
    for name, (a, b) in limits.items():
        span = stations[(path[:, 0] >= a - 10) & (path[:, 0] <= b + 10)]
        boxes[name] = np.array([span[:, 1:3].min(0) - 36, span[:, 1:3].max(0) + 36])
        output[name] = {"path": [span]}
    ground, faces = terrain_ir._arrays(doc, payload, 1, terrain_ir.GRASS)
    _crop(output, boxes, "physical", ground[:, [0, 2, 1]] * [1, -1, 1], faces)
    del ground, faces, road, grid, payload
    _terrain(output, boxes, Path(reg["work"]) / "acr/additive/dist")
    roots = _plants(preview)
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, arrays in output.items():
        a, b = boxes[name]
        table = {k: np.concatenate(v) for k, v in arrays.items()}
        for key, plants in roots.items():
            keep = (plants[:, :2] >= a - 12).all(1) & (plants[:, :2] <= b + 12).all(1)
            table[key] = plants[keep]
        table.update(
            bounds=boxes[name],
            limits=limits[name],
            origin=preview["origin"],
            finish=finish,
            clock=timing["samples"],
        )
        file = ROOT / f"{name}.npz"
        np.savez(file, **table)
        print(
            name,
            {
                k: len(v)
                for k, v in table.items()
                if k in LAYERS or k in roots or k == "physical"
            },
            flush=True,
        )
    (ROOT / "register.json").write_text(
        json.dumps({name: sha(ROOT / f"{name}.npz") for name in limits})
    )


def gf_read(path):
    return json.loads(path.read_bytes())


# Clearance beyond an actor's complete footprint, in horizontal metres. These
# are conservative review thresholds for this route, not safety standards.
BUFFERS = {
    "road": 0.8,
    "cable": 0.4,
    "wall": 0.25,
    "marker": 0.35,
    "structure": 0.35,
    "drain": 0.25,
    "grove": 0.25,
    "gates": 0.4,
    "trees": 0.25,
    "brush": 0.15,
    "sward": 0.1,
}
PLANTS = ("trees", "brush", "sward")


def _boxes(xy, forward, length, width):
    left = np.column_stack((-forward[:, 1], forward[:, 0]))
    return (
        xy[:, None]
        + 0.5 * length * forward[:, None] * np.array([-1, 1, 1, -1])[None, :, None]
        + 0.5 * width * left[:, None] * np.array([-1, -1, 1, 1])[None, :, None]
    )


class Surface:
    """Non-vertical support triangles. Do not interpolate through empty space."""

    def __init__(self, triangles):
        a, b, c = triangles.transpose(1, 0, 2)
        norm = np.cross(b - a, c - a)
        select = np.abs(norm[:, 2]) > 1e-10
        self.orig = a[select]
        self.grad = -norm[select, :2] / norm[select, 2, None]
        self.polys = sh.polygons(triangles[select, :, :2])
        self.index = sh.STRtree(self.polys)

    def z(self, xy, index):
        p = self.orig[index]
        return p[:, 2] + ((xy - p[:, :2]) * self.grad[index]).sum(1)

    def sample(self, xy):
        pts = np.reshape(xy, (-1, 2))
        z = np.full(len(pts), -np.inf)
        k, i = self.index.query(sh.points(pts), predicate="intersects")
        np.maximum.at(z, k, self.z(pts[k], i))
        return z.reshape(xy.shape[:-1])

    def contact(self, shape, xy):
        ids = self.index.query(shape, predicate="intersects")
        clipped = sh.intersection(self.polys[ids], shape)
        area = sh.area(clipped)
        active = area > 1e-10
        pieces = clipped[active]
        ids = ids[active]
        covered = sh.area(sh.union_all(pieces))
        data = {
            "uncovered_m2": max(0.0, float(shape.area - covered)),
            "overlap_m2": max(0.0, float(area.sum() - covered)),
        }
        if not len(ids):
            return data, None
        pos, k = sh.get_coordinates(pieces, return_index=True)
        z = self.z(pos, ids[k])
        center = float(self.sample(xy.reshape(1, 2))[0])
        gradients = self.grad[ids]
        planes = np.column_stack([pos - xy, np.ones(len(pos))])
        plane = np.linalg.lstsq(planes, z, rcond=None)[0]
        data.update(
            triangles=len(ids),
            z_m=center if math.isfinite(center) else None,
            min_m=float(z.min()),
            max_m=float(z.max()),
            relief_m=float(np.ptp(z)),
            slope_deg=math.degrees(math.atan(np.linalg.norm(plane[:2]))),
            max_facet_deg=math.degrees(
                math.atan(np.linalg.norm(gradients, axis=1).max())
            ),
            max_error_m=float(abs(z - planes @ plane).max()),
            dz_denu=plane[:2].tolist(),
        )
        return data, (pieces, ids)


def _differences(render, visual, collision, physical):
    """Bound exact height differences on every overlapping pair of planes.

    On each clipped polygon the difference is linear, attaining extrema at
    vertices, including interior intersections of visual and collision edges.
    """
    if not visual or not physical:
        return None
    a, ids = visual
    b, jds = physical
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    overlay = sh.intersection(a[i], b[j])
    active = sh.area(overlay) > 1e-11
    xy, k = sh.get_coordinates(overlay[active], return_index=True)
    if not len(xy):
        return None
    za = render.z(xy, ids[i[active][k]])
    zb = collision.z(xy, jds[j[active][k]])
    return float(abs(za - zb).max())


class Ground:
    def __init__(self, data):
        self.data = data
        self.surface = Surface(data["surface"])
        self.physical = Surface(data["physical"])
        self.path = data["path"]
        self.index = {}
        for key in BUFFERS:
            if key in PLANTS:
                plants = data.get(key)
                if plants is None or not len(plants):
                    continue
                # Inflate to circumscribe a disc even at the middle of an edge.
                shapes = sh.buffer(
                    sh.points(plants[:, :2]),
                    plants[:, 3] / math.cos(math.pi / 32),
                    quad_segs=8,
                )
            elif key == "gates":
                gates = []
                for timed in (0, float(data["finish"])):
                    if self.path[0, 0] <= timed <= self.path[-1, 0]:
                        row = self.path[np.argmin(abs(self.path[:, 0] - timed))]
                        gates.append(
                            sh.buffer(sh.linestrings(row[3:7].reshape(2, 2)), 2.25)
                        )
                if not gates:
                    continue
                shapes = gates
            elif key in data:
                shapes = sh.convex_hull(sh.multipoints(data[key][:, :, :2]))
            else:
                continue
            self.index[key] = sh.STRtree(shapes)
        self.apron = (
            sh.STRtree(sh.polygons(data["apron"][:, :, :2]))
            if "apron" in data
            else None
        )

    def pose(self, timed, side, offset):
        """A local centre beyond one drivable edge, tangent and road centre."""
        path = self.path
        t = np.asarray(timed)
        _require(
            side in ("left", "right")
            and t.min() >= path[0, 0]
            and t.max() <= path[-1, 0],
            "Outside survey path",
        )
        pos = np.stack([np.interp(t, path[:, 0], v) for v in path[:, 1:].T], axis=-1)
        normal = pos[..., 2:4] - pos[..., 4:6]
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        edge = pos[..., 2:4] if side == "left" else pos[..., 4:6]
        point = edge + normal * np.asarray(offset)[..., None] * (
            1 if side == "left" else -1
        )
        return point, normal[..., ::-1] * [1, -1], pos[..., :2]

    def clearance(self, shapes):
        info = {}
        for key, index in self.index.items():
            (a, b), dist = index.query_nearest(
                shapes, return_distance=True, all_matches=False
            )
            _require(np.array_equal(a, np.arange(len(shapes))), "Incomplete clearance")
            info[key] = dist, b
        return info

    def station(self, xy):
        p = self.path
        diff = np.diff(p[:, 1:3], axis=0)
        t = (((xy - p[:-1, 1:3]) * diff).sum(1) / (diff * diff).sum(1)).clip(0, 1)
        i = np.argmin(np.linalg.norm((xy - p[:-1, 1:3]) - diff * t[:, None], axis=1))
        b = p[i] * (1 - t[i]) + p[i + 1] * t[i]
        n = b[3:5] - b[5:7]
        n /= np.linalg.norm(n)
        lateral = float((xy - b[1:3]) @ n)
        side = "left" if lateral >= 0 else "right"
        edge = b[3:5] if side == "left" else b[5:7]
        guide, clock = self.data["clock"].T
        return {
            "timed_m": float(b[0]),
            "guide_m": float(np.interp(b[0], clock, guide)),
            "side": side,
            "lateral_left_m": lateral,
            "edge_offset_m": float(abs(lateral) - np.linalg.norm(edge - b[1:3])),
        }

    def reference(self, key, pivot, yaw, *, pad=0.0):
        """Stock reference footprint from local EN pivot and Stage IR yaw radians.

        Uses the full asymmetric bounds, including the original local pivot
        shift. Apply additional padding for moving limbs or fitted tilt.
        """
        from integrations.event_assets import bounds

        xmin, xmax, ymin, ymax, zmin, zmax = bounds(key)
        pivot = np.asarray(pivot, dtype=float)
        _require(
            pivot.shape == (2,)
            and math.isfinite(pad)
            and pad >= 0
            and math.isfinite(yaw),
            "Invalid pose",
        )
        x_axis = np.array([math.cos(yaw), math.sin(yaw)])
        south = np.array([x_axis[1], -x_axis[0]])
        centre = pivot + (xmin + xmax) * 0.5 * x_axis + (zmin + zmax) * 0.5 * south
        result = self.query(
            centre, x_axis, xmax - xmin + 2 * pad, zmax - zmin + 2 * pad, ymax - ymin
        )
        result.update(
            reference=key, pivot_m=pivot.tolist(), yaw_rad=yaw, base_offset_m=ymin
        )
        return result

    def query(self, xy, forward, length, width, height=2.0):
        """Exact footprint in metres. Use local EN XY, not Unreal cm or survey XY.

        The height range describes ground, not a fitted actor transform. Stock
        asset bind poses, animations and pivot offsets require a separate check.
        """
        xy = np.asarray(xy, dtype=float)
        direction = np.asarray(forward, dtype=float)
        _require(
            xy.shape == direction.shape == (2,)
            and np.isfinite([xy, direction]).all()
            and np.isfinite([length, width, height]).all()
            and min(length, width, height) > 0
            and np.linalg.norm(direction) > 1e-10,
            "Invalid footprint",
        )
        direction = direction / np.linalg.norm(direction)
        box = _boxes(xy[None], direction[None], length, width)[0]
        lo, hi = self.data["bounds"]
        _require(
            (box >= lo + 5).all() and (box <= hi - 5).all(), "Outside survey window"
        )
        shape = sh.polygons(box)
        info = self.clearance([shape])
        gaps = {k: float(v[0][0]) for k, v in info.items()}
        reasons = [k for k, d in gaps.items() if d < BUFFERS[k]]
        ground, ga = self.surface.contact(shape, xy)
        base, gb = self.physical.contact(shape, xy)
        mismatch = _differences(self.surface, ga, self.physical, gb)
        for name, record in (("ground", ground), ("physical", base)):
            if record["uncovered_m2"] > 1e-6 or record.get("z_m") is None:
                reasons.append(name + " gap")
            if record["overlap_m2"] > 1e-5:
                reasons.append(name + " overlap")
        if mismatch is None or mismatch > 0.03:
            reasons.append("physics mismatch")
        if ga:
            if ground["slope_deg"] > (10 if max(length, width) <= 1 else 6):
                reasons.append("slope")
            if ground["max_facet_deg"] > 25:
                reasons.append("steep facet")
            if ground["max_error_m"] > 0.045:
                reasons.append("irregular ground")
        plants = {}
        for name in PLANTS:
            if name in info:
                row = self.data[name][info[name][1][0]]
                plants[name] = {
                    "root_enz_m": row[:3].tolist(),
                    "radius_m": float(row[3]),
                    "height_m": float(row[4]),
                }
        station = self.station(xy)
        if station["edge_offset_m"] + math.hypot(length, width) * 0.5 > 10:
            reasons.append("outer boundary review")
        return dict(
            **station,
            xy_m=xy.tolist(),
            forward=direction.tolist(),
            size_m=[length, width, height],
            ground_m=ground.get("z_m"),
            physical_m=base.get("z_m"),
            ground=ground,
            physical=base,
            max_mismatch_m=mismatch,
            gaps_m=gaps,
            nearby_plants=plants,
            apron=bool(
                self.apron and len(self.apron.query(shape, predicate="intersects"))
            ),
            ok=not reasons,
            reasons=reasons,
        )


def load(window):
    """Load one pinned local cache produced by prepare()."""
    _require(window in _BOUNDS, "Unknown event window")
    path = ROOT / f"{window}.npz"
    _require(
        gf_read(ROOT / "register.json")[window] == sha(path), "Changed event cache"
    )
    with np.load(path) as data:
        return Ground(dict(data))


def _screen(g, side, kind, sizes=SIZES):
    """Sample a road-aligned search grid and refine ten separated sites.

    Reject only evident failures in the first pass. The corner-height test
    follows the slope and plane-error limits. For broad meshes, actual
    discrepancies may be greater in the interior, hence the full second pass.
    """
    length, width, height = sizes[kind]
    a, b = g.data["limits"]
    stations = np.linspace(a, b, math.ceil(b - a) + 1)
    offsets = np.arange(0.75 + width / 2, 10, 0.5)
    t = np.repeat(stations, len(offsets))
    d = np.tile(offsets, len(stations))
    xy, forward, _ = g.pose(t, side, d)
    corners = _boxes(xy, forward, length, width)
    samples = np.concatenate([corners, xy[:, None]], axis=1)
    shapes = sh.polygons(corners)
    z = g.surface.sample(samples)
    p = g.physical.sample(samples)
    failed = {"no support": ~(np.isfinite(z).all(1) & np.isfinite(p).all(1))}
    with np.errstate(invalid="ignore"):
        mismatch = abs(z - p).max(1)
        relief = np.ptp(z, axis=1)
    failed["physics mismatch"] = mismatch > 0.03
    diag = math.hypot(length, width)
    failed["outer boundary review"] = d + diag / 2 > 10
    failed["slope or irregularity"] = (
        relief
        > diag * math.tan(math.radians(10 if max(length, width) <= 1 else 6)) + 0.09
    )
    for key, (distance, _) in g.clearance(shapes).items():
        failed[key] = distance < BUFFERS[key]
    reasons = Counter({k: int(v.sum()) for k, v in failed.items()})
    valid = np.flatnonzero(~np.any(np.array(list(failed.values())), axis=0))
    score = relief / diag + mismatch + 0.003 * abs(d - 3)
    targets = valid[score[valid].argsort()]
    sites = []
    near = []
    checked = 0
    for i in targets:
        if any(abs(t[i] - s["sample_timed_m"]) < max(length + 1, 3) for s in sites):
            continue
        checked += 1
        item = g.query(xy[i], forward[i], length, width, height)
        item.update(sample_timed_m=float(t[i]), sample_offset_m=float(d[i]))
        if item["ok"]:
            sites.append(item)
            if len(sites) >= 10:
                break
        else:
            reasons.update(item["reasons"])
            near.append(item)
    if not sites and len(near) < 3:
        hits = np.sum(np.array(list(failed.values())), axis=0)
        for i in np.argsort(hits + np.minimum(np.nan_to_num(score, nan=1), 0.9)):
            if any(abs(t[i] - s["sample_timed_m"]) < max(length, 3) for s in near):
                continue
            item = g.query(xy[i], forward[i], length, width, height)
            item.update(sample_timed_m=float(t[i]), sample_offset_m=float(d[i]))
            if item["ok"]:
                sites.append(item)
                continue
            near.append(item)
            if len(near) >= 3:
                break
    near.sort(key=lambda item: (len(item["reasons"]), item["max_mismatch_m"] or 1))
    return {
        "searched": len(t),
        "prefiltered": len(targets),
        "refined": checked,
        "rejections": dict(reasons),
        "candidates": sites,
        "holds": near[:3],
    }


def survey(*, references=False):
    sizes = SIZES
    if references:
        from integrations.event_assets import bounds

        sizes = {}
        for key in ("canopy", "security_car", "suv", "van", "desk", "timer", "barrier"):
            xmin, xmax, ymin, ymax, zmin, zmax = bounds(key)
            sizes[key] = (xmax - xmin, zmax - zmin, ymax - ymin)
    result = {
        "schema": 1,
        "units": "Local stage east and north, absolute survey Z in metres",
        "control_mesh": toll_grass.TOLL_MESH,
        "sward_field": FIELD,
        "geometry": gf_read(ROOT / "register.json"),
        "buffers_m": BUFFERS,
        "sizes_m": sizes,
        "windows": {},
        "limits": [
            "Survey uses visible packed ground and original stage collision. No cooked physics replay.",
            "Object clearance is in plan. Vegetation uses full-height cylinders from measured or preview bounds.",
            "A gate reservation and 10 m edge cap are review margins. Other event actors are not in this survey.",
            "Search checks road-aligned samples. Empty results do not rule out other angles or smaller props.",
            "No movement, wind, parked vehicle suspension or stock actor pivot adjustments included.",
        ],
    }
    for key in _BOUNDS:
        g = load(key)
        sites = {}
        for side in ["left"] if key == "layby" else ["left", "right"]:
            sites[side] = {}
            for kind in sizes:
                block = _screen(g, side, kind, sizes)
                print(
                    key,
                    side,
                    kind,
                    block["prefiltered"],
                    block["refined"],
                    len(block["candidates"]),
                    [round(v["timed_m"], 1) for v in block["candidates"][:4]],
                    flush=True,
                )
                sites[side][kind] = block
        result["windows"][key] = {
            "timed_m": g.data["limits"].tolist(),
            "sites": sites,
            "layers": {
                k: len(g.data[k])
                for k in (*LAYERS, *PLANTS, "physical", "apron")
                if k in g.data
            },
        }
    file = "references.json" if references else "survey.json"
    (ROOT / file).write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--cached",
        action="store_true",
        help="Reuse the registered local survey windows",
    )
    cli.add_argument(
        "--references",
        action="store_true",
        help="Use measured static local stock bounds",
    )
    args = cli.parse_args()
    if not args.cached:
        prepare()
    survey(references=args.references)
