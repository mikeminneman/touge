"""Synthetic B38 evidence gates. No stage, imagery or external tools needed."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import review_proxy as proxy
finally:
    sys.path.pop(0)


def fixture():
    xy = np.array(
        [[0, 0], [1, 0], [0, 1], [1, 1], [2, 0], [3, 2], [4, 2], [4, 3]], float
    )
    xyz = np.column_stack([xy[:, 0], 100 + xy[:, 0] * 0.02, xy[:, 1]]).astype("<f4")
    f = np.array([[0, 1, 2], [1, 3, 2], [1, 4, 3], [5, 6, 7]])
    return {
        "ids": np.array([17, 42, 55, 89]),
        "f": f,
        "xyz": xyz[f],
        "labels": np.full(4, "supported", dtype="<U18"),
        "proxy": np.array([False, True, True, True]),
        "remaining": np.zeros(4, bool),
        "role": np.array(["apron", "ground", "ground", "ground"], dtype="<U12"),
        "deck": sh.box(2, -1, 3, 1),
        "collision": sh.box(1.999, -1, 3, 1),
        "core": sh.box(-2, -1, -1.5, 1),
        "lip": sh.box(-2.25, -1, -1.25, 1),
    }


def test_separate_display_and_collision_decisions():
    control = fixture()
    result = proxy._audit(**control)
    groups = result["groups"]
    assert groups["connected_material_only"]["ids"] == [42, 55]
    assert groups["connected_strict"]["ids"] == [42]
    assert groups["residual_contact"]["ids"] == [55]
    patch = result["components"]["material_only"][0]
    assert patch["shared_apron_m"] == pytest.approx(2**0.5)
    assert patch["max_rim_residual_m"] == pytest.approx(0.001)
    assert patch["collision_overlap_m2"] == pytest.approx(0.5e-6)
    assert patch["display_overlap_m2"] == 0
    rows = result["faces"]
    assert rows[1]["xyz"] == control["xyz"][1].tolist()
    assert rows[1]["indices"] == [1, 3, 2]
    assert rows[2]["reason"] == "collision_rim_residual"
    assert rows[3]["reason"] == "no_material_apron_edge"
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    expected = hashlib.sha256(control["xyz"][1:3].tobytes()).hexdigest()
    assert groups["connected_material_only"]["tri_sha256"] == expected


@pytest.mark.parametrize(
    ("field", "held", "reason"),
    [
        ("labels", "split", "split"),
        ("labels", "raised", "raised"),
        ("labels", "steep", "steep"),
        ("labels", "ortho_reject", "ortho_reject"),
        ("labels", "shadow", "shadow"),
        ("proxy", False, "no_proxy_hold"),
        ("remaining", True, "remaining_obstacle"),
        ("role", "gutter", "reserved_gutter"),
        ("role", "white", "reserved_white"),
        ("role", "concrete", "reserved_concrete"),
        ("role", "island", "reserved_island"),
    ],
)
def test_any_additional_hold_excludes_an_obstacle(field, held, reason):
    control = fixture()
    control[field][1] = held
    report = proxy._audit(**control)
    assert report["faces"][1]["reason"] == reason
    assert report["groups"]["connected_material_only"]["ids"] == []
    assert report["groups"]["connected_strict"]["ids"] == []


def test_no_matching_by_rounded_position_or_one_corner():
    control = fixture()
    control["f"][1, -1] = 30
    report = proxy._audit(**control)
    assert report["groups"]["connected_material_only"]["ids"] == []


def test_reject_repeated_face_and_nonmanifold_edge():
    control = fixture()
    control["ids"][1] = 17
    with pytest.raises(ValueError, match="ordered"):
        proxy._audit(**control)
    control = fixture()
    control["f"][2] = [1, 2, 3]
    with pytest.raises(ValueError, match="Non-manifold"):
        proxy._audit(**control)


def test_even_small_display_overlap_rejects_a_material_candidate():
    control = fixture()
    control["deck"] = sh.box(1.999999, -1, 3, 1)
    report = proxy._audit(**control)
    assert report["groups"]["connected_material_only"]["ids"] == [42]
    assert report["faces"][2]["reason"] == "display_deck"


def test_core_edge_contact_and_lip_warning_survive():
    control = fixture()
    control["core"] = sh.box(2, -1, 3, 1)
    control["lip"] = sh.box(1, -1, 3, 1)
    report = proxy._audit(**control)
    assert report["groups"]["core_contact"]["ids"] == [55]
    assert report["faces"][2]["reason"] == "core_contact"
    assert "estimated_lip_contact" in report["faces"][1]["controls"]


def test_stale_stage_or_fit_never_reaches_analysis(tmp_path, monkeypatch):
    stage = tmp_path / "stage.json"
    fit = tmp_path / "fit.json"
    stage.write_text("{}")
    fit.write_text("{}")
    monkeypatch.setattr(proxy, "CONTROL", {"stage.json": project.sha(stage)})
    monkeypatch.setattr(proxy, "FIT_SHA256", project.sha(fit))
    assert proxy._registered(tmp_path, fit) == ({}, {})
    fit.write_text("[]")
    with pytest.raises(ValueError, match="fit"):
        proxy._registered(tmp_path, fit)
    stage.write_text("[]")
    with pytest.raises(ValueError, match="B38"):
        proxy._registered(tmp_path, fit)


def test_refuses_output_in_stage_and_existing_report(tmp_path, monkeypatch):
    stage = tmp_path / "ir"
    prior = tmp_path / "previous.json"
    prior.write_text("keep")
    argv = ["review_proxy", str(stage), "--fit", str(prior), "--output"]
    for target in (prior, stage / "trial.json"):
        monkeypatch.setattr(sys, "argv", argv + [str(target)])
        with pytest.raises(ValueError):
            proxy.main()
    assert prior.read_text() == "keep"
    assert not stage.exists()
