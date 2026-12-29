"""Offline checks for the standalone authoring exchange. Never start an editor."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import grass_unreal

    return grass_unreal


def field(lab):
    index = {"frame": "here", "origin": [200, 300, 905]}
    angle = 0.25
    q, w = np.sin(angle), np.cos(angle)
    instance = {
        "template": "touge_susuki",
        "transform": {
            "position": [2, 910, -3],
            "rotation": [0, -q, 0, w],
            "scale": [0.9, 0.8, 1.1],
            "matrix": None,
        },
    }
    data = {
        **index,
        "archive": 43,
        "preview": lab.PREVIEW,
        "timed_m": [11200, 11400],
        "count": 1,
        "patches": [[2, 3, 910, 0, 0, q, w, 0.9, 1.1, 0.8]],
        "instances": [instance],
        "instances_sha256": lab.visual_native.digest([instance]),
        "credits": ["fixture"],
    }
    terrain = np.array([[0, 0, 5], [9, 0, 5], [0, 9, 5]], float), np.array([[0, 1, 2]])
    return data, index, np.array([1, 1, 4]), terrain


def test_project_local_axes_and_height(lab):
    data, *inputs = field(lab)
    (pose,), gap = lab._poses(data, *inputs)
    assert gap == 0
    assert pose == [100, -200, 100, *data["patches"][0][3:]]
    from integrations.grass_editor.Scripts import bootstrap

    stub = SimpleNamespace(
        Transform=SimpleNamespace, Vector=lambda *v: v, Quat=lambda *v: v
    )
    t = bootstrap.transform(stub, pose)
    assert (
        t.translation == (100, -200, 100)
        and t.rotation[2] > 0
        and t.scale3d == (0.9, 1.1, 0.8)
    )


@pytest.mark.parametrize(
    "bad", ["old", "stage", "quaternion", "mirror", "axes", "grade", "outside"]
)
def test_reject_wrong_field(lab, bad):
    data, index, origin, terrain = field(lab)
    if bad == "old":
        data["archive"] = 42
    elif bad == "stage":
        data["instances"][0]["transform"]["position"][1] -= 905
    elif bad == "quaternion":
        data["patches"][0][6] = 1.2
    elif bad == "mirror":
        data["patches"][0][7] = -1
    elif bad == "axes":
        data["patches"][0][1] *= -1
    elif bad == "grade":
        terrain[0][:, 2] += 0.11
    else:
        terrain[0][:, 0] += 20
    with pytest.raises(ValueError):
        lab._poses(data, index, origin, terrain)


def test_driver_and_recovery_views_match_grade(lab):
    path = np.array([[0, 0, 0, 0], [100, 100, 0, 10]])
    views = {"timed": list(range(101)), "offsets": [12], "height": [[1.5] * 101]}
    driver = lab._camera(path, views, 50)
    np.testing.assert_allclose(driver["eye"], [50, 1.45, 6.33])
    assert driver["fov"] == 81 and driver["pitch"] == pytest.approx(
        np.degrees(np.arctan(0.1)) - 5
    )
    recovery = lab._camera(path, views, 50, 12)
    np.testing.assert_allclose(recovery["eye"], [50, -12, 8.1])
    assert recovery["yaw"] == -18
    stop = lab._camera(path, views, 50, 12, -150)
    np.testing.assert_allclose(stop["eye"], [50, -12, 8])
    assert stop["yaw"] == -150 and stop["pitch"] == pytest.approx(
        np.degrees(np.arctan(0.1)) - 11
    )
    views["height"][0][50] = None
    with pytest.raises(ValueError, match="ground"):
        lab._camera(path, views, 50, 12)


def test_transverse_bands_close_the_original_road_partition(lab):
    assert "touge_vermilion" in lab.SURFACES
    corners = [[0, 0, 0], [0, 1, 0], [1, 0, 0]]
    road = {
        "pos": corners + [[-1, 0, 0], [1, 1, 0], [0, -1, 0]],
        "indices": [1, 0, 3, 2, 1, 4, 0, 2, 5],
    }
    with pytest.raises(ValueError, match="Missing Minami"):
        lab._check_bands({"road": road}, 1, 3)
    stripe = {"pos": corners.copy(), "indices": [0, 1, 2]}
    layers = {"road": road, "touge_vermilion": stripe}
    lab._check_bands(layers, 1, 3)
    stripe["pos"][1] = [0, 1, 0.01]
    with pytest.raises(ValueError, match="Unpaired"):
        lab._check_bands(layers, 1, 3)


@pytest.fixture
def exchange(lab, tmp_path, monkeypatch):
    from integrations import grass_assets

    data, index, origin, terrain = field(lab)
    lab._write(tmp_path / "field.json", data)
    assets = tmp_path / "assets"
    assets.mkdir()
    levels = {}
    for name, size, channels in (
        ("color", 1024, 4),
        ("normal", 512, 4),
        ("spec", 512, 3),
    ):
        image = np.full((size, size, channels), 125, np.uint8)
        image[0, 0] = 0
        levels[name] = [image]
        Image.fromarray(image).save(assets / (name + ".png"))
    for i in range(3):
        lab._write(assets / f"grass-{i}.json", grass_assets.mesh(i))
    (assets / "grass.glb").write_bytes(grass_assets.glb(grass_assets.mesh(0), levels))
    surface = {"pos": terrain[0].tolist(), "indices": [0, 1, 2], "color": "#123456"}
    layers = dict.fromkeys(lab.SURFACES, surface)
    monkeypatch.setattr(lab, "_survey", lambda _: (index, origin, layers, terrain, []))
    return tmp_path


def test_project_exchange_and_bootstrap_guards(lab, exchange):
    from integrations.grass_editor.Scripts import bootstrap

    project = lab.prepare(exchange)
    scene = lab.verify(project)
    assert scene["triangles"] == [120, 56, 24] and scene["patches"] == 1
    assert scene["credits"] == ["fixture"]
    assert lab._read(project / "Exchange/poses.json")[0][:3] == [100, -200, 100]
    inputs = (project, project / lab.PROJECT, project / "Content")
    bootstrap.check(*inputs, "5.6.1-12345678")
    with pytest.raises(ValueError, match="5.6.1"):
        bootstrap.check(*inputs, "5.6.0-123")
    with pytest.raises(ValueError, match="existing"):
        lab.prepare(exchange)
    (project / "Content/Keep.uasset").write_bytes(b"existing")
    with pytest.raises(ValueError, match="empty"):
        bootstrap.check(*inputs, "5.6.1")
    (project / "Exchange/poses.json").write_text("[]")
    with pytest.raises(ValueError, match="Stale"):
        lab.verify(project)


def test_wrong_atlas_or_glb_fails_before_output(lab, exchange):
    normal = exchange / "assets/normal.png"
    with Image.open(normal) as image:
        pixels = np.array(image)
    pixels[0, 0, 1] = 245
    Image.fromarray(pixels).save(normal)
    with pytest.raises(ValueError, match="GLB"):
        lab.prepare(exchange)
    assert not (exchange / "editor").exists()


def test_engine_version_and_local_commands(lab, tmp_path):
    root = tmp_path / "Epic Games/UE_5.6"
    binary = root / "Engine/Binaries/Win64"
    binary.mkdir(parents=True)
    for name in ("UnrealEditor.exe", "UnrealEditor-Cmd.exe"):
        (binary / name).touch()
    version = root / "Engine/Build/Build.version"
    version.parent.mkdir()
    for patch in (0, 1):
        version.write_text(
            json.dumps({"MajorVersion": 5, "MinorVersion": 6, "PatchVersion": patch})
        )
        assert lab.engine(root) == (binary if patch else None)
    project = tmp_path / "Separate project"
    bootstrap = lab.command(project, binary, "build")
    assert bootstrap[-1] == "-ExecutePythonScript=" + str(
        project / "Scripts/bootstrap.py"
    )
    cook = lab.command(project, binary, "cook")
    assert "-run=Cook" in cook and "-Map=/Game/Minami/L_Minami" in cook
    assert "-TargetPlatform=Windows" in cook and str(project / lab.PROJECT) == cook[1]
    capture = lab.command(project, binary, "capture")
    assert capture[2] == lab.LEVEL and "-RenderOffscreen" in capture
    assert capture[-1] == "-ExecutePythonScript=" + str(
        lab.TEMPLATE / "Scripts/capture.py"
    )
    with pytest.raises(ValueError):
        lab.command(project, binary, "install")
    with pytest.raises(ValueError):
        lab.command(project, None, "build")


def test_runner_does_not_execute_prior_content(lab, exchange, monkeypatch):
    project = lab.prepare(exchange)
    monkeypatch.setattr(lab, "STUDY", exchange)
    monkeypatch.setattr(lab, "engine", lambda _: exchange)
    monkeypatch.setattr(
        lab.subprocess, "Popen", lambda *a, **k: pytest.fail("editor launched")
    )
    (project / "Content/Keep.uasset").touch()
    with pytest.raises(ValueError, match="empty Content"):
        lab.run("build")


def test_reject_blank_duplicate_and_unregistered_studio_renders(lab, tmp_path):
    folder = tmp_path / "Saved/GrassRenders"
    folder.mkdir(parents=True)
    Image.new("RGB", (1280, 720), "black").save(folder / "driver.png")
    with pytest.raises(ValueError, match="blank"):
        lab._renders(tmp_path)
    for name in (*lab.STOPS, "control", "lod0", "lod1", "lod2"):
        Image.new("RGB", (1280, 720), "#aaccee").save(folder / (name + ".png"))
    with pytest.raises(ValueError, match="Duplicate"):
        lab._renders(tmp_path)
    with pytest.raises(ValueError, match="registered"):
        lab.studio_review(tmp_path, {"field_sha256": "wrong"}, tmp_path / "studio")
