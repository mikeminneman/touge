"""Verify a B38 material study and translate its terrain IDs to the browser.

The browser changes a colour only. The physical and visible mesh buffers
remain unchanged. A separate view shows the compact rim discrepancy.
"""

import hashlib

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge.acr import _require

# Ordered XYZ digests of the independent, opt-in proxy audit. Both sets are
# pinned to this particular control. A new scene needs a new review.
GROUPS = {
    "strict": (
        "connected_strict",
        306,
        "d4189661f20553b72be026c33fa6b1e067bc0143344aeb11eb135a0fe5f4a4c1",
    ),
    "material": (
        "connected_material_only",
        319,
        "f1a715b687a1fe381db3d6a7097d5288677ce1c4099e2d7de3266a8cb5cd7ab1",
    ),
}


def face_map(points, faces, xyz, base):
    """Match by centre and all three original corners, independent of winding."""
    expected = xyz[:, :, [0, 2, 1]].astype(float) * [1, -1, 1] - [0, 0, base]
    centres = expected.mean(axis=1)
    lo = centres.min(axis=0) - 1
    hi = centres.max(axis=0) + 1
    # Limit the search to a bounding box. Require a unique archive match.
    all_centres = points[faces].mean(axis=1, dtype=float)
    candidates = np.flatnonzero(
        np.all((all_centres >= lo) & (all_centres <= hi), axis=1)
    )
    _require(len(candidates) >= 2, "No local browser surface")
    distances, match = cKDTree(all_centres[candidates]).query(centres, k=2)
    _require(
        distances[:, 0].max() < 1e-5 and distances[:, 1].min() > 0.0001,
        "Missing or ambiguous terrain face",
    )
    ids = candidates[match[:, 0]]
    _require(len(np.unique(ids)) == len(ids), "Duplicated terrain face")
    actual = points[faces[ids]]
    delta = np.linalg.norm(actual[:, :, None, :] - expected[:, None, :, :], axis=3)
    close = delta < 1e-5
    _require(
        np.all(close.sum(1) == 1) and np.all(close.sum(2) == 1),
        "Mismatched ground corners",
    )
    return ids


def checked(group, lookup, count, digest, strict):
    ids = group["ids"]
    _require(
        len(ids) == group["count"] == count and ids == sorted(set(ids)),
        "Unordered or duplicated proxy IDs",
    )
    rows = [lookup[k] for k in ids]
    for row in rows:
        overlap = row["collision_overlap_m2"]
        _require(
            row["role"] == "ground"
            and row["prior_obstacle"] is True
            and row["survey"] == "supported"
            and row["display_overlap_m2"] == 0
            and row["component"] >= 0
            and (
                (
                    row["controls"] == []
                    and row["reason"] == "screened"
                    and overlap == 0
                    and row["strict_component"] >= 0
                )
                or (
                    not strict
                    and row["controls"] == ["collision_rim_residual"]
                    and row["reason"] == "collision_rim_residual"
                    and 0 < overlap < 0.001
                    and row["strict_component"] == -1
                )
            ),
            "Other protection or clearance issue",
        )
    xyz = np.array([r["xyz"] for r in rows], dtype="<f4")
    _require(
        xyz.shape == (count, 3, 3)
        and np.isfinite(xyz).all()
        and hashlib.sha256(xyz.tobytes()).hexdigest() == digest == group["tri_sha256"],
        "Unreviewed footprint",
    )
    return xyz


def reviewed(doc, scene, receipt, points, faces, region):
    _require(
        doc["schema"] == "touge.proxy-review.v1"
        and doc["trial"] is True
        and doc["control"] == "B38"
        and scene["archive"] == 38
        and scene["project"] == "skyline",
        "Unknown proxy audit",
    )
    pins = doc["sha256"]
    _require(
        pins["fit"] == receipt
        and all(
            pins[k] == scene["hashes"][k]
            for k in (
                "stage.json",
                "collision.glb",
                "render/touge_surface.json",
                "render/touge_apron.json",
                "render/touge_tapered_median.json",
                "render/touge_tapered_surface.glb",
            )
        ),
        "Different proxy control",
    )
    lookup = {f["id"]: f for f in doc["faces"]}
    _require(len(lookup) == len(doc["faces"]), "Duplicate audit entry")
    out = {}
    for key, (name, count, digest) in GROUPS.items():
        group = doc["groups"][name]
        xyz = checked(group, lookup, count, digest, key == "strict")
        ids = face_map(points, faces, xyz, scene["origin"][2])
        geom = sh.polygons(points[faces[ids], :2])
        shape = sh.union_all(geom)
        _require(
            len(sh.get_parts(shape)) == (3 if key == "strict" else 1)
            and abs(shape.area - group["area"]) < 1e-6
            and abs(shape.area - float(sh.area(geom).sum())) < 1e-6
            and shape.distance(region) > 0.85,
            "Unexpected connectivity or divider conflict",
        )
        out[key] = {"ids": sorted(ids.tolist()), "area": float(shape.area)}
    _require(
        set(out["strict"]["ids"]) < set(out["material"]["ids"]),
        "Incompatible study groups",
    )
    extra = set(doc["groups"][GROUPS["material"][0]]["ids"]) - set(
        doc["groups"][GROUPS["strict"][0]]["ids"]
    )
    residual = sum(lookup[k]["collision_overlap_m2"] for k in sorted(extra))
    _require(
        len(extra) == 13 and abs(residual - 0.00780434) < 1e-7, "Changed collision rim"
    )
    out["overlap_m2"] = residual
    return out
