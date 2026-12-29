"""Portable checks for a read-only ground profile and a relative strip fit."""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import drop_review as review
finally:
    sys.path.pop(0)


def test_plane_support_distance_and_depth_are_distinct():
    tri = np.array(
        [[[0, 0, 10], [1, 0, 8], [0, 1, 10]], [[0, 1, 10], [1, 0, 8], [1, 1, 8]]], float
    )
    frame = np.array([0, 0.75, 10, 1, 0])
    actual = review._collision(tri, frame)
    assert actual["fall10_m"] == pytest.approx(0.05, abs=0.00101)
    assert actual["z_at_15cm_m"] == pytest.approx(-0.30)
    assert actual["profile_cm"][15] == pytest.approx(-30)
    with pytest.raises(ValueError, match="Missing"):
        review._collision(tri[:1], frame)
    with pytest.raises(ValueError, match="Ambiguous"):
        review._collision(np.vstack([tri, tri + [0, 0, 0.02]]), frame)


def test_alignment_controls_exclude_target_and_non_ground():
    coordinates = np.array(
        [[review.GUIDE, d, 0.0] for d in [-19, -12, -8, -1, -0.9, -0.1, 0, 0.1]]
    )
    classes = np.array([2, 2, 1, 2, 2, 2, 2, 2])
    assert review._controls(coordinates, classes).tolist() == [
        False,
        True,
        False,
        True,
        False,
        False,
        False,
        False,
    ]
    coordinates[:, 0] += 16.0
    assert not review._controls(coordinates, classes).any()


def test_translation_uses_independently_sloped_controls():
    # Three spatially separate planes constrain three components of translation.
    x, y = np.meshgrid(np.arange(14) * 0.1, np.arange(14) * 0.1)
    plane = np.c_[x.ravel(), y.ravel(), np.zeros(x.size)]
    shift = np.array([-0.04, 0.03, 0.015])
    with pytest.raises(ValueError, match="Unconstrained"):
        review._translation(plane, plane + shift)
    controls = np.vstack([plane, plane[:, [0, 2, 1]] + 4, plane[:, [2, 0, 1]] + 8])
    np.testing.assert_allclose(
        review._translation(controls, controls + shift), shift, atol=0.0001
    )
    with pytest.raises(ValueError, match="Insufficient"):
        review._translation(controls[:8], controls)


def test_profile_rejects_evidence_gaps():
    d = np.arange(0.025, 1.44, 0.025)
    coords = np.column_stack([np.full(len(d), review.GUIDE), d, -0.5 * d])
    fit = review._profile(coords)
    assert fit["fall10_m"] == pytest.approx(0.2, abs=1.0e-4)
    assert fit["z_at_15cm_m"] == pytest.approx(-0.075, abs=1.0e-4)
    with pytest.raises(ValueError, match="Unsupported"):
        review._profile(coords[d > 0.3])
    coords[:, 0] += 2.0
    with pytest.raises(ValueError, match="Unsupported"):
        review._profile(coords)


def test_receipts_are_checked_before_survey_or_stage_reads(tmp_path):
    (tmp_path / "collision.glb").write_bytes(b"another stage")
    with pytest.raises(ValueError, match="Unreviewed collision"):
        review.review(tmp_path)
    with pytest.raises(ValueError, match="Different airborne source"):
        review._read_zip(tmp_path / "collision.glb", np.zeros(2))
    with pytest.raises(ValueError, match="registration"):
        review._frame(None, {"s": [0, 1], "arc": [0, 2]})


def test_evidence_chart_uses_depth_in_centimetres():
    page = (Path(__file__).resolve().parents[1] / "site" / "right-drop.html").read_text(
        encoding="utf-8"
    )
    data = json.loads(
        re.search(
            r'<script type="application/json" id="profiles">([^<]*)</script>', page
        )[1]
    )
    curves = np.asarray(data)
    assert curves.shape == (3, 31)
    assert np.all(np.diff(curves, axis=1) >= 0)
    np.testing.assert_allclose(curves[:, 15], [48.637, 5.323, 3.676], atol=0.001)
    assert np.argmax(curves >= 10, axis=1).tolist() == [4, 21, 26]
