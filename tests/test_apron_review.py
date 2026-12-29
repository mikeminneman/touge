"""Whole-face material review must fail closed on changed evidence."""

from copy import deepcopy

import numpy as np
import pytest
import shapely as sh

from integrations import apron_review as review
from touge import aprons, survey


def square():
    uv = np.array([[0, 0], [0.4, 0], [0.4, 0.4], [0, 0.4], [1.0, 0]])
    xyz = np.column_stack([uv[:, 0], np.full(len(uv), 850.0), -uv[:, 1]])
    faces = np.array([[0, 1, 2], [0, 2, 3], [1, 4, 2]])
    candidate = {
        "id": "test",
        "review": "transient",
        "uv": uv[:4].tolist(),
        "mobile_points": 1200,
        "mobile_cells": 100,
        "mobile_max_sample_distance_m": 0.04,
        "mobile_max_plane_error_m": 0.06,
        "mobile_max_rise_m": 0.07,
        "triangles": 2,
        "positions_sha256": review._hash(xyz[faces[:2]].astype("<f4")),
    }
    return candidate, uv, xyz, faces


def test_select_rejects_stale_and_existing_faces():
    patch, uv, points, faces = square()
    indices, footprint = review._selection(patch, uv, faces, points, [2])
    assert indices.tolist() == [0, 1]
    assert footprint.equals(sh.box(0, 0, 0.4, 0.4))
    with pytest.raises(ValueError, match="partly paved"):
        review._selection(patch, uv, faces, points, [0])
    with pytest.raises(ValueError, match="footprint"):
        review._selection(patch, uv, faces[::-1], points, [])
    points[0, 1] += 0.001
    with pytest.raises(ValueError, match="footprint"):
        review._selection(patch, uv, faces, points, [])


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("mobile_points", 100),
        ("mobile_cells", 58),
        ("mobile_max_sample_distance_m", 0.1),
        ("mobile_max_plane_error_m", 0.11),
        ("mobile_max_rise_m", 0.15),
    ],
)
def test_mobile_supported_everywhere(name, bad):
    patch, uv, points, faces = square()
    patch[name] = bad
    with pytest.raises(ValueError, match="mobile evidence"):
        review._selection(patch, uv, faces, points, [])


def test_reject_unpaired_and_protruding_material():
    _, uv, _, faces = square()
    ids = np.array([0, 1])
    review._interface(uv, faces, np.array([2]), ids, 4)
    with pytest.raises(ValueError, match="Unpaired"):
        review._interface(uv, faces, np.array([2]), ids, 0)
    with pytest.raises(ValueError, match="Fragmented"):
        review._interface(uv, faces, np.array([], int), ids, 4)
    with pytest.raises(ValueError, match="Non-manifold"):
        review._interface(uv, faces[[0, 1, 2, 2]], np.array([2]), ids, 4)


def test_transient_exclusion_is_local_and_exact():
    tri = np.array([[[0.0, 0.0, 850.0], [0.3, 0.0, 850.0], [0.0, 0.3, 850.0]]])
    ground = tri[0]
    elevated = np.array([[0.1, 0.1, 851.2], [0.7, 0.7, 851.2]])
    rgb = np.full((1, 3), 125)
    patch = {
        "review": "transient",
        "lp_hits": 1,
        "lp_sha256": review._hash(np.array([[100, 100, 851200]], "<i8")),
    }
    review._reclassify(patch, tri, rgb, ground, elevated)
    with pytest.raises(ValueError, match="unsupported ground"):
        review._reclassify(patch, tri, rgb, ground + [0, 0, 0.20], elevated)
    with pytest.raises(ValueError, match="unsupported ground"):
        review._reclassify(patch, tri, np.array([[64, 150, 55]]), ground, elevated)
    with pytest.raises(ValueError, match="airborne returns"):
        review._reclassify(patch, tri, rgb, ground, elevated + [0, 0.002, 0])
    with pytest.raises(ValueError, match="airborne returns"):
        review._reclassify(
            patch, tri, rgb, ground, np.vstack([elevated, [0.2, 0.2, 850.35]])
        )
    with pytest.raises(ValueError, match="transient evidence"):
        review._reclassify(patch, tri, rgb, ground, elevated[1:])
    kerb = {"review": "kerb", "lp_hits": 0}
    review._reclassify(kerb, tri, rgb, ground, elevated[1:])
    with pytest.raises(ValueError, match="kerb"):
        review._reclassify(kerb, tri, rgb, ground, elevated)


def test_protect_splits_both_lips_and_signs():
    cfg = {"kerb_split": "splitter"}
    patch = {"review": "kerb"}
    area = {
        "bounds": sh.box(-3, -3, 3, 3),
        "cuts": [("splitter", sh.box(0.3, 0.3, 2, 2))],
    }
    shape = sh.box(0, 0, 0.4, 0.4)
    lip = sh.box(0.6, 0, 2, 2)
    hazards = sh.box(0.8, 0.8, 0.9, 0.9)
    review._protect(patch, cfg, area, shape, [lip, lip], hazards)
    for part, lips, flags in [
        (patch, [lip, sh.box(0.45, 0, 1, 1)], hazards),
        (patch, [sh.box(0.45, 0, 1, 1), lip], hazards),
        (patch, [lip, lip], lip),
        ({"review": "transient"}, [lip, lip], hazards),
    ]:
        with pytest.raises(ValueError, match="protected"):
            review._protect(part, cfg, area, shape, lips, flags)
    area["cuts"].append(("unrelated", shape))
    with pytest.raises(ValueError, match="protected"):
        review._protect(patch, cfg, area, shape, [lip, lip], hazards)


def original():
    area = {
        "id": "junction",
        "m2": 1.0,
        "triangles": 1,
        "counts": {"raised": 2, "supported": 1},
    }
    return {
        "areas": [area],
        "faces": [2],
        "triangles": 1,
        "credit": "test",
        "refinement": {
            "open_interior_edges": 0,
            "max_shared_gap_m": 0,
            "max_height_error_m": 0.0005,
            "added_triangles": 4,
            "added_vertices": 2,
        },
        "edge_alignment": {
            "baseline": [deepcopy(area)],
            "max_projection_error_m": 0.0004,
            "added_triangles": 2,
            "areas": {
                "junction": {
                    "preserved_rejections": 2,
                    "preserved_paving": 1,
                    "new_paving": 0,
                }
            },
        },
    }


def test_summary_preserves_rejections_and_verifies_faces(tmp_path, monkeypatch):
    patch, _, xyz, faces = square()
    entry = {**patch, "faces": [0, 1], "m2": sh.Polygon(patch["uv"]).area}
    receipt = {
        "area": "junction",
        "credit": "test",
        "settings_sha256": "matched",
        "patches": [entry],
        "warning": review.WARNING,
    }
    prior = original()
    info = review._summary(prior, receipt)
    assert prior == original()
    assert info["areas"][0]["counts"] == prior["areas"][0]["counts"]
    assert info["faces"] == [0, 1, 2] and info["triangles"] == 3
    assert info["material_review"]["before"]["area"] == prior["areas"][0]
    with pytest.raises(ValueError, match="Duplicate"):
        review._summary(info, receipt)
    with pytest.raises(ValueError, match="Duplicate"):
        review._summary(prior, {**receipt, "patches": [entry, entry]})
    cfg = {"credit": "test", "area": "junction", "patch": [patch]}
    monkeypatch.setattr(
        review,
        "_registered",
        lambda _: (cfg, "matched", np.zeros(2), np.zeros(2), np.eye(2), None, None),
    )
    monkeypatch.setattr(review.apron, "verify", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        review.apron, "read_surface", lambda _: (xyz, faces, np.arange(3))
    )
    path = tmp_path / "render/touge_apron.json"
    survey.write_json(tmp_path / "stage.json", {})
    survey.write_json(path, info)
    assert review.verify(tmp_path, {})["triangles"] == 2
    bad = deepcopy(info)
    bad["material_review"]["before"]["faces_sha256"] = "stale"
    survey.write_json(path, bad)
    with pytest.raises(ValueError, match="Lost prior"):
        review.verify(tmp_path, {})
    bad = deepcopy(info)
    bad["areas"][0]["counts"]["raised"] = 0
    survey.write_json(path, bad)
    with pytest.raises(ValueError, match="warnings"):
        review.verify(tmp_path, {})
    bad = deepcopy(info)
    bad["material_review"]["warning"] = ""
    survey.write_json(path, bad)
    with pytest.raises(ValueError, match="stale"):
        review.verify(tmp_path, {})


def test_project_review_locks_station_and_direction():
    cfg = aprons.read(review.apron.ROOT / "routes/skyline.apron-review.toml")
    island = {
        "enabled": True,
        "collision": False,
        "source_sha256": cfg["island_sha256"],
    }
    stage = {
        "id": "skyline",
        "direction": "forwards",
        "coordinates": {"origin": {"easting": 0, "northing": 0, "crs": "EPSG:6676"}},
        "validation": {"island": island},
    }
    assert review._registered(stage)[0] == cfg
    assert sum(p["triangles"] for p in cfg["patch"]) == 55
    with pytest.raises(ValueError, match="Unregistered"):
        review._registered({**stage, "direction": "reverse"})
    island["source_sha256"] = "old"
    with pytest.raises(ValueError, match="Unregistered"):
        review._registered(stage)
