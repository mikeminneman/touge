"""Replay approved, unedited retaining walls against a registered dry display."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import (
    gutter_builder,
    marker_builder,
    roadside,
    stage_preview,
    trees,
    verge_banks,
    verge_sites,
    visual_coping,
)
from touge import acr, terrain_ir
from touge.acr import _require
from touge.project import sha
from touge.survey import write_json
from touge.terrain import perimeter


def _read(path):
    return json.loads(path.read_bytes())


def _digest(data):
    raw = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def _archive(history, report):
    matches = []
    for path in history.glob("b*/index.json"):
        index = _read(path)
        if index["hashes"]["report"] == report:
            matches.append((path.parent, index))
    _require(len(matches) == 1, "Coping requires a unique local dry preview")
    return matches[0]


def _marker_plan(folder, marker_path, survey):
    stage = _read(folder / "stage.json")
    exclusions = marker_builder.exclusions(stage)
    posts = marker_builder.survey_plan(folder, survey, exclusions)
    raw = _read(marker_path)
    _require(
        posts
        and raw
        == {
            "stage_sha256": sha(folder / "stage.json"),
            "apron_gates": {str(k): v for k, v in exclusions.items()},
            "width_m": marker_builder.WIDTH,
            "count": len(posts),
            "posts": posts,
        },
        "Coping marker registration changed",
    )
    return posts


def _materials(folder):
    points, faces, paving, drains = gutter_builder.read_surface(folder)
    mask = np.ones(len(faces), dtype=bool)
    mask[paving] = False
    mask[drains] = False
    return (
        points,
        faces[mask],
        {
            "ground": sha(folder / "render" / gutter_builder.SURFACE),
            "compact": sha(folder / "render/touge_surface.glb"),
            "apron": sha(folder / "render/touge_apron_surface.glb"),
            "paving": _digest(paving.tolist()),
            "gutters": _digest(drains.tolist()),
        },
    )


def _registered_guard(road, folder, preview, index, posts):
    origin = np.asarray(index["origin"], float)
    points, grass, materials = _materials(folder)
    ground = verge_sites._mesh(preview, index, "ground")
    verge_banks._partition(folder, preview, index, ground, origin)
    xyz = np.asarray([r["position"] for r in posts])
    corners, _ = verge_sites._mesh(preview, index, "markers")
    _require(
        len(corners) == len(posts) * 8
        and np.allclose(
            corners.reshape(-1, 8, 3).mean(1) - [0.0, 0.0, 0.45],
            stage_preview.local(xyz, origin[2]),
            atol=0.0006,
            rtol=0,
        ),
        "Coping marker preview disagrees with controls",
    )
    obstacles = []
    for layer in ("touge_side_post", "touge_side_cable", "touge_gutter"):
        v, f = verge_sites._mesh(preview, index, layer)
        obstacles.extend(sh.convex_hull(sh.multipoints(v[f, :2] * [1, -1])))
    return visual_coping.Guard(
        road, points, grass, xyz[:, [0, 2]], marker_builder.RADIUS, obstacles=obstacles
    ), materials


def _eligible(record, p):
    return (
        record["category"] == "retaining_wall"
        and record["status"] == "placed"
        and p["category"] == record["category"]
        and p.get("method") == "steep_ground_profile"
        and p.get("preview") is True
        and not p.get("skip")
        and not p.get("override")
        and not p.get("conflicts")
        and p.get("heights_m") is not None
    )


def _replace(objects, instances, prefix, original, trial, *, plinth=False):
    _require(len(original) == len(trial) > 0, "Coping strip count changed")

    def totals(parts):
        counts = Counter()
        for role, line, _, _ in parts:
            counts[role] += len(line) - 1
        return counts

    # A new panel break may move segments between adjacent strips.
    _require(totals(original) == totals(trial), "Coping changed triangle counts")
    for k, (old, new) in enumerate(zip(original, trial, strict=True)):
        key = f"{prefix}_{k}"
        template, pose = roadside._strip(key, *old)
        _require(
            old[0] == new[0]
            and objects["templates"][key] == template
            and instances[key] == pose,
            "Coping source strip mismatch",
        )
        new_template, new_pose = roadside._strip(key, *new)
        if old[0] == "curb" and not plinth:
            _require(
                (template, pose) == (new_template, new_pose), "Coping moved the kerb"
            )
        objects["templates"][key] = new_template
        instances[key].update(new_pose)


def _replay(stage, review, features, collision, road, guard):
    obj = stage["objects"]
    instances = {r["id"]: r for r in obj["instances"]}
    _require(len(instances) == len(obj["instances"]), "Ambiguous strip identities")
    origin = stage["coordinates"]["origin"]
    selected = []
    for row in review:
        f = features[row["id"]]
        if _eligible(row, f["properties"]):
            selected.append((row, f, roadside._world(f, origin)))
    _require(selected, "No measured wall candidates")
    floor = trees._heights(
        np.concatenate([v[:, ::2] for _, _, v in selected]), *collision
    )
    results = {}
    forbidden = road.buffer(0.08)
    sh.prepare(forbidden)
    start = 0
    for record, feature, base in selected:
        inputs = (feature, base, floor[start : start + len(base)], road, forbidden)
        start += len(base)
        before, original = roadside._geometry(*inputs)
        after, trial = roadside._geometry(*inputs, guard=guard)
        status = after.pop("coping", None)
        _require(
            status
            and before == after
            and before["status"] == "placed"
            and before | {"prefix": record["prefix"]} == record,
            "Coping changed the placement record",
        )
        updated = trial
        if guard.graded and status == "continuous":
            from integrations.civil_wall import footing

            updated = footing(feature, base, trial, guard)
        _replace(
            obj,
            instances,
            record["prefix"],
            original,
            updated,
            plinth=updated is not trial,
        )
        results[record["id"]] = status
    _require("continuous" in results.values(), "No eligible wall passed the guard")
    return results


def _strip_digest(stage):
    objects = stage["objects"]
    return _digest(
        {
            "templates": {
                k: v
                for k, v in objects["templates"].items()
                if k.startswith(roadside.PREFIX)
            },
            "instances": [
                r
                for r in objects["instances"]
                if r["template"].startswith(roadside.PREFIX)
            ],
        }
    )


def apply(target, survey, control, *, history=None, graded=False):
    """Run after scenery generation and before any planting in a fresh IR."""
    paths = _read(control)
    folder = Path(paths["prepared"])
    marker = Path(paths["markers"])
    _require(
        folder.resolve() != target.resolve()
        and not (target / "render/touge_surface.glb").exists()
        and not (target / "stage.json").samefile(folder / "stage.json"),
        "Coping requires a separate, fresh build",
    )
    if history is None:
        root = Path(__file__).resolve().parents[1]
        history = root / "site/generated/projects" / survey.name / "history"
    preview, index = _archive(history, sha(Path(paths["report"])))
    pins = index["hashes"]
    stage, doc, data = terrain_ir._read(target)
    meta = stage["validation"]
    origin = stage["coordinates"]["origin"]
    _require(
        paths.get("gutters")
        and paths.get("slim_markers")
        and stage["id"] == survey.name == index["project"]
        and [origin["easting"], origin["northing"]] == index["origin"][:2]
        and "native_cover" not in meta
        and "coping" not in meta["roadside"]
        and sha(marker) == pins["markers"]
        and all(
            sha(folder / k) == pins[k] == sha(target / k)
            for k in ("stage.json", "collision.glb")
        )
        and sha(folder / "roadside-review.json") == sha(target / "roadside-review.json")
        and all(
            sha(survey / k) == pins[k]
            for k in ("road.npz", "mesh.npz", "scenery.geojson")
        )
        and pins["scenery.geojson"] == meta["roadside"]["scenery_sha256"],
        "Stale coping control or survey",
    )
    posts = _marker_plan(folder, marker, survey)
    vertices, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    grid = vertices[:count].reshape(-1, meta["columns"], 3)
    road = sh.Polygon(perimeter(grid)[:, ::2])
    guard, materials = _registered_guard(road, folder, preview, index, posts)
    guard.graded = graded
    features = _read(survey / "scenery.geojson")["features"]
    source = {f["id"]: f for f in features}
    _require(len(source) == len(features), "Ambiguous feature IDs")
    results = _replay(
        stage,
        _read(target / "roadside-review.json"),
        source,
        terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS),
        road,
        guard,
    )
    checks = {
        "control_stage": pins["stage.json"],
        "control_preview": sha(preview / "index.json"),
        "control_markers": pins["markers"],
        "posts": _digest(posts),
        "materials": materials,
        "collision": pins["collision.glb"],
        "review": sha(target / "roadside-review.json"),
        "strips": _strip_digest(stage),
        "walls": results,
    }
    if graded:
        checks["graded"] = True
    meta["roadside"]["coping"] = checks
    write_json(target / "stage.json", stage)
    return dict(Counter(results.values()))


def verify(folder, markers, survey):
    """Recheck regenerated output, including a fresh setback search."""
    stage = _read(folder / "stage.json")
    check = stage["validation"]["roadside"]["coping"]
    if "chords" in stage["validation"]["roadside"]:
        # The chord pass first proves all five original wall pins on the exact
        # pre-edit copy. Verify both ends of the transition, including every
        # post-fit strip, the full review and all marker choices.
        from integrations import chord_control

        chord_control.verify(folder, markers, survey)
        return dict(Counter(check["walls"].values()))
    _require(
        check["collision"] == sha(folder / "collision.glb")
        and check["review"] == sha(folder / "roadside-review.json")
        and check["strips"] == _strip_digest(stage)
        and check["posts"] == _digest(_marker_plan(folder, markers, survey))
        and check["materials"] == _materials(folder)[2],
        "Coping changed terrain, masks, markers or strip geometry after fit",
    )
    return dict(Counter(check["walls"].values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("markers", type=Path)
    parser.add_argument("survey", type=Path)
    print("Final wall coping", verify(**vars(parser.parse_args())))
