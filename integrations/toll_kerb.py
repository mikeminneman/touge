"""Rebuild only the registered Hakone exit cap over the B43 post-median slot."""

import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from integrations import civil_signs, gutter_extension, median_review, route_signs
from integrations import stage_preview as pv
from scripts import exit_kerb_geometry as geom
from scripts import review_exit_kerb as review
from touge.acr import _require

SECTION = review.KERB
FIRST = 400
REMOVED = 40
ADDED = 224
BEFORE = 3153
AFTER = BEFORE - REMOVED + ADDED
REGISTER_PIN = "b255ac064450d45433211dd0b43aa1640df04b1d18331154bb71d57dd4320b44"
NATIVE_PINS = (
    "5cf443ae9d6aaee5d8aecb8eadc951d4052ee0b9c029a9a223ac6e90077309bf",
    "772be9696167c775ced6d0d91f452ddf078eff19d346f418a219280e228635fc",
    "cfc73026a05f6d6f90369cc124c6330987ad02971528bba62ff3ac0a327505f1",
    "f10a5819ecc2aa07008602fbf6b81242400affed925ebada275c5b08f1b4f719",
)
# Placement from the B43 report. Only used to check quantization of this derivative.
PLACEMENT = {
    "theta_deg": 66,
    "cx": 1739.4946551744506,
    "cz": 4228.4396321924505,
    "tx": -645.4858907754333,
    "tz": -111.61082682156677,
    "dy": -479.45233154296875,
}


@dataclass(frozen=True)
class Replacement:
    preview: tuple[np.ndarray, np.ndarray]
    patch: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]
    report: dict


def register():
    raw = review.REGISTER.read_bytes().replace(b"\r\n", b"\n")
    _require(
        hashlib.sha256(raw).hexdigest() == REGISTER_PIN, "Changed exit kerb register"
    )
    return tomllib.loads(raw.decode("utf-8"))


def replacement_preview(v, f, old, patch, pins):
    """Remove only registered preview quads. Their back faces are non-adjacent."""
    material = geom.replace_material(v, f, old, patch, pins)
    _require(
        len(f) == BEFORE
        and len(v) == 5601
        and material["source_indices"] == [*range(200, 220), *range(1450, 1470)],
        "Expected post-median B43 kerb",
    )
    selected = np.ones(len(f), bool)
    selected[material["source_indices"]] = False
    keep, remap = np.unique(f[selected], return_inverse=True)
    a, b = patch
    verts = np.vstack([v[keep], a])
    faces = np.vstack([remap.reshape(-1, 3), b + len(keep)]).astype("<u4")
    _require(
        len(verts) == 5765
        and len(faces) == AFTER
        and geom.digest(verts[faces]) == material["section_sha256"]
        and np.array_equal(verts[faces[:-ADDED]], v[f[selected]]),
        "Changed protected post-median kerb",
    )
    return (verts, faces), material


def native_patch(panels, patch, z0):
    """IR metres, indices, IR normals and unmodified UV. No winding flip."""
    v, faces = patch
    points = np.vstack([p.pts for p in panels for _ in range(2)])
    uv = np.vstack([p.uv for p in panels for _ in range(2)]).astype("<f4")
    _require(
        len(points) == 244
        and faces.shape == (ADDED, 3)
        and np.array_equal(pv.local(points, z0).astype("<f4"), v[:, :3])
        and np.array_equal(uv, v[:, 6:]),
        "Inconsistent native kerb positions or UV",
    )
    # Keep direct IR positions to avoid re-rounding the local elevation difference.
    points = points.astype("<f4")
    normals = v[:, [3, 5, 4]].copy()
    normals[:, 2] *= -1
    result = points, faces.astype("<u4"), normals, uv
    check_winding(result)
    return result


def check_winding(patch):
    """Check the handedness change in Placement.ToUe and Facades.Quad."""
    points, faces, normals, uv = patch
    _require(
        points.shape == normals.shape == (244, 3)
        and faces.shape == (ADDED, 3)
        and uv.shape == (244, 2)
        and faces.dtype.kind in "iu"
        and faces.min() >= 0
        and faces.max() < 244
        and np.isfinite(uv).all()
        and np.allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-6, rtol=0),
        "Invalid exit kerb attributes",
    )
    a = np.radians(PLACEMENT["theta_deg"])
    s, c = np.sin(a), np.cos(a)
    rotation = np.array([[c, 0, s], [-s, 0, c], [0, 1, 0]])
    pl = PLACEMENT
    ue = (points - [pl["cx"], 0, pl["cz"]]) @ rotation.T + [
        pl["tx"],
        pl["tz"],
        pl["dy"],
    ]
    ue = (100 * ue).astype("<f4")
    triangles = geom.normals(ue[faces].astype(float))
    dot = (triangles[:, None, :] * (normals @ rotation.T)[faces]).sum(axis=2)
    _require(dot.max() < -0.98, "Reversed native kerb winding or normal")
    return float(dot.max())


def build(prepared: Path) -> Replacement:
    """Read registered controls, without changing any archived or prepared files."""
    cfg = register()
    src = cfg["source"]
    view = route_signs.ARCHIVE
    review.exact(view / "index.json", civil_signs.ARCHIVE_PIN)
    index = review.read(view / "index.json")
    pins = index["hashes"]
    terrain = "render/" + gutter_extension.SURFACE
    for key in (
        "stage.json",
        "collision.glb",
        f"render/{SECTION}.dds",
        median_review.REGISTER,
        median_review.SURFACE,
        "render/" + gutter_extension.MANIFEST,
        terrain,
    ):
        review.exact(prepared / key, pins[key])
    stage = review.read(prepared / "stage.json")
    median = review.read(prepared / median_review.REGISTER)
    review.exact(Path("routes/skyline.plazas.toml"), src["settings"])
    _require(
        index["frame"] == cfg["frame"]
        and index["archive"] == 43
        and stage["validation"]["plazas"]["source_sha256"] == src["settings"]
        and pins["collision.glb"] == src["collision"]
        and pins[f"render/{SECTION}.dds"] == src["material"]
        and median["strip_ranges"][SECTION] == [2380, 2720]
        and median["removed"][SECTION] == 220
        and median["concrete_triangles"] == 653
        and next(r["sha256"] for r in index["meshes"] if r["name"] == SECTION)
        == src["kerb"],
        "Wrong kerb parent or median",
    )
    z0 = index["origin"][2]
    parts, old, _, ranges = review.registered(stage, median, z0)
    foot = geom.footprint(parts)
    collision, road = review.patch_tin(prepared / "collision.glb", foot)
    grid, _ = review.support(road, stage["validation"], route_signs.SURVEY, pins, cfg)
    surfaces = {
        "collision": collision,
        "display": review.patch_tin(prepared / terrain, foot)[0],
        "preview": review.preview_tin(view, index, foot),
    }
    panels = geom.positions(cfg, parts)
    guards = geom.inspect_panels(panels, cfg, parts, grid)
    joints = geom.joints(panels, parts[62])
    sections = {
        k: [geom.check_ground(p, source) for p in panels]
        for k, source in surfaces.items()
    }
    placed = geom.check_placement(panels, PLACEMENT, surfaces)
    exposure = geom.overlap(parts, surfaces["preview"]).area
    _require(1.49 < exposure < 1.50, "Unregistered original exposure")
    patch = geom.new_mesh(panels, z0)
    preview, material = replacement_preview(
        *review.mesh(view, index, SECTION), old, patch, src
    )
    native = native_patch(panels, patch, z0)
    _require(
        tuple(geom.digest(a) for a in native) == NATIVE_PINS,
        "Changed native cap streams",
    )
    report = {
        "section": SECTION,
        "first": FIRST,
        "removed": REMOVED,
        "added": ADDED,
        "before": BEFORE,
        "after": AFTER,
        "ranges": ranges,
        "collision_changed": False,
        "original_exposure_m2": exposure,
        "guards": guards,
        "joints": joints,
        "sections": sections,
        "rounding": placed,
        "material": material,
        "placement": PLACEMENT,
        "register_lf_sha256": REGISTER_PIN,
        "patch_sha256": NATIVE_PINS,
        "warning": cfg["warning"],
        "credit": cfg["credit"],
    }
    return Replacement(
        preview,
        native,
        json.loads(json.dumps(report, default=review.jsonify, allow_nan=False)),
    )
