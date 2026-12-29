"""The forest study can change colour and UVs only on an identical control."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def control(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations.leaf_study import _replace

    origin = [41500.0, -83250.0, 800.0]
    mesh = np.array(
        [
            [1, 0, 1, 0, 0, 1, 0.1, 0.2],
            [2, 0, 1, 0, 0, 1, 0.9, 0.2],
            [1, 2, 1, 0, 0, 1, 0.1, 0.9],
        ],
        dtype="<f4",
    )
    indices = np.arange(3, dtype="<u4")
    old_uv = mesh[:, 6:].copy()
    points = mesh[:, :3] + origin
    return _replace, (
        mesh,
        indices,
        origin,
        points,
        indices.reshape(1, 3).copy(),
        old_uv,
        old_uv * 0.5 + 0.25,
    )


def test_leaf_study_keeps_geometry_and_control(control):
    replace, args = control
    previous = args[0].copy()
    candidate = replace(*args)
    np.testing.assert_array_equal(args[0], previous)
    np.testing.assert_array_equal(candidate[:, :6], previous[:, :6])
    np.testing.assert_array_equal(candidate[:, 6:], args[-1])
    assert candidate.dtype == previous.dtype


@pytest.mark.parametrize(
    "field,index,delta",
    [
        (3, (1, 0), 0.0002),
        (3, (1, 2), -0.0002),
        (4, (0, 0), 1),
        (5, (0, 1), 0.00001),
        (6, (2, 0), -0.4),
        (6, (1, 0), 0.4),
        (6, (1, 1), np.nan),
    ],
)
def test_leaf_study_rejects_bad_register(control, field, index, delta):
    replace, args = control
    args[field][index] += delta
    with pytest.raises(ValueError, match="mismatch"):
        replace(*args)
