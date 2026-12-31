"""Synthetic visibility and exact parent registration. No local preview required."""

from copy import deepcopy

import numpy as np
import pytest

from integrations import sky_horizon as h


def example():
    vertices = np.zeros(3, dtype=h.trace.view.VERTEX)
    vertices["slot"] = 1
    vertices["xyz"] = [[0, 0, 0], [0, 1, 1], [1, 1, 1]]
    payload = vertices.tobytes() + np.array([0, 1, 2], "<u4").tobytes()
    box = [0, 0, 0, 1, 1, 1]
    row = {"id": "a", "file": "tile", "box": box, "parts": [[1, 3, 3, *box]]}
    return row, payload


def test_exact_spans_and_failures():
    row, raw = example()
    info, xyz, tri, original = next(h.parts(row, raw))
    assert info[:3] == [1, 3, 3] and bytes(original) == raw
    assert np.array_equal(xyz[tri[0, 1]], [0, 1, 1])
    for bad in (raw[:-1], raw + b"x", raw[:-4] + b"\xff" * 4):
        with pytest.raises(ValueError):
            list(h.parts(row, bad))
    row["parts"][0][0] = 5
    with pytest.raises(ValueError):
        list(h.parts(row, raw))


def test_unregistered_or_repeated_indices_fail():
    row, _ = example()
    doc = {"tiles": [h.index_row(row)], "adjacent": [[], [0]]}
    h.verify(doc, [row])
    for invalid in [[[1]], [[0, 0]], [[-1]], [[]]]:
        with pytest.raises(ValueError):
            h.verify({**doc, "adjacent": invalid}, [row])
    for key in ("size", "id", "source", "box", "parts"):
        altered = deepcopy(doc)
        if key == "id":
            altered["tiles"].append(deepcopy(doc["tiles"][0]))
        else:
            altered["tiles"][0][key] = None
        with pytest.raises(ValueError):
            h.verify(altered, [row])


def test_only_horizon_candidates_are_warmed_across_nearby_guide_cells():
    eye = np.zeros(3)
    vertices = np.array([[1450, 4, 20], [500, 0, 10], [7500, 0, 200]], float)
    boxes = np.column_stack([vertices, vertices + 1])
    choice = h.candidates(eye, vertices, np.arange(3), boxes)
    assert choice.tolist() == [True, False, False]
    mask = np.zeros((9, 2), bool)
    mask[4, 1] = True
    extended = h.pad(mask)
    assert np.flatnonzero(extended[:, 1]).tolist() == [2, 3, 4, 5, 6]
    assert not extended[:, 0].any() and mask.sum() == 1


def test_finite_sightlines_cannot_miss_grazing_and_parallel_contacts():
    from integrations.sky_horizon_probe import intersects

    origin = np.array(
        [
            [0, 0, 0],
            [0, 0, 0],
            [0, 0, 0],
            [0, 1.3, 0],
            [0, 1.4, 0],
            [3, 0, 0],
            [0, 0, 0],
        ],
        float,
    )
    delta = np.array(
        [
            [1, 0, 0],
            [0, 0, 0],
            [0.6, 0, 0],
            [3, 0, 0],
            [3, 0, 0],
            [-1, 0, 0],
            [3, 0, 7],
        ],
        float,
    )
    box = [1, -1, -1, 2, 1, 1]
    assert intersects(origin, delta, box).tolist() == [
        True,
        False,
        False,
        True,
        False,
        True,
        False,
    ]
