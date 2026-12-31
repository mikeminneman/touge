"""Fabricated geometry and bytes. The private atlas is never required by CI."""

import hashlib
import struct

import numpy as np
import pytest

from integrations import sky_landmark as stage


def triangle():
    v = np.zeros(3, dtype=stage.gv.VERTEX)
    v["slot"] = 22
    v["uv"] = [[0.01, 0.01], [0.21, 0.01], [0.11, 0.21]]
    f = np.array([[0, 1, 2]], dtype="<u4")
    src = np.zeros((3, 8), dtype="<f4")
    src[:, 6:8] = v["uv"]
    return src, f.copy(), v, f


def test_only_registered_uv_and_corner_order():
    src, order, v, f = triangle()
    stage.verify_uv(22, src, order, v, f)
    for slot in [23, 35]:
        with pytest.raises(ValueError, match="slot"):
            stage.verify_uv(slot, src, order, v, f)
    with pytest.raises(ValueError, match="corner"):
        stage.verify_uv(22, src, order, v, f[:, ::-1])
    v["uv"][1, 0] += 0.000001
    with pytest.raises(ValueError, match="UV"):
        stage.verify_uv(22, src, order, v, f)


def test_face_cannot_sample_two_palette_entries():
    src, order, v, f = triangle()
    src[1, 6] = v["uv"][1, 0] = 0.25
    with pytest.raises(ValueError, match="boundary"):
        stage.verify_uv(22, src, order, v, f)


def test_repartition_changed_duplicate_or_missing_cell(monkeypatch):
    key = ("1_0", 22)
    cell = {"id": key[0], "parts": [[22, 3, 3]]}
    monkeypatch.setattr(stage.terrain.trace, "packet", lambda desc: b"payload")
    monkeypatch.setattr(
        stage.terrain,
        "parts",
        lambda desc, data: [(desc["parts"][0], None, None, data)],
    )
    stage.verify_cells({key: b"payload"}, {"terrain": [cell]})
    for expected, cells in [
        ({key: b"other"}, [cell]),
        ({key: b"payload"}, [cell, cell]),
        ({key: b"payload"}, []),
        ({}, [cell]),
    ]:
        with pytest.raises(ValueError, match="building packet"):
            stage.verify_cells(expected, {"terrain": cells})


def test_stale_texels_and_wrong_header_refused(monkeypatch):
    data = bytearray(699192)
    data[:4] = b"DDS "
    data[84:88] = b"DXT1"
    struct.pack_into("<II", data, 12, 1024, 1024)
    struct.pack_into("<I", data, 28, 11)
    monkeypatch.setattr(stage, "DDS", hashlib.sha256(data).hexdigest())
    stage.verify_atlas(data)
    for offset in [0, 12, 16, 28, 84, -1]:
        broken = data.copy()
        broken[offset] ^= 1
        with pytest.raises(ValueError, match="atlas"):
            stage.verify_atlas(broken)
    with pytest.raises(ValueError, match="atlas"):
        stage.verify_atlas(data[:-8])


def test_idempotent_scratch_write_refuses_existing_conflict(tmp_path):
    folder = tmp_path / "study"
    stage.write(folder, b"meta", b"texture")
    stage.write(folder, b"meta", b"texture")
    with pytest.raises(ValueError, match="overwrite"):
        stage.write(folder, b"changed", b"texture")
    with pytest.raises(ValueError, match="overwrite"):
        stage.write(folder, b"meta", b"changed")
    assert (folder / stage.HEADER).read_bytes() == b"meta"
    assert (folder / (stage.DDS + ".dds")).read_bytes() == b"texture"
