"""Bind a reusable surface pass to the registered Skyline release, read-only."""

import hashlib
import json
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import art_control as control
from integrations import event_ground, verge_sites
from integrations.verge_corridor import rail_review
from scripts import ground_survey as survey
from touge import art_boundary, ground_finish
from touge.project import sha

RECIPE = Path("routes/skyline.art.toml")
SURVEY = Path("data/processed")
# A frozen receipt is required if the lead re-registers the live survey for
# another build. Both locations must match the exact 4.196 hashes in RECIPE.
FROZEN_EVENTS = survey.folder("skyline") / "events-4196"
EVENTS = Path(".work/skyline/rally-controls/reviewed")
REVIEW = Path(".work/reviews/layby/event/apron.json")
FIELD = Path(".work/skyline/sward-toll/field.json")
WEB = control.WEB
B43 = WEB / "history/b43"


def pinned(file, digest):
    data = file.read_bytes()
    survey.require(hashlib.sha256(data).hexdigest() == digest, f"Stale {file.name}")
    return json.loads(data)


def event_polygons(sites, events):
    """27 contact polygons plus four desktop accessories inside their hosts."""
    placed = {v["id"]: v for v in events["instances"]}
    survey.require(
        len(placed) == len(events["instances"]) == events["count"], "Duplicate event"
    )
    remaining = set(placed)
    holds = []
    for item in sites["placements"]:
        border = sh.Polygon(item["footprint"])
        survey.require(
            item["ok"] and border.is_valid and border.area > 0,
            "Invalid event clearance",
        )
        for key in [item["id"], *item["attached"]]:
            survey.require(key in remaining, "Unknown or repeated event")
            remaining.remove(key)
            x, _, south = placed[key]["transform"]["position"]
            survey.require(
                border.covers(sh.Point(x, -south)),
                "Event is outside registered footprint",
            )
        holds.append(border)
    survey.require(not remaining, "Event missing from surveyed footprints")
    return holds


def apron(apron_review, preview):
    v, f = verge_sites._mesh(B43, preview, "ground")
    idx = np.array(apron_review["ids"])
    entry = next(v for v in preview["meshes"] if v["name"] == "ground")
    survey.require(
        apron_review["frame"] == preview["frame"]
        and apron_review["sha256"] == entry["sha256"]
        and len(idx) == len(np.unique(idx)) == 334
        and idx.min() >= 0
        and idx.max() < len(f),
        "Review apron differs from its B43 control",
    )
    proposal = sh.union_all(sh.polygons(v[f[idx], :2]))
    survey.require(
        abs(proposal.area - apron_review["area_m2"]) < 1.0e-5 and proposal.is_valid,
        "Review apron area or orientation changed",
    )
    return proposal


def bind():
    rules = tomllib.loads(RECIPE.read_text(encoding="utf-8"))
    pin = rules["pin"]
    baseline, digest, _ = control.RECORDS[control.RELEASE]
    survey.require(
        rules["release"] == control.RELEASE
        and rules["project"] == "skyline"
        and rules["frame"] == control.FRAME
        and tuple(rules["origin"]) == control.ORIGIN
        and pin["scenery"] == digest
        and sha(Path("routes/skyline.overrides.json")) == pin["overrides"],
        "Wrong route, baseline, overrides or registration",
    )
    ticket = pinned(baseline, digest)
    ir = Path(ticket["stage"])
    survey.require(
        ticket["mesh"]["mesh_sha256"] == pin["mesh"]
        and sha(ir / "collision.glb") == pin["collision"]
        and sha(FIELD) == pin["sward"] == event_ground.FIELD,
        "Changed surface or sward control",
    )
    event_dir = FROZEN_EVENTS if FROZEN_EVENTS.exists() else EVENTS
    events = pinned(event_dir / "events.json", pin["events"])
    sites = pinned(event_dir / "survey.json", pin["footprints"])
    footprints = event_polygons(sites, events)
    survey.require(
        len(footprints) == 27 and events["count"] == 31, "Wrong event population"
    )
    scene = pinned(B43 / "index.json", pin["archive"])
    proposed = apron(pinned(REVIEW, pin["layby"]), scene)
    road = survey.route(SURVEY / "skyline")
    path = control.path()
    stage = pinned(
        ir / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    with np.load(SURVEY / "skyline/mesh.npz") as m:
        time, axis, finish = rail_review.alignment(stage, m)
    # Map guide -> fitted arc -> timed distance, retaining negative run-in.
    arc = np.interp(path[:, 7], road["s"], road["arc"])
    survey.require(np.max(np.abs(arc - path[:, 0])) < 0.002, "Wrong ride axis")
    drive = np.column_stack(
        [path[:, 7], path[:, 1:4], np.interp(arc, axis, time), path[:, 0]]
    )
    return (
        rules,
        scene,
        road,
        drive,
        finish,
        {"events": (footprints, 2.0), "layby": ([proposed], 2.0)},
    )


def verify_masks(meshes, masks, holds):
    """Independent check in the original, non-welded display triangles."""
    audit = {}
    for name, (mask, _) in masks.items():
        v, f = meshes[name]
        survey.require(
            mask.dtype == np.uint8 and mask.shape == (len(v), 4),
            "Wrong colour channels",
        )
        selected = mask.any(1)[f].any(1)
        audit[name] = {}
        for group, (shapes, margin) in holds.items():
            # Check all triangles touching a potential exclusion, including
            # a guard contained within the interior where no vertex touches.
            tree = sh.STRtree(np.asarray(shapes))
            bad = 0
            active = f[selected]
            for start in range(0, len(active), 32768):
                p = v[active[start : start + 32768], :2]
                bounds = sh.box(*p.min(1).T, *p.max(1).T)
                hits, _ = tree.query(bounds, predicate="dwithin", distance=margin)
                if not len(hits):
                    continue
                spans = sh.convex_hull(sh.multipoints(p[np.unique(hits)]))
                bad += len(tree.query(spans, predicate="dwithin", distance=margin)[0])
            audit[name][group] = bad
            survey.require(not bad, f"{name} appearance enters {group}")
    return audit


def registered():
    rules, scene, road, drive, finish, holds = bind()
    cache = survey.folder("skyline")
    grid, data, meta = survey.reopen(SURVEY, "skyline", cache)
    report = survey.read(cache / "review.json")
    survey.require(
        meta["frame"] == rules["frame"]
        and meta["road"] == rules["pin"]["road"]
        and meta["cache_sha256"] == rules["pin"]["evidence"]
        and all(report.get(k) == v for k, v in meta.items())
        and survey.review_notes(SURVEY, "skyline", Path("routes")) == report["records"],
        "Stale evidence or section review",
    )
    meshes = control.load(tuple(control._WINDOWS))
    registration = control.anchors(meshes)
    masks, summary = ground_finish.paint(
        meshes, road, grid, data, rules["origin"], rules, holds
    )
    summary["contact_failures"] = verify_masks(meshes, masks, holds)
    summary["registration"] = registration
    summary["protected"] = {
        "contacts": 27,
        "events": 31,
        "sward": 21782,
        "apron_m2": float(holds["layby"][0][0].area),
    }
    summary["hashes"] = {
        key: hashlib.sha256(value[0].tobytes()).hexdigest()
        for key, value in masks.items()
    }
    summary["rules"] = sha(RECIPE)
    summary["timed_m"] = float(finish)
    # The release uses the same angular test as the material comparison.
    b, mapping = art_boundary._boundary(meshes["mixed"], meshes["rock"])
    ids, angles = art_boundary.bends(b.xyz, b.edges)
    shared = np.zeros((len(b.xyz), 4), dtype="u1")
    for key, idx in mapping.items():
        used = np.unique(meshes[key][1])
        shared[idx[used]] = masks[key][0][used]
    for key, idx in mapping.items():
        used = np.unique(meshes[key][1])
        survey.require(
            np.array_equal(shared[idx[used]], masks[key][0][used]),
            "A split texture seam changed material weight",
        )
    stat = art_boundary.station(b.xyz[ids], control.path())
    for row in report["windows"]:
        hit = (stat.guide >= row["from"]) & (
            (stat.guide < row["to"]) if row is not report["windows"][-1] else True
        )
        for side, which in (("left", stat.left > 0), ("right", stat.left <= 0)):
            take = hit & which & (angles > 60)
            row[side]["corners"] = int(take.sum())
            row[side]["blended"] = int(np.sum(shared[ids[take], 3] == 255))
    survey.require(
        sum(
            row[side]["corners"]
            for row in report["windows"]
            for side in ("left", "right")
        )
        == summary["over60"]
        == 3745,
        "Corner census changed",
    )
    (cache / "masks.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return rules, scene, drive, report, meshes, masks, summary


if __name__ == "__main__":
    result = registered()
    print(json.dumps(result[-1], indent=2))
