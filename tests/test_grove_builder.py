"""Independent opt-in grove geometry, source locks and builder report checks."""

import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import project

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import (
        apron,
        horizon_builder,
        render_builder,
    )
    from integrations import grove_builder as grove
finally:
    sys.path.pop(0)


def _glb(case=""):
    vertices = np.array([[0, 0, 0], [0, 0.5, 1], [1, 0, 0], [1, 1, 1]], "<f4")
    uv = vertices[:, ::2].copy()
    faces = np.array([[0, 1, 2], [2, 1, 3]], "<u4")
    if case == "reversed":
        faces[0] = [2, 1, 0]
    elif case == "index":
        faces[0, 0] = 4
    elif case in ("nan", "1.01"):
        uv[0, 1] = float(case)

    data = bytearray()
    views, accessors = [], []
    for array, kind, code in (
        (vertices, "VEC3", 5126),
        (uv, "VEC2", 5126),
        (faces.ravel(), "SCALAR", 5125),
    ):
        accessors.append(
            {
                "bufferView": len(views),
                "type": kind,
                "count": len(array),
                "componentType": code,
            }
        )
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes})
        data.extend(array.tobytes())
    attrs = {"POSITION": 0}
    if case != "missing":
        attrs["TEXCOORD_0"] = 1
    if case == "strided":
        views[1]["byteStride"] = 12
    prim = {"attributes": attrs, "indices": 2, "material": 0}
    doc = {
        "asset": {"version": "2.0"},
        "meshes": [{"primitives": [prim] * (2 if case == "duplicate" else 1)}],
        "nodes": [
            {"mesh": 0, "translation": [0, 1, 0]} if case == "offset" else {"mesh": 0}
        ],
        "materials": [{"name": "road" if case == "material" else "grove"}],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    header = struct.pack(
        "<4sIII4s", b"glTF", 2, 28 + len(meta) + len(data), len(meta), b"JSON"
    )
    return header + meta + struct.pack("<I4s", len(data), b"BIN\0") + data


def _stage(path, case=""):
    render = path / "render"
    render.mkdir()
    mesh = render / "touge_grove.glb"
    mesh.write_bytes(_glb(case))
    dds = render / "touge_grove.dds"
    raw = bytearray(136)
    struct.pack_into("<4s7I", raw, 0, b"DDS ", 124, 0x81007, 4, 4, 8, 0, 1)
    struct.pack_into("<II4s", raw, 76, 32, 4, b"DXT5" if case == "format" else b"DXT1")
    dds.write_bytes(raw[:-1] if case == "short" else raw)
    info = {
        "triangles": 1 if case == "count" else 2,
        "glb_sha256": project.sha(mesh),
        "dds_sha256": project.sha(dds),
    }
    stage = path / "stage.json"
    stage.write_text(json.dumps({"id": "skyline", "validation": {"grove": info}}))
    visuals = {
        "sections": ["road", "touge_grove"],
        "materials": ["MI_road", "MI_touge_grove"],
        "touge_grove_stage_sha256": project.sha(stage),
        **{"touge_grove_" + k: v for k, v in info.items()},
    }
    return {"stage": "skyline", "cell": {"visuals": visuals}}


def test_opt_in_and_stale_outputs(tmp_path):
    report = {
        "stage": "test",
        "cell": {"visuals": {"sections": ["road"], "materials": ["MI_road"]}},
    }
    (tmp_path / "stage.json").write_text('{"id":"test","validation":{}}')
    grove.patch(tmp_path / "missing.cs", tmp_path)
    assert grove.verify(tmp_path, report) == {"enabled": False}
    report["cell"]["visuals"]["touge_grove_triangles"] = 1
    with pytest.raises(ValueError, match="Unexpected"):
        grove.verify(tmp_path, report)
    (tmp_path / "render").mkdir()
    (tmp_path / "render/touge_grove.dds").touch()
    with pytest.raises(ValueError, match="Unregistered"):
        grove.verify(tmp_path, report)


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "missing",
        "strided",
        "nan",
        "1.01",
        "reversed",
        "index",
        "offset",
        "material",
        "count",
        "format",
        "short",
    ],
)
def test_hash_matched_bad_inputs_still_fail(tmp_path, case):
    report = _stage(tmp_path, case)
    with pytest.raises(ValueError):
        grove.verify(tmp_path, report)


@pytest.mark.parametrize(
    "file", ["stage.json", "render/touge_grove.glb", "render/touge_grove.dds"]
)
def test_changed_after_build(tmp_path, file):
    report = _stage(tmp_path)
    assert grove.verify(tmp_path, report) == {"enabled": True, "triangles": 2}
    with (tmp_path / file).open("ab") as changed:
        changed.write(b" ")
    with pytest.raises(ValueError, match="Stale|hashes"):
        grove.verify(tmp_path, report)


def test_registered_canopy_is_bound_to_supporting_vista(tmp_path):
    report = _stage(tmp_path)
    stage = tmp_path / "stage.json"
    doc = json.loads(stage.read_bytes())
    vista = tmp_path / "render/vista.glb"
    vista.write_bytes(b"original")
    doc["validation"]["horizon"] = {"vista_sha256": project.sha(vista)}
    doc["validation"]["grove"]["vista_sha256"] = project.sha(vista)
    stage.write_text(json.dumps(doc))
    report["cell"]["visuals"]["touge_grove_stage_sha256"] = project.sha(stage)
    assert grove.verify(tmp_path, report)["enabled"]
    vista.write_bytes(b"changed")
    with pytest.raises(ValueError, match="supporting vista"):
        grove.verify(tmp_path, report)


@pytest.mark.parametrize(("key", "value"), [("enabled", False), ("collision", True)])
def test_disabled_or_physical_shell_is_ineligible(tmp_path, key, value):
    report = _stage(tmp_path)
    stage = tmp_path / "stage.json"
    doc = json.loads(stage.read_bytes())
    doc["validation"]["grove"][key] = value
    stage.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Stale"):
        grove.verify(tmp_path, report)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sections", ["touge_grove", "touge_grove"]),
        ("materials", ["MI_touge_grove", "MI_road"]),
        ("materials", ["MI_road", "MI_touge_apron"]),
        ("touge_grove_glb_sha256", "0" * 64),
        ("touge_grove_dds_sha256", "0" * 64),
        ("touge_grove_triangles", 12),
        ("triangles_total", 1),
    ],
)
def test_report_must_match_once_at_same_slot(tmp_path, key, value):
    report = _stage(tmp_path)
    report["cell"]["visuals"][key] = value
    with pytest.raises(ValueError, match="Wrong grove"):
        grove.verify(tmp_path, report)


def test_other_stages_and_non_private_paths_fail(tmp_path):
    report = _stage(tmp_path)
    report["stage"] = "koji"
    with pytest.raises(ValueError, match="Wrong stage"):
        grove.verify(tmp_path, report)
    src = tmp_path / "Visuals.cs"
    src.write_bytes(b"do not touch")
    with pytest.raises(ValueError, match="private"):
        grove.patch(src, tmp_path)
    assert src.read_bytes() == b"do not touch"


def test_pinned_grove_is_separate_from_ground_and_budgeted(tmp_path):
    path = ROOT / ".work/acr/ACRMapGenerator/builder/tools/acr-ref/Visuals.cs"
    if not path.is_file():
        pytest.skip("Optional local ACRMapGenerator sources absent")
    _stage(tmp_path)
    src = tmp_path / "touge-vista-src/tools/acr-ref/Visuals.cs"
    src.parent.mkdir(parents=True)
    text = render_builder.adapt(
        horizon_builder.adapt(path.read_text(encoding="utf8")), "a" * 64, "b" * 64
    )
    src.write_text(text, encoding="utf8")
    with pytest.raises(ValueError, match="apron pass"):
        grove.patch(src, tmp_path)
    apron.patch(
        src,
        {
            "enabled": True,
            "surface": "touge_surface.glb",
            "triangles": 12,
            "sha256": "c" * 64,
            "surface_sha256": "a" * 64,
            "outputs": {".dds": "d" * 64},
            "refined_sha256": "f" * 64,
            "collision_changed": False,
        },
    )
    original = src.read_text(encoding="utf8")
    grove.patch(src, tmp_path)
    patched = src.read_text(encoding="utf8")
    assert (
        patched.index("vistaBuilt = ")
        < patched.index("sections.Add(grove)")
        < patched.index("= BuildObjects(")
    )
    assert "grove.Uv.Add(uv)" in patched
    assert patched.index("AddTri(grove") < patched.index(
        "grove.Nrm[i] = Vector3.Normalize(n)"
    )
    assert "groveIndices.Length != 6" in patched
    with pytest.raises(ValueError, match="apron pass"):
        grove.patch(src, tmp_path)
    for changed in [
        original.replace("vistaBuilt = ", "vistaBuilt= "),
        original + grove.HOOK,
        original.replace("var up = -cr;", "var up = cr;"),
    ]:
        src.write_text(changed, encoding="utf8")
        with pytest.raises(ValueError, match="insertion point"):
            grove.patch(src, tmp_path)
        assert src.read_text(encoding="utf8") == changed
