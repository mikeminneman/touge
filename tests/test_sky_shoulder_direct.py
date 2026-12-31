"""Class-2 shoulder extension. Preserve failed evidence, ownership and controls."""

import numpy as np
import pytest
from scipy.spatial import cKDTree

from integrations import sky_shoulder_direct as direct
from integrations import sky_shoulder_las as las


def row():
    return np.array([0.2, 32, 4, 12, 0.01, 0.02, 0.015, 0.06, 8, 1])


@pytest.mark.parametrize(
    "column,value",
    [
        (0, 0.42),
        (1, 8),
        (2, 2),
        (3, 0.03),
        (4, np.nan),
        (6, -0.16),
        (6, 0.16),
        (7, 0.1),
        (8, 15),
        (9, 0),
    ],
)
def test_direct_rejects_weak_support(column, value):
    q = row()
    assert direct.supported(q[None])[0]
    q[column] = value
    assert not direct.supported(q[None])[0]


def test_both_sheet_neighbours_and_ground_height():
    xy = np.array([[399.97, 115.55]])
    assert las.window(xy, [0, 0])[399, 115]
    assert las.window(xy, [400, 0])[0, 115]
    assert not las.window(xy, [800, 0]).any()
    x, y = np.mgrid[-0.31:0.32:0.1, -0.35:0.36:0.1].reshape(2, -1)
    points = np.c_[x, y, 0.1 * x - 0.2 * y + 6.03] + [400, 115.5, 0]
    target = np.array([[400, 115.5, 6.0]])
    n = np.array([[-0.1, 0.2, 1]])
    q = direct.fit(cKDTree(points[:, :2]), points, target, n / np.linalg.norm(n))
    assert np.allclose(q[0, 4:7], [0.1, -0.2, 0.03])
    assert q[0, 8] < 0.001
    assert direct.supported(np.c_[q, 1])[0]


def test_gradient_reversal_is_not_the_same_bank():
    x, y = np.mgrid[-0.31:0.32:0.1, -0.35:0.36:0.1].reshape(2, -1)
    points = np.c_[x, y, x * 0.45]
    wrong = np.array([[0.45, 0, 1.0]])
    q = direct.fit(
        cKDTree(points[:, :2]), points, np.zeros((1, 3)), wrong / np.linalg.norm(wrong)
    )
    assert q[0, 8] > 45
    assert not direct.supported(np.c_[q, 1])[0]


def test_missing_halo_containment():
    nodes = np.array([[1, 3, 9], [1.1, 3.1, 10]])
    assert direct.halo(nodes, nodes).all()
    assert not direct.halo(nodes, nodes + [1, 2, 0]).any()


def test_reopened_corner_requires_centroid_and_persistent_civil_hold():
    obs = np.zeros(
        3, [("ok", bool), ("rms", float), ("ground", int), ("u", float), ("v", float)]
    )
    obs["ok"][1:] = True
    obs["ground"][1:] = 15
    d = {
        "survey": obs,
        "faces": np.array([[0, 1, 2]]),
        "xyz": np.eye(3),
        "protected": np.array([False]),
        "reserve": np.array([False]),
        "held": np.array([False] * 3),
        "dirt": np.array([False] * 3),
        "dz": np.zeros(3),
        "rgb": np.full((3, 3), 100),
        "timed": np.full(3, 500),
    }
    q = np.tile(row(), (4, 1))
    trial = direct.candidate(d, q)
    assert trial["survey"]["ok"].all() and not obs["ok"][0]
    assert trial["dz"][0] == -0.015 and d["dz"][0] == 0
    assert not trial["protected"][0]
    q[-1, 8] = 20
    assert direct.candidate(d, q)["protected"][0]
    d["protected"][0] = True
    q[-1, 8] = 8
    assert direct.candidate(d, q)["protected"][0]
    with pytest.raises(ValueError, match="sample order"):
        direct.candidate(d, q[:3])
