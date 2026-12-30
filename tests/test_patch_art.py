"""Budgeted material insets. Every test uses an invented chart, never a private input."""

import numpy as np
import pytest

from scripts.art_hills import classify
from touge import patch_art as pa


def scene():
    points = np.zeros((8, 8), dtype="<f4")
    points[:, :2] = np.array(
        [[1, 1], [1, 6], [6, 6], [6, 1], [10, 1], [10, 6], [15, 6], [15, 1]]
    )
    points[:, 4] = 1
    points[:, 6:] = points[:, :2] / 16
    triangles = np.array([[0, 1, 2], [0, 2, 3], [2, 4, 3], [4, 5, 6], [4, 6, 7]])
    return points, triangles, [[0, 0, 7, 7], [9, 0, 16, 7]]


def test_insets_preserve_all_source_corners_and_winding():
    p, t, windows = scene()
    digest = p.tobytes(), t.tobytes()
    groups, labels = pa.partition(p, t, windows, 16, 2)
    assert labels.tolist() == [0, 0, -1, 1, 1]
    for i, (keys, mesh, idx, uv, vertex) in enumerate(groups):
        assert len(pa.edges(idx)) == 4
        assert np.array_equal(p[t[keys], :6], mesh[idx, :6])
        assert np.allclose(mesh[:, 6:] * 2 - [i, 0], uv, rtol=0, atol=1e-7)
        assert np.allclose(mesh[:, :6], p[vertex, :6])
    assert digest == (p.tobytes(), t.tobytes())


def test_duplicate_out_of_range_and_wrong_facing_insets_refused():
    p, t, w = scene()
    with pytest.raises(ValueError, match="Overlapping"):
        pa.partition(p, t, [*w, w[0]], 16)
    with pytest.raises(ValueError, match="winding"):
        pa.partition(p, t[:, ::-1], w, 16)
    t[0, 1] = len(p)
    with pytest.raises(ValueError, match="source"):
        pa.partition(p, t, w, 16)
    with pytest.raises(ValueError):
        pa.edges(np.tile([0, 1, 2], (3, 1)))


def test_chart_interpolation_matches_each_shared_pixel_and_rejects_bad_join():
    p, t, w = scene()
    (a, _b), _ = pa.partition(p, t, w, 16)
    points = p[a[-1], :2]
    field = pa.project(points, a[3], a[2], 21)
    assert np.allclose(field[10, 10], [3.5, 3.5])
    with pytest.raises(ValueError, match="overlap"):
        pa.project(
            np.vstack([points, points + 1]),
            np.tile(a[3], (2, 1)),
            np.vstack([a[2], a[2] + 4]),
            21,
        )
    with pytest.raises(ValueError, match="Folded"):
        pa.project(points, a[3], a[2][:, ::-1], 21)
    ramp = np.repeat(np.arange(64)[None, :, None], 64, axis=0).repeat(3, axis=-1)
    worst = pa.seam_error(ramp, p[:, 6:], ramp, p[:, 6:], t)
    assert worst["peak"] == 0
    assert pa.seam_error(ramp, p[:, 6:], ramp, p[:, 6:] + 0.1, t)["peak"] > 5


def test_sweep_needs_both_sides_forward_and_final_station():
    cameras = [
        {"guide": g, "yaw": y, "pitch": -6, "blocks": [[12, 5], [24, 205]]}
        for g in (0, 25, 27)
        for y in (-27, 27, 0)
    ]
    hist = pa.exposure(cameras, 27)
    assert hist.sum() == 210 * len(cameras)
    for bad in [
        cameras[:-3],
        cameras[::-1],
        [*cameras[:-1], dict(cameras[-1], blocks=[[5, 4], [5, 9]])],
    ]:
        with pytest.raises(ValueError):
            pa.exposure(bad, 27)


def test_high_exposure_alone_cannot_create_a_chart():
    weights = np.zeros((50, 50))
    weights[9, 9] = 80000
    weights[35, 35] = 400
    support = np.zeros_like(weights)
    x = np.arange(201) + 42500.0
    y = -np.arange(201) - 83500.0
    assert pa.nominate(weights, support, x, y, 64, 1) == []
    support[35, 35] = 0.8
    ((selected, score),) = pa.nominate(weights, support, x, y, 64, 1)
    assert (
        score == 320
        and selected[0] < 142 < selected[2]
        and selected[1] < 142 < selected[3]
    )
    with pytest.raises(ValueError):
        pa.nominate(weights, support, x, -y, 64, 1)


def test_filtered_upper_heights_exclude_misses_and_extreme_outliers():
    count = np.array([3, 3])
    tops = np.zeros(2, dtype="f4")
    z = classify(
        count,
        20 * count,
        400 * count,
        np.array([0, 0, 0, 0, 1, 1, 1]),
        np.array([28, 31, 37, 66, 31, 33, 21]),
        tops,
    )
    assert tops.tolist() == [17, 13] and z[:, 3].tolist() == [1, 0]


def test_no_paint_inside_protected_or_unobserved_gap():
    x, y = np.meshgrid(np.arange(110) + 0.5, np.arange(110) + 0.5)
    field = np.stack([x, y], axis=-1)
    trees = (13 + np.sin(x * 0.76) + np.sin(y * 0.89)).astype("f4")
    trees[:34] = 0
    allow = np.ones(trees.shape, bool)
    allow[-25:] = False
    rgb, a = pa.paint(field, [0, 0], trees, 1.0, 1234, allow)
    assert rgb.shape == (110, 110, 3) and a.max() > 0.9 and not a[~allow].any()
    assert not a[:, :34].any()
    assert np.array_equal(a, pa.paint(field, [0, 0], trees, 1.0, 1234, allow)[1])
    trees[:] = 0
    assert not pa.paint(field, [0, 0], trees, 1.0, 1234, allow)[1].any()


def test_rebalance_and_rectangular_atlas():
    r = [{"domain": 10, "covered": k} for k in [9, 3, 6]]
    a = [[1, 100, 12, 0, 1], [2, 500, 55, 1, 0], [3, 90, 15, 0.6, 0.8]]
    pages = [[0, 0, 32, 64], [32, 16, 32, 24]]
    assert pa.rebalance(r, minimum=0.5, observations=a, pages=pages) == [2, 0]
    assert pa.validate_pages(pages).sum() == 32 * (64 + 24)
    p, t, w = scene()
    groups, labels = pa.partition(p, t, w, 16, pages=pages)
    for rect, (_, mesh, idx, uv, _) in zip(pages, groups, strict=True):
        assert np.allclose((mesh[:, 6:] * 64 - rect[:2]) / rect[2:], uv)
    assert labels.tolist() == [0, 0, -1, 1, 1]
    for rect in [
        [31, 16, 32, 24],
        [32, 0, 33, 24],
        [32.0, 16, 8, 10],
        [-1, 0, 8, 8],
        [32, 0, 7, 9],
    ]:
        with pytest.raises(ValueError):
            pa.validate_pages([pages[0], rect])
    a[0][2] = 101
    with pytest.raises(ValueError, match="Malformed"):
        pa.rebalance(r, minimum=0.5, observations=a, pages=pages)
