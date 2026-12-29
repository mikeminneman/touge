"""Archive matching a scene to a report, without any game data."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import archive_view as av
finally:
    sys.path.pop(0)


def fixture(path):
    report = path / "report.json"
    report.write_text(
        json.dumps(
            {
                "stage": "skyline",
                "checks": {"done": True, "failures": 0},
                "cell": {"visuals": {"triangles_total": 25}},
            }
        )
    )
    source = path / "stage"
    source.mkdir()
    files = {"report": report}
    for name in ("stage.json", "collision.glb"):
        files[name] = path / name
        files[name].write_bytes(name.encode())
    manifest = path / "paths.json"
    manifest.write_text(json.dumps({"report": "report.json", "prepared": "."}))
    mesh = source / "view.bin"
    mesh.write_bytes(b"mesh")
    index = {
        "hashes": {k: av.digest(f) for k, f in files.items()},
        "build": {"triangles": 25},
        "project": "skyline",
        "meshes": [{"file": mesh.name, "sha256": av.digest(mesh)}],
    }
    (source / "index.json").write_text(json.dumps(index))
    return manifest, source


def test_confirmed_private_build_is_immutable_and_does_not_copy_unlisted_files(
    tmp_path,
):
    manifest, source = fixture(tmp_path)
    (source / "old.bin").write_bytes(b"private")
    output = av.archive(manifest, source, 8, tmp_path)
    assert json.loads((output / "index.json").read_bytes())["archive"] == 8
    assert {f.name for f in output.iterdir()} == {"index.json", "view.bin"}
    with pytest.raises(ValueError, match="already exists"):
        av.archive(manifest, source, 8, tmp_path)
    with pytest.raises(ValueError, match="number"):
        av.archive(manifest, source, 0, tmp_path)


@pytest.mark.parametrize("issue", ["mesh", "report", "path"])
def test_reject_mismatch_before_publishing(tmp_path, issue):
    manifest, source = fixture(tmp_path)
    if issue == "mesh":
        (source / "view.bin").write_bytes(b"bad")
    if issue == "report":
        (tmp_path / "collision.glb").write_bytes(b"bad")
    if issue == "path":
        index = source / "index.json"
        index.write_text(index.read_text().replace("view.bin", "../view.bin"))
    with pytest.raises(ValueError):
        av.archive(manifest, source, 9, tmp_path)
    assert not (tmp_path / "skyline/history/b9").exists()


@pytest.mark.parametrize(
    "problem", [None, "missing", "stale", "path", "register", "source", "duplicate"]
)
def test_shared_white_not_owned_by_an_individual_mesh(tmp_path, monkeypatch, problem):
    from integrations import white_finish

    manifest, source = fixture(tmp_path)
    paths = json.loads(manifest.read_bytes())
    paths["white_finish"] = True
    manifest.write_text(json.dumps(paths))
    tile = tmp_path / white_finish.TILE
    tile.parent.mkdir()
    tile.write_bytes(b"synthetic pigment")
    sha = av.digest(tile)
    monkeypatch.setattr(white_finish, "TEXTURE", sha)
    file = source / "touge_white.png"
    file.write_bytes(b"review")
    index = source / "index.json"
    doc = json.loads(index.read_bytes())
    doc["hashes"][white_finish.TILE] = sha
    doc["white_finish"] = {"texture_sha256": sha}
    doc["lining_review"] = {
        "schema": 1,
        "texture": file.name,
        "source_sha256": sha,
        "texture_sha256": av.digest(file),
    }
    if problem == "missing":
        file.unlink()
    if problem == "stale":
        file.write_bytes(b"stale")
    if problem == "path":
        doc["lining_review"]["texture"] = "../other.png"
    if problem == "register":
        del doc["lining_review"]
    if problem == "source":
        tile.write_bytes(b"stale pigment")
    if problem == "duplicate":
        doc["meshes"][0].update(texture=file.name, texture_sha256=av.digest(file))
    index.write_text(json.dumps(doc))
    if problem:
        with pytest.raises(ValueError, match="shared white"):
            av.archive(manifest, source, 38, tmp_path)
        assert not (tmp_path / "skyline/history/b38").exists()
    else:
        output = av.archive(manifest, source, 38, tmp_path)
        assert (output / file.name).read_bytes() == file.read_bytes()
