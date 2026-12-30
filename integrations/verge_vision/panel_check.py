"""Reject direct pixel overlays on unmatched stills using the B43 transverse panels."""

import numpy as np
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .camera import camera
from .studio import FRAME, PRIVATE, PROJECT, digest, read, register, require

# Approximate centres of the first four clearly visible crossbands, near to far,
# on the registered screenshots. Their panel identities and edge widths are unknown.
MARKS = {
    "3644": [[1096, 953], [1092, 869], [1090, 818], [1081, 787]],
    "3645": [[1322, 1039], [1281, 946], [1242, 890], [1203, 855]],
}


def centres():
    folder = PRIVATE.parent / "grass/editor/Exchange"
    panels = folder / "touge_vermilion.json"
    scene = read(folder / "scene.json")
    route = PROJECT / "ride/index.json"
    require(
        scene["frame"] == FRAME
        and scene["archive"] == 43
        and scene["anchor_enu_m"] == [2205, -7254, 39]
        and digest(panels)
        == "99da7d281dfbfc50f7a5db5f1eea178272651f54f9c5c0d58bb86bb33e45fa05"
        and digest(route)
        == "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
        "Wrong road or studio",
    )
    xyz = np.array(read(panels)["pos"]) * [0.01, -0.01, 0.01]
    tree = cKDTree(xyz)
    n, labels = connected_components(tree.sparse_distance_matrix(tree, 1.35))
    require(n == 40, "Missing Minami bands")
    mid = np.array(
        [(xyz[labels == i].min(0) + xyz[labels == i].max(0)) * 0.5 for i in range(n)]
    )
    path = np.array(read(route)["path"])
    ids = cKDTree(path[:, 1:3]).query(mid[:, :2] + scene["anchor_enu_m"][:2])[1]
    guide = path[ids, 7]
    require(
        guide.min() > 11448
        and guide.max() < 11574
        and np.min(np.diff(sorted(guide))) > 2,
        "Ambiguous panel order",
    )
    return mid[np.argsort(guide)]


def compare(pose, xyz, observed):
    """Minimum unwarped RMS across all consecutive, in-frame band hypotheses."""
    marks = np.asarray(observed, float)
    require(
        marks.shape == (4, 2)
        and np.isfinite(marks).all()
        and (np.diff(marks[:, 1]) < 0).all(),
        "Expected four ordered marks",
    )
    k, r, eye = camera(pose)
    q = (xyz - eye) @ r.T
    uv = (q @ k.T)[:, :2] / np.maximum(q[:, 2:3], 1e-6)
    visible = (q[:, 2] > 0.05) & ((uv >= 0) & (uv < [1920, 1080])).all(1)
    errors = [
        np.sqrt(np.mean(np.sum((uv[i : i + 4] - marks) ** 2, axis=1)))
        for i in range(len(uv) - 3)
        if visible[i : i + 4].all()
    ]
    return round(float(min(errors)), 1) if errors else None


def check():
    xyz = centres()
    poses = {k: v for k, v in register("Minami", True)[1].items() if not v["offset_m"]}
    result = {}
    for stamp, points in MARKS.items():
        residuals = {k: compare(pose, xyz, points) for k, pose in poses.items()}
        rms, key = min((v, k) for k, v in residuals.items() if v is not None)
        result[stamp] = {
            "observed": points,
            "raw_px": residuals,
            "nearest": key,
            "rms_px": rms,
            "registered": False,
        }
    return result


if __name__ == "__main__":
    print(check())
