"""Signed-lateral distances are unrelated to evidence about surface condition."""

import json
import os
import zlib

import numpy as np
import pytest

from integrations import sky_course as road


def test_sign_and_shared_xy_and_straight_interpolation():
    guides = road.Guide([[2, 0], [2, 10], [2, 25]])
    xyz = np.array([[1, 0, 100], [2, 1, 200], [3, 2, 300], [3, 2, 301]], dtype=float)
    lateral = guides.lateral(xyz[:, :2])
    np.testing.assert_allclose(lateral, [-1, 0, 1, 1])
    np.testing.assert_array_equal(road.encode(lateral), [103, 128, 153, 153])
    assert guides.lateral(xyz[:3, :2].mean(0, keepdims=True))[0] == pytest.approx(0)
    # Heading east places the right edge to the south in ENU.
    assert road.Guide([[0, 0], [2, 0]]).lateral([[1, -0.25]])[0] == 0.25


def test_closest_vertex_alone_can_choose_the_wrong_side_of_a_bend():
    drive = [[0, 0], [100, 0], [100, 10], [50, 10], [0, 10]]
    xy = [[50, 2], [50, 9], [50, 11], [48, 5], [99, 8], [-3, 0]]
    # Near the lower road the closest vertex is on the upper road.
    distance = road.Guide(drive).lateral(xy)
    np.testing.assert_allclose(distance, [-2, -1, 1, -5, -1, 3])
    with pytest.raises(ValueError, match="Zero-length"):
        road.Guide([[0, 0], [0, 0]])
    with pytest.raises(ValueError, match="Missing drive"):
        road.Guide([[0, 0], [0, np.nan]])


def test_no_byte_wrap_or_false_center():
    coords = np.linspace(-5.08, 5.08, 4001)
    signal = road.encode(coords)
    assert signal.min() == 1 and signal.max() == 255
    assert np.max(np.abs(coords - 0.04 * (signal.astype(float) - 128))) <= 0.020001
    for error in [-5.13, 5.13, np.nan, np.inf]:
        with pytest.raises(ValueError, match="out of range"):
            road.encode(np.array([error]))


def test_untouched_shares_and_alternate_seam_guard(monkeypatch):
    vertices = np.zeros(3, dtype=road.VERTEX)
    vertices["slot"] = 2
    vertices["xyz"] = np.eye(3)
    record = {"parts": [[2, 3, 3, 0, 0, 0, 1, 1, 1]]}
    indices = np.array([0, 1, 2], dtype="<u4")
    monkeypatch.setattr(
        road.wet, "packet", lambda _: vertices.tobytes() + indices.tobytes()
    )

    def proof():
        return [item[0] for item in road.section(record)]

    parent = proof()
    road.wet.verify_cell(parent, proof())
    vertices["bgra"][2, 1] = 1
    with pytest.raises(ValueError, match="material shares"):
        proof()
    vertices["bgra"] = 0
    vertices["xyz"][1, 2] = 0.00001
    with pytest.raises(ValueError, match="Replacement"):
        road.wet.verify_cell(parent, proof())
    vertices["xyz"][1, 2] = 0
    indices[:] = [0, 2, 1]
    with pytest.raises(ValueError, match="Replacement"):
        road.wet.verify_cell(parent, proof())


@pytest.mark.skipif(
    os.getenv("TOUGE_COURSE_REPLAY") != "1", reason="Private V9 preview"
)
def test_registered_pavement_rebuild_in_memory():
    manifest, packed, stats = road.build()
    assert (
        stats["sha256"]
        == "23473f48128b7ab991ad3079306a7087104c5ee18e229ae1b23738a504b802ef"
    )
    assert stats["xy"] == 557349
    assert stats["median_p95_max_centroid_error_m"][-1] < 0.034
    assert sum(len(r[1]) for r in json.loads(manifest)["cells"]) == 152
    assert len(zlib.decompress(packed)) == 692360
