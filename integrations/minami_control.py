"""Bind the optional Minami tree group to its independent private companion."""

import json
import math
import re

from integrations import minami_native, minami_plan, minami_receipt, visual_native
from touge.acr import _require
from touge.project import sha

GROUP = minami_native.GROUP


def selected(run, active):
    """Paths stay private. Only a complete, separately pinned pair is valid."""
    keys = {k for k in run if k.startswith("minami_")}
    if not active:
        _require(not keys, "Unexpected Minami selection")
        return False
    _require(
        keys == {"minami_stand", "minami_sha256"}
        and run.get("id") == "TougeSkylinePilot"
        and run.get("flank_trial") == "extended"
        and run.get("gutter_extension") == "both"
        and all(
            isinstance(run.get(k), str)
            and run[k]
            and not run[k].startswith(("//", "\\\\"))
            for k in ("plant_plan", "minami_stand")
        )
        and all(
            isinstance(run.get(k), str) and re.fullmatch("[0-9a-f]{64}", run[k])
            for k in ("plant_sha256", "minami_sha256")
        ),
        "Expected a registered Minami companion with both gutters and extended flanks",
    )
    return True


def envelopes(stage):
    """Reserve whole guard discs against both generations of gutter cuts."""
    import shapely as sh

    n = minami_native.verify_group(stage)
    if not n:
        return []
    group = stage["validation"][GROUP]
    guards = [i["guard"] for i in group["registration"]["plan"]["instances"]]
    _require(len(guards) == n, "Missing Minami guard envelopes")
    # Circumscribe each disc. An inscribed polygon can miss a grazing contact.
    ratio = 1 / math.cos(math.pi / 64)
    return [sh.Point(x, -y).buffer(r * ratio, quad_segs=16) for x, y, _, _, r in guards]


def summary(stage, report):
    """No native mesh data, private paths or guard coordinates in public summaries."""
    n = (
        minami_receipt.verify_group(stage, report)
        if report is not None
        else minami_native.verify_group(stage)
    )
    if not n:
        return None
    info = stage["validation"][GROUP]
    return {
        "count": n,
        "lod0_triangles": info["lod0_triangles"],
        "plan_sha256": info["plan_sha256"],
        "parent_sha256": info["parent_sha256"],
        "instances_sha256": info["instances_sha256"],
        "crowns_sha256": visual_native.digest(info["preview"]),
        "trees": stage["validation"]["trees"]["statuses"]["placed"]
        + stage["validation"]["native_canopy"]["instances"]
        + n,
    }


def manifest(base, paths, prepared, stage, report):
    """Require exact parent and companion snapshots even after a new planting run."""
    info = summary(stage, report)
    if not selected(paths, info is not None):
        return None
    parent = base / paths["plant_plan"]
    companion = base / paths["minami_stand"]
    group = stage["validation"][GROUP]
    _require(
        parent.is_file()
        and companion.is_file()
        and not parent.samefile(companion)
        and sha(companion) == paths["minami_sha256"]
        and sha(parent) == paths["plant_sha256"],
        "Changed Minami or parent snapshot",
    )
    doc = json.loads(companion.read_bytes())
    plan = minami_plan.read_plan(doc)
    _require(
        visual_native.digest(doc) == visual_native.digest(group["registration"])
        and plan["parent_file_sha256"] == paths["plant_sha256"]
        and plan["parent_sha256"] == info["parent_sha256"]
        and plan["surfaces"].keys() == minami_plan.SURFACES.keys()
        and all(
            sha(prepared / name) == plan["surfaces"][key]
            for key, name in minami_plan.SURFACES.items()
        ),
        "Minami snapshot, parent or display mismatch",
    )
    minami_native._parent(stage, plan, parent)
    minami_native._files(prepared, plan["inputs"])
    visual = report["cell"]["visuals"]
    _require(
        visual.get("touge_grove_stage_sha256") == sha(prepared / "stage.json")
        and visual.get("touge_flank", {}).get("sha256") == paths.get("flank_sha256")
        and "flank_sha256" in paths,
        "Missing Minami stage or flank registration",
    )
    return {
        "group": info,
        "companion_sha256": paths["minami_sha256"],
        "parent_file_sha256": paths["plant_sha256"],
    }


def archive(data, cost, run=None):
    """The last sixteen proxies belong to the verified standalone canopy."""
    build = data.get("build") or {}
    active = "minami" in cost
    if run is not None:
        selected(run, active)
    _require(
        ("minami" in data) == ("minami_trees" in build) == active,
        "Missing or unexpected archived Minami canopy",
    )
    if not active:
        return 0
    info = data["minami"]
    n = minami_native.TOTAL
    check = cost["minami"]
    _require(
        info == check["group"]
        and (
            run is None
            or (
                check["companion_sha256"] == run["minami_sha256"]
                and check["parent_file_sha256"] == run["plant_sha256"]
            )
        )
        and type(build.get("minami_trees")) is int
        and build["minami_trees"] == info["count"] == n
        and build.get("infill") == 24
        and build.get("ground_cover")
        == minami_plan.parent_size(info.get("parent_sha256"))
        and info["lod0_triangles"] == minami_native.TRIS
        and isinstance(data.get("trees"), list)
        and build.get("trees") == len(data["trees"]) == info["trees"]
        and visual_native.digest(data["trees"][-n:]) == info["crowns_sha256"],
        "Archived Minami count, positions or registration differ from package",
    )
    return n
