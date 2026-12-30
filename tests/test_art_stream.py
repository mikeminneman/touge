import zlib

import numpy as np
import pytest

from touge import art_stream as stream


def test_real_layout_is_exact_after_byte_prediction():
    rng = np.random.default_rng(3174)
    vertices = rng.integers(0, 256, size=(150, 20), dtype=np.uint8)
    faces = rng.integers(0, 150, size=(100, 3), dtype="<u4")
    raw = vertices.tobytes() + faces.tobytes()
    layout = [[150, 20], [100, 12]]
    delta = stream.delta(raw, layout)
    assert stream.delta(delta, layout, reverse=True) == raw
    blob, info = stream.encode(raw, layout)
    assert stream.decode(blob, info) == raw
    assert info["bytes"] <= info["deflate"]
    with pytest.raises(ValueError, match="payload"):
        stream.decode(blob[:-5], info)
    with pytest.raises(ValueError, match="decoded"):
        stream.decode(blob, {**info, "source": "incorrect"})
    for changed in (blob + b"trailing", zlib.compress(raw + b"oversize")):
        with pytest.raises(ValueError, match="Broken"):
            stream.decode(
                changed,
                {**info, "bytes": len(changed), "sha256": stream.digest(changed)},
            )


@pytest.mark.parametrize(
    "layout", [[], [[6, 0]], [[0, 6]], [[1.0, 6]], [[1, 7]], [[1, 5]]]
)
def test_invalid_layout_fails(layout):
    with pytest.raises(ValueError):
        stream.encode(b"sixsix", layout)


def test_column_restart_matches_the_browser_fixture():
    expected = bytes([254, 2, 12, 22, 20, 20])
    assert stream.delta(bytes([254, 12, 0, 34, 20, 40]), [[2, 2], [2, 1]]) == expected
