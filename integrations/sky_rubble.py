"""Local preview of a survey-supported toe below the second southern masonry span."""

import argparse
import json
from collections import Counter

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone as stone
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_toe_fit as toe
from integrations import sky_civil_edge_verify as verify
from integrations import sky_rubble_audit as audit
from integrations import sky_rubble_grade as grade
from integrations import sky_rubble_grid as grid
from integrations import sky_rubble_packet as packet
from integrations import sky_verge
from touge.acr import _require
from touge.project import sha

OUT = src.HOME / "rubble"
ID = survey.SOUTH[1]
CAP = 0.70
SLOPE = 60


def surfaces(p, index, points):
    tri, slots = cut.control_triangles(p, index)
    line = sh.LineString(p[:, :2])
    use = sh.dwithin(sh.polygons(tri[:, :, :2]), line, 1.8)
    area = tri[use]
    roots = cut.roots(index, p)
    hits = points[sh.dwithin(sh.points(points[:, :2]), line, 1.6)]
    groups = {}
    for key, tree in sky_verge.holds().items():
        rows = np.unique(
            tree.query(sh.polygons(area[:, :, :2]), predicate="dwithin", distance=0.5)[
                1
            ]
        )
        if len(rows):
            groups[key] = sh.STRtree(tree.geometries[rows])
    return area, slots[use], roots, hits, groups


def baseline(index):
    _require(sha(survey.OVERRIDES) == survey.MANUAL, "Manual override change")
    cells, report = verify.contents(stone.OUT, verify.STONE, index)
    (entry,) = cells
    _require(
        entry["key"] == stone.packet.KEY
        and entry["original"] == stone.packet.PIN
        and entry["group"] == "stone_hypothesis",
        "Unexpected stone cell",
    )
    (spec,) = [r for r in report["cases"] if r["id"] == ID]
    doc, rows, mesh = cut.control()
    stone.packet.gate(rows)
    g = cut.extract(doc, rows, mesh)
    return entry, np.array(spec["final_station_EN_normal_base_top_back"]), g


def visibility(tri, new):
    rays = sight.registered()
    result = {}
    for margin in (0.0, 0.25):
        old = sight.contacts(tri, rays, margin)
        current = sight.contacts(new, rays, margin)
        _require(old == current, "Changed horizon contacts")
        result[str(margin)] = old
    return result


def physics(p, tri, new):
    for file in ("collision.glb", "stage.json"):
        path = src.IR / file
        _require(sha(path) == src.PINS[path], "Unverified collision")
    stage = json.loads((src.IR / "stage.json").read_bytes())
    v, f = src.collision(stage)
    around = sh.STRtree([sh.LineString(p[:, :2])])
    collision = np.vstack(list(clip.near(v, f, around, 3.5)))
    zone = sh.polygons(new[:, :, :2])
    check = sh.STRtree(sh.polygons(collision[:, :, :2]))
    i, j = check.query(zone, predicate="intersects")
    fragments = sh.intersection(zone[i], check.geometries[j])
    overlap = np.bincount(i, weights=sh.area(fragments), minlength=len(new))
    _require(
        np.allclose(overlap, sh.area(zone), rtol=1.0e-5, atol=1.0e-8),
        "Incomplete physical contact",
    )
    envelope = np.array([sh.box(*sh.total_bounds(zone))])
    return {
        "original_to_collision_m": audit.projection(collision, tri, envelope),
        "new_to_collision_m": audit.projection(collision, new, envelope),
        "new_to_display_m": audit.projection(tri, new, envelope),
    }


def develop(index, entry, track, g):
    p = np.c_[track[:, 1:3], track[:, 5]]
    tri, slots, roots, g, groups = surfaces(p, index, g)
    old, parents, _ = cut.lattice(tri)
    q, children, owners, geometry, _ = grid.refine(p, tri, slots, roots)
    xyz, held, hidden = grade.stage(
        p, track, q, children, roots, groups, slots, owners, g, CAP, SLOPE
    )
    new = xyz[children]
    modified = np.any(old != xyz[: len(old)], axis=1)
    changed = (np.bincount(owners) > 1) | modified[parents].any(1)
    affected = tri[changed]
    edit = new[changed[owners]]
    _require(
        (np.floor(affected[:, :, :2] / 128) == [25, -66]).all()
        and (np.floor(edit[:, :, :2] / 128) == [25, -66]).all(),
        "Cross-cell change",
    )
    reach = sh.distance(
        sh.points(edit[:, :, :2].reshape(-1, 2)), sh.LineString(p[:, :2])
    )
    _require(reach.max() < 1.0, "Unregistered root search range")
    holds = audit.contacts(tri, new, roots, groups)
    before, after = [audit.metrics(t, track, g[held, :3]) for t in (tri, new)]
    _require(
        after["min_visible_m"] > 0.4
        and all(
            after[k] < before[k]
            for k in ("median_error_m", "p90_error_m", "variation_m")
        ),
        "Inconclusive toe fit",
    )
    horizons = visibility(tri, new)
    discrepancy = physics(p, tri, edit)
    cell = entry["cell"]
    raw = src.v9.packet(cell, stone.OUT)
    revised, output, cost = packet.compose(
        cell, raw, index, tri, slots, old, parents, xyz, children, owners, hidden
    )
    packet.verify(cell, raw, revised, output, tri, slots, xyz, children, owners)
    cams = audit.cameras(index, (cell, raw), (revised, output), np.vstack([tri, new]))
    _require(all(c["new_stone"] > c["old_stone"] for c in cams), "No visible benefit")
    slope = toe.angles(new[changed[owners] & ~hidden])
    details = {
        "geometry": geometry,
        "holds": holds,
        "examined": before,
        "trial": after,
        "slots": cost,
        "slope_degrees_p50_p90_peak": np.quantile(slope, [0.5, 0.9, 1]).tolist(),
        "buried_faces": int(hidden.sum()),
        "original_parent_counts": dict(Counter(int(s) for s in slots[changed])),
        "moved_vertices": int((q[:, 2] != xyz[:, 2]).sum()),
        "max_reach_m": float(reach.max()),
        "collision": discrepancy,
        "views": cams,
        "unchanged_terrain_ray_contacts": horizons,
        "rays": len(sight.registered()),
    }
    return revised, output, details


def build():
    index = src.v9.registered()[0]
    entry, track, points = baseline(index)
    cell, data, details = develop(index, entry, track, points)
    OUT.mkdir(parents=True, exist_ok=True)
    item = packet.write(OUT, entry, cell, data)
    common = {
        "version": 1,
        "control": index["id"],
        "frame": index["frame"],
        "mesh": index["mesh"],
        "cell": 128,
        "origin": index["origin"],
        "vertexStride": 28,
    }
    summary = dict(
        **common,
        source=verify.STONE,
        trace=ID,
        cap_m=CAP,
        nominal_angle=SLOPE,
        units="local east north up in metres relative to origin",
        study=details,
        warning="Display-only breakline and surface treatment. Original physics, elevations at plant centres and all older study packets retained.",
    )
    report = OUT / "survey.json"
    report.write_bytes(src.gv.encode(summary))
    path = OUT / "index.json"
    path.write_bytes(
        src.gv.encode(dict(**common, survey_sha256=sha(report), cells=[item]))
    )
    print(
        "index",
        sha(path),
        "survey",
        sha(report),
        "cell",
        cell["file"],
        "bytes",
        cell["bytes"],
    )
    print(details["geometry"], details["collision"], details["slots"])
    return summary


def replay():
    """Regenerate in memory and compare against the published private study."""
    index = src.v9.registered()[0]
    digest = "7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e"
    cells, report = verify.contents(OUT, digest, index)
    (registered,) = cells
    entry, track, points = baseline(index)
    cell, data, details = develop(index, entry, track, points)
    metadata = registered["cell"]
    _require(
        registered["original"] == entry["original"]
        and registered["slots"] == [1, 12, 30, 31, 34]
        and all(metadata[k] == v for k, v in cell.items()),
        "Stale rubble register",
    )
    _require(src.v9.packet(metadata, OUT) == data, "Mismatched cell bytes")
    _require(json.loads(src.gv.encode(details)) == report["study"], "Mismatched checks")
    print("Matched", digest, metadata["file"])


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--verify", action="store_true")
    if args.parse_args().verify:
        replay()
    else:
        build()
