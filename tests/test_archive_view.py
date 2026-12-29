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
