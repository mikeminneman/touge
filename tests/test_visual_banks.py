"""Same-root foliage substitutions for densely planted banks."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def banks(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import visual_banks

    return visual_banks


def bed(z=0.0):
    vertices = np.array(
        [[-20, -20, 0], [20, -20, 0], [20, 20, 0], [-20, 20, 0], [0, 0, z]],
        dtype=float,
    )
    return vertices, np.array([[i, (i + 1) % 4, 4] for i in range(4)])


def plants():
    return [[i * 1.4, 0, 0, 1.3, 1.5, 2, 123 + i, i, 0] for i in range(-3, 4)]


def test_green_banks_shrink_within_existing_cylinders_and_keep_seeds(banks):
    sites = plants()
    runs = [{"method": "uphill_bank"}]
    result, swaps = banks.remix(sites, runs, bed())
    assert sites == plants()
    assert 3 <= len(swaps) < len(sites)
    for old, new in zip(sites, result, strict=True):
        if old == new:
            continue
        assert swaps[banks.native.digest(old)] == banks.native.digest(new)
        assert old[:3] == new[:3] and old[6:] == new[6:]
        assert old[5] == 2 and new[5] == 1
        assert old[3] >= new[3] and old[4] > new[4]
        assert banks.native.fit(new, True)
    assert banks.remix(sites[::-1], runs, bed()) == (result[::-1], swaps)
    assert len(banks.remix(sites, runs, bed(), limit=2)[1]) == 2


def test_isolated_or_unrelated_roots_stay_unchanged(banks):
    sites = plants()
    assert banks.remix(sites, [{"method": "roadside"}], bed()) == (sites, {})
    runs = [{"method": "uphill_bank"}]
    assert banks.remix(sites[:4], runs, bed()) == (sites[:4], {})
    sites[2][5] = 1
    assert banks._groups(sites[:3], runs) == [1]
    sites[1][5] = 0
    assert banks._groups(sites[:3], runs) == []
    sites = plants()
    for row in sites[:3]:
        row[8] = 1
    assert banks._groups(sites, runs * 2) == []
    sites[0][8] = -1
    with pytest.raises(ValueError, match="Unknown planting run"):
        banks._groups(sites, runs * 2)


def test_bank_premium_cannot_overrun_requested_ceiling(banks):
    doc = {"undergrowth": {"lod0_triangles": 3828}}
    assert banks.PREMIUM == 27
    assert banks.allowance(doc, 16000) == 128
    assert banks.allowance(doc, 3881) == 1
    assert banks.allowance(doc, 3828) == 0
    with pytest.raises(ValueError, match="total triangle budget"):
        banks.allowance(doc, 3827)
    sites = plants()
    assert banks.remix(sites, [], None, 0) == (sites, {})
    with pytest.raises(ValueError, match="Invalid green bank limit"):
        banks.remix(sites, [], None, -1)


def test_shrinking_a_clump_cannot_move_a_canopy_tree(banks):
    original = plants()
    sites, swaps = banks.remix(original, [{"method": "uphill_bank"}], bed())
    plan = {"sites": sites, "checks": {"green_banks": swaps}}
    doc = {"sites": original[::-1]}
    np.testing.assert_array_equal(banks.canopy_clearances(plan, doc), original)
    with pytest.raises(ValueError, match="Unexpected bank"):
        banks.canopy_clearances(plan, {"sites": []})
    with pytest.raises(ValueError, match="Missing bank"):
        banks.canopy_clearances({**plan, "sites": []}, doc)


def test_support_guard_includes_interior_and_missing_triangles(banks):
    # The corners and the root are well seated. The terrain has a high point
    # midway between, invisible to a corners-only check.
    plot = np.array([[[-1, -1], [-1, 1], [1, -1], [1, 1]]], dtype=float)
    root = np.array([0.0])
    v, f = bed()
    v[:4, :2] /= 20
    v[4, 0] = 0.75
    assert banks._supported((v, f), plot, root, 0.4)[0]
    assert not banks._supported((v, f[:-1]), plot, root, 0.4)[0]
    # Duplicate faces cannot compensate for a hole on the other side.
    assert not banks._supported((v, f[[0, 0, 2, 2]]), plot, root, 0.4)[0]
    v[4, 2] = 0.6
    assert not banks._supported((v, f), plot, root, 0.4)[0]


def test_remap_cannot_conceal_a_shifted_or_missing_bank(banks):
    from integrations.visual_planting import _check_banks

    row = plants()[3]
    new = banks._choice(row)
    remap = {banks.native.digest(row): banks.native.digest(new)}
    plan = {"checks": {"green_banks": remap}, "sites": [new]}
    spans = [(-1, 1, "left", "unused")]
    _check_banks([row], spans, plan)
    new[0] += 0.05
    remap[banks.native.digest(row)] = banks.native.digest(new)
    with pytest.raises(ValueError, match="lost an approved"):
        _check_banks([row], spans, plan)
    plan["sites"] = []
    with pytest.raises(ValueError, match="lost an approved"):
        _check_banks([row], spans, plan)
