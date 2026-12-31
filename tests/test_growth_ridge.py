"""Synthetic projection, support and packet controls. No private inputs."""

import zlib

import numpy as np
import pytest

from integrations import growth_ridge as r
from integrations import growth_ridge_trace as trace


def patch(n=35):
    shape = (n, n)
    return [
        np.full((*shape, 3), [60, 86, 51]),
        np.full(shape, 4),
        np.full((*shape, 2), [9, 0]),
        np.full(shape, 150.0),
        np.zeros(shape, bool),
        np.ones(shape),
    ]


def test_direct_high_returns_win_over_satellite_colour():
    inputs = patch()
    obs = inputs[2]
    out = r.paint(*inputs)
    assert tuple(out[17, 17]) == (255, 0)
    obs[:, :, 1] = 9
    out = r.paint(*inputs)
    assert tuple(out[17, 17]) == (255, 255)
    obs[:] = 0
    inputs[0][:] = [36, 55, 26]
    out = r.paint(*inputs)
    assert 0 < out[17, 17, 1] <= 151


@pytest.mark.parametrize(
    "channel,value", [(1, 6), (1, 9), (1, 2), (1, 0), (3, 70), (4, True), (5, 0)]
)
def test_unsupported_even_at_bilinear_footprint(channel, value):
    inputs = patch()
    inputs[channel][17, 17] = value
    out = r.paint(*inputs)
    assert not out[16:19, 16:19, 0].any()
    assert out[7, 7, 0] > 0


def test_neutral_bright_and_water_samples_remain_excluded():
    inputs = patch()
    for rgb in ([60, 60, 60], [130, 140, 120], [30, 55, 110]):
        inputs[0][:] = rgb
        assert not r.paint(*inputs).any()


def test_reject_impossible_support_and_wrong_extent():
    inputs = patch()
    inputs[2][17, 17] = [2, 7]
    with pytest.raises(ValueError):
        r.paint(*inputs)
    inputs = patch()
    inputs[0] = inputs[0].transpose(2, 0, 1)
    with pytest.raises(ValueError):
        r.paint(*inputs)


def test_mask_registration_row_order_and_flat_border():
    field = np.zeros((r.HEIGHT, r.WIDTH, 2), "u1")
    field[11, 572] = [255, 37]
    x, y = r.grid()
    xy = np.c_[x[[11, -12], [572, 572]], y[[11, -12], [572, 572]]]
    assert np.allclose(trace.sample(field, xy) * 255, [[255, 37], [0, 0]])
    info, raw = r.packet(field)
    assert info["size"] == 817152 and zlib.decompress(raw) == field.tobytes()
    assert r.packet(field) == (info, raw)
    field[0, 1, 0] = 23
    with pytest.raises(ValueError):
        r.packet(field)
    with pytest.raises(ValueError):
        r.packet(field.transpose(1, 0, 2))


def test_only_eligible_viewer_slot_and_distance_get_support():
    field = np.full((r.HEIGHT, r.WIDTH, 2), 255, "u1")
    slot = np.array([38, 38, 38, 38, 38, 38, 21, 1, 15, 38])
    depth = np.array([90, 100, 142, 300, 800, 950, 300, 300, 300, 400])
    xyz = np.zeros((10, 3))
    xyz[:, :2] = [2500, -7720]
    uv = np.zeros((10, 2))
    uv[-1, 0] = 0.74
    w, _ = trace.support(field, slot, depth, xyz, uv)
    assert w[3] == 1 and 0 < w[2] < 1 and 0 < w[4] < 1
    assert not w[[0, 1, 5, 6, 7, 8, 9]].any()


def test_signed_barycentric_projection_and_occlusion():
    eye = np.array([0.15, 0.25, 2.0])
    ray = np.array([0.0, 0.0, -1.0])
    a = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    b = a + [1, 0, 0]
    c = a + [0, 1, 0]
    i, depth, weights = trace.project(eye, ray, a, b, c, 100)
    assert i == 1 and depth == 1 and np.allclose(weights, [0.60, 0.15, 0.25])
    assert np.allclose(trace.project(eye, ray, c, b, a, 5)[2], weights[::-1])
    assert trace.project(eye, ray, a, b, c, 0.5) is None
    assert trace.project(eye * [-1, -1, 1], ray, a, b, c, 5) is None
    assert trace.project(eye, -ray, a, b, c, 5) is None


def test_parallel_slab_ray():
    v = np.array([[1.0, 0.0, 0.0], [1.0, 0.1, 0.0], [0.0, 1.0, 0.0]])
    hits = trace.inside(
        np.array([0.0, 0.0, 1.0]), v, [1.0, 0.0, 0.0, 10.0, 2.0, 1.0], np.full(3, 100.0)
    )
    assert hits.tolist() == [0, 1]


def test_guard_fails_before_writing_outside_scratch(tmp_path):
    with pytest.raises(ValueError):
        r.generate(tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_capture_pair_with_shifted_control_is_rejected():
    before = np.zeros((554, 982, 3), dtype=np.uint8)
    after = before.copy()
    after[203, 433] = 80
    assert trace.pair_stats(before, after)["after"]["luma_std"] > 0
    after[302, 338] = 1
    with pytest.raises(ValueError):
        trace.pair_stats(before, after)
    with pytest.raises(ValueError):
        trace.pair_stats(before[:-1], after[:-1])


def test_mask_window_has_soft_edges_and_distinct_limits():
    x, y = r.grid()
    w = r.envelope(x, y)
    assert w.shape == (608, 672)
    # The eastern ellipse crosses the texture boundary. The hard support
    # test and its inward feather must win even on an all-vegetated crop.
    out = r.paint(
        np.full((*w.shape, 3), [51, 85, 38]),
        np.full(w.shape, 4),
        np.full((*w.shape, 2), [9, 8]),
        np.full(w.shape, 200.0),
        np.zeros(w.shape, bool),
        w,
    )
    assert w[:, -1].max() > 0.30
    assert not out[:, [0, -1]].any() and not out[[0, -1]].any()
    assert not out[:, -2, 0].any()
    assert np.max(abs(np.diff(out[:, -8:, 0].astype(int), axis=1))) < 55
    assert np.max(abs(np.diff(w, axis=0))) < 0.05
    assert np.max(abs(np.diff(w, axis=1))) < 0.05
    assert np.allclose(
        r.envelope(
            np.array([2495.0, 3790.0, 3030.0]), np.array([-7765.0, -7960.0, -7900.0])
        ),
        [1, 1, 0],
    )
