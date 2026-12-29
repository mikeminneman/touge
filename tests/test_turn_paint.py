"""The Kojiri turn pass preserves the existing paint, breaks and all shared edges."""

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import aprons

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import turn_paint as tp
finally:
    sys.path.pop(0)


def _sample():
    v = np.array(
        [[x, 31.7 + x * 0.13 + z * 0.08, z] for z in (0, 1) for x in (0, 1, 2, 3)],
        "<f4",
    )
    f = np.array(
        [[0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2], [2, 6, 7], [2, 7, 3]], "<u4"
    )
    p, g, w = np.array([0, 1, 3]), np.array([2]), np.array([4, 5])
    info = {
        "observations": [{"id": "old", "confidence": "provisional"}],
        "input_faces": 6,
        "input_apron": 5,
        "output_apron": 3,
        "faces": w.tolist(),
        "affected": w.tolist(),
        "added_vertices": 0,
        "added_triangles": 0,
        "triangles": 2,
        "parents": 2,
        "warning": "Retain old warning.",
        "credit": "Old credit.",
        "clearance_m": 0.07,
        "mask_error_m2": 0.0,
        "max_plane_error_m": 0.0,
        "area_m2": 1.0,
        "collision_changed": False,
    }
    mask = sh.box(0.2, 0.28, 0.87, 0.69)
    xyz = v[f[:2]]
    digest = tp.apron_review._hash(xyz[np.lexsort(xyz.reshape(-1, 9).T[::-1])])
    cfg = {
        "parents": 2,
        "parents_sha256": digest,
        "paint_faces": 4,
        "added_triangles": 12,
        "settings_sha256": "a" * 64,
        "warning": "New warning.",
        "credit": "New credit.",
        "mark": [{"id": "new", "confidence": "high", "outline_uv": []}],
    }
    return (v, f, p, g, w), info, cfg, [mask]


def _boundary(f):
    edges = Counter(zip(f.ravel(), np.roll(f, -1, axis=1).ravel(), strict=True))
    assert max(edges.values()) == 1
    return {(a, b) for a, b in edges if (b, a) not in edges}


def test_partition_keeps_shared_edge_counts_and_prior_face_ids():
    arrays, info, cfg, masks = _sample()
    v, f, _p, g, w = arrays
    (out, result, paving, gutter, paint), stats = tp.partition(arrays, info, cfg, masks)
    assert np.array_equal(out[: len(v)], v)
    assert np.array_equal(result[2 : len(f)], f[2:])
    assert _boundary(result) == _boundary(f)
    assert sorted(np.r_[paving, paint, gutter]) == list(range(len(result)))
    assert np.array_equal(g, gutter)
    assert np.isin(w, paint).all()
    assert len(result) - len(f) == 2 * (len(out) - len(v))
    assert stats["max_plane_error_m"] < 0.0001
    assert stats["turn_review"]["max_boundary_error_m"] < 0.0002
    assert stats["collision_changed"] is False
    assert [r["confidence"] for r in stats["observations"]] == ["provisional", "high"]
    assert stats["warning"].startswith(info["warning"])
    assert stats["area_m2"] == pytest.approx(1 + masks[0].area)
    with pytest.raises(ValueError, match="Repeated"):
        tp.partition((out, result, paving, gutter, paint), stats, cfg, masks)


@pytest.mark.parametrize(
    "bad",
    [
        "gutter",
        "paint",
        "gap",
        "edge",
        "hole",
        "duplicate",
        "displaced",
        "parents",
        "previous",
        "stale",
        "clipped",
    ],
)
def test_no_clipped_white_or_regenerated_faces(bad):
    arrays, info, cfg, masks = _sample()
    v, f, _p, _g, _w = arrays
    if bad == "gutter":
        masks[0] = sh.box(1.21, 0.56, 1.35, 0.73)
    if bad == "paint":
        masks[0] = sh.box(2.1, 0.21, 2.5, 0.32)
    if bad == "gap":
        masks[0] = sh.box(0.1, 0.04, 0.35, 0.2)
    if bad == "edge":
        masks[0] = sh.box(-0.1, 0.25, 0.35, 0.5)
    if bad == "hole":
        info["faces"] = []
    if bad == "duplicate":
        masks.append(masks[0])
        cfg["mark"].append({"id": "distinct"})
    if bad == "displaced":
        v[0, 1] += 0.001
    if bad == "parents":
        f[0] = f[0, ::-1]
    if bad == "previous":
        info["affected"].append(0)
    if bad == "stale":
        cfg["mark"][0]["id"] = "old"
    if bad == "clipped":
        cfg["paint_faces"] += 1
    with pytest.raises(ValueError):
        tp.partition(arrays, info, cfg, masks)


def test_review_coordinates_and_all_source_links_are_pinned():
    routes = ROOT / "routes"
    path = routes / "skyline.turn-paint.toml"
    cfg = aprons.read(path)
    assert tp.approach_paint._lf_hash(path) == tp.REVIEW
    assert cfg["slip_lf_sha256"] == tp.slip_road._lf(routes / "skyline.slip.toml")
    assert cfg["approach_lf_sha256"] == tp.approach_paint._lf_hash(
        routes / "skyline.approach-paint.toml"
    )
    masks = tp._observed(cfg)
    assert len(masks) == len(sh.get_parts(sh.union_all(masks))) == 5
    assert [len(m.geoms[0].interiors) for m in masks] == [0, 1, 0, 0, 0]
    assert masks[-1].bounds[3] < 44
    assert cfg["mark"][-1]["mobile_bins"][-2:] == [0, 0]


@pytest.mark.parametrize(
    "bad", ["mobile", "end", "crop", "lp", "flight", "void", "confidence", "duplicate"]
)
def test_missing_evidence_or_smoothed_void_is_rejected(bad):
    cfg = aprons.read(ROOT / "routes/skyline.turn-paint.toml")
    marks = cfg["mark"]
    if bad == "mobile":
        marks[0]["mobile_cells"] = [520, 94]
    if bad == "end":
        marks[-1]["mobile_bins"][-1] = 11
    if bad == "crop":
        marks[-1]["bright_bins"][2] = 0
    if bad == "lp":
        marks[3]["lp_bright"] += 1
    if bad == "flight":
        marks[2]["flights_bright"] = [19, 0, 0]
    if bad == "void":
        marks[1]["outline_uv"][0].pop()
    if bad == "confidence":
        marks[-1]["confidence"] = "high"
    if bad == "duplicate":
        marks.append(marks[0])
    with pytest.raises(ValueError):
        tp._observed(cfg)


def test_boundary_displacement_and_void_are_checked_separately():
    claim = sh.box(0, 0, 1, 1)
    region = sh.box(-1, -1, 2, 2)
    with pytest.raises(ValueError, match="Lost turn break"):
        tp._coverage(claim, region, [claim.difference(sh.box(0.2, 0.4, 0.4, 0.5))])
    with pytest.raises(ValueError, match="Displaced"):
        tp._coverage(claim, region, [sh.box(0, 0, 1.0004, 1)])


def test_manifest_requires_both_hashes_and_the_matching_approach():
    _, data = tp.partition(*_sample())
    branch = data["turn_review"]
    data["triangle_review"] = {**branch, "settings_sha256": "b" * 64, "faces": [4]}
    paths = {
        "approach_paint": True,
        "turn_paint": True,
        "slip_road": True,
        "turn_sha256": "a" * 64,
        "turn_rim_sha256": "b" * 64,
    }
    paving = {"triangle_review": {"settings_sha256": "b" * 64}}
    tp.review({}, {}, {})
    tp.review(paths, data, paving)
    assert tp.summary(data)["triangles"] == 5
    with pytest.raises(ValueError, match="selection"):
        tp.review(paths, data, {})
    with pytest.raises(ValueError, match="selection"):
        tp.review({}, {}, paving)
    for key in paths:
        with pytest.raises(ValueError):
            tp.review({k: v for k, v in paths.items() if k != key}, data, paving)
    with pytest.raises(ValueError, match="Different turn"):
        tp.review({**paths, "turn_sha256": "b" * 64}, data, paving)
    data["triangle_review"]["faces"] = [branch["faces"][0]]
    with pytest.raises(ValueError, match="overlapping"):
        tp.review(paths, data, paving)


def test_renderer_requires_turn_controls_before_patching(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(ROOT))
    from integrations import render_builder

    monkeypatch.setattr(
        sys, "argv", ["render_builder.py", str(tmp_path), "--turn-paint"]
    )
    with pytest.raises(SystemExit):
        render_builder.main()
    assert (
        "--turn-paint requires --approach-paint and --slip-road"
        in capsys.readouterr().err
    )
