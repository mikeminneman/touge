"""Publish a local, reproducible comparison of Skyline's civil layers.

Run from the project root with uv run --frozen python -m scripts.civil_study.
All changes are visual. ACR packages and the historical reference stay intact.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image, ImageColor
from trimesh.visual.material import PBRMaterial

from integrations import (
    civil_amber,
    civil_asphalt,
    civil_lines,
    civil_signs,
    civil_wall,
)
from touge.acr import _require
from touge.project import sha

SITE = Path("site/generated/projects/skyline")
ARCHIVE = SITE / "history/b43"
EXPORT = Path("build/skyline/civil")
VIEWS = [
    ["Straight", 10540, 0, -4],
    ["Edge lines", 12030, 0, -5],
    ["Wall", 6800, -22, 2],
    ["Long wall", 3684, -16, -3],
    ["Asphalt", 11096, 0, -14],
    ["Kojiri", 4974, -43, 1],
    ["40 km/h", 5064, 0, -7],
    ["Dashes", 8228, 0, -5],
    ["Hakone", 2358, 0, -5],
]


def bundle(folder, source, lines, walls, signs, asphalt):
    meshes = lines["meshes"] + walls["meshes"] + signs["meshes"]
    _require(
        len({m["name"] for m in meshes}) == len(meshes)
        and all(sha(folder / m["file"]) == m["sha256"] for m in meshes)
        and sha(folder / asphalt["texture"]) == asphalt["sha256"],
        "Civil study assets disagree with their receipts",
    )
    index = {
        "version": 1,
        "project": "skyline",
        "frame": source["frame"],
        "origin": source["origin"],
        "axes": "ENU",
        "archive": 43,
        "archive_sha256": sha(ARCHIVE / "index.json"),
        "sources": source["sources"],
        "meshes": meshes,
        "views": VIEWS,
        "collision_changed": False,
        "lines": lines["report"],
        "walls": walls["walls"],
        "signs": signs["report"],
        "asphalt": asphalt,
    }
    (folder / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf8",
    )
    return index


def _texture(path, digest):
    _require(sha(path) == digest, "Stale civil material")
    with Image.open(path) as image:
        return image.convert("RGB")


def export_scene(folder, source, study, target):
    """A review GLB for the artists, using original Touge materials only.

    Include paired parts of the road (retained warm flanks and panels) and
    fixture backs. No installed game materials, photos, vehicles or collision.
    """
    context = {
        "touge_flank",
        "touge_vermilion",
        "touge_fixture_indigo",
        "touge_fixture_oxide",
        "touge_fixture_metal",
        "touge_side_curb",
    }
    scene = trimesh.Scene()
    context.difference_update(m["name"] for m in study["meshes"])
    layers = [(folder, m) for m in study["meshes"]]
    layers += [(ARCHIVE, m) for m in source["meshes"] if m["name"] in context]
    face_count = 0
    for base, spec in layers:
        name = spec["name"]
        file = base / spec["file"]
        _require(sha(file) == spec["sha256"], "Changed GLB source")
        n = spec["vertices"]
        v = np.fromfile(file, "<f4", n * 8).reshape(-1, 8)
        f = np.fromfile(file, "<u4", offset=n * 32).reshape(-1, 3)
        uv = v[:, 6:].copy()
        image = color = None
        if name == "road":
            surface = study["asphalt"]
            image = _texture(folder / surface["texture"], surface["sha256"])
            uv = v[:, :2] / surface["tile_m"]
        elif name == "paint":
            paint = source["lining_review"]
            white = source["white_finish"]
            _require(
                paint["source_sha256"] == white["texture_sha256"], "Wrong white finish"
            )
            image = _texture(ARCHIVE / paint["texture"], paint["texture_sha256"])
            a, b, c = np.array(paint["planes"])
            uv = v[:, :1] * a + v[:, 1:2] * b + c
        elif "texture" in spec:
            root = ARCHIVE if spec["kind"] == "wall" else base
            image = _texture(root / spec["texture"], spec["texture_sha256"])
        else:
            color = [*ImageColor.getrgb(spec["color"]), 255]
        material = PBRMaterial(
            name=name,
            baseColorTexture=image,
            baseColorFactor=color,
            roughnessFactor=0.86,
            metallicFactor=0,
            doubleSided=True,
        )
        uv[:, 1] = 1 - uv[:, 1]  # trimesh converts bottom-left UVs to glTF on write.
        xyz = v[:, :3].copy()
        if name == "civil_40":
            # Viewers without polygon offset need a small decal lift. Only
            # this review copy has it. Source triangles follow the road planes.
            xyz[:, 2] += 0.003
        mesh = trimesh.Trimesh(
            xyz[:, [0, 2, 1]] * [1, 1, -1],
            f,
            vertex_normals=v[:, [3, 5, 4]] * [1, 1, -1],
            visual=trimesh.visual.TextureVisuals(uv=uv, material=material),
            process=False,
        )
        scene.add_geometry(mesh, node_name=name, geom_name=name)
        face_count += len(f)
    scene.export(target)
    check = trimesh.load_scene(target, process=False)
    _require(
        set(check.geometry) == set(scene.geometry)
        and sum(len(m.faces) for m in check.geometry.values()) == face_count,
        "Incomplete review GLB",
    )
    return face_count


def generate():
    _require(
        sha(ARCHIVE / "index.json") == civil_signs.ARCHIVE_PIN,
        "Expected unmodified Skyline Build 43",
    )
    source = json.loads((ARCHIVE / "index.json").read_bytes())
    demo = SITE / "civil"
    EXPORT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=SITE) as tmp:
        work = Path(tmp)
        lines = civil_lines.generate(ARCHIVE, work)
        lines["report"]["amber_evidence"] = civil_amber.review()
        asphalt = civil_asphalt.write_asphalt(work)
        signs = civil_signs.generate(ARCHIVE, work, replacements=lines["meshes"])
        walls = civil_wall.preview(ARCHIVE, work)
        study = bundle(work, source, lines, walls, signs, asphalt)
        with TemporaryDirectory(dir=EXPORT) as tmp_export:
            glb = Path(tmp_export) / "skyline-civil.glb"
            count = export_scene(work, source, study, glb)
            review = {
                **study,
                "glb": glb.name,
                "glb_sha256": sha(glb),
                "glb_axes": "local east, up, south in metres",
                "glb_decal_lift_m": 0.003,
                "glb_triangles": count,
                "scope": "Civil layers only. Visual estimates for review. No collision.",
            }
            receipt = glb.with_suffix(".json")
            receipt.write_text(
                json.dumps(review, ensure_ascii=False, allow_nan=False, indent=2)
                + "\n",
                encoding="utf8",
            )
            for path in (glb, receipt):
                path.replace(EXPORT / path.name)
        demo.mkdir(exist_ok=True)
        # Publish the receipt last. The viewer rejects mixed generations.
        for path in sorted(work.iterdir(), key=lambda p: p.name == "index.json"):
            path.replace(demo / path.name)
        return {
            "review": str(EXPORT),
            "triangles": count,
            "lines": study["lines"],
            "walls": len(study["walls"]),
            "markings": len(study["signs"]["markings"]),
        }


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))
