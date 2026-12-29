"""Terminal Nagao colour requires the actual survey, surface and a new output."""

import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import acr, project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import grove_colour as grove
finally:
    sys.path.pop(0)


def _surface():
    points = np.array(
        [[0.0, 0.0, 0.0], [3.0, 0.0, 0.0], [0.0, 3.0, 0.0], [3.0, 3.0, 0.0]]
    )
    faces = np.array([[0, 1, 2], [2, 1, 3]])
    uv = np.array([[0.1, 0.9], [0.9, 0.9], [0.1, 0.1], [0.9, 0.1]])
    return points, faces, uv


def test_colour_keeps_gaps_and_fine_detail_with_no_new_uvs():
    points, faces, uv = _surface()
    rgb = np.tile([72, 89, 64], (32, 32, 1)).astype("u1")
    rgb[::2, ::2] += 15
    before = [a.copy() for a in (points, faces, uv, rgb)]
    result = grove._colour(points, faces, uv, rgb)
    assert result.dtype == rgb.dtype and result.shape == rgb.shape
    np.testing.assert_array_equal(result, grove._colour(*before))
    assert all(np.array_equal(a, b) for a, b in zip((points, faces, uv, rgb), before))
    assert result[16, 16, 1] >= result[16, 17, 1] + 8
    assert result.mean() < rgb.mean()
    assert (result @ [-0.5, 1, -0.5]).mean() < (rgb @ [-0.5, 1, -0.5]).mean()
    # The same paint on a steep, stretched side gets less crown shading.
    points[2:, 2] += 20
    assert grove._colour(points, faces, uv, rgb).mean() > result.mean() + 4


def test_invalid_surface_rejected():
    points, faces, uv = _surface()
    with pytest.raises(ValueError, match="Folded"):
        grove._fields(points, faces[:, ::-1], uv, 16)
    with pytest.raises(ValueError, match="Degenerate"):
        grove._fields(points * 0, faces, uv, 16)


def _texture(value):
    data = bytearray(174904)
    struct.pack_into("<4s7I", data, 0, b"DDS ", 124, 0xA1007, 512, 512, 131072, 0, 10)
    struct.pack_into("<II4s", data, 76, 32, 4, b"DXT1")
    data[-1] = value
    return bytes(data)


@pytest.fixture
def scene(tmp_path, monkeypatch):
    root = tmp_path / "private"
    (root / "render").mkdir(parents=True)
    survey = tmp_path / "survey"
    survey.mkdir()
    output = tmp_path / "trial" / "canopy.dds"
    output.parent.mkdir()

    # Substitute only the depot bytes and codec. Keep actual receipt, chart
    # and stage checks separate so no remote assets or builder are required.
    for name, key, data in (
        (grove._MESH, "_GLB", b"fixture"),
        (grove._SOURCE, "SOURCE_SHA256", _texture(1)),
        ("render/vista.glb", "_VISTA", b"support"),
    ):
        (root / name).write_bytes(data)
        monkeypatch.setattr(grove, key, project.sha(root / name))
    monkeypatch.setattr(grove.grove_builder, "_geometry", lambda *_: None)
    monkeypatch.setattr(grove, "_pixels", lambda *_: None)
    monkeypatch.setattr(
        grove, "TEXTURE_SHA256", hashlib.sha256(_texture(2)).hexdigest()
    )
    monkeypatch.setattr(
        grove.valley_trial, "_encoder", lambda: lambda p, _: p.write_bytes(_texture(2))
    )

    s = np.arange(5, dtype=float)
    xy = np.c_[s + 20, np.full(5, 40.0)]
    flat = np.zeros(5)
    axis = np.c_[s, flat, flat]
    grid = axis[:, None, :] + np.array([[0, -4, 0], [0, 0, 0], [0, 4, 0]])
    np.savez(
        survey / "mesh.npz",
        station=s,
        vertices=grid,
        centerline=axis,
        widths=flat + 8,
        origin=[20, 40, 6],
        grade=flat,
        bank=flat,
    )
    np.savez(
        survey / "road.npz",
        arc=s,
        xy=xy,
        s=s,
        edges=np.full((5, 2), 4.0),
        z=flat + 6,
        bank=flat,
        crown=flat,
    )
    monkeypatch.setattr(grove, "_GUIDE", hashlib.sha256(xy.astype("<f8")).hexdigest())
    stage = {
        "id": "skyline",
        "sources": {"producer": "Touge"},
        "length_m": 4,
        "coordinates": {
            "origin": {"easting": 20, "northing": 40, "crs": "EPSG:6676"},
            "axes": "x east, y up, z south (metres)",
        },
        "timing": [{"distance": 0, "gate": 0}, {"distance": 4, "gate": 1}],
        "gates": [{"distance": i, "crossing": [i, 6, 0]} for i in (0, 4)],
        "centreline": [[0, 6, 0], [4, 6, 0]],
        "validation": {
            "position_sha256": acr._position_digest(acr._ir(grid, 6)),
            "gate_rows": [0, 4],
            "horizon": {"vista_sha256": grove._VISTA},
            "grove": {
                "glb_sha256": grove._GLB,
                "dds_sha256": grove.SOURCE_SHA256,
                "vista_sha256": grove._VISTA,
                "settings_sha256": grove._SETTINGS,
                "sheets": grove._SHEETS,
                "vertices": 6969,
                "triangles": 12775,
                "leaf_detail": {"strength": 0.73, "layout": "surface"},
                "enabled": True,
                "collision": False,
            },
        },
    }
    (root / "stage.json").write_text(json.dumps(stage))
    return root, survey, output


def test_single_new_file_and_no_overwrite(scene):
    root, survey, output = scene
    files = {
        p: project.sha(p)
        for folder in (root, survey)
        for p in folder.rglob("*")
        if p.is_file()
    }
    assert grove.finish(*scene) is None
    assert list(output.parent.iterdir()) == [output]
    assert output.stat().st_nlink == 1 and output.read_bytes() == _texture(2)
    for dest in (
        output,
        root / grove._SOURCE,
        root / "render/fresh.dds",
        survey / "new.dds",
        output.with_suffix(".jpg"),
    ):
        with pytest.raises(ValueError, match="new DDS"):
            grove.finish(root, survey, dest)
    assert all(project.sha(p) == digest for p, digest in files.items())


@pytest.mark.parametrize(
    "case",
    [
        "disabled",
        "collision",
        "strength",
        "layout",
        "sheets",
        "settings",
        "vertices",
        "mesh",
        "texture",
        "support",
        "origin",
        "gates",
        "axis",
        "positions",
        "survey",
        "guide",
    ],
)
def test_changed_registration_rejected(scene, case, monkeypatch):
    root, survey, output = scene
    stage = root / "stage.json"
    doc = json.loads(stage.read_bytes())
    meta = doc["validation"]
    info = meta["grove"]
    if case == "disabled":
        info["enabled"] = False
    elif case == "collision":
        info["collision"] = True
    elif case == "strength":
        info["leaf_detail"]["strength"] = 0.93
    elif case == "layout":
        info["leaf_detail"]["layout"] = "planar"
    elif case == "sheets":
        info["sheets"].pop("08MF7056")
    elif case == "settings":
        info["settings_sha256"] = "stale"
    elif case == "vertices":
        info["vertices"] -= 1
    elif case == "mesh":
        path = root / grove._MESH
        path.write_bytes(b"replacement")
        info["glb_sha256"] = project.sha(path)
    elif case == "texture":
        path = root / grove._SOURCE
        path.write_bytes(_texture(3))
        info["dds_sha256"] = project.sha(path)
    elif case == "support":
        (root / "render/vista.glb").write_bytes(b"other")
    elif case == "origin":
        doc["coordinates"]["origin"]["northing"] += 0.5
    elif case == "gates":
        doc["gates"][0]["crossing"][1] += 0.1
    elif case == "axis":
        doc["centreline"][1][2] += 0.002
    elif case == "positions":
        meta["position_sha256"] = "other"
    elif case == "survey":
        meta["roadside"] = {"chords": {"survey": {"road.npz": "stale"}}}
    elif case == "guide":
        monkeypatch.setattr(grove, "_GUIDE", "other")
    stage.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        grove.finish(root, survey, output)
    assert not list(output.parent.iterdir())


@pytest.mark.parametrize(
    "case", ["corrupt", "header", "truncated", "interrupted", "changed", "occupied"]
)
def test_failed_encoder_leaves_no_partial_file(scene, monkeypatch, case):
    root, survey, output = scene

    def encode(path, _):
        data = bytearray(_texture(2))
        if case == "corrupt":
            data[-1] += 1
        if case == "header":
            data[56] += 1
            monkeypatch.setattr(
                grove, "TEXTURE_SHA256", hashlib.sha256(data).hexdigest()
            )
        if case == "truncated":
            data.pop()
        path.write_bytes(data)
        if case == "interrupted":
            raise ValueError("Codec failed")
        if case == "changed":
            (survey / "road.npz").write_bytes(b"changed by external writer")
        if case == "occupied":
            output.write_bytes(b"other writer")

    monkeypatch.setattr(grove.valley_trial, "_encoder", lambda: encode)
    with pytest.raises(FileExistsError if case == "occupied" else ValueError):
        grove.finish(root, survey, output)
    if case == "occupied":
        assert list(output.parent.iterdir()) == [output]
        assert output.read_bytes() == b"other writer"
    else:
        assert not list(output.parent.iterdir())


def test_no_fallback_to_nonexclusive_write(scene, monkeypatch):
    def refused(*args):
        raise PermissionError("No hard links")

    monkeypatch.setattr(grove.os, "link", refused)
    with pytest.raises(PermissionError):
        grove.finish(*scene)
    assert not list(scene[2].parent.iterdir())


def test_parent_traversal_cannot_write_to_inputs(scene):
    root, survey, output = scene
    alias = output.parent / ".." / root.name / "render"
    with pytest.raises(ValueError, match="new DDS"):
        grove.finish(root, survey, alias / "new.dds")
    assert not (root / "render/new.dds").exists()


def test_occupied_dangling_name(scene, monkeypatch):
    # Windows developer mode may be off. Simulate a directory entry whose
    # target is absent, with no symlink privilege required.
    output = scene[2]
    exists = grove.os.path.lexists
    monkeypatch.setattr(grove.os.path, "lexists", lambda p: p == output or exists(p))
    assert not output.exists()
    with pytest.raises(ValueError, match="new DDS"):
        grove.finish(*scene)
    assert not list(output.parent.iterdir())
