"""Offline placement checks. No game files or upstream checkout required."""

import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import shapely as sh

from touge import scenery

spec = importlib.util.spec_from_file_location(
    "trees", Path(__file__).resolve().parents[1] / "integrations" / "trees.py"
)
trees = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trees)


def test_tree_root_uses_triangle_plane_and_does_not_fill_gaps():
    # Two triangle planes meet diagonally. A nearest-vertex or bilinear sample
    # would place the second tree at a different height.
    v = np.array([[0, 1, 0], [0, 2, 2], [2, 2, 0], [2, 10, 2]])
    f = np.array([[0, 1, 2], [2, 1, 3]])
    points = np.array([[1, 1], [1.5, 1.5], [0, 0], [1.5, -0.01]])
    np.testing.assert_allclose(trees._heights(points, v, f), [2, 6, 1, np.nan])
    with pytest.raises(ValueError, match="Conflicting"):
        trees._heights(points, np.vstack([v, v + [0, 0.03, 0]]), np.vstack([f, f + 4]))


def test_tree_collection_agrees_with_resolved_overrides(tmp_path, monkeypatch):
    edits = tmp_path / "pass.overrides.json"
    cloud = tmp_path / "cloud.npz"
    cloud.touch()
    peaks = [
        scenery.candidate(
            f"lp/peak/{x}/0",
            "tree",
            sh.Point(138 + x * 0.001, 35),
            scenery.LIDAR,
            0.6,
            scenery.LIDAR_CREDIT,
            height_m=8,
            ground_z_m=910,
            method="canopy_peak",
        )
        for x in range(2)
    ]
    monkeypatch.setattr(scenery, "detect", lambda _: (peaks, []))
    edits.write_text(
        json.dumps({"lp/peak/0/0": {"skip": True}, "lp/peak/1/0": {"height_m": 12}})
    )
    scenery.generate(tmp_path, edits)
    a, b = trees._observations(tmp_path, edits)
    assert a["properties"]["skip"] and b["properties"]["height_m"] == 12
    edits.unlink()
    with pytest.raises(ValueError, match="stale"):
        trees._observations(tmp_path, edits)
    scenery.generate(tmp_path, edits)
    path = tmp_path / "scenery.geojson"
    saved = json.loads(path.read_bytes())
    saved["features"][0]["properties"]["height_m"] = 18
    path.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="stale"):
        trees._observations(tmp_path, edits)
    scenery.generate(tmp_path, edits)
    newer = path.stat().st_mtime + 2
    os.utime(cloud, (newer, newer))
    with pytest.raises(ValueError, match="stale"):
        trees._observations(tmp_path, edits)


def test_crown_must_clear_pavement_and_every_possible_park_pad():
    p = {
        "category": "tree",
        "source": scenery.LIDAR,
        "method": "canopy_peak",
        "ground_z_m": 910,
    }
    assert trees._reason(p, 910, 6, 39, 5) == "placed"
    assert trees._reason(p, 910, 5.9, 39, 5) == "pavement_clearance"
    assert trees._reason(p, 910, 6, 39.1, 5) == "park_clearance"
    assert trees._reason(p, 914, 6, 39, 5) == "ground_disagreement"
    assert trees._reason(p, np.nan, 6, 39, 5) == "outside_terrain"
    assert trees._reason(p | {"skip": True}, 910, 6, 39, 5) == "manual_exclusion"
    assert (
        trees._reason(p | {"source": "Procedural"}, 910, 6, 39, 5) == "not_canopy_peak"
    )


def test_tree_shape_prefers_measured_crown_and_rejects_unknown_assets():
    family = {"temperate": {"broadleaf": ["wide", "narrow"]}}
    assets = SimpleNamespace(
        MORE_PALETTES=family,
        MORE_TREES={
            name: SimpleNamespace(height=10, hx=r, hy=r, tris=500)
            for name, r in (("wide", 4), ("narrow", 2))
        },
    )
    p = {"asset": "vegetation/tree", "width_m": 6, "height_m": 15}
    name, mesh, scale = trees._choice(p, assets)
    assert name == "narrow" and scale == 1.5
    assert trees._choice(p | {"asset": "unspecified"}, assets) is None
    assert trees._choice(p | {"height_m": 18}, assets) is None
    vertices, _, _, _ = trees._proxy(mesh)
    assert vertices[:, 1].max() == pytest.approx(10)


def test_package_audit_requires_every_tree_by_reference_and_no_trunk_collision():
    body = {"shapes": []}
    stage = {
        "id": "test",
        "validation": {"trees": {"statuses": {"placed": 1}}},
        "objects": {
            "instances": [{"template": "tree"}],
            "templates": {"tree": {"decor": True, "bodies": [body]}},
        },
    }
    entry = {
        "decor_export_bytes": 0,
        "decor_instances": 1,
        "decor_templates": {
            "tree": "100 triangles each: 1 instances, 1 drawn (1 by reference)"
        },
    }
    report = {"stage": "test", "cell": {"visuals": {"objects": entry}}}
    assert trees.verify_trees(stage, report)["by_reference"] == 1
    for key, value in (
        ("decor_instances", 0),
        ("decor_export_bytes", 12),
        ("decor_templates", {}),
    ):
        old = entry[key]
        entry[key] = value
        with pytest.raises(ValueError):
            trees.verify_trees(stage, report)
        entry[key] = old
    body["shapes"].append({"kind": "cylinder"})
    with pytest.raises(ValueError, match="collision"):
        trees.verify_trees(stage, report)
