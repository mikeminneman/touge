"""Ridge invariants, independent of the private review packets and game."""

import json

import numpy as np
import pytest

from integrations import growth_hedges
from integrations import sky_bamboo_ridge as ridge
from integrations import sky_bamboo_ridge_proof as proof


@pytest.fixture
def assets(monkeypatch):
    kit = ridge.kit
    source = {
        f"{name}/grass-{j}.json": json.dumps(growth_hedges.model(name, j)).encode()
        for name in kit.PLANTS
        for j in range(3)
    }
    source.update({"color.dds": b"original colour", "normal.dds": b"original normal"})
    edge = {n: kit.models(n, kit.baseline(source, n), edge=True) for n in kit.PLANTS}
    monkeypatch.setattr(kit, "source", source.copy)
    monkeypatch.setattr(ridge, "read_edge", lambda: edge)
    return edge


@pytest.mark.parametrize("name", ["Bamboo", "Coppice"])
def test_lod_and_buried_footprints(assets, name):
    ref = assets[name]
    candidate = ridge.variant()
    assert candidate == ridge.variant()
    trial = candidate[name]
    assert [len(m["indices"]) // 3 for m in trial] == [144, 56, 16]
    orig = ridge.kit.baseline(ridge.kit.source(), name)
    assert np.array_equal(ridge.sector.supports(orig), ridge.sector.supports(trial))
    assert len(ridge.sector.supports(trial)) == 120
    near, mid, far = [
        ridge.kit.arrays(p)[0].reshape(n, -1, 2, 3)
        for n, p in zip([24, 14, 4], trial, strict=True)
    ]
    assert np.array_equal(mid, near[:14, [0, 1, 3]])
    assert np.array_equal(far, mid[list(ridge.kit.FAR[name])])
    assert [np.max(ridge.kit.arrays(r)[0][:, 2]) for r in ref] == [
        np.max(ridge.kit.arrays(r)[0][:, 2]) for r in trial
    ]
    bundle = ridge.sector.bundle(candidate)
    assert (
        bundle["color.dds"] == b"original colour"
        and bundle["normal.dds"] == b"original normal"
    )
    assert ref != trial
    trial[2]["pos"][0][0] += 0.0001
    with pytest.raises(ValueError, match="buried"):
        ridge.sector.bundle(candidate)


def test_selector_rejects_reordering_holds_duplicates_bad_keys():
    names = [("p", 5, "proposal"), ("p", 3, "proposal"), ("h", 0, "habitat")]
    held = np.array([False, False, True])
    assert ridge.resolve({"p": [3, 5]}, names, held).tolist() == [True, True, False]
    for payload in (
        {"p": [5, 3]},
        {"p": [3, 3]},
        {"h": [0]},
        {"q": [3]},
        {"p": [6]},
        {"p": [3.0]},
        {"p": [False]},
        {},
    ):
        with pytest.raises(ValueError, match="row"):
            ridge.resolve(payload, names, held)


def test_station_is_continuous_at_steps_and_endpoints():
    drive = np.array(
        [[0, 0, 0, 0, 3999, 0], [1, 2, 0, 0, 4001, 1], [2, 2, 1, 0, 4002, 2]], float
    )
    xy = np.array([[-3, 0], [1, 0], [2, 0.6], [2.5, 3.36], [0.9, 0.1]])
    assert np.allclose(ridge.timed(drive, xy), [3999, 4000, 4001.6, 4002, 3999.9])
    drive[1, 1] = 0
    with pytest.raises(ValueError, match="drive"):
        ridge.timed(drive, xy)


def test_only_unheld_inside_half_open_region(monkeypatch):
    n = 7
    roots = np.zeros(n, ridge.guard.DTYPE)
    roots["xyz"][:, 0] = [3999.75, 4000, 4400, 4350, 5500, 6999.99, 7000]
    roots["seed"] = [1, 2, 3, 7, 4, 5, 6]
    roots["model"] = 24
    names = [("p", i, "proposal") for i in range(n)]
    held = np.array([False, False, True, False, False, False, False])
    drive = np.array([[0, 3000, 0, 0, 3000, 0], [1, 8000, 0, 0, 8000, 1]], float)
    monkeypatch.setattr(ridge, "raised", lambda _, r, z: r["xyz"][:, 0] == 5500)
    sel, stats, guard = ridge.choose(roots, names, held, drive, 0)
    assert np.flatnonzero(sel).tolist() == [1, 5]
    assert stats["in_range"] == 5 and stats["changed"] == 2
    assert guard.tolist() == [4]


def test_projected_pair_detects_swaps():
    before = np.array([True, False, True, False])
    after = np.array([False, True, True, False])
    assert proof.pair(before, after) == {
        "overlap": 1 / 3,
        "lost": 1,
        "gained": 1,
        "delta": 0,
    }
    with pytest.raises(ValueError, match="Empty"):
        proof.pair(before & False, after & False)


def test_raised_sweep_checks_either_side_and_rejects_datum_error():
    from integrations.growth_bend_review import view

    # One row tangent to each lateral edge after expanding 12 cm, one tall
    # but well outside and one centred substantially below the entire beam.
    m = np.arange(3800.0, 7201.0)
    drive = np.column_stack((m, m, m * 0, m * 0, m, m))
    roots = np.zeros(4, dtype=ridge.guard.DTYPE)
    roots["xyz"][:, 0] = 4700
    roots["xyz"][:, 1] = [2.069, -2.069, 2.10, 0.0]
    roots["xyz"][3, 2] = -6
    roots["height"] = 2
    roots["radius"] = 0.5
    z = view.control.ORIGIN[2]
    assert ridge.raised(drive, roots, z).tolist() == [True, True, False, False]
    with pytest.raises(ValueError, match="datum"):
        ridge.raised(drive, roots, z + 0.005)


def test_geometry_audit_rejects_lower_top_even_below_ceiling(assets, monkeypatch):
    roots = np.zeros(2, dtype=ridge.guard.DTYPE)
    roots["model"] = [24, 25]
    roots["height"] = 3
    roots["radius"] = 2
    roots["q"][:, 3] = 32767
    roots["scale"] = 1
    monkeypatch.setattr(
        ridge.guard, "contact_map", lambda p: (None, ridge.guard.transforms(p))
    )
    trial = ridge.variant()
    sel = np.ones(2, bool)
    assert ridge.check(roots, sel, trial)["Bamboo"]["lod_top_delta_m"] == [
        0.0,
        0.0,
        0.0,
    ]
    for point in trial["Bamboo"][0]["pos"]:
        if point[2] > 199:
            point[2] -= 0.05
    with pytest.raises(ValueError, match="top"):
        ridge.check(roots, sel, trial)
