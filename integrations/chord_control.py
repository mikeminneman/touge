"""Registered, optional straight cable intervals on a separate prepared copy.

Apply after coping, before utilities and native planting. Verify again on
the completed marker, apron and gutter registers before accepting the fit.
"""

import argparse
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import coping_control as wall
from integrations import marker_builder, utility_spans, visual_chords, visual_native
from integrations import rail_occlusion as rails
from touge.acr import _require
from touge.project import sha
from touge.survey import write_json

_read = wall._read
_digest = wall._digest
REVIEW = "roadside-review.json"
GUTTER = "render/touge_gutter.json"
STAGE = "stage.json"


def _display(folder, stage, markers):
    collision = sha(folder / "collision.glb")
    path = rails._display(folder, collision, stage["id"])
    info = _read(folder / GUTTER)
    _require(
        info["marker_sha256"] == sha(markers)
        and info["stage_sha256"] == sha(folder / STAGE)
        and info["collision_sha256"] == collision
        and info["surface_sha256"] == sha(path),
        "Stale chord display, marker or collision",
    )
    _, _, materials = wall._materials(folder)
    # Include the whole TIN at material boundaries, including gutters.
    return rails._display_mesh(path)[:2], materials


def _pin(survey):
    return {k: sha(survey / k) for k in ("road.npz", "mesh.npz", "scenery.geojson")}


def _utilities(stage, survey, *, camera=False):
    origin = stage["coordinates"]["origin"]
    path = utility_spans.ROOT / "routes" / (survey.name + ".utility.toml")
    stamp = sha(path)
    cfg = tomllib.loads(path.read_text("utf8"))
    if camera:
        from integrations import utility_camera

        profile, profile_sha = utility_camera._profile(survey.name)
        cfg["last_drawn_pole"] = profile["last_drawn_pole"]
        cfg["terminal"] = profile["terminal"]
    roots, lines, _ = utility_spans.register(
        cfg, survey, [origin["easting"], origin["northing"]]
    )
    drawn = utility_spans.approved(cfg)
    layout, _ = utility_spans.generate(drawn, roots, lines)
    obstacles = visual_chords.utility_exclusions(
        roots,
        utility_spans.parts(drawn, roots, lines),
        cfg.get("terminal", {}).get("radius_m", utility_spans.RADIUS),
    )
    _require(stamp == sha(path), "Utility file changed during chord fit")
    expected = {"source": stamp, "geometry": _digest(layout)}
    if camera:
        expected["camera_profile"] = profile_sha
    return obstacles, expected


def _fence(stage, mode):
    from integrations import path_fence

    cfg, stamp = path_fence._review(stage)
    runs = path_fence._runs(cfg, mode)
    local = path_fence._local(runs, stage["coordinates"]["origin"])
    layout, _ = path_fence.generate(local)
    # Reserve each full projected strip independently, including the open gap.
    obstacles = []
    for group in utility_spans._quads(layout):
        obstacles.extend(sh.convex_hull(sh.multipoints(group[:, :, ::2])))
    return obstacles, {"mode": mode, "source": stamp, "geometry": _digest(layout)}


def _postfit(stage, count, utility, fence=None):
    """Reject additions outside the registered fence, utility and native passes."""
    obj = stage["objects"]
    meta = stage["validation"]
    items = obj["instances"]
    _require(
        0 < count <= len(items) and len({r["id"] for r in items}) == len(items),
        "Lost or repeated object during cable fit",
    )
    after = items[count:]
    allowed = set()
    if fence:
        from integrations import path_fence

        registered = path_fence._registered(stage)
        _require(registered is not None, "Missing planned path fence")
        selected, _ = registered
        receipt = meta["path_fence"]
        group, after = after[: len(selected)], after[len(selected) :]
        _require(
            receipt["mode"] == fence["mode"]
            and receipt["source_sha256"] == fence["source"]
            and _digest(selected) == fence["geometry"]
            and {r["template"] for r in group} == selected.keys(),
            "Wrong path fence layout after chord fit",
        )
        allowed.update(selected)
    else:
        _require("path_fence" not in meta, "Unplanned path fence")
    if utility:
        selection = utility_spans._selection(obj)
        receipt = meta.get("utility", {})
        _require(
            selection
            and receipt.get("enabled") is True
            and receipt.get("collision") is False
            and receipt.get("source_sha256") == utility["source"]
            and receipt.get("camera", {}).get("profile_sha256")
            == utility.get("camera_profile")
            and _digest(selection) == utility["geometry"]
            and receipt.get("furniture_sha256")
            == utility_spans._digest(utility_spans._selection(obj, utility=False)),
            "Wrong utility layout after chord fit",
        )
        allowed.update(selection)
        after = [r for r in after if r["template"] not in selection]
    else:
        _require("utility" not in meta, "Unplanned utility layout")
    palette = {k for k, *_ in visual_native.PALETTE}
    for name, prefix, permitted in (
        ("native_canopy", "stand_", {visual_native.STAND_TEMPLATE}),
        ("native_cover", "verge_", palette),
    ):
        record = meta.get(name)
        if record is None:
            continue
        n = record["instances"]
        group, after = after[:n], after[n:]
        keys = {r["template"] for r in group}
        _require(
            len(group) == n > 0
            and keys <= permitted
            and all(r["id"].startswith(prefix) for r in group)
            and _digest(group) == record["instances_sha256"],
            "Unregistered plants after chord fit",
        )
        allowed.update(keys & palette)
    if "minami_canopy" in meta:
        from integrations import minami_native

        n = minami_native.verify_group(stage)
        keys = set(minami_native.PINES)
        _require(
            len(after) == n == minami_native.TOTAL
            and all(row["template"] in keys for row in after)
            and keys.isdisjoint(row["template"] for row in items[:-n])
            and keys.isdisjoint(allowed),
            "Unexpected Minami group after chord fit",
        )
        allowed.update(keys)
        after = []
    for k in allowed:
        tpl = obj["templates"][k]
        _require(
            tpl["decor"] is True and not any(b["shapes"] for b in tpl["bodies"]),
            "New collision after chord fit",
        )
    _require(not after, "Unregistered extra object after chord fit")
    return allowed


def _fixed(stage, count, additions):
    """Hash every original template, pose and gate, including non-rail objects."""
    obj = stage["objects"]
    meta = stage["validation"]
    extra = len(obj["instances"]) - count
    minami = (
        "minami_canopy" in meta and set(meta["minami_canopy"]["templates"]) <= additions
    )
    fixed = {
        **obj,
        "instances": obj["instances"][:count],
        "templates": {k: t for k, t in obj["templates"].items() if k not in additions},
        "scenery": {
            k: v
            for k, v in obj["scenery"].items()
            if k not in ("ground_cover", "ground_cover_colliders", "procedural_trees")
            and not (minami and k == "minami_trees")
        },
    }
    for key in ("instances_total", "instances_in_corridor"):
        fixed[key] -= extra
    fixed["render"] = {
        k: v for k, v in obj["render"].items() if k not in ("prototypes", "triangles")
    }
    checks = {
        k: v
        for k, v in meta.items()
        if k not in ("native_cover", "native_canopy", "utility", "path_fence")
        and not (minami and k == "minami_canopy")
    }
    checks["roadside"] = {k: v for k, v in meta["roadside"].items() if k != "chords"}
    sources = {k: v for k, v in stage["sources"].items() if k != "attribution"}
    return _digest(
        {**stage, "objects": fixed, "validation": checks, "sources": sources}
    )


def _check_walls(stage, review, posts, materials, collision):
    check = stage["validation"]["roadside"].get("coping")
    if check:
        _require(
            check["collision"] == collision
            and check["review"] == review
            and check["strips"] == wall._strip_digest(stage)
            and check["posts"] == _digest(posts)
            and check["materials"] == materials,
            "Stale pre-chord wall registration",
        )


def apply(
    target,
    survey,
    control,
    *,
    history=None,
    obstacles=(),
    path_fence=None,
    utility=False,
    utility_camera=False,
):
    """Fit a fresh, unplanted copy. Write only the new paired IR and review."""
    _require(
        not utility_camera or utility, "Camera-aware cable fit requires utility spans"
    )
    stamp = sha(control)
    paths = _read(control)
    folder = Path(paths["prepared"])
    markers = Path(paths["markers"])
    if history is None:
        root = Path(__file__).resolve().parents[1]
        history = root / "site/generated/projects" / survey.name / "history"
    preview, index = wall._archive(history, sha(Path(paths["report"])))
    pins = index["hashes"]
    _require(
        folder.resolve() != target.resolve()
        and not (target / "render/touge_surface.glb").exists()
        and not (target / STAGE).samefile(folder / STAGE)
        and not (target / REVIEW).samefile(folder / REVIEW),
        "Chord fit requires a separate fresh stage",
    )
    stage = _read(target / STAGE)
    meta = stage["validation"]
    origin = stage["coordinates"]["origin"]
    controls = {k: sha(folder / k) for k in (STAGE, "collision.glb", REVIEW)}
    source = _pin(survey)
    _require(
        paths.get("gutters")
        and paths.get("slim_markers")
        and survey.name == stage["id"] == index["project"]
        and [origin["easting"], origin["northing"]] == index["origin"][:2]
        and not (
            {"native_cover", "native_canopy", "minami_canopy", "utility", "path_fence"}
            & meta.keys()
        )
        and "chords" not in meta["roadside"]
        and all(sha(target / k) == v for k, v in controls.items())
        and all(controls[k] == pins[k] for k in (STAGE, "collision.glb"))
        and all(pins[k] == v for k, v in source.items())
        and all(
            sha(folder / k) == v for k, v in pins.items() if k.startswith("render/")
        )
        and sha(markers) == pins["markers"],
        "Stale or incompatible dry chord register",
    )
    posts = wall._marker_plan(folder, markers, survey)
    display, materials = _display(folder, stage, markers)
    collision = controls["collision.glb"]
    _check_walls(stage, controls[REVIEW], posts, materials, collision)
    _, features, _ = rails._registered(survey, stage)
    terrain, faces, road = rails._surface(folder / "collision.glb", meta)
    xyz = np.asarray([p["position"] for p in posts])
    extra, expected = (
        _utilities(stage, survey, camera=utility_camera) if utility else ([], None)
    )
    if path_fence is not None:
        reserve, fence = _fence(stage, path_fence)
        extra.extend(reserve)
    review = _read(target / REVIEW)
    edits, result = visual_chords.plan(
        stage,
        review,
        features,
        road,
        display,
        (terrain, faces),
        xyz[:, ::2],
        marker_builder.RADIUS,
        obstacles=[*obstacles, *extra],
    )
    _require(result["bays"] > 0, "No eligible cable interval")
    updated = visual_chords.apply(stage, edits)
    runs, support, _ = rails._decode(stage, updated, features)
    rails._link_checks(runs, features, support)
    count = len(stage["objects"]["instances"])
    with TemporaryDirectory(dir=target) as temp:
        tmp = Path(temp)
        write_json(tmp / REVIEW, updated)
        receipt = {
            "control_preview": sha(preview / "index.json"),
            "control_stage": controls[STAGE],
            "control_markers": pins["markers"],
            "control_review": controls[REVIEW],
            "control_strips": wall._strip_digest(_read(folder / STAGE)),
            "collision": collision,
            "materials": materials,
            "posts": _digest(posts),
            "survey": source,
            "utility": expected,
            "review": sha(tmp / REVIEW),
            "strips": wall._strip_digest(stage),
            "count": count,
            "fixed": _fixed(stage, count, set()),
            "result": result,
        }
        if path_fence is not None:
            receipt["path_fence"] = fence
        meta["roadside"]["chords"] = {**receipt, "digest": _digest(receipt)}
        write_json(tmp / STAGE, stage)
        _require(
            sha(control) == stamp
            and _pin(survey) == source
            and all(
                sha(target / k) == sha(folder / k) == v for k, v in controls.items()
            )
            and sha(markers) == pins["markers"],
            "Chord register changed during planning",
        )
        (tmp / REVIEW).replace(target / REVIEW)
        (tmp / STAGE).replace(target / STAGE)
    return result


def _validate(stage, receipt, review, posts, materials, collision):
    proof = {k: v for k, v in receipt.items() if k != "digest"}
    _require(receipt["digest"] == _digest(proof), "Changed chord receipt")
    count = receipt["count"]
    additions = _postfit(stage, count, receipt["utility"], receipt.get("path_fence"))
    _require(
        receipt["review"] == review
        and receipt["strips"] == wall._strip_digest(stage)
        and receipt["fixed"] == _fixed(stage, count, additions)
        and receipt["collision"] == collision
        and receipt["posts"] == _digest(posts)
        and receipt["materials"] == materials,
        "Final chord geometry, register, materials or posts changed",
    )
    check = stage["validation"]["roadside"].get("coping")
    if check:
        _require(
            check["review"] == receipt["control_review"]
            and check["strips"] == receipt["control_strips"]
            and check["collision"] == collision
            and check["posts"] == _digest(posts)
            and check["materials"] == materials,
            "Pre-chord wall control changed",
        )


def verify(folder, markers, survey):
    """Recompute all marker choices and compare the delivered dry or planted IR."""
    stage = _read(folder / STAGE)
    receipt = stage["validation"]["roadside"]["chords"]
    _require(_pin(survey) == receipt["survey"], "Changed chord survey")
    posts = wall._marker_plan(folder, markers, survey)
    _, materials = _display(folder, stage, markers)
    _validate(
        stage,
        receipt,
        sha(folder / REVIEW),
        posts,
        materials,
        sha(folder / "collision.glb"),
    )
    return receipt["result"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "markers", "survey"):
        parser.add_argument(name, type=Path)
    print("Final cable intervals", verify(**vars(parser.parse_args())))
