import hashlib
import struct

import pytest

from integrations import marker_cost as costs


def _sample():
    raw = bytearray()
    data = bytearray(struct.pack("<4I8s2I", 8, 16, 1, 8, b"PF_DXT1", 0, 2))
    for i in range(2):
        w, h = 8 >> i, 16 >> i
        block = bytes([i + 1]) * (w * h // 2)
        raw.extend(block)
        data.extend(struct.pack("<I", i) + block + struct.pack("<3I", w, h, 1))
    return data, (8, 16, 2, hashlib.sha256(raw).hexdigest())


def test_read_bytes_not_estimates():
    data, check = _sample()
    wrong = data.copy()
    wrong[37] ^= 1
    measured = costs._measure(wrong + data, check)
    assert measured == {
        "width": 8,
        "height": 16,
        "sha256": check[-1],
        "mips": 2,
        "payload_bytes": 80,
    }


@pytest.mark.parametrize("index", [4, 12, 20, 32, 40, 100, -1, -3])
def test_rejects_wrong_level_length_digest_or_shape(index):
    data, check = _sample()
    data[index] ^= 1
    with pytest.raises(ValueError, match="Missing"):
        costs._measure(data, check)


def test_mip_chains_must_be_complete_and_unique():
    data, check = _sample()
    with pytest.raises(ValueError, match="Ambiguous"):
        costs._measure(data + data, check)
    with pytest.raises(ValueError, match="Missing"):
        costs._measure(data[:-1], check)
