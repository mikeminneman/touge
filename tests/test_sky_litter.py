"""Private-free negative controls for road boundaries and ground material packing."""

import numpy as np
import pytest
import shapely as sh

from integrations import growth_limits as limits
from integrations import sky_litter as layer
from integrations import sky_litter_art as art
from integrations import sky_litter_review as review


def test_packed_addresses_across_bit_page_and_texture_boundaries():
    bank = np.zeros((layer.COUNT, 256, 256), bool)
    expected = 0
    for tile in (0, 13, 14, 190):
        for x, y in [(0, 0), (7, 0), (8, 0), (255, 63), (0, 64), (255, 255)]:
            bank[tile, y, x] = True
            expected += 1
    bits = layer.pack(bank)
    assert int(np.unpackbits(bits).sum()) == expected
    assert np.array_equal(layer.unpack(bits), bank)
    for t, y, x in np.argwhere(bank):
        within = 32 * (y & 255) + ((x & 255) >> 3)
        code = bits[4 * t + (within >> 11), within & 2047]
        assert (code >> (x & 7)) & 1
    bits[-1, -1] = 1
    with pytest.raises(ValueError, match="Unknown mask"):
        layer.unpack(bits)
    with pytest.raises(ValueError, match="Wrong page"):
        layer.pack(bank[:3])


def test_field_interpolation_in_world_coordinates_at_negative_and_missing_page_edges():
    cells = [{"xy": [-1, -1]}, {"xy": [0, -1]}, {"xy": [-1, 0]}, {"xy": [0, 0]}]
    bank = np.zeros((4, 256, 256), bool)
    bank[0, -1, -1] = bank[1, -1, 0] = bank[2, 0, -1] = bank[3, 0, 0] = True
    xy = np.array([[-0.25, -0.25], [0, 0], [0.25, 0.25], [0, 0.25], [-0.75, -0.75]])
    assert review.occupancy(cells, bank, xy).tolist() == [1, 1, 1, 1, 0]
    assert review.occupancy(cells[:3], bank, xy).tolist() == [1, 0.75, 0, 0.5, 0]
    assert np.allclose(
        review.occupancy(
            cells, bank, np.array([[x, 0.0] for x in [-0.00001, 0.00001]])
        ),
        1,
    )


def test_mask_clears_bilinear_taps_around_mown_strip_and_hard_and_soft_holds():
    def shape(x):
        return [sh.LineString([(x, -2), (x, 2)])]

    civil = limits.Limits(
        {
            "paved": [("road", shape(0))],
            "hard": [("post", shape(5))],
            "soft": [("rail", shape(10))],
        }
    )
    xy = np.array([[x, 0] for x in [1.45, 1.47, 4.22, 4.20, 9.2, 9.18]])
    assert layer.RADIUS > np.sqrt(0.5)
    assert layer.support(xy, civil).tolist() == [False, True, False, True, False, True]
    reserve = np.array([[-127.1, -200], [-126.3, -200], [-126.28, -200]])
    assert layer.support(reserve, civil).tolist() == [False, False, True]


def test_submitted_vertical_toe_and_stone_get_plan_distance_even_without_face_area():
    cells = [{"xy": [0, 0]}]
    bank = np.zeros((1, 256, 256), bool)
    bank[0, 0, :6] = True
    # One projected wall, degenerating to a line in plan.
    wall = sh.convex_hull(sh.multipoints([[[0.25, 0], [0.25, 1], [0.25, 0]]]))
    case, minimum = layer.protect_walls(cells, bank, wall)
    assert case[0, 0, :6].tolist() == [False, False, True, True, True, True]
    assert minimum == 1 and bank.sum() == 6


def test_gutter_on_each_side_of_every_art_band_never_overlaps_reserved_addresses():
    atlas = np.zeros((2048, 2048), np.uint8)
    ref = np.arange(512 * 512, dtype=np.uint32).reshape(512, 512).astype(np.uint8)
    art.place(atlas, [(ref, ref.T), (ref.T, ref)])
    assert not atlas[:1264, :540].any()
    assert not atlas[1264:].any()
    for y in (64, 704):
        for x in (832, 1472):
            square = atlas[y : y + 512, x : x + 512]
            assert np.array_equal(
                atlas[y - 48 : y + 560, x - 48 : x + 560],
                np.pad(square, 48, mode="wrap"),
            )
    with pytest.raises(ValueError, match="R8"):
        art.place(atlas, [(ref[:2], ref)])


def test_unregistered_output_labels_held():
    for name in ("../parent", "delta/x", "../", "C:\\temp", ""):
        with pytest.raises(ValueError, match="study label"):
            layer.study(name)


def test_pairing_refuses_geometry_or_count_change(tmp_path):
    from PIL import Image

    a = {"i": 0, "j": 0, "t": 31, "calls": 2, "plants": [0, 0], "tufts": 0}
    b = {**a, "j": 1}
    x = np.zeros((2, 2, 3), np.uint8)
    Image.fromarray(x).save(tmp_path / "0-0.png")
    x[1, 0, 2] = 255
    Image.fromarray(x).save(tmp_path / "1-0.png")
    row = review.frame_pair(tmp_path, a, b)
    assert row["box"] == [0, 1, 0, 1] and row["over_15"] == 1 and row["max"] == 255
    for change in ({"t": 41}, {"tufts": 1}, {"calls": 3}, {"i": "../other"}, {"j": 0}):
        with pytest.raises(ValueError):
            review.frame_pair(tmp_path, a, {**b, **change})
