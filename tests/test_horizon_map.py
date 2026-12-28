"""Offline map checks using a tiny known stage and a synthetic lake."""

import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

from touge import survey

spec = importlib.util.spec_from_file_location(
    "horizon_map",
    Path(__file__).resolve().parents[1] / "integrations" / "horizon_map.py",
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture
def example(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "ROOT", tmp_path)
    origin = [43000, -84600]
    source = tmp_path / "routes" / "trial.lake.geojson"
    lake = [[800, 300], [900, 300], [900, -1100], [800, -1100], [800, 300]]
    lonlat = np.array(survey.INV.transform(*(np.asarray(lake) + origin).T)).T
    survey.write_json(
        source,
        {
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [lonlat.tolist()]},
            "properties": {
                "water": "lake",
                "attribution": "Test",
                "source": "Synthetic",
                "license": "Test",
                "elevation_m": 713,
                "name": "Lake",
            },
        },
    )
    vista = tmp_path / "render/vista.glb"
    vista.parent.mkdir()
    mesh = trimesh.Trimesh(
        vertices=[
            [-180, 820, -120],
            [200, 818, -120],
            [200, 805, 300],
            [-180, 800, 300],
        ],
        faces=[[0, 1, 2], [0, 2, 3]],
        process=False,
    )
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name="vista")
    scene.export(vista)
    stage = {
        "id": "trialReverse",
        "name": "Trial Reverse",
        "road_line": [[50, 816, 240], [70, 800, 80], [0, 840, -100]],
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": origin[0], "northing": origin[1]}
        },
        "validation": {
            "horizon": {
                "lake_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "vista_sha256": hashlib.sha256(vista.read_bytes()).hexdigest(),
                "rim_vertices": 4,
                "source_tiles": {"a": "b"},
            }
        },
    }
    return tmp_path, stage


def test_rim_lake_and_path_in_one_north_up_frame(example, monkeypatch):
    path, stage = example

    def heights(folder, points, *, fetch):
        assert not fetch
        assert points[0, 1] > points[-1, 1]
        return points[:, 0] - 42000, {"a": "b"}

    monkeypatch.setattr(module.horizon, "regional_heights", heights)
    data = module.map_data(path, stage)
    assert data["road"] == [[50, -240], [70, -80], [0, 100]]
    assert data["bounds"] == pytest.approx([-180, -1100, 900, 300], abs=0.01)
    assert data["lakeLabel"] == pytest.approx([850, -400], abs=0.01)
    assert data["lakeName"] == "Lake"
    assert "trial.lake" not in json.dumps(data, allow_nan=False)
    png = base64.b64decode(data["relief"]["png"].split(",")[1])
    assert Image.open(io.BytesIO(png)).size == (480, 270)
    stage["validation"]["horizon"]["source_tiles"]["a"] = "new"
    with pytest.raises(ValueError, match="terrain cache"):
        module.map_data(path, stage)


def test_no_network_or_unregistered_paths(example):
    path, stage = example
    assert module.map_data(path, stage)["relief"] is None
    stage["road_line"][0][2] = 450
    with pytest.raises(ValueError, match="Mismatched"):
        module.map_data(path, stage)
    stage["validation"]["horizon"]["lake_sha256"] = "changed"
    with pytest.raises(ValueError, match="source"):
        module.map_data(path, stage)
