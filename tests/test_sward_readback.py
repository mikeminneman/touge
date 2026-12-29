"""Synthetic mounted fixtures. No private stage, binaries or installed game needed."""

import copy
import math
import struct

import pytest

from integrations import sward_readback as reader


def scene():
    baseline = [
        {"name": "prior", "count": 1, "disabled": True, "matrices": [{"old": 1}]}
    ]
    live = copy.deepcopy(baseline)
    receipt = {"components": 8, "instances": 16, "bytes": 800, "component_list": []}
    placement = {"theta_deg": 90, "cx": 2, "cz": 4, "tx": 1, "tz": 2, "dy": -1}
    records = {}
    for i, kind in enumerate(reader.VARIANTS):
        mesh = reader.MESH + kind
        name = "AcrMgHISM_SM_Susuki_" + kind
        template = "touge_susuki_" + kind.lower()
        ids = [kind + "-b", kind + "-a"]
        matrices = []
        for ix, uid in enumerate(ids):
            e = 1 + 2 * i + ix
            records[uid] = {
                "id": uid,
                "template": template,
                "transform": {
                    "position": [e + 2, 11, 7],
                    "rotation": [0, 0, 0, 1],
                    "scale": [1, 2, 3],
                    "matrix": None,
                },
            }
            half = math.sqrt(0.5)
            matrices.append(
                {
                    "Translation": {"X": 400, "Y": 100 * (2 - e), "Z": 1000},
                    "Rotation": {
                        "X": 0,
                        "Y": 0,
                        "Z": -half,
                        "W": half,
                        "IsNormalized": True,
                    },
                    "Scale3D": {"X": 1, "Y": 3, "Z": 2},
                    "IsRotationNormalized": True,
                }
            )
        receipt["component_list"].append(
            {
                "export": name,
                "mesh": mesh,
                "templates": [template],
                "material": None,
                "class": reader.HISM,
                "instances": 2,
                "bytes": 100,
                "ids": ids,
            }
        )
        live.append(
            {
                "name": name,
                "mesh": mesh + ".SM_Susuki_" + kind,
                "matrices": matrices,
                "nodes": 1,
                "count": 2,
                "size": 100,
                "disabled": True,
            }
        )
    return baseline, records, placement, receipt, live


def test_ordered_mounted_readback_accepts_equivalent_quaternions():
    baseline, records, placement, receipt, live = scene()
    rotation = live[1]["matrices"][0]["Rotation"]
    for key in "XYZW":
        rotation[key] *= -1
    result = reader.compare(baseline, records, placement, receipt, live[::-1])
    assert result["grass_instances"] == 16
    assert result["original_instances"] == 1
    assert max(result["maximum_errors"].values()) < 1e-6


@pytest.mark.parametrize(
    "fault",
    [
        "swapped_ids",
        "repeated_id",
        "missing_id",
        "moved",
        "tilted",
        "scaled",
        "nan",
        "unknown_mesh",
        "wrong_template",
        "missing_plant",
        "old_mutation",
        "collision",
        "lost_tree",
        "bad_bytes",
        "duplicate_component",
        "duplicate_root",
    ],
)
def test_rejects_bad_readbacks(fault):
    baseline, records, placement, receipt, live = scene()
    component = live[1]
    matrices = component["matrices"]
    first = matrices[0]
    row = receipt["component_list"][0]
    if fault == "swapped_ids":
        row["ids"].reverse()
    if fault == "repeated_id":
        row["ids"][1] = row["ids"][0]
    if fault == "missing_id":
        row["ids"][0] = "absent"
    if fault == "moved":
        first["Translation"]["X"] += 0.2
    if fault == "tilted":
        first["Rotation"]["Z"] *= -1
    if fault == "scaled":
        first["Scale3D"]["Y"] += 0.001
    if fault == "nan":
        first["Translation"]["Z"] = math.nan
    if fault == "unknown_mesh":
        component["mesh"] = live[2]["mesh"]
    if fault == "wrong_template":
        records[row["ids"][0]]["template"] = "other"
    if fault == "missing_plant":
        live.pop()
    if fault == "old_mutation":
        live[0]["matrices"][0]["old"] = 0
    if fault == "collision":
        component["disabled"] = False
    if fault == "lost_tree":
        component["nodes"] = 0
    if fault == "bad_bytes":
        component["size"] += 1
    if fault == "duplicate_component":
        live.append(component)
    if fault == "duplicate_root":
        matrices[1] = first
    with pytest.raises(ValueError):
        reader.compare(baseline, records, placement, receipt, live)


def test_pose_reflects_all_axes_and_orders_scales():
    transform = {
        "position": [1, 2, 3],
        "rotation": [0.5, 0.5, -0.5, 0.5],
        "scale": [1, 2, 3],
        "matrix": None,
    }
    pose = reader._pose(
        transform, dict.fromkeys(["theta_deg", "cx", "cz", "tx", "ty", "tz", "dy"], 0)
    )
    assert pose == ((100, 300, 200), (-0.5, 0.5, -0.5, 0.5), (1, 3, 2))


def test_rejects_outside_views():
    for label in ("", "../live", "view/acr", r"C:\Paks", ".."):
        with pytest.raises(ValueError):
            reader._isolate(label)


def test_collision_body_drift(monkeypatch):
    expected = {n: n for n in range(856)}
    monkeypatch.setattr(reader.base, "pinned", lambda *args: None)
    monkeypatch.setattr(
        reader,
        "_bodies",
        lambda p, _: expected if p == reader.PARENT else {**expected, 120: "changed"},
    )
    with pytest.raises(ValueError, match="collision"):
        reader.collision("candidate")


def _sample_cell(extra=0):
    names = ["MeshComponent", *(f"AcrMgHISM_{i}" for i in range(25))]
    data = bytearray(b"header" + b"M" * (8 + extra))
    entries = [(0, 8 + extra, bytes(56))]
    for i in range(1, 26):
        entries.append((len(data) - 6, 4, struct.pack("<I52x", i)))
        data.extend(bytes([i] * 4))
    return reader._components(data, 6, len(data), entries, names)


def test_successor_accepts_visual_growth_before_vegetation():
    assert reader._identical_components(_sample_cell(), _sample_cell(400)) == 100


@pytest.mark.parametrize(
    "change", ["metadata", "index", "missing", "longer", "cluster"]
)
def test_successor_rejects_changed_component_bytes(change):
    revised = _sample_cell(4)
    name = "AcrMgHISM_24"
    i, meta, data = revised.pop(name)
    if change == "metadata":
        meta = meta[:-1] + b"!"
    if change == "index":
        i += 1
    if change == "longer":
        data += b"!"
    if change == "cluster":
        data = data[:-1] + b"!"
    if change != "missing":
        revised[name] = (i, meta, data)
    with pytest.raises(ValueError, match="Changed"):
        reader._identical_components(_sample_cell(), revised)
