"""Private Stage IR replay override for a reviewed utility span. No game writes."""

import hashlib
import json
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.optimize import least_squares

from integrations import apron, drive_clearance, utility_spans
from scripts.check_gutters import heights
from touge import acr, project, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
CAMERAS = Path("replay/cameras.json")
OFFSETS = (0.0, -1.45, 1.45)


def _read(file):
    return json.loads(file.read_bytes())


def _profile(name):
    file = ROOT / "routes" / (name + ".utility-camera.toml")
    cfg = tomllib.loads(file.read_text("utf8"))
    _require(
        project.sha(ROOT / "routes" / (name + ".utility.toml"))
        == cfg["utility_sha256"],
        "Changed utility register for replay",
    )
    return cfg, project.sha(file)


def _axis(stage):
    centers = np.array(stage["centreline"], float)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centers, axis=0), axis=1))]
    gates = np.array([g["distance"] for g in stage["gates"]])
    _require(
        len(gates) == len(arc)
        and gates[0] == 0
        and np.all(np.diff(arc) > 0)
        and np.all(np.diff(gates) > 0),
        "Invalid replay stations",
    )
    return centers, arc, gates


def _track(centers, arc, s):
    return np.column_stack([np.interp(s, arc, x) for x in centers.T])


def _right(centers, arc, s):
    i = np.clip(np.searchsorted(arc, s, side="right") - 1, 0, len(arc) - 2)
    d = centers[i + 1] - centers[i]
    side = np.c_[-d[:, 2], np.zeros(len(d)), d[:, 0]]
    return side / np.linalg.norm(side, axis=1)[:, None]


def plan(stage, report, cfg):
    """Keep other poses. from_m in a report is spline distance, not IR gate distance."""
    data = report["cell"]["replay_cameras"]
    old = data["cameras"]
    eyes = drive_clearance.replay_cameras(report)
    centers, arc, gates = _axis(stage)
    stamp = {
        "rows": [(c["from_m"], c["at_m"], c["side"]) for c in old],
        "eyes": eyes.round(5).tolist(),
    }
    _require(
        data["from_ir"] is False
        and stage["id"] == report["stage"]
        and abs(report["cell"]["dr2_centre_length_m"] - arc[-1]) < 1e-4
        and utility_spans._digest(stamp) == cfg["camera_sha256"]
        and utility_spans._digest([stage["centreline"], stage["gates"]])
        == cfg["route_sha256"],
        "Unknown or already authored replay control",
    )
    j = cfg["camera"]
    _require(0 < j < len(old) - 2, "Invalid replay index")
    anchor = np.array([c["at_m"] for c in old])
    # The pinned default divides the gate polyline into equal sections,
    # then maps each start to spline space. Invert via the original sections.
    starts = np.arange(len(old), dtype=float) * arc[-1] / len(old)
    starts[j : j + 2] = cfg["handover_m"]
    _require(
        np.all(starts < anchor)
        and np.all(anchor < np.r_[starts[1:], arc[-1]])
        and np.all(np.diff(starts) > 60),
        "Overlapping replay handovers",
    )
    at = anchor[j : j + 1]
    eyes[j] = (
        _track(centers, arc, at)
        + _right(centers, arc, at) * cfg["right_m"]
        + [0, cfg["height_m"], 0]
    )[0]
    rows = [
        {
            "from_m": float(np.interp(starts[k], arc, gates)),
            "at_m": float(np.interp(anchor[k], arc, gates)),
            "side": "right" if k == j else r["side"],
            "position": eyes[k].tolist(),
        }
        for k, r in enumerate(old)
    ]
    return {"schema": "replay_cameras/1", "cameras": rows}


def _free(source, target):
    for directory in (source, target):
        parent = directory / CAMERAS.parent
        _require(
            not parent.is_symlink()
            and not parent.is_junction()
            and not (directory / CAMERAS).exists()
            and not (directory / CAMERAS).is_symlink(),
            "Preserve existing user replay cameras",
        )
        _require(
            not any(directory.glob("variants/*/replay/cameras.json")),
            "Preserve existing user replay cameras in variants",
        )


def _placement(stage, doc, data, eye):
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    ground, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    meta = stage["validation"]
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    grid = road[:count].reshape(-1, meta["columns"], 3)
    surface = sh.Polygon(perimeter(grid)[:, [0, 2]])
    xz = np.array(eye)[[0, 2]]
    gap = surface.distance(sh.Point(xz))
    local = np.linalg.norm(ground[:, [0, 2]] - xz, axis=1) < 16
    z = heights(xz[None, :], ground, faces[local[faces].any(1)])[0]
    _require(
        surface.is_valid and 2 <= gap <= 15 and 1.5 <= eye[1] - z <= 5,
        "Replay lens lacks pavement or terrain clearance",
    )
    return {"edge_m": round(gap, 4), "height_m": round(float(eye[1] - z), 4)}


def fit_shaft(cfg, pts):
    """Recheck the last support below the lowest wire, independently of the road."""
    target = cfg["terminal"]
    pole = cfg["pole"][cfg["last_drawn_pole"]]
    old = np.array(pole["foot"])[:2]
    new = np.array(target["foot"])
    sample = pts[np.linalg.norm(pts[:, :2] - old, axis=1) < 0.34]
    ground = sample[sample[:, 3] == 2, 2]
    _require(
        len(ground) >= 2 and abs(np.median(ground) - new[2]) < 0.003,
        "Terminal shaft ground disagreement",
    )
    high = sample[
        (sample[:, 3] == 1)
        & (sample[:, 2] > new[2] + 1.2)
        & (sample[:, 2] < new[2] + 5.4)
    ]
    utility_spans._hits(high, cfg["flights"], target["fit_hits"], 8)

    def residual(v):
        return np.linalg.norm(high[:, :2] - old - v[:2], axis=1) - v[2]

    fit = least_squares(
        residual,
        [0, 0, 0.15],
        bounds=([-0.2, -0.2, 0.05], [0.2, 0.2, 0.26]),
        loss="soft_l1",
        f_scale=0.025,
    )
    _require(
        fit.success
        and np.linalg.norm(old + fit.x[:2] - new[:2]) < 0.003
        and fit.x[2] <= target["radius_m"] <= fit.x[2] + 0.005
        and np.median(abs(fit.fun)) < 0.03,
        "Changed terminal shaft fit",
    )
    near = sample[(sample[:, 3] == 1) & (sample[:, 2] > new[2] + 0.8)]
    matches = pts[
        (np.linalg.norm(pts[:, :2] - new[:2], axis=1) < 0.29)
        & (pts[:, 3] == 1)
        & (pts[:, 2] > new[2] + 0.8)
    ]
    utility_spans._hits(matches, cfg["flights"], target["hits"], 8)
    _require(
        abs(near[:, 2].max() - pole["cap_m"]) < 0.05
        and len(np.unique(np.floor(matches[:, 2] - new[2]))) >= 9,
        "Terminal shaft height mismatch",
    )
    return {
        "radius_m": round(float(fit.x[2]), 4),
        "median_error_m": round(float(np.median(abs(fit.fun))), 4),
    }


def install(source, target, folder, control):
    """After coping and before planting. Never replace a pre-existing camera file."""
    _free(source, target)
    paths = _read(control)
    prior = control.parent / paths["prepared"]
    report = control.parent / paths["report"]
    cfg, digest = _profile(folder.name)
    stage, doc, data = terrain_ir._read(target)
    _require(
        paths["upstream"] == cfg["upstream"]
        and not (prior / CAMERAS).exists()
        and stage["id"] == folder.name
        and stage["direction"] == "forwards"
        and project.sha(prior / "collision.glb")
        == cfg["collision_sha256"]
        == project.sha(target / "collision.glb"),
        "Mismatched utility camera control",
    )
    data0 = _read(report)
    _baseline(_read(prior / "stage.json"), cfg)
    selected = plan(stage, data0, cfg)
    contents = (json.dumps(selected, indent=2, allow_nan=False) + "\n").encode()
    item = {
        "profile_sha256": digest,
        "control_sha256": project.sha(control),
        "plan_sha256": hashlib.sha256(contents).hexdigest(),
        "last_drawn_pole": cfg["last_drawn_pole"],
        "terminal": cfg["terminal"],
        "original_starts": [
            v["from_m"] for v in data0["cell"]["replay_cameras"]["cameras"]
        ],
        "placement": _placement(
            stage, doc, data, selected["cameras"][cfg["camera"]]["position"]
        ),
    }
    result = utility_spans.add_utility(target, folder, camera=item)
    _require(result["enabled"], "Missing utility geometry")
    file = target / CAMERAS
    file.parent.mkdir(exist_ok=True)
    with file.open("xb") as out:
        out.write(contents)
    return result


def verify_poses(stage, report, selected, info, cfg):
    """Bind all positions, anchors and handovers, including unchanged cameras."""
    data = report["cell"]["replay_cameras"]
    eyes = drive_clearance.replay_cameras(report)
    planned = selected["cameras"]
    rows = data["cameras"]
    _centers, arc, gates = _axis(stage)
    _require(
        selected["schema"] == "replay_cameras/1"
        and data["from_ir"] is True
        and len(rows) == len(planned) == len(info["original_starts"])
        and [v["side"] for v in rows] == [v["side"] for v in planned]
        and np.allclose(eyes, [v["position"] for v in planned], atol=0.001, rtol=0)
        and np.allclose(
            [v["at_m"] for v in rows],
            np.interp([v["at_m"] for v in planned], gates, arc),
            atol=0.001,
            rtol=0,
        ),
        "Lost or changed replay camera",
    )
    starts = np.interp([v["from_m"] for v in planned], gates, arc)
    actual = np.array([v["from_m"] for v in rows])
    j = cfg["camera"]
    before = np.asarray(info["original_starts"])
    untouched = np.ones(len(rows), bool)
    untouched[j : j + 2] = False
    # Bound the coordinate conversion error to 0.5 m on the new handovers.
    edited = actual[j : j + 2]
    _require(
        np.allclose(actual[untouched], before[untouched], atol=0.001, rtol=0)
        and np.allclose(starts[j : j + 2], cfg["handover_m"], atol=0.001, rtol=0)
        and np.allclose(edited, cfg["handover_m"], atol=0.5, rtol=0)
        and np.all(np.diff(actual) > 0),
        "Edited replay handover",
    )
    return eyes, starts


def _baseline(stage, cfg):
    expected = cfg["baseline"]
    selection = utility_spans._selection(stage["objects"], utility=False)
    target = selection.pop(expected["name"], None)
    _require(
        target is not None and utility_spans._digest(target) == expected["sha256"],
        "Changed baseline replay blocker",
    )
    return selection, next(utility_spans._quads({expected["name"]: target}))


def obstacles(prepared, stage, report, markers, cfg, bounds):
    """Actual compact road, displayed ground and double-sided strip and marker proxies."""
    from integrations import skyline_preview

    low, high = bounds
    parts = []

    def add(v, f):
        # Use entire face bounds, including a face that spans the box without
        # any of its vertices inside the box.
        xz = v[:, [0, 2]]
        near = np.all(
            (xz[f].max(axis=1) >= low - 0.01) & (xz[f].min(axis=1) <= high + 0.01),
            axis=1,
        )
        parts.append(v[f[near]])

    compact = prepared / "render/touge_surface.glb"
    _require(
        compact.is_file()
        and project.sha(compact) == report["cell"]["visuals"]["touge_surface_sha256"],
        "Stale replay road",
    )
    add(*terrain_ir._arrays(*apron.glb(compact), 0, acr.CODE))
    ground = next(
        (
            prepared / "render" / name
            for name in ("touge_gutter_surface.glb", "touge_apron_surface.glb")
            if (prepared / "render" / name).is_file()
        ),
        compact,
    )
    add(*terrain_ir._arrays(*apron.glb(ground), 1, terrain_ir.GRASS))
    other, baseline = _baseline(stage, cfg)
    for selection in (other, utility_spans._selection(stage["objects"])):
        quads = np.vstack(list(utility_spans._quads(selection)))
        add(
            quads.reshape(-1, 3),
            (
                np.arange(len(quads))[:, None, None] * 4
                + np.array([[0, 1, 2], [0, 2, 3]])
            ).reshape(-1, 3),
        )
    _require(markers is not None, "Replay sweep needs registered marker geometry")
    boxes, f = skyline_preview.marker_geometry(
        stage,
        markers,
        project.sha(prepared / "stage.json"),
        0,
        report["placement"]["theta_deg"],
        report["cell"]["visuals"],
    )
    add(boxes[:, [0, 2, 1]] * [1, 1, -1], f)
    return np.vstack(parts), baseline[:, [[0, 1, 2], [0, 2, 3]]].reshape(-1, 3, 3)


def _tree(xyz):
    xy = xyz[:, :, [0, 2]]
    return sh.STRtree(sh.box(*(xy.min(1) - 0.0001).T, *(xy.max(1) + 0.0001).T))


def _blocked(eye, targets, tree, xyz):
    """Ray-segment / triangle intersection, both faces, using plan bounds only to prune."""

    def dot(a, b):
        return np.einsum("ij,ij->i", a, b)

    hit = np.zeros(len(targets), bool)
    for start in range(0, len(targets), 128):
        rays = targets[start : start + 128] - eye
        # Short segments keep the spatial query small on oblique sightlines.
        n = int(np.linalg.norm(rays, axis=1).max() / 4) + 1
        lines = eye + np.linspace(0, 1, n + 1)[None, :, None] * rays[:, None, :]
        pairs = np.stack([lines[:, :-1], lines[:, 1:]], axis=2).reshape(-1, 2, 3)
        i, j = tree.query(sh.linestrings(pairs[:, :, [0, 2]]))
        a, b, c = xyz[j].transpose(1, 0, 2)
        d = rays[i // n]
        u, v = b - a, c - a
        h = np.cross(d, v)
        det = dot(h, u)
        q = eye - a
        k = np.cross(q, u)
        with np.errstate(divide="ignore", invalid="ignore"):
            x, y, z = dot(h, q) / det, dot(k, d) / det, dot(k, v) / det
        ok = (
            (abs(det) > 1e-9)
            & (z > 1e-5)
            & (z < 1 - 1e-5)
            & (x >= 0)
            & (y >= 0)
            & (x + y <= 1)
        )
        hit[start + i[ok] // n] = True
    return hit


def sweep(stage, eyes, starts, cfg, load):
    """Three target lines at 20 cm intervals in the three affected active windows."""
    centers, arc, _ = _axis(stage)
    first = arc[stage["timing"][0]["gate"]]
    j = cfg["camera"]
    requests = []
    for k in range(j - 1, j + 2):
        low = max(starts[k], first)
        high = starts[k + 1]
        s = np.linspace(low, high, int(np.ceil((high - low) / 0.20)) + 1)
        for offset in OFFSETS:
            # Bank and crown are taken from the corresponding gate edge.
            side = "right" if offset >= 0 else "left"
            edge = np.asarray([g[side] for g in stage["gates"]])
            slope = (edge[:, 1] - centers[:, 1]) / np.linalg.norm(
                (edge - centers)[:, [0, 2]], axis=1
            )
            targets = _track(centers, arc, s) + offset * _right(centers, arc, s)
            targets[:, 1] += 0.75 + abs(offset) * np.interp(s, arc, slope)
            requests.append((k, offset, s, targets))
    points = np.vstack([np.vstack([eyes[k], targets]) for k, _, _, targets in requests])
    xyz, original = load((points[:, [0, 2]].min(0), points[:, [0, 2]].max(0)))
    tree = _tree(xyz)
    old_tree = _tree(original)
    warnings = []
    poles = sh.points(np.asarray(stage["validation"]["utility"]["roots"])[:, [0, 2]])
    margin = np.inf
    for k, offset, s, targets in requests:
        visited = sh.linestrings(
            np.stack([np.broadcast_to(eyes[k], targets.shape), targets], axis=1)[
                :, :, [0, 2]
            ]
        )
        gap = sh.distance(visited[:, None], poles).min() - cfg["terminal"]["radius_m"]
        margin = min(margin, gap)
        _require(gap >= 0.50, f"Pole in replay window {k}, offset {offset} m")
        hit = _blocked(eyes[k], targets, tree, xyz)
        if hit.any():
            raise ValueError(
                f"Blocked replay window {k} at {s[hit][0]:.2f} m, offset {offset} m"
            )
        original_hits = s[_blocked(eyes[k], targets, old_tree, original)]
        if len(original_hits):
            _require(
                any(
                    k == idx
                    and offset == off
                    and lo <= original_hits[0]
                    and original_hits[-1] <= hi
                    and k == j + 1
                    and lo > k * arc[-1] / len(eyes)
                    for idx, off, lo, hi in cfg["baseline"]["windows"]
                ),
                "Unexpected baseline replay obstruction",
            )
            warnings.append(
                {
                    "template": cfg["baseline"]["name"],
                    "camera": k,
                    "offset_m": offset,
                    "count": len(original_hits),
                    "range_m": original_hits[[0, -1]].round(3).tolist(),
                }
            )
    return {
        "rays": sum(len(s) for _, _, s, _ in requests),
        "min_pole_margin_m": round(float(margin), 4),
        "existing_obstructions": warnings,
    }


def check(prepared, stage, report, markers):
    info = stage["validation"]["utility"]["camera"]
    cfg, digest = _profile(stage["id"])
    _require(
        digest == info["profile_sha256"]
        and cfg["last_drawn_pole"] == info["last_drawn_pole"]
        and cfg["terminal"] == info["terminal"]
        and project.sha(prepared / CAMERAS) == info["plan_sha256"],
        "Changed utility replay file",
    )
    eyes, starts = verify_poses(stage, report, _read(prepared / CAMERAS), info, cfg)
    return sweep(
        stage,
        eyes,
        starts,
        cfg,
        lambda bounds: obstacles(prepared, stage, report, markers, cfg, bounds),
    )
