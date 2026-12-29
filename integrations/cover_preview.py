"""Registered ENU envelopes for the local viewer. No asset or plan files needed."""

import math
from collections import Counter

if __package__:
    from . import visual_native as native
    from . import visual_native_check as check
else:
    import visual_native as native
    import visual_native_check as check


def _positive_count(value):
    return type(value) is int and value > 0


def _points(stage, z0):
    validation = stage.get("validation", {})
    obj = stage.get("objects", {})
    templates = obj.get("templates", {})
    keys = templates.keys() & check.REFERENCES.keys()
    plants = []
    for item in obj.get("instances", []):
        if item["template"] in keys:
            plants.append(item)
        elif item["id"].startswith("verge_") or item["template"] in check.REFERENCES:
            raise ValueError("Unregistered native cover instance")

    scenery = obj.get("scenery", {})
    if "native_cover" not in validation:
        if keys or scenery.get("ground_cover"):
            raise ValueError("Missing native cover registration")
        return []

    plan = validation["native_cover"]
    counts = Counter(item["template"] for item in plants)
    total = scenery.get("ground_cover", len(plants))
    colliders = scenery.get("ground_cover_colliders", 0)
    if not (
        keys
        and keys == counts.keys() == plan["templates"].keys()
        and all(_positive_count(n) for n in plan["templates"].values())
        and counts == plan["templates"]
        and _positive_count(plan["instances"])
        and len(plants) == plan["instances"] == len({p["id"] for p in plants})
        and _positive_count(plan["lod0_triangles"])
        and sum(counts[k] * check.REFERENCES[k][1] for k in keys)
        == plan["lod0_triangles"]
        and _positive_count(total)
        and total == len(plants)
        and type(colliders) is int
        and colliders == 0
        and type(plan.get("tall", True)) is bool
    ):
        raise ValueError("Inconsistent native cover templates, IDs or counts")
    if native.digest(plants) != plan["instances_sha256"]:
        raise ValueError("Changed native cover placements")
    if isinstance(z0, bool) or not math.isfinite(z0):
        raise ValueError("Expected finite survey elevation")

    dimensions = {}
    for kind, (key, hx, hy, top) in enumerate(native.PALETTE):
        if key in keys:
            check._template(key, templates[key])
            if kind not in (0, 1, 2) or kind == 2 and not plan.get("tall", True):
                raise ValueError("Unexpected native cover kind")
            if not all(math.isfinite(v) and v > 0 for v in (hx, hy, top)):
                raise ValueError("Invalid native cover dimensions")
            dimensions[key] = (kind, max(hx, hy), top)

    points = []
    for item in plants:
        check._instance(item)
        transform = item["transform"]
        if any(
            isinstance(v, bool)
            for key in ("position", "rotation", "scale")
            for v in transform[key]
        ):
            raise ValueError("Expected numeric native cover transform")
        x, height, south = transform["position"]
        if not math.isfinite(height - z0):
            raise ValueError("Invalid local elevation")
        scale = transform["scale"][0]
        kind, radius, top = dimensions[item["template"]]
        # The IR position already includes the sink. Preserve placement order and
        # use the low 24 bits of the ID so a float32 instance attribute is exact.
        seed = int(item["id"][-6:], 16)
        points.append([x, -south, height - z0, radius * scale, top * scale, kind, seed])
    return points


def cover_points(stage, z0):
    """Return [east, north, up, radius, height, kind, seed] in local metres."""
    try:
        return _points(stage, z0)
    except (AttributeError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed native cover registration or transform") from exc
