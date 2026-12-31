"""Independent negative tests for registered lawn windows and view checks."""

import numpy as np
import pytest
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_limits_lawn as lawn
from integrations import growth_limits_lawn_sites as src


def test_actual_ground_slope_and_nonflat_returns_required():
    # Sloping ground with multi-sector growth, plus a separate flat roof.
    rng = np.random.default_rng(1123)
    xy = rng.uniform(-0.51, 0.51, size=(128, 2))
    z = 30 + xy[:, 0] * 0.35 - xy[:, 1] * 0.24
    soil = np.c_[xy, z]
    high = np.c_[xy, z + rng.uniform(0.28, 1.81, len(z))]
    labels = np.repeat([2, 1], len(z))
    probe = np.array([[0.0, 0.0]])

    def valid(ground, signal, height=30):
        ok, _ = src.measure(probe, np.array([height]), np.r_[ground, signal], labels)
        return ok[0]

    assert valid(soil, high)
    assert not valid(soil, high, 30.245)
    assert not valid(soil, soil + [0, 0, 1.6])
    assert not valid(soil, high + [0.85, 0, 0])
    assert not valid(soil * [1, 0, 1], high)


def test_split_plane_ray_filter_keeps_exact_touches_and_reversals():
    rng = np.random.default_rng(498)
    rays = rng.uniform(-15, 15, (410, 2, 3))
    rays[:60, 1, 0] = rays[:60, 0, 0]
    rays[-1] = [[8.3, 8.0, 5.7], [8.3, 8.0, 5.7]]
    centres = rng.uniform(-11, 11, (180, 3))
    bounds = np.c_[centres, centres[:, 2] + 0.1, rng.uniform(0.1, 0.82, len(centres))]
    bounds[-1] = [7.9, 8.0, 5.5, 5.7, 0.15]
    expected = lawn.tuft.sight(rays, bounds)
    assert expected[-1]
    assert np.array_equal(lawn.intersections(rays, bounds), expected)
    assert np.array_equal(lawn.intersections(rays[:, ::-1], bounds), expected)


def test_lattice_is_stable_covers_holes_and_has_no_zero_gap():
    poly = sh.box(-15, -14, 5, 6) - sh.box(-10, -9, -4, -1)
    xy = src.lattice(poly, 0.32, 452)
    assert (src.lattice(poly, 0.32, 452) == xy).all()
    assert len(xy) > 2400 and sh.contains_xy(poly, *xy.T).all()
    assert cKDTree(xy).query(xy, k=2)[0][:, 1].min() > 0.15


def test_tilt_preserves_contour_and_stage_axis_order():
    d = {
        "xy": np.array([[8.5, -3.0]]),
        "terrain": np.array([[3.5, 0.8, -0.17, 1]]),
        "cap": np.array([1.0]),
    }

    def query(xy, full=False):
        if full:
            return d["terrain"]
        return 3.5 + (xy - d["xy"]) @ np.array([0.8, -0.17])

    roots = np.array([[-0.21, 0, -0.058], [0.21, 0, -0.058]])
    vertices = np.r_[roots, [[0.22, 0.2, 0.161], [-0.34, -0.32, 0.097]]]
    rows = lawn.fit(query, d, vertices, roots)
    (item,) = lawn.records(rows, d)
    assert item[9] > item[11] > 0
    _, _, frames, box, err = lawn.tuft.audit.field(
        [item], set(), {lawn.tuft.MODEL: vertices}
    )
    assert (err <= 0).all()
    assert box[0, 3] - frames[0, 2] <= 0.18
    assert frames[0, :2] == pytest.approx(d["xy"][0])


def test_refuse_to_overwrite_either_preview(tmp_path):
    for tag in ("lawn", "lawn-nagao"):
        folder = tmp_path / tag
        folder.mkdir()
        prior = folder / (tag + ".jsonl")
        prior.write_bytes(b"saved")
        with pytest.raises(ValueError, match="Refusing to replace"):
            lawn.generate(folder)
        assert prior.read_bytes() == b"saved"
