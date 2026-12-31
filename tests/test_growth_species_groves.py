"""Negative registration, ownership, contact and serialization controls."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def g(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import growth_groves

    return growth_groves


def test_no_woodland_in_meadow_unsupported_or_rock(g):
    types = np.array(
        ["wood", "scrub", "bamboo", "unknown", "grass", "managed", "mixed"]
        + ["wood"] * 6
    )
    obs = np.tile([9, 3, 5, 7], (len(types), 1))
    terrain = np.tile([0.0, 0.11, 0.2, 2], (len(types), 1))
    residual = np.zeros(len(types))
    dist = np.full(len(types), 15.0)
    dist[-6] = 30.0
    residual[-5] = np.nan
    terrain[-4, 3] = 4
    terrain[-3, 2] = 0.95
    obs[-2, 3] = 3
    obs[-1, 2] = 1
    state = g.supported(types, obs, terrain, residual, dist)
    assert np.array_equal(np.flatnonzero(state == 0), [0, 1, 2])


def test_true_neighbours_across_two_boundaries(g):
    full = np.full((400, 300), 7, np.float32)
    # The SW sheet is missing a single measurement right at its NE corner.
    sw = full.copy()
    sw[-1, -1] = 0.0
    data = {(-400, -300): sw, (0, -300): full, (-400, 0): full, (0, 0): full}
    a = g.measure(data, (-400, -300))
    b = g.measure(data, (0, 0))
    assert abs(a[-1, -1, 1] - 48 / 49) < 1e-6
    assert abs(b[0, 0, 1] - 48 / 49) < 1e-6
    assert a[-1, -1, 0] == 0 and b[0, 0, 0] == 7
    assert g.measure({(0, 0): full}, (0, 0))[0, 0, 1] < 0.34


def test_unseen_larger_neighbour_blocks_root(g):
    ok = g.separate(
        np.array([[0.0, 0.0], [10.0, 0.0]]),
        np.array([0.2, 0.2]),
        np.array([[0.0, 1.0], [0.0, 2.0]]),
        np.array([0.7, 2.1]),
    )
    assert ok.tolist() == [False, True]


def test_ring_contact_on_grade_and_missing_or_raised_rim(g):
    xy = np.array([[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0], [8.0, 0.0]])

    def sampler(p, *, full):
        assert full
        x = p[:, 0]
        z = x * 0.6
        z[(x > 2.1) & (x < 2.5)] = np.nan
        z[(x > 4.1) & (x < 4.5)] -= 0.5
        kind = np.where((x > 6.1) & (x < 6.5), 4, 1)
        return np.c_[z, np.full(len(x), 0.6), np.zeros(len(x)), kind]

    terrain = sampler(xy, full=True)
    terrain[-1, 0] += 0.01
    keep, pivot, shallow, deep = g.contact(sampler, xy, terrain, np.ones(len(xy)))
    assert keep.tolist() == [True, False, False, False, False]
    assert -0.27 < pivot[0] < -0.14 and 0.025 < shallow[0] < deep[0] < 0.515


def test_uneven_order_is_independent_of_storage_order(g):
    rng = np.random.default_rng(8)
    xy = rng.uniform(-29, 29, (1000, 2))
    d = {
        "xy": xy,
        "existing": rng.uniform(4, 19, len(xy)),
        "score": rng.random(len(xy)),
        "distance": rng.uniform(11, 29, len(xy)),
        "radius": rng.uniform(2, 4, len(xy)),
        "core": rng.random(len(xy)),
        "role": rng.choice(["canopy", "thicket"], len(xy)),
    }
    rich = g.choose(d, 200)
    order = rng.permutation(len(xy))
    assert np.array_equal(rich, order[g.choose(g.subset(d, order), 200)])
    assert np.array_equal(g.choose(d, 70), rich[:70])
    samples = xy[rich]
    dist = np.linalg.norm(samples[:, None] - samples[None], axis=2)
    np.fill_diagonal(dist, np.inf)
    r = g.spacing(d)[rich]
    assert np.all(dist > r[:, None] + r[None, :])


def test_ir_up_south_bound_and_pivot(g):
    asset = {
        "instanced": True,
        "path": "/Game/Foliage/Trees/sample",
        "origin_m": [0.5, 3.0, -0.9],
        "extent_m": [2.0, 3.1, 2.1],
        "lods": [{"triangles": 50}, {"triangles": 56}],
    }
    r, lo, hi, tris = g.orbital(asset)
    assert np.isclose(r, np.hypot(2.5, 3)) and np.isclose(lo, -0.1) and tris == 56
    d = {
        k: np.array([v])
        for k, v in {
            "xy": [3.0, -5.0],
            "pivot": -20.0,
            "yaw": np.pi / 2,
            "scale": 1.0,
            "key": "demo",
            "role": "canopy",
            "radius": r + 0.065,
            "above": hi + 0.035,
            "below": lo - 0.035,
            "distance": 20.0,
            "edge": 10.0,
            "top": 7.0,
            "shallow": 0.04,
            "core": 0.5,
        }.items()
    }
    row = g.pack(d, 0)
    assert row[2:5] == [3.0, g.control.ORIGIN[2] - 20.0, 5.0]
    assert np.isclose(row[6], -np.sqrt(0.5))
    g.check_rows([row], d, {"demo": asset})
    for index in (3, 4, 6, 9, 12, 13):
        changed = row.copy()
        changed[index] -= 0.1
        with pytest.raises(ValueError):
            g.check_rows([changed], d, {"demo": asset})
    with pytest.raises(ValueError):
        g.orbital({**asset, "instanced": False})


def test_rolling_cost_straddles_bins(g):
    assert g.peak_window(
        np.array([8.0, 104.0, 101.0, 204.0]), np.array([3, 7, 2, 4])
    ) == {"max_count": 3, "max_triangles": 12, "start_m": 8.0}


def test_companion_cell_ties_keep_one_provenance(g):
    from integrations import growth_groves_companions as c

    data = {
        "site": np.array([500, 4, 10, 2, 6]),
        "xy": np.array([[1.0, -6.0], [9.0, 4.0], [1.0, -6.0], [-5.0, 8.0], [9.0, 4.0]]),
    }
    clean = c.unique_positions(data)
    assert clean["site"].tolist() == [2, 4, 10]
    again = c.unique_positions(g.subset(data, [3, 4, 1, 2, 0]))
    for key, value in clean.items():
        np.testing.assert_array_equal(again[key], value)


def test_standalone_tree_requires_a_neighbour(g):
    from integrations import growth_groves_companions as c

    xy = np.array([[0.0, 0.0], [3.0, 0.0], [0.0, 20.0], [0.0, 50.0]])
    d = {
        "xy": xy,
        "score": np.arange(4),
        "core": np.ones(4),
        "rich_gap": np.array([20.0, 20.0, 15.0, 3.0]),
        "radius": np.full(4, 2.5),
    }
    assert set(c.select(d, cap=4)) == {0, 1, 3}
    assert len(c.select(d, cap=2)) <= 2


def test_no_companions_in_toll_floors(g):
    from integrations import growth_groves_companions as c

    guide = np.array([705.0, 769.0, 12920.0, 12960.0, 12975.9, 7100.0, 1194.0])
    clear = g.brush.guard(
        guide,
        guide - 250,
        np.full(len(guide), 2.0),
        np.ones(len(guide), bool),
        c.GUARDS,
    )
    assert not clear.any()
