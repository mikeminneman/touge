"""Append survey-supported, visual-only low cover to the private Skyline plan.

Run after brush_survey. Never writes to a stage, archive or game. All placements
are local ENU metres, with unadjusted elevation from the display TIN.
"""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import brush_survey as survey
from integrations import verge_banks as banks
from integrations import verge_corridor as vc
from integrations import visual_footprint as footprint
from integrations import visual_native as native
from touge import scenery
from touge.acr import _require
from touge.project import sha

# Per 100 m of forward guide. Full and reduced use the same priority order.
BUDGETS = {"light": (68, 3200), "full": (136, 6200)}
COST = np.array([native.REFERENCES[t[0]][1] for t in native.PALETTE])
BAMBOO, SCRUB = vc.verge_sites.LOW_COVER


def load_crop(name, source, folder, routes, frame, preview_hash):
    with np.load(source / (name + ".npz")) as data:
        _require(
            str(data["stage"]) == survey.STAGE
            and str(data["zones"]) == survey.MOE
            and str(data["frame"]) == frame
            and str(data["preview"]) == preview_hash
            and str(data["project"]) == name
            and tuple(data["bounds"]) == survey.bounds(routes, folder, name)
            and str(data["cloud"]) == sha(folder.parent / name / "cloud.npz"),
            "Survey trial does not match project, frame, display or LP crop",
        )
        n = int(data["n"])
        ok, depth, side = data["ok"][:n], data["depth"][:n], data["side"][:n]
        stats = {
            "sampled": n,
            "support": int(ok.sum()),
            "outer_sampled": int(sum(depth == 22)),
            "outer_support": int(sum(ok & (depth == 22))),
            "sides": [int(sum(ok & (side == s))) for s in (1, -1)],
            "map": dict(Counter(data["layer"][:n].tolist())),
        }
        ids = n + np.flatnonzero(data["ok"][n:])
        return stats, {
            k: data[k][ids]
            for k in ("xy", "z", "grade", "side", "depth", "layer", "obs")
        }


def palette(layer, depth, roll):
    """Short fringe, high mats, occasional broadleaf masses. -1 means hold."""
    wood = np.isin(layer, vc.WOOD)
    grass = np.isin(layer, vc.GRASS)
    approved = wood | grass | (layer == BAMBOO) | (layer == SCRUB)
    hedge = np.select([wood, layer == SCRUB, grass], [0.60, 0.34, 0.045], default=0.11)
    small = np.where(depth < 3.1, 0.68, np.where(depth < 6, 0.19, 0.035))
    forms = np.where(
        roll < small, 0, np.where((roll - small) < hedge * (1 - small), 1, 2)
    )
    return np.where(approved, forms, -1), np.where(
        wood,
        "wood",
        np.where(grass, "grass", np.where(layer == SCRUB, "scrub", "bamboo")),
    )


def choose(xy, radius, kind, guide, score, budget):
    """Resolve competition across the whole route, including section joins."""
    limit, cost_limit = BUDGETS[budget]
    tree = cKDTree(xy)
    keep = np.zeros(len(xy), bool)
    blocked = keep.copy()
    bins = np.floor(guide / 100).astype(int)
    count, cost = Counter(), Counter()
    reach = radius.max()
    for i in np.argsort(score, kind="stable"):
        cell = bins[i]
        triangles = COST[kind[i]]
        if blocked[i] or count[cell] >= limit or cost[cell] + triangles > cost_limit:
            continue
        keep[i] = True
        count[cell] += 1
        cost[cell] += triangles
        j = np.asarray(tree.query_ball_point(xy[i], reach + radius[i]))
        separation = np.linalg.norm(xy[j] - xy[i], axis=1)
        blocked[j[separation < 0.60 * (radius[i] + radius[j])]] = True
    return np.flatnonzero(keep)


def clear_old(xy, r, old, trees):
    """Never replace a parent root. Allow low growth under a tree crown."""
    ok = cKDTree(trees[:, :2]).query(xy)[0] > r + 0.33
    near = cKDTree(old[:, :2]).query_ball_point(xy, r + old[:, 3].max())
    for i, ids in enumerate(near):
        if len(ids) and np.any(
            np.linalg.norm(old[ids, :2] - xy[i], axis=1) < 0.66 * (r[i] + old[ids, 3])
        ):
            ok[i] = False
    return ok


def guard(guide, timed, r, left, windows):
    # Keep Nagao's hollow and live terrain studies visible on both readbacks.
    ok = (timed + r < -15) | (timed - r > 55)
    for a, b in ((1194, 1250), (6653, 6682), (6853, 6890)):
        ok &= ~left | (guide + r < a - 3) | (guide - r > b + 3)
    for a, b, _ in windows:
        ok &= (guide + r < a - 15) | (guide - r > b + 15)
    return ok


def short_fringe(guide, kind, height, grade, road, cable):
    """Low tufts away from rail ends, never in the reserved pilot openings."""
    return (
        (kind == 0)
        & (height <= 0.40)
        & (grade < 0.52)
        & (road > 1.10)
        & (cable > 3)
        & ((guide < 3895) | (guide > 4785))
    )


def plan(parent, added, checks, receipt):
    counts = Counter(native.fit(row, True)[0] for row in added)
    merged = Counter(parent["templates"]) + counts
    payload = {
        **parent,
        "templates": dict(merged),
        "sites": sorted(parent["sites"] + added, key=lambda row: row[7]),
        "lod0_triangles": sum(
            native.REFERENCES[key][1] * n for key, n in merged.items()
        ),
        "proposals_sha256": native.digest(receipt),
        "checks": {"original": parent["checks"], "brush": checks},
        "sources": list(
            dict.fromkeys(
                [*parent["sources"], scenery.MOE_CREDIT, scenery.LIDAR_CREDIT]
            )
        ),
    }
    native._records(payload["sites"])
    return {"plan": payload, "plan_sha256": native.digest(payload)}


def registered_parent(source, stage, index):
    parent = source["plan"]
    ref = stage["validation"]["native_cover"]
    _require(
        native.digest(parent) == source["plan_sha256"] == ref["plan_sha256"]
        and parent["site_id"] == native.SITE_ID
        and parent["tall"]
        and all(parent[k] == index[k] for k in ("origin", "axes", "frame", "project"))
        and len(parent["sites"]) == len(index["cover"]) == ref["instances"]
        and np.array_equal(
            native._records(parent["sites"])[:, :2], np.asarray(index["cover"])[:, :2]
        ),
        "Wrong baseline cover, frame or site identities",
    )
    return parent


def write(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(
            data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )


def final_ground(prepared, preview, index, terrain, origin, settings):
    """B43 extends the gutters *after* the original planting pass."""
    from integrations import gutter_extension, island_finish

    extra = gutter_extension.registration(prepared)
    _require(
        extra and gutter_extension.summary(extra) == index.get("gutter_extension"),
        "Stale extended gutter display",
    )
    v, f, paved, gutter, white, concrete = gutter_extension.read_surface(prepared)
    xyz = vc.stage_preview.local(v, origin[2])
    info, _, _ = island_finish.replay(prepared)
    slots = np.asarray(info["faces"], int)
    for key, ids in (
        ("touge_apron", paved),
        ("touge_gutter", gutter),
        ("touge_approach_paint", white),
        ("touge_island_setback", slots),
    ):
        banks._same_mesh(vc.verge_sites._mesh(preview, index, key), xyz, f[ids])
    keep = np.ones(len(f), bool)
    keep[np.r_[paved, gutter, white, concrete, slots]] = False
    _require(keep.sum() == extra["output_ground"], "Wrong final grass partition")
    banks._same_mesh(terrain, xyz, f[keep])
    _require(
        sha(settings)
        == vc._read(prepared / "render/touge_apron.json")["settings_sha256"],
        "Stale apron boundaries",
    )
    _, _, areas = banks.aprons.outlines(settings)
    return sh.union_all([row["bounds"] for row in areas])


def summit_clear(eye, target, xy, bottom, top, radius):
    """Conservative finite cylinders along entire Kengamine rays in ENU.

    A view passing several metres below an uphill plant cannot hit it. Bound
    the ray height over the entire diameter, including a 25 cm pad beyond
    every side. Retain the original Earth-curvature convention.
    """
    vectors = eye[:, :2] - target[:2]
    length = np.linalg.norm(vectors, axis=1)
    direction = vectors / length[:, None]
    pitch = (target[2] - eye[:, 2]) / length - length / (2 * 6371000)
    site = xy - target[:2]
    distance = np.linalg.norm(site, axis=1)
    reach = radius + 0.25
    _require(
        (distance > reach).all() and (length > 0).all(),
        "Summit overlaps a plant or camera",
    )
    half = np.arcsin(reach / distance)
    nearby = cKDTree(direction).query_ball_point(
        site / distance[:, None], 2 * np.sin(half / 2) + 1e-10
    )
    i = np.repeat(np.arange(len(xy)), list(map(len, nearby)))
    j = np.concatenate(nearby).astype(int)
    along = length[j] - (site[i] * direction[j]).sum(1)
    z = eye[j, 2] + pitch[j] * along
    margin = abs(pitch[j]) * reach[i] + 0.25
    hit = (
        (along >= -reach[i])
        & (along <= length[j] + reach[i])
        & (top[i] >= z - margin)
        & (bottom[i] <= z + margin)
    )
    keep = np.ones(len(xy), bool)
    keep[i[hit]] = False
    return keep


def build(manifest, folder, preview, source, output, *, routes=Path("routes")):
    prepared, index, info = survey.inputs(manifest, folder, preview)
    stage, hashes, road, features, path, axis, origin, grid, terrain = info
    config = vc._read(manifest)
    parent_file = Path(config["plant_plan"])
    _require(
        sha(parent_file) == config["plant_sha256"], "Unexpected installed plan source"
    )
    parent = registered_parent(vc._read(parent_file), stage, index)
    old = np.array(parent["sites"])
    region, windows = vc._register_routes(stage, routes, hashes)
    mapped = scenery.mapped(
        vc._read(folder.parent / region / "osm.geojson")["features"], []
    )
    windows.extend(vc._registration_windows(mapped, road))
    boundary = final_ground(
        prepared, preview, index, terrain, origin, routes / "skyline.aprons.toml"
    )
    runs, lines, terminal, _, openings = vc._cables(
        stage, vc._read(prepared / "roadside-review.json"), features, origin, axis
    )
    records = {}
    crops = []
    for j, name in enumerate(survey.PARTS):
        stats, data = load_crop(
            name, source, folder, routes, index["frame"], hashes["index.json"]
        )
        data["part"] = np.full(len(data["xy"]), j)
        records[name] = stats
        crops.append(data)
    d = {k: np.concatenate([crop[k] for crop in crops]) for k in crops[0]}
    xy, z, depth = d["xy"], d["z"], d["depth"]
    timed = vc.verge_sites._station(path, xy)
    guide = np.interp(np.interp(timed, axis[0], axis[1]), road["arc"], road["s"])
    left = d["side"] > 0
    rng = np.random.default_rng(46077)
    k, habitat = palette(d["layer"], depth, rng.random(len(xy)))
    scale = rng.uniform(
        np.choose(k.clip(0), [0.86, 0.84, 0.63]),
        np.choose(k.clip(0), [1.45, 1.53, 1.10]),
    )
    # Shorter wind-blown scrub on open slopes, taller bamboo in sheltered masses.
    scale *= np.where((k == 2) & (d["layer"] == BAMBOO) & (depth > 7), 1.22, 1)
    scale = np.where((k == 2) & (depth < 5), np.minimum(scale, 0.76), scale)
    limits = np.asarray([p[1:] for p in native.PALETTE])[k] + 0.01
    radius = (np.linalg.norm(limits[:, :2], axis=1) * scale + 0.016).round(4)
    height = (limits[:, 2] * scale).round(4)
    seed = rng.integers(1, 2**24, len(xy))
    keep = (k >= 0) & (d["grade"] < 0.87) & guard(guide, timed, radius, left, windows)
    keep &= (depth > 3.8) | (k != 2)
    # Eliminate ambiguities where a projection crosses onto the other arm of a bend.
    nearest = np.searchsorted(path[:, 0], timed).clip(0, len(path) - 1)
    transverse = grid[nearest, -1, :2] - grid[nearest, 0, :2]
    edge = np.where(left[:, None], grid[nearest, -1, :2], grid[nearest, 0, :2])
    offset = np.linalg.norm(xy - edge, axis=1)
    keep &= (((xy - edge) * transverse).sum(1) > 0) == left
    keep &= np.abs(offset - depth) < 0.65
    for j, name in enumerate(survey.PARTS):
        a, b = survey.bounds(routes, folder, name)
        keep &= (d["part"] != j) | ((guide >= a) & (guide < b))
    keep &= clear_old(xy, radius, old, np.array(index["trees"]))
    ids = np.flatnonzero(keep)

    def report(label, subset):
        print(
            label,
            len(subset),
            "at 11.3 km",
            int(sum(abs(timed[subset] - 11300) < 50)),
            flush=True,
        )

    report("Applicable sites", ids)
    pts, rad = xy[ids], radius[ids]
    bank = np.zeros(len(ids), bool)
    clear, distance, cable = vc._clearance(
        grid, lines, features, origin, pts, rad, k[ids], bank
    )
    clear &= (distance > 0.78) & (cable > 0.36)
    # A lack of cable is not evidence for bare terrain. On unwired reaches
    # admit short surveyed tufts, while protecting the seven pilot openings.
    fringe = short_fringe(
        guide[ids], k[ids], height[ids], d["grade"][ids], distance, cable
    )
    for side in vc.SIDES:
        gaps = vc.verge_sites._clear_of_gaps(timed[ids], rad, openings[side])
        clear &= (left[ids] != (side == "left")) | gaps | (distance > 3) | fringe
    clear &= vc._furniture(stage, origin, pts, rad)
    clear &= sh.distance(sh.points(pts + origin[:2]), boundary) > rad + 4
    hits = banks._apron_hits(prepared, preview, index, pts, rad)
    clear[hits] = False
    gates = vc.stage_preview.local(
        [g[p] for g in stage["gates"] for p in ("crossing", "left", "right")], origin[2]
    )
    clear &= cKDTree(gates[:, :2]).query(pts)[0] + rad <= 44
    bottom = np.vstack(terminal)
    floor, _ = vc.verge_sites._surface(*terrain, bottom[:, :2])
    _, buried = vc.verge_sites._terminal_clearance(pts, rad, bottom, floor)
    clear &= buried > 5
    margins = {
        name: np.full(len(xy), np.inf) for name in ("pavement", "cable", "terminal")
    }
    for key, values in zip(margins, (distance, cable, buried), strict=True):
        margins[key][ids] = values
    ids = ids[clear]
    report("Clear of road", ids)
    clear, obstacles = footprint.exclusion(
        stage, prepared, preview, index, xy[ids], radius[ids]
    )
    for key, values in obstacles.items():
        margins[key] = np.full(len(xy), np.inf)
        margins[key][ids] = values
    ids = ids[clear]
    report("Clear of fixtures", ids)
    # A route-wide independent layer. Slot numbers after the cable runs
    # distinguish the right and left banks without asserting a rail.
    rows = {
        i: [
            *xy[i].tolist(),
            round(float(z[i]), 5),
            float(radius[i]),
            float(height[i]),
            int(k[i]),
            int(seed[i]),
            round(float(timed[i]), 3),
            len(runs) + int(left[i]),
        ]
        for i in ids
    }
    sites = [rows[i] for i in ids]
    choices = [native.fit(row, True) for row in sites]
    _require(all(choices), "Unfittable native plant")
    yaw = [
        native._identity(row, key, True)[1]
        for row, (key, _) in zip(sites, choices, strict=True)
    ]
    scales = np.asarray([fit[1] for fit in choices])
    corners, spans = footprint.corners(sites, scales, yaw)
    probes = np.concatenate((xy[ids, None], corners), axis=1)
    ground, slope = vc.verge_sites._surface(*terrain, probes.reshape(-1, 2))
    dz = np.abs(ground.reshape(-1, 5) - z[ids, None])
    _require((dz[:, 0] < 0.000006).all(), "Shifted display surface")
    seated = (dz.max(1) < 0.63 * (spans - native.SINK)) & (
        slope.reshape(-1, 5).max(1) < 1.05
    )
    _require(
        (
            np.linalg.norm(corners - xy[ids, None], axis=2).max(1) + 0.005
            <= radius[ids]
        ).all(),
        "Native bounds exceed clearance",
    )
    top = z[ids] + np.maximum(height[ids], spans - native.SINK + 0.005)
    report("Seated", ids[seated])
    eye = path[:, 1:4] + [0, 0, 1.32]
    for target in parent["targets"]:
        relative = np.asarray(target) - origin
        bottom = z[ids] - native.SINK - 0.25
        for batch in np.array_split(np.flatnonzero(seated), max(1, len(ids) // 1500)):
            if len(batch):
                seated[batch] &= summit_clear(
                    eye,
                    relative,
                    xy[ids[batch]],
                    bottom[batch],
                    top[batch],
                    radius[ids[batch]],
                )
    hmax = np.zeros(len(xy))
    hmax[ids] = top - z[ids]
    ids = ids[seated]
    report("Clear roots and sightlines", ids)
    output.mkdir(parents=True, exist_ok=True)
    envelopes = {
        "frame": index["frame"],
        "archive": index["archive"],
        "preview": hashes["index.json"],
        "rows": [
            [
                *rows[i][:2],
                round(rows[i][2] - native.SINK - 0.25, 5),
                float(radius[i]),
                float(hmax[i] + native.SINK + 0.25),
                *rows[i][5:7],
                str(habitat[i]),
            ]
            for i in ids
        ],
    }
    write(output / "envelopes.json", envelopes)
    hold = output / "hold.json"
    subprocess.run(
        ["node", "scripts/brush_lake.mjs", str(output / "envelopes.json"), str(hold)],
        check=True,
    )
    blocked = set(map(tuple, vc._read(hold)))
    _require(blocked <= set(map(tuple, xy[ids])), "Unknown lake exclusion")
    eligible = np.asarray([i for i in ids if tuple(xy[i]) not in blocked])
    report("Clear of lake views", eligible)
    sample = xy[eligible, None] + np.array([[0.2, 0], [-0.2, 0], [0, 0.2], [0, -0.2]])
    floors, _ = vc.verge_sites._surface(*terrain, sample.reshape(-1, 2))
    dz = floors.reshape(-1, 4)
    gradients = np.zeros_like(xy)
    gradients[eligible] = ((dz[:, ::2] - dz[:, 1::2]) / 0.4).round(4)
    eligible = eligible[np.isfinite(gradients[eligible]).all(1)]
    # Favour coherent, well-supported stands while retaining some open pockets.
    score = (
        rng.random(len(xy))
        - 0.20 * np.minimum(d["obs"][:, 3] / 50, 1)
        - 0.10 * (depth > 15)
        - 0.26 * (depth < 3.4)
    )
    for budget in BUDGETS:
        dest = output / budget
        dest.mkdir()
        ids = eligible
        ids = ids[choose(xy[ids], radius[ids], k[ids], guide[ids], score[ids], budget)]
        ids = ids[np.argsort(timed[ids], kind="stable")]
        added = [rows[i] for i in ids]
        previews = []
        for i in ids:
            _, s = native.fit(rows[i], True)
            _, a, b, h = native.PALETTE[k[i]]
            previews.append(
                [
                    *rows[i][:2],
                    round(rows[i][2] - native.SINK, 5),
                    round(max(a, b) * s, 5),
                    round(h * s, 5),
                    int(k[i]),
                    int(seed[i]),
                    str(habitat[i]),
                    *gradients[i].tolist(),
                ]
            )
        for j, name in enumerate(survey.PARTS):
            part = ids[d["part"][ids] == j]
            stats = records[name]
            stats.update(
                added=len(part),
                left=int(sum(left[part])),
                outer=int(sum(offset[part] >= 10)),
                deep=int(sum(offset[part] >= 20)),
                kinds=np.bincount(k[part], minlength=3).tolist(),
                lod0=int(COST[k[part]].sum()),
                reach=round(float(offset[part].max()), 2),
            )
            print(
                name,
                stats["added"],
                stats["kinds"],
                stats["deep"],
                stats["lod0"],
                flush=True,
            )
        checks = {
            name: float(m[ids].min())
            for name, m in margins.items()
            if np.isfinite(m[ids]).any()
        }
        checks.update(
            eyes=len(eye), budget=budget, added=len(ids), lod0=int(COST[k[ids]].sum())
        )
        receipt = {
            "stage": survey.STAGE,
            "parent": config["plant_sha256"],
            "zones": survey.MOE,
            "survey": {name: sha(source / (name + ".npz")) for name in survey.PARTS},
            "lake": sha(hold),
            "budget": budget,
            "additions": native.digest(added),
        }
        result = plan(parent, added, checks, receipt)
        print(checks, result["plan_sha256"], flush=True)
        write(dest / "plant-plan.json", result)
        write(dest / "receipt.json", receipt)
        write(
            dest / "brush.json",
            {
                "frame": index["frame"],
                "archive": index["archive"],
                "preview": hashes["index.json"],
                "rows": previews,
                "sections": records,
                "checks": checks,
                "plan": result["plan_sha256"],
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("manifest", "folder", "preview", "source", "output"):
        parser.add_argument(field, type=Path)
    build(**vars(parser.parse_args()))
