"""Exercise material-only drainage on a synthetic sloping terrain."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import drainage_lining as lining
finally:
    sys.path.pop(0)


def review():
    return {
        "evidence": "trough_only",
        "bins": 3,
        "tested_bins": 3,
        "confirmed_bins": 3,
        "mixed_bins": 0,
        "fit_dip_m": 0.07,
        "held_dip_m": 0.09,
        "half_depth_width_m": 0.34,
        "half_depth_inner_m": -0.12,
        "lip_clearance_m": 0.14,
        "stripe_overhang_samples": 0,
        "stripe_beyond_trough_samples": 0,
    }


@pytest.mark.parametrize(
    "key,value",
    [
        ("tested_bins", 2),
        ("confirmed_bins", 2),
        ("mixed_bins", 1),
        ("held_dip_m", 0.039),
        ("half_depth_width_m", None),
        ("half_depth_inner_m", -0.35),
        ("lip_clearance_m", 0.02),
        ("stripe_overhang_samples", 1),
        ("stripe_beyond_trough_samples", 1),
    ],
)
def test_only_repeated_complete_profiles_clear_of_paint(key, value):
    assert lining.eligible(review())
    assert not lining.eligible({**review(), key: value})


def test_local_lip_encroachment_or_a_missing_station_breaks_the_whole_band():
    frame = {
        "xy": np.array([[100, 202], [100.5, 202], [101, 202]]),
        "out": np.array([[0, 1]] * 3),
        "s": np.array([1.0, 1.5, 2.0]),
        "edge": np.full(3, -0.25),
        "distance": np.full(3, 3.25),
        "stripe": np.full(3, -0.45),
    }
    origin = np.array([100, 200])
    shape = lining.footprint(review(), frame, origin)
    np.testing.assert_allclose(shape.bounds, [0, -2.20, 1, -1.90])
    frame["edge"][1] = -0.10
    assert lining.footprint(review(), frame, origin) is None
    frame["edge"][1] = -0.25
    frame["s"][-1] = 2.5
    assert lining.footprint(review(), frame, origin) is None


def terrain():
    points = np.array(
        [[x, 900 + 0.06 * x - 0.02 * z, z] for x in range(6) for z in range(4)],
        dtype="<f4",
    )
    faces = np.array(
        [
            face
            for x in range(5)
            for z in range(3)
            for i in [x * 4 + z]
            for face in [[i, i + 1, i + 5], [i, i + 5, i + 4]]
        ],
        dtype="<u4",
    )
    return points, faces


def test_subdivision_keeps_existing_ground_planes_and_never_overlays_grass():
    p, f = terrain()
    shape = sh.Polygon([[0.12, 1.4], [4.75, 1.91], [4.75, 2.2], [0.12, 1.69]])
    q, g, ids, info = lining.partition(p, f, [shape], [0])
    np.testing.assert_array_equal(q[: len(p)], p)
    np.testing.assert_array_equal(g[0], f[0])
    assert info["max_plane_error_m"] < 0.0001
    assert info["added_triangles"] == 2 * info["added_vertices"] > 0
    assert info["area_m2"] == pytest.approx(shape.area, abs=1e-5)
    np.testing.assert_allclose(
        q[:, 1], 900 + 0.06 * q[:, 0] - 0.02 * q[:, 2], rtol=0, atol=0.00015
    )
    # Pair both directions of every interior edge including the material seam.
    a, b = g.ravel(), np.roll(g, -1, axis=1).ravel()
    interior = ~np.any(
        (q[a][:, [0, 2]] == q[b][:, [0, 2]])
        & ((q[a][:, [0, 2]] == 0) | (q[a][:, [0, 2]] == [5, 3])),
        axis=1,
    )
    forward = set(zip(a[interior], b[interior], strict=True))
    assert len(forward) == int(interior.sum())
    assert forward == {(v, u) for u, v in forward}
    polygons = sh.polygons(q[g][:, :, [0, 2]])
    chosen = sh.coverage_union_all(polygons[ids])
    grass = sh.coverage_union_all(np.delete(polygons, ids))
    assert chosen.intersection(grass).area == 0
    assert chosen.area + grass.area == pytest.approx(15)
    repeated = lining.partition(p, f, [shape], [0])
    np.testing.assert_array_equal(repeated[0], q)
    np.testing.assert_array_equal(repeated[1], g)
    assert repeated[2] == ids


def test_unregistered_holes_and_apron_conflicts_cannot_be_painted():
    p, f = terrain()
    with pytest.raises(ValueError, match="leaves compact terrain"):
        lining.partition(p, f, [sh.box(-0.1, 1, 2, 1.3)])
    shape = sh.box(0.25, 1.2, 2.8, 1.5)
    with pytest.raises(ValueError, match="apron"):
        lining.partition(p, f, [shape], range(len(f)))
    with pytest.raises(ValueError, match="Overlapping"):
        lining.partition(p, f, [shape, shape])


def test_visual_proposal_has_one_repeatable_neutral_material():
    rgb = lining.texture()
    assert rgb.dtype == np.uint8 and rgb.shape == (128, 128, 3)
    np.testing.assert_array_equal(rgb, lining.texture())
    assert np.ptp(rgb.mean((0, 1))) < 12
