"""Synthetic, pin-independent tests for plant clearance and surface registration."""

import hashlib
import json

import numpy as np
import pytest
import shapely as sh

from integrations import growth_limits as gl
from integrations import growth_limits_check as check
from integrations import growth_limits_source as source


def rows():
    return {
        "paved": [
            ("road", [sh.box(-4, -7, 0, 7)]),
            ("paint", [sh.box(-0.3, -2, -0.2, 2)]),
        ],
        "hard": [
            ("post", [sh.box(1.9, -0.1, 2.1, 0.1)]),
            ("event", [sh.box(4, 1, 5, 2)]),
            ("turnout", [sh.box(4, 0, 7, 3)]),
            ("low_rail", [sh.LineString([(2, -4), (2, -3)])]),
        ],
        "soft": [("rail", [sh.LineString([(2, -5), (2, 5)])])],
    }


def test_independent_buffers_do_not_force_a_bare_strip_under_every_cable():
    m = gl.Limits(rows())
    xy = np.array([[2, 3], [2, 0], [2, -3.5], [0.5, -2], [-2, 0.5], [4.5, 1.3]])
    q = m.query(xy)
    assert q.hard_m == pytest.approx([2, 0, 0, 0.5, 0, 0])
    assert q.hard_reason.tolist() == [
        "road",
        "post",
        "low_rail",
        "road",
        "road",
        "event",
    ]
    assert q.soft_m.tolist() == [0] * 5 + [2.5]
    assert q.soft_reason.tolist() == ["rail"] * 3 + ["mowing"] * 2 + ["rail"]
    assert m.pavement(xy) == pytest.approx([2, 2, 2, 0.5, 0, 4.5])
    assert q.allowed(0.08, 0.18).tolist() == [True, False, False, True, False, False]
    assert not q.allowed(0.08, 0.181).any()
    assert not m.allowed([2.25, 0], 0.14, 0.05)
    assert m.allowed([2.25, 0], 0.10, 0.05)
    assert not m.allowed([2.3, 1], 0.201, 0.5)


def test_thresholds_and_mowing_band_apply_to_whole_projected_disc():
    m = gl.Limits(rows())
    xy = np.array([[0.125, 6], [0.126, 6], [0.849, 6], [0.851, 6]])
    q = m.query(xy)
    h = np.array([0.18, 0.18, 0.181, 0.181])
    assert q.allowed(0.1, h).tolist() == [False, True, False, True]
    assert np.array_equal(q.allowed(0.1, h), m.allowed(xy, 0.1, h))
    assert q.soft_m == pytest.approx([0, 0, 0.199, 0.201])


def test_priority_does_not_depend_on_batch_order():
    for kind in ["hard", "paved", "soft"]:
        table = rows()
        table[kind].reverse()
        q = gl.Limits(table).query([[-0.25, 1], [4.5, 1.5], [4.5, 2.5]])
        assert q.hard_reason.tolist() == ["paint", "event", "turnout"]


def test_unmodelled_access_and_footpath_differ_from_rendered_pavement():
    data = rows()
    data["soft"].append(("path", [sh.box(8, 1, 9, 2)]))
    q = gl.Limits(data).query([5, 8.5], 1.5)
    assert q.pavement_m.tolist() == [5.0, 8.5]
    assert q.hard_m.tolist() == [0.0, 1.5]
    assert q.allowed(0.05, 0.15).tolist() == [False, True]
    assert not q.allowed(0.05, 0.5).any()


def test_seam_and_inner_rings_survive_indexing_and_replay(monkeypatch):
    monkeypatch.setattr(gl, "BATCH", 3)
    rect = sh.box(0, 0, 16, 1)
    island = sh.box(8.5, 0.1, 9.5, 0.9)
    geo = sh.GeometryCollection(
        [rect - island, sh.MultiLineString([[(17, 0), (20, 0)], [(20, 1), (17, 1)]])]
    )
    table = rows()
    table["paved"] = [("road", [geo])]
    m = gl.Limits(table)
    x, y = np.meshgrid([8.2, 8.6, 9, 9.4, 9.7, 18], [0.5, 0.8])
    xy = np.stack([x, y], axis=-1)
    q = m.query(x, y)
    assert q.hard_m.shape == x.shape
    assert np.allclose(q.pavement_m, sh.distance(sh.points(xy), geo))
    assert np.allclose(m.pavement(xy), q.pavement_m)
    assert q.hard_m[0, 2] == pytest.approx(0.4)
    assert q.allowed(0.05, 0.08)[0, 2]
    replay = gl.Clearance(q.hard_m, q.soft_m, q.pavement_m)
    assert np.array_equal(m.allowed(xy, 0.05, 0.08), replay.allowed(0.05, 0.08))
    assert m.query([9, 0.5]).hard_m.shape == ()
    assert m.allowed(np.empty((0, 2)), 0.3, 0.1).shape == (0,)
    assert m.query(np.empty((3, 0, 2))).soft_m.shape == (3, 0)


@pytest.mark.parametrize("bad", [-1.0, np.nan, np.inf])
def test_bad_reach_or_cached_distances_rejected(bad):
    m = gl.Limits(rows())
    with pytest.raises(ValueError):
        m.allowed([1.0, 0.0], bad, 0.1)
    with pytest.raises(ValueError):
        m.query([1.0, 0.0]).allowed(0.0, bad)
    with pytest.raises(ValueError):
        gl.Clearance(1.0, bad, 1.0).allowed(0.0, 0.0)
    with pytest.raises(ValueError):
        gl.Clearance(5.0, 1.0, 0.1).allowed(1.0, 0.0)


@pytest.mark.parametrize(
    "bad", [[0, 1, 2], [np.inf, 2], [0.0, np.nan], [43072.0, -82134.0]]
)
def test_bad_coordinates_rejected(bad):
    with pytest.raises(ValueError):
        gl.Limits(rows()).query(bad)


def test_batch_query_matches_direct_closed_footprint_distances():
    rng = np.random.default_rng(4810)
    xy = rng.uniform(-10, 10, (3000, 2))
    r = rng.uniform(0.001, 1.2, len(xy))
    h = rng.uniform(0, 1, len(xy))
    table = rows()
    limits = gl.Limits(table)
    q = limits.query(xy)

    def reference(k):
        return sh.distance(
            sh.points(xy), sh.union_all([g for _, gs in table[k] for g in gs])
        )

    p = reference("paved")
    assert np.allclose(q.hard_m, np.minimum(reference("hard"), p))
    assert np.allclose(q.soft_m, np.minimum(reference("soft"), np.maximum(0, p - 0.65)))
    assert np.array_equal(q.allowed(r, h), limits.allowed(xy, r, h))


def test_all_triangle_corners_and_interiors_across_grid_line_are_checked():
    tri = np.array(
        [
            [[8.0, 0.0, 0.0], [10.0, 0.0, 0.0], [9.0, 2.0, 0.0]],
            [[8.0, 0.0, 0.0], [9.0, 2.0, 0.0], [8.0, 0.0, 1.0]],
        ]
    )
    groups = source.groups(tri)
    assert check.covers(tri, groups) == 0
    with pytest.raises(ValueError, match="Uncovered"):
        check.covers(tri + [0, 0.01, 0], groups)
    with pytest.raises(ValueError, match="Missing"):
        check.covers(tri, groups[:1])
    slot = int(np.flatnonzero(sh.area(groups))[0])
    groups[slot] = groups[slot] - sh.box(8.9, 0.3, 9.1, 0.4)
    with pytest.raises(ValueError, match="Uncovered"):
        check.covers(tri, groups)


def test_rail_samples_clipped_terrain_endpoints():
    beam = np.array([[[0.0, 0.0, 1.0], [6.0, 0.0, 1.6]]])
    floor = np.array([[[1.0, -1.0, 0.2], [1.0, 1.0, 0.2], [5.0, 0.0, 1.4]]])
    over = sh.intersection(sh.linestrings(beam[:, :, :2]), sh.polygons(floor[:, :, :2]))
    owners, gaps = source._under(beam, floor, over)
    assert len(owners) == 2 and gaps.min() == pytest.approx(0.1)
    assert gaps.max() == pytest.approx(0.9)


def test_unregistered_geometry_and_displaced_cache_fail_before_use(
    tmp_path, monkeypatch
):
    layers = []
    for kind, items in rows().items():
        for label, parts in items:
            layers.append(source.write_shapes(tmp_path, kind, label, parts))
    path = tmp_path / "manifest.json"

    def pin(frame):
        body = json.dumps({"stage": "4.201", "frame": frame, "layers": layers}).encode()
        path.write_bytes(body)
        monkeypatch.setattr(gl, "MANIFEST", hashlib.sha256(body).hexdigest())

    pin("bad")
    with pytest.raises(ValueError, match="frame"):
        gl.load(tmp_path)
    pin(gl.FRAME)
    assert gl.load(tmp_path).query([4.5, 1.2]).hard_reason == "event"
    (tmp_path / layers[0]["file"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed"):
        gl.load(tmp_path)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed"):
        gl.load(tmp_path)


def test_event_plan_rejects_missing_attached_items():
    with pytest.raises(ValueError, match="Incomplete event"):
        source._check_events(
            {"placements": [{"id": "incomplete", "attached": []}]},
            {"instances": [], "count": 0},
        )
