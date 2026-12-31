"""Geographic and numerical safeguards for the optional autumn hills."""

import numpy as np
import pytest
import shapely as sh

from integrations import sky_season_vista as v
from integrations import sky_season_vista_review as review


def test_stand_requires_cover_and_broadleaf_interior():
    page = np.full((10, 10, 2), 200, np.uint8)
    record = {"cell": 4, "origin": [0, 0]}
    full = sh.box(-200, -200, 200, 200)
    offset = np.array([0.0, 0.0])
    prior = page.copy()
    mask = v.confidence(record, page, {}, offset, full)
    assert np.all(mask[1:9, 1:9] == 200) and not np.any(mask[0])
    assert np.array_equal(page, prior)
    # A competing historical community within the filter footprint is held.
    hole = sh.box(16, 16, 20, 20)
    held = v.confidence(record, page, {}, offset, full - hole)
    assert not held[4, 4] and not held[6, 4] and held[8, 8]
    # The complete neighbourhood must also have measured woody support.
    page[4, 4, 0] = 0
    mask = v.confidence(record, page, {}, offset, full)
    assert not np.any(mask[3:6, 3:6])
    assert mask[6, 6] == 200


def test_relief_rejects_open_unmapped_or_sparse_cells_and_civil_holds():
    page = np.full((5, 5, 2), [200, 70], np.uint8)
    record = {"cell": 20, "origin": [0, 0]}
    source = {
        "ground": np.full((5, 5), 20),
        "high": np.full((5, 5), 13),
        "road": np.full((5, 5), 151),
        "blocked": np.zeros((5, 5), bool),
        "valid": np.ones((5, 5), bool),
    }

    full = sh.box(-200, -200, 200, 200)

    def evaluate(area=full):
        return v.confidence(record, page, source, np.array([0.0, 0.0]), area)

    assert np.all(evaluate() == 200)
    assert not np.any(evaluate(sh.box(1e5, 1e5, 2e5, 2e5)))
    page[0, 0, 1] = 130
    source["ground"][0, 1] = 6
    source["high"][0, 1] = 5
    source["high"][0, 2] = 7
    source["road"][0, 3] = 125
    source["blocked"][0, 4] = True
    source["valid"][1, 0] = False
    mask = evaluate()
    assert not np.any(mask[0]) and not mask[1, 0] and np.all(mask[2:] == 200)


def test_fine_seams_do_not_borrow_into_held_neighbours():
    coarse = np.zeros((5, 5), np.uint8)
    coarse[1, 1] = 220
    out = np.zeros((28, 28), np.uint8)
    # A lone eligible 20 m cell permits only the inner 3 x 3. After filtering
    # its farthest active coordinate still clears the neighbouring cell.
    assert v.overlay(out, coarse, v.ORIGIN, 20) == 9
    y, x = np.nonzero(out)
    assert x.min() == y.min() == 6 and x.max() == y.max() == 8
    assert ((x.max() + 0.5) * v.STEP + v.STEP) < 40
    assert ((x.min() + 0.5) * v.STEP - v.STEP) > 20
    prev = out.copy()
    v.overlay(out, coarse, v.ORIGIN, 20)
    assert np.array_equal(prev, out)
    coarse[1, 2] = 220
    assert v.overlay(out, coarse, v.ORIGIN, 20) == 24
    assert not np.any(out[8, 6:14] == 0)
    with pytest.raises(ValueError, match="registration"):
        v.overlay(out, coarse, v.ORIGIN + 1, 20)
    with pytest.raises(ValueError, match="Crop"):
        v.overlay(out, coarse, v.ORIGIN + [120, 0], 20)
    coarse[0, 1] = 1
    with pytest.raises(ValueError, match="neighbours"):
        v.overlay(out, coarse, v.ORIGIN, 20)


def test_softening_stays_inside_support_and_protects_full_sample_squares():
    out = np.zeros((10, 10), np.uint8)
    out[2:8, 2:8] = 200
    eligible = sh.box(-100, -100, 100, 100)
    result = v.finish(out, -v.ORIGIN, eligible)
    assert np.all(result <= out)
    assert result[2, 2] < result[3, 3] < result[4, 4]
    assert (result[out == 0] == 0).all()
    # All sample centres still inside. The filtered edge infringes the buffer.
    with pytest.raises(ValueError, match="spill"):
        v.finish(out, -v.ORIGIN, sh.box(2, -100, 100, 100))


def test_tint_preserves_luma_and_is_zero_for_unknowns_and_near_views():
    xyz = np.array([[15.0, -781.0, 66.0]] * 9)
    source = np.array([[0.18, 0.25, 0.21]] * 9)
    source[6] = [0.21, 0.24, 0.39]
    source[7] = [0.59, 0.60, 0.61]
    xyz[8, 2] = 390.0
    confidence = np.array([1.0, 1.0, 1.0, 1.0, 0.0, 0.002, 1.0, 1.0, 1.0])
    distance = np.array(
        [340.0, 620.0, 255.0, 2600.0, 500.0, 500.0, 500.0, 500.0, 500.0]
    )
    target = review.tint(source, xyz, distance, confidence)
    assert np.array_equal(source[2:], target[2:])
    assert source[1, 0] < target[0, 0] < target[1, 0]
    assert target[1, 2] < source[1, 2]
    np.testing.assert_allclose(
        target @ review.s.LUMA, source @ review.s.LUMA, rtol=0, atol=1.0e-14
    )
