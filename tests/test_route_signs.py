import numpy as np
import pytest

from integrations import route_signs as signs


def canopy():
    return np.array(
        [
            [x, y, z + 0.42 * top]
            for x in (-7.5, 7.5)
            for y, z in ((-8.5, 6.4), (0, 8.8), (8.5, 6.4))
            for top in (0, 1)
        ]
    )


def test_both_approaches_read_in_the_drivers_direction_and_ignore_roundoff():
    roof = canopy()
    roof = np.vstack([roof, roof[1] + [0, 0, 0.000031]])
    t = np.array([1.0, 0.0, 0.0])
    for side, top in zip((-1, 1), signs.roof(roof, np.zeros(3), t, True), strict=True):
        assert np.allclose(top[:, 1] * side, [-8.5, 0, 8.5])
        assert np.allclose(top[:, 0], 7.5 * side)
        assert np.allclose(top[:, 2], [6.82, 9.22, 6.82])


@pytest.mark.parametrize("case", ["incomplete", "shifted", "broken", "split"])
def test_unsafe_roof_is_rejected(case):
    roof = canopy()
    if case == "incomplete":
        roof = roof[:-1]
    if case == "shifted":
        roof[:, 0] += 0.35
    if case == "broken":
        roof[0, 2] += 0.05
    if case == "split":
        roof = np.vstack([roof, roof[1] + [0, 0, 0.015]])
    with pytest.raises(ValueError):
        signs.roof(roof, np.zeros(3), np.array([1.0, 0.0, 0.0]), True)


def test_parking_registration_and_silhouette():
    footprint = np.array(
        [
            [43096.43, -82480.48, 955.86],
            [43096.78, -82480.11, 955.86],
            [43097.22, -82479.77, 956.24],
            [43097.04, -82479.82, 956.06],
            [43096.39, -82480.44, 956.27],
            [43096.71, -82480.1, 956.23],
        ]
    )
    along = np.array([0.614, -0.789, 0.0])
    center, right = signs.parking_fit(footprint, along)
    assert np.cross(right, signs.Z) @ along > 0.99
    assert np.allclose(center, [43096.805, -82480.125, 956.065])
    for bad in [footprint[:-1], footprint + [0.1, 0, 0], footprint[:, [1, 0, 2]]]:
        with pytest.raises(ValueError):
            signs.parking_fit(bad, along)
    with pytest.raises(ValueError):
        signs.parking_fit(footprint, right)


def test_low_panels_must_clear_the_road_and_their_posts_must_reach_ground():
    mesh = (
        np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]]),
        np.array([[0, 1, 2]]),
    )
    assert signs.terrain_at(mesh, [np.array([0.4, 0.4, -0.18])]) == [0.0]
    for foot in ([0.4, 0.4, 0.06], [0.4, 0.4, -1.0], [1.6, 1.6, -0.2]):
        with pytest.raises(ValueError):
            signs.terrain_at(mesh, [np.array(foot)])
    quads = []
    signs.slab(
        quads,
        np.array([0.7, 0.3, 1.0]),
        np.array([0.45, 0, 0]),
        signs.Z,
        0.035,
        signs.METAL,
    )
    with pytest.raises(ValueError):
        signs.check_road(quads, mesh)
    assert signs.check_road([(q + [3, 0, 0], uv) for q, uv in quads], mesh) > 1
    # Asphalt alone misses a panel crossing a separately modelled white edge.
    paint = (mesh[0] + [3, 0, 0], mesh[1])
    with pytest.raises(ValueError, match="reaches pavement"):
        signs.check_road([(q + [3, 0, 0], uv) for q, uv in quads], mesh, paint)


def test_winding_and_uv_are_outward_with_metal_on_reverse():
    q = []
    n = signs.slab(
        q, np.zeros(3), np.array([1.0, 0.0, 0.0]), signs.Z, 0.04, signs.SHADE
    )
    points, f = signs.pack({"test": q}, np.zeros(3))
    assert len(f) == 36
    assert np.allclose(points[:4, 3:6], n)
    assert np.allclose(points[4:8, 3:6], -n)
    assert np.allclose(points[:4, 6:], signs.SHADE)
    assert np.allclose(points[4:8, 6:], signs.METAL)
    q[0] = (q[0][0], q[0][1] + 1.0)
    with pytest.raises(ValueError):
        signs.pack({"test": q}, np.zeros(3))
