"""Synthetic post centres, cable paths and continuous triangular terrain."""

from pathlib import Path

import numpy as np
import pytest
import shapely as sh


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import rail_ground
    import roadside

    return rail_ground, roadside


def fixture():
    # The bank rises to 40 cm at x=1, between the ends of the first cable.
    v = np.array(
        [
            [x, h, z]
            for x, h in [(0.0, 0.0), (1.0, 0.4), (2.0, 0.0), (3.0, 0.0)]
            for z in (0.0, 2.0)
        ]
    )
    f = np.array([[0, 1, 2], [2, 1, 3], [2, 3, 4], [4, 3, 5], [4, 5, 6], [6, 5, 7]])
    rails = []
    for uid, start, end in [("r", 0, 2), ("next", 2, 3)]:
        path = np.array([[start, 0.2, 0.5], [end, 0.2, 0.5]])
        seg = {"start_m": start, "end_m": end}
        rails.append((uid, seg, path, path + [0, 0.5, 0]))
    posts = [
        (uid, np.array([x, 0.8, 0.5]), np.array([x, y, 0.5]))
        for uid, x, y in [("r", 0, -0.2), ("r", 2, -0.1), ("next", 3, 0.04)]
    ]
    return rails, posts, sh.box(-1, -3, 4, 0), v, f, ([-1.0, 2.0], [0.0, 3.0], 2.0), 0.1


def test_crossing_and_floating_support_between_regular_stations(modules):
    rg, _ = modules
    report = rg.inspect_rails(*fixture())
    run = report["rails"][0]
    assert run["lowest_edge_m"] == -0.2 and run["upper_edge_min_m"] == 0.3
    assert run["buried_estimate_m"] == 1.0
    assert run["worst_estimate"] == {"timed_m": 0.0, "station_m": 1.0}
    assert report["summary"]["segments_with_buried_edge"] == 1
    assert report["summary"]["spans_overlapping_timed"] == 2
    assert report["summary"]["min_post_penetration_m"] == -0.04
    assert report["supports"][2]["position_estimate"]["timed_m"] == 2.0
    assert [r["spans"][0]["support_indices"] for r in report["rails"]] == [
        [0, 1],
        [1, 2],
    ]


def test_chord_is_hypothetical_and_does_not_mutate_rail(modules):
    rg, _ = modules
    path = np.array([[0.0, 0.1, 0.40], [1.0, 0.25, 0.6], [2.0, 0.1, 0.4]])
    original = path.copy()
    road = sh.box(0.95, -1, 1.05, 0.2)
    assert road.distance(sh.LineString(path[:, [0, 2]])) > 0.25
    s, q, *_ = rg._samples(path, path + 0.5, 0.13)
    assert np.diff(q).max() <= 0.13 and set(s) <= set(q)
    (result,) = rg._spans(path, s, path[[0, -1]][:, [0, 2]], road)
    assert result["chord_under_25cm"] and result["chord_clearance_m"] == 0.2
    assert result["plan_deviation_m"] == 0.2 and result["vertical_deviation_m"] == 0.15
    np.testing.assert_array_equal(path, original)


def test_invalid_spacing_missing_post_and_absent_terrain_fail_closed(modules):
    rg, _ = modules
    args = fixture()
    with pytest.raises(ValueError, match="spacing"):
        rg.inspect_rails(*args[:-1], 0)
    with pytest.raises(ValueError, match="support"):
        rg.inspect_rails(args[0], args[1][:-1], *args[2:])
    with pytest.raises(ValueError, match="terrain"):
        rg.inspect_rails(*args[:3], args[3] + [50, 0, 0], *args[4:])


@pytest.mark.parametrize("beam", [True, False])
def test_world_reconstruction_from_rotated_strips(modules, beam):
    rg, rs = modules
    base = np.array([[3.0, 900.0, 2.0], [5.0, 901.0, 2.0]])
    parts = rs._rail(base, 0.75, beam, base[:, 1])
    row = {
        "id": "p",
        "status": "placed",
        "category": "guardrail",
        "strips": len(parts),
        "prefix": "test",
        "asset": "roadside/w_beam" if beam else "roadside/guardrail",
    }
    objects = {"instances": [], "templates": {}}
    for i, part in enumerate(parts):
        name = f"test_{i}"
        tpl, inst = rs._strip(name, *part)
        objects["instances"].append(inst)
        objects["templates"][name] = tpl
    rails, posts = rg._decode(objects, [row])
    assert len(rails) == 1 and len(posts) == 2
    np.testing.assert_allclose(rails[0][2], parts[0][1] + parts[0][2], atol=1e-6)
    np.testing.assert_allclose(posts[0][1], base[0] + [0, 0.79, 0], atol=1e-6)
    objects["instances"].pop()
    with pytest.raises(ValueError, match="Missing rail strip"):
        rg._decode(objects, [row])
