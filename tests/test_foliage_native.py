"""Portable registration, layer safety and independent pose checks."""

import json
import struct

import numpy as np
import pytest

from integrations import foliage_native as foliage


@pytest.fixture
def layer(tmp_path, monkeypatch):
    path = tmp_path / "near.jsonl"
    path.write_text("[]\n", encoding="utf8")
    monkeypatch.setattr(foliage.grass, "WORK", tmp_path)
    return {"name": "near", "file": str(path), "sha256": foliage.grass.digest(path)}


def test_layer_independence_and_model_overrides(layer):
    fields = foliage._layers(
        [
            dict(
                layer,
                name="far",
                tile_m=1024,
                cull_m={"sward": [62.3, 129], "touge_susuki_high": [133, 155]},
            ),
            layer,
        ]
    )
    assert [r["name"] for r in fields] == ["far", "near"]
    assert [r["metres"] for r in fields] == [1024, 384]
    assert fields[0]["cull_cm"]["touge_susuki_high"] == [13300, 15500]
    assert fields[0]["cull_cm"]["touge_susuki_cut"] == [6230, 12900]
    assert fields[1]["cull_cm"]["touge_susuki_high"] == [10000, 15000]
    assert len(foliage.MODELS) == 24


@pytest.mark.parametrize(
    "options",
    [
        {"name": "../invalid"},
        {"tile_m": True},
        {"tile_m": 0},
        {"sha256": "0" * 64},
        {"cull_m": {"shrub": [1, 1]}},
        {"cull_m": {"mistyped": [1, 10]}},
        {"cull_m": {"sward": [False, 100]}},
        {"cull_m": {"sward": [50, 50.0001]}},
    ],
)
def test_reject_invalid_layers(layer, options):
    with pytest.raises(ValueError):
        foliage._layers([dict(layer, **options)])


def test_empty_and_repeated_layers(layer):
    for bad in ([], [layer, layer]):
        with pytest.raises(ValueError):
            foliage._layers(bad)


def test_preserves_owner_order_and_bindings():
    prior = [*range(1794, 1811), *range(1867, 1893)]

    def actor(items):
        return (
            bytes(45)
            + struct.pack(f"<{len(items) + 1}i", len(items), *items)
            + bytes(64)
        )

    old = actor(prior)
    foliage._owner(old, actor(prior + [1893, 1894]), 2)
    with pytest.raises(ValueError):
        foliage._owner(old, actor(prior + [1894, 1893]), 2)
    with pytest.raises(ValueError):
        foliage._owner(old, actor(prior[::-1] + [1893, 1894]), 2)


FRAME = {"theta_deg": 90, "cx": 30, "cz": 50, "tx": 12, "tz": 10, "dy": -700}
LOCAL = [32, 935, 56, 0, 0, 0, 1, 1, 2, 3]
MOUNTED = [1800, 800, 23500, 1, 3, 2, 0, 0, -(0.5**0.5), 0.5**0.5]


def test_position_scale_and_quaternion():
    result = foliage._compare_poses(np.array([LOCAL]), np.array([MOUNTED]), FRAME)
    assert max(result.values()) < 1e-8


@pytest.mark.parametrize(
    ("idx", "error"), [(0, 0.11), (4, 0.06), (7, 0.05), (9, np.nan)]
)
def test_detect_pose_mutations(idx, error):
    actual = np.array([MOUNTED])
    actual[0, idx] += error
    with pytest.raises(ValueError):
        foliage._compare_poses(np.array([LOCAL]), actual, FRAME)


def test_mounted_order_by_id_and_signed_square(tmp_path, layer):
    model = "touge_susuki_cut"
    source = tmp_path / "near.jsonl"
    source.write_text(
        json.dumps(["a", model, *LOCAL])
        + "\n"
        + json.dumps(["b", model, 31, *LOCAL[1:]])
        + "\n",
        encoding="utf8",
    )
    layer["sha256"] = foliage.grass.digest(source)
    job = {"layers": foliage._layers([layer]), "placement": FRAME}
    np.array([[1800, 900, *MOUNTED[2:]], MOUNTED], dtype="<f4").tofile(
        tmp_path / "mounted.bin"
    )
    block = {
        "templates": [model],
        "layer": "near",
        "instances": 2,
        "metres": 384,
        "square": [0, 0],
        "cull_cm": [10000, 15000],
        "ids": ["b", "a"],
        "clusters": 1,
        "bytes": 4,
    }
    record = {"instances": 2, "component_list": [block], "clusters": 1, "bytes": 4}
    assert foliage._poses(tmp_path, job, record)[0] == {"near": {model: 2}}
    for changed in (
        {"square": [-1, 0]},
        {"ids": ["a", "b"]},
        {"ids": ["a", "a"]},
        {"templates": ["touge_susuki_high"]},
        {"cull_cm": [10000, 15100]},
    ):
        with pytest.raises(ValueError):
            foliage._poses(
                tmp_path, job, dict(record, component_list=[dict(block, **changed)])
            )
