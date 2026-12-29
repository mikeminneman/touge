"""Exercise the comparison handoff without any game data or survey files."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import visual_demo

    names = ("touge_vista", "touge_side_blocks", "touge_side_cap")
    versions = {}
    for profile in ("source", "lean", "balanced"):
        folder = tmp_path / profile
        folder.mkdir()
        paths = dict.fromkeys(("source", "report", "prepared"), str(folder))
        (tmp_path / f"{profile}.json").write_text(json.dumps(paths))
        textures = {}
        for name, width in zip(
            names,
            (1024, 256, 128) if profile == "lean" else (2048, 512, 128),
            strict=True,
        ):
            key = "balanced" if profile == "lean" and width == 128 else profile
            textures[f"render/{name}.dds"] = {
                "width": width,
                "height": width,
                "packed_match": True,
                "sha256": name + key,
            }
        meta = {"horizon": {"albedo_sha256": profile}, "roadside": {}}
        if profile != "source":
            meta["horizon"]["ridge_profile"] = profile
            meta["roadside"]["wall_profile"] = profile
        (folder / "stage.json").write_text(json.dumps({"validation": meta}))
        (folder / "collision.glb").write_bytes(b"fixed")
        versions[profile] = {
            "textures": textures,
            "prepared_files": {"stage.json": 12, "collision.glb": 5},
            "builder": {"sections": 4},
        }

    def preview(manifest, output):
        output.mkdir()
        stage = manifest.parent / manifest.stem / "stage.json"
        hashes = {
            "stage.json": visual_demo.stage_preview.sha(stage),
            "report": manifest.stem,
        }
        meshes = []
        for file, texture in versions[manifest.stem]["textures"].items():
            hashes[file] = texture["sha256"]
            name = Path(file).stem
            png = texture["sha256"] + "_png"
            (output / (name + ".png")).write_bytes(png.encode())
            meshes.append(
                {"name": name, "texture": name + ".png", "texture_sha256": png}
            )
        index = {"hashes": hashes, "meshes": meshes}
        (output / "road.bin").write_bytes(b"mesh")
        (output / "index.json").write_text(json.dumps(index))
        versions[manifest.stem]["expected"] = sum(
            f.stat().st_size for f in output.iterdir()
        )
        return index

    monkeypatch.setattr(visual_demo.stage_preview, "export", preview)
    monkeypatch.setattr(
        visual_demo.visual_cost, "audit", lambda p: versions[p.stem].copy()
    )
    return visual_demo, versions


def test_one_mesh_and_three_isolated_sizes(demo, tmp_path):
    module, versions = demo
    out = tmp_path / "v1"
    module.export(tmp_path, out)
    comparison = json.loads((out / "comparison.json").read_bytes())
    assert comparison.keys() == versions.keys()
    assert len(list(out.glob("*.bin"))) == 1
    assert len(list(out.glob("*.png"))) == 9
    assert comparison["source"]["overrides"] == {}
    assert (
        "texture_sha256" in json.loads((out / "index.json").read_bytes())["meshes"][0]
    )
    for name, item in comparison.items():
        assert item["preview_bytes"] == versions[name]["expected"]
        assert len(item["overrides"]) == (0 if name == "source" else 3)
        for role, filename in item["overrides"].items():
            assert filename == f"{name}_{role}.png"
            assert (out / filename).read_bytes() != (out / (role + ".png")).read_bytes()
    with pytest.raises(FileExistsError):
        module.export(tmp_path, out)


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("profile", "profile"),
        ("geometry", "shared assets"),
        ("resolution", "Unexpected lean"),
        ("payload", "Unchanged balanced"),
        ("cap", "Coping"),
    ],
)
def test_reject_mixed_versions_before_publishing(demo, tmp_path, defect, message):
    module, versions = demo
    lean = versions["lean"]["textures"]
    if defect == "profile":
        stage = tmp_path / "balanced/stage.json"
        stage.write_text(
            stage.read_text().replace(
                '"wall_profile": "balanced"', '"wall_profile": "lean"'
            )
        )
    elif defect == "geometry":
        (tmp_path / "lean/collision.glb").write_bytes(b"other")
    elif defect == "resolution":
        lean["render/touge_vista.dds"]["width"] = 2048
    elif defect == "payload":
        asset = "render/touge_side_blocks.dds"
        versions["balanced"]["textures"][asset] = versions["source"]["textures"][asset]
    elif defect == "cap":
        lean["render/touge_side_cap.dds"]["sha256"] = "other"
    with pytest.raises(ValueError, match=message):
        module.export(tmp_path, tmp_path / "v1")
    assert not (tmp_path / "v1").exists()
