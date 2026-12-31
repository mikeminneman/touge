"""An isolated southern shelf candidate. Requires both the soil cell and mat overlay."""

import argparse
import json

import numpy as np
import shapely as sh

from integrations import sky_bench_fit as fit
from integrations import sky_bench_mats as plants
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone as stone
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_toe_fit as toe
from integrations import sky_civil_edge_verify as verify
from integrations import sky_rubble as previous
from integrations import sky_rubble_audit as audit
from integrations import sky_rubble_packet as packet
from touge.acr import _require
from touge.project import sha

OUT = src.HOME / "bench"
RUBBLE = "7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e"
PIN = "f03a9e764509a36225396e6a824a6e04ebb1a3606bccf273850ddd586b5d76ce"


def holds(tri, new, roots, active, fixed, groups):
    others = ~active
    others[fixed] = False
    checks = audit.contacts(tri, new, roots[others], groups)
    # The only back-bank parent that spans the front is subdivided. Check its
    # entire protected mat envelope and its centre independently in double precision.
    root = roots[fixed]
    disk = sh.buffer(
        sh.points(root[None, :2]), (root[2] + 0.035) / np.cos(np.pi / 128), quad_segs=32
    )
    a, b = audit.projection(tri, new, disk)
    centre = audit.projection(tri, new, sh.points(root[None, :2]))
    _require(
        max(abs(a), abs(b)) < 0.00025 and max(map(abs, centre)) < 0.000001,
        "Back-bank contact drift",
    )
    checks["stationary_9525_m"] = {"envelope": [a, b], "centre": centre}
    return checks


def compare(old, prior, new):
    # Slot 30 carries both masonry spans. Check every byte including joint UV.
    for a, b, c in zip(
        packet.parts(*old), packet.parts(*prior), packet.parts(*new), strict=True
    ):
        _require(a[0] == b[0] == c[0], "Changed material order")
        if c[0] not in (1, 12):
            _require(
                all(
                    x.tobytes() == y.tobytes()
                    for x, y in zip(b[1:], c[1:], strict=True)
                ),
                "Changed masonry or nonsoil geometry",
            )


def develop(index):
    entry, track, points = previous.baseline(index)
    (registered,), reference = verify.contents(previous.OUT, RUBBLE, index)
    prior = registered["cell"]
    p = np.c_[track[:, 1:3], track[:, 5]]
    tri, slots, roots, g, groups = previous.surfaces(p, index, points)
    raw, items, active, fixed = plants.load(index, roots)
    q, children, owners, geometry = fit.refine(p, tri, slots, roots, active, fixed)
    xyz, held, hidden, delta, rise = fit.solve(
        p, track, q, children, owners, slots, roots[~active], groups, g, items
    )
    overlay, drop = plants.overlay(index, raw, items, delta)
    mat = plants.verify_support(xyz, children, items, drop)
    mat.update(plants.sight_check(items, drop, sight.registered(), groups))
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
        sh.points(edit[:, :, :2].reshape(-1, 2)), sh.LineString(p[:, :2])
    ).max()
    _require(reach < 1.0, "Change beyond support survey")
    clear = holds(tri, new, roots, active, fixed, groups)
    before = reference["study"]["trial"]
    after = audit.metrics(new, track, g[held, :3])
    _require(
        before["held_out"] == after["held_out"] == 29
        and after["min_visible_m"] > 0.70
        and all(
            after[k] < before[k]
            for k in ("median_error_m", "p90_error_m", "variation_m")
        ),
        "Inconclusive shelf",
    )
    terrain = previous.visibility(tri, new)
    physics = previous.physics(p, tri, edit)
    _require(
        physics["new_to_display_m"][0] > -0.701
        and physics["new_to_display_m"][1] < 0.001,
        "Unexpected display displacement",
    )
    cell = entry["cell"]
    data = src.v9.packet(cell, stone.OUT)
    updated, out, cost = packet.compose(
        cell, data, index, tri, slots, old, parents, xyz, children, owners, hidden
    )
    packet.verify(cell, data, updated, out, tri, slots, xyz, children, owners)
    control = (prior, src.v9.packet(prior, previous.OUT))
    compare((cell, data), control, (updated, out))
    views = audit.cameras(index, control, (updated, out), np.vstack([tri, new]))
    _require(
        all(row["new_stone"] >= row["old_stone"] for row in views)
        and any(
            row["new_stone"] > row["old_stone"] and row["timed_m"] == 13150
            for row in views
        ),
        "No benefit in close view",
    )
    slope = toe.angles(new[changes[owners] & ~hidden])
    details = {
        "geometry": geometry,
        "holds": clear,
        "mats": mat,
        "previous": before,
        "trial": after,
        "slots": cost,
        "shoulder_m": rise,
        "hidden": int(hidden.sum()),
        "edited_vertices": int((q[:, 2] != xyz[:, 2]).sum()),
        "slope_degrees_p50_p90_peak": np.quantile(slope, [0.5, 0.9, 1]).tolist(),
        "max_reach_m": float(reach),
        "collision": physics,
        "views": views,
        "unchanged_terrain_ray_contacts": terrain,
        "rays": len(sight.registered()),
    }
    return entry, updated, out, overlay, details


def build():
    index = src.v9.registered()[0]
    entry, cell, raw, overlay, details = develop(index)
    OUT.mkdir(parents=True, exist_ok=True)
    replacement = packet.write(OUT, entry, cell, raw)
    replacement["group"] = "bench_hypothesis"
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
                source=verify.STONE,
                compared=RUBBLE,
                trace=previous.ID,
                cap_m=fit.CAP,
                nominal_angle=fit.ANGLE,
                study=details,
                warning="Optional preview only. Collision follows the original ground. The cell and the 30 proposal Z edits must be applied and removed together. Keep legacy warnings. Do not combine with stone or rubble.",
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
                cells=[replacement],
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
    print(details["mats"], details["collision"], details["views"])


def replay():
    index = src.v9.registered()[0]
    (item,), report = verify.contents(OUT, PIN, index)
    master = json.loads((OUT / "index.json").read_bytes())
    entry, cell, raw, overlay, details = develop(index)
    _require(
        item["original"] == entry["original"]
        and item["group"] == "bench_hypothesis"
        and item["slots"] == [1, 12, 30, 31, 34]
        and all(item["cell"][k] == v for k, v in cell.items()),
        "Stale bench cell",
    )
    _require(src.v9.packet(item["cell"], OUT) == raw, "Unexpected cell contents")
    _require(
        src.gv.checked(OUT / "roots.json", master["roots_sha256"])
        == src.gv.encode(overlay),
        "Stale mat overlay",
    )
    _require(
        json.loads(src.gv.encode(details)) == report["study"], "Inconsistent audit"
    )
    print("Verified", PIN)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    if parser.parse_args().verify:
        replay()
    else:
        build()
