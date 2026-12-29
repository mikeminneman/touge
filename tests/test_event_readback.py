"""Synthetic event reader checks independent of the writer and private game data."""

import copy

import numpy as np
import pytest

from integrations import event_assets as assets
from integrations import event_readback as event


def _transform(x):
    return {
        "Rotation": {"X": 0, "Y": 0, "Z": 0, "W": 1, "IsNormalized": True},
        "Translation": {"X": x, "Y": 0, "Z": 0},
        "Scale3D": {"X": 1, "Y": 1, "Z": 1},
        "IsRotationNormalized": True,
    }


def _view():
    rows = []
    receipt = {"component_list": [], "components": 3, "instances": 3, "bytes": 750}
    mounted = []
    for i, key in enumerate(("rin_standing", "rin_talking", "security_car")):
        row = assets.template(key)
        uid = f"a{i}"
        row.update(
            id=uid,
            transform={
                "position": [i, 0, 0],
                "rotation": [0, 0, 0, 1],
                "scale": [1, 1, 1],
                "matrix": None,
            },
        )
        rows.append(row)
        smc = key == "security_car"
        name = (
            ("AcrMgSM_" if smc else "AcrMgHISM_")
            + row["mesh"].rsplit("/", 1)[1]
            + ("_0" if i == 1 else "")
        )
        cls = "StaticMeshComponent" if smc else event.reference.HISM
        overrides = row.get("materials", [])
        material = "|".join(x or "" for x in overrides) or None
        receipt["component_list"].append(
            {
                "export": name,
                "mesh": row["mesh"],
                "ids": [uid],
                "instances": 1,
                "bytes": 250,
                "class": cls,
                "templates": [row["template"]],
                "material": material,
            }
        )
        a, b, c, d, e, f = assets.bounds(key)
        xyz = np.array([i * 100, 0, 0])
        origin = np.array([a + b, e + f, c + d]) * 50
        extent = np.array([b - a, f - e, d - c]) * 50 - 0.01
        tree = [
            {
                "first": 0,
                "last": 0,
                "child": -1,
                "through": -1,
                "lo": (xyz + origin - extent).tolist(),
                "hi": (xyz + origin + extent).tolist(),
            }
        ]
        mounted.append(
            {
                "name": name,
                "index": 1874 + i,
                "type": cls,
                "size": 250,
                "count": 1,
                "matrices": [_transform(i * 100)],
                "relative": _transform(i * 100 if smc else 0),
                "slots": list(map(event._object, overrides)),
                "mesh": event._object(row["mesh"]),
                "origin": origin.tolist(),
                "extent": extent.tolist(),
                "triangles": 10,
                "lods": 1,
                "nodes": 0 if smc else 1,
                "tree": None if smc else tree,
                "disabled": not smc,
                "profile": "NoCollision" if smc else None,
                "collision": "ECollisionEnabled::NoCollision" if smc else None,
                "stride": 0 if smc else 3,
                "custom": row.get("custom_data", []).copy(),
                "cull": [0, 0] if smc else [22000, 28000],
            }
        )
    return (
        {"instances": rows},
        receipt,
        mounted,
        dict.fromkeys(("theta_deg", "tx", "dy", "tz", "cx", "cz"), 0),
    )


def test_smc_and_numbered_crowd_poses():
    result = event.compare(*_view())
    assert result["events"] == 3 and result["people"] == 2
    assert result["static"] == 1 and result["clusters"] == 2
    assert result["max_translation_mm"] == 0 and result["max_cluster_error_mm"] == 0


@pytest.mark.parametrize(
    "fault",
    [
        "custom_bits",
        "custom_stride",
        "instance_collision",
        "car_collision",
        "car_profile",
        "moved_car",
        "wrong_pose_material",
        "truncated_slots",
        "bad_box",
        "changed_bounds",
        "inverted_yaw",
        "moved_parent",
        "mismatched_ids",
        "cull",
        "repeated_origin",
        "wrong_type",
        "negative_scale",
    ],
)
def test_rejects_bad_event_metadata(fault):
    rows, proof, live, placement = _view()
    a, b, c = live
    if fault == "custom_bits":
        b["custom"][1] ^= 1
    if fault == "custom_stride":
        a["stride"] = 2
    if fault == "instance_collision":
        a["disabled"] = False
    if fault == "car_collision":
        c["collision"] = "ECollisionEnabled::QueryAndPhysics"
    if fault == "car_profile":
        c["profile"] = "BlockAll"
    if fault == "moved_car":
        c["matrices"][0]["Translation"]["Z"] = 2
    if fault == "wrong_pose_material":
        a["slots"] = b["slots"]
    if fault == "truncated_slots":
        a["slots"].pop()
    if fault == "bad_box":
        a["tree"][0]["hi"][0] -= 2
    if fault == "changed_bounds":
        a["extent"][0] += 1
    if fault == "inverted_yaw":
        a["matrices"][0]["Rotation"].update(Z=1, W=0)
    if fault == "moved_parent":
        a["relative"]["Translation"]["X"] = 4
    if fault == "mismatched_ids":
        proof["component_list"][0]["ids"] = ["a1"]
    if fault == "cull":
        a["cull"] = [0, 0]
    if fault == "repeated_origin":
        b["matrices"] = a["matrices"]
    if fault == "wrong_type":
        c["type"] = event.reference.HISM
    if fault == "negative_scale":
        a["matrices"][0]["Scale3D"]["X"] = -1
    with pytest.raises(ValueError):
        event.compare(rows, proof, live, placement)


def test_cluster_tree_checks_connected_leaves_and_full_volume():
    nodes = [
        {
            "first": 0,
            "last": 1,
            "lo": [0, 0, 0],
            "hi": [3, 1, 1],
            "child": 1,
            "through": 2,
        },
        {
            "first": 0,
            "last": 0,
            "lo": [0, 0, 0],
            "hi": [1, 1, 1],
            "child": -1,
            "through": -1,
        },
        {
            "first": 1,
            "last": 1,
            "lo": [2, 0, 0],
            "hi": [3, 1, 1],
            "child": -1,
            "through": -1,
        },
    ]
    boxes = np.array([[r["lo"], r["hi"]] for r in nodes[1:]])
    assert event._tree(nodes, boxes) == 0
    for i, key, val in [
        (0, "through", 1),
        (2, "first", 0),
        (0, "child", 0),
        (2, "hi", [3, 0, 1]),
    ]:
        bad = copy.deepcopy(nodes)
        bad[i][key] = val
        with pytest.raises(ValueError):
            event._tree(bad, boxes)


def test_offline_trial_names_only():
    for name in ("..", "../live", "a/b", "C:/Paks", ""):
        with pytest.raises(ValueError):
            event._read(name)
