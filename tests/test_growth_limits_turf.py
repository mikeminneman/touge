"""Use synthetic slopes and rays, independent of the private survey."""

import numpy as np
import pytest

from integrations import growth_limits_turf as tg


def test_finite_sloped_vertical_and_parallel_segments():
    rays = np.array(
        [[[2, 0, 0], [6, 0, 2]], [[-1, 1, 3], [-1, 1, 9]], [[2, 4, 7], [6, 4, 7]]],
        float,
    )
    bounds = np.array(
        [
            [4, 0, 0.91, 1.02, 0.1],
            [1, 0, -0.5, 0, 0.1],
            [7, 0, 1.8, 2.2, 0.1],
            [4, 0, 1.8, 2.1, 0.1],
            [-1, 1, 8, 8.1, 0.1],
            [-1, 1, 2, 2.1, 0.1],
            [4, 4.35, 6.75, 6.8, 0.10],
            [4, 4.351, 6.8, 7, 0.1],
        ]
    )
    assert tg.sight(rays, bounds).tolist() == [
        True,
        False,
        False,
        False,
        True,
        False,
        True,
        False,
    ]
    assert np.array_equal(tg.sight(rays, bounds), tg.sight(rays[:, ::-1], bounds))


def test_low_survey_return_support_is_insufficient_in_managed_lot():
    data = {
        "terrain": np.array(
            [[0, 0, 0, 1], [0, 0, 0, 2], [0, 0, 0, 4], [0, 0, 0, 1], [0, 0, 0, 1]]
        ),
        "obs": np.array([[4, 2, 0], [4, 0, 3], [9, 3, 0], [9, 3, 4], [9, 0, 0]]),
        "residual": np.array([0, 0, 0, np.nan, 0]),
        "habitat": ["unknown", "managed", "bamboo", "scrub", "scrub"],
    }
    assert tg.verified(data).tolist() == [False, True, False, False, True]


def test_packed_row_is_tangent_to_terrain_and_full_lod_height_fits():
    def query(xy, full=False):
        z = 0.20 * xy[:, 0] - 0.09 * xy[:, 1]
        if full:
            return np.column_stack((z, np.tile([0.2, -0.09, 1], (len(xy), 1))))
        return z

    xy = np.array([[40.0, -22.0]])
    data = {
        "xy": xy,
        "terrain": query(xy, True),
        "guide": np.array([715]),
        "timed": np.array([465]),
        "left": np.array([True]),
        "source": np.array([25]),
        "hard": np.array([1.0]),
        "former": np.array([0.0]),
    }
    roots = np.array([[-0.19, 0, -0.058], [0.19, 0, -0.058]])
    # Last coordinate models a distant LOD extending above the first.
    vertices = np.vstack([roots, [0, 0.12, 0.1], [0, -0.44, 0.189]])
    rows = tg.fit(query, data, np.array([0]), vertices, roots)
    records = tg.pack(data, rows)
    assert len(records) == 1 and len(records[0]) == 16
    assert records[0][-2:] == ["grass", "mow"]
    assert records[0][1] == "touge_mat_skirt"
    assert records[0][0].startswith("turf-")
    _, _, frames, boxes, excess = tg.audit.field(records, set(), {tg.MODEL: vertices})
    assert frames[0, :2] == pytest.approx(xy[0])
    assert np.all(excess <= 0)
    assert boxes[0, 3] - frames[0, 2] <= 0.18
    depth = tg.contacts(
        query, xy, frames[:, 2] - tg.ORIGIN_Z, frames[:, 3:].reshape(-1, 3, 3), roots
    )
    assert depth.min() >= 0.006 and depth.max() <= 0.10
    data["terrain"][0, 0] += 0.001
    with pytest.raises(ValueError, match="Changed turf surface"):
        tg.fit(query, data, np.array([0]), vertices, roots)


def test_turf_output_is_append_protected(tmp_path):
    dest = tmp_path / "turf.jsonl"
    dest.write_bytes(b"earlier")
    with pytest.raises(ValueError, match="Refusing to replace"):
        tg.generate(tmp_path)
    assert dest.read_bytes() == b"earlier"
