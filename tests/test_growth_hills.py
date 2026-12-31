"""Local unit controls. No existing private assets required."""

import numpy as np
import pytest

from integrations import growth_hills as h
from integrations import growth_hills_data as source
from integrations import growth_hills_field as f
from integrations import growth_hills_returns as support
from integrations import growth_hills_views as views


def test_mixed_grid_halo_copies_only_neighbour():
    a = np.zeros((400, 300, 4), "u1")
    b = a.copy()
    t = np.zeros((400, 300))
    b[0, 20:25, 1] = 1
    cells = {(0, 0): ("one", None, a, t), (400, 0): ("two", None, b, t)}
    raw = source.halo(cells, (0, 0))
    assert raw[406, 26:31, 1].all()
    assert raw.sum() == 5
    assert not source.halo(cells, (400, 0))[:6].any()
    assert not source.halo({(0, 0): cells[(0, 0)]}, (0, 0)).any()


def test_ownership_is_symmetric_at_sheet_join():
    tiles = {}
    for i in (0, 400):
        obs = np.ones((400, 300, 4), "u1")
        tops = np.full((400, 300), 8.0)
        tiles[(i, 0)] = ("owner", None, obs, tops)
    left = f.measure(source.halo(tiles, (0, 0)))[0]
    right = f.measure(source.halo(tiles, (400, 0)))[0]
    assert np.array_equal(left[405:407, 22:98], right[5:7, 22:98])
    assert right[6, 80, 0]
    tiles[(400, 0)][2][0, 74, :] = 0
    assert not f.measure(source.halo(tiles, (400, 0)))[0][6, 80].any()


def test_lone_upper_return_and_unknown_bare_area_are_held():
    a = np.zeros((20, 20, 5))
    a[:, :, 0] = 1
    a[7, 7, 3:] = [1, 26]
    assert not f.measure(a)[0].any()


def test_mapped_urban_and_golf_are_always_excluded():
    zone = np.array([580100, 560100, 560200, 0, 0, 250105, 540100])
    for b in range(3):
        ok = f.approval(
            zone,
            np.full(7, b),
            np.array([33, 42, 90, 93, 118, 72, 69]),
            np.ones(7),
            np.ones(7),
        )
        assert not ok[:4].any()
        assert ok[-2:].all()
        assert bool(ok[4]) == (b != 2)


def test_unknown_tall_form_requires_dense_high_returns():
    zone = np.array([0, 0, 250105, 250105])
    accepted = f.approval(
        zone,
        np.zeros(4, int),
        np.full(4, 103.0),
        np.array([0.57, 0.93, 0.48, 0.98]),
        np.ones(4),
    )
    assert accepted.tolist() == [False, True, False, True]


def test_hash_preserves_address_under_subset_and_crop():
    a = np.array([[42600.5, -82450.5], [43200.5, -84530.5], [37700.1, -86320.6]])
    ids = [1, 0]
    assert np.array_equal(f.noise(a, 3)[ids], f.noise(a[ids], 3))
    assert not np.array_equal(f.noise(a, 3), f.noise(a, 4))


def test_chunked_third_highest_including_single_point_chunk():
    best = np.full((3, 3), -np.inf)
    n = np.zeros(3, int)
    support.third(np.array([0]), np.array([11.0]), n, best)
    support.third(np.array([0, 2, 2, 2, 0, 0]), np.array([9, 8, 7, 8, 5, 8.0]), n, best)
    support.third(np.array([1, 0, 0]), np.array([99, 3, 10]), n, best)
    assert n.tolist() == [6, 1, 3]
    assert best[0].min() == 9 and best[2].min() == 7 and np.isneginf(best[1].min())


def test_nearest_segment_wins_on_hairpin_and_clipped_ends():
    road = np.zeros((4, 8))
    road[:, 1:3] = [[0, 0], [100, 0], [100, 12], [0, 12]]
    road[:, 7] = [0, 100, 112, 212]
    d, s = source.guides(np.array([[20, 11.75], [50, 3], [-43, -2]]), road)
    assert np.allclose(s, [192, 50, 0])
    assert np.allclose(d, [0.25, 3, np.hypot(43, 2)])
    with pytest.raises(ValueError):
        source.guides(np.array([[20, 11.75]]), road[[0, 0, 1]])


def test_old_canopy_envelope_beyond_nearest_pivot():
    assert not h.clear_old(
        np.array([[0, 0]]),
        np.array([1.0]),
        np.array([[3.0, 0.0], [6.0, 0.0]]),
        np.array([0.6, 6.0]),
    )[0]


def test_contact_in_hole_and_two_inconsistent_layers_fail():
    p = np.array([[0.0, 0.0, 1.0], [10.0, 0.0, 1.0], [0.0, 10.0, 1.0]])
    t = np.array([[0, 1, 2]])
    q = np.array([[2.0, 2.0], [12.0, 12.0]])
    meshes = {"mixed": (p, t), "vista": (p + [0.0, 0.0, 0.3], t)}
    assert np.isnan(h.contact(meshes, q)[0]).all()
    meshes["vista"] = (p + [0.0, 0.0, -0.01], t)
    z, s, _ = h.contact(meshes, q)
    assert z[0] == 1.0 and np.isnan(z[1]) and s[0] == 0


def test_swept_radius_uses_both_horizontal_offsets():
    r, low, high = f.sizes({"origin_m": [1, 5, -2], "extent_m": [3, 5.2, 1]})
    assert r > 5 and low < -0.2 and high > 10.2


def test_lake_occlusion_caps_vertical_and_horizontal():
    q = np.array([[0.0, 0.0], [50.0, 0.0]])
    rays = np.array(
        [
            [[-3, 1, 1], [3, 1, 1]],
            [[0, 0, 1], [0, 0, 4]],
            [[-4, 0, 3], [1, 0, 3]],
            [[-1, 0, -1], [-2, 0, 1]],
        ],
        float,
    )
    h1, b = views.cylinders(rays, q, np.zeros(2), np.ones(2) * 2, np.ones(2))
    assert h1.tolist() == [True, False] and b.tolist() == [True, True, False, False]


def test_long_lake_ray_between_discrete_samples_rejected():
    q = np.array([[8.75, 0.0]])
    hit, _ = views.cylinders(
        np.array([[[0.0, 0.0, 1.0], [3600.0, 0.0, 1.0]]]),
        q,
        np.zeros(1),
        np.ones(1) * 2,
        np.array([0.001]),
    )
    assert hit[0]


def test_summit_catches_interior_and_respects_height():
    path = np.array([[0, 0, -3, 0], [6, 0, 3, 0]], float)
    xy = np.array([[-40.0, 0.0], [-40.0, 80.0], [40.0, 1.0], [-40.0, 0.0]])
    bottom = np.array([1.0, 1.0, 1.0, 89.0])
    clear = views.summit(
        path, np.array([-1000.0, 0.0, 120.0]), xy, bottom, bottom + 6, np.ones(4)
    )
    assert clear.tolist() == [False, True, True, True]


def test_frustum_rejects_interior_replay_and_margin():
    base = np.array([[0.0, 0.0, 0.0], [0.0, 90.0, 0.0]])
    lower = np.array([-1000.0, -50.0, 80.0])
    upper = np.array([-900.0, 50.0, 120.0])
    xy = np.array(
        [[-500.0, 22.0], [-500.0, 0.0], [-500.0, -150.0], [-500.0, 45.0], [50.0, 0.0]]
    )
    z = np.full(len(xy), 44.0)
    clear = views.frustum(
        xy, np.ones(5), z, z + 12, (base - 1, base + 1), (lower, upper)
    )
    assert clear.tolist() == [False, False, True, False, True]
    with pytest.raises(ValueError):
        views.frustum(xy, np.ones(5), z, z + 12, (base - 1, base + 1), (upper, lower))


def test_boxes_cover_random_interpolated_target_rays():
    rng = np.random.default_rng(431)
    l = np.array([[0, -3, 9], [10, 460, 112]])
    u = l + [6, 7, 5]
    a = np.array([-2000, 520, 330])
    b = a + [200, 230, 120]
    ix = rng.integers(0, 2, 300)
    eye = rng.uniform(l[ix], u[ix])
    intercept = eye + rng.random((len(ix), 1)) * (rng.uniform(a, b, (len(ix), 3)) - eye)
    r = np.ones(len(ix)) * 0.001
    assert not views.frustum(
        intercept[:, :2], r, intercept[:, 2] - r, intercept[:, 2] + r, (l, u), (a, b)
    ).any()


def test_stage_order_units_and_id():
    d = {
        "en": [[44002.0, -87003.0]],
        "xy": [[2.0, -3.0]],
        "band": [0],
        "zone": [540100],
        "key": ["acrmg_decor_blackpine03"],
        "z": [3.0],
        "tree": [True],
        "scale": [0.86],
        "radius": [5.0],
        "sink": [0.11],
        "above": [12.2],
        "yaw": [np.pi],
    }
    row = h.records(d)[0]
    assert len(row) == 16 and row[0] == "hill-44002-87003"
    assert row[2:5] == [2.0, round(3 - 0.11 + source.ORIGIN[2], 6), 3.0]
    assert row[5:12] == [0.0, 1.0, 0.0, 0.0, 0.86, 0.86, 0.86]


def test_thinning_does_not_stack_across_bucket_edge():
    xy = np.array([[15.8, 0], [16.0, 0], [60, 0], [200, 5]])
    result = h.thin(
        xy, np.full(4, 3.0), np.arange(4), np.ones(4, bool), np.full(4, 55.0)
    )
    assert result.tolist() == [0, 2, 3]
