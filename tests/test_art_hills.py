"""Metre-lattice safeguards and an independent miniature block codec for the study."""

import struct

import numpy as np
import pytest

from scripts import art_hills as ah
from touge import hill_art as ha


def test_never_clamp_an_outside_survey_point_to_a_border():
    assert ah.owned(
        np.array([0, -1, 400, 399, 399, 0]), np.array([0, 2, 1, 299, 300, -1])
    ).tolist() == [True, False, False, True, False, False]
    a, b = map(ah.origin, ["08NF0126", "08NF0127"])
    assert (b - a).tolist() == [400, 0]
    with pytest.raises(ValueError):
        ah.origin("11NF0126")


def test_repeated_returns_and_neighbouring_ground_use_distinct_cells():
    ids = np.repeat(np.arange(5), 3)
    heights = 20.0 + np.repeat([0.77, 0.83, 4.0, 11.0, 12.0], 3)
    n = np.array([3, 3, 3, 2, 5])
    s = n * 20
    z2 = n * 400
    z2[4] += 2
    table = ah.classify(n, s, z2, ids, heights)
    assert table.tolist() == [
        [1, 1, 0, 0],
        [1, 0, 1, 0],
        [1, 0, 0, 1],
        [0] * 4,
        [0] * 4,
    ]
    assert not ah.classify(n, s, z2, ids[1:], heights[1:])[0, 1]


def test_half_open_projected_lattice_across_missing_and_touching_sheets():
    a = np.zeros((6, 4, 4), "u1")
    a[:, :, [0, 2]] = 1
    b = np.zeros((6, 4, 4), "u1")
    b[:, :, [0, 3]] = 1
    tiles = [((-12, 20), a), ((-6, 20), b), ((-6, 24), a)]
    m = ha.Mosaic.join(tiles[::-1])
    assert m.lookup([[-6.01, 21], [-6, 21], [-11, 24], [-6, 24], [0, 24]]).tolist() == [
        [1, 0, 1, 0],
        [1, 0, 0, 1],
        [0] * 4,
        [1, 0, 1, 0],
        [0] * 4,
    ]
    with pytest.raises(ValueError, match="Overlapping"):
        ha.Mosaic.join([*tiles, ((-11, 20), a)])
    with pytest.raises(ValueError):
        ha.Mosaic.join([((-6.01, 20), a)])
    a[1, 2, 0] = 0
    with pytest.raises(ValueError, match="unsupported"):
        ha.Mosaic.join(tiles)


def test_no_tint_over_missing_far_snow_or_inconsistent():
    a = np.ones((20, 20, 4), "u1")
    m = ha.Mosaic.join([((-50, 23), a)])
    xy = np.array([[-45, 28], [-45, 27], [-35, 40], [-28, 40]])
    c, d = ha.footprint(xy, np.full_like(xy, 3), xy[:1], 13, m)
    rgb = np.array([[42] * 3, [220] * 3, [48] * 3, [25] * 3], "u1")
    shades, w = ha.suggest(rgb, c, d, 13)
    assert w[0] > 0.7 and not w[1:].any()
    assert np.array_equal(rgb[1:], shades[1:])
    c[-1, -1] = 0.3
    with pytest.raises(ValueError):
        ha.suggest(rgb, c, d, 13)
    with pytest.raises(ValueError):
        ha.footprint(xy, np.zeros_like(xy), xy[:1], 10, m)


def texture():
    # Only the test codec below understands the fake 8-byte block payload.
    hdr = bytearray(128)
    hdr[:4] = b"DDS "
    hdr[84:88] = b"DXT1"
    struct.pack_into("<II", hdr, 12, 16, 16)
    struct.pack_into("<I", hdr, 28, 5)
    return bytes(hdr) + bytes([31, 31, 31, 0, 0, 0, 0, 0]) * (16 + 4 + 1 + 1 + 1)


def encode(a):
    colours = np.rint(a.reshape(-1, 16, 3).mean(axis=1)).astype("u1")
    return np.pad(colours, ((0, 0), (0, 5))).tobytes()


def decode(b, w, h):
    assert w == 4 and h == len(b) // 2
    return np.repeat(
        np.frombuffer(b, dtype="u1").reshape(-1, 8)[:, :3], 16, axis=0
    ).reshape(h, w, 3)


def test_patch_uses_signed_changes_and_cannot_recompress_a_border_block():
    src = texture()
    free = np.ones((16, 16), dtype=bool)
    free[2, 3] = False
    delta = np.zeros((16, 16, 3), dtype=float)
    delta[free] = [-15, 18, 20]
    result, report = ha.apply(src, delta, free, encode, decode)
    assert result[:136] == src[:136] and result[136:139] == bytes([16, 49, 51])
    assert ha.verify(src, result, free) == [15, 3, 0, 0, 0]
    assert [e["changed"] for e in report] == [15, 3, 0]
    delta[2, 3] = 1
    with pytest.raises(ValueError, match="unguarded"):
        ha.apply(src, delta, free, encode, decode)
    for address, word in [
        (128, "protected"),
        (256, "protected"),
        (-1, "small"),
        (33, "structure"),
    ]:
        broken = bytearray(result)
        broken[address] ^= 1
        with pytest.raises(ValueError, match=word):
            ha.verify(src, broken, free)
    for variant in [src[1:], src[:-1], src + b"0"]:
        with pytest.raises(ValueError):
            ha.layouts(variant)


def test_codec_spill_at_unpainted_texels_can_veto_entire_block():
    src = texture()
    free = np.ones((16, 16), dtype=bool)
    delta = np.zeros((16, 16, 3), dtype=float)
    delta[0:3, :4] = [45, 45, 45]
    result, report = ha.apply(src, delta, free, encode, decode, max_levels=1)
    assert report[0]["eligible"] == 1 and result == src
