"""Portable event checks. No stock models, engine or package tools required."""

import struct
from copy import deepcopy

import pytest

from integrations import event_native as trial
from integrations.event_assets import template


def rows():
    out = []
    for i, key in enumerate(
        ("rin_standing", "rin_standing", "rin_talking", "desk", "security_car")
    ):
        out.append(
            dict(
                template(key, skin=i % 4),
                id=f"operator_{i}",
                transform={
                    "position": [i, 2, 3],
                    "rotation": [0, 0, 0, 1],
                    "scale": [1, 1, 1],
                    "matrix": None,
                },
            )
        )
    return {"instances": out}


def proof(grouped):
    entries = []
    for i, ((mesh, material), members) in enumerate(grouped.items()):
        static = next(iter(members.values())).get("allow_static", False)
        entries.append(
            {
                "mesh": mesh,
                "export": f"event_{i}",
                "material": material,
                "ids": list(members)[::-1],
                "templates": list({v["template"] for v in members.values()}),
                "class": trial.STATIC if static else trial.HISM,
                "instances": len(members),
            }
        )
    return {
        "component_list": entries,
        "components": len(grouped),
        "instances": sum(map(len, grouped.values())),
    }


def test_distinct_poses_and_static_opt_in():
    field = rows()
    groups = trial._events(field, [])
    assert len(groups) == 4
    standing = field["instances"][0]
    assert trial._material_key(standing).endswith("|")
    assert len(groups[(standing["mesh"], trial._material_key(standing))]) == 2
    assert len(trial._receipt(proof(groups), groups, [])) == 4


@pytest.mark.parametrize(
    "edit",
    [
        {"id": "operator_1"},
        {"template": "x"},
        {"mesh": "/Game/Props/Unexpected"},
        {"collision": True},
        {"custom_data": [0, 0, -1]},
        {"custom_data": [0, 2**32, 0]},
        {"custom_data": [0, True, 2]},
        {"materials": []},
        {"custom_data": None},
        {"allow_static": True},
    ],
)
def test_reject_wrong_actor_fields(edit):
    field = rows()
    field["instances"][0].update(edit)
    with pytest.raises(ValueError):
        trial._events(field, [])


def test_disjoint_existing_ids_and_single_explicit_parked_car():
    field = rows()
    with pytest.raises(ValueError, match="placement ID"):
        trial._events(field, [{"ids": ["operator_3"]}])
    field["instances"].append(
        {**deepcopy(field["instances"][-1]), "id": "duplicate-car"}
    )
    with pytest.raises(ValueError, match="security car"):
        trial._events(field, [])


@pytest.mark.parametrize(
    "edit",
    [
        {"ids": ["operator_1"]},
        {"class": trial.STATIC},
        {"export": "event_3"},
        {"templates": ["wrong"]},
        {"material": None},
    ],
)
def test_reject_dropped_instances_or_materials(edit):
    groups = trial._events(rows(), [])
    receipt = proof(groups)
    receipt["component_list"][0].update(edit)
    with pytest.raises(ValueError):
        trial._receipt(receipt, groups, [])
    with pytest.raises(ValueError):
        trial._receipt(proof(groups), groups, [{"export": "event_0"}])


def test_owner_only_grows_by_appended_components():
    before = (
        bytes(45)
        + struct.pack("<26i", 25, *range(1794, 1811), *range(1867, 1875))
        + bytes(64)
    )
    after = (
        bytes(45)
        + struct.pack("<29i", 28, *range(1794, 1811), *range(1867, 1878))
        + bytes(64)
    )
    trial._owner(before, after, 3)
    for i in (0, 45, 49, 129, 153, 160, -1):
        wrong = bytearray(after)
        wrong[i] ^= 1
        with pytest.raises(ValueError):
            trial._owner(before, wrong, 3)


def test_no_stock_or_replaced_packages():
    parent = {
        key: (key, "hash", "kind", 5)
        for key in ["-", trial.pilot.CELL, *map(str, range(251))]
    }
    result = {**parent, trial.pilot.CELL: (trial.pilot.CELL, "placed", "kind", 7)}
    trial._unchanged(parent, result)
    for key in ("/Game/Asset", "23", trial.pilot.CELL):
        with pytest.raises(ValueError):
            trial._unchanged(parent, {**result, key: ("other", "changed", "kind", 3)})


def test_labels_stay_private(monkeypatch, tmp_path):
    monkeypatch.setattr(trial.grass, "WORK", tmp_path)
    monkeypatch.setattr(trial, "ROOT", tmp_path / "trial")
    assert trial._fresh("one").is_dir()
    for key in ("one", "../two", "live/path"):
        with pytest.raises(ValueError):
            trial._fresh(key)
