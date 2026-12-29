"""Synthetic verge checks without a private preview or installed game."""

import hashlib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge.survey import INV


@pytest.fixture
def verge(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import verge_sites

    return verge_sites


def test_height_follows_rendered_diagonal_and_rejects_overlaps(verge):
    # A rising corner on an otherwise level quad. A bilinear sample is wrong.
    vertices = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1]])
    faces = np.array([[0, 1, 2], [2, 3, 1]])
    probes = np.array([[0.4, 0.4], [0.5, 0.5], [0.8, 0.8], [1.01, 0.5]])
    height, grade = verge._surface(vertices, faces, probes)
    np.testing.assert_allclose(height, [0, 0, 0.6, np.nan])
    np.testing.assert_allclose(grade, [0, np.sqrt(2), np.sqrt(2), np.nan])
    with pytest.raises(ValueError, match="Overlapping"):
        verge._surface(vertices, np.vstack([faces, [0, 1, 3]]), probes)


def test_support_includes_outer_samples_and_right_sightline(verge):
    z = np.zeros((7, 5))
    slope = np.zeros_like(z)
    z[1, 3] = np.nan
    slope[2, 1] = 2.5
    z[3, 4] = 0.9
    z[4, :] = 0.25  # higher crown than permitted behind cable
    z[5, :] = 0.25  # same break on the uphill bank
    z[6, :] = -0.5  # uphill bank cannot have a root well below the road
    ok = verge._supported(
        z, slope, np.ones(7), np.array([1] * 5 + [0, 0]), np.arange(7) >= 5
    )
    assert ok.tolist() == [True, False, False, False, False, True, False]


def test_preserve_openings_and_exclude_a_buried_terminal_in_plan(verge):
    # Plan distance along a line descending due south, including approach.
    path = np.array([[-2, 10, 2, 1], [0, 10, 0, 0], [10, 10, -10, -1]])
    xy = np.array([[6, 1.7], [6, -1], [6, -4], [6, -5.1], [6, -5.6]])
    timed = verge._station(path, xy)
    np.testing.assert_allclose(timed, [-1.7, 1, 4, 5.1, 5.6])
    radius = np.full(len(timed), 0.5)
    assert verge._clear_of_gaps(timed, radius, [[1, 4]]).tolist() == [
        True,
        False,
        False,
        False,
        True,
    ]
    wire = np.array([[6, 0, -0.1], [6, -2, 0.1]])
    buried, clearance = verge._terminal_clearance(xy, radius, wire, np.array([0, 0]))
    assert buried.tolist() == [[6, 0]]
    assert (clearance > 5).tolist() == [False, False, False, False, True]
    with pytest.raises(ValueError, match="Unsupported"):
        verge._terminal_clearance(xy, radius, wire, np.array([0, np.nan]))


def test_disjoint_cables_have_no_implicit_spans(verge):
    runs = [np.array([[0, 0], [0, 4]]), np.array([[0, 12], [0, 15]])]
    points = sh.points([[3, 8], [1, 2], [2, 14]])
    np.testing.assert_allclose(verge._distance(runs, points), [5, 1, 2])


def test_repeatable_streams_stay_on_their_own_side(verge):
    line = np.array([[0.0, 0, 1], [0, -50, 0]])
    run = {"id": "cable", "side": "right", "survey_m": [0, 50]}
    left = dict(run, id="bank", side="left")
    both = verge._propose([line, line], [run, left], 317)
    right = verge._propose([line], [run], 317)
    np.testing.assert_array_equal(right, both[:, both[-1] == 0])
    assert set(right[4]) == {0, 1, 2}
    assert np.all(right[0] + right[2] < -0.08)
    assert np.all((right[0] + right[2])[right[4] == 2] < -2)
    assert np.all((both[0] - both[2])[both[-1] == 1] > 0.45)
    assert not np.array_equal(right, verge._propose([line], [run], 318))


def test_zone_binding_uses_registered_xy_and_respects_exclusion(verge):
    origin = np.array([43000, -84000, 910])
    polygon = sh.transform(
        sh.box(43001, -84000, 43003, -83999), INV.transform, interleaved=False
    )
    zone = {
        "id": "shrubs",
        "category": "vegetation_zone",
        "vegetation": "scrub",
        "footprint": sh.geometry.mapping(polygon),
        "source_year": "2004",
        "attribution": "test",
        "confidence": 0.35,
    }
    xy = np.array([[1.2, 0.7], [0.7, 1.2]])
    accepted, matches = verge._zones({"shrubs": zone}, origin, xy, ["scrub"])
    assert accepted.tolist() == [True, False]
    assert matches[0][0]["confidence"] == 0.35
    assert not verge._zones({"shrubs": zone}, origin + [0, 2, 0], xy, ["scrub"])[
        0
    ].any()
    zone["skip"] = True
    assert not verge._zones({"shrubs": zone}, origin, xy, ["scrub"])[0].any()


def test_stale_or_truncated_ground_buffer_rejected(verge, tmp_path):
    data = bytes(3 * 32) + np.arange(3, dtype="<u4").tobytes()
    meta = {
        "name": "ground",
        "file": "ground.bin",
        "vertices": 3,
        "indices": 3,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    file = tmp_path / meta["file"]
    file.write_bytes(data)
    _, faces = verge._mesh(tmp_path, {"meshes": [meta]}, "ground")
    assert faces.tolist() == [[0, 1, 2]]
    for bad in [data[:-1], b"x" + data[1:]]:
        file.write_bytes(bad)
        with pytest.raises(ValueError, match="Stale"):
            verge._mesh(tmp_path, {"meshes": [meta]}, "ground")
