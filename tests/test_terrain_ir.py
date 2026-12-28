"""A synthetic Stage IR with unequal terrain strip widths on a banked road."""

import json

import numpy as np
import pytest
import shapely as sh
import trimesh

from touge import acr, survey
from touge import terrain as survey_terrain
from touge import terrain_ir as terrain


@pytest.fixture
def stage(tmp_path):
    s = np.arange(201.0)
    line = np.column_stack([s, s * 0, s * 0.03])
    w = np.full(len(s), 6.0)
    v = line[:, None, :] + np.linspace(-3, 3, 7)[None, :, None] * [0, 1, 0.05]
    rows = np.arange(v.shape[0] * v.shape[1]).reshape(v.shape[:2])[:-1, :-1].ravel()
    f = np.vstack([rows[:, None] + t for t in [[0, 7, 1], [1, 7, 8]]])
    acr.export_stage(tmp_path, v.reshape(-1, 3), f, line, w)
    grid = (
        trimesh.load_scene(tmp_path / "collision.glb", process=False)
        .geometry["collision"]
        .vertices.reshape(v.shape)
    )
    right = grid[:, 0, None, :] + np.arange(3, -1, -1)[None, :, None] * [0, -0.05, 1]
    left = grid[:, -1, None, :] + np.arange(5)[None, :, None] * [0, 0.05, -1]
    return tmp_path, right, left


def test_two_materials_one_mesh_preserves_road_and_attaches_both_sides(stage):
    root, right, left = stage
    _, _, old = terrain._read(root)
    result = terrain.add_terrain(root, right, left)
    assert terrain.validate_terrain(root) == result
    assert result["attachment_edges"] == 400
    assert result["road_triangles"] == 2400
    assert result["terrain_triangles"] == 2800
    assert result["open_interior_edges"] == result["max_shared_gap_m"] == 0
    assert result["shared_edges"] == 199 * 13 + 200 * 12 + 200 * 13
    json.dumps(result, allow_nan=False)
    ir, doc, data = terrain._read(root)
    assert data.startswith(old)
    assert len(doc["meshes"]) == len(doc["nodes"]) == 1
    assert len(doc["meshes"][0]["primitives"]) == 2
    scene = trimesh.load_scene(root / "collision.glb", process=False)
    assert {mesh.visual.material.name for mesh in scene.geometry.values()} == {
        "TSD+",
        "GRS+",
    }
    assert [seg["code"] for seg in ir["surface_segments"]] == ["TSD+"]
    assert ir["collision"]["meshes"][1]["acr_physical_material"] == "PM_SurfaceGrass"
    assert ir["collision"]["bounds"]["max"][2] == 6
    assert ir["collision"]["bounds"]["min"][2] == -7
    with pytest.raises(ValueError, match="unmodified"):
        terrain.add_terrain(root, right, left)


@pytest.mark.parametrize("index,column", [(1, -1), (2, 0)])
def test_unattached_edge_cannot_overwrite_checked_road(stage, index, column):
    root = stage[0]
    before = (root / "collision.glb").read_bytes()
    stage[index][20, column, 1] += 0.03
    with pytest.raises(ValueError, match="attachment"):
        terrain.add_terrain(*stage)
    assert (root / "collision.glb").read_bytes() == before
    acr.validate(root)


@pytest.mark.parametrize("fault", ["split", "hole", "moved"])
def test_reopen_rejects_terrain_corruption(stage, fault):
    root = stage[0]
    terrain.add_terrain(*stage)
    _, doc, data = terrain._read(root)
    file = root / "collision.glb"
    raw = bytearray(file.read_bytes())
    v, f = terrain._arrays(doc, memoryview(raw)[-len(data) :], 1, terrain.GRASS)
    if fault == "split":
        v[4 * 10 + 3, 1] += 0.03
    elif fault == "hole":
        f[-1] = f[-2]
    else:
        v[-10, 1] += 0.03
    file.write_bytes(raw)
    with pytest.raises(ValueError):
        terrain.validate_terrain(root)


def test_closed_terrain_encloses_all_four_edges_and_rejects_damage(stage):
    root = stage[0]
    _, doc, old = terrain._read(root)
    road, _ = terrain._arrays(doc, old, 0, acr.CODE)
    east, north = np.mgrid[-20:220:0.5, -25:25:0.5].reshape(2, -1)
    ground = np.c_[east, north, 0.03 * east + 0.05 * north]
    mesh, _ = survey_terrain.terrain_mesh(
        road.reshape(201, 7, 3), [0, 0], ground, sh.box(-20, -25, 220, 25), reach=12
    )
    moved = mesh["positions"].copy()
    moved[202, 1] += 0.03  # Finish cross-section, away from the two long edges.
    with pytest.raises(ValueError, match="attachment"):
        terrain.add_terrain(root, dict(mesh, positions=moved))
    with pytest.raises(ValueError, match="triangle count"):
        terrain.add_terrain(root, dict(mesh, faces=mesh["faces"][:-1]))
    acr.validate(root)
    report = terrain.add_terrain(root, mesh)
    assert report == terrain.validate_terrain(root)
    assert report["attachment_edges"] == 412
    assert report["open_interior_edges"] == report["max_shared_gap_m"] == 0
    assert report["terrain_triangles"] == len(mesh["faces"])
    _, doc, data = terrain._read(root)
    assert data.startswith(old)
    file = root / "collision.glb"
    raw = bytearray(file.read_bytes())
    _, f = terrain._arrays(doc, memoryview(raw)[-len(data) :], 1, terrain.GRASS)
    f[0] = f[1]
    file.write_bytes(raw)
    with pytest.raises(ValueError, match="open terrain edges"):
        terrain.validate_terrain(root)


def test_footprint_report_uses_project_settings_without_network(stage, monkeypatch):
    root = stage[0]
    cloud = root / "data/processed/ridge/cloud.npz"
    metadata = root / "stage.json"
    stage_data = json.loads(metadata.read_bytes())
    stage_data["coordinates"]["origin"] = {
        "easting": 100,
        "northing": -150,
        "crs": "EPSG:6676",
    }
    metadata.write_text(json.dumps(stage_data))
    code = survey.sheet(0, 0)
    route = root / "routes/ridge.toml"
    route.parent.mkdir()
    route.write_text(
        f'[stage]\nterrain_tiles=["{code}"]\nterrain_reach_m=20\nterrain_start_radius_m=115\n'
    )
    raw = root / "data/raw"
    monkeypatch.setattr(survey, "RAW", raw)
    monkeypatch.setattr(survey, "fetch", lambda *_: pytest.fail("Unexpected download"))
    monkeypatch.setattr(survey, "listing", lambda *_: pytest.fail("Unexpected listing"))
    index = raw / "index" / f"2019_LP_Ground_08_{code[2:4]}_{code[4:6]}.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({code: {"key": "example.zip", "bytes": 12}}))
    report = survey_terrain.footprint_report(root, cloud)
    assert report["endpoint_radii_m"] == [115, 0]
    assert report["target_reach_m"] == 20
    assert report["selected_land_m2"] < report["requested_land_m2"]
    entries = {r["tile"]: r for r in report["tiles"]}
    assert entries[code]["selected"] and entries[code]["download_bytes"] == 12
    assert entries[survey.sheet(-1, 0)]["download_bytes"] is None
    assert not entries[survey.sheet(-1, 0)]["selected"]
    (raw / "example.zip").write_bytes(bytes(12))
    small = survey_terrain.footprint_report(root, cloud, start=0)
    assert small["selected_land_m2"] < report["selected_land_m2"]
    assert len(small["tiles"]) == 1 and small["tiles"][0]["download_bytes"] == 0
    stage_data["id"] = "ridgeReverse"
    metadata.write_text(json.dumps(stage_data))
    assert survey_terrain.footprint_report(root, cloud)["endpoint_radii_m"] == [0, 115]
    with pytest.raises(ValueError, match="unique terrain tiles"):
        survey_terrain.from_survey(root, cloud, [code, code])
    with pytest.raises(ValueError, match="unique terrain tiles"):
        survey_terrain.from_survey(root, cloud, [survey.sheet(20, 0)])
    with pytest.raises(ValueError, match="nonnegative radii"):
        survey_terrain.footprint_report(root, cloud, end=-1)
