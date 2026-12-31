"""The threshold shader changes only the supported parts of the service forecourt."""

import os
import zlib
from hashlib import sha256

import numpy as np
import pytest
import shapely as sh

from integrations import sky_threshold as study


def test_original_parking_prefix_and_disjoint_weight_pages():
    original = bytes([0, 128, 255]) * 76000
    pages = [
        np.full((h, w), i + 1, dtype="u1")
        for i, (_, _, w, h, *_) in enumerate(study.LAYOUT)
    ]
    data = study.pack(original, pages)
    assert data[: len(original)] == original
    image = np.frombuffer(data, "u1").reshape(study.HEIGHT, study.WIDTH)
    for page, (_, _, w, h, x, y) in zip(pages, study.LAYOUT, strict=True):
        np.testing.assert_array_equal(image[y : y + h, x : x + w], page)
    assert not image[600:940, 300:].any()
    for src, masks in [
        (original[:-1], pages),
        (original, pages[1:]),
        (original, pages[::-1]),
        (original, [pages[0].astype(float), *pages[1:]]),
    ]:
        with pytest.raises(ValueError):
            study.pack(src, masks)


def test_wash_does_not_jump_a_held_10cm_cell_or_fill_an_isolated_pocket():
    region = np.zeros((32, 36), bool)
    region[1:22, 1:34] = True
    region[:, 17] = False
    region[11, 8] = False
    region[24:27, 10:15] = True
    mask = study.wash(region)
    assert mask.dtype == np.uint8
    assert not mask[~region].any()
    assert not mask[23:].any()
    assert 0 < mask[10, 17 - 1] < mask[10, 25]
    assert 0 < mask[11, 9] < mask[11, 13]


def test_evidence_needs_a_stable_bare_surface_and_matching_grade():
    size = 10
    # Surface gradient XY, height, material slot
    plane = np.tile([0.03, 0.0, 1.0, 1.0], (size, 1))
    # Nearest class-2 point, count, quadrants, determinant, fitted grade,
    # elevation, RMS, low returns, middle returns
    lp = np.tile([0.23, 16, 4, 0.125, 0.03, 0.0, 1.01, 0.03, 0, 0], (size, 1))
    rgb = np.tile([124, 121, 117], (size, 1)).astype("u1")
    fifth = np.ones(size)
    plane[1, -1] = 7
    lp[2, -2] = 3
    lp[3, 1] = 8
    lp[4, 7] = 0.098
    plane[5, 0] = 0.24
    plane[6, 2] = 1.16
    rgb[7, 2] = 69
    fifth[8] = 1.21
    plane[9, -1] = 12
    np.testing.assert_array_equal(
        study.eligible(plane, lp, rgb, fifth), [True] + [False] * 8 + [True]
    )


def test_turnout_edges_equipment_and_the_raised_nagao_bank_stay_clear():
    groups = {
        "turnout": sh.STRtree([sh.box(-1, -1, 4, 4)]),
        "fixture": sh.STRtree([sh.Point(1, 1)]),
    }
    xy = np.array([[0, 0], [-0.94, 0], [0, 1], [1, 1.09], [2, 0], [3, 3], [1, 3]])
    uv = np.array([[2, 5], [2, 5], [5, 5], [2, 5], [29, 5], [8.99, 3], [2, 3]], float)
    np.testing.assert_array_equal(
        study.screen(xy, uv, groups, "hakone"),
        [True, False, False, False, False, False, True],
    )
    uv[2] = [-12, 8]
    assert not study.screen(xy, uv, groups, "minami")[2]


@pytest.mark.skipif(
    not os.environ.get("TOUGE_THRESHOLD_REPLAY"),
    reason="Needs private LP and V9 packets",
)
def test_regenerate_both_station_thresholds_from_registered_sources():
    doc, raw, notes = study.build()
    assert (
        sha256(study.gv.encode(doc)).hexdigest()
        == "c0cb6ac6236e2d80e8b3cf0b7f77c1258048a487f4b33787061a59810a8a8676"
    )
    assert (
        sha256(zlib.decompress(raw)).hexdigest()
        == "43cb1a531739b736514f06270877fe8d7eab42444dda37643a9bd529b35bd3a9"
    )
    assert [row["cells"] for row in notes] == [2944, 6520, 835]
    assert all(row["max_ground_delta_m"] < 0.037 for row in notes)
