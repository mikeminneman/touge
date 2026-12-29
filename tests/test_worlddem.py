"""The diagnostic compares source and lens changes on a common mesh."""

import hashlib
import json

import numpy as np
import pytest

from integrations import worlddem as dem


def test_join_honours_single_point_at_139_east_and_north_up():
    # More than one column to the east, no repeated border sample.
    grid = np.zeros((3, 3602), dtype=np.float32)
    grid[:, 3599:] = [[1, 3, 5], [11, 13, 15], [21, 23, 25]]
    lon = 139 + np.array([-0.5, 0, 0.5]) / 3600
    lat = 36 - np.array([0, 0.5, 1]) / 3600
    np.testing.assert_allclose(dem.sample(grid, lon, lat), [2, 8, 14], atol=1e-8)


@pytest.mark.parametrize(
    ("longitude", "latitude"), [(137.9999, 36), (138, 35), (np.nan, 36), (36, 138)]
)
def test_reject_outside_or_reversed_coordinates(longitude, latitude):
    with pytest.raises(ValueError, match="Outside"):
        dem.sample(np.zeros((3, 3)), [longitude], [latitude])


def test_missing_values_and_changed_sources_fail_closed(tmp_path):
    with pytest.raises(ValueError, match="Missing"):
        dem.sample(np.full((3, 3), -32768.0), [138], [36])
    pin = tmp_path / "copy"
    pin.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Changed"):
        dem.checked(pin, hashlib.sha256(b"original").hexdigest())


def test_replay_rejects_lift_and_retains_skirt():
    reference = np.array([390.0, 390.0, 90.0])
    control = np.array([390.0001, -110.0, 90.0])
    skirt, error = dem.registration(control, reference)
    assert skirt.tolist() == [False, True, False] and error < 0.0002
    for i in range(3):
        shifted = control.copy()
        shifted[i] += 0.03
        with pytest.raises(ValueError, match="Vista"):
            dem.registration(shifted, reference)


def test_column_centres_perspective_and_occlusion():
    # Project onto four columns with a two-pixel focal length. The second
    # point is twice as far away, at the same height as the first.
    points = np.array(
        [[-2.0, 2.0, 2.0], [4.0, 4.0, 2.0], [-1.0, 1.0, 0.7], [1.0, 1.0, 0.7]]
    )
    edges = np.array([[0, 1], [2, 3]])
    profile = dem.profile(points, edges, points[:, 2], np.zeros(3), 0, width=4, fov=90)
    np.testing.assert_allclose(profile, [1.875, 1.625, 1.4, 1.4])
    # Turning 180 degrees puts every point behind the eye.
    assert np.isneginf(dem.profile(points, edges, points[:, 2], np.zeros(3), 180)).all()


def test_edge_crossing_near_plane():
    points = np.array([[-1.0, -1.0, 0.5], [1.0, 2.0, 0.5]])
    args = (points[:, 2], np.zeros(3), 0)
    profile = dem.profile(points, np.array([[0, 1]]), *args, width=5, fov=90)
    # The ray through the centre intersects this edge at (0, .5, .5).
    assert profile[2] == pytest.approx(2.5)
    assert np.isneginf(profile[-1])
    np.testing.assert_allclose(
        profile, dem.profile(points, np.array([[1, 0]]), *args, width=5, fov=90)
    )


def test_registered_camera_at_interpolated_station():
    target = dem.KENGAMINE[:2]
    path = np.array(
        [[0, target[0], target[1] - 20, 800], [10, target[0], target[1] - 10, 810]]
    )
    eye, bearing = dem.lens(path, 5)
    assert eye[2] == pytest.approx(806.32)
    assert bearing == pytest.approx(0)


@pytest.mark.skipif(
    not (dem.SITE / "worlddem/index.json").is_file(), reason="Private comparison absent"
)
def test_local_ridgelines_and_attribution():
    study = json.loads((dem.SITE / "worlddem/index.json").read_bytes())
    assert hashlib.sha256(study["credit"].encode()).hexdigest() == dem.NOTICE
    assert study["terms"] == dem.TERMS
    assert study["stats"]["control_mm"] < 1
    assert study["stats"]["posts"] == 93340
    assert study["stats"]["skirt"] == 654
    assert study["stats"]["summit_m"] == pytest.approx([3740.726, 3757.576], abs=0.001)
    assert study["stats"]["peak_m"] == pytest.approx([3753.626, 3767.141], abs=0.001)
    assert [v["summary"]["over_one"] for v in study["views"]] == [35, 79, 26, 65, 350]
    for view in study["views"]:
        delta = abs(np.array(view["glo30"]) - view["mapzen"])
        assert len(delta) == 1920
        assert delta.max() == pytest.approx(view["summary"]["maximum"], abs=0.00011)
        assert np.quantile(delta, 0.95) == pytest.approx(
            view["summary"]["p95"], abs=0.00011
        )
        assert (delta >= 1).sum() == view["summary"]["over_one"]
