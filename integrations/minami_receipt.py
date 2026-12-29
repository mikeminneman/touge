"""Require the registered Minami trees to survive the additive reference path.

This reads Stage IR and a report only. It does not inspect any game assets.
"""

import json
import re
from dataclasses import dataclass

from touge.acr import _require

if __package__:
    from . import visual_native_check as check
else:
    import visual_native_check as check


@dataclass(frozen=True)
class _Pine:
    name: str
    count: int
    vertices: int
    bark: int
    leaf: int
    size: str
    inverted: int
    nodes: int

    @property
    def mesh(self):
        return f"/Game/Foliage/Trees/Blackpine/SM_{self.name}"

    @property
    def component_bytes(self):
        # Pinned writer, no cull override, no custom floats, no slot overrides.
        return 211 + 136 * self.count + 64 * self.nodes


# Pilot metadata. These counts are fixed by the registered sixteen-site study.
# 03 fits one leaf. 06 splits 11 into 5+6 then 2+3 and 3+3 under a single root.
_PINE = {
    "acrmg_decor_blackpine03": _Pine(
        "Blackpine03", 5, 2672, 636, 1222, "9.12 x 15.48 x 9.37", 996, 1
    ),
    "acrmg_decor_blackpine06": _Pine(
        "Blackpine06", 11, 4312, 1200, 2166, "7.14 x 18.58 x 7.53", 808, 5
    ),
}


def _stage_count(stage):
    if __package__:
        from . import minami_native
    else:
        import minami_native
    return minami_native.verify_group(stage)


def _component(key, pine, ids, row, actual):
    n = pine.count
    size = pine.component_bytes
    tri = pine.bark + pine.leaf
    _require(
        row["export"] == "AcrMgHISM_SM_" + pine.name
        and row["templates"] == [key]
        and row["mesh"] == pine.mesh
        and row["class"] == check.HISM
        and row["material"] is None
        and type(row["bytes"]) is int
        and row["bytes"] == size
        and type(row["instances"]) is int
        and row["instances"] == len(row["ids"]) == len(ids) == n
        and set(row["ids"]) == ids,
        f"Wrong Minami HISM or membership for {key}",
    )
    _require(
        actual["by_reference"]["meshes"][pine.mesh]
        == f"{n} instances, {size} bytes ({size // n} per instance) in one {check.HISM} "
        f"(LOD0 {pine.vertices} vertices / {tri} triangles, 4 LODs)",
        f"Changed Minami detail levels, bytes or cull settings for {key}",
    )
    _require(
        actual["decor_templates"][key]
        == f"{tri} triangles each: {n} instances, {n} drawn ({n} by reference) "
        f"({n * tri} triangles, 0 export bytes, 0 per instance), "
        "0 dropped on the road, 0 over the decor budget",
        f"Missing, dropped or copied Minami decor for {key}",
    )
    material = f"/Game/Foliage/Trees/Blackpine/MI_{pine.name}"
    _require(
        actual["game_meshes"][key]
        == f"{pine.mesh} ({tri} triangles, {pine.size} m in the template frame) "
        f"with its own materials: {material}BarkMat ({pine.bark} triangles), "
        f"{material}LeafMat ({pine.leaf} triangles); LOD0 of 4, "
        "4 UV channels (UV0..UV3 kept), vertex colours, "
        f"binormal sign -1 on {pine.inverted} of {pine.vertices} vertices",
        f"Changed Minami reference bounds, vertex data or material slots for {key}",
    )


def _check(stage, report, count):
    # Keep the ordinary cover, placement and collision checks intact, even when
    # this is called outside trees.verify_trees. Neither calls this module.
    cover = check.verify_cover(stage, report)
    stands = check.verify_stand(stage)
    meta = stage["validation"]
    group = meta["minami_canopy"]
    obj = stage["objects"]
    actual = report["cell"]["visuals"]["objects"]
    ref = actual["by_reference"]
    scenery = obj["scenery"]
    _require(
        stage["id"] == "skyline"
        and group["instances"] == scenery["minami_trees"] == count == 16
        and group["templates"] == {k: p.count for k, p in _PINE.items()}
        and group["lod0_triangles"] == 46316
        and group["parent_sha256"] == meta["native_cover"]["plan_sha256"]
        and scenery["trees"] == meta["trees"]["statuses"]["placed"] > 0
        and scenery["procedural_trees"] == stands > 0
        and scenery["ground_cover"] == cover["by_reference"]
        and actual["decor_instances"]
        == scenery["trees"] + stands + cover["by_reference"] + count,
        "Wrong Minami registration or baseline counts",
    )
    _require(
        report["options"]["additive"] is True
        and report["baked"]["dr2_cropped"] == 0
        and actual["over_bounds"] == 0
        and actual["game_mesh_sections"] == {}
        and ref["service_park_pad"]
        and actual["service_park"]
        == "0 instances left out on the pad, 0 moved with the ground around it (up to 0 m)"
        and type(ref["placed"]["max_vertex_deviation_cm"]) in (float, int)
        and set(ref["gates"]) == {"gate:start", "gate:finish"},
        "Unexpected additive mode, copied mesh, placement, pad or gate evidence",
    )
    rows = ref["component_list"]
    _require(
        set(actual["game_meshes"])
        == set(ref["templates"])
        == set(actual["decor_templates"])
        and len({r["export"] for r in rows}) == len(rows)
        and len({r["mesh"] for r in rows}) == len(rows) == len(ref["meshes"]),
        "Unexpected mesh, slot override or duplicate export in Minami build",
    )
    by_key = {r["templates"][0]: r for r in rows}
    for key, evidence in actual["game_meshes"].items():
        mesh = obj["templates"][key]["acr_render"]["mesh"]
        _require(
            by_key[key]["mesh"] == mesh
            and by_key[key]["material"] is None
            and by_key[key]["class"] == check.HISM
            and evidence.startswith(mesh + " ("),
            f"Aliased or replaced Minami build reference for {key}",
        )
    for key, pine in _PINE.items():
        ids = {item["id"] for item in obj["instances"] if item["template"] == key}
        _require(
            all(re.fullmatch("minami_[0-9a-f]{16}", uid) for uid in ids)
            and obj["templates"][key]["acr_render"]["mesh"] == pine.mesh,
            f"Unregistered Minami IDs or mesh for {key}",
        )
        _component(key, pine, ids, by_key[key], actual)


def verify_group(stage: dict, report: dict) -> int:
    """Verify an optional companion. Return 16 if present, zero if absent."""
    try:
        count = _stage_count(stage)
        if not count:
            if stage["id"] == "skyline":
                objects = report.get("cell", {}).get("visuals", {}).get("objects", {})
                baked = report.get("baked", {}).get("objects", {})
                _require(
                    not re.search(
                        r"minami_|(?:acrmg_decor_|sm_|mi_)blackpine0[36]",
                        json.dumps([objects, baked]),
                        re.IGNORECASE,
                    ),
                    "Orphan Minami evidence in Skyline report",
                )
            return 0
        _check(stage, report, count)
        return count
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as error:
        raise ValueError(f"Incomplete Minami receipt ({error})") from error
