import json
from collections import defaultdict

import numpy as np
import pytest

from integrations import toll_architecture as model
from integrations import toll_checks as checks
from integrations import toll_models as tm
from integrations.route_signs import rect
from integrations.toll_geometry import Station
from touge.project import sha


def station(name):
    survey = json.loads(tm.REGISTER.read_bytes())["gates"][name]
    return Station(survey, defaultdict(lambda: rect(0, 0, 1, 1)))


def test_checked_dimensions_match_absolute_laser_datum():
    assert sha(tm.REGISTER) == tm.PIN
    for key, z, top in [
        ("hakone", 958.47048, 967.26467),
        ("minami", 907.96976, 913.32409),
    ]:
        g = station(key)
        assert g.base[2] == pytest.approx(z, abs=1e-4)
        assert g.top(0, 0) + g.base[2] == pytest.approx(top, abs=1e-4)
        for side in (-1, 1):
            for y in g.y:
                p = g.point(side, y)
                np.testing.assert_allclose(
                    (p @ g.basis + g.base - g.base) @ g.basis.T, p, atol=1e-9
                )


def test_mirrored_and_nonmonotone_registration_fail():
    for problem in ("mirror", "seam"):
        data = json.loads(tm.REGISTER.read_bytes())["gates"]["hakone"]
        if problem == "mirror":
            data["left_EN"] = [-v for v in data["left_EN"]]
        else:
            data["roof"]["profile_yz_m"][3][0] = data["roof"]["profile_yz_m"][2][0]
        with pytest.raises(ValueError, match="survey frame"):
            Station(data, {})


@pytest.mark.parametrize("name", ["hakone", "minami"])
def test_all_groups_have_sound_normals_and_feet(name):
    g = station(name)
    model.layout(g, name)
    parts = {}
    for key, v, f in g.meshes(g.base):
        np.testing.assert_allclose(np.linalg.norm(v[:, 3:6], axis=1), 1, atol=2e-6)
        parts[key] = v[f, :3].astype(float)
        e = parts[key][:, 1:] - parts[key][:, :1]
        assert np.linalg.norm(np.cross(e[:, 0], e[:, 1]), axis=1).min() > 1e-8
    assert set(parts) == {"roof", "frame", "booth", "island", "fittings"}
    plane = np.array(
        [
            [[-20.0, -20.0, 0.0], [20.0, -20.0, 0.0], [0.0, 20.0, 0.0]],
            [[-20.0, -20.0, 0.0], [-20.0, 20.0, 0.0], [20.0, 20.0, 0.0]],
            [[-20.0, -20.0, 0.0], [20.0, -20.0, 0.0], [20.0, 20.0, 0.0]],
        ]
    )
    surfaces = {"ground": plane}
    assert len(checks.bearing(g, name, surfaces, parts["frame"])) == (
        6 if name == "hakone" else 4
    )
    with pytest.raises(ValueError, match="displaced toll foot"):
        checks.bearing(g, name, surfaces, parts["frame"] + [0, 0, 0.045])
    with pytest.raises(ValueError, match="bearing surface"):
        checks.bearing(g, name, {"ground": plane - [0, 0, 0.81]}, parts["frame"])


def test_vertical_clearance_at_intersection_inside_both_edges():
    road = np.array([[[0.0, 0.0, 0.0], [3.0, 0.0, 0.3], [0.0, 3.0, 0.0]]])
    roof = np.array([[[1.0, -2.0, 4.9], [1.0, 5.0, 4.9], [2.0, -2.0, 4.9]]])
    # At y=0 the far edge of the clipped roof reaches x=12/7.
    assert checks.gap(roof, road) == pytest.approx(4.9 - 0.1 * 12 / 7)
    with pytest.raises(ValueError, match="missed"):
        checks.gap(roof + [0, 8, 0], road)
    # A vertical plate in the lane has zero plan area and still counts.
    edge = np.array([[[0.5, 0.5, 1.0], [0.5, 0.5, 2.0], [0.5, 0.75, 2.0]]])
    assert checks.gap(edge, road) == pytest.approx(0.95)
    with pytest.raises(ValueError, match="protected lane"):
        checks.setback(edge, road)
    assert checks.setback(edge - [1, 0, 0], road) == pytest.approx(0.5)


def test_selection_retains_remote_gates_and_protects_markers():
    g = station("minami")
    m = np.array([[[0.0, 0.0, 1], [0.0, 1.0, 1], [0.0, 0.0, 1.2]]] * 80)
    tri = np.concatenate([m, m + [7, 0, 0], m + [600, 0, 0]]) @ g.basis + g.base
    chosen = tm.selection("minami", "hazard", tri, g)
    assert tm.cuts(chosen) == [[0, 80]]
    with pytest.raises(ValueError, match="splits"):
        tri[0, 1] += 8 * g.basis[0]
        tm.selection("minami", "hazard", tri, g)
    with pytest.raises(ValueError, match="Changed"):
        tm.selection("minami", "hazard", tri[1:], g)


def test_footprint_round_trip_preserves_small_rings():
    import shapely as sh

    a, b = 43157.7888, -82569.8979
    group = sh.box(a - 1, b - 1, a + 1, b + 1) - sh.box(
        a, b, a + 0.000025, b + 0.000025
    )
    assert not sh.is_valid(sh.from_wkt(sh.to_wkt(group, rounding_precision=4)))
    restored = sh.from_wkt(tm.footprint_wkt(group))
    assert sh.is_valid(restored) and len(restored.interiors) == 1
    assert restored.area == pytest.approx(group.area, abs=1e-9)
    with pytest.raises(ValueError, match="Invalid model footprint"):
        tm.footprint_wkt(sh.Polygon())
