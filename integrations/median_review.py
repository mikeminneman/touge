"""Cross-check the optional visual median against the underlying prepared stage."""

import json
from collections import Counter
from pathlib import Path

import numpy as np

from touge.acr import _require
from touge.project import sha

LAYER = "touge_tapered_median"
REGISTER = "render/" + LAYER + ".json"
SURFACE = "render/touge_tapered_surface.glb"
KERB = "touge_plaza_kerb"
COUNTS = (
    "concrete_triangles",
    "paving_triangles",
    "added_triangles",
    "input_ground",
    "output_ground",
    "input_apron",
    "output_apron",
)


def changes(templates, info):
    """Accept only whole, uniquely identified, collision-free plaza strips."""
    keys = info["omitted_templates"]
    removed = Counter()
    for key in keys:
        item = templates.get(key)
        _require(
            key.startswith("touge_plaza_")
            and item
            and item.get("decor") is True
            and item.get("source") == "Touge visual plaza proposal"
            and not any(b["shapes"] for b in item["bodies"])
            and "acr_strip" in item,
            "Unknown or physical median strip",
        )
        spec = item["acr_strip"]
        stem = Path(spec["texture"]).stem
        _require(
            spec["texture"] == f"render/{stem}.dds" and len(spec["line"]) >= 2,
            "Unregistered median texture or geometry",
        )
        removed[stem] += 4 * (len(spec["line"]) - 1)
    _require(
        len(keys) == len(set(keys)) == 26
        and dict(removed)
        == info["removed"]
        == {KERB: 220, "touge_plaza_hazard": 20, "touge_plaza_reflector": 20}
        and type(info["concrete_triangles"]) is int
        and info["concrete_triangles"] > 0,
        "Incorrect or overlapping median omissions",
    )
    removed[KERB] -= info["concrete_triangles"]
    return {k: -v for k, v in removed.items()}


def _counts(info):
    _require(
        all(type(info[k]) is int and info[k] >= 0 for k in COUNTS)
        and info["input_ground"] + info["added_triangles"]
        == info["output_ground"] + info["concrete_triangles"] + info["paving_triangles"]
        and info["input_apron"] + info["paving_triangles"] == info["output_apron"]
        and info["collision_changed"] is False,
        "Median terrain and material counts disagree",
    )


def summary(info):
    _counts(info)
    return {
        **{k: info[k] for k in ("sha256", "surface_sha256", *COUNTS)},
        "omitted": len(info["omitted_templates"]),
        "net_triangles": info["added_triangles"] - sum(info["removed"].values()),
    }


def signature(visuals):
    """Keep the matched dry control mandatory, including its marker and island choices."""
    if LAYER not in visuals:
        return None
    row = visuals[LAYER]
    _counts(row)
    earlier = visuals["touge_approach_paint"]
    island = visuals["touge_island_finish"]
    _require(
        earlier["output_apron"] == row["input_apron"]
        and island["ground"] == row["input_ground"]
        and earlier["surface_sha256"] == island["surface_sha256"]
        and island["collision_changed"] is earlier["collision_changed"] is False,
        "Wrong approach or island before median",
    )
    return {
        **{k: row[k] for k in ("surface_sha256", *COUNTS)},
        "approach": earlier["surface_sha256"],
        "island": island["binary_sha256"],
        "markers": visuals.get("touge_marker_finish"),
    }


def registration(prepared, visuals=None, paths=None):
    """Verify archive/file/receipt pairing. The producer replays the exact cut separately."""
    register = prepared / REGISTER
    enabled = register.is_file()
    _require(
        enabled == (prepared / SURFACE).is_file()
        and (visuals is None or enabled == (LAYER in visuals))
        and (
            paths is None
            or (
                paths.get("tapered_median", False) is enabled
                and enabled == ("tapered_median_sha256" in paths)
            )
        ),
        "Missing or unselected tapered median",
    )
    if not enabled:
        return None
    raw = json.loads(register.read_bytes())
    info = {**raw, "sha256": sha(register)}
    _counts(info)
    _require(
        info["enabled"] is True
        and info["stage"] == "skyline"
        and info["surface_sha256"] == sha(prepared / SURFACE)
        and info["stage_sha256"] == sha(prepared / "stage.json")
        and info["collision_sha256"] == sha(prepared / "collision.glb")
        and info["credit"].strip()
        and info["warning"].strip()
        and len(info["concrete_faces"]) == info["concrete_triangles"]
        and len(info["paving_faces"]) == info["paving_triangles"],
        "Wrong median surface, inputs or evidence",
    )
    if visuals is not None:
        signature(visuals)
        row = visuals[LAYER]
        _require(
            all(row[k] == info[k] for k in ("sha256", "surface_sha256", *COUNTS)),
            "Changed median material report",
        )
    if paths is not None:
        _require(
            paths.get("turn_paint") is paths.get("island_finish") is True
            and paths["tapered_median_sha256"] == info["sha256"],
            "Stale median selection or missing earlier finish",
        )
    return info


def concrete_mesh(points, faces, ids, z0):
    """Keep the single native kerb texture and exact final section geometry."""
    from integrations import stage_preview, tapered_median

    index, rev = np.unique(faces[ids], return_inverse=True)
    v = points[index]
    return stage_preview.local(v, z0), rev.reshape(-1, 3), tapered_median.uv(v)


def combine(existing, patch):
    v, f, uv = existing
    p, g, tex = patch
    _require(
        len(g) > 0
        and g.ndim == 2
        and g.shape[1] == 3
        and g.min() >= 0
        and g.max() < len(p)
        and tex.shape == (len(p), 2)
        and np.isfinite(tex).all()
        and np.isfinite(p).all(),
        "Invalid median strip preview",
    )
    return np.vstack((v, p)), np.vstack((f, g + len(v))), np.vstack((uv, tex))
