"""Release comparisons keep original meshes, vegetation and valley in one frame."""

import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import verge_demo

    base = tmp_path / "v1"
    base.mkdir()
    body = b"test"
    sha = hashlib.sha256(body).hexdigest()
    (base / "land.bin").write_bytes(body)
    image = Image.new("RGB", (1024, 1024))
    image.save(base / "lean.png")
    index = {
        "meshes": [{"sha256": sha, "file": "land.bin"}],
        "hashes": {"mesh.npz": sha},
        "length": 15,
    }
    (base / "index.json").write_text(json.dumps(index))
    lean = {"stage_ucas_sha256": sha, "overrides": {"touge_vista": "lean.png"}}
    (base / "comparison.json").write_text(json.dumps({"lean": lean}))
    valley = tmp_path / "material"
    valley.mkdir()
    image.putpixel((407, 763), (88, 109, 97))
    image.putpixel((411, 770), (91, 102, 99))
    image.save(valley / "relief.png")
    report = {
        "control_match": True,
        "control_png_sha256": verge_demo.digest(base / "lean.png"),
        "png_sha256": verge_demo.digest(valley / "relief.png"),
    }
    (valley / "relief.json").write_text(json.dumps(report))
    monkeypatch.setattr(
        verge_demo.verge_sites, "generate", lambda *a, seed: {"stats": {}, "seed": seed}
    )
    return verge_demo.export, base, valley


def test_existing_sets_are_immutable_and_replay_is_exact(bundle, tmp_path):
    export, base, valley = bundle
    out, replay = tmp_path / "out", tmp_path / "replay"
    export(base, base, out, valley=valley)
    with pytest.raises(FileExistsError):
        export(base, base, out, valley=valley)
    export(base, base, replay, valley=valley)
    assert json.loads((out / "sites.json").read_bytes())["valley"]["rect"] == [
        407,
        763,
        5,
        8,
    ]
    for file in ["sites.json", "relief.bin"]:
        assert (out / file).read_bytes() == (replay / file).read_bytes()


@pytest.mark.parametrize("changed", ["land.bin", "lean.png", "relief.png"])
def test_fail_before_publishing_stale_control_or_trial(bundle, tmp_path, changed):
    export, base, valley = bundle
    out = tmp_path / "out"
    ((valley if changed == "relief.png" else base) / changed).write_bytes(b"altered")
    with pytest.raises(ValueError):
        export(base, base, out, valley=valley)
    assert not out.exists()
