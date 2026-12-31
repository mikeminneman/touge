"""Opt-in western shoulder of the 13 km stone comparison. No collision edits."""

import argparse
import json

import numpy as np
import shapely as sh

from integrations import sky_bench as bench
from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_fit as stone
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_toe_fit as toe
from integrations import sky_civil_edge_verify as verify
from integrations import sky_rubble as previous
from integrations import sky_rubble_audit as audit
from integrations import sky_rubble_packet as packet
from integrations import sky_terrace_fit as fit
from integrations import sky_terrace_packet as paired
from touge.acr import _require
from touge.project import sha

OUT = src.HOME / "terrace"
PIN = "3aaa6a2c28092509dcaa3e9b5199a676cda104cf1bfcfd8fd731cdbaa03f1f61"
VIEWS = (
    (13050, -31),
    (13061, -31),
    (13065, -31),
    (13068, -31),
    (13070, -31),
    (13073, -31),
    (13078, -149),
    (13083, -149),
)


def cameras(index, reference, trial, affected):
    path = np.frombuffer(src.v9.packet(index["drive"]), dtype="<f8").reshape(-1, 6)
    width, height = view.SIZE
    j, i = np.indices((height, width))
    tx = np.tan(np.deg2rad(47))
    ty = tx * height / width
    rays = np.c_[
        ((i.ravel() + 0.5) / width * 2 - 1) * tx,
        (1 - (j.ravel() + 0.5) / height * 2) * ty,
    ]
    label = {*paired.SLOTS, 30}
    pieces = []
    for args in (reference, trial):
        batch = [(s, v["xyz"][f]) for s, v, f in packet.parts(*args) if s in label]
        pieces.append(
            (
                np.vstack([t for s, t in batch]),
                np.concatenate([np.full(len(t), s) for s, t in batch]),
            )
        )
    observations = []
    for timed, yaw in VIEWS:
        eye, frame = view.pose(path, timed, yaw)
        args = (eye, frame, tx, ty)
        x, y = eye[:2]
        masks = audit.project(affected, np.ones(len(affected), int), *args)
        _, hit = view.cam.screen_hits(*masks, rays)
        probe = rays[hit == 1]
        common = []
        labels = []
        for s, v, f in src.v9.triangles(index, (x - 65, y - 65, x + 65, y + 65)):
            if s in (0, 15, 21, 38):
                continue
            q = v["xyz"][f]
            if s in (*paired.SLOTS, 31, 34):
                q = q[~(np.floor(q[:, :, :2].mean(1) / 128) == [25, -66]).all(1)]
            common.append(q)
            labels.append(np.full(len(q), s))
        fixed, slots = audit.project(np.vstack(common), np.concatenate(labels), *args)
        hits = []
        for local in pieces:
            q, s = audit.project(*local, *args)
            _, first = view.cam.screen_hits(
                np.vstack([fixed, q]), np.r_[slots, s], probe
            )
            hits.append(first)
        a, b = hits
        _require(
            len(probe) and not (np.isin(a, [2, 3, 6, 9, 10, 11]) & (a != b)).any(),
            "Missing road or delineator",
        )
        _require(not ((a != -1) & (b == -1)).any(), "Screen hole")
        observations.append(
            {
                "timed_m": timed,
                "yaw": yaw,
                "rays": len(probe),
                "old_stone": int(sum(a == 30)),
                "new_stone": int(sum(b == 30)),
                "marker": int(sum(a == 3)),
                "lost": 0,
            }
        )
    return observations


def deviation(tri, points):
    i, f, w = cut.weights(points, tri)
    _require(len(i) == len(points), "Missing support")
    return abs((w * tri[f, :, 2]).sum(1) - points[i, 2])[np.argsort(i)]


def assess(tri, new, track, g, held, extension):
    stats = []
    for area in (tri, new):
        contacts = stone.contact(track, audit.clip.Surface(area))
        err = deviation(area, g[held])
        transition = deviation(area, g[extension])
        stats.append(
            dict(
                contacts,
                shelf_n=len(err),
                shelf_p50_p90_m=np.quantile(err, [0.5, 0.9]).tolist(),
                transition_n=len(transition),
                transition_mean_m=float(transition.mean()),
            )
        )
    a, b = stats
    _require(
        b["top_m"] > 0.008
        and b["seat_m"] > 0.15
        and b["min_visible_m"] > a["min_visible_m"]
        and b["median_visible_m"] > 1.0
        and b["shelf_n"] == 18
        and np.all(np.array(b["shelf_p50_p90_m"]) < a["shelf_p50_p90_m"]),
        "Unsupported face",
    )
    _require(
        b["transition_mean_m"] < a["transition_mean_m"]
        and np.all(
            deviation(new, g[extension]) <= deviation(tri, g[extension]) + 0.00025
        ),
        "Unsupported western transition",
    )
    return stats


def marker_lock(marker, tri, new, owners):
    for parent in marker:
        _require(
            np.array_equal(new[owners == parent], tri[parent][None]),
            "Delineator ground moved",
        )


def source(index):
    (entry,), _ = verify.contents(bench.OUT, bench.PIN, index)
    _, registered = verify.contents(previous.stone.OUT, verify.STONE, index)
    track = np.array(registered["cases"][0]["final_station_EN_normal_base_top_back"])
    _require(
        registered["cases"][0]["id"] == previous.survey.SOUTH[0]
        and sha(previous.survey.OVERRIDES) == previous.survey.MANUAL,
        "Wrong western crest or overrides",
    )
    points = cut.extract(*cut.control())
    p = fit.line(track, 8.0)
    return entry, track, p, previous.surfaces(p, index, points)


def develop(index, entry, track, p, surfaces):
    tri, slots, roots, g, groups = surfaces
    raw, prior, items, active, fixed = paired.read(index, roots)
    marker = fit.protected(tri, slots, groups)
    align = p.copy()
    align[-1] = p[-2] + (p[-1] - p[-2]) * (fit.END - track[-1, 0]) / 8
    q, children, owners, geometry = fit.refine(
        align, tri, slots, roots, active, fixed, marker
    )
    xyz, hidden, delta, rise, held, extension = fit.solve(
        p, track, g, tri, slots, roots, active, items, groups, q, children, owners
    )
    overlay, drop = paired.overlay(raw, prior, items, delta)
    mat = mats.verify_support(xyz, children, items, drop)
    mat.update(mats.sight_check(items, drop, sight.registered(), groups))
    mat["drop_m_min_median_max"] = np.quantile(drop, [0, 0.5, 1]).tolist()
    old, parents, _ = cut.lattice(tri)
    new = xyz[children]
    changes = (np.bincount(owners) > 1) | (old[:, 2] != xyz[: len(old), 2])[
        parents
    ].any(1)
    affected = tri[changes]
    edit = new[changes[owners]]
    _require(
        (np.floor(affected[:, :, :2] / 128) == [25, -66]).all()
        and (np.floor(edit[:, :, :2] / 128) == [25, -66]).all(),
        "Cross-cell change",
    )
    reach = sh.distance(
        sh.points(edit[:, :, :2].reshape(-1, 2)), sh.LineString(align[:, :2])
    ).max()
    _require(reach < 1.0, "Change beyond support survey")
    marker_lock(marker, tri, new, owners)
    # Exact equality of the protected mark's three parent faces is checked
    # above. Also check their neighbours for any new contact under the post.
    overlap = audit.projection(tri, new, groups["delineator"].geometries)
    _require(max(map(abs, overlap)) < 1e-10, "Delineator contact")
    clear = bench.holds(
        tri,
        new,
        roots,
        active,
        fixed,
        {k: v for k, v in groups.items() if k != "delineator"},
    )
    clear["stationary_9482_m"] = clear.pop("stationary_9525_m")
    clear["original_delineator_faces"] = marker.tolist()
    comparison = assess(tri, new, track, g, held, extension)
    terrain = previous.visibility(tri, new)
    physics = previous.physics(p, tri, edit)
    _require(
        physics["new_to_display_m"][0] > -0.701
        and physics["new_to_display_m"][1] < 0.001,
        "Unexpected display displacement",
    )
    cell = entry["cell"]
    data = src.v9.packet(cell, bench.OUT)
    updated, out, cost = paired.compose(
        cell, data, tri, slots, old, parents, xyz, children, owners, hidden, changes
    )
    views = cameras(index, (cell, data), (updated, out), np.vstack([affected, edit]))
    _require(
        all(r["new_stone"] >= r["old_stone"] for r in views)
        and any(
            r["new_stone"] > r["old_stone"] and r["timed_m"] == 13065 for r in views
        ),
        "No benefit in close view",
    )
    slope = toe.angles(new[changes[owners] & ~hidden])
    detail = {
        "geometry": geometry,
        "holds": clear,
        "mats": mat,
        "comparison": comparison,
        "slots": cost,
        "training_bands_m": rise,
        "hidden": int(hidden.sum()),
        "edited_vertices": int((q[:, 2] != xyz[:, 2]).sum()),
        "slope_degrees_p50_p90_peak": np.quantile(slope, [0.5, 0.9, 1]).tolist(),
        "max_reach_m": float(reach),
        "collision": physics,
        "views": views,
        "unchanged_terrain_ray_contacts": terrain,
        "rays": len(sight.registered()),
    }
    return updated, out, overlay, detail


def register():
    index = src.v9.registered()[0]
    entry, track, p, surfaces = source(index)
    cell, data, overlay, detail = develop(index, entry, track, p, surfaces)
    return index, entry, cell, data, overlay, detail


def build():
    index, entry, cell, data, overlay, detail = register()
    OUT.mkdir(parents=True, exist_ok=True)
    item = packet.write(OUT, entry, cell, data)
    item.update(group="terrace_hypothesis", slots=[1, 12, 13, 30, 31, 34])
    common = {
        "version": 1,
        "control": index["id"],
        "frame": index["frame"],
        "mesh": index["mesh"],
        "cell": 128,
        "origin": index["origin"],
        "vertexStride": 28,
    }
    roots = OUT / "roots.json"
    roots.write_bytes(src.gv.encode(overlay))
    report = OUT / "survey.json"
    report.write_bytes(
        src.gv.encode(
            dict(
                **common,
                source=bench.PIN,
                trace=previous.survey.SOUTH[0],
                cap_m=fit.bench.CAP,
                study=detail,
                warning="One exclusive visual option with all 39 Z edits including bench. Original flags and physical discrepancy warnings apply. No game use.",
            )
        )
    )
    path = OUT / "index.json"
    path.write_bytes(
        src.gv.encode(
            dict(
                **common,
                roots_sha256=sha(roots),
                survey_sha256=sha(report),
                cells=[item],
            )
        )
    )
    print(
        "index",
        sha(path),
        "survey",
        sha(report),
        "roots",
        sha(roots),
        "cell",
        cell["file"],
    )
    print(detail["slots"], detail["collision"], detail["views"])


def replay():
    index, entry, cell, data, overlay, detail = register()
    (item,), report = verify.contents(OUT, PIN, index)
    master = json.loads((OUT / "index.json").read_bytes())
    _require(
        item["original"] == entry["original"]
        and item["group"] == "terrace_hypothesis"
        and item["slots"] == [1, 12, 13, 30, 31, 34]
        and all(item["cell"][k] == v for k, v in cell.items()),
        "Stale terrace cell",
    )
    _require(src.v9.packet(item["cell"], OUT) == data, "Cells differ")
    _require(
        src.gv.checked(OUT / "roots.json", master["roots_sha256"])
        == src.gv.encode(overlay),
        "Moves differ",
    )
    _require(json.loads(src.gv.encode(detail)) == report["study"], "Audit differs")
    print("Verified", PIN)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    if parser.parse_args().verify:
        replay()
    else:
        build()
