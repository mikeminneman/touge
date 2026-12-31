"""Portable hedge inventory and independent legacy readback checks."""

import struct

import numpy as np
import pytest

from integrations import foliage_native as native
from integrations import foliage_native_audit as audit
from integrations import foliage_native_hedge as hedge


def test_kit_scope_and_names():
    code = hedge._lab_source()
    assert '["Bamboo", "Coppice"]' in code
    assert '"/Game/TougeBrush/Hedge"' in code and "SM_Susuki" not in code
    assert set(hedge.Hedge.models) - set(native.MODELS) == {
        "touge_hedge_bamboo",
        "touge_hedge_coppice",
    }
    assert len(hedge.PKGS) == 6 and hedge.PKGS.isdisjoint(native.sward.ADDITIONS)
    with pytest.raises(ValueError):
        hedge.Hedge("0" * 64)


def test_hedge_cull_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(native.grass, "WORK", tmp_path)
    input_file = tmp_path / "source.jsonl"
    input_file.write_text("[]", encoding="utf8")
    layer = {
        "name": "test",
        "file": str(input_file),
        "sha256": native.grass.digest(input_file),
        "cull_m": {"hedge": [128, 161]},
    }
    with pytest.raises(ValueError):
        native._layers([layer])
    (item,) = native._layers([layer], hedge.Hedge.models)
    for name in hedge.MODELS:
        assert item["cull_cm"][name] == [12800, 16100]
    assert item["cull_cm"]["touge_susuki_cut"] == [10000, 15000]


def test_package_index_only_affects_external_class_or_template():
    key = 2 << 62 | 1 << 32 | 54
    record = [8, 3, key, key, key, key, 15, 44]
    raw = struct.pack("<II6Q", *record)
    result = hedge._retag(raw, [1, 3, 4])
    record[3] = record[5] = 2 << 62 | 3 << 32 | 54
    assert struct.unpack("<II6Q", result) == tuple(record)
    with pytest.raises(ValueError):
        hedge._retag(raw, [0])


def test_relative_store_offsets():
    body = bytearray(struct.pack("<IIIIIII", 11, 5, 12, 22, 1, 11, 17))
    body.extend(struct.pack("<IIIIIQ", 24, 1, 16, 0, 0, 20))
    body.extend(bytes(48))
    assert hedge._packages(body) == {(17 << 32) | 11: (20,)}
    struct.pack_into("<I", body, 36, 17)
    with pytest.raises(ValueError):
        hedge._packages(body)


MODEL = {"origin_m": [0, 2, 0], "extent_m": [1, 2, 3]}
IDENTITY = np.eye(4, dtype="<f8")


def node(first=-1, last=-1, i=0, j=0):
    return (-100, -300, 0, first, 100, 300, 400, last, i, j, 1, 1, 1, 1, 1, 1)


def test_hierarchy_and_height_axis():
    rows = np.repeat(IDENTITY[None], 2, axis=0)
    nodes = [node(1, 2, 0, 1), node(), node(i=1, j=1)]
    assert audit._check_node_tree(nodes, rows, MODEL) == ([1, 1], 0.0)
    for bad in (
        [node(), node()],
        [node(1, 2, 0, 1), node(), node()],
        [node(0, 0, 0, 1)],
        [node(1, 1, 0, 1), node()],
    ):
        with pytest.raises(ValueError):
            audit._check_node_tree(bad, rows, MODEL)


@pytest.mark.parametrize(("col", "error"), [(0, 1), (4, 1), (10, 0.01), (15, 0.01)])
def test_reject_underfit_or_wrong_scale(col, error):
    altered = list(node())
    altered[col] += error
    with pytest.raises(ValueError):
        audit._check_node_tree([tuple(altered)], IDENTITY[None], MODEL)


def test_decode_rejects_mounted_position_change():
    data = (
        bytes(52)
        + struct.pack("<ii", 128, 1)
        + IDENTITY.tobytes()
        + bytes(12)
        + struct.pack("<ii", 64, 1)
    )
    data += struct.pack("<3fi3fi2i6f", *node())
    entry = {"instances": 1, "clusters": 1}
    live = np.zeros((1, 10))
    assert audit._decode(data, entry, MODEL, live) == ([1], 0.0)
    live[0, 0] = 0.01
    with pytest.raises(ValueError):
        audit._decode(data, entry, MODEL, live)
