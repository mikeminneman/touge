"""Geometric controls use synthetic inputs only."""

import numpy as np
import pytest

from integrations import sky_civil_edge_check as check
from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_packet as packet
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_wall as wall


def hill():
    q = np.array([[0.0, 0, 0], [2.0, 0, 0], [2.0, 2, 0], [0.0, 2, 0], [1.0, 1, 1]])
    return q[[[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]]


def test_midspan_contact_and_point():
    lines = np.array([[[0, 1, 0.6], [2, 1, 0.6]], [[0.5, 0.8, 0.8], [0.5, 0.8, 0.8]]])
    v = clip.Surface(hill())
    for row in (lines, lines[:, ::-1]):
        profile = v.profile(row)
        assert np.all(profile.ok)
        np.testing.assert_allclose(profile.buried, [0.8, 0])
        np.testing.assert_allclose(profile.lo, [-0.4, 0.3])


def test_missing_coverage_and_duplicate_faces():
    tri = hill()
    line = np.array([[[0.0, 1, 0.6], [2.0, 1, 0.6]]])
    missing = clip.Surface(tri[:3]).profile(line)
    overlap = clip.Surface(np.vstack([tri, tri])).profile(line)
    assert not missing.ok[0] and missing.gap[0] == 0.5
    assert not overlap.ok[0] and overlap.overlap[0] == 0.5
    assert overlap.buried[0] == pytest.approx(0.8)


def test_patch_interior_peak_and_incomplete_foot():
    face = np.array(
        [[[0.2, 0.2, 0.8], [1.8, 0.2, 0.8], [1.8, 1.8, 0.8], [0.2, 1.8, 0.8]]]
    )
    _, e, _, _ = wall.overlay(face, clip.Surface(hill()), False)
    assert min(e) == pytest.approx(-0.2)
    assert wall.overlay(face, clip.Surface(hill()[1:]), False) is None
    assert wall.overlay(face, clip.Surface(np.vstack([hill(), hill()])), False) is None


def test_fit_bounded_and_steep():
    s = np.arange(5, dtype=float)
    z = grade.design(s, np.array([0, 0, 0.2, 0, 0]), np.ones(5), 0.1)
    assert z[2] >= 0.2 and max(abs(np.diff(z))) <= 0.100001
    assert (
        grade.design(s, np.array([0, 1, 0, 0, 0]), np.array([0, 1, 1, 1, 1]), 0.1)
        is None
    )
    assert grade.design(s, np.ones(5), np.zeros(5), 0.2) is None


def test_wire_constraint_between_poles():
    s = np.arange(5, dtype=float)
    lower = np.r_[np.zeros(5), 0.48]
    probes = np.r_[s, 0.8]
    posts = np.array([0, 2, 4])
    w = grade.wire(s, posts, lower, np.ones(6), probes)
    assert np.interp(0.8, s, w) >= 0.48 - 1.0e-8
    assert grade.wire(s, posts, lower, np.full(6, 0.4), probes) is None


def test_plinth_tapers_near_roots():
    s = np.arange(11)
    p = np.c_[s, np.zeros((11, 2))]
    r = wall.projection(p, np.array([[5, 0.20, 0.1]]))
    assert 0.065 < r[5] < 0.07
    assert r[0] == pytest.approx(0.165)
    assert max(abs(np.diff(r))) <= 0.029001


def test_manual_and_held_classification():
    base = {
        "display": {"bands": [{"min_bottom_m": -1, "uncertain_spans": 0}], "posts": []}
    }
    rows = [
        dict(**base, id=survey.SOUTH[0], protected=True),
        dict(**base, id=survey.SOUTH[1], protected=False),
    ]
    assert survey.status(rows) == {"protected_reference": 1, "road_cut_hold": 1}


def test_duplicate_cell_copy_mismatch():
    seen = np.zeros(3, bool)
    out = np.zeros((3, 3))
    idx = np.array([0, 1])
    v = np.ones((2, 3))
    check.restore(out, idx, v, seen)
    check.restore(out, idx, v, seen)
    with pytest.raises(ValueError, match="Discontinuous"):
        check.restore(out, idx, v + 0.0001, seen)


def test_original_slot_and_indices_are_protected():
    a = np.zeros(3, src.gv.VERTEX)
    a["slot"] = 33
    f = np.arange(3, dtype="<u4")
    cell = {"id": "1_5", "parts": [[33, 3, 3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]]}
    raw = a.tobytes() + f.tobytes()
    b = a.copy()
    b["xyz"][0, 2] = 1
    before = raw
    part, data = packet.patch(cell, raw, {33: (a, b, f)})
    assert raw == before and cell["parts"] != part["parts"]
    assert len(list(check.different(cell, part, raw, data))) == 1
    with pytest.raises(ValueError, match="Stale"):
        packet.patch(cell, raw, {33: (a, b, f[::-1])})
    with pytest.raises(ValueError, match="Reserved"):
        packet.patch(cell, raw, {1: (a, b, f)})


def test_fixed_xy_and_crest():
    old = np.zeros((1, 8), src.gv.VERTEX)
    q = np.ones((1, 4, 3))
    with pytest.raises(ValueError, match="moved in plan"):
        packet.changed({31: old}, [(31, 0, 1, q)])
    with pytest.raises(ValueError, match="crest"):
        packet.changed({30: old}, [(30, 0, 1, q)])


def test_lattice_border_and_spatial_holdout():
    xyz, faces, border = cut.lattice(hill())
    assert border.sum() == 4
    g = np.array(
        [[1.0, 0.8, 1.2], [0.75, 1.0, 1.25], [1.2, 1.0, 1.15], [1.0, 1.2, 1.1]]
    )
    out, detail = cut.model(xyz, faces, ~border, g, np.array([0.2, 0.72, 0.85, 1.5]))
    assert detail["held"] == 1 and detail["fitted"] == 1
    assert np.array_equal(out[border], xyz[border])
    assert (out[~border, 2] > xyz[~border, 2]).all()
    with pytest.raises(ValueError, match="validation"):
        cut.model(xyz, faces, ~border, g, np.ones(4))
