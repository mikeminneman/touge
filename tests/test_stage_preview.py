"""CPU-side tests for the local WebGL stage without a builder or game."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "stage_preview",
    Path(__file__).resolve().parents[1] / "integrations/stage_preview.py",
)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


def test_clock_follows_measured_horizontal_distance_and_preserves_approach():
    survey = {
        "origin": np.array([321, 456, 900]),
        "centerline": np.array([[0, -i, i * 0.05] for i in range(5)]),
    }
    stage = {
        "id": "pass",
        "length_m": 2,
        "coordinates": {
            "axes": "x east, y up, z south (metres)",
            "origin": {"crs": "EPSG:6676", "easting": 321, "northing": 456},
        },
        "validation": {"gate_rows": list(range(5))},
        "gates": [
            {"distance": i, "crossing": [0, 900 + i * 0.05, i]} for i in range(5)
        ],
        "timing": [{"gate": 1, "distance": 1}, {"gate": 3, "distance": 3}],
    }
    path, length = preview.station_path(stage, survey)
    assert length == 2
    np.testing.assert_allclose(path[:, 0], [-1, 0, 1, 2, 3])
    np.testing.assert_allclose(path[:, 1:], survey["centerline"])
    stage["timing"][1]["gate"] = 4
    with pytest.raises(ValueError, match="clock"):
        preview.station_path(stage, survey)
    stage["timing"][1]["gate"] = 3
    stage["gates"][2]["crossing"][1] += 0.03
    with pytest.raises(ValueError, match="gates"):
        preview.station_path(stage, survey)
    survey["origin"][1] += 3
    with pytest.raises(ValueError, match="frame"):
        preview.station_path(stage, survey)


def test_binary_layout_trims_only_unused_points_and_rejects_broken_faces():
    xyz = np.array([[11, 23, 41], [0, 0, 0], [1, 0, 0], [1, 1, 0]], float)
    vertices, idx = preview.packed(xyz, np.array([[1, 2, 3]]))
    buffer = vertices.tobytes() + idx.tobytes()
    assert len(buffer) == 3 * 32 + 3 * 4
    array = np.frombuffer(buffer, dtype="<f4", count=24).reshape(3, 8)
    np.testing.assert_array_equal(array[:, :3], xyz[1:])
    np.testing.assert_array_equal(array[:, 3:], [[0, 0, 1, 0, 0]] * 3)
    np.testing.assert_array_equal(
        np.frombuffer(buffer, dtype="<u4", offset=96), [0, 1, 2]
    )
    for bad in [[0, 1, 4], [0, 2, 2], [-1, 1, 2]]:
        with pytest.raises(ValueError):
            preview.packed(xyz, np.array([bad]))


def test_double_sided_water_transform_and_top_down_repeat_coordinates():
    strip = {"line": [[0, 0, 0], [2, 0, 0], [5, 0, 0]], "height_m": 3, "repeat_m": 2}
    t = {
        "position": [4, 723, -10],
        "rotation": [2**-0.5, 0, 0, 2**-0.5],
        "scale": [1, 1, 1],
    }
    part = preview.strip_quads(strip, t, 900)
    np.testing.assert_allclose(
        part[0][:4], [[4, 10, -177], [6, 10, -177], [6, 13, -177], [4, 13, -177]]
    )
    np.testing.assert_allclose(part[1][4:], [[1, 0], [2.5, 0], [2.5, 1], [1, 1]])
    v, f = preview.packed(*preview.double_sided([part]))
    assert len(v) == 16 and len(f) == 24
    np.testing.assert_allclose(v[:8, 5], 1)
    np.testing.assert_allclose(v[8:, 5], -1)
    t["matrix"] = [1] * 16
    with pytest.raises(ValueError, match="strip"):
        preview.strip_quads(strip, t, 900)


def test_preview_rejects_unrelated_scenery_frame_even_if_chainage_matches():
    frame = "abcd" * 5
    widths = {"project": "test", "frame": frame, "overrides": {"frame": frame}}
    features = [{"properties": {"frame": frame}}, {"properties": {}}]
    preview.require_frame(widths, "test", {"features": features})
    features.append({"properties": {"frame": "def0" * 5}})
    with pytest.raises(ValueError, match="frame"):
        preview.require_frame(widths, "test", {"features": features})


def test_colour_trial_never_crosses_stripes_and_marker_axes_stay_fixed():
    path = np.array([[0, 0, 0, 1], [1, 1, 0, 1]])
    xyz = np.array([[0, 0], [1, 0], [0, 0.1], [0, 3], [1, 3], [0, 3.1]])
    faces = np.arange(6).reshape(-1, 3)
    tag = preview.paint_preview_uv(xyz, faces, path)
    np.testing.assert_array_equal(tag[:, 0], [1, 1, 1, 0, 0, 0])
    assert not preview.paint_preview_uv(xyz, faces.T.reshape(2, 3), path).any()
    xyz[3, 1] = 1.6
    assert not preview.paint_preview_uv(xyz, faces, path).any()
    pts = np.arange(48.0).reshape(16, 3)
    uv = preview.marker_preview_uv(pts)
    np.testing.assert_allclose(uv.reshape(-1, 8, 2).mean(axis=1), 0)
