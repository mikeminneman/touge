import hashlib

import numpy as np
import pytest
import shapely as sh

from scripts import divider_paving as patch
from scripts import divider_trial as study


def small_ground():
    points = np.array(
        [[0.0, 0.0, 1.0], [1.0, 0.0, 1.3], [1.0, 1.0, 1.2], [0.0, 1.0, 1.1]]
    )
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    src = points[faces[::-1, ::-1]][:, :, [0, 2, 1]].copy()
    src = src * [1, 1, -1] + [0, 950, 0]
    return points, faces, src


def test_face_map_uses_every_corner_without_winding_assumption():
    points, faces, src = small_ground()
    assert patch.face_map(points, faces, src, 950).tolist() == [1, 0]
    src[0, 0, 0] += 0.03
    src[0, 1, 0] -= 0.03
    with pytest.raises(ValueError, match="corners"):
        patch.face_map(points, faces, src, 950)


def test_missing_or_ambiguous_mapping():
    p, f, s = small_ground()
    for faces, xyz in [(np.vstack((f, f[0])), s), (f, s + 1), (f, s[[0, 0]])]:
        with pytest.raises(ValueError):
            patch.face_map(p, faces, xyz, 950)


def check_row():
    _, _, source = small_ground()
    xyz = source[0:1].astype("<f4")
    pin = hashlib.sha256(xyz.tobytes()).hexdigest()
    row = {
        "xyz": xyz[0].tolist(),
        "collision_overlap_m2": 0,
        "display_overlap_m2": 0,
        "prior_obstacle": True,
        "component": 0,
        "strict_component": 0,
        "role": "ground",
        "survey": "supported",
        "controls": [],
        "reason": "screened",
    }
    group = {"ids": [5], "count": 1, "tri_sha256": pin}
    return row, group, pin


@pytest.mark.parametrize(
    "change",
    [
        {"role": "apron"},
        {"survey": "raised"},
        {"component": -1},
        {"display_overlap_m2": 1e-9},
        {"prior_obstacle": False},
        {"controls": ["split"]},
        {"reason": "no_proxy_hold"},
        {"collision_overlap_m2": 1e-8},
        {"strict_component": -1},
    ],
)
def test_never_unmask_a_different_rejection(change):
    row, group, pin = check_row()
    assert patch.checked(group, {5: row}, 1, pin, True).shape == (1, 3, 3)
    with pytest.raises(ValueError, match="protection"):
        patch.checked(group, {5: {**row, **change}}, 1, pin, True)


def test_separate_rim_trial_keeps_same_reviewed_corner_digest():
    row, group, pin = check_row()
    row.update(
        {
            "reason": "collision_rim_residual",
            "controls": ["collision_rim_residual"],
            "collision_overlap_m2": 0.0007,
            "strict_component": -1,
        }
    )
    with pytest.raises(ValueError):
        patch.checked(group, {5: row}, 1, pin, True)
    assert patch.checked(group, {5: row}, 1, pin, False).shape == (1, 3, 3)
    row["xyz"][1][2] += 0.001
    with pytest.raises(ValueError, match="footprint"):
        patch.checked(group, {5: row}, 1, pin, False)


def test_clip_keeps_both_road_edges_clear_and_old_mesh_intact():
    p, f, _ = small_ground()
    old = p[f]
    deck = sh.box(-2, -1, 0, 2)
    collision = sh.box(-2, -1, 0.0008, 2)
    doc = study.clipped_corners(old, deck, collision, 0.0008)
    assert np.array_equal(p[f], old)
    assert 0.998 < doc["area"] < 0.9992
    assert doc["clearance_m"] > 0.00009
    drawn = np.array(doc["points"], dtype="<f4").reshape(-1, 3, 8)
    assert len(drawn) == doc["triangles"]
    geom = sh.union_all(sh.polygons(drawn[:, :, :2]))
    assert geom.disjoint(deck) and geom.disjoint(collision)
    assert geom.area == pytest.approx(doc["area"])
    for overlap in [0, 0.0007, 0.00085]:
        with pytest.raises(ValueError):
            study.clipped_corners(old, deck, collision, overlap)
    with pytest.raises(ValueError):
        study.clipped_corners(old, deck, sh.box(-2, -2, 0.3, 2), 0.3)
