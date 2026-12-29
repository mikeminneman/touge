"""Compare upper forest returns with the prepared silhouette at a surveyed view.

This is a same-survey geometry diagnostic. It does not use pixels as geometry
or model native vegetation, foreground occlusion, game shading or performance.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import trimesh
from matplotlib.figure import Figure

from touge import grove, project, survey
from touge.acr import _require


def project_screen(points, camera):
    yaw, pitch, roll = np.radians(camera["orientation_deg"])
    h = np.array([np.sin(yaw), np.cos(yaw), 0])
    across = np.array([np.cos(yaw), -np.sin(yaw), 0])
    up = -h * np.sin(pitch) + [0, 0, np.cos(pitch)]
    forward = h * np.cos(pitch) + [0, 0, np.sin(pitch)]
    frame = np.array(
        [
            across * np.cos(roll) + up * np.sin(roll),
            -across * np.sin(roll) + up * np.cos(roll),
            forward,
        ]
    )
    p = (points - np.asarray(camera["eye_enh_m"])) @ frame.T
    f = camera["focal_px"]
    px = (
        p[:, :2] / np.where(p[:, 2:] > 0, p[:, 2:], np.nan) * [f, -f]
        + np.array(camera["frame_px"]) / 2
    )
    return px


def skyline(px, faces, x):
    """Minimum image y along triangle edges. Discard faces behind the camera."""
    q = px[faces]
    q = q[np.isfinite(q).all(axis=(1, 2))]
    q = q[(q[:, :, 0].min(1) <= x[-1]) & (q[:, :, 0].max(1) >= x[0])]
    out = np.full(len(x), np.inf)
    for j in range(q.shape[1]):
        a, b = q[:, j - 1], q[:, j]
        left, right = np.minimum(a[:, 0], b[:, 0]), np.maximum(a[:, 0], b[:, 0])
        starts = np.searchsorted(x, left)
        widths = np.searchsorted(x, right, side="right") - starts
        # Process in slabs to limit memory on high-detail data.
        for start in range(0, len(widths), 20000):
            w = widths[start : start + 20000]
            ids = np.repeat(np.arange(start, start + len(w)), w)
            slots = starts[ids] + np.arange(len(ids)) - np.repeat(np.cumsum(w) - w, w)
            u, v = a[ids], b[ids]
            dx = v[:, 0] - u[:, 0]
            ratio = np.divide(
                x[slots] - u[:, 0], dx, out=np.zeros(len(ids)), where=dx != 0
            )
            y = np.where(
                dx == 0,
                np.minimum(u[:, 1], v[:, 1]),
                u[:, 1] + ratio * (v[:, 1] - u[:, 1]),
            )
            np.minimum.at(out, slots, y)
    return out


def geometry(path):
    mesh = trimesh.load_scene(path, process=False).to_geometry()
    return mesh.vertices[:, [0, 2, 1]] * [1, -1, 1], mesh.faces


def check(prepared, config, camera):
    doc = json.loads((prepared / "stage.json").read_bytes())
    info = doc["validation"]["grove"]
    cfg = grove.read_config(config)
    _require(
        info["settings_sha256"] == project.sha(config)
        and info["sheets"] == cfg["sheets"],
        "Wrong survey",
    )
    ref = doc["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    _require(
        ref["crs"] == cfg["crs"]
        and np.allclose(origin, camera["origin_en_m"], rtol=0, atol=0.001),
        "Mismatched camera",
    )
    x = np.arange(camera["columns"][0], camera["columns"][1] + 1)
    _require(0 <= x[0] < x[-1] < camera["frame_px"][0], "Outside frame")
    profiles = []
    for file, key in [("vista.glb", "vista_sha256"), ("touge_grove.glb", "glb_sha256")]:
        path = prepared / "render" / file
        _require(project.sha(path) == info[key], "Unmatched display surface")
        pts, faces = geometry(path)
        profiles.append(skyline(project_screen(pts, camera), faces, x))
    bare, crown = profiles
    # Every supported square metre covers its own footprint, even at oblique angles.
    start, soil, distance, height, seen = grove.read_grid(cfg)
    k = np.argwhere((height >= 4) & seen & (distance <= 4))
    xy = k + start + 0.5
    lo, hi = np.asarray(cfg["box"]).reshape(2, 2)
    keep = ((xy >= lo) & (xy < hi)).all(1)
    h = (soil + height)[tuple(k[keep].T)]
    cells = np.c_[xy[keep] - origin, h]
    corners = cells[:, None, :] + np.array(
        [[-0.5, -0.5, 0], [0.5, -0.5, 0], [0.5, 0.5, 0], [-0.5, 0.5, 0]]
    )
    dense = skyline(
        project_screen(corners.reshape(-1, 3), camera),
        np.arange(len(cells) * 4).reshape(-1, 4),
        x,
    )
    _require(
        np.isfinite(bare).all() and np.isfinite(dense).all(), "Incomplete review area"
    )
    reference = np.minimum(dense, bare)
    proposal = np.minimum(crown, bare)
    out = {
        "observed_cells": len(cells),
        "columns": len(x),
        "coverage_columns": int(np.isfinite(crown).sum()),
        "settings_sha256": info["settings_sha256"],
        "glb_sha256": info["glb_sha256"],
    }
    for a, name in [(bare, "ground"), (proposal, "canopy")]:
        out[name + "_abs_px_p50_p95_max"] = (
            np.percentile(abs(reference - a), [50, 95, 100]).round(2).tolist()
        )
    return out, x, [bare, proposal, reference]


def plot(out, x, values, path):
    fig = Figure(figsize=(12, 5), facecolor="#0b191e")
    ax = fig.add_axes([0.075, 0.23, 0.89, 0.54], facecolor="#102329")
    for label, row, col, width in zip(
        ["Ground only", "Prepared forest", "1 m survey cells"],
        values,
        ["#fbab79", "#78e0ca", "#f2efe7"],
        [2, 2, 1.25],
        strict=True,
    ):
        ax.plot(x, row, lw=width, color=col, label=label)
    ax.invert_yaxis()
    ax.set_xlim(x[0], x[-1])
    ax.set_ylabel("Image row (px)", color="#bbd0cf")
    ax.set_xlabel("Image column (px)", color="#bbd0cf")
    ax.tick_params(colors="#bbd0cf")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(alpha=0.1)
    fig.text(
        0.074,
        0.895,
        "Nagao   /   The right-hand ridge at the start",
        color="#eaf4f1",
        fontsize=18,
        weight="bold",
    )
    a, b = out["ground_abs_px_p50_p95_max"], out["canopy_abs_px_p50_p95_max"]
    fig.text(
        0.075,
        0.83,
        f"Median gap to upper returns falls from {a[0]:.1f} to {b[0]:.1f} px.   95th percentile   {a[1]:.1f} → {b[1]:.1f} px.",
        color="#bad2cf",
        fontsize=12,
    )
    ax.legend(
        loc="lower center",
        ncol=3,
        frameon=False,
        labelcolor="#e1eeec",
        bbox_to_anchor=(0.5, 0.025),
    )
    fig.text(
        0.075,
        0.032,
        "Same-survey projection, 1920 × 1080. Foreground hidden. Source   Virtual Shizuoka FY2019 LP, processed by Touge, CC BY 4.0.",
        color="#b9cac8",
        fontsize=10,
    )
    fig.savefig(path, dpi=130)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("prepared", "config", "camera", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    result, x, values = check(
        args.prepared, args.config, json.loads(args.camera.read_bytes())
    )
    args.output.mkdir(parents=True, exist_ok=True)
    survey.write_json(args.output / "crest.json", result)
    plot(result, x, values, args.output / "crest.png")
    print(result)
