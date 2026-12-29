"""Independent synthetic support, frame and whole-face coverage examples."""

import numpy as np
import pytest
import shapely as sh

from integrations import lake_view as lake


def plane():
    return np.array(
        [
            [[0.0, 3.0, 1.0], [17.0, 3.0, 1.0], [0.0, 17.0, 1.0]],
            [[0.0, 17.0, 1.0], [17.0, 3.0, 1.0], [17.0, 17.0, 1.0]],
        ]
    )


def test_reject_wrong_direction_even_at_same_origin():
    base = np.array([44957.650560, -88930.098972, 995.059452])
    path = np.zeros((3, 8))
    path[:, 7] = lake.GUIDE + np.array([-2, 0, 2])
    path[:, 1:3] = np.outer([-2, 0, 2], [0.99950933, 0.03132265])
    _, axes = lake.frame(path, base)
    assert np.linalg.det(axes) == pytest.approx(1)
    path[:, 1:3] *= -1
    with pytest.raises(ValueError, match="direction"):
        lake.frame(path, base)


def test_seam_shared_support_is_unambiguous_unless_levels_disagree():
    terrain = plane()
    assert lake.sample(terrain, np.array([[8.5, 10.0]])).item() == pytest.approx(1)
    terrain[0, :, 2] += 0.05
    with pytest.raises(ValueError, match="Ambiguous"):
        lake.sample(terrain, np.array([[8.5, 10.0]]))
    with pytest.raises(ValueError, match="coverage gap"):
        lake.sample(terrain, np.array([[30.0, 10.0]]))


def test_fit_rejects_shifted_collision_or_unrepresentative_ground_points():
    terrain = plane()
    cloud = np.column_stack([np.repeat(lake.CENTRES, 25, axis=0), np.ones(75)])
    sizes = lake.footprints()
    result = lake.fit(terrain, terrain, cloud, sizes)
    assert len(result) == 3
    assert max(k["peak_plane_error_m"] for k in result) < 1e-10
    for physical, points in [
        (terrain + [0, 0, 0.03], cloud),
        (terrain, cloud + [0, 0, 0.05]),
    ]:
        with pytest.raises(ValueError, match="Uneven"):
            lake.fit(terrain, physical, points, sizes)


def test_surface_choice_requires_continuity_and_preserves_paint():
    triangles = np.array(
        [
            [[1.0, 3.0, 1.0], [21.0, 3.0, 1.0], [1.0, 15.0, 1.0]],
            [[1.0, 15.0, 1.0], [21.0, 3.0, 1.0], [21.0, 15.0, 1.0]],
        ]
    )
    sites = lake.footprints()
    ids, bound = lake.paving(triangles, sites, [plane() - [0, 20, 0]])
    assert ids.tolist() == [0, 1] and bound.area == 240.0
    with pytest.raises(ValueError, match="overlaps"):
        lake.paving(triangles, sites, [plane()])
    for bad in [triangles[:-1], np.vstack([triangles, triangles[:1]])]:
        with pytest.raises(ValueError, match="Discontinuous"):
            lake.paving(bad, sites, [])


def test_staff_can_neither_overlap_car_nor_step_into_road_margin():
    fleet = lake.footprints()
    scene = {k: plane() - [0, 16, 0] for k in ("road", "paint", "touge_delineator")}
    assert lake.setbacks(fleet, scene)["paint"][0] > 3.9
    with pytest.raises(ValueError, match="separation"):
        lake.setbacks([fleet[0], fleet[0], fleet[-1]], scene)
    with pytest.raises(ValueError, match="Obstacle"):
        lake.setbacks(fleet, {**scene, "rail": plane()})


def test_lookahead_rays_reject_even_a_short_obstruction():
    path = np.zeros((2, 8))
    path[:, 7] = [10880, 11040]
    path[:, 1] = [-80, 80]
    args = path, np.zeros(3), np.zeros(3), np.eye(2)
    assert lake.driver_checks(*args, lake.footprints())["segments"] == 2538
    with pytest.raises(ValueError, match="Blocked"):
        lake.driver_checks(*args, [sh.box(10.0, -0.01, 10.1, 0.01)])


def test_event_bounds_must_still_use_registered_crew_pivots():
    rows = [
        {
            "window": "layby",
            "reference": "security_car" if i == 0 else "staff",
            "person": i > 0,
            "pivot_m": c.tolist(),
            "size_m": list(size),
            "footprint": sh.get_coordinates(poly).tolist(),
            "ok": True,
            "timed_m": 10711,
        }
        for i, (c, size, poly) in enumerate(
            zip(lake.CENTRES, lake.SIZES, lake.footprints(), strict=True)
        )
    ]
    sites, times = lake.event_sites({"placements": rows}, np.asarray)
    assert sites[0].area == pytest.approx(13.2) and len(times) == 3
    rows[1]["pivot_m"][1] *= -1
    with pytest.raises(ValueError, match="Displaced"):
        lake.event_sites({"placements": rows}, np.asarray)
