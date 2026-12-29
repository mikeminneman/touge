"""Synthetic survey, preview and GLBs for the offline Skyline comparison."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

from touge import horizon, visual_relief


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import skyline_study

    return skyline_study


def test_culling_groups_preserve_winding_order_and_bound_whole_triangles(study):
    xyz = np.array([[0, 0, 0], [205, 0, 12], [0, 1, -20]], dtype="<f4")
    vertices = np.vstack((xyz, xyz - [300, 400, 0]))
    # Two alternating triangles per cell, including one spanning a cell boundary.
    order = np.array([[0, 1, 2], [3, 4, 5], [2, 0, 1], [4, 5, 3]], dtype="<u4")
    faces = np.tile(order, (2250, 1))
    grouped, ranges = study.batches(vertices, faces)
    np.testing.assert_array_equal(grouped, np.vstack((faces[1::2], faces[::2])))
    assert len(ranges) == 2
    cursor = 0
    for first, count, x, y, z, r in ranges:
        assert first == cursor and count == faces.size // 2
        cursor += count
        points = vertices[grouped.ravel()[first:cursor]]
        assert np.max(np.linalg.norm(points - [x, y, z], axis=1)) <= r
    assert cursor == faces.size
    small, ranges = study.batches(vertices, order)
    np.testing.assert_array_equal(small, order)
    assert len(ranges) == 1
    with pytest.raises(ValueError, match="Invalid preview"):
        study.batches(vertices, np.array([0, 1, len(vertices)], dtype="<u4"))
    vertices[1, 2] = np.nan
    with pytest.raises(ValueError, match="Invalid preview"):
        study.batches(vertices, order)


def save(file, data):
    file.write_text(json.dumps(data), encoding="utf8")


def vista(folder, shift=None, relief=None):
    # A square survey, two interior faces and a ring of eight exterior faces.
    xy = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], float)
    xy = np.vstack((xy, xy * 3))
    xyz = np.c_[xy[:, 0], np.full(len(xy), 900.0), -xy[:, 1]]
    faces = [[0, 1, 2], [0, 2, 3]]
    for i in range(4):
        j = (i + 1) % 4
        faces.extend([[j, i, i + 4], [j, i + 4, j + 4]])
    if shift == "rim":
        xyz[0, 1] += 0.25
    if shift == "core":
        xyz[5, 1] += 0.25
    uv = (
        visual_relief.uv(xy, relief)
        if relief
        else horizon.colour_uv(xy, np.zeros(2), 3)
    )
    if shift == "uv":
        uv[4, 0] += 0.01
    visual = trimesh.visual.TextureVisuals(uv=uv * [1, -1] + [0, 1])
    mesh = trimesh.Trimesh(xyz, faces, visual=visual, process=False)
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name="vista")
    (folder / "vista.glb").write_bytes(scene.export(file_type="glb"))


@pytest.fixture
def sample(study, tmp_path):
    sha = study.preview.sha
    prepared, survey, baseline, trial, out, plants = [
        tmp_path / name
        for name in ("prepared", "survey", "preview", "trial", "out", "plants")
    ]
    render = prepared / "render"
    control, lean = trial / "control", trial / "lean"
    for p in (render, survey, baseline, control, lean, plants):
        p.mkdir(parents=True)
    origin = [321, 456, 900]
    stations = [0, 3, 11, 15]
    np.savez(
        survey / "mesh.npz",
        origin=origin,
        centerline=[[0, -d, d / 10] for d in stations],
    )
    (prepared / "collision.glb").write_bytes(b"collision")
    vista(render)
    Image.new("RGB", (4, 4), (120, 137, 160)).save(render / "touge_vista.dds")
    for name in ("vista.glb", "touge_vista.dds"):
        shutil.copyfile(render / name, control / name)
    relief = {
        "center_en_m": [0, 0],
        "core_span_m": 6,
        "west_m": 5,
        "north_m": 5,
        "band": 0.2,
        "core_faces": 10,
    }
    vista(lean, relief=relief)
    Image.new("RGB", (4, 4), (125, 136, 151)).save(lean / "touge_vista.dds")
    profiles = {
        p.name: {
            "mesh_sha256": sha(p / "vista.glb"),
            "albedo_sha256": sha(p / "touge_vista.dds"),
        }
        for p in (control, lean)
    }
    profiles["lean"]["relief"] = relief
    region = {
        "rim_vertices": 4,
        "span_m": 6,
        "lake_sha256": "lake",
        "vista_sha256": profiles["control"]["mesh_sha256"],
        "albedo_sha256": profiles["control"]["albedo_sha256"],
    }
    stage = {
        "id": "pass",
        "length_m": 8,
        "coordinates": {
            "axes": "x east, y up, z south (metres)",
            "origin": {"crs": "EPSG:6676", "easting": 321, "northing": 456},
        },
        "gates": [{"distance": d, "crossing": [0, 900 + d / 10, d]} for d in stations],
        "timing": [{"gate": 1, "distance": 3}, {"gate": 2, "distance": 11}],
        "validation": {"gate_rows": list(range(4)), "horizon": region},
    }
    save(prepared / "stage.json", stage)
    hashes = {name: sha(prepared / name) for name in ("stage.json", "collision.glb")}
    hashes.update(
        {
            "mesh.npz": sha(survey / "mesh.npz"),
            "tree-review.json": "trees",
            "scenery.geojson": "scenery",
        }
    )
    index = {
        "axes": "ENU",
        "project": "pass",
        "frame": "pass-frame",
        "origin": origin,
        "length": 8,
        "hashes": hashes,
    }
    vertices, indices = study.preview.packed(
        np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]]), np.array([[0, 1, 2]])
    )
    road = study.write_mesh(
        baseline, {"kind": "road", "file": "road.bin"}, vertices, indices
    )
    save(baseline / "index.json", {**index, "meshes": [road, {"kind": "vista"}]})
    report = {
        "profiles": profiles,
        "stage": "pass",
        "stage_sha256": hashes["stage.json"],
        "collision_sha256": hashes["collision.glb"],
        "lake_sha256": "lake",
        "credit": "synthetic",
    }
    save(trial / "report.json", report)
    sites = [[3, 4, 5, 1, 2, 1, 99], [1 / 3, 0, 0, 0.4, 0.6, 0, 78]]
    for profile, count in (("lean", 1), ("mixed", 2)):
        save(
            plants / (profile + ".json"),
            {
                **index,
                "sites": sites[:count],
                "hashes": {**hashes, "index.json": sha(baseline / "index.json")},
            },
        )
    return prepared, survey, baseline, trial, out, plants


def test_export_preserves_full_survey_clock_outer_faces_and_nested_sites(study, sample):
    _, _, baseline, _, out, _ = sample
    result = study.export(*sample)
    assert result == json.loads((out / "index.json").read_bytes())
    assert (result["clockStart"], result["length"], result["total"]) == (3, 8, 15)
    assert result["pathRows"] == 4 and result["pathSha256"] == study.preview.sha(
        out / "path.bin"
    )
    path = np.fromfile(out / "path.bin", "<f4").reshape(-1, 4)
    np.testing.assert_allclose(
        path, [[0, 0, 0, 0], [3, 0, -3, 0.3], [11, 0, -11, 1.1], [15, 0, -15, 1.5]]
    )
    assert (baseline / "road.bin").read_bytes() == (out / "road.bin").read_bytes()
    road, *ridges = result["meshes"]
    assert road["kind"] == "road" and {m["profile"] for m in ridges} == {
        "control",
        "lean",
    }
    for layer in ridges:
        assert layer["indices"] == 24 and layer["vertices"] == 8
        assert layer["sha256"] == study.preview.sha(out / layer["file"])
        assert layer["texture_sha256"] == study.preview.sha(out / layer["texture"])
    plants = result["plants"]
    assert (plants["lean"], plants["mixed"]) == (1, 2)
    rows = np.fromfile(out / plants["file"], "<f8").reshape(-1, 8)
    np.testing.assert_array_equal(
        rows, [[1 / 3, 0, 0, 0.4, 0.6, 0, 78, 0], [3, 4, 5, 1, 2, 1, 99, 1]]
    )


@pytest.mark.parametrize(
    ("shift", "message"),
    [("rim", "Shifted survey"), ("core", "inside original"), ("uv", "misregistered")],
)
def test_new_trial_hash_cannot_hide_registration_errors(study, sample, shift, message):
    trial = sample[3]
    report = json.loads((trial / "report.json").read_bytes())
    lean = report["profiles"]["lean"]
    vista(trial / "lean", shift, lean["relief"])
    lean["mesh_sha256"] = study.preview.sha(trial / "lean/vista.glb")
    save(trial / "report.json", report)
    with pytest.raises(ValueError, match=message):
        study.export(*sample)
    assert not (sample[4] / "index.json").exists()


@pytest.mark.parametrize(
    ("folder", "name", "message"),
    [
        (0, "collision.glb", "single registered"),
        (1, "mesh.npz", "single registered"),
        (2, "road.bin", "Preview mesh"),
        (3, "lean/touge_vista.dds", "Relief trial"),
        (0, "render/vista.glb", "Different prepared"),
    ],
)
def test_stale_inputs_never_publish_an_index(study, sample, folder, name, message):
    (sample[folder] / name).write_bytes(b"stale")
    with pytest.raises(ValueError, match=message):
        study.export(*sample)
    assert not (sample[4] / "index.json").exists()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("origin", "vegetation frame"),
        ("tree-review.json", "vegetation frame"),
        ("index.json", "planting surface"),
        ("duplicate", "Duplicate"),
        ("seed", "nested"),
    ],
)
def test_rejects_misregistered_or_non_nested_vegetation(study, sample, change, message):
    path = sample[5] / "mixed.json"
    data = json.loads(path.read_bytes())
    if change == "origin":
        data["origin"][2] += 0.01
    elif change == "duplicate":
        data["sites"].append(data["sites"][0])
    elif change == "seed":
        data["sites"][0][-1] += 1
    else:
        data["hashes"][change] = "stale"
    save(path, data)
    with pytest.raises(ValueError, match=message):
        study.export(*sample)
    assert not (sample[4] / "index.json").exists()
