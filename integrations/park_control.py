"""Private, optional Nagao service placement. No game files are read."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, terrain, terrain_ir
from touge.acr import _require
from touge.preview import _rotation
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, utility_spans
from scripts.check_gutters import heights

BUILDER = "a956e4851bda3d8bf821878a00b4a785a4122e81"
SOURCE = "d3a7bc1e3703819eb79768e5e41552cd72d912547b9858495a7836b4c83cd2c6"
TABLE = "ae086dce4efa4223b5c6b25c5aacb381f3bb0dfedd3bc749308e09d12b38bf72"
COLLISION = "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56"
GATES = "bb3f8b4e93db57e37268c76b053a73d6c1f7104c962622620c33279d8f0cdfa9"
# The access road and triangle rim variants leave both pad meshes and the full
# 41 m crop identical, including all intersecting triangles and winding.
SURFACES = (
    "a9b03d5e4f66aed8a0cf78d02fb3277756abc22cea5d83068d582ae568a23615",
    "a2aa7724bc5fb65b885fc2c911ba07d5c205e2055a253fa96263cf0757f76733",
    "ec56da49d4472c018164c05342db47fc1784ca7ea7533d4df4e6f0e4b69df948",
)
GROUND = "render/touge_gutter_surface.glb"
TAG = "touge_park_control_sha256"
STOCK = "MonteCarloServicePark"
TRIAL = "WalesServicePark"
# Target distance from gate zero (metres), bearing and park yaw (degrees).
BASE = [110, 195, 195]
POSE = [430, 195, 0]


def read(path):
    return json.loads(path.read_bytes())


def _digest(*arrays):
    h = hashlib.sha256()
    for array in arrays:
        dtype = "<f4" if array.dtype.kind == "f" else "<u4"
        h.update(np.ascontiguousarray(array, dtype=dtype).tobytes())
    return h.hexdigest()


def _normal(text):
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()


def _display(v, f):
    _require(_digest(v, f) in SURFACES, "Unreviewed service display surface")


def templates(text):
    """Read only the reviewed floor and target summary from the local survey."""
    _require(_normal(text) == TABLE, "Unreviewed service park survey")
    result = {}
    for block in text.split("==== ")[1:]:
        lines = block.splitlines()
        name = lines[0].strip()
        if name not in (STOCK, TRIAL):
            continue
        vals = [
            float(x)
            for x in re.findall(r"-?\d+(?:\.\d+)?", block.strip().splitlines()[-1])
        ]
        target = re.search(
            r"target point \([^)]*, ([-.\d]+)\) yaw ([-.\d]+); floor Z ([-.\d]+)", block
        )
        _require(
            len(vals) == 6 and target and name not in result,
            "Invalid private service survey",
        )
        result[name] = (
            np.array(vals[:4]),
            np.array(vals[4:]),
            *map(float, target.groups()),
        )
    _require(set(result) == {STOCK, TRIAL}, "Missing service template")
    return result


def _world(xy, pl):
    return (np.asarray(xy) - [pl["cx"], pl["cz"]]) @ _rotation(-pl["theta_deg"]) + [
        pl["tx"],
        pl["tz"],
    ]


def placement(g0, template, pose):
    box, origin, *_ = template
    r, bearing, yaw = pose
    x0, x1, y0, y1 = box
    center = g0 + np.array([r, 0]) @ _rotation(bearing)
    rot = _rotation(yaw)
    offset = center - origin @ rot
    outline = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]) @ rot + offset
    pad = sh.Polygon(outline)
    _require(
        pad.is_valid and pad.contains(sh.Point(center)), "Service target outside pad"
    )
    return center, offset, pad


def _mesh(vertices, faces, pl, pad):
    # Crop in world coordinates around the complete blend. Retain faces
    # touching the crop even if no vertex falls inside it.
    xy = _world(vertices[:, [0, 2]].astype(float), pl)
    x0, y0, x1, y1 = pad.bounds
    sample = xy[faces]
    ok = np.all(
        (sample.max(1) >= [x0 - 41, y0 - 41]) & (sample.min(1) <= [x1 + 41, y1 + 41]),
        axis=1,
    )
    ids, tri = np.unique(faces[ok], return_inverse=True)
    return xy[ids], vertices[ids, 1].astype(float) + pl["dy"], tri.reshape(-1, 3)


def _terrain(mesh, pad, samples, level=None):
    xy, z, faces = mesh
    footprint = sh.coverage_union_all(sh.polygons(xy[faces]))
    _require(
        footprint.covers(pad) and footprint.boundary.distance(pad) >= 40,
        "Park transition lacks full terrain support",
    )
    if level is None:
        values = heights(samples, np.c_[xy[:, 0], z, xy[:, 1]], faces)
        _require(np.isfinite(values).all(), "Missing collision samples under park")
        level = float(np.sort(values)[len(values) // 2])
    blend = np.minimum(1, sh.distance(sh.points(xy), pad) / 40)
    delta = (level - 0.03 - z) * (1 - blend * blend * (3 - 2 * blend))
    affected = faces[(np.abs(delta[faces]) > 1e-6).any(1)]
    _require(len(affected) > 0, "Missing park transition")
    hull = sh.convex_hull(sh.multipoints(xy[np.unique(affected)]))
    return {
        "level_m": level,
        "cut_m": float(-delta.min()),
        "fill_m": float(delta.max()),
        "moved": int((abs(delta) > 1e-4).sum()),
    }, hull


def _positions(gates, st):
    return np.column_stack(
        [np.interp(st, gates[:, 0], axis) for axis in gates[:, 1:].T]
    )


def sightlines(track, eyes, hull, *, stock=False):
    """Test approach in plan, including all triangles touched by leveling."""
    stations = np.arange(0, 301, 5)
    xy = _positions(track, stations)
    direction = _positions(track, stations + 4) - _positions(
        track, np.maximum(0, stations - 4)
    )
    unit = direction / np.linalg.norm(direction, axis=1)[:, None]
    normal = unit[:, [1, 0]] * [1, -1]
    cones = sh.polygons(
        np.stack([xy, xy + 1500 * (unit + normal), xy + 1500 * (unit - normal)], axis=1)
    )
    _require(
        not sh.intersects(cones, hull).any(),
        "Service grading enters a launch sightline",
    )
    _require(
        len(eyes) == 93 and np.isfinite(eyes).all(), "Unverified service replay layout"
    )
    distance = sh.distance(sh.points(eyes), hull).min()
    _require(distance > 10, "Service grading near a replay camera")
    # All three early eyes must see through the entire first 460 m without
    # crossing any changed terrain in plan. This also covers the optional cuts.
    road = _positions(track, np.arange(0, 461, 0.5))
    envelope = sh.convex_hull(sh.multipoints(np.vstack([road, eyes[:3]])))
    _require(
        envelope.distance(hull) > (0.25 if stock else 2),
        "Service grading enters approach replay rays",
    )
    return float(distance)


def inventory(stage, plan, pl, hull, *, stock=False):
    obj = stage["objects"]
    inst = obj["instances"]
    _require(
        all(i["transform"]["matrix"] is None for i in inst),
        "Unknown park object transform",
    )
    roots = np.array([i["transform"]["position"] for i in inst])
    posts = np.array([i["position"] for i in plan["posts"]])
    _require(
        len(posts) == plan["count"] > 0 and plan["width_m"] == 0.15,
        "Unsupported marker envelope",
    )
    gap = sh.distance(
        sh.points(_world(np.vstack([roots, posts])[:, [0, 2]], pl)), hull
    ).min()
    _require(
        gap > (0.25 if stock else 1), "Service grading near a marker or object origin"
    )
    for include in (False, True):
        selection = utility_spans._selection(obj, utility=include)
        if not selection:
            continue
        q = np.vstack(list(utility_spans._quads(selection)))
        strips = sh.convex_hull(sh.multipoints(_world(q[:, :, [0, 2]], pl)))
        _require(
            sh.distance(strips, hull).min() > 1,
            "Service grading near roadside geometry",
        )
    return float(gap)


def survey(folder, markers, pl, template, pose, eyes):
    """Independent registration and checks on both physical and compact meshes."""
    _require(
        sha(folder / "collision.glb") == COLLISION
        and pl["theta_deg"] == 66
        and pl["ground_offset_m"] == 0,
        "Different stage collision or rotation",
    )
    stage, doc, data = terrain_ir._read(folder)
    plan = read(markers)
    gates = stage["gates"]
    gate = np.array(
        [[g[key] for key in ("crossing", "left", "right")] for g in gates], float
    )
    _require(
        stage["id"] == "skyline"
        and stage["direction"] == "forwards"
        and plan["stage_sha256"] == sha(folder / "stage.json")
        and _digest(gate) == GATES,
        "Unregistered service route or markers",
    )
    g = _world(gate[:, :, [0, 2]], pl)
    center, offset, pad = placement(g[0, 0], template, pose)
    world = pl["world"]
    bounds = sh.box(world["min_x"], world["min_z"], world["max_x"], world["max_z"])
    _require(
        bounds.contains(pad) and bounds.boundary.distance(pad) > 40,
        "Service blend outside physics",
    )
    gap = sh.distance(sh.points(g.reshape(-1, 2)), pad).min()
    coords = terrain_ir._arrays(doc, data, 0, acr.CODE)[0]
    meta = stage["validation"]
    grid = coords[: (meta["gate_rows"][-1] + 1) * meta["columns"]].reshape(
        -1, meta["columns"], 3
    )
    pavement = sh.Polygon(_world(terrain.perimeter(grid)[:, [0, 2]], pl))
    _require(
        pavement.is_valid and gap >= 50 and pavement.distance(pad) >= 50,
        "Service pad too close to gate or pavement",
    )
    v, f = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    vv, ff = terrain_ir._arrays(*apron.glb(folder / GROUND), 1, terrain_ir.GRASS)
    _display(vv, ff)
    x0, x1, y0, y1 = template[0]
    samples = (
        np.array(np.meshgrid(np.arange(x0, x1, 10), np.arange(y0, y1, 10)))
        .reshape(2, -1)
        .T
    )
    samples = samples @ _rotation(pose[2]) + offset
    physics, a = _terrain(_mesh(v, f, pl, pad), pad, samples)
    visible, b = _terrain(_mesh(vv, ff, pl, pad), pad, samples, physics["level_m"])
    hull = sh.convex_hull(sh.union(a, b))
    _require(
        bounds.contains(hull) and pavement.distance(hull) > 0.25,
        "Affected service faces touch world edge or road",
    )
    track = np.c_[[g["distance"] for g in gates], g[:, 0]]
    camera = sightlines(track, eyes, hull, stock=pose == BASE)
    objects = inventory(stage, plan, pl, hull, stock=pose == BASE)
    return {
        "first_gate": g[0, 0].tolist(),
        "target": center.tolist(),
        "origin": offset.tolist(),
        "physics": physics,
        "display": visible,
        "samples": len(samples),
        "gate_m": float(gap),
        "road_m": pavement.distance(pad),
        "object_m": objects,
        "camera_m": camera,
        "changed_to_road_m": pavement.distance(hull),
    }


def _eyes(report):
    cameras = report["cell"]["replay_cameras"]
    _require(
        len(cameras["cameras"]) == cameras["count"] == 93, "Incomplete replay inventory"
    )
    return np.array([c["location"] for c in cameras["cameras"]])[:, :2] / 100


def _close(a, b, tol=0.006):
    return np.allclose(a, b, rtol=0, atol=tol)


def confirm(report, template, pose, check, token=None):
    """Require the real streamed location, transform and earthwork readback."""
    park = report["service_park"]
    state = park["placement"]
    visuals = report["cell"]["visuals"]
    inventory = visuals["objects"]
    box, _, target_z, heading, floor = template
    z = check["physics"]["level_m"]
    placed = inventory["by_reference"]["service_park_pad"]
    _require(
        report["stage"] == "skyline"
        and pose in (BASE, POSE)
        and park["level"] == "/Game/Levels/" + (STOCK if pose == BASE else TRIAL)
        and park.get(TAG) == token
        and bool(token) == (pose == POSE)
        and "LevelStreamingAlwaysLoaded" in park["streaming_export"]
        and park["host_park_hidden"]["actors"] > 0
        and inventory["service_park"].startswith(
            "0 instances left out on the pad, 0 moved "
        )
        and report["baked"]["dr2_cropped"] == 0
        and report["baked"]["dr2_triangles"] == 4746359,
        "Unverified park level, collision or object movement",
    )
    _require(
        state["yaw_deg"] == pose[2]
        and state["from_first_gate_m"] == pose[0]
        and state["blend_m"] == 40
        and state["clearance_from_road_m"] == 50
        and _close(placed, [pose[2], *check["origin"], z, *box], 0.002)
        and _close(state["pad_z_m"], z)
        and f"({check['samples']} samples)" in state["ground_over_pad_m"],
        "Inconsistent service pad transform",
    )
    target = [*check["target"], z + target_z - floor]
    for key, point in (
        ("target_point_m", target),
        ("translation_m", [*check["origin"], z - floor]),
    ):
        _require(
            _close([float(n) for n in state[key].split(",")], point, 0.021),
            "Incorrect service park target or translation",
        )
    _require(len(park["target_points"]) == 3, "Wrong service target count")
    for label in (
        "ServiceParkTargetPoint",
        "BC_RefuelZoneTargetPoint_C",
        "BC_MusicTargetPoint_C",
    ):
        rows = [v for v in park["target_points"] if v.startswith(label + ":")]
        match = len(rows) == 1 and re.search(r"-> \(([^)]+)\) yaw ([-.\d]+)", rows[0])
        _require(match, "Missing relocated service, refuel or music target")
        xyz = np.array([float(n) for n in match[1].split(",")])
        local = (xyz[:2] - check["origin"]) @ _rotation(-pose[2])
        _require(
            len(xyz) == 3
            and np.isfinite(xyz).all()
            and np.all((local >= box[::2] - 0.1) & (local <= box[1::2] + 0.1)),
            "Relocated service target outside pad",
        )
        if label == "ServiceParkTargetPoint":
            _require(
                _close(xyz, target, 0.07)
                and abs((float(match[2]) - heading - pose[2] + 180) % 360 - 180)
                <= 0.51,
                "Wrong service actor position or yaw",
            )
    actual = report["baked"]["service_park_pad"]
    parsed = re.match(
        r"(\d+) vertices .*cut up to ([.\d]+) m, fill up to ([.\d]+) m", actual
    )
    physics = check["physics"]
    _require(
        parsed
        and int(parsed[1]) == physics["moved"]
        and _close(
            [float(parsed[2]), float(parsed[3])],
            [physics["cut_m"], physics["fill_m"]],
            0.003,
        )
        and visuals.get("service_park_pad"),
        "Changed service grading",
    )


def inputs(manifest, table):
    paths = read(manifest)
    _require(
        paths["upstream"] == BUILDER
        and paths["slim_markers"]
        and paths["gutters"]
        and "park_control" not in paths,
        "Expected a stock service control",
    )
    report = manifest.parent / paths["report"]
    folder = manifest.parent / paths["prepared"]
    markers = manifest.parent / paths["markers"]
    data = read(report)
    registration = templates(table.read_text("utf8"))
    _require(
        sha(folder / "collision.glb") == COLLISION
        and sha(folder / GROUND)
        == data["cell"]["visuals"]["touge_gutter_surface_sha256"],
        "Changed control meshes",
    )
    spec = {
        "version": 1,
        "builder": BUILDER,
        "control": str(manifest.resolve()),
        "control_sha256": sha(manifest),
        "table": str(table.resolve()),
        "table_sha256": TABLE,
        "report_sha256": sha(report),
        "stage_sha256": sha(folder / "stage.json"),
        "markers_sha256": sha(markers),
        "park": TRIAL,
        "pose": POSE,
    }
    return spec, data, registration, folder, markers


def _limits(before, after):
    for layer in ("physics", "display"):
        old, new = before[layer], after[layer]
        _require(
            new["cut_m"] < min(old["cut_m"], 28)
            and new["fill_m"] < min(old["fill_m"], 40)
            and new["moved"] < old["moved"],
            "Candidate does not reduce service grading",
        )


def create(manifest, table, output):
    spec, report, reg, folder, markers = inputs(manifest, table)
    eyes = _eyes(report)
    before = survey(folder, markers, report["placement"], reg[STOCK], BASE, eyes)
    confirm(report, reg[STOCK], BASE, before)
    after = survey(folder, markers, report["placement"], reg[TRIAL], POSE, eyes)
    _limits(before, after)
    with output.open("x", encoding="utf8") as out:
        json.dump(
            {**spec, "original": before, "candidate": after},
            out,
            indent=2,
            allow_nan=False,
        )
    return after


def _load(path):
    plan = read(path)
    spec, report, reg, _, _ = inputs(Path(plan["control"]), Path(plan["table"]))
    _require(
        {k: v for k, v in plan.items() if k not in ("original", "candidate")} == spec,
        "Edited service plan or changed control",
    )
    confirm(report, reg[STOCK], BASE, plan["original"])
    return plan, report, reg[TRIAL]


def check(path, folder, markers, actual=None):
    plan, control, template = _load(path)
    pl = control["placement"]
    eyes = _eyes(control)
    if actual is not None:
        _require(
            actual["placement"] == pl
            and actual["cell"]["visuals"]["touge_gutter_surface_sha256"]
            == sha(folder / GROUND),
            "Changed stage placement or display",
        )
        eyes = _eyes(actual)
    elif (folder / "replay/cameras.json").exists():
        override = read(folder / "replay/cameras.json")
        eyes = _world(
            np.array([v["position"] for v in override["cameras"]])[:, [0, 2]], pl
        )
    result = survey(folder, markers, pl, template, POSE, eyes)
    # Additional registered plants and authored replay eyes may change the
    # closest distances. Always check the live inventory against the bounds.
    for k, v in plan["candidate"].items():
        if k not in ("object_m", "camera_m"):
            _require(result[k] == v, "Changed candidate service geometry")
    _require(set(result) == set(plan["candidate"]), "Incomplete candidate checks")
    _limits(plan["original"], result)
    if actual is not None:
        confirm(actual, template, POSE, result, sha(path))
    return result, template


def adapt(text, check, template, digest):
    """Restrict the existing selector to one reviewed grid cell. Keep its rejection path."""
    _require(
        _normal(text) == SOURCE and re.fullmatch("[a-f0-9]{64}", digest),
        "Unknown service park selector or plan",
    )
    box, point, *_ = template
    vals = [*box, *point, *check["first_gate"]]
    _require(
        len(vals) == 8 and np.isfinite(vals).all(), "Invalid planned park coordinates"
    )
    fields = ("bx0", "bx1", "by0", "by1", "tp.X", "tp.Y", "g0.X", "g0.Y")
    conditions = " && ".join(
        f"Math.Abs({k} - ({float(v)!r})) < 0.001"
        for k, v in zip(fields, vals, strict=True)
    )
    r, b, y = POSE
    level = float(check["physics"]["level_m"])
    _require(np.isfinite(level), "Invalid planned park height")
    for key, extra in [
        (
            "double need = BlendM + ClearanceM;",
            (
                f'\n        if (!(park == "{TRIAL}" && need == 50 && {conditions}))\n'
                '            throw new InvalidDataException("Different service template or gate frame");'
            ),
        ),
        (
            "double yaw = yi * 15;",
            f"\n                    if (r != {r} || fi != {b // 15} || yi != {y // 15}) continue;",
        ),
        (
            "double tz = padZ - floorZ;",
            (
                f"\n        if (!(heights.Count == {int(check['samples'])} && Math.Abs(padZ - ({level!r})) < 0.002))\n"
                '            throw new InvalidDataException("Unregistered service ground");\n'
                f'        report["{TAG}"] = "{digest}";'
            ),
        ),
    ]:
        _require(text.count(key) == 1, "Ambiguous service park hook")
        text = text.replace(key, key + extra)
    return text


def patch(project, folder, markers, control):
    _require(
        project.parent.parent.parent.name == "touge-vista-src",
        "Private builder copy required",
    )
    path = project.with_name("ServicePark.cs")
    digest = sha(control)
    result, template = check(control, folder, markers)
    code = adapt(path.read_text("utf8"), result, template, digest)
    _require(sha(control) == digest, "Changed service control")
    path.write_text(code, encoding="utf8")


def review(manifest, paths, report):
    park = report.get("service_park", {})
    if "park_control" in paths or "park_control_sha256" in paths or TAG in park:
        plan = manifest.parent / paths["park_control"]
        _require(
            sha(plan) == paths.get("park_control_sha256") == park.get(TAG),
            "Park control manifest mismatch",
        )
        check(
            plan,
            manifest.parent / paths["prepared"],
            manifest.parent / paths["markers"],
            report,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan"])
    parser.add_argument("control", type=Path)
    parser.add_argument("table", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print("Service review", create(args.control, args.table, args.output))
