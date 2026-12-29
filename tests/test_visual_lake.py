"""Lake finish controls with synthetic receipts and no game or private source."""

import hashlib
import json

import numpy as np
import pytest

from integrations import visual_lake as lake


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_colour_preserves_the_wind_pattern_and_clamps():
    source = lake.horizon.ripples()
    assert np.array_equal(lake.pixels("source"), source)
    assert lake.PROFILE == "deep"
    assert np.array_equal(lake.pixels(), lake.pixels("deep"))
    assert (
        lake.TEXTURE_SHA256
        == "ca39d52713283e3097a805ceaad1794d1ad61ac738f37f6121f1ebd06191894b"
    )
    for name, offset in [("slate", [15, 34, 29]), ("deep", [22, 50, 50])]:
        pixels = lake.pixels(name)
        assert pixels.dtype == np.uint8 and pixels.shape == (256, 256, 3)
        assert np.array_equal(pixels, np.maximum(0, source.astype(int) - offset))
    with pytest.raises(ValueError, match="Unknown"):
        lake.pixels("unregistered")


def _visual():
    return {
        "sections": [lake.SECTION],
        "materials": [lake.MATERIAL],
        "objects": {
            lake.KEY: f"{lake.TRIANGLES} triangles, {lake.SOURCE} through a MIC",
            lake.LAYER: {
                "profile": "deep",
                "source_sha256": lake.SOURCE_SHA256,
                "texture_sha256": lake.TEXTURE_SHA256,
                "triangles": lake.TRIANGLES,
                "collision_changed": False,
            },
        },
    }


@pytest.fixture
def stage(tmp_path, monkeypatch):
    prepared = tmp_path / "ir" / "stage"
    output = tmp_path / "render"
    (prepared / "render").mkdir(parents=True)
    output.mkdir()
    data = b"a" * lake.SIZE
    tile = b"b" * lake.SIZE
    (prepared / lake.SOURCE).write_bytes(data)
    monkeypatch.setattr(lake, "SOURCE_SHA256", sha(data))
    monkeypatch.setattr(lake, "TEXTURE_SHA256", sha(tile))
    monkeypatch.setattr(
        lake.valley_trial, "_encoder", lambda: lambda p, px: p.write_bytes(tile)
    )
    templates = {"touge_lake_0000": {"acr_strip": {"texture": lake.SOURCE}}}
    instances = [{"id": "a", "template": "touge_lake_0000", "height": 723}]
    payload = json.dumps([templates, instances], sort_keys=True, separators=(",", ":"))
    monkeypatch.setattr(lake, "PLACEMENTS", sha(payload.encode()))
    doc = {
        "id": "skyline",
        "sources": {"producer": "Touge"},
        "validation": {
            "horizon": {
                "water_sha256": sha(data),
                "lake_sha256": lake.SHORE,
                "lake_level_m": 723,
                "water_strips": 306,
            }
        },
        "objects": {"templates": templates, "instances": instances},
    }
    (prepared / "stage.json").write_text(json.dumps(doc), encoding="utf8")
    return prepared, output


def test_unchanged_ir_and_exclusive_deterministic_sidecar(stage):
    prepared, output = stage
    source = prepared / lake.SOURCE
    snapshot = source.read_bytes()
    tile = lake.write_tile(output, prepared=prepared)
    assert tile == output / "touge_lake_finish.dds" and tile.stat().st_nlink == 1
    assert sha(tile.read_bytes()) == lake.TEXTURE_SHA256
    lake.verify(_visual(), prepared=prepared)
    with pytest.raises(ValueError, match="new lake"):
        lake.write_tile(output)
    with pytest.raises(ValueError, match="prepared stage"):
        lake.write_tile(prepared / "render")
    assert source.read_bytes() == snapshot
    assert list(source.parent.iterdir()) == [source]
    tile.write_bytes(snapshot)
    with pytest.raises(ValueError, match="DDS"):
        lake.verify(_visual(), prepared=prepared)


@pytest.mark.parametrize(
    "change", ["source", "counter", "transform", "secondary", "header", "won_race"]
)
def test_stale_control_or_encoding_is_rejected(stage, monkeypatch, change):
    prepared, output = stage
    stage_file = prepared / "stage.json"
    doc = json.loads(stage_file.read_bytes())
    if change == "source":
        (prepared / lake.SOURCE).write_bytes(b"a" * (lake.SIZE - 1))
    if change == "counter":
        doc["validation"]["horizon"]["water_strips"] -= 1
    if change == "transform":
        doc["objects"]["instances"][0]["height"] += 1
    if change == "secondary":
        doc["objects"]["templates"]["other"] = {"acr_strip": {"texture": lake.SOURCE}}
    stage_file.write_text(json.dumps(doc), encoding="utf8")

    def encode(path, _):
        if change == "header":
            path.write_bytes(b"c" * lake.SIZE)
        elif change == "won_race":
            (output / lake.TILE).write_bytes(b"keep")
            path.write_bytes(b"b" * lake.SIZE)
        else:
            pytest.fail("Encoder called with stale input")

    monkeypatch.setattr(lake.valley_trial, "_encoder", lambda: encode)
    with pytest.raises(FileExistsError if change == "won_race" else ValueError):
        lake.write_tile(output, prepared=prepared)
    if change == "won_race":
        assert (output / lake.TILE).read_bytes() == b"keep"
    else:
        assert not list(output.iterdir())


def test_native_binding_is_pinned_once_and_preserves_the_original_key(monkeypatch):
    source = "var file = StripFile(ir, rel);\n        }\n    }\n"
    monkeypatch.setattr(lake, "STRIPS_SHA256", sha(source.encode()))
    text = lake.adapt(source)
    assert text.count(lake.TILE) == 1
    assert text.index(lake.SOURCE_SHA256) < text.index("file = replacement;")
    assert text.index(lake.TEXTURE_SHA256) < text.index("file = replacement;")
    assert 'Path.Combine(ir.Dir, "..", "..", "render",' in text
    assert "s.Idx.Count != 3672" in text
    assert lake.KEY in text and "s.Collision" in text
    for invalid in [source + " ", text]:
        with pytest.raises(ValueError, match="strip builder"):
            lake.adapt(invalid)
    duplicate = source + source
    monkeypatch.setattr(lake, "STRIPS_SHA256", sha(duplicate.encode()))
    with pytest.raises(ValueError, match="hook"):
        lake.adapt(duplicate)


def test_receipt_cannot_replace_the_strip_or_allow_a_stale_mic():
    lake.verify(_visual())
    for k, v in [
        ("profile", "slate"),
        (
            "texture_sha256",
            "7e994bd8d694e9b20426906407e0978d215c183df2d8ba46b36490a7893d09de",
        ),
        ("source_sha256", "wrong"),
        ("texture_sha256", "wrong"),
        ("triangles", 1223),
        ("collision_changed", True),
    ]:
        visual = _visual()
        visual["objects"][lake.LAYER][k] = v
        with pytest.raises(ValueError, match="finish"):
            lake.verify(visual)
    for partial in [
        {"objects": {}},
        {"materials": ["unrelated"]},
        {"sections": [lake.SECTION] * 2, "materials": [lake.MATERIAL] * 2},
        {"objects": {**_visual()["objects"], lake.KEY: "flat"}},
    ]:
        with pytest.raises(ValueError, match="finish"):
            lake.verify(_visual() | partial)
