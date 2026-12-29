"""Small independent controls for the optional paint-only comparison."""

import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import visual_cost
from integrations import white_finish as white
from scripts import compare_stages


def test_original_tiled_pigment():
    plate = white.texture()
    assert plate.shape == (128, 128, 3)
    assert plate.dtype == np.uint8
    assert hashlib.sha256(plate).hexdigest() == white.PIXELS
    assert np.all((plate >= 151) & (plate <= 211))
    for axis in (0, 1):
        variation = np.abs(plate.astype(int) - np.roll(plate, 1, axis))
        assert np.take(variation, 0, axis).mean() < 1.3 * variation.mean()
    assert np.array_equal(plate, white.texture())


def _chain(side, value):
    """Synthetic test blocks, containing no game data."""
    header = bytearray(128)
    header[:4] = b"DDS "
    header[84:88] = b"DXT1"
    struct.pack_into("<II8xI", header, 12, side, side, side.bit_length())
    inline = struct.pack("<4I8s2I", side, side, 1, 8, b"PF_DXT1", 0, side.bit_length())
    for idx in range(side.bit_length()):
        w = side >> idx
        blob = bytes([value]) * max(1, w // 4) ** 2 * 8
        header.extend(blob)
        inline += struct.pack("<I", idx) + blob + struct.pack("<III", w, w, 1)
    return header, inline


def _write(file, data):
    file.write_text(json.dumps(data), encoding="utf8")


@pytest.fixture
def pair(tmp_path, monkeypatch):
    ref = tmp_path / "control/paths.json"
    ref.parent.mkdir()
    stage = ref.parent / "ir"
    (stage / "render").mkdir(parents=True)
    (stage / "collision.glb").write_bytes(b"physical")
    (stage / "render/touge_surface.glb").write_bytes(b"display")
    vista, inline = _chain(4, 3)
    (stage / "render/touge_vista.dds").write_bytes(vista)
    view = sha(stage / "render/touge_vista.dds")
    _write(
        stage / "stage.json",
        {"id": "road", "validation": {"horizon": {"albedo_sha256": view}}},
    )
    base = tmp_path / "base.toml"
    base.write_text("seed = 11", encoding="utf8")
    options = {
        k: str(base)
        for k in (
            "objects",
            "pacenote_map",
            "visuals",
            "visuals_native_ground",
            "scenery",
            "sky",
        )
    }
    section = {
        "name": white.SECTION,
        "look": "original",
        "tile_m": 2,
        "triangles": 13,
        "relief": True,
        "uv": "box: 13 triangles on the plan plane, 0 on X, 0 on Y; 30 -> 30 vertices, repeat 2 m",
    }
    section["class"] = "lining_paint"
    visual = {
        "sections": [white.SECTION, "vista"],
        "materials": [white.SLOT, "MI_touge_vista"],
        "native_ground": {
            "config": str(base),
            "sections": [section],
            "relief": {"maps": {"original": {"orm": "O", "normal": "N"}}},
        },
        "touge_approach_paint": {"output_paint": 13},
        "vista": {"uv": "TEXCOORD_0", "triangles": 1, "albedo_sha256": view},
        "triangles_total": 14,
        "export_bytes": "0 -> 200",
        "objects": {
            "by_reference": {"meshes": {}, "instances": 0, "components": 0, "bytes": 0},
            "decor_instances": 0,
            "decor_triangles": 0,
        },
    }
    doc = {
        "stage": "road",
        "checks": {"done": True, "fail": [], "failures": 0},
        "cell": {"visuals": visual},
        "placement": {"theta": 44},
        "tables": {"pacenotes": {"rows": 10}},
        "options": dict(options, additive=True, package_root="/Game/Road"),
        "baked": {"uexp_bytes": "1 -> 2"},
    }
    _write(ref.parent / "report.json", doc)
    run = {
        "id": "Road",
        "prepared": "ir",
        "source": "dist",
        "report": "report.json",
        "markers": "markers.json",
        "plant_plan": "plant.json",
    }
    _write(ref, run)
    _write(ref.parent / "markers.json", {"posts": 4})
    _write(ref.parent / "plant.json", {"trees": 7})
    dist = ref.parent / "dist"
    dist.mkdir()
    for layer in ("registry", "s_road"):
        for suffix in ("ucas", "utoc", "pak"):
            (dist / f"zz_touge_{layer}_P.{suffix}").write_bytes(inline)
    _write(ref.with_suffix(".cost.json"), visual_cost.audit(ref))

    trial = tmp_path / "test/paths.json"
    shutil.copytree(
        ref.parent, trial.parent, ignore=shutil.ignore_patterns("*.cost.json")
    )
    candidate = trial.parent / "ir"
    raw, tile = _chain(128, 51)
    monkeypatch.setattr(white, "TEXTURE", hashlib.sha256(raw).hexdigest())
    data = white._reference(candidate, ref, audit=True)
    _write(candidate / white.REGISTER, data)
    (candidate / white.TILE).write_bytes(raw)
    register = sha(candidate / white.REGISTER)
    visual[white.LAYER] = white._receipt({**data, "sha256": register})
    section["base_colour"] = white.LAYER
    run.update(
        white_reference=str(ref),
        white_reference_sha256=sha(ref),
        white_finish=True,
        white_finish_sha256=register,
    )
    _write(trial.parent / "report.json", doc)
    _write(trial, run)
    (trial.parent / "dist/zz_touge_s_road_P.ucas").write_bytes(inline + tile)
    return ref, trial


def test_replay_all_mips_and_unchanged_slots(pair):
    ref, trial = pair
    control = visual_cost.audit(ref)
    painted = visual_cost.audit(trial)
    assert painted["builder"] == control["builder"]
    assert painted["textures"][white.TILE]["payload_bytes"] == 10936
    assert painted["textures"][white.TILE]["mips"] == 8
    assert painted["textures"][white.TILE]["packed_match"] is True


@pytest.mark.parametrize(
    "target",
    [
        "slot",
        "repeat",
        "normal",
        "placement",
        "notes",
        "apron",
        "uv",
        "extra",
        "stage",
        "geometry",
        "collision",
        "mip",
        "markers",
        "plan",
        "receipt",
        "tile",
        "control",
    ],
)
def test_reject_non_colour_changes(pair, target):
    ref, trial = pair
    folder = trial.parent
    doc = white._read(folder / "report.json")
    v = doc["cell"]["visuals"]
    s = white._section(v)
    match target:
        case "slot":
            v["materials"][0] = "MI_wrong"
        case "repeat":
            s["tile_m"] = 4
        case "normal":
            v["native_ground"]["relief"]["maps"]["original"]["normal"] = "changed"
        case "placement":
            doc["placement"]["theta"] = 41
        case "notes":
            doc["tables"]["pacenotes"]["rows"] = 9
        case "apron":
            v["touge_approach_paint"]["output_paint"] = 1
        case "uv":
            s["uv"] = "box: changed"
        case "extra":
            (folder / "ir/render/other.dds").write_bytes(b"new")
        case "stage":
            _write(
                folder / "ir/stage.json",
                dict(white._read(folder / "ir/stage.json"), revision=7),
            )
        case "geometry":
            (folder / "ir/render/touge_surface.glb").write_bytes(b"changed")
        case "collision":
            (folder / "ir/collision.glb").write_bytes(b"changed")
        case "mip":
            package = folder / "dist/zz_touge_s_road_P.ucas"
            package.write_bytes(package.read_bytes()[:-16])
        case "markers":
            _write(folder / "markers.json", {"posts": 2})
        case "plan":
            _write(folder / "plant.json", {"trees": 9})
        case "receipt":
            v[white.LAYER]["sha256"] = "7" * 64
        case "tile":
            (folder / "ir" / white.TILE).write_bytes(b"wrong")
        case "control":
            _write(ref, dict(white._read(ref), white_finish=True))
    _write(folder / "report.json", doc)
    with pytest.raises(ValueError):
        visual_cost.audit(trial)


def test_compare_requires_only_one_new_texture(pair):
    ref, trial = pair
    data = {
        "registration": {"stage_ir": ["a"] * 2},
        "material_only_compatible": True,
        "metrics": {"textures": [1, 2], "texture_payload_bytes": [22, 10958]},
        "recipe": {"white_finish": [None, True]},
        "texture_changes": {"white": [None, {"sha256": white.TEXTURE}]},
        "material_changes": {"terrain_sections": ["a", "b"]},
    }
    compare_stages.check_white(data, ref, trial)
    data["texture_changes"]["old"] = ["a", "b"]
    with pytest.raises(ValueError):
        compare_stages.check_white(data, ref, trial)


def test_private_patch_refuses_foreign_workspace(tmp_path):
    path = tmp_path / "Visuals.cs"
    path.write_text("untouched")
    with pytest.raises(ValueError, match="private"):
        white.patch(path, {})
    assert path.read_text() == "untouched"


def test_patch_reuses_white_slot_and_requires_original_lookup():
    # Interface seams only. No game or tool tree required by the tests.
    code = (
        'const string layer = "touge_vista"; string TougeDigest('
        " NativeGroundSections(opt, cfg, nativeParts!, linings, dr2, MatPath, "
        "bakeSections, r, openGame, landCover, cover, edgeStrips)"
    )
    native = (
        "JsonObject r,\n        Func<CUE4Parse.FileProvider.DefaultFileProvider>? openGame\n"
        'secs.Add((name, l.Section, matPath(relief.Mic("lining_" + l.Name, '
        'l.Texture, l.Section), "MaterialInstanceConstant")));\n'
        '["relief"] = relief.On(l.Texture) });'
    )
    info = {
        "stage_sha256": "a" * 64,
        "sha256": "b" * 64,
        "texture_sha256": white.TEXTURE,
        "triangles": 124,
    }
    main, layer = white.adapt(code, native, info)
    assert "ir.Dir, TougeDigest, openGame" in main
    assert 'dr2.Mic("lining_paint", colour, maps.Orm, maps.Normal)' in layer
    assert "NativeGround.BoxTangents(l.Section);" in layer
    assert "relief.Maps(l.Texture)" in layer
    assert "l.Section.Idx.Count != 3L * 124" in layer
    assert "l.Section.Idx.Add" not in layer
    for wrong in (native + native, native.replace("l.Texture", "wrong")):
        with pytest.raises(ValueError):
            white.adapt(code, wrong, info)
    with pytest.raises(ValueError):
        white.adapt(main, layer, info)
    with pytest.raises(ValueError):
        white.adapt(code, native, {**info, "sha256": "bad"})
