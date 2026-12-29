"""Synthetic package comparisons with no game assets or survey inputs."""

import hashlib
import json
import shutil
import struct
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_compare_stages import build
from test_grove_builder import _glb
from test_grove_chunks import assemble

from integrations import archive_view, grove_builder, skyline_preview, visual_cost
from integrations import grove_finish as finish
from integrations import white_finish as white
from scripts import compare_stages

STAGE = Path("ir/Road")
PAYLOAD = Path("dist/zz_touge_s_road_P.ucas")
REGISTRY = Path("dist/zz_touge_registry_P.ucas")
PREFIX = b"compiled mesh"
SUFFIX = b"unchanged"


def _chain(side, colour):
    """A legacy BC1 DDS and independently serialized inline mips."""
    header = bytearray(128)
    levels = side.bit_length()
    struct.pack_into(
        "<4s7I",
        header,
        0,
        b"DDS ",
        124,
        0xA1007,
        side,
        side,
        side * side // 2,
        0,
        levels,
    )
    struct.pack_into("<II4s", header, 76, 32, 4, b"DXT1")
    struct.pack_into("<I", header, 108, 0x401008)
    chain = struct.pack("<4I8s2I", side, side, 1, 8, b"PF_DXT1", 0, levels)
    for i in range(levels):
        w = side >> i
        blocks = struct.pack("<HHI", colour, 0, 0) * max(1, (w + 3) // 4) ** 2
        header.extend(blocks)
        chain += struct.pack("<I", i) + blocks + struct.pack("<III", w, w, 1)
    return bytes(header), chain


def _write(path, data):
    path.write_bytes(json.dumps(data).encode())


def _read(path):
    return json.loads(path.read_bytes())


def _export(path, rows):
    path.write_bytes(assemble(path.with_suffix(".utoc"), rows))


def _copy(source, dest):
    shutil.copytree(
        source.parent, dest.parent, ignore=shutil.ignore_patterns("*.cost.json")
    )


@pytest.fixture
def controls(tmp_path, monkeypatch):
    bare = tmp_path / "before/paths.json"
    stage = bare.parent / STAGE
    seed = build(tmp_path / "shape").parent
    shutil.copytree(seed / "ir", stage)
    (stage / "render/touge_surface.glb").write_bytes(b"surface")
    vista, land = _chain(4, 0x52AA)
    (stage / "render/touge_vista.dds").write_bytes(vista)
    view = sha(stage / "render/touge_vista.dds")
    source, old = _chain(8, 0x07E0)
    new, _ = _chain(8, 0xF800)
    artist = SimpleNamespace(
        PROFILE="test",
        SOURCE_SHA256=hashlib.sha256(source).hexdigest(),
        TEXTURE_SHA256=hashlib.sha256(new).hexdigest(),
        finish=lambda prepared, survey, output: output.write_bytes(new),
    )
    monkeypatch.setattr(finish, "_artist", lambda: artist)
    (stage / finish.SOURCE).write_bytes(source)
    grove = stage / "render/touge_grove.glb"
    grove.write_bytes(_glb())
    info = {
        "glb_sha256": sha(grove),
        "dds_sha256": sha(stage / finish.SOURCE),
        "triangles": 2,
    }
    meta = _read(stage / "stage.json")
    plan = {"trees": 7}
    snapshot = {"plan": plan, "plan_sha256": white._digest(plan)}
    meta["id"] = "road"
    meta["validation"]["horizon"]["albedo_sha256"] = view
    meta["validation"]["grove"] = info
    meta["validation"]["native_cover"] = {"plan_sha256": snapshot["plan_sha256"]}
    _write(stage / "stage.json", meta)
    base = tmp_path / "site.toml"
    base.write_text("seed = 15", encoding="utf8")
    section = {
        "name": white.SECTION,
        "look": "chalk",
        "tile_m": 2,
        "triangles": 13,
        "relief": True,
        "uv": "box: 13 triangles on the plan plane, 0 on X, 0 on Y; 30 -> 30 vertices, repeat 2 m",
        "class": "lining_paint",
    }
    doc = _read(seed / "report.json")
    visual = {
        **doc["cell"]["visuals"],
        "sections": [white.SECTION, "vista", "touge_grove"],
        "materials": [white.SLOT, "MI_touge_vista", "MI_touge_grove"],
        "native_ground": {
            "config": str(base),
            "sections": [section],
            "relief": {"maps": {"chalk": {"orm": "O", "normal": "N"}}},
        },
        "vista": {"uv": "TEXCOORD_0", "triangles": 1, "albedo_sha256": view},
        "touge_grove_stage_sha256": sha(stage / "stage.json"),
        **{"touge_grove_" + k: v for k, v in info.items()},
        "triangles_total": 16,
        "export_bytes": "0 -> 200",
    }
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
    doc["stage"] = "road"
    doc["checks"]["fail"] = []
    doc["cell"]["visuals"] = visual
    doc["options"].update(**options, package_root="/Game/Road")
    _write(bare.parent / "plant.json", snapshot)
    run = {
        "id": "Road",
        "prepared": STAGE.as_posix(),
        "source": "dist",
        "report": "report.json",
        "plant_plan": "plant.json",
        "plant_sha256": sha(bare.parent / "plant.json"),
        "grove": True,
    }
    _write(bare.parent / "report.json", doc)
    _write(bare, run)
    dist = bare.parent / "dist"
    dist.mkdir()
    for layer in ("registry", "s_road"):
        for suffix in ("ucas", "utoc", "pak"):
            (dist / f"zz_touge_{layer}_P.{suffix}").write_bytes(b"fixture")
    (bare.parent / PAYLOAD).write_bytes(PREFIX + land + old + SUFFIX)
    _write(bare.with_suffix(".cost.json"), visual_cost.audit(bare))

    control = tmp_path / "white/paths.json"
    _copy(bare, control)
    prepared = control.parent / STAGE
    paint, chain = _chain(128, 0x8888)
    monkeypatch.setattr(white, "TEXTURE", hashlib.sha256(paint).hexdigest())
    data = white._reference(prepared, bare, audit=True)
    _write(prepared / white.REGISTER, data)
    (prepared / white.TILE).write_bytes(paint)
    register = sha(prepared / white.REGISTER)
    visual[white.LAYER] = white._receipt({**data, "sha256": register})
    section["base_colour"] = white.LAYER
    run.update(
        white_reference=str(bare),
        white_reference_sha256=sha(bare),
        white_finish=True,
        white_finish_sha256=register,
    )
    _write(control.parent / "report.json", doc)
    _write(control, run)
    _export(
        control.parent / PAYLOAD, [(1, PREFIX), (2, land + old + chain), (0, SUFFIX)]
    )
    _export(control.parent / REGISTRY, [(1, b"route"), (2, b"names"), (0, b"end")])
    _write(control.with_suffix(".cost.json"), visual_cost.audit(control))
    return bare, control


@pytest.fixture
def package(tmp_path, controls):
    _, control = controls
    trial = tmp_path / "test job/paths.json"
    _copy(control, trial)
    root = trial.parent
    info = finish.prepare(root / STAGE, tmp_path, control)
    doc = _read(root / "report.json")
    visual = doc["cell"]["visuals"]
    visual[finish.LAYER] = finish.receipt(info)
    visual["touge_grove_dds_sha256"] = info["texture_sha256"]
    run = _read(trial)
    run.update(
        grove_finish=True,
        grove_finish_reference=str(control),
        grove_finish_reference_sha256=sha(control),
        grove_finish_sha256=info["sha256"],
    )
    _write(root / "report.json", doc)
    _write(trial, run)
    material = (root / PAYLOAD).read_bytes()[len(PREFIX) : -len(SUFFIX)]
    material = material.replace(_chain(8, 0x07E0)[1], _chain(8, 0xF800)[1])
    _export(root / PAYLOAD, [(1, PREFIX), (2, material), (0, SUFFIX)])
    return control, trial


def test_exact_replacement(package):
    control, trial = package
    before = visual_cost.audit(control)
    after = visual_cost.audit(trial)
    proof = after["grove_finish"]
    assert proof["offset"] == len(PREFIX) + len(_chain(4, 0x52AA)[1])
    assert proof["chain_bytes"] == len(_chain(8, 0xF800)[1])
    assert proof["outside_identical"] is True
    assert proof["raw_outside_identical"] is True
    assert before["prepared_files"] == after["prepared_files"]
    assert before["builder"] == after["builder"]
    assert finish.SOURCE not in after["textures"]
    stage = trial.parent / STAGE
    report = _read(trial.parent / "report.json")
    before_project = deepcopy(report)
    prior = finish.verify(stage, report, control)
    assert report == before_project and prior == _read(control.parent / "report.json")
    assert grove_builder.verify(stage, prior)["triangles"] == 2
    with pytest.raises(ValueError):
        grove_builder.verify(stage, report)
    result = compare_stages.compare(control, trial)
    compare_stages.check_grove(result, control, trial)
    assert result["texture_changes"]["grove"][1]["sha256"] == proof["texture_sha256"]
    assert (
        compare_stages.main(
            [_read(control)["white_reference"], str(control), "--white-only"]
        )
        == 0
    )
    assert compare_stages.main([str(control), str(trial), "--grove-only"]) == 0


def test_reordered_packages_keep_every_other_payload_byte(package):
    control, trial = package
    path = trial.parent / PAYLOAD
    material = path.read_bytes()[len(PREFIX) : -len(SUFFIX)]
    _export(path, [(2, material), (1, PREFIX), (0, SUFFIX)])
    _export(trial.parent / REGISTRY, [(2, b"names"), (1, b"route"), (0, b"end")])
    data = compare_stages.compare(control, trial)
    compare_stages.check_grove(data, control, trial)
    proof = data["grove_finish"]
    assert proof["control_offset"] - proof["offset"] == len(PREFIX)
    assert proof["chunk_offset"] == proof["offset"]
    assert proof["order_changes"] == proof["registry"]["order_changes"] == 2
    assert (
        proof["raw_outside_identical"] is False and proof["outside_identical"] is True
    )
    assert "registry.ucas" in compare_stages.markdown(data)
    changed = {name for name, (a, b) in data["containers"].items() if a != b}
    assert changed == {"registry.utoc", "registry.ucas", "stage.utoc", "stage.ucas"}


@pytest.mark.parametrize(
    "file",
    [
        PAYLOAD.with_suffix(".pak"),
        REGISTRY.with_suffix(".pak"),
        REGISTRY,
        REGISTRY.with_suffix(".utoc"),
    ],
)
def test_reject_changed_companions(package, file):
    _, trial = package
    path = trial.parent / file
    data = path.read_bytes()
    path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    with pytest.raises(ValueError):
        visual_cost.audit(trial)


def test_full_size_complete_bc1_chain(tmp_path):
    path = tmp_path / "canopy.dds"
    raw, inline = _chain(512, 0x3442)
    path.write_bytes(raw)
    chain, meta = visual_cost._chain(path)
    assert chain == inline and meta["mips"] == 10
    assert len(raw) == 174904 and len(chain) == 174968
    assert meta["payload_bytes"] == 174776


def test_viewer_uses_verified_active_pixels(package, tmp_path, monkeypatch):
    control, trial = package
    cost = visual_cost.audit(trial)
    stage = trial.parent / STAGE
    report = _read(trial.parent / "report.json")
    with pytest.raises(ValueError):
        finish.preview(stage, report, None)
    raw, prior = finish.preview(stage, report, cost)
    assert prior == _read(control.parent / "report.json")
    assert (
        raw
        == finish.png(trial.parent / finish.TILE)
        != finish.png(stage / finish.SOURCE)
    )
    meshes = []
    skyline_preview.save(
        tmp_path,
        stage,
        meshes,
        "touge_grove",
        "grove",
        np.eye(3),
        np.array([[0, 1, 2]]),
        np.eye(3)[:, :2],
        grove_png=raw,
    )
    hashes = {
        k: sha(stage / k)
        for k in ("stage.json", "render/touge_grove.glb", finish.SOURCE)
    }
    hashes.update({k: sha(trial.parent / k) for k in (finish.TILE, finish.REGISTER)})
    data = {"hashes": hashes, "meshes": meshes, "grove_finish": cost["grove_finish"]}
    assert finish.archive(data, cost, _read(trial)) == cost["grove_finish"]
    assert sha(tmp_path / "touge_grove.png") == data["grove_finish"]["png_sha256"]
    for k in hashes:
        bad = deepcopy(data)
        bad["hashes"][k] = "e" * 64
        with pytest.raises(ValueError):
            finish.archive(bad, cost, _read(trial))
    hashes["report"] = sha(trial.parent / "report.json")
    hashes["collision.glb"] = sha(stage / "collision.glb")
    # The final grove comparison inherits the earlier shared paint preview.
    tile = stage / white.TILE
    hashes[white.TILE] = sha(tile)
    picture = tmp_path / "touge_white.png"
    picture.write_bytes(finish.png(tile))
    data["white_finish"] = {"texture_sha256": sha(tile)}
    data["lining_review"] = {
        "schema": 1,
        "texture": picture.name,
        "texture_sha256": sha(picture),
        "source_sha256": sha(tile),
    }
    data.update(
        project="road",
        build={
            "triangles": cost["builder"]["merged_triangles"],
            "package_bytes": cost["package_bytes"],
        },
    )
    _write(tmp_path / "index.json", data)
    directory = archive_view.archive(
        trial, tmp_path, 6, tmp_path / "site/generated/projects"
    )
    monkeypatch.setattr(compare_stages, "ROOT", tmp_path)
    assert compare_stages.inspect(trial)["archive"] == 6
    assert sha(directory / "touge_grove.png") == data["grove_finish"]["png_sha256"]
    assert sha(directory / "touge_grove.bin") == meshes[0]["sha256"]
    assert sha(directory / picture.name) == sha(picture)
    data["meshes"][0]["texture_sha256"] = hashlib.sha256(
        finish.png(stage / finish.SOURCE)
    ).hexdigest()
    with pytest.raises(ValueError):
        finish.archive(data, cost)


@pytest.mark.parametrize(
    "bad",
    [
        "previous",
        "duplicate",
        "shift",
        "last_mip",
        "prefix",
        "suffix",
        "control",
        "size",
    ],
)
def test_rejects_wrong_inline_export(package, bad):
    ref, trial = package
    file = trial.parent / PAYLOAD
    raw = file.read_bytes()
    new = _chain(8, 0xF800)[1]
    at = raw.index(new)
    if bad == "control":
        file = ref.parent / PAYLOAD
        wrong = b"!" + file.read_bytes()[1:]
    elif bad == "previous":
        wrong = (ref.parent / PAYLOAD).read_bytes()
    elif bad == "duplicate":
        stop = at + len(new)
        wrong = raw[:stop] + new + raw[stop + len(new) :]
    elif bad == "shift":
        wrong = raw[: at - 1] + raw[at:] + b"."
    elif bad == "size":
        wrong = raw + b"!"
    else:
        ix = {"prefix": 0, "suffix": len(raw) - 1, "last_mip": at + len(new) - 13}[bad]
        wrong = raw[:ix] + bytes([raw[ix] ^ 1]) + raw[ix + 1 :]
    file.write_bytes(wrong)
    with pytest.raises(ValueError):
        visual_cost.audit(trial)


@pytest.mark.parametrize(
    "key",
    [
        "stage.json",
        "render/touge_grove.glb",
        finish.SOURCE,
        "collision.glb",
        "render/touge_surface.glb",
        white.TILE,
        white.REGISTER,
        finish.TILE,
        finish.REGISTER,
        "extra",
    ],
)
def test_immutable_inventory(package, key):
    _, trial = package
    path = trial.parent / STAGE / key
    path.write_bytes((path.read_bytes() if path.exists() else b"") + b"x")
    with pytest.raises(ValueError):
        visual_cost.audit(trial)


@pytest.mark.parametrize(
    "change",
    [
        "flags",
        "receipt",
        "original",
        "white",
        "basis",
        "notes",
        "plant",
        "missing",
        "wrong",
        "no_receipt",
        "reference",
    ],
)
def test_stale_proofs_fail_closed(package, change):
    control, trial = package
    root = trial.parent
    report = _read(root / "report.json")
    visual = report["cell"]["visuals"]
    run = _read(trial)
    if change == "flags":
        run["terrain_guard"] = True
    elif change == "receipt":
        visual[finish.LAYER]["profile"] = "incorrect"
    elif change == "original":
        visual["touge_grove_dds_sha256"] = visual[finish.LAYER]["source_sha256"]
    elif change == "white":
        visual[white.LAYER]["sha256"] = "e" * 64
    elif change == "basis":
        run["grove_finish_reference_sha256"] = "e" * 64
    elif change == "notes":
        report["tables"]["pacenotes"]["rows"] += 1
    elif change == "plant":
        _write(root / "plant.json", {})
    elif change == "missing":
        (root / finish.TILE).unlink()
    elif change == "wrong":
        (root / finish.TILE).write_bytes((root / STAGE / finish.SOURCE).read_bytes())
    elif change == "no_receipt":
        del visual[finish.LAYER]
    elif change == "reference":
        run["grove_finish_reference"] = _read(control)["white_reference"]
    _write(root / "report.json", report)
    _write(trial, run)
    with pytest.raises(ValueError):
        visual_cost.audit(trial)


def test_producer_rejection_keeps_job_clean(controls, tmp_path):
    before, control = controls
    trial = tmp_path / "test/paths.json"
    _copy(control, trial)
    root = trial.parent
    artist = finish._artist()
    original = _chain(8, 0x07E0)[0]
    # Different source hash but identical top mip and visible pixels.
    mip = original[:-1] + bytes([original[-1] ^ 1])
    header = bytearray(_chain(8, 0xF800)[0])
    header[28] = 2
    for payload in (mip, header, original, _chain(4, 0xF800)[0]):
        artist.finish = lambda prepared, survey, output, payload=payload: (
            output.write_bytes(payload)
        )
        artist.TEXTURE_SHA256 = hashlib.sha256(payload).hexdigest()
        with pytest.raises(ValueError):
            finish.prepare(root / STAGE, tmp_path, control)
        assert not (root / "render").exists()
    with pytest.raises(ValueError):
        finish.prepare(root / STAGE, tmp_path, before)


def test_private_builder_uses_one_slot_only(package):
    _, trial = package
    info = _read(trial.parent / "report.json")["cell"]["visuals"][finish.LAYER]
    load = "dr2.TextureFromFile(groveTexture, groveName)"
    script = f'''
        if (ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}") throw new InvalidDataException();
        const string groveName = "touge_grove";
        if (ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}" ||
            ApronHash(grovePath) != "{info["glb_sha256"]}" ||
            ApronHash(groveTexture) != "{info["source_sha256"]}") throw new InvalidDataException();
        var groveSource = new Glb(grovePath).Primitives(withUv: true).Single();
        mats.Add(MatPath(dr2.Mic(groveName, {load})));
        r["touge_grove_dds_sha256"] = "{info["source_sha256"]}";
        r["touge_grove_stage_sha256"] = "{info["stage_sha256"]}";
    '''
    changed = finish.adapt(script, info)
    assert (
        changed.count("mats.Add")
        == changed.count("dr2.TextureFromFile(finishedGrove, groveName)")
        == 1
    )
    assert load not in changed and "ApronHash(groveTexture)" in changed
    assert 'ApronHash(finishedGrove) != "' + info["texture_sha256"] + '"' in changed
    for text in (
        script.replace(load, "Other()"),
        script + load,
        script.replace("ApronHash", "Other"),
        changed,
    ):
        with pytest.raises(ValueError):
            finish.adapt(text, info)
    with pytest.raises(ValueError):
        finish.patch(trial, info)
