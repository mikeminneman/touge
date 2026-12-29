"""Sign enamel accepts only the surveyed fixture and its original strip UVs."""

import copy
import json
import struct
import sys
import tomllib
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from touge import project
from touge.survey import route

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import fixtures as fx
    from integrations import roadside
    from integrations import sign_finish as finish
finally:
    sys.path.pop(0)


@pytest.fixture
def stage():
    cfg = tomllib.loads(finish.CONFIG.read_text(encoding="utf8"))
    line = route(finish.CONFIG.with_name("skylines.geojson"))
    origin = [43072.5, -82134.0]
    obj = {"templates": {}, "instances": []}
    totals = Counter()
    for item in cfg["fixture"]:
        base, profile = fx.register(item, origin, line)
        for role, p, d, repeat in fx.parts(item, base, profile, base[:, 1]):
            key = f"{fx.PREFIX}{item['id']}_{len(obj['templates']):04d}"
            template, inst = roadside._strip(key, role, p, d, repeat)
            template["source"] = fx.SOURCE
            template["acr_strip"]["texture"] = "render/" + fx.PREFIX + role + ".dds"
            obj["templates"][key] = template
            obj["instances"].append(inst)
            totals[role] += 4 * (len(p) - 1)
    return {
        "id": "skyline",
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": origin[0], "northing": origin[1]}
        },
        "objects": obj,
        "validation": {
            "fixtures": {
                "enabled": True,
                "collision": False,
                "emissive": False,
                "source": cfg["credit"],
                "source_sha256": project.sha(finish.CONFIG),
                "strip_sha256": fx.strip_digest(obj),
                "items": [{"id": item["id"]} for item in cfg["fixture"]],
                "triangles": dict(totals),
            }
        },
    }


def test_enamel_has_one_header_and_no_repeated_decals(stage):
    original = copy.deepcopy(stage)
    rgb, report = finish.propose(stage)
    assert stage == original
    assert report == finish.propose(stage)[1]
    assert report["owners"] == {"indigo": "K4", "oxide": "K5"}
    assert rgb.keys() == report["owners"].keys()
    assert "CC BY 4.0" in report["source"]
    assert report["header_rows"] == 28
    assert abs(852.34 - 1.19 * 28 / 128 - report["header_las_m"]) < 0.001
    for colour in rgb.values():
        assert colour.shape == (128, 128, 3) and colour.dtype == np.uint8
    assert rgb["indigo"][:28].min() > 150
    assert rgb["indigo"][28:].max() < 110
    assert np.max(np.ptp(rgb["indigo"], axis=1)) <= 6
    assert np.all(rgb["oxide"] == rgb["oxide"][0, 0])
    assert rgb["oxide"][0, 0, 0] > 2 * int(rgb["oxide"][0, 0, 1])


def owner(stage, role):
    obj = stage["objects"]
    for inst in obj["instances"]:
        t = obj["templates"][inst["template"]]
        if t["acr_strip"]["texture"].endswith(f"_{role}.dds"):
            return t, inst
    pytest.fail("Missing sign fixture")


def pin(stage):
    stage["validation"]["fixtures"]["strip_sha256"] = fx.strip_digest(stage["objects"])


@pytest.mark.parametrize("role", ["indigo", "oxide"])
@pytest.mark.parametrize(
    "fault",
    ["offset", "u_flip", "v_flip", "repeat", "scale", "height", "missing", "second"],
)
def test_reject_moved_flipped_repeated_and_shared_signs(stage, role, fault):
    t, inst = owner(stage, role)
    transform = inst["transform"]
    spec = t["acr_strip"]
    if fault == "offset":
        transform["position"][0] += 0.002
    if fault == "u_flip":
        spec["line"].reverse()
    if fault == "v_flip":
        transform["rotation"] = [1, 0, 0, 0] if role == "indigo" else [0, 0, 0, 1]
    if fault == "repeat":
        spec["repeat_m"] *= 2
    if fault == "scale":
        transform["scale"][1] = -1
    if fault == "height":
        spec["height_m"] += 0.001
    if fault == "missing":
        stage["objects"]["instances"].remove(inst)
    if fault == "second":
        stage["objects"]["instances"].append(copy.deepcopy(inst))
    # A newly computed digest cannot excuse bad registration.
    pin(stage)
    with pytest.raises(ValueError):
        finish.propose(stage)


@pytest.mark.parametrize(
    "prefix", ["render/", "RENDER/", "render/../render/", "./render/"]
)
def test_unrelated_template_even_unplaced_blocks_reuse(stage, prefix):
    t, _ = owner(stage, "indigo")
    extra = copy.deepcopy(t)
    extra["acr_strip"]["texture"] = prefix + "touge_fixture_indigo.dds"
    stage["objects"]["templates"]["municipal_panel"] = extra
    with pytest.raises(ValueError, match="shared"):
        finish.propose(stage)


@pytest.mark.parametrize(
    "key", ["source_sha256", "strip_sha256", "collision", "emissive"]
)
def test_must_be_the_verified_noncolliding_fixture_set(stage, key):
    stage["validation"]["fixtures"][key] = True
    with pytest.raises(ValueError, match="unregistered"):
        finish.propose(stage)


def test_shifted_evidence_even_if_stage_rebuilt(tmp_path, monkeypatch, stage):
    cfg = tmp_path / finish.CONFIG.name
    cfg.write_bytes(finish.CONFIG.read_bytes().replace(b"852.34", b"852.35"))
    for suffix in ("geojson", "lanes.toml"):
        name = "skylines." + suffix
        (tmp_path / name).write_bytes(finish.CONFIG.with_name(name).read_bytes())
    monkeypatch.setattr(finish, "CONFIG", cfg)
    stage["validation"]["fixtures"]["source_sha256"] = project.sha(cfg)
    with pytest.raises(ValueError, match="changed sign survey"):
        finish.propose(stage)


@pytest.fixture
def control(stage, tmp_path, monkeypatch):
    # Exercise the comparison path without requiring any game's local tools.
    # Pillow writes just the first BC1 level. Pad its unused tail to test the
    # byte budget independently of the private upstream mip chain writer.
    def encode(path, image):
        Image.fromarray(image).save(path, format="DDS", pixel_format="DXT1")
        payload = bytearray(path.read_bytes().ljust(11064, b"\0"))
        struct.pack_into("<I", payload, 28, 8)
        path.write_bytes(payload)

    monkeypatch.setitem(
        sys.modules,
        "acr_map_generator.export",
        SimpleNamespace(dds=SimpleNamespace(write_bc1_dds=encode)),
    )
    src = tmp_path / "prepared"
    (src / "render").mkdir(parents=True)
    (src / "stage.json").write_text(json.dumps(stage), encoding="utf8")
    (src / "collision.glb").write_bytes(b"independent collision")
    textures, _ = finish.propose(stage)
    pins = {}
    for role in finish.OWNERS:
        name = f"{fx.PREFIX}{role}.dds"
        encode(src / "render" / name, fx.texture(role))
        encode(tmp_path / name, textures[role])
        pins[name] = {
            "before": project.sha(src / "render" / name),
            "after": project.sha(tmp_path / name),
            "bytes": 11064,
        }
    monkeypatch.setattr(finish, "PINS", pins)
    return src


def test_separate_export_and_damaged_baseline(control, tmp_path):
    src = control
    before = {p: project.sha(p) for p in src.rglob("*") if p.is_file()}
    out = tmp_path / "review"
    result = finish.export(src, out)
    assert result == json.loads((out / "sign-finish.json").read_bytes())
    assert sum(v["bytes"] for v in result["dds"].values()) == 22128
    assert all(project.sha(p) == sha for p, sha in before.items())
    assert len(list(out.glob("*.dds"))) == 2
    with pytest.raises(ValueError, match="fresh"):
        finish.export(src, out)
    with pytest.raises(ValueError, match="fresh"):
        finish.export(src, src / "new")
    (src / "render" / "touge_fixture_oxide.dds").write_bytes(b"unknown")
    with pytest.raises(ValueError, match="Changed source enamel"):
        finish.export(src, tmp_path / "changed")
    assert not (tmp_path / "changed").exists()


def visuals():
    objects = {}
    for role, n in (("indigo", 4), ("oxide", 60)):
        path = f"render/{fx.PREFIX}{role}.dds"
        objects["strip:" + path] = f"{n} triangles, {path} through a MIC"
    return {"objects": objects}


def test_optional_enamel_after_unrelated_paint_utility_and_cover(control, stage):
    stage["validation"].update(paint={"strokes": 11}, native_cover={"instances": 42})
    obj = stage["objects"]
    name = "touge_side_pole"
    t, i = copy.deepcopy(owner(stage, "indigo"))
    t["acr_strip"]["texture"] = "render/touge_side_post.dds"
    i.update(id=name, template=name)
    obj["templates"][name] = t
    obj["instances"].append(i)
    (control / "stage.json").write_text(json.dumps(stage), encoding="utf8")
    protected = {k: project.sha(control / k) for k in ("stage.json", "collision.glb")}
    assert finish.check_manifest(control, {}, visuals()) is None
    info = finish.apply(control)
    assert all(project.sha(control / k) == v for k, v in protected.items())
    run = {"sign_finish": True, "fixtures": True, "sign_finish_sha256": info["sha256"]}
    assert finish.check_manifest(control, run, visuals()) == info
    with pytest.raises(ValueError, match="fresh"):
        finish.apply(control)
    with pytest.raises(ValueError, match="selection"):
        finish.check_manifest(control, {}, visuals())
    with pytest.raises(ValueError, match="mismatch"):
        finish.check_manifest(
            control, {**run, "sign_finish_sha256": "a" * 64}, visuals()
        )
    with pytest.raises(ValueError, match="packaged"):
        finish.verify(control, visuals={"objects": {}})
    (control / finish.FILE).unlink()
    with pytest.raises(ValueError, match="Unregistered"):
        finish.check_manifest(control, {}, visuals())


@pytest.mark.parametrize(
    "name",
    ["stage.json", "collision.glb", "render/touge_fixture_oxide.dds", finish.FILE],
)
def test_verify_after_late_edit(control, name):
    finish.apply(control)
    path = control / name
    if name == finish.FILE:
        info = json.loads(path.read_bytes())
        info["header_rows"] = 29
        path.write_text(json.dumps(info), encoding="utf8")
    else:
        path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="registration|enamel"):
        finish.verify(control)


def test_restore_both_enamels_if_final_check_fails(control, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("simulated check failure")

    monkeypatch.setattr(finish, "verify", fail)
    with pytest.raises(ValueError, match="simulated"):
        finish.apply(control)
    assert not (control / finish.FILE).exists()
    assert all(
        project.sha(control / "render" / k) == p["before"]
        for k, p in finish.PINS.items()
    )


def test_post_build_requires_both_packed_sign_chains(control, tmp_path):
    info = finish.apply(control)
    report = tmp_path / "review.json"
    report.write_text(
        json.dumps(
            {
                "stage": "skyline",
                "options": {"package_root": "/Touge/TougeSkylinePilot"},
                "cell": {"visuals": visuals()},
            }
        )
    )
    packed = tmp_path / "dist/zz_touge_s_tougeskylinepilot_P.ucas"
    packed.parent.mkdir()
    data = bytearray()
    for name in finish.PINS:
        dds = (control / "render" / name).read_bytes()
        data.extend(struct.pack("<4I8s2I", 128, 128, 1, 8, b"PF_DXT1", 0, 8))
        cursor = 128
        for mip in range(8):
            side = 128 >> mip
            size = max(1, side // 4) ** 2 * 8
            data.extend(struct.pack("<I", mip))
            data.extend(dds[cursor : cursor + size])
            data.extend(struct.pack("<III", side, side, 1))
            cursor += size
    packed.write_bytes(data)
    assert finish.verify_package(control, report) == info
    data[-13] ^= 1
    packed.write_bytes(data)
    with pytest.raises(ValueError, match="packed mip"):
        finish.verify_package(control, report)
