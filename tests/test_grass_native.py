"""The native grass experiment may only extend the registered Minami control."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import grass_native

    return grass_native


def test_chunk_access_is_by_registered_id(lab):
    row = "stage " + ("a" * 24) + " " + ("e" * 64) + " ExportBundleData 256 "
    assert lab.inventory(row + "path")["path"][-1] == 256
    for text in (
        row + "path\n" + row + "second",
        row + "path\n" + row.replace("a" * 24, "b" * 24) + "path",
        row.replace("a" * 24, "../../bad"),
    ):
        with pytest.raises(ValueError):
            lab.inventory(text + "path" if "bad" in text else text)


def test_only_changes_to_header_cell_and_susuki_allowed(lab):
    cell = "../../../" + lab.RELATIVE
    before = {
        p: (i, "old", "kind", 4) for i, p in enumerate(("-", cell, "irrelevant.uasset"))
    }
    after = {
        k: (i, "new", t, n) if k != "irrelevant.uasset" else before[k]
        for k, (i, _, t, n) in before.items()
    }
    after.update(
        {
            k: (100 + i, "new", "ExportBundleData", 12)
            for i, k in enumerate(sorted(lab.ADDITIONS))
        }
    )
    assert lab.compare(before, after) == 1
    for edit in (
        {"irrelevant.uasset": (2, "bad", "kind", 4)},
        {"extra": (77, "new", "kind", 8)},
        {cell: before[cell]},
        {cell: (99, "new", "kind", 4)},
    ):
        with pytest.raises(ValueError):
            lab.compare(before, after | edit)
    for name in after:
        with pytest.raises(ValueError):
            lab.compare(before, {p: v for p, v in after.items() if p != name})


def test_replay_stays_in_fresh_scratch(lab, tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "WORK", tmp_path)
    monkeypatch.setattr(lab, "GRASS", tmp_path / "grass")
    lab.fresh("valid-1").mkdir(parents=True)
    for bad in ("..", "valid-1", "/outside", "a/b", "C:\\Test", "a..", "", "a" * 60):
        with pytest.raises(ValueError):
            lab.fresh(bad)
    data = tmp_path / "input"
    data.write_bytes(b"first")
    digest = lab.digest(data)
    lab.pinned(tmp_path, {"input": digest})
    data.write_bytes(b"second")
    with pytest.raises(ValueError):
        lab.pinned(tmp_path, {"input": digest})


def test_registration_rejects_fallback_empty_and_reordered_axes(lab):
    field = {
        "count": 1,
        "archive": 43,
        "timed_m": [11200, 11400],
        "patches": [[1, 2, 3, 0, 0, 0, 1, 1, 2, 3]],
        "instances": [
            {
                "id": "a",
                "template": "touge_susuki",
                "transform": {
                    "position": [1, 3, -2],
                    "rotation": [0, 0, 0, 1],
                    "scale": [1, 3, 2],
                },
            }
        ],
    }
    entry = {
        "ids": ["a"],
        "instances": 1,
        "material": None,
        "mesh": lab.MESH,
        "class": "HierarchicalInstancedStaticMeshComponent",
    }
    receipt = {"component_list": [entry], "instances": 1}
    lab.check_rows(field, receipt)
    for edit in (
        {"instances": 0},
        {"ids": ["b"]},
        {"class": "StaticMeshComponent"},
        {"material": "fallback"},
        {"mesh": "wrong"},
    ):
        with pytest.raises(ValueError):
            lab.check_rows(field, receipt | {"component_list": [entry | edit]})
    with pytest.raises(ValueError):
        lab.check_rows(
            field | {"count": 0, "instances": [], "patches": []},
            receipt | {"instances": 0},
        )
    field["patches"][0][1] = -2
    with pytest.raises(ValueError):
        lab.check_rows(field, receipt)


def test_local_receipt_if_available(lab):
    native = lab.GRASS / "native"
    if not (native / "release-hashes.txt").is_file():
        pytest.skip("No private game packages in this checkout")
    lab.pinned(lab.GRASS, lab.PIN)
    lab.check_rows(
        json.loads((lab.GRASS / "field.json").read_bytes()),
        json.loads((native / "hism.json").read_bytes()),
    )

    def read(k):
        return lab.inventory((native / (k + "-hashes.txt")).read_text())

    assert lab.compare(read("archive"), read("release")) == 245
