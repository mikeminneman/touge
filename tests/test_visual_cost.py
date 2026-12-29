"""Synthetic prepared files and uncompressed inline texture exports."""

import hashlib
import importlib.util
import json
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "cost", ROOT / "integrations/visual_cost.py"
)
cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost)


def _texture_bytes(offset=0):
    dds = bytearray(128)
    dds[:4] = b"DDS "
    struct.pack_into("<II8xI", dds, 12, 4, 4, 3)
    dds[84:88] = b"DXT1"
    packed = b"prefix" + struct.pack("<IIII", 4, 4, 1, 8) + b"PF_DXT1\0"
    packed += struct.pack("<II", 0, 3)
    for index, side in enumerate((4, 2, 1)):
        block = bytes([offset + side]) * 8
        dds.extend(block)
        packed += struct.pack("<I8sIII", index, block, side, side, 1)
    return dds, packed


@pytest.fixture
def build(tmp_path):
    dds, packed = _texture_bytes()
    digest = hashlib.sha256(dds).hexdigest()
    stage = {"id": "road", "validation": {"horizon": {"albedo_sha256": digest}}}
    visuals = {
        "vista": {"albedo_sha256": digest, "uv": "TEXCOORD_0", "triangles": 11},
        "materials": ["MI_touge_vista"],
        "sections": ["vista"],
        "triangles_total": 11,
        "export_bytes": "4 -> 58",
        "objects": {
            "by_reference": {"meshes": {}, "instances": 0, "components": 0, "bytes": 0},
            "decor_instances": 0,
            "decor_triangles": 0,
        },
    }
    report = {
        "stage": "road",
        "options": {"package_root": "/Game/Road"},
        "cell": {"visuals": visuals},
        "baked": {"uexp_bytes": "90 -> 140"},
    }
    (tmp_path / "ir/render").mkdir(parents=True)
    (tmp_path / "ir/render/touge_vista.dds").write_bytes(dds)
    (tmp_path / "ir/stage.json").write_text(json.dumps(stage))
    (tmp_path / "ir/collision.glb").write_bytes(b"unchanged")
    (tmp_path / "report.json").write_text(json.dumps(report))
    dist = tmp_path / "dist"
    dist.mkdir()
    for name in ("s_road", "registry"):
        for ext in ("ucas", "pak", "utoc"):
            (dist / f"zz_touge_{name}_P.{ext}").write_bytes(b"x")
    (dist / "zz_touge_s_road_P.ucas").write_bytes(packed)
    paths = {"prepared": "ir", "source": "dist", "report": "report.json"}
    manifest = tmp_path / "paths.json"
    manifest.write_text(json.dumps(paths))
    return manifest


def test_dist_totals_and_full_chain(build):
    result = cost.audit(build)
    assert result["package_bytes"] == 5 + 6 + 32 + 3 * 24
    assert result["prepared_files"]["render/touge_vista.dds"] == 128 + 24
    assert result["textures"]["render/touge_vista.dds"]["payload_bytes"] == 24
    assert result["builder"]["visual_export_bytes"] == 58
    assert result["builder"]["merged_triangles"] == 11
    assert result == cost.audit(build)


@pytest.fixture
def apron_build(build):
    report = build.parent / "report.json"
    data = json.loads(report.read_bytes())
    visuals = data["cell"]["visuals"]
    visuals["touge_apron_triangles"] = 3
    visuals["materials"].append("MI_touge_apron")
    visuals["sections"].append("apron")
    report.write_text(json.dumps(data))
    dds, packed = _texture_bytes(offset=10)
    (build.parent / "ir/render/touge_apron.dds").write_bytes(dds)
    with (build.parent / "dist/zz_touge_s_road_P.ucas").open("ab") as f:
        f.write(packed)
    return build


def test_apron_uses_its_own_packed_chain_without_adding_faces(apron_build):
    result = cost.audit(apron_build)
    apron = result["textures"]["render/touge_apron.dds"]
    assert apron["sha256"] == hashlib.sha256(_texture_bytes(offset=10)[0]).hexdigest()
    assert apron["packed_match"]
    assert result["builder"]["merged_triangles"] == 11
    assert result["builder"]["unique_materials"] == 2


@pytest.mark.parametrize("count", [-1, True, False, 3.0, "3", None, 0])
def test_invalid_apron_count(apron_build, count):
    report = apron_build.parent / "report.json"
    data = json.loads(report.read_bytes())
    data["cell"]["visuals"]["touge_apron_triangles"] = count
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="apron"):
        cost.audit(apron_build)


@pytest.mark.parametrize("missing", ["file", "count", "material", "packed mip"])
def test_incomplete_apron(apron_build, missing):
    root = apron_build.parent
    report = root / "report.json"
    data = json.loads(report.read_bytes())
    visuals = data["cell"]["visuals"]
    if missing == "file":
        (root / "ir/render/touge_apron.dds").unlink()
    elif missing == "count":
        del visuals["touge_apron_triangles"]
    elif missing == "material":
        visuals["materials"].remove("MI_touge_apron")
    else:
        path = root / "dist/zz_touge_s_road_P.ucas"
        path.write_bytes(path.read_bytes().replace(bytes([11]) * 8, b"bad mip!"))
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="apron|DDS inventory"):
        cost.audit(apron_build)


@pytest.mark.parametrize("as_strip", [False, True])
def test_control_rejects_unexpected_apron(build, as_strip):
    report = build.parent / "report.json"
    data = json.loads(report.read_bytes())
    visuals = data["cell"]["visuals"]
    visuals["touge_apron_triangles"] = 0
    report.write_text(json.dumps(data))
    assert "render/touge_apron.dds" not in cost.audit(build)["textures"]
    # Even a matching packed texture must not bypass the apron declaration.
    (build.parent / "ir/render/touge_apron.dds").write_bytes(_texture_bytes()[0])
    if as_strip:
        visuals["objects"]["strip:render/touge_apron.dds"] = {}
        report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="apron|DDS inventory"):
        cost.audit(build)


@pytest.mark.parametrize(
    ("name", "original", "replacement", "error"),
    [
        ("dist/zz_touge_registry_P.pak", b"x", b"", "six nonempty"),
        ("ir/render/touge_vista.dds", b"DXT1", b"DXT5", "BC1"),
        ("ir/render/touge_vista.dds", bytes([1]) * 8, b"x", "payload length"),
        ("dist/zz_touge_s_road_P.ucas", bytes([1]) * 8, b"last mip", "packed mip"),
        ("report.json", b"TEXCOORD_0", b"TEXCOORD_1", "UV"),
        ("report.json", b"road", b"wrong_road", "disagree"),
    ],
)
def test_reject_incomplete_or_mismatched_build(
    build, name, original, replacement, error
):
    path = build.parent / name
    path.write_bytes(path.read_bytes().replace(original, replacement))
    with pytest.raises(ValueError, match=error):
        cost.audit(build)


@pytest.fixture
def extended(apron_build):
    root = apron_build.parent
    stage = json.loads((root / "ir/stage.json").read_bytes())
    data = json.loads((root / "report.json").read_bytes())
    visuals = data["cell"]["visuals"]
    for n, role in enumerate(("grove", "gutter", "island_kerb", "island_grass")):
        layer = "touge_" + role
        file = "render/" + layer + ".dds"
        dds, packed = _texture_bytes(20 + n * 10)
        (root / "ir" / file).write_bytes(dds)
        with (root / "dist/zz_touge_s_road_P.ucas").open("ab") as stream:
            stream.write(packed)
        sha = hashlib.sha256(dds).hexdigest()
        if n < 2:
            visuals[layer + "_triangles"] = 2
            visuals["sections"].append(("terrain:lining_" if n else "") + layer)
            if not n:
                stage["validation"]["grove"] = {"dds_sha256": sha}
                visuals[layer + "_dds_sha256"] = sha
            else:
                doc = json.dumps({"texture_sha256": sha}).encode()
                (root / "ir/render/touge_gutter.json").write_bytes(doc)
                visuals[layer + "_sha256"] = hashlib.sha256(doc).hexdigest()
        else:
            visuals["objects"]["strip:" + file] = "2 triangles"
            visuals["sections"].append("strip:" + file)
        visuals["materials"].append("MI_" + layer)
    (root / "ir/stage.json").write_text(json.dumps(stage))
    (root / "report.json").write_text(json.dumps(data))
    return apron_build


def test_grove_gutter_and_both_island_strips(extended):
    result = cost.audit(extended)
    assert len(result["textures"]) == 6
    assert result["textures"]["render/touge_gutter.dds"]["payload_bytes"] == 24


@pytest.mark.parametrize("bad", ["digest", "slot", "zero", "mip", "alias"])
def test_flank_texture_has_a_unique_verified_slot_and_embedded_mips(extended, bad):
    root = extended.parent
    path = root / "report.json"
    data = json.loads(path.read_bytes())
    visuals = data["cell"]["visuals"]
    dds, packed = _texture_bytes(60)
    texture = "render/touge_flank.dds"
    (root / "ir" / texture).write_bytes(dds)
    ucas = root / "dist/zz_touge_s_road_P.ucas"
    with ucas.open("ab") as stream:
        stream.write(packed)
    doc = json.dumps({"texture_sha256": hashlib.sha256(dds).hexdigest()}).encode()
    (root / "ir/render/touge_flank.json").write_bytes(doc)
    visuals["materials"].append("MI_touge_flank")
    visuals["sections"].append("terrain:lining_touge_flank")
    visuals["touge_flank"] = {
        "triangles": 100,
        "sha256": hashlib.sha256(doc).hexdigest(),
    }
    path.write_text(json.dumps(data))
    assert cost.audit(extended)["textures"][texture]["payload_bytes"] == 24
    if bad == "digest":
        visuals["touge_flank"]["sha256"] = "0" * 64
    elif bad == "slot":
        visuals["sections"][-1] = "wrong"
    elif bad == "zero":
        visuals["touge_flank"]["triangles"] = 0
    elif bad == "alias":
        visuals["objects"]["strip:" + texture] = "100 triangles"
    else:
        ucas.write_bytes(ucas.read_bytes().replace(bytes([61]) * 8, b"bad mip!"))
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="(?i)flank"):
        cost.audit(extended)


@pytest.mark.parametrize("role", ["grove", "gutter"])
@pytest.mark.parametrize("bad", ["alias", "digest", "slot", "zero", "duplicate", "mip"])
def test_optional_texture_must_match_its_section_and_mips(extended, role, bad):
    path = extended.parent / "report.json"
    data = json.loads(path.read_bytes())
    v = data["cell"]["visuals"]
    layer = "touge_" + role
    if bad == "alias":
        v["objects"]["strip:render/" + layer + ".dds"] = "2 triangles"
    elif bad == "digest":
        v[layer + ("_dds_sha256" if role == "grove" else "_sha256")] = "0" * 64
    elif bad == "slot":
        idx = v["materials"].index("MI_" + layer)
        v["sections"][idx], v["sections"][0] = v["sections"][0], v["sections"][idx]
    elif bad == "zero":
        v[layer + "_triangles"] = 0
    elif bad == "duplicate":
        v["materials"].append("MI_" + layer)
        v["sections"].append("extra")
    else:
        packed = extended.parent / "dist/zz_touge_s_road_P.ucas"
        block = bytes([21 if role == "grove" else 31]) * 8
        packed.write_bytes(packed.read_bytes().replace(block, b"bad mip!"))
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="(?i)" + role):
        cost.audit(extended)
