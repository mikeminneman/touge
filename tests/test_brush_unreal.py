"""Offline input and readback guards. No Unreal Editor or installed game."""

from pathlib import Path

import pytest


@pytest.fixture
def importer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_unreal

    return brush_unreal


def test_authorized_source_is_the_generated_near_bamboo(importer, tmp_path):
    from integrations import brush_assets, brush_grasses

    file = tmp_path / "bamboo-0-0.glb"
    geometry = brush_grasses.build("bamboo", 0, 0)
    binary = brush_assets.glb("bamboo", *geometry)
    file.write_bytes(binary)
    assert importer.check_source(file) == file.resolve()
    with pytest.raises(ValueError, match="absolute"):
        importer.check_source(file.name)
    other = tmp_path / "bamboo-0-1.glb"
    other.write_bytes(binary)
    with pytest.raises(ValueError, match="absolute"):
        importer.check_source(other)
    file.write_bytes(binary[:-1] + bytes([binary[-1] ^ 1]))
    with pytest.raises(ValueError, match="changed"):
        importer.check_source(file)


def test_disposable_project_must_match_the_editor_and_be_empty(importer, tmp_path):
    project = tmp_path / "TougeBrushLab.uproject"
    project.write_text("{}")
    content = tmp_path / "Content"
    dev = content / "Developers" / "Local"
    dev.mkdir(parents=True)
    guard = importer.check_project
    version = "5.6.1-12345678+++UE5+Release-5.6"
    assert guard(project, project, content, version) == content.resolve()
    for other, root, engine in [
        (project, content, "5.5.2"),
        (tmp_path / "Other.uproject", content, version),
        (project, tmp_path, version),
    ]:
        with pytest.raises(ValueError):
            guard(project, other, root, engine)
    (content / "TougeBrush").mkdir()
    with pytest.raises(ValueError, match="empty"):
        guard(project, project, content, version)
    (content / "TougeBrush").rmdir()
    old = dev / "Keep.uasset"
    old.write_bytes(b"existing")
    with pytest.raises(ValueError, match="empty"):
        guard(project, project, content, version)
    assert old.read_bytes() == b"existing"


def dimensions():
    return {
        "triangles": 2912,
        "vertices": 4060,
        "sections": 1,
        "lods": 1,
        "vertex_colors": True,
        "low": (-60.893, -56.924, 0),
        "high": (77.476, 75.777, 166.453),
    }


def test_glb_centimetre_basis_and_split_normals(importer):
    importer.check_geometry(**dimensions())
    importer.check_geometry(
        **{
            **dimensions(),
            "vertices": 8736,
            "low": (-75.777, -60.893, 0),
            "high": (56.924, 77.476, 166.453),
        }
    )


@pytest.mark.parametrize(
    "change",
    [
        {"triangles": 2911},
        {"vertices": 4059},
        {"vertices": 8737},
        {"vertex_colors": False},
        {"sections": 2},
        {"lods": 2},
        {"low": (-60.893, -56.924, 1)},
        {"high": (77.476, 75.777, 1.66453)},
        {"high": (77.476, 75.777, float("nan"))},
    ],
)
def test_reject_wrong_mesh_colour_scale_or_pivot(importer, change):
    with pytest.raises(ValueError):
        importer.check_geometry(**{**dimensions(), **change})
