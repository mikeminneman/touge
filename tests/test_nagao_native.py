"""Paired start and Minami trial guards. No local game assets required."""

import struct

import pytest

from integrations import nagao_native as trial


def _field(start, east):
    patch = [east, 3, 937, 0, 0, 0, 1, 0.7, 0.8, 0.9]
    identifier = "susuki_" + trial.digest(patch[:2])[:16]
    rows = [
        {
            "id": identifier,
            "template": "touge_susuki",
            "transform": {
                "position": [east, 937, -3],
                "rotation": [0, 0, 0, 1],
                "scale": [0.7, 0.9, 0.8],
                "matrix": None,
            },
        }
    ]
    return {
        "archive": 43,
        "frame": "frame",
        "origin": [0, 0, 900],
        "preview": "preview",
        "stage_sha256": "stage",
        "base_plan_sha256": "field",
        "coordinates": "local",
        "template": "touge_susuki",
        "timed_m": [start, start + 200],
        "patches": [patch],
        "instances": rows,
        "instances_sha256": trial.digest(rows),
        "count": 1,
    }


def test_original_field_keeps_its_ids_and_poses():
    old, new = _field(11200, 3400), _field(0, 10)
    result = trial.combine(old, new)
    assert result["instances"] == old["instances"] + new["instances"]
    assert result["count"] == 2
    assert result["windows"] == [[11200, 11400], [0, 200]]
    assert trial.digest(result["instances"]) == result["instances_sha256"]


@pytest.mark.parametrize(
    "change",
    [
        {"preview": "other"},
        {"frame": "stale"},
        {"origin": [0, 1, 900]},
        {"coordinates": "wrong"},
        {"stage_sha256": "different"},
        {"base_plan_sha256": "revised"},
        {"count": 0},
        {"timed_m": [11200, 11400]},
        {"template": "grass"},
        {"archive": 39},
        {"instances_sha256": "stale"},
    ],
)
def test_reject_unregistered(change):
    with pytest.raises(ValueError):
        trial.combine(_field(11200, 3400), _field(0, 10) | change)


@pytest.mark.parametrize(
    "key,value",
    [
        ("position", [10, 937, 3]),
        ("scale", [0.7, 0.8, 0.9]),
        ("matrix", [1, 2]),
        ("rotation", [0, 1, 0, 0]),
    ],
)
def test_digest_alone_cannot_confirm_pose(key, value):
    source = _field(0, 10)
    source["instances"][0]["transform"][key] = value
    source["instances_sha256"] = trial.digest(source["instances"])
    with pytest.raises(ValueError, match="registration"):
        trial.combine(_field(11200, 3400), source)


def test_duplicate_grass_root():
    with pytest.raises(ValueError, match="Repeated"):
        trial.combine(_field(11200, 1), _field(0, 1))


def test_matrices_are_compared_in_cluster_order_and_require_complete_tree():
    a, b = b"a" * 128, b"b" * 128
    layout = (
        struct.pack("<2i", 128, 2)
        + b
        + a
        + struct.pack("<5i", 4, 0, 0, 64, 1)
        + bytes(64)
    )
    assert trial._matrices(layout, ["two", "one"]) == ({"one": a, "two": b}, 1)
    for bad in (layout[1:], layout[:-1], layout + layout):
        with pytest.raises(ValueError):
            trial._matrices(bad, ["two", "one"])
    with pytest.raises(ValueError):
        trial._matrices(layout, ["same", "same"])


def test_only_the_cell_may_change_between_trials():
    a = {
        trial.CELL: (b"id", b"old", "cell", 8),
        "asset": (1, 2, 3, 4),
        "-": (5, 6, 7, 8),
    }
    b = {**a, trial.CELL: (b"id", b"new", "cell", 20)}
    trial._same_assets(a, b)
    for other in (
        a,
        b | {"-": a["asset"]},
        b | {"asset": a["-"]},
        b | {"extra": a["-"]},
        b | {trial.CELL: (b"other", b"new", "cell", 20)},
    ):
        with pytest.raises(ValueError, match="outside"):
            trial._same_assets(a, other)


def test_scratch_jobs_are_never_reused(tmp_path, monkeypatch):
    monkeypatch.setattr(trial.base, "WORK", tmp_path)
    monkeypatch.setattr(trial, "ROOT", tmp_path / "nagao")
    path = trial._fresh("demo")
    assert path.is_dir()
    for other in ("demo", "../escape", "..", "C:/elsewhere", "a/b", "B:"):
        with pytest.raises(ValueError):
            trial._fresh(other)
