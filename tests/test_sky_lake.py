"""CPU mirror of the optional Ashi response. The tests use no private packets."""

import re
from pathlib import Path

import numpy as np

from integrations import sky_distance as s


def caps():
    """Use the six survey-relative groups of the shader, including the small spit."""
    text = (Path(__file__).parents[1] / "site/sky-lake.mjs").read_text("utf-8")
    groups = re.findall(r"ashiMargin\(pt.xy,bearing,slope,(.*?)\);", text, re.DOTALL)
    arrays = []
    for group in groups:
        values = re.findall(r"vec3\(([^)]*)\)", group)
        arrays.append(np.asarray([row.split(",") for row in values], float).T)
    return np.vstack(arrays)


def margins(pt, ray, groups):
    horizontal = np.maximum(0.001, np.linalg.norm(ray[:, :2], axis=1))
    bearing = ray[:, :2] / horizontal[:, None]
    slope = np.clip(-ray[:, 2], 0, 1) / horizontal
    scores = []
    for east, north, height, radius in groups:
        offset = [east, north] - pt[:, :2]
        k = height / (radius * radius)
        along = (offset * bearing).sum(axis=1)
        t = np.maximum(0, along - 0.5 * slope / k)
        above = height - k * ((offset**2).sum(axis=1) - t**2)
        scores.append(above / (t + 780.0))
    return np.stack(scores, axis=1)


def lake(base, pt, eye, d, axis=s.SUN):
    v = (pt - eye) / np.maximum(0.12, d[:, None])
    mu = np.clip(-v[:, 2], 0, 1)
    margin = margins(pt, v, caps()).max(axis=1)
    wind = np.array([[0.8, -0.6], [0.6, 0.8]])
    q, direction = pt[:, :2] @ wind, v[:, :2] @ wind
    gust = s.noise(q / [365, 225]) - 0.5
    q[:, 1] += 18 * gust
    stretch = 0.00158 * d / np.maximum(0.02, mu)

    def band(scale):
        footprint = np.linalg.norm(direction / scale, axis=1) * stretch
        return (s.noise(q / scale) - 0.5) * (1 - s.smooth(0.40, 1.3, footprint))

    rough = 0.35 * band([108, 23]) + 0.44 * band([34, 11]) + 0.56 * band([11, 26])
    sky = 1 - s.smooth(-0.056, 0.056, margin - 0.011 * gust - 0.030 * rough)
    shore = s.mix(
        [0.116, 0.178, 0.246],
        [0.25, 0.35, 0.437],
        s.smooth(0.022, 0.19, mu + 0.024 * gust),
    )
    cloud = s.mix(
        [0.47, 0.60, 0.72], [0.665, 0.747, 0.802], s.smooth(-0.35, 0.35, gust)
    )
    fresnel = 0.02 + 0.98 * (1 - mu) ** 5
    lit = s.mix(base, s.mix(shore, cloud, 0.37 * sky), 0.21 + 0.32 * fresnel)
    glint = np.maximum(0, np.column_stack((v[:, :2], mu)) @ axis) ** 12
    lit += (0.034 * gust + 0.080 * rough)[:, None] * [0.85, 1.0, 1.02]
    lit += (glint * (0.084 + 0.045 * rough))[:, None] * [1.0, 0.89, 0.72]
    return np.clip(lit, 0, 1)


def test_maximum_along_forward_ray_matches_independent_dense_trace():
    groups = caps()
    assert groups.shape == (6, 4)
    assert (groups[:, 2:] > 0).all()
    # A crest behind the water point must not block a ray leaving it.
    pt = np.tile([3580.0, -6750.0, -184.93], (4, 1))
    ray = np.array([[3, 1, -0.4], [1, 3, -0.3], [-1, -1, -1], [0, -1, -0.5]])
    ray /= np.linalg.norm(ray, axis=1, keepdims=True)
    t = np.arange(0, 6500.01, 0.1)
    predicted = margins(pt, ray, groups)
    assert (predicted[2] < 0).all()
    for i, (east, north, height, radius) in enumerate(groups):
        for j, v in enumerate(ray):
            p = v / np.linalg.norm(v[:2])
            x = pt[j, 0] + t * p[0] - east
            y = pt[j, 1] + t * p[1] - north
            margin = height * (1 - (x * x + y * y) / radius**2) + t * p[2]
            k = margin.argmax()
            np.testing.assert_allclose(
                predicted[j, i], margin[k] / (780 + t[k]), rtol=1e-4
            )


def test_fixed_water_positions_remain_continuous_and_respond_to_sunlight():
    x, y = np.mgrid[3100:5140:16, -7380:-5210:18]
    pt = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, -184.93)))
    now = np.array([2345, -7220, 24.0])
    base = np.tile([0.15, 0.22, 0.31], (len(pt), 1))

    def view(eye, axis=s.SUN):
        return lake(base, pt, eye, np.linalg.norm(pt - eye, axis=1), axis)

    original = view(now)
    np.testing.assert_array_equal(original, view(now))
    assert (original[:, 2] > original[:, 1]).all()
    assert 0 < original.min() < original.max() < 1
    for delta in [[0.556, 0, 0], [0, -0.556, 0]]:
        assert np.abs(view(now + delta) - original).max() * 255 < 0.12
    low = view(now, [0.96, 0, 0.28])
    assert np.max(low - original) > 0.05


def test_crest_response_separates_bearings_at_equal_range_and_elevation():
    pt = np.tile([3550.0, -6500.0, -184.93], (2, 1))
    ray = np.array([[0.3, 0.95, -0.17], [0.95, 0.3, -0.17]])
    ray /= np.linalg.norm(ray, axis=1, keepdims=True)
    margin = margins(pt, ray, caps()).max(axis=1)
    assert margin[0] > 0 > margin[1]
