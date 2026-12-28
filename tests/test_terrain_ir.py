"""A synthetic Stage IR with unequal terrain strip widths on a banked road."""

import json

import numpy as np
import pytest
import trimesh

from touge import acr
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
