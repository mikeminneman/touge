"""Route-wide counts and local FY2019 ground tests, all in metres."""

import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import sector_a_evidence as evidence
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_source as src
from touge import art_boundary
from touge.acr import _require
from touge.project import sha

CABLE = "lp/roadside/a8f81d7fa28b10159c79/guardrail/left/inferred/817233"
WALL = "lp/roadside/fd4b8c6debe3ee34410b/retaining_wall/left/666291"
SOUTH = (
    "lp/roadside/964ca87c268eecf874e8/guardrail/left/202817",
    "lp/roadside/964ca87c268eecf874e8/guardrail/left/279978",
)
OVERRIDES = Path("routes/skyline.overrides.json")
MANUAL = "083593723e82a5eaf8ebf916b8c00b023b1bf2534b72030aef4b252ee6a601d4"
SECTORS = {
    "a": "f2f5e94b128145ad648e7bfab20cde95c464f97b710c183c269836be2da7f6f5",
    "c": "255751bfc252c006f841fc1cf004132d3ffcadb536a55a15fa1ece0db7667740",
}


def route(mesh, rails, walls, extra):
    _require(sha(OVERRIDES) == MANUAL, "Overrides changed")
    manual = json.loads(OVERRIDES.read_bytes())
    extra["overrides_sha256"] = MANUAL
    extra["masked_ids"] = [
        uid
        for uid, row in manual.items()
        if uid.startswith("lp/roadside/") and row.get("preview") is False
    ]
    _require(not {CABLE, WALL} & manual.keys(), "Manual control")
    protected = {
        uid for row in extra["links"] for uid in (row["id"], *row["anchor_ids"])
    }
    timing = json.loads((src.art_control.WEB / "timing.json").read_bytes())
    guide, timed = np.array(timing["samples"]).T
    runs = rails + walls
    pieces = [
        grade.edges(mesh[s]["xyz"][a:b]) for r in runs for s, a, b in r["parts"][:1]
    ]
    xyz = np.vstack(pieces)
    projection = art_boundary.station(xyz, src.art_control.path())
    t = np.interp(projection.guide, guide, timed)
    cursor = 0
    for r, p in zip(runs, pieces, strict=True):
        j = slice(cursor, cursor + len(p))
        _require(
            np.all((projection.left[j] > 0) == (r["side"] == "left")),
            "Mismatched road side",
        )
        r.update(
            guide_m=[
                float(projection.guide[j].min()),
                float(projection.guide[j].max()),
            ],
            timed_m=[float(t[j].min()), float(t[j].max())],
            protected=r["id"] in protected or r["id"] in manual or r["manual"],
        )
        cursor += len(p)
    return runs


def quality(t, b, a, z):
    x = slice(a, z)
    return {
        "min_top_m": float(t.lo[x].min()),
        "min_bottom_m": float(b.lo[x].min()),
        "max_bottom_m": float(b.hi[x].max()),
        "fully_below_m": float(t.buried[x].sum()),
        "any_contact_m": float(b.buried[x].sum()),
        "uncertain_spans": int((~(b.ok[x] & t.ok[x])).sum()),
        "max_gap_m": float(np.max(t.gap[x] * t.length[x])),
        "max_overlap_m": float(np.max(t.overlap[x] * t.length[x])),
    }


def audit(mesh, rails, walls, v, name):
    total = {}
    for slot, runs in [(31, rails), (33, walls)]:
        q = mesh[slot]["xyz"].astype(float)
        t, b = [v.profile(q[:, idx]) for idx in [[0, 1], [3, 2]]]
        for r in runs:
            if slot == 31:
                r[name] = {"bands": [quality(t, b, a, z) for a, z in r["bands"]]}
            else:
                _, a, z = r["parts"][0]
                lip = quality(t, b, a, z)
                lip["daylight_m"] = float((b.length[a:z] - b.buried[a:z]).sum())
                r[name] = {"lip": lip}
    top, foot = [v.profile(mesh[34]["xyz"][:, idx]) for idx in [[0, 1], [3, 2]]]
    centres = np.array(
        [
            mesh[34]["xyz"][a:b, 0].astype(float).mean(0)
            for r in rails
            for a, b in r["posts"]
        ]
    )
    mid = v.profile(np.repeat(centres[:, None], 2, axis=1))
    _require(mid.ok.all(), "Missing post centre")
    cursor = 0
    for r in rails:
        checks = []
        for a, b in r["posts"]:
            checks.append(
                {
                    "centre_top_m": float(mid.lo[cursor]),
                    "min_top_m": float(top.lo[a:b].min()),
                    "max_foot_m": float(foot.hi[a:b].max()),
                    "covered": bool(np.all(top.ok[a:b])),
                }
            )
            cursor += 1
        r[name]["posts"] = checks
    lip = [r[name]["lip"] for r in walls]
    cable = [r[name]["bands"] for r in rails]
    total.update(
        cable_runs=len(cable),
        low_contact_runs=sum(t[0]["min_bottom_m"] < 0 for t in cable),
        top_buried_runs=sum(t[-1]["min_top_m"] < 0 for t in cable),
        low_contact_m=sum(t[0]["any_contact_m"] for t in cable),
        low_buried_m=sum(t[0]["fully_below_m"] for t in cable),
        top_buried_m=sum(t[3]["fully_below_m"] for t in cable),
        uncertain_cable_runs=sum(any(q["uncertain_spans"] for q in t) for t in cable),
        posts=cursor,
        post_centres_buried=int((mid.lo < 0).sum()),
        post_rims_floating=int((foot.hi.reshape(-1, 8).max(1) > 0).sum()),
        post_rims_uncertain=int((~top.ok.reshape(-1, 8).all(1)).sum()),
        walls=len(walls),
        lip_buried=sum(t["min_top_m"] < 0 for t in lip),
        exposed_toe=sum(t["max_bottom_m"] > 0 for t in lip),
        lip_buried_m=sum(t["fully_below_m"] for t in lip),
        toe_daylight_m=sum(t["daylight_m"] for t in lip),
        uncertain_lips=sum(t["uncertain_spans"] > 0 for t in lip),
    )
    return total


def status(runs):
    for r in runs:
        d = r["display"]
        if "lip" in d:
            issue = d["lip"]["min_top_m"] < 0 or d["lip"]["max_bottom_m"] > 0
            unknown = d["lip"]["uncertain_spans"]
        else:
            issue = d["bands"][0]["min_bottom_m"] < 0 or any(
                p["max_foot_m"] > 0 for p in d["posts"]
            )
            unknown = d["bands"][0]["uncertain_spans"] or any(
                not p["covered"] for p in d["posts"]
            )
        decision = "observed_clear"
        if unknown:
            decision = "coverage_hold"
        if issue:
            decision = "geometry_hold"
        if r["id"] in SOUTH:
            decision = "road_cut_hold"
        if r["protected"]:
            decision = "protected_reference"
        elif r["id"] in (CABLE, WALL):
            _require(issue and not unknown, "Unconfirmed preview defect")
            decision = (
                "steel_height_diagnostic" if r["id"] == CABLE else "plinth_preview"
            )
        r["decision"] = decision
    return dict(Counter(r["decision"] for r in runs))


def margins(parts, roots, groups):
    q = np.vstack([xyz for _, _, _, xyz in parts]).astype(float)
    shapes = sh.convex_hull(sh.multipoints(q[:, :, :2]))
    tree = sh.STRtree(shapes)
    result = {
        k: float(sh.distance(shapes, t.geometries[t.nearest(shapes)]).min())
        for k, t in groups.items()
        if k not in ("rail", "post", "low_rail", "wall")
    }
    pts = sh.points(roots[:, :2])
    gap = sh.distance(pts, shapes[tree.nearest(pts)]) - roots[:, 2]
    result["v9_envelopes"] = float(gap.min())
    for key, pin in SECTORS.items():
        file = src.HOME.parent / "sectors" / key / "plants.jsonl"
        _require(sha(file) == pin, "Stale sector")
        records = np.array(
            [
                [r[2], -r[4], r[12]]
                for r in map(json.loads, file.read_bytes().splitlines())
            ]
        )
        pts = sh.points(records[:, :2])
        result["sector_" + key] = float(
            (sh.distance(pts, shapes[tree.nearest(pts)]) - records[:, 2]).min()
        )
    _require(
        min(result.values()) > 0.025
        and result["deck"] > 0.25
        and result["edge"] > 0.25
        and result["delineator"] > 0.15
        and result["paint"] > 0.50,
        "Civil obstruction",
    )
    return result


def trace(mesh, r):
    s, a, b = r["parts"][0]
    return grade.edges(mesh[s]["xyz"][a:b])


def raw_probe(mesh, proposed, runs, v):
    rows = [r for r in runs if r["id"] in (CABLE, WALL, *SOUTH)]
    xy = np.vstack([trace(mesh, r)[:, :2] for r in rows])
    pts, kinds, names = evidence.crop(xy)
    _require(
        names == ["08MF7077", "08MF8069", "08NF0115", "08NF0116"], "Wrong ground probe"
    )
    for r in rows:
        p = trace(mesh, r)
        line = sh.LineString(p[:, :2])
        use = sh.dwithin(sh.points(pts[:, :2]), line, 0.10)
        target = pts[use]
        surface = v.profile(np.repeat(target[:, None, :], 2, axis=1))
        ground = (kinds[use] == 2) & surface.ok
        delta = surface.lo[ground]
        along = sh.line_locate_point(line, sh.points(target[:, :2]))
        old = np.interp(along, grade.walk(p), p[:, 2])
        result = {
            "ground_points": len(delta),
            "p90_absolute_ground_mesh_m": float(np.quantile(abs(delta), 0.9)),
            "ground_above_control": int((target[ground, 2] > old[ground]).sum()),
            "ground_rejected": int(((kinds[use] == 2) & ~surface.ok).sum()),
        }
        if "bands" in r:
            a, b = r["bands"][-1]
            for name, m in [("control", mesh), ("trial", proposed)]:
                top = grade.edges(m[31]["xyz"][a:b])
                h = np.interp(along, grade.walk(p), top[:, 2])
                near = (kinds[use] == 1) & (abs(target[:, 2] - h) < 0.12)
                result[name + "_near_top_hits"] = int(near.sum())
                result[name + "_occupied_metre_bins"] = len(
                    np.unique(np.floor(along[near]))
                )
        r["local_laser"] = result
    return {
        n: sha(Path("data/raw/2019/LP/Ground/08") / n[2:4] / n[4:6] / (n + ".zip"))
        for n in names
    }
