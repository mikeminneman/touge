"""A synthetic banked road with two adjacent strips and extra unsupported traces."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from touge import acr, terrain_ir, width

spec = importlib.util.spec_from_file_location(
    "check_gutters", Path(__file__).resolve().parents[1] / "scripts/check_gutters.py"
)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_actual_sloping_triangle_shared_edge_and_gap():
    # Sloped square split along a diagonal plus a point just outside.
    v = np.array([[0, 5, 0], [2, 9, 0], [0, 11, -2], [2, 17, -2]], dtype=float)
    f = np.array([[0, 1, 2], [1, 3, 2]])
    p = np.array([[0.5, -0.5], [1, -1], [1.5, -1.5], [2.01, -1]])
    np.testing.assert_allclose(script.heights(p, v, f), [7.5, 10, 13.5, np.nan])
    assert np.isnan(script.heights(p, v, f[:1])[2])
    with pytest.raises(ValueError, match="Conflicting"):
        script.heights(p, np.vstack([v, v + [0, 0.03, 0]]), np.vstack([f, f + 4]))


@pytest.fixture
def stage(tmp_path):
    prepared, processed = tmp_path / "ir", tmp_path / "ridge"
    processed.mkdir()
    origin = np.array([42000, -84000, 900])
    s = np.arange(201.0)
    line = np.c_[s, s * 0, s * 0.03]
    v = line[:, None, :] + np.linspace(-3, 3, 7)[None, :, None] * [0, 1, 0.05]
    vertices = v.reshape(-1, 3)
    acr.export_stage(
        prepared,
        vertices,
        terrain_ir._faces(201, 7),
        line,
        np.full(len(s), 6),
        stage_id=processed.name,
        origin=origin,
    )
    grid = acr._ir(v, 900).astype("f4")
    right = grid[:, 0, None, :] + np.arange(3, -1, -1)[None, :, None] * [0, -0.05, 1]
    left = grid[:, -1, None, :] + np.arange(5)[None, :, None] * [0, 0.05, -1]
    terrain_ir.add_terrain(prepared, right, left)
    np.savez(processed / "mesh.npz", vertices=vertices, origin=origin, station=s)
    xy = line[:, :2] + origin[:2]
    np.savez(processed / "road.npz", xy=xy)

    def feature(side, ys, delta):
        rows = [
            [x, 42000 + x, -84000 + y, 900 + 0.03 * x + 0.05 * y - delta]
            for x, y in enumerate(ys, 31)
        ]
        return {
            "properties": {
                "category": "drainage_channel",
                "side": side,
                "frame": width.frame_id({"xy": xy}),
                "samples": rows,
                "holdout_windows": 2,
                "holdout_dips": 1,
            }
        }

    features = [
        feature("right", [-4, -5, -6.1], 0.12),
        feature("left", [4, 2.9], -0.04),
    ]
    (processed / "scenery.geojson").write_text(json.dumps({"features": features}))
    return prepared, processed


def test_report_covers_only_ground_and_counts_holdouts_separately(stage):
    result = script.check(*stage)
    json.dumps(result, allow_nan=False)
    all_data = result["all"]
    assert all_data["samples"] == 5 and all_data["covered"] == 3
    assert all_data["outside_or_gap"] == 2 and all_data["of_missing_on_pavement"] == 1
    assert all_data["holdout_windows"] == 4 and all_data["holdout_dips"] == 2
    assert all_data["coverage_fraction"] == 0.6
    assert all_data["holdout_dip_fraction"] == 0.5
    assert all_data["median_abs_m"] == pytest.approx(0.12, abs=0.0001)
    assert result["left"]["median_signed_m"] == pytest.approx(-0.04, abs=0.0001)
    assert result["right"]["median_signed_m"] == pytest.approx(0.12, abs=0.0001)
    assert result["missing_stations_m"] == {"left": [32], "right": [33]}


def test_empty_report_and_stale_road(stage):
    prepared, processed = stage
    (processed / "scenery.geojson").write_text('{"features":[]}')
    assert script.check(*stage)["all"]["median_abs_m"] is None
    with np.load(processed / "mesh.npz") as mesh:
        m = dict(mesh)
    m["vertices"][50, 2] += 0.03
    np.savez(processed / "mesh.npz", **m)
    with pytest.raises(ValueError, match="pavement positions"):
        script.check(prepared, processed)
    renamed = processed.rename(processed.parent / "other")
    with pytest.raises(ValueError, match="Wrong project"):
        script.check(prepared, renamed)
