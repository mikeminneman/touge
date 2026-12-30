"""Portable negative checks on the private drive adapter."""

import struct

import numpy as np
import pytest

from integrations import detail_bay as bay
from integrations import detail_texture as tx
from scripts import detail_drive as drive


def fixture():
    pts = np.array([[125.0, 80, 30], [170, 80, 30], [125, 140, 30], [170, 140, 30]])
    rows = np.zeros(4, bay.VERTEX)
    rows["header"] = bytes.fromhex("8011e0")
    rows["tangent_header"] = bytes.fromhex("800502")
    rows["xyz"] = pts
    faces = np.array([[0, 1, 2], [1, 3, 2]], "<u4")
    return rows, faces


def test_only_move_requested_triangles():
    rows, faces = fixture()
    target = np.roll(rows["xyz"][faces[:1]], 1, axis=1)
    which, err = bay.match(target, rows["xyz"], faces)
    assert err == 0
    material, apron = bay.transfer(rows, faces, rows, faces, which)
    a, f = bay.read(material, 1)
    p, t = bay.read(apron, 3)
    np.testing.assert_array_equal(a[f], rows[faces[1:]])
    np.testing.assert_array_equal(p["xyz"][t[-1]], rows["xyz"][faces[0]])
    np.testing.assert_array_equal(p[t[:-1]], rows[faces])
    assert (p["colour"][t[-1]] == 0xFFFFFFFF).all()
    with pytest.raises(ValueError, match="selection"):
        bay.transfer(rows, faces, rows, faces, np.array([0, 0]))


def test_reject_reversed_ambiguous_and_displaced_faces():
    rows, f = fixture()
    a = rows["xyz"]
    target = a[f[:1]]
    with pytest.raises(ValueError, match="corner"):
        bay.match(target, a, f[:, ::-1])
    with pytest.raises(ValueError, match="Ambiguous"):
        bay.match(target, a, np.vstack([f, f]))
    shifted = a.copy()
    shifted[0, 2] += 0.0005
    shifted[1, 2] -= 0.0005
    with pytest.raises(ValueError, match="corner"):
        bay.match(target, shifted, f)


def original():
    # Synthetic four-pixel template with three inline levels.
    h = bytearray(448 + 109)
    struct.pack_into(
        "<15I", h, 0, 0, 448, 0, 0, 0, 896, 312, 312, 336, 408, 424, 444, 444, 408, 408
    )
    struct.pack_into("<II8s", h, 448 + 85, 1, 8, b"PF_DXT1\0")
    return tx._write(h, 4, bytes(range(24)))


def test_add_and_remove_one_inline_level():
    old = original()
    levels = bytes(range(56))
    new = tx._write(old, 8, levels)
    assert tx._read(new, 8) == levels
    assert tx._write(new, 4, tx._read(old, 4)) == old
    assert struct.unpack_from("<I", new, 20) == (940,)
    with pytest.raises(ValueError, match="Changed regional"):
        tx.assemble(old, b"")


@pytest.mark.parametrize(
    "address", [208, 216, 232, 336, 376, 480 + 53, 480 + 77, 480 + 105, 480 + 109, -1]
)
def test_invalid_directory_body_or_tail(address):
    raw = bytearray(tx._write(original(), 8, bytes(56)))
    raw[address] ^= 1
    with pytest.raises(ValueError):
        tx._read(raw, 8)


def test_invalid_dds_and_parent():
    with pytest.raises(ValueError, match="DDS"):
        tx._dds(b"")
    with pytest.raises(ValueError, match="source"):
        drive.compose(b"stale", {})
