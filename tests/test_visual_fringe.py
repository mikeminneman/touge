"""Survey, sightline and placement guards for offline canopy additions."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import visual_fringe as fringe
finally:
    sys.path.pop(0)


@pytest.fixture
def register():
    index = {"project": "pilot", "frame": "survey-a"}
    cfg = {
        **index,
        "crs": "EPSG:6676",
        "box": [364, -151, 399, -115],
        # The second 400 m sheet is needed only for the 6 m grid margin.
        "sheets": {"08KE0000": "a" * 64, "08KE0001": "b" * 64},
        "cells_en": [[387.5, -122.5], [374.5, -141.5]],
    }
    return cfg, index


def test_cap_keeps_review_order_but_checks_crowding_beyond_the_cut(register):
    cfg, index = register
    assert fringe._cells(cfg, index, 1).tolist() == [[387.5, -122.5]]
    assert fringe._cells(cfg, index, 2).tolist() == cfg["cells_en"]
    cfg["cells_en"].append([393.5, -122.5])
    with pytest.raises(ValueError, match="Crowded"):
        fringe._cells(cfg, index, 1)


@pytest.mark.parametrize("cap", [-1, 0, 3, True, 1.0])
def test_cap_must_select_a_nonempty_reviewed_prefix(register, cap):
    with pytest.raises(ValueError, match="limits"):
        fringe._cells(*register, cap)


@pytest.mark.parametrize(
    "field,value",
    [
        ("crs", "EPSG:6677"),
        ("frame", "survey-b"),
        ("project", "unrelated"),
        ("box", [364.5, -151, 399.5, -115]),
        ("sheets", {"08KE0000": "a" * 64}),
        ("sheets", {"08KE0000": "a" * 64, "08KE0002": "b" * 64}),
        ("cells_en", [[387.0, -122.5]]),
        ("cells_en", [[399.5, -122.5]]),
        ("cells_en", [[-122.5, 387.5]]),
        ("cells_en", [[387.5, -122.5]] * 33),
    ],
)
def test_reject_misregistered_or_oversized_cell_list(register, field, value):
    cfg, index = register
    cfg[field] = value
    with pytest.raises(ValueError, match="fringe register"):
        fringe._cells(cfg, index, 1)


@pytest.fixture
def grid():
    offset = np.array([365, -145])
    east, north = np.indices((15, 17))
    soil = 800 + east + 0.1 * north
    tops = np.full_like(soil, 7.0)
    tops[5, 7] = 9.0
    return offset, soil, np.zeros_like(soil), tops, np.ones_like(soil, bool)


def test_grid_uses_absolute_en_and_requires_24_of_25_supported_cells(grid):
    en = np.array([[370.5, -137.5], [375.5, -133.5]])
    grid[4][3, 5] = False
    soil, top, fraction, maxima = fringe._measure(grid, en)
    np.testing.assert_allclose(soil, [805.7, 811.1])
    assert top.tolist() == [9.0, 7.0]
    np.testing.assert_allclose(fraction, [0.96, 1.0])
    assert maxima[0]
    grid[2][7, 9] = 4.01
    with pytest.raises(ValueError, match="contiguous canopy"):
        fringe._measure(grid, en)


@pytest.mark.parametrize("layer,value", [(2, 2.01), (3, 5.69), (4, False)])
def test_full_neighbourhood_cannot_substitute_for_root_support(grid, layer, value):
    grid[layer][5, 7] = value
    with pytest.raises(ValueError, match="contiguous canopy"):
        fringe._measure(grid, np.array([[370.5, -137.5]]))


@pytest.mark.parametrize("shift", [[2, 0], [0, -6]])
def test_shifted_grid_must_leave_a_four_cell_border_on_each_side(grid, shift):
    grid[0][:] += shift
    with pytest.raises(ValueError, match="outside common survey grid"):
        fringe._measure(grid, np.array([[370.5, -137.5]]))


def segment(x0, x1):
    return np.array([[0, x0, 0, 0], [abs(x1 - x0), x1, 0, 0]])


def cone(path, centre, target=(0, 1000, 1.32)):
    fringe._cone(path, np.array(target), np.array([centre]), [2.0], [4.0])


def test_cone_blocks_a_crown_between_two_clear_guide_probes():
    centre = [0, 60, 1.32]
    cone(segment(-18, -17.9), centre)
    cone(segment(17.9, 18), centre)
    for path in (segment(-18, 18), segment(18, -18)):
        with pytest.raises(ValueError, match="protected summit"):
            cone(path, centre)


def test_cone_accounts_for_eye_offset_radius_and_vertical_extent():
    path = segment(-0.1, 0.1)
    # Both centres exceed five degrees from the central ray at 100 m.
    for centre in ([12, 100, 1.32], [0, 100, 14.0]):
        with pytest.raises(ValueError, match="protected summit"):
            cone(path, centre)
    for centre in ([16, 100, 1.32], [0, 100, 18.0], [0, -100, 1.32]):
        cone(path, centre)
    with pytest.raises(ValueError, match="target too close"):
        cone(path, [16, 100, 1.32], target=(0, 4, 1.32))


@pytest.mark.parametrize(
    "path",
    [
        segment(-1, 1)[:1],
        segment(-1, 1)[:, :3],
        np.array([[0, -1, 0, 0], [2, 1, 0, np.nan]]),
        segment(-1, 1)[::-1],
        segment(1, 1),
    ],
)
def test_invalid_guide_cannot_be_reported_clear(path):
    with pytest.raises(ValueError, match="Invalid guide"):
        cone(path, [100, 20, 0])


@pytest.fixture
def park():
    pad = {
        "translation_m": "110, 220, 20",
        "pad_z_m": 320,
        "yaw_deg": 90,
        "blend_m": 25,
    }
    obj = {"service_park_pad": [90, 110, 220, 320, -4, 9, -2, 3]}
    report = {
        "service_park": {"placement": pad},
        "placement": {"theta_deg": 90, "cx": 50, "cz": 70, "tx": 100, "tz": 200},
        "cell": {"visuals": {"objects": {"by_reference": obj}}},
    }
    # Combined quarter turns and north inversion give E 21..34 and N -82..-77.
    forecast = [[20, -83], [35, -83], [35, -76], [20, -76]]
    return report, forecast


def test_park_clearance_includes_radius_forecast_and_larger_blend(park):
    xy = np.array([[89, -78]])
    r = np.array([3.0])
    assert fringe._park(*park, xy, r) == pytest.approx([51])
    with pytest.raises(ValueError, match="service park blend"):
        fringe._park(*park, xy - [1, 0], r)
    park[0]["service_park"]["placement"]["blend_m"] = 42
    with pytest.raises(ValueError, match="service park blend"):
        fringe._park(*park, xy, r)


def test_even_distant_roots_require_a_park_fitted_inside_forecast(park):
    report, forecast = park
    with pytest.raises(ValueError, match="outside reviewed"):
        fringe._park(report, np.array(forecast) + [2, 0], [[500, 500]], np.array([1]))


@pytest.mark.parametrize(
    "field,value",
    [
        ("translation_m", "110.1, 220, 20"),
        ("yaw_deg", 0),
        ("pad_z_m", 320.1),
        ("blend_m", -1),
    ],
)
def test_inconsistent_park_report_blocks_planning(park, field, value):
    park[0]["service_park"]["placement"][field] = value
    with pytest.raises(ValueError, match="park registration"):
        fringe._park(*park, [[500, 500]], np.array([1]))


@pytest.fixture
def clearance(monkeypatch, tmp_path):
    # Isolate physical overlap tests from the upstream survey and mesh readers.
    vc = fringe.vc
    monkeypatch.setattr(vc, "_read", lambda path: {})
    monkeypatch.setattr(vc, "_cables", lambda *args: ([], []))
    monkeypatch.setattr(
        vc, "_clearance", lambda *args: (np.array([True]), np.array([12]), None)
    )
    monkeypatch.setattr(vc, "_furniture", lambda *args: np.array([True]))

    def check(obstacle):
        markers = [sh.box(3.2, -11, 5, -9)] if obstacle == "marker" else []
        monkeypatch.setattr(fringe.marker_builder, "obstacles", lambda *args: markers)
        monkeypatch.setattr(
            fringe.visual_footprint,
            "exclusion",
            lambda *args: (np.array([obstacle != "grove"]), {}),
        )
        apron = np.array([[7, 9, 0], [7, 11, 0], [10, 10, 0]]) + [
            0 if obstacle == "apron" else 1,
            0,
            0,
        ]
        monkeypatch.setattr(
            vc.verge_sites, "_mesh", lambda *args: (apron, np.array([[0, 1, 2]]))
        )
        plan = {"sites": [[2.25 if obstacle == "plant" else 3, 10, 0, 1]]}
        prior = [{"position": [7.5 if obstacle == "prior" else 9, 10, 0]}]
        peaks = np.array([[7.5 if obstacle == "peak" else 15, 10]])
        return fringe._unoccupied(
            {},
            tmp_path,
            tmp_path,
            tmp_path,
            {},
            plan,
            np.zeros(3),
            [],
            None,
            None,
            np.array([[1, 10]]),
            np.array([2.0]),
            prior,
            peaks,
        )

    return check


def test_fringe_exclusions_retain_separated_roots(clearance):
    edge, gap = clearance(None)
    assert edge.tolist() == [12]
    assert gap.tolist() == [8]


@pytest.mark.parametrize(
    "obstacle,reason",
    [
        ("marker", "overlaps marker"),
        ("grove", "overlaps roadside or grove"),
        ("apron", "overhangs apron"),
        ("plant", "through low cover"),
        ("prior", "earlier trees"),
        ("peak", "earlier trees"),
    ],
)
def test_fringe_obstacles_guard_envelopes_and_trunks(clearance, obstacle, reason):
    with pytest.raises(ValueError, match=reason):
        clearance(obstacle)
