"""Build the registered gate-only comparison without altering archived parents."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations import civil_signs, toll_kerb, toll_paving
from integrations import route_signs as rs
from touge.acr import _require
from touge.project import sha

MODEL = "d68d7b56655b40f686236095419945f65604a38e2e5d01e7777748ac7073f859"
WING = "ffbd7bf0e6ccb50a3db904acaa3eb3d0317fa29780c44a6cb4ace159eb425bf1"


def sources(preview, stations):
    _require(
        sha(preview / "index.json") == civil_signs.ARCHIVE_PIN
        and sha(stations / "index.json") == MODEL,
        "Expected approved B43 and station models",
    )
    scene = json.loads((preview / "index.json").read_bytes())
    models = json.loads((stations / "index.json").read_bytes())
    _require(
        scene["frame"] == models["frame"] == rs.FRAME
        and scene["origin"] == models["origin"]
        and scene["axes"] == models["axes"] == "ENU"
        and models["archive_sha256"] == civil_signs.ARCHIVE_PIN,
        "Unmatched station coordinates",
    )
    return scene, models


def perimeter(triangles):
    counts = Counter(
        tuple(sorted((tuple(a), tuple(b))))
        for tri in triangles
        for a, b in zip(tri, np.roll(tri, 1, axis=0), strict=True)
    )
    _require(max(counts.values()) == 2, "Overlapping wing triangles")
    return {edge for edge, count in counts.items() if count == 1}


def split(vertices, faces, rows, blocked):
    ids = np.array([r["ground"] for r in rows])
    _require(
        ids.dtype.kind in "iu"
        and len(ids) == 756
        and ids[0] >= 0
        and ids[-1] < len(faces)
        and np.all(ids[1:] > ids[:-1])
        and not np.intersect1d(ids, blocked).size,
        "Repeated, reordered or already paved ground",
    )
    before = vertices[faces[ids]].astype(float)
    triangles = []
    material = []
    for tri, row in zip(before, rows, strict=True):
        pieces = row.get("pieces", [(1, np.eye(3))])
        w = np.stack([piece[1] for piece in pieces])
        _require(
            w.shape[1:] == (3, 3)
            and np.allclose(w.sum(2), 1, rtol=0, atol=1e-7)
            and np.min(w) >= -1e-8
            and np.all(np.linalg.det(w) > 0)
            and abs(np.linalg.det(w).sum() - 1) < 1e-6,
            "Invalid wing subdivision",
        )
        triangles.extend(w @ tri)
        material.extend([piece[0] for piece in pieces])
    new = np.array(triangles, dtype="<f4")
    _require(
        Counter(material) == {0: 206, 1: 850}
        and np.isfinite(new).all()
        and perimeter(before[:, :, :3]) == perimeter(new[:, :, :3]),
        "Toll wing perimeter or material mismatch",
    )
    # Parent normals, UVs and heights are interpolated on the same triangle.
    # Interpolated normals are normalized in the renderer.
    return ids.tolist(), new, np.array(material)


def save(folder, name, source, v, f):
    data = folder / (name + ".bin")
    data.write_bytes(v.astype("<f4").tobytes() + f.astype("<u4").tobytes())
    spec = {
        k: source[k]
        for k in ("kind", "texture", "texture_sha256", "color")
        if k in source
    }
    return {
        **spec,
        "name": name,
        "file": data.name,
        "vertices": len(v),
        "indices": f.size,
        "triangles": f.size // 3,
        "sha256": sha(data),
    }


def generate(prepared, *, recipe=None):
    archive = rs.ARCHIVE
    stations = rs.SITE / "toll-models"
    scene, models = sources(archive, stations)
    if recipe is None:
        from integrations import toll_wing

        recipe = toll_wing.generate(prepared, archive, stations)
    paving = rs.SITE / "toll-paving.json"
    _require(
        hashlib.sha256(recipe).hexdigest() == WING
        and sha(paving) == toll_paving.REVIEW_SHA256,
        "Changed wing or parent paving",
    )
    wing = json.loads(recipe)
    _require(
        wing["model_manifest_sha256"] == MODEL
        and wing["frame"] == scene["frame"]
        and wing["origin"] == scene["origin"]
        and wing["footprint_sha256"] == models["footprints_sha256"]
        and wing["prior_paving_sha256"] == sha(paving)
        and wing["preserved_collision_sha256"] == scene["hashes"]["collision.glb"],
        "Wing registration mismatch",
    )
    atlas = {m["name"]: m for m in scene["meshes"]}
    ground = atlas["ground"]
    path = archive / ground["file"]
    _require(sha(path) == ground["sha256"], "Changed ground")
    n = ground["vertices"]
    v = np.fromfile(path, "<f4", 8 * n).reshape(-1, 8)
    f = np.fromfile(path, "<u4", offset=32 * n).reshape(-1, 3)
    prior = np.concatenate(
        [np.arange(a, b) for a, b in json.loads(paving.read_bytes())["ground"]]
    )
    ids, new, labels = split(v, f, wing["rows"], prior)
    kerb = toll_kerb.build(prepared)
    out = rs.SITE / "toll-detail"
    out.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        cap = atlas["touge_plaza_kerb"]
        meshes = [save(folder, "hakone_exit_kerb", cap, *kerb.preview)]
        for key, kind, material in [("grass", "ground", 0), ("road", "touge_apron", 1)]:
            points, faces = np.unique(
                new[labels == material].reshape(-1, 8), axis=0, return_inverse=True
            )
            meshes.append(
                save(
                    folder,
                    "hakone_wing_" + key,
                    atlas[kind],
                    points,
                    faces.reshape(-1, 3),
                )
            )
        data = {
            k: models[k]
            for k in (
                "version",
                "project",
                "archive",
                "frame",
                "archive_sha256",
                "axes",
                "origin",
                "collision_changed",
            )
        }
        data.update(
            model_manifest_sha256=MODEL,
            prior_paving_sha256=sha(paving),
            wing_sha256=WING,
            ground_sha256=ground["sha256"],
            kerb_sha256=cap["sha256"],
            ground=ids,
            meshes=meshes,
            kerb=kerb.report,
            wing=wing["stats"],
            credit=models["credit"],
        )
        index = folder / "index.json"
        index.write_text(
            json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
        for path in sorted(folder.iterdir(), key=lambda p: p == index):
            path.replace(out / path.name)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument(
        "--wing", type=Path, help="Replay a previously registered wing recipe"
    )
    args = parser.parse_args()
    detail = generate(
        args.prepared, recipe=args.wing.read_bytes() if args.wing else None
    )
    print(detail["meshes"])
