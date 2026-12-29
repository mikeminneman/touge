"""Budget, repeatability and registration guards for the five original strip maps."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from touge.project import sha


@pytest.fixture
def finish(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import visual_finish

    return visual_finish


@pytest.mark.parametrize("profile", ["weathered", "compact"])
def test_original_maps_are_repeatable_and_share_the_existing_slot_budget(
    finish, profile
):
    assert set(finish.ROLES) == {"blocks", "cap", "curb", "cable", "post"}
    maps = {key: finish.albedo(key, profile) for key in finish.ROLES}
    for key, a in maps.items():
        side = (256 if key == "blocks" else 128) // (2 if profile == "compact" else 1)
        assert a.shape == (side, side, 3) and a.dtype == np.uint8
        np.testing.assert_array_equal(a, finish.albedo(key, profile))
        assert a.min() > 0 and a.max() < 255
    # Keep wire colour near neutral. The head is below V=0 and dirt is at the foot.
    cable = maps["cable"].mean(axis=(0, 1))
    assert np.ptp(cable) < 6 and 75 < cable.mean() < 90
    post = maps["post"].mean(axis=(1, 2))
    n = len(post)
    assert post[n // 3] > post[round(n * 0.05)] + 28
    assert post[n // 3] > post[-4] + 30
    face = maps["blocks"].mean(axis=2)
    n = len(face)
    for u in (0.125, 0.625):
        assert face[int(0.79 * n), int(u * n)] < face.mean() - 20
    assert face[: n // 2].mean() > face[-n // 9 :].mean() + 5
    assert (abs(face[:, 0] - face[:, -1])).mean() < 9


def test_reject_unknown_roles_without_overriding_existing_beams(finish):
    with pytest.raises(ValueError):
        finish.albedo("beam", "weathered")
    with pytest.raises(ValueError):
        finish.albedo("post", "lean")


@pytest.fixture
def registered(finish, tmp_path, monkeypatch):
    from integrations import finish_study as study

    # Synthetic lossless streams exercise registration without the private DDS tool.
    def encode(path, rgb):
        Image.fromarray(rgb).save(path, format="PNG")

    monkeypatch.setattr(study.valley_trial, "_encoder", lambda: encode)
    colors = {
        k: np.full((8, 8, 3), i + 80, np.uint8) for i, k in enumerate(finish.ROLES)
    }
    monkeypatch.setattr(study, "_masters", lambda: colors)
    monkeypatch.setattr(
        finish,
        "albedo",
        lambda role, profile: colors[role] + (5 if profile == "compact" else 10),
    )
    base = tmp_path / "base"
    scene = tmp_path / "scene"
    (base / "render").mkdir(parents=True)
    scene.mkdir()
    (base / "stage.json").write_bytes(b"stage")
    layers = []
    for role, field in colors.items():
        name = "touge_side_" + role
        encode(base / "render" / (name + ".dds"), field)
        encode(scene / (name + ".png"), field)
        layers.append({"name": name, "texture": name + ".png"})
    output = tmp_path / "trial"
    report = study.generate(base, output)
    assert report == json.loads((output / "finish.json").read_bytes())
    return study, base, output, scene, layers


def test_finish_export_verifies_all_baseline_and_trial_slots(registered):
    study, base, output, scene, layers = registered
    result = study.attach(base, output, scene, layers)
    assert set(result["versions"]) == {"weathered", "compact"}
    for version in result["versions"].values():
        assert set(version["maps"]) == {x["name"] for x in layers}
        for m in version["maps"].values():
            assert sha(scene / m["file"]) == m["sha256"]
    with pytest.raises(ValueError, match="new finish"):
        study.generate(base, output)


@pytest.mark.parametrize(
    "invalid", ["strip", "stage", "preview", "report", "baseline", "trial"]
)
def test_mismatches_stop_publication(registered, invalid):
    study, base, output, scene, layers = registered
    if invalid == "strip":
        layers.pop()
    if invalid == "stage":
        (base / "stage.json").write_bytes(b"different")
    if invalid == "preview":
        (scene / layers[0]["texture"]).write_bytes(
            (scene / layers[1]["texture"]).read_bytes()
        )
    if invalid == "report":
        path = output / "finish.json"
        report = json.loads(path.read_bytes())
        report["profiles"]["compact"]["bytes"] = 1
        path.write_text(json.dumps(report))
    if invalid == "baseline":
        (base / "render/touge_side_cable.dds").write_bytes(b"stale control")
    if invalid == "trial":
        (output / "compact/touge_side_blocks.dds").write_bytes(b"stale trial")
    with pytest.raises(ValueError):
        study.attach(base, output, scene, layers)


@pytest.mark.parametrize("profile", ["weathered", "compact"])
def test_artist_treatment_uses_each_original_slot(finish, profile):
    from integrations import roadside

    assigned = roadside._finishes(profile, {k: 1 for k in (*finish.ROLES, "beam")})
    assert set(assigned) == set(finish.ROLES)
    for role, pixels in assigned.items():
        np.testing.assert_array_equal(pixels, finish.albedo(role, profile))
    with pytest.raises(ValueError, match="five active"):
        roadside._finishes(profile, {"blocks": 1, "cap": 1})


def test_original_wall_options_keep_their_slots(finish):
    from integrations import roadside

    totals = {k: 1 for k in finish.ROLES}
    assert not roadside._finishes("source", totals)
    for kind in ("lean", "balanced"):
        assert set(roadside._finishes(kind, totals)) == {"cap", "blocks"}
    with pytest.raises(ValueError, match="Unknown wall finish"):
        roadside._finishes("typo", totals)
