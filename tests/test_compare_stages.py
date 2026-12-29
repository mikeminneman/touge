"""Two tiny self-contained package fixtures. No private game data required."""

import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import compare_stages as compare
finally:
    sys.path.pop(0)


def write(file, data):
    file.write_text(json.dumps(data), encoding="utf-8")


def build(root, *, texture=1, height=0, shift=0, timing=1, note=1):
    folder = root / "ir"
    render = folder / "render"
    dist = root / "dist"
    render.mkdir(parents=True)
    dist.mkdir()
    xyz = np.array([[0, height, 0], [0, 0, 1], [1, 0, 0], [1, 0, 1]], "<f4")
    position = compare.acr._position_digest(xyz)
    binary = xyz.tobytes() + struct.pack("<3I", 0, 1, 2)
    codes = ("TSD+", "GRS+", "RoadLine")
    doc = {
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": 48},
            {"buffer": 0, "byteOffset": 48, "byteLength": 12},
        ],
        "accessors": [
            {"componentType": 5126, "type": "VEC3", "bufferView": 0, "count": 4},
            {"componentType": 5125, "type": "SCALAR", "bufferView": 1, "count": 3},
        ],
        "materials": [{"name": name} for name in codes],
        "nodes": [{"mesh": 0}],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": 0}, "indices": 1, "material": i}
                    for i in range(3)
                ]
            }
        ],
    }
    header = json.dumps(doc).encode()
    header += b" " * (-len(header) % 4)
    (folder / "collision.glb").write_bytes(
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(header) + len(binary), len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )
    dds = bytearray(128)
    dds[:4] = b"DDS "
    dds[84:88] = b"DXT1"
    struct.pack_into("<II8xI", dds, 12, 1, 1, 1)
    block = bytes([texture]) * 8
    (render / "touge_vista.dds").write_bytes(dds + block)
    (render / "vista.glb").write_bytes(b"private test vista")
    digest = sha(render / "touge_vista.dds")
    stage = {
        "id": "testroad",
        "name": "Private user",
        "collision": {"triangles": 3},
        "surfaces": [{"code": name, "triangles": 1} for name in codes],
        "centreline": [[0, 0, 0], [1, 0, 0]],
        "gates": [{"crossing": [x, 0, 0]} for x in (0, 1)],
        "timing": [{"gate": timing}],
        "length_m": 1,
        "total_distance_m": 2,
        "pacenotes": {"tokens": [note]},
        "objects": {"instances": [{"position": [shift, 0, 0]}], "templates": {}},
        "validation": {
            "gate_rows": [0, 1],
            "columns": 2,
            "position_sha256": position,
            "paint": {"position_sha256": position},
            "terrain": {"position_sha256": position},
            "horizon": {
                "albedo_sha256": digest,
                "vista_sha256": sha(render / "vista.glb"),
            },
        },
    }
    visual = {
        "vista": {"albedo_sha256": digest, "uv": "TEXCOORD_0", "triangles": 3},
        "materials": ["MI_touge_vista"],
        "sections": ["vista"],
        "triangles_total": 11,
        "edge_posts": 0,
        "export_bytes": "1 -> 100",
        "objects": {
            "instances": 1,
            "decor_instances": 0,
            "decor_triangles": 0,
            "by_reference": {"bytes": 0, "instances": 0, "components": 0, "meshes": []},
        },
    }
    report = {
        "stage": "testroad",
        "checks": {"done": True, "failures": 0},
        "placement": {"x": 1},
        "cell": {"visuals": visual},
        "options": {
            "package_root": "/Game/Example",
            "additive": True,
            "objects": str(root),
        },
        "baked": {
            "dr2_triangles": 3,
            "dr2_triangles_per_material": dict.fromkeys(codes, 1),
            "dr2_cropped": 0,
            "uexp_bytes": "0 -> 5",
        },
        "tables": {
            "pacenotes": {
                "dr2_tokens": 1,
                "dr2_tokens_mapped": 1,
                "rows": 1,
                "corner_tokens": 1,
                "report": str(root),
            }
        },
    }
    write(folder / "stage.json", stage)
    write(root / "report.json", report)
    for stem in ("s_example", "registry"):
        for ext in ("ucas", "utoc", "pak"):
            (dist / f"zz_touge_{stem}_P.{ext}").write_bytes(b"a")
    (dist / "zz_touge_s_example_P.ucas").write_bytes(
        struct.pack("<4I8s3I8s3I", 1, 1, 1, 8, b"PF_DXT1", 0, 1, 0, block, 1, 1, 1)
    )
    file = root / "paths.json"
    write(
        file,
        {
            "prepared": "ir",
            "report": "report.json",
            "source": "dist",
            "id": "Example",
            "location": "Private user",
        },
    )
    write(file.with_suffix(".cost.json"), compare.visual_cost.audit(file))
    return file


def test_texture_changes_keep_registered_geometry_and_private_details_local(
    tmp_path, capsys
):
    a = build(tmp_path / "Private user")
    b = build(tmp_path / "Other", texture=2)
    b.with_suffix(".cost.json").unlink()
    result = compare.compare(a, b)
    assert result["material_only_compatible"]
    assert result["recipe"]["compact"] == [False, False]
    assert result["cost_receipt"] == [True, False]
    assert list(result["texture_changes"]) == ["vista"]
    assert (
        result["registration"]["stage_ir"][0] != result["registration"]["stage_ir"][1]
    )
    assert compare.main([str(a), str(b), "--json", "--material-only"]) == 0
    data = capsys.readouterr().out
    assert json.loads(data) == result
    for text in (data, compare.markdown(result)):
        assert "Private user" not in text and tmp_path.name not in text
        assert "/Game/" not in text and "Example" not in text
        assert text.isascii()


@pytest.mark.parametrize(
    ("kw", "label"),
    [
        ({"height": 0.004}, "collision"),
        ({"shift": 0.1}, "objects"),
        ({"timing": 2}, "timing"),
        ({"note": 2}, "pace_notes"),
    ],
)
def test_guard_catches_equal_size_changes(tmp_path, kw, label):
    a = build(tmp_path / "a")
    b = build(tmp_path / "b", **kw)
    result = compare.compare(a, b)
    assert label in result["unexpected_for_material_only"]
    assert compare.main([str(a), str(b), "--material-only"]) == 1
    assert compare.main([str(a), str(b)]) == 0


@pytest.mark.parametrize(
    "case",
    [
        "stale cost",
        "stale surface",
        "bad report",
        "recipe",
        "unknown leaf strength",
        "leaf without detail",
        "missing flank",
        "missing approach",
        "missing coping",
        "wrong placement",
        "packed",
        "stage",
        "cropped",
    ],
)
def test_stale_inputs_stop_without_path_leak(tmp_path, capsys, case):
    file = build(tmp_path / "Private user")
    root = file.parent
    paths = compare._read(file)
    if case == "stale cost":
        write(file.with_suffix(".cost.json"), {})
    elif case == "stale surface":
        (root / "ir/render/vista.glb").write_bytes(b"x" * len(b"private test vista"))
    elif case == "packed":
        (root / "dist/zz_touge_s_example_P.ucas").write_bytes(b"changed")
    elif case == "recipe":
        write(file, {**paths, "grove": True})
    elif case == "unknown leaf strength":
        write(file, {**paths, "grove_detail": True, "leaf_strength": str(root)})
    elif case == "leaf without detail":
        write(file, {**paths, "leaf_strength": "0.73", "grove_detail": False})
    elif case == "missing approach":
        write(file, {**paths, "approach_paint": True, "approach_sha256": "0" * 64})
    elif case == "missing flank":
        write(file, {**paths, "flank_trial": "extended", "flank_sha256": "0" * 64})
    elif case == "missing coping":
        write(file, {**paths, "coping": True})
    elif case == "wrong placement":
        write(file, {**paths, "report": str(tmp_path / "Private user missing")})
    elif case == "stage":
        path = root / "ir/stage.json"
        data = compare._read(path)
        data["validation"]["position_sha256"] = "0" * 64
        write(path, data)
    else:
        report = compare._read(root / "report.json")
        if case == "cropped":
            report["baked"]["dr2_cropped"] = 1
        else:
            report["checks"]["done"] = False
        write(root / "report.json", report)
    assert compare.main([str(file), str(file)]) == 2
    captured = capsys.readouterr()
    assert not captured.out and "Private user" not in captured.err


def test_budget_ceiling_and_independent_archive_guard(tmp_path, monkeypatch):
    file = build(tmp_path / "a")
    assert compare.main([str(file), str(file), "--max-triangles", "10"]) == 1
    assert compare.main([str(file), str(file), "--max-mib", "0.00001"]) == 1
    assert compare.main([str(file), str(file), "--max-mib", "nan"]) == 2
    monkeypatch.setattr(compare, "ROOT", tmp_path)
    path = tmp_path / "site/generated/projects/testroad/history/b1/index.json"
    path.parent.mkdir(parents=True)
    cost = compare._read(file.with_suffix(".cost.json"))
    hashes = {
        "report": sha(file.parent / "report.json"),
        "stage.json": sha(file.parent / "ir/stage.json"),
        "collision.glb": cost["collision_sha256"],
        "mesh.npz": "f" * 64,
    }
    data = {
        "project": "testroad",
        "archive": 1,
        "hashes": hashes,
        "build": {"triangles": 11, "package_bytes": cost["package_bytes"]},
    }
    write(path, data)
    assert compare.inspect(file)["archive"] == 1
    hashes["collision.glb"] = "0" * 64
    write(path, data)
    with pytest.raises(ValueError, match="Archive"):
        compare.inspect(file)


def test_rejected_arguments_do_not_echo_local_paths(tmp_path, capsys):
    private = str(tmp_path / "Private user")
    with pytest.raises(SystemExit) as exc:
        compare.main(["first", "second", "--max-mib", private])
    assert exc.value.code == 2
    assert "Private user" not in capsys.readouterr().err


def test_path_fence_recipe_links_placement_identity_and_mode():
    run = {"path_fence": "survey", "path_fence_sha256": "2" * 64}
    meta = {
        "horizon": {},
        "path_fence": {"mode": "survey", "collision": False, "strip_sha256": "2" * 64},
    }
    report = {"options": {}}
    assert compare._recipe(run, report, meta, {})["path_fence"] == "survey"
    for row in [
        {},
        {**run, "path_fence": "measured"},
        {**run, "path_fence_sha256": "1" * 64},
    ]:
        with pytest.raises(ValueError, match="Path fence"):
            compare._recipe(row, report, meta, {})
