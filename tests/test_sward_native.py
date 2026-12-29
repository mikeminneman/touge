"""Release guards use only synthetic rows and package metadata."""

from copy import deepcopy

import pytest

from integrations import sward_native as trial


def field():
    return {
        "instances": [
            {
                "template": key,
                "id": f"plant-{index}",
                "transform": {
                    "position": [index, 300.5, -2],
                    "rotation": [0, 0, 0, 1],
                    "scale": [1, 2, 1],
                    "matrix": None,
                },
            }
            for index, key in enumerate(trial.MESH)
        ]
    }


def receipt(groups):
    return {
        "instances": sum(map(len, groups.values())),
        "component_list": [
            {
                "class": "HierarchicalInstancedStaticMeshComponent",
                "material": None,
                "mesh": trial.MESH[key],
                "templates": [key],
                "ids": sorted(ids, reverse=True),
                "instances": len(ids),
            }
            for key, ids in groups.items()
        ],
    }


def test_all_eight_meshes_can_be_independently_reordered():
    rows = field()
    extra = deepcopy(rows["instances"][0])
    extra["id"] = "unique"
    rows["instances"].append(extra)
    groups = trial.check_field(rows)
    assert len(groups) == 8 and len(trial.ADDITIONS) == 12
    parts = receipt(groups)
    parts["component_list"].reverse()
    trial.check_receipt(parts, groups)


@pytest.mark.parametrize(
    "edit",
    [
        {"id": "plant-1"},
        {"id": ""},
        {"template": "touge_susuki"},
        {"template": "touge_susuki_crest"},
    ],
)
def test_invalid_template_or_id(edit):
    rows = field()
    rows["instances"][0].update(edit)
    with pytest.raises(ValueError):
        trial.check_field(rows)


@pytest.mark.parametrize(
    "edit",
    [
        {"rotation": [1, 0, 0, 1]},
        {"scale": [-1, -1, 1]},
        {"scale": [1, 0, 1]},
        {"position": [1, 2, float("nan")]},
        {"matrix": [0] * 16},
        {"position": [1, 2]},
    ],
)
def test_invalid_transform(edit):
    rows = field()
    rows["instances"][0]["transform"].update(edit)
    with pytest.raises(ValueError):
        trial.check_field(rows)


@pytest.mark.parametrize(
    "edit",
    [
        {"class": "StaticMeshComponent"},
        {"material": "MI_Drift"},
        {"mesh": "SM_Wrong"},
        {"instances": 0},
        {"ids": ["plant-1"]},
        {"templates": ["touge_susuki_crest"]},
        {"templates": []},
    ],
)
def test_refuse_fallback_and_wrong_mesh_or_ids(edit):
    groups = trial.check_field(field())
    result = receipt(groups)
    result["component_list"][0].update(edit)
    with pytest.raises(ValueError):
        trial.check_receipt(result, groups)


def test_combined_inventory_is_only_the_toll_and_sward_kit():
    parent = {
        k: (k, "before", "asset", 7)
        for k in ["-", trial.pilot.CELL, *map(str, range(239))]
    }
    kit = {k: (k, "new", "asset", 8) for k in trial.ADDITIONS | {"-"}}
    output = {
        **parent,
        **kit,
        trial.pilot.CELL: (trial.pilot.CELL, "placed", "asset", 9),
    }
    trial._compare(parent, kit, output)
    for key in ("extra", "-", trial.pilot.CELL, "0", *trial.ADDITIONS):
        with pytest.raises(ValueError):
            trial._compare(
                parent, kit, {**output, key: ("wrong", "different", "asset", 5)}
            )


def test_output_cannot_reuse_prior_run_or_escape(monkeypatch, tmp_path):
    monkeypatch.setattr(trial.grass, "WORK", tmp_path)
    monkeypatch.setattr(trial, "ROOT", tmp_path / "build")
    dest = trial._fresh("first")
    assert dest.is_dir()
    for bad in ("first", "../other", "out/paks", ""):
        with pytest.raises(ValueError):
            trial._fresh(bad)


def test_only_the_known_metadata_field_is_repaired(tmp_path):
    key = "a" * 24
    path = next(iter(trial.grass.MATERIALS)) + ".uasset"
    source = tmp_path / "source"
    source.write_bytes(bytes(32))
    (tmp_path / "chunks").mkdir()
    target = tmp_path / "chunks" / key
    parent = {path: (key, "original")}
    temporary = {path: (key, "temporary"), **dict.fromkeys(trial.ADDITIONS)}
    for offset in (19, 20, 21, 22):
        target.write_bytes(bytes(offset) + b"Z" + bytes(31 - offset))

        def repair():
            trial._restore(parent, temporary, tmp_path, lambda _: source)

        if offset in (20, 21):
            repair()
            assert target.read_bytes() == source.read_bytes()
        else:
            with pytest.raises(ValueError):
                repair()
