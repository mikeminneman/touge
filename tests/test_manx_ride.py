"""A synthetic EPSG:32630 road and DEM. No island data required."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
import shapely as sh
from rasterio.transform import from_origin

from touge import geotiff, pass_preview, project, survey, terrain

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import manx_ride
finally:
    sys.path.pop(0)


def test_ride_uses_full_road_and_omits_nodata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    raw = Path("data/raw/blackboards")
    raw.mkdir(parents=True)
    # Synthetic straight guide carrying the four pairs of test stations.
    x = np.interp(
        np.arange(207),
        [0, 14, 15, 95, 98, 126, 127, 197, 205, 206],
        [0, 206.98, 222.46, 1818.38, 1831.20, 2266.11, 2288.66, 4447.16, 4484.68, 4600],
    )
    survey.write_json(
        raw / "route.geojson",
        {
            "type": "LineString",
            "crs": {"type": "name", "properties": {"name": "EPSG:32630"}},
            "coordinates": np.c_[395000 + x, np.full_like(x, 5997000)].tolist(),
        },
    )
    rows, cols = np.indices((11, 241))
    heights = 50.0 + cols * 0.4 - rows
    heights[2, 10] = -32767  # (100, 60) in the local ride
    with rasterio.open(
        raw / "ground.tif",
        "w",
        driver="GTiff",
        count=1,
        width=241,
        height=11,
        crs="EPSG:32630",
        dtype="float32",
        nodata=-32767,
        transform=from_origin(394890, 5997110, 20, 20),
    ) as src:
        src.write(heights.astype("f4"), 1)
    config = {
        "geotiff": {"credit": "Test plane", "vertical": "Test heights"},
        "section": {"width": 5},
        "stage": {"name": "Demo road", "country": "IM", "route_credit": "Test guide"},
    }
    route = Path("routes/blackboards.toml")
    project.write_config(route, config)
    geotiff.run(route, config, "generate")
    index = manx_ride.export()
    dest = Path("site/generated/projects/blackboards/ride")
    assert json.loads((dest / "index.json").read_bytes()) == index
    assert [p["kind"] for p in index["meshes"]] == ["ground", "road"]
    assert index["credit"] == "Test guide · Test plane"
    assert index["path"][-1][0] == 4600
    assert len(index["warnings"]) == 4
    assert index["warnings"][0][:2] == [206.98, 222.46]

    def read_mesh(part):
        file = dest / part["file"]
        n = part["vertices"]
        verts = np.fromfile(file, dtype="<f4", count=n * 8).reshape(-1, 8)
        np.testing.assert_allclose(np.linalg.norm(verts[:, 3:6], axis=1), 1, atol=1e-6)
        faces = np.fromfile(file, dtype="<u4", offset=32 * n).reshape(-1, 3)
        return verts[:, :3], faces

    (land, faces), (road, surface) = map(read_mesh, index["meshes"])
    mesh_file = Path("data/processed/blackboards/mesh.npz")
    with np.load(mesh_file) as f:
        mesh = dict(f)
    np.testing.assert_array_equal(road, mesh["vertices"].astype("f4"))
    np.testing.assert_array_equal(surface, mesh["faces"])
    grid = road.reshape(len(index["path"]), -1, 3)
    n = len(terrain.perimeter(grid))
    np.testing.assert_array_equal(land[:n], terrain.perimeter(grid))
    np.testing.assert_allclose(
        land[n:, 2], 0.02 * land[n:, 0] + 0.05 * land[n:, 1], atol=2e-5
    )
    assert not sh.covers(sh.polygons(land[faces, :2]), sh.Point(100, 60)).any()
    assert not sh.covers(sh.polygons(land[faces, :2]), sh.Point(100, 0)).any()

    # A changed edge between timing gates must invalidate the old preview.
    mesh["vertices"][7, 2] += 0.1
    np.savez(mesh_file, **mesh)
    with pytest.raises(ValueError, match="disagree"):
        manx_ride.export()
    assert json.loads((dest / "index.json").read_bytes()) == index


def test_detached_missing_and_folded_ground_rejected(tmp_path):
    grid = np.array([[[0, -1, 0], [0, 1, 0]], [[1, -1, 0], [1, 1, 0]]], float)
    rim = terrain.perimeter(grid)
    outer = 2 * rim - [0.5, 0, 0]
    land = np.vstack([rim, outer])
    a, b = np.arange(4), np.roll(np.arange(4), -1)
    faces = np.vstack([np.c_[b, a, a + 4], np.c_[a + 4, b + 4, b]])
    manx_ride._check_join(grid, land, faces)
    with pytest.raises(ValueError, match="Missing"):
        manx_ride._check_join(grid, land, faces[1:])
    with pytest.raises(ValueError, match="Detached"):
        manx_ride._check_join(grid, land + [0, 0, 0.01], faces)
    faces[0] = faces[0, ::-1]
    with pytest.raises(ValueError, match="reversed"):
        manx_ride._check_join(grid, land, faces)
    with pytest.raises(ValueError, match="folded"):
        pass_preview._save(tmp_path, "ground", land, faces)


def test_unrelated_guide_cannot_inherit_mapped_bridges():
    with pytest.raises(ValueError, match="Guide changed"):
        manx_ride._bridges(sh.LineString([(0, 0), (100, 0)]), [0, 100], [0, 100])
