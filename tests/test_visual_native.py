"""Synthetic preflight for decorative cover. Requires no builder or game data."""

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import verge_corridor
    from integrations import visual_native as vn
finally:
    sys.path.pop(0)


def row(kind=0, radius=0.42, height=0.35):
    return [1, 2, 3, radius, height, kind, 7325, 0, 0]


@pytest.mark.parametrize("kind,r,h", [(0, 0.42, 0.35), (1, 0.65, 0.72), (2, 1.3, 1.5)])
def test_footprint_reserved_for_any_yaw(kind, r, h):
    point = row(kind, r, h)
    key, s = vn.fit(point, True)
    name, hx, hy, top = vn.PALETTE[kind]
    assert key == name and 0.55 <= s <= 1.6
    assert s * math.hypot(hx + 0.01, hy + 0.01) + 0.015 <= r
    assert 0.6 * h <= s * top < s * (top + 0.01) <= h
    assert 0.6 * r <= s * math.hypot(hx, hy)
    xyz, _, _, material = vn._proxy(kind)
    assert material == "verge_proxy"
    np.testing.assert_allclose(xyz.max(0), [hx, top, hy], atol=1e-6)
    if kind == 2:
        assert vn.fit(point, False) is None


@pytest.mark.parametrize("r,h", [(0.23, 0.35), (0.41, 1.1), (1.3, 0.32)])
def test_reject_too_small_or_bad_shape(r, h):
    assert vn.fit(row(0, r, h), True) is None


@pytest.mark.parametrize(
    "bad", [[], [row(), row()], [row(3)], [row(0, -1)], [row(0, 0.42, math.nan)]]
)
def test_malformed_sites(bad):
    with pytest.raises(ValueError):
        vn._records(bad)


def test_center_spacing_by_stable_priority_only_among_eligible_sites():
    a = np.tile(row(), (5, 1))
    a[:, 0] = [0, 0.1, 0.2, 0.55, 1]
    a[:, 6] = [4, 1, 2, 3, 5]
    keep = vn._separate(a, np.array([True, False, True, True, True]))
    assert keep.tolist() == [False, False, True, False, True]
    assert np.array_equal(
        vn._separate(a[::-1], np.array([True, True, True, False, True])), keep[::-1]
    )


def test_timed_summit_rays_also_sample_between_whole_path_stations():
    # A short plant on a raised shoulder along the 2 m ray between 0 and 5.
    path = np.array([[0.0, 0.0, 0.0, 0.0], [5.0, 5.0, 0.0, 0.0]])
    a = row()
    a[0:3] = [2, 2, 1.3]
    b = row()
    b[0:3] = [5, -2, 0]
    doc = {"targets": [[2, 100, 2]], "sites": [a, b], "frame": "x"}
    sites, counts = vn._select(doc, path, np.zeros(3), False)
    assert counts["sightline_skips"] == 1 and sites == [b]


def test_foot_check_uses_taller_report_bounds_for_summit(monkeypatch):
    path = np.array([[0.0, 0.0, 0.0, 0.0], [5.0, 5.0, 0.0, 0.0]])
    a = row(2, 1.35, 1.32)
    doc = {"targets": [[2, 100, 2]], "sites": [a], "frame": "x"}
    heights = []

    def inspect(eye, target, xy, z, radius):
        heights.append(z[0])
        return np.array([True])

    monkeypatch.setattr(verge_corridor, "_sightline", inspect)
    for feet in (False, True):
        vn._select(doc, path, np.zeros(3), True, check_feet=feet)
    assert heights[0] == a[2] + a[4]
    assert heights[1] > heights[0] + 0.1


def test_offsets_to_absolute_y_up_preserves_elevation_and_stable_yaw():
    sample = row()
    key, scale = vn.fit(sample, False)
    ir = SimpleNamespace(
        yaw_quat=lambda yaw: [0, math.sin(yaw / 2), 0, math.cos(yaw / 2)]
    )
    item = vn._instance(sample, 900, key, scale, ir)
    assert item["transform"]["position"] == [1, 902.98, -2]
    assert item["transform"]["scale"] == [scale] * 3
    assert item == vn._instance(sample, 900, key, scale, ir)
    sample[0] += 1
    assert item["id"] != vn._instance(sample, 900, key, scale, ir)["id"]


def _plan(tmp_path):
    for name in vn.INPUTS:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(name)
    key, _ = vn.fit(row(), False)
    plan = {
        "inputs": {k: vn.sha(tmp_path / k) for k in vn.INPUTS},
        "axes": "ENU",
        "targets": [[0, 0, 3]],
        "sources": ["credit"],
        "tall": False,
        "templates": {key: 1},
        "sites": [row()],
        "lod0_triangles": 97,
    }
    return json.loads(json.dumps({"plan": plan, "plan_sha256": vn.digest(plan)}))


@pytest.mark.parametrize("stale", vn.INPUTS)
def test_replay_must_match_control(tmp_path, stale):
    data = _plan(tmp_path)
    assert vn._read_plan(data, tmp_path)["sites"] == [row()]
    (tmp_path / stale).write_text("changed")
    with pytest.raises(ValueError, match="Different stage"):
        vn._read_plan(data, tmp_path)


def test_change_to_signed_record_and_wrong_cost(tmp_path):
    data = _plan(tmp_path)
    data["plan"]["sites"][0][1] = 99
    with pytest.raises(ValueError, match="Changed native"):
        vn._read_plan(data, tmp_path)
    data["plan"]["lod0_triangles"] = 40
    data["plan_sha256"] = vn.digest(data["plan"])
    with pytest.raises(ValueError, match="budget"):
        vn._read_plan(data, tmp_path)


def test_stable_site_keeps_yaw_and_id_across_renumbered_runs():
    site = row()
    key, _ = vn.fit(site, True)
    before = vn.digest(site)
    old, angle = vn._identity(site, key, False)
    assert old == "verge_" + before[:16]
    assert angle == 2 * math.pi * int(before[16:24], 16) / 2**32
    fixed = vn._identity(site, key, True)
    site[-1] += 2
    assert (old, angle) != vn._identity(site, key, False)
    assert fixed == vn._identity(site, key, True)
    site[0] += 0.01
    assert fixed != vn._identity(site, key, True)


def test_stale_or_unregistered_gutter_cannot_supply_ground(tmp_path):
    data = _plan(tmp_path)
    path = tmp_path / vn.GUTTER
    path.write_bytes(b"soil")
    with pytest.raises(ValueError, match="gutter"):
        vn._read_plan(data, tmp_path)
    data["plan"]["gutter_sha256"] = vn.sha(path)
    data["plan_sha256"] = vn.digest(data["plan"])
    assert vn._read_plan(data, tmp_path)["sites"] == [row()]
    path.write_bytes(b"new")
    with pytest.raises(ValueError, match="gutter"):
        vn._read_plan(data, tmp_path)


def test_new_identity_version_and_grove_must_be_declared(tmp_path):
    data = _plan(tmp_path)
    data["plan"]["site_id"] = "unknown"
    data["plan_sha256"] = vn.digest(data["plan"])
    with pytest.raises(ValueError, match="identity"):
        vn._read_plan(data, tmp_path)
    data["plan"]["site_id"] = vn.SITE_ID
    data["plan_sha256"] = vn.digest(data["plan"])
    (tmp_path / "render/touge_grove.glb").write_bytes(b"trees")
    with pytest.raises(ValueError, match="Different stage"):
        vn._read_plan(data, tmp_path)
