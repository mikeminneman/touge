"""A banked, ascending synthetic road. No game install or data downloads."""

import json

import numpy as np
import pytest
import trimesh

from touge.acr import export_stage, validate


def road():
    s = np.arange(541.0)
    line = np.column_stack((s, s * 0, 0.03 * s))
    width = np.linspace(6, 8, len(s))
    offset = width[:, None] * np.linspace(-0.5, 0.5, 7)
    v = line[:, None, :] + offset[:, :, None] * [0, 1, 0.04]
    ids = np.arange(offset.size).reshape(offset.shape)[:-1, :-1].ravel()
    faces = np.vstack([ids[:, None] + tri for tri in ([0, 7, 1], [1, 7, 8])])
    return v.reshape(-1, 3), faces, line, width


def test_banked_stage(tmp_path):
    path = export_stage(tmp_path, *road(), origin=(-76000, -82000, 905), attribution=[])
    ir = json.loads(path.read_text(encoding="utf-8"))
    assert ir["centreline"][0] == [0, 905, 0]
    assert np.allclose(ir["gates"][0]["right"], [0, 904.88, 3])
    assert np.allclose(ir["gates"][0]["left"], [0, 905.12, -3])
    assert ir["gates"][-1]["width"] == 8
    assert 30 < ir["coordinates"]["start_geo"]["lat"] < 40
    assert ir["collision"]["meshes"][0]["gltf_material"] == "TSD+"
    result = validate(path)
    assert result["max_gate_error_m"] < 0.0001
    assert result["triangles"] == 540 * 6 * 2
    # 539 interior rows x 6 + 5 interior columns x 540 + one diagonal per cell.
    assert result["shared_edges"] == 539 * 6 + 5 * 540 + 540 * 6
    assert result["open_interior_edges"] == 0
    assert result["max_shared_gap_m"] == 0.0
    json.dumps(result, allow_nan=False)
    assert result["approach_m"] + result["length_m"] + result["runoff_m"] == 540
    assert result["warnings"] == []
    other = export_stage(
        tmp_path / "second", *road(), origin=(-76000, -82000, 905), attribution=[]
    )
    for file in ("stage.json", "collision.glb"):
        assert (other.parent / file).read_bytes() == (path.parent / file).read_bytes()


@pytest.mark.parametrize(
    "part",
    ["header", "timing", "bounds", "gate", "material", "stop", "note", "missing"],
)
def test_corrupt_stage_fails(tmp_path, part):
    path = export_stage(tmp_path, *road())
    ir = json.loads(path.read_text(encoding="utf-8"))
    match part:
        case "header":
            ir["version"] = 1
        case "timing":
            ir["timing"][1]["gate"] = -1
        case "bounds":
            ir["collision"]["bounds"]["min"][0] += 1
        case "gate":
            ir["gates"][0]["left"][2] *= -1
        case "material":
            ir["collision"]["meshes"][0]["acr_asset_path"] = "bad"
        case "stop":
            ir["triggers"][0]["position"] = [0, 0, 0]
        case "note":
            ir["pacenotes"]["tokens"] = [
                {"kind": "corner", "call": 1, "subcall": 1, "gate_distance": -1}
            ]
        case "missing":
            del ir["total_distance_m"]
    path.write_text(json.dumps(ir), encoding="utf-8")
    with pytest.raises(ValueError):
        validate(tmp_path)


def test_inverted_winding_rejected(tmp_path):
    v, faces, line, widths = road()
    with pytest.raises(ValueError, match="upward"):
        export_stage(tmp_path, v, faces[:, ::-1], line, widths)


def test_mixed_diagonal_and_shuffled_faces_keep_shared_indices(tmp_path):
    vertices, faces, line, widths = road()
    cells = len(faces) // 2
    # Swap the diagonal in a single cell. Both triangulations must pass.
    faces[0] = [0, 7, 8]
    faces[cells] = [0, 8, 1]
    mixed = np.random.default_rng(121).permutation(faces)
    path = export_stage(tmp_path, vertices, mixed, line, widths)
    assert validate(path)["shared_edges"] == 9174


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("missing", "two collision triangles"),
        ("overlap", "Duplicate directed"),
        ("bridge", "skips a grid cell"),
        ("split", "vertex grid"),
        ("displaced", "positions differ"),
        ("unwelded", "vertex grid"),
    ],
)
def test_corrupt_serialized_grid_rejected(tmp_path, case, reason):
    path = export_stage(tmp_path, *road())
    ir = json.loads(path.read_text(encoding="utf-8"))
    glb = tmp_path / "collision.glb"
    scene = trimesh.load_scene(glb, process=False)
    mesh = scene.geometry["collision"]
    # Interior cell far from a gate. No corruption changes the bounding box.
    row, col = 5, 2
    assert row not in ir["validation"]["gate_rows"]
    vertex = row * 7 + col
    face = row * 6 + col
    match case:
        case "missing":
            mesh.faces = np.delete(mesh.faces, face, axis=0)
            # Even when the JSON matches the reduced triangle count, the grid has a hole.
            for entry in (
                ir["collision"],
                ir["collision"]["meshes"][0],
                ir["surfaces"][0],
            ):
                entry["triangles"] -= 1
            path.write_text(json.dumps(ir), encoding="utf-8")
        case "overlap":
            mesh.faces[face] = mesh.faces[face + 1]
        case "bridge":
            mesh.faces[face, 1] += 7
        case "split" | "unwelded":
            # Replace a shared vertex on just one face with a private copy.
            copy = mesh.vertices[vertex].copy()
            if case == "split":
                copy[1] += 0.03
            mesh.vertices = np.vstack([mesh.vertices, copy])
            mesh.faces[face, 0] = len(mesh.vertices) - 1
        case "displaced":
            # Topology is still watertight at this vertex. Check it against the
            # original coordinates too, including all non-gate rows.
            mesh.vertices[vertex, 1] += 0.03
    glb.write_bytes(scene.export(file_type="glb", include_normals=False))
    with pytest.raises(ValueError, match=reason):
        validate(path)


@pytest.mark.parametrize("field", ["height", "width", "row", "columns"])
def test_misaligned_gate_rejected(tmp_path, field):
    path = export_stage(tmp_path, *road())
    ir = json.loads(path.read_text(encoding="utf-8"))
    match field:
        case "height":
            ir["gates"][3]["crossing"][1] += 0.03
            ir["centreline"][3][1] += 0.03
        case "width":
            ir["gates"][3]["width"] += 0.03
        case "row":
            ir["validation"]["gate_rows"][3] += 1
        case "columns":
            ir["validation"]["columns"] = 0
    path.write_text(json.dumps(ir), encoding="utf-8")
    with pytest.raises(ValueError):
        validate(path)
