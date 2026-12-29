"""Registration and file isolation for the two-bank and forest review."""

import json
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha


@pytest.fixture
def scenes(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import trackside_study as study

    folder = tmp_path / "prior"
    folder.mkdir()
    target = tmp_path / "new"
    target.mkdir()
    mesh = folder / "grove.bin"
    tex = folder / "grove.png"
    with mesh.open("wb") as f:
        np.eye(3, 8, dtype="<f4").tofile(f)
        np.arange(3, dtype="<u4").tofile(f)
    tex.write_bytes(b"former")
    (target / tex.name).write_bytes(b"current")
    layer = {
        "name": "touge_grove",
        "kind": "vista",
        "file": mesh.name,
        "vertices": 3,
        "indices": 3,
        "sha256": sha(mesh),
        "texture": tex.name,
        "texture_sha256": sha(tex),
    }
    keys = [
        "mesh.npz",
        "road.npz",
        "collision.glb",
        "stage.json",
        "render/vista.glb",
        "render/touge_vista.dds",
        "render/touge_grove.glb",
        "render/touge_grove.dds",
    ]
    prior = {
        "project": "Road",
        "frame": "matched",
        "origin": [1, 2, 3],
        "axes": "ENU",
        "hashes": {k: k for k in keys},
        "meshes": [layer],
    }
    (folder / "index.json").write_text(json.dumps(prior))
    prior["hashes"]["render/touge_grove.glb"] = "revised"
    return study, prior, folder, target


def test_only_former_grove_added_to_current_scene(scenes):
    study, current, prior, out = scenes
    assert study.skyline_study.copy_scene(current, prior, out) == []
    result = study._previous(current, prior, out)
    assert result["name"] == "previous_grove"
    assert result["source"]["render/touge_grove.glb"] == "render/touge_grove.glb"
    assert sha(out / result["file"]) == result["sha256"]
    assert (out / result["texture"]).read_bytes() == b"former"
    assert (out / "grove.png").read_bytes() == b"current"
    with pytest.raises(ValueError, match="new review version"):
        study.export(None, None, None, None, out)


@pytest.mark.parametrize(
    "key",
    [
        "frame",
        "origin",
        "project",
        "axes",
        "collision.glb",
        "render/vista.glb",
        "mesh.npz",
        "road.npz",
        "render/touge_vista.dds",
        "render/touge_grove.glb",
    ],
)
def test_reject_moving_registration_or_unchanged_grove(scenes, key):
    study, current, prior, out = scenes
    if key in current:
        current[key] = "different"
    else:
        current["hashes"][key] = key if key == "render/touge_grove.glb" else "stale"
    with pytest.raises(ValueError, match="common registered"):
        study._previous(current, prior, out)
    assert not (out / "previous_grove.bin").exists()


@pytest.mark.parametrize("file", ["grove.png", "grove.bin"])
def test_corrupted_prior_streams_cannot_replace_current(scenes, file):
    study, current, prior, out = scenes
    (prior / file).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Preview mesh|preview texture"):
        study._previous(current, prior, out)
    assert [p.name for p in out.iterdir()] == ["grove.png"]


def test_matched_bank_study_rejects_moved_plants_or_trees(scenes):
    from integrations.visual_banks import _choice

    study, *_ = scenes
    row = [2, 3, 1.3, 1.2, 1.5, 2, 132, 10.4, 0]
    old = {
        "proposals_sha256": "same",
        "sites": [row],
        "stand": {"stems": [{"position": [1, 2, 3]}]},
    }
    new = {
        **old,
        "sites": [_choice(row)],
        "checks": {"green_banks": {"first": "second"}},
        "stand": {
            "stems": [{"position": [1, 2, 3]}, {"position": [2, 3, 4]}],
            "fringe": {"added": 1},
        },
    }
    assert study._swaps(old, new) == 1
    new["sites"][0][1] += 0.1
    with pytest.raises(ValueError, match="Changed site"):
        study._swaps(old, new)
    new["sites"] = [_choice(row)]
    new["stand"]["stems"][0]["position"][2] += 0.1
    with pytest.raises(ValueError, match="starting trees"):
        study._swaps(old, new)
