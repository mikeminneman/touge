import json

import numpy as np
import pytest

from touge import pass_preview, road


def section(folder):
    folder.mkdir()
    s = np.linspace(0, 100.1, 201)
    samples = {
        "s": 2550 + s * 1.01,
        "arc": s,
        "xy": np.c_[42000 + s, np.full_like(s, -84000)],
        "z": 891 - 0.07 * s,
        "bank": np.full_like(s, 0.05),
        "crown": np.full_like(s, -0.002),
        "width": np.full_like(s, 7.5),
        "edges": np.tile([4.0, 3.5], (len(s), 1)),
        "line": np.tile([3.1, 3.1], (len(s), 1)),
        "flags": (s >= 30) & (s < 31),
    }
    mesh = road.mesh(samples)
    np.savez(folder / "road.npz", **samples)
    np.savez(folder / "mesh.npz", **mesh)
    return mesh


def test_sampled_ride_covers_full_stripe_and_keeps_profile(tmp_path):
    folder, dest = tmp_path / "section", tmp_path / "out"
    mesh = section(folder)
    model = pass_preview.export(folder, dest)
    assert model == json.loads((dest / "index.json").read_text())
    assert [part["kind"] for part in model["meshes"]] == ["road", "paint"]
    path = np.array(model["path"])
    np.testing.assert_allclose(path[[0, -1], 0], [0, 100.1])
    np.testing.assert_allclose(path[[0, -1], 7], [2550, 2651.101])
    np.testing.assert_allclose(path[:, 4:7], np.tile([7.5, -7, 5.1], (len(path), 1)))
    assert len(path) < len(mesh["station"])
    assert model["warnings"][0][0] == pytest.approx(30.03)
    assert model["gutters"] == []
    for part in model["meshes"]:
        file = dest / part["file"]
        assert file.stat().st_size == 32 * part["vertices"] + 4 * part["indices"]
        indices = np.fromfile(file, dtype="<u4", offset=32 * part["vertices"])
        assert indices.max() < part["vertices"]


def test_near_ground_edges_use_pavement_heights(tmp_path):
    folder, dest = tmp_path / "section", tmp_path / "out"
    mesh = section(folder)
    x, y = np.meshgrid(np.arange(102), np.arange(-30, 31))
    ground = np.c_[42000 + x.ravel(), -84000 + y.ravel(), 891 - 0.07 * x.ravel()]
    np.savez(folder / "cloud.npz", p=ground, cls=np.full(len(ground), 2))
    model = pass_preview.export(folder, dest)
    assert model["meshes"][0]["kind"] == "ground"
    first = np.fromfile(dest / "ground.bin", dtype="<f4", count=3)
    np.testing.assert_array_equal(first, mesh["vertices"][0].astype("<f4"))
    again = tmp_path / "repeat"
    pass_preview.export(folder, again)
    for path in dest.iterdir():
        assert path.read_bytes() == (again / path.name).read_bytes()


@pytest.mark.parametrize(("key", "amount"), [("station", 0.2), ("vertices", 0.03)])
def test_stale_or_displaced_mesh_rejected(tmp_path, key, amount):
    folder = tmp_path / "section"
    mesh = section(folder)
    mesh[key][-1] += amount
    np.savez(folder / "mesh.npz", **mesh)
    with pytest.raises(ValueError, match="station frames|disagree"):
        pass_preview.export(folder, tmp_path / "out")


def test_foreign_audit_rejected(tmp_path):
    folder = tmp_path / "section"
    section(folder)
    (folder / "width-audit.json").write_text('{"summary":{"frame":"wrong"}}')
    with pytest.raises(ValueError, match="Stale width"):
        pass_preview.export(folder, tmp_path / "out")


def test_resolved_gutter_centres_use_local_frame_without_touching_mesh(tmp_path):
    folder, dest = tmp_path / "section", tmp_path / "out"
    mesh = section(folder)
    pass_preview.export(folder, dest)
    original = (dest / "road.bin").read_bytes()
    props = {
        "category": "drainage_channel",
        "side": "left",
        "confidence": 0.64,
        "holdout_windows": 8,
        "holdout_dips": 3,
        "samples": [[12, 42012, -83996, 890], [16, 42016, -83996, 889.8]],
    }
    ignored = [{"skip": True}, {"samples": []}, {"category": "guardrail"}]
    scenery = {"features": [{"properties": {**props, **p}} for p in [{}, *ignored]]}
    (folder / "scenery.geojson").write_text(json.dumps(scenery))
    result = pass_preview.export(folder, dest)
    assert (dest / "road.bin").read_bytes() == original
    (run,) = result["gutters"]
    assert run["side"] == "left" and run["confidence"] == 0.64
    assert run["holdout_windows"] == 8 and run["holdout_dips"] == 3
    expected = np.array(props["samples"], dtype=float)
    expected[:, 1:] -= mesh["origin"]
    np.testing.assert_allclose(run["samples"], expected, atol=0.0001)


@pytest.mark.parametrize(
    "change",
    [
        {"frame": "wrong"},
        {"side": "unknown"},
        {"samples": [[2, 1, 1, 1], [1, 1, 1, 1]]},
    ],
)
def test_unregistered_gutter_rejected(change):
    props = {
        "category": "drainage_channel",
        "side": "right",
        "samples": [[0, 1, 1, 1], [1, 1, 1, 1]],
        **change,
    }
    with pytest.raises(ValueError, match="gutter"):
        pass_preview._gutters([{"properties": props}], np.zeros(3), "frame", 3)
