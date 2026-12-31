"""No private inputs are needed to test the V9 bank response."""

import numpy as np
import pytest
import shapely as sh

from integrations import sky_verge_material as material
from integrations import sky_verge_response as shader
from integrations import sky_verge_route as route


def test_field_gate_never_overrides_existing_rock_or_pavement():
    normal = np.tile([1.0, 0.0, 1.0], (9, 1))
    weights = np.tile([0.70, 0.73, 1.0, 0.33], (9, 1))
    weights[6, -1] = 0.84
    weights[7] = 0
    normal[8] = [0, 0, 1]
    red = np.full(9, 0.94)
    red[1] = 0
    before, after = material.response(
        normal, weights, red, np.array([1, 1, 2, 5, 13, 14, 1, 12, 1])
    )
    assert after[0] > before[0]
    assert np.array_equal(before[1:], after[1:])
    assert before[1:7].sum() == 0
    assert after[7] > 0.99


def test_response_monotonic_with_bank_steepness_and_not_face_winding():
    a = np.deg2rad(np.arange(90))
    normal = np.c_[np.sin(a), np.zeros(len(a)), np.cos(a)]
    shares = np.tile([0.69, 0.44, 0.72, 0.2], (len(a), 1))
    red = np.full(len(a), 0.9)
    slot = np.ones(len(a))
    _, y = material.response(normal, shares, red, slot)
    assert np.all(np.diff(y) >= 0) and y[0] == 0
    assert y[-1] == pytest.approx(0.34 * 0.99)
    assert np.allclose(y, material.response(-normal, shares, red, slot)[1])


def test_no_new_roots_assumed_under_an_existing_low_bound():
    terrain = np.zeros((4, 11))
    terrain[:, -1] = 1
    # Flat ground, repeated low returns and no hard conflict except position 3.
    data = {
        "xy": np.array([[0.2, 0.0], [0.55, 0.05], [1.1, 0.0], [1.4, 0.0]]),
        "terrain": terrain,
        "lp": np.tile([0.1, 15, 4, 0.5, 0, 0, 0, 0.01, 3, 5], (4, 1)),
        "distance": np.array(
            [[2.0, 1.0, 1.0], [2.0, 1.0, 1.0], [2.0, 1.0, 1.0], [0.5, 0.5, 0.5]]
        ),
    }
    raw = np.array([[0, 0, 0.7, 15, 0, 1]])
    possible, open_site = material.opportunities(data, raw, np.array([True]))
    assert possible.tolist() == [False, True, True, False]
    assert open_site.tolist() == [False, False, True, False]


def test_material_probe_rejects_duplicate_cell_faces(monkeypatch):
    cell = {"box": [0, 0, 0, 1, 1, 1], "parts": [[1]]}
    pts = np.zeros(3, dtype=route.src.gv.VERTEX)
    pts["xyz"] = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    pts["normal"][:, 2] = 127
    monkeypatch.setattr(
        route.src, "triangles", lambda *_: [(1, pts, np.array([[0, 1, 2]]))]
    )
    xy = np.array([[0.25, 0.25]])
    hit = route.sample_cells({"terrain": [cell]}, xy)
    assert hit[0, 5] == hit[0, -1] == 1
    ambiguous = route.sample_cells({"terrain": [cell, cell]}, xy)
    assert np.isnan(ambiguous).all()


def test_position_jitter_is_stable_in_negative_cells():
    p = np.array([[-2.34, 4.5], [2.34, 4.5], [1.99999999, 4.5], [2.0, 4.5]])
    q = shader.noise(p)
    assert np.all((q >= 0) & (q <= 1))
    assert q[0] != q[1] and q[2] == pytest.approx(q[3], abs=1e-8)
    assert np.array_equal(q, shader.noise(p[::-1])[::-1])


def test_oblique_pixels_lose_fine_texture():
    points = np.array([[15.0, -2500.0], [14.0, -2420.0]])
    result = shader.response(
        points, np.eye(2), np.array([True, False]), np.array([0.12, 0.21]), np.ones(2)
    )
    assert result["fine"] == result["tip_highlights"] == 0 and result["medium"] == 1


def test_reserve_fade_includes_boundaries_and_uses_metric_corners():
    for x, y, a, b in route.RESERVES:
        p = np.array(
            [
                [x, y],
                [a, b],
                [(x + a) / 2, (y + b) / 2],
                [a + 1.5, b],
                [a + 0.9, b + 1.2],
                [a + 3, b],
            ]
        )
        np.testing.assert_allclose(route.reserve_fade(p), [0, 0, 0, 0.5, 0.5, 1])


@pytest.mark.parametrize("key", ["event", "gantry", "parking"])
def test_fails_closed_if_event_margin_or_plaza_escapes_reserve(key, monkeypatch):
    monkeypatch.setattr(route.verge, "SAMPLES", {})
    x, y, *_ = route.RESERVES[0]
    groups = {
        k: sh.STRtree([sh.Point(x + 3, y + 3)]) for k in ("event", "gantry", "parking")
    }
    area = {"origin": np.array([x + 1, y + 1]), "size": [2, 3]}
    pads = {"cell": 0.2, "areas": [area]}
    route.verify_bounds(groups, pads)
    area["size"] = [800, 3]
    with pytest.raises(ValueError, match="Unprotected plaza"):
        route.verify_bounds(groups, pads)
    area["size"] = [2, 3]
    groups[key] = sh.STRtree([sh.Point(x + 1.99, y + 10)])
    with pytest.raises(ValueError, match="Missing event margin"):
        route.verify_bounds(groups, pads)
