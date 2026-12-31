"""Keep the optional low-cover profile independent of the 4.201 control."""

import hashlib
import json

import numpy as np
import pytest
import shapely as sh

from integrations import growth_limits as base
from integrations import growth_limits_selective as alt
from integrations import growth_limits_selective_check as check


def obstacles():
    return {
        "paved": [("parking", [sh.box(-3, -2, 0, 2)])],
        "hard": [
            ("turnout", [sh.box(-3, -2, 7, 2)]),
            ("event", [sh.box(1, -1, 1.75, 1)]),
            ("lot_reserve", [sh.box(6, -2, 13, 2)]),
            ("branch", [sh.box(3, -2, 4, 2)]),
            ("building", [sh.box(9.5, -1, 10, 1)]),
            ("low_rail", [sh.LineString([(6, 0), (6, 1)])]),
            ("post", [sh.box(11.98, -0.02, 12.02, 0.02)]),
        ],
        "soft": [("rail", [sh.LineString([(5, -1), (5, 1)])])],
    }


def test_overlap_with_event_road_and_structures_remains_hard():
    rows = obstacles()
    original = base.Limits(rows)
    updated, changed = alt.split(rows, [sh.box(-2, -1, 12.5, 1)])
    assert changed.area == pytest.approx(29.0)
    assert rows["paved"] is updated["paved"]
    assert len(rows["soft"]) == 1
    assert len(rows["hard"]) == 7
    new = base.Limits(updated)
    xy = np.array(
        [
            [-1, 0],
            [1.88, 0],
            [3.3, 0],
            [9.88, 0],
            [6, 0.4],
            [12, 0],
            [8, 0],
            [5, 0],
            [12.4, 0],
        ]
    )
    assert not original.allowed(xy, 0.13, 0.1).any()
    q = new.query(xy)
    assert (q.pavement_m == original.pavement(xy)).all()
    assert q.hard_reason[:6].tolist() == [
        "parking",
        "event",
        "branch",
        "building",
        "low_rail",
        "post",
    ]
    assert q.allowed(0.13, 0.18).tolist() == [False] * 6 + [True, True, False]
    assert not q.allowed(0.13, 0.181).any()
    assert (new.allowed(xy, 0.13, 0.18) == q.allowed(0.13, 0.18)).all()
    assert not base.Limits(rows).allowed(xy, 0.13, 0.18).any()


def test_partial_removal_and_holes_do_not_create_tall_openings():
    rows = obstacles()
    clipped = sh.box(-2, -1, 12.5, 1) - sh.box(7, -0.5, 8, 0.5)
    updated, _ = alt.split(rows, [clipped])
    new = base.Limits(updated)
    assert not new.allowed([7.5, 0], 0.03, 0.02)
    assert not new.allowed([7, 0.75], 0.25, 0.18)
    assert new.allowed([7, 0.75], 0.20, 0.18)
    xy = np.stack(np.meshgrid(np.arange(-6, 16, 0.1), np.arange(-3, 3, 0.1)), axis=-1)
    before = base.Limits(rows).query(xy)
    after = new.query(xy)
    assert np.all(after.hard_m >= before.hard_m - 1e-12)
    assert np.all(after.soft_m <= before.soft_m + 1e-12)
    for radius in (0, 0.05, 0.18, 0.31):
        assert not (after.allowed(radius, 0.181) & ~before.allowed(radius, 0.181)).any()


def test_no_matched_lot_or_turnout_fails_closed():
    with pytest.raises(ValueError, match="Missing reviewed lawns"):
        alt.split(obstacles(), [sh.box(13, 0, 20, 1)])


def test_wrong_profile_does_not_reuse_the_base_cache(tmp_path, monkeypatch):
    assert alt.VERSION != base.VERSION
    manifest = {"stage": "4.201", "frame": "stale", "layers": []}
    raw = json.dumps(manifest).encode()
    (tmp_path / "manifest.json").write_bytes(raw)
    monkeypatch.setattr(base, "MANIFEST", hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="Wrong stage frame"):
        alt.load(tmp_path)
    with pytest.raises(ValueError, match="Refusing to replace"):
        alt.prepare(tmp_path)
    monkeypatch.setattr(alt, "SITES", tmp_path / "manifest.json")
    with pytest.raises(ValueError, match="Unexpected growth seed selection"):
        alt.prepare(tmp_path / "fresh")


def test_openings_use_local_forward_and_left_not_world_offsets(monkeypatch):
    monkeypatch.setattr(
        alt, "PATCHES", {12: (("test", [(1, 0), (3, 0), (3, 1), (1, 1)]),)}
    )
    path = np.zeros((2, 8))
    path[:, 7] = [0, 24]
    path[:, 1] = 5
    path[:, 2] = [100, 124]
    assert dict(alt.openings(path))["test"].equals(sh.box(4, 113, 5, 115))


def test_ab_review_rejects_wrong_cache_and_physical_releases(tmp_path):
    path = tmp_path / "cache.npz"
    np.savez(path, version=alt.VERSION)
    with pytest.raises(ValueError, match="Changed clearance cache"):
        check.read(path, alt.VERSION)
    rows = obstacles()
    modified, _ = alt.split(rows, [sh.box(-2, -1, 12.5, 1)])
    xy = np.array([[1.2, 0], [7, 0]])
    before = base.Limits(rows).query(xy)
    after = base.Limits(modified).query(xy)
    assert check.compare(before, after).tolist() == [True, True]
    after.hard_m[0] = 0.01
    with pytest.raises(ValueError, match="Released physical footprint"):
        check.compare(before, after)
    after.pavement_m[1] += 0.01
    with pytest.raises(ValueError, match="Changed pavement"):
        check.compare(before, after)
