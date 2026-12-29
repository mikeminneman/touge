"""Tolerate extra UV splits only with intact registered faces and placement."""

import hashlib
import struct

import pytest

from scripts import scenery_trial as trial


def _triangle():
    vertex = bytes.fromhex("8011e0") + bytes(95)
    return (
        bytes.fromhex("800b08")
        + struct.pack("<I", 3)
        + vertex * 3
        + struct.pack("<4I", 3, 0, 1, 2)
        + bytes(48)
        + bytes([1, 1])
    )


def test_validate_complete_ground_record():
    stream = _triangle()
    points, ids, end = trial._stream(stream, 0, 1)
    assert points.shape == (3, 3) and ids.tolist() == [[0, 1, 2]] and end == len(stream)


@pytest.mark.parametrize("offset", [0, 7, -1, -57])
def test_bad_ground_records(offset):
    stream = bytearray(_triangle())
    stream[offset] ^= 0x80
    with pytest.raises(ValueError):
        trial._stream(stream, 0, 1)


def test_registered_ground_required():
    before = b"not the approved data"
    with pytest.raises(ValueError, match="Incorrect buildings precursor"):
        trial._terrain(
            before,
            b"",
            {
                "mesh_bytes": len(before),
                "mesh_sha256": hashlib.sha256(b"expected").hexdigest(),
            },
        )
