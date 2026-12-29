"""Piecewise wall grades retain survey limits and the guarded joint policy."""

from itertools import pairwise

import numpy as np
import pytest
import shapely as sh

from integrations import civil_wall, roadside, visual_coping


def _wall():
    s = np.array([0, 0.5, 1.1, 2, 3.2, 3.8, 4, 4.7, 5.1, 6.8, 8.2, 8.8, 10])
    base = np.column_stack((s, 920 + 0.075 * s, np.full(len(s), 1.2)))
    heights = 2.1 + 0.45 * np.sin(s) ** 2
    normals = np.tile([0.0, 0.0, 1.0], (len(s), 1))
    parts = roadside._wall(base, heights, 0.36, normals, base[:, 1])
    return base, heights, 0.36, normals, parts


def _guard(**kwargs):
    v = np.array([[a, 920, b] for a in [-1, 11] for b in [0, 5]])
    g = visual_coping.Guard(
        sh.box(-3, -10, 14, 0),
        v,
        np.array([[0, 1, 2], [1, 2, 3]]),
        [[15, 3]],
        0.12,
        **kwargs,
    )
    g.graded = True
    return g


def test_bound_roughness_on_irregular_uphill_grades():
    base, heights, _, _, _ = _wall()
    s, toe, _ = base.T
    raw = toe + heights
    fit = next(civil_wall.grades(s, raw, raw, toe))
    assert (fit <= raw).all() and (fit >= raw - 0.60).all()
    assert np.all(fit - toe >= 0.75 * heights - 1e-10)
    assert np.max(abs(np.diff(np.diff(fit) / np.diff(s)))) < 1e-8
    assert fit[-1] - fit[0] > 0.6
    np.testing.assert_array_equal(fit, next(civil_wall.grades(s, raw, raw, toe)))


def test_narrow_recess_does_not_get_bridged():
    s = np.arange(11.0)
    raw = np.full_like(s, 904)
    raw[4] = 902
    toe = np.full_like(s, 900)
    fit = next(civil_wall.grades(s, raw, raw, toe))
    assert fit[4] <= 902 and fit[5] >= 903.4
    assert not list(civil_wall.grades(s, toe + 2, toe + 2, toe))


@pytest.mark.parametrize("bad", ["zero-spacing", "unobserved", "nan", "buried"])
def test_bad_station_or_elevation_is_rejected(bad):
    s = np.arange(12.0)
    raw = np.full_like(s, 902)
    toe = np.full_like(s, 900)
    fit = raw.copy()
    if bad == "zero-spacing":
        s[5] = s[4]
    if bad == "unobserved":
        fit[2] += 0.05
    if bad == "nan":
        raw[3] = np.nan
    if bad == "buried":
        toe[7] = fit[7]
    with pytest.raises(ValueError, match="Invalid graded"):
        next(civil_wall.grades(s, raw, fit, toe))


def test_graded_panels_share_fascia_preserve_lip_and_serialize():
    g = _guard()
    args = _wall()
    base, heights, _, _, parts = args
    graded, status = visual_coping.continuous(*args, g)
    assert status == "continuous"
    g.graded = False
    ordinary, _ = visual_coping.continuous(*args, g)
    crest = civil_wall._profile(graded)
    assert np.max(abs(crest - civil_wall._profile(ordinary))) > 0.02
    assert (crest <= base[:, 1] + heights).all()
    assert sum(len(p[1]) for p in graded) == sum(len(p[1]) for p in parts)
    assert all(p is q for p, q in zip(parts, graded, strict=True) if p[0] == "curb")
    fascia = []
    for i, part in enumerate(graded):
        template, pose = roadside._strip(f"x_{i}", *part)
        if i % 6 == 4:
            pts, _ = civil_wall.stage_preview.strip_quads(
                template["acr_strip"], pose["transform"], 920
            )
            fascia.append(pts)
    assert len(fascia) >= 2
    for a, b in pairwise(fascia):
        np.testing.assert_allclose(a[-3], b[0], atol=3e-6, rtol=0)
        np.testing.assert_allclose(a[-2], b[3], atol=3e-6, rtol=0)
    assert civil_wall.lap_margin(base, graded) >= 0.01
    # The top stays connected but a wrong rake opens the lower joint.
    graded[1][2][0] -= 0.5
    with pytest.raises(ValueError, match="Open graded"):
        civil_wall.lap_margin(base, graded)


def test_no_retry_on_unsafe_control_or_promotion_of_unsafe_candidate(monkeypatch):
    args = _wall()
    g = _guard(obstacles=[sh.box(4, 1, 5, 3)])
    original, status = visual_coping.continuous(*args, g)
    assert status == "obstacle-overlap" and original is args[-1]
    g = _guard()
    g.graded = False
    ordinary, _ = visual_coping.continuous(*args, g)
    g.graded = True
    old = civil_wall._profile(ordinary)
    seen = []

    def reject_changed_profile(parts, front):
        seen.append(front.copy())
        return "cap-burial" if not np.array_equal(old, front[:, 1]) else None

    monkeypatch.setattr(g, "check", reject_changed_profile)
    trial, status = visual_coping.continuous(*args, g)
    assert len(seen) >= 5 and status == "continuous"
    np.testing.assert_array_equal(civil_wall._profile(trial), old)


def test_stale_preview_stops_before_writing(tmp_path):
    out = tmp_path / "comparison"
    (tmp_path / "index.json").write_text("{}")
    with pytest.raises(ValueError, match="registered Build"):
        civil_wall.preview(tmp_path, out)
    assert not out.exists()


def _shelf(*, peak=0, hole=False):
    v = np.array(
        [
            [x, peak if x == 1.0 else 0.0, z]
            for x in (-1.0, 0.99, 1.0, 1.01, 3.0)
            for z in (0.0, 4.0)
        ]
    )
    f = np.array(
        [
            face
            for i in range(0, 8, 2)
            if not (hole and i == 2)
            for face in [(i, i + 1, i + 2), (i + 1, i + 2, i + 3)]
        ]
    )
    return visual_coping.Guard(sh.box(-5, -5, 5, 0), v, f, [[4, 1]], 0.12)


def test_curb_catches_narrow_spikes_and_hollows_between_stations():
    lip = np.array([[0.0, 0.3, 1.0], [2.0, 0.3, 1.0]])
    down = np.array([0.0, -0.75, 0.0])
    assert civil_wall._toe_guard(_shelf(), lip, down)
    for guard in [_shelf(peak=0.31), _shelf(peak=-0.46), _shelf(hole=True)]:
        assert not civil_wall._toe_guard(guard, lip, down)


def test_battered_face_clipped_to_every_ground_triangle():
    lip = np.array([[0.0, 0.3, 1.0], [2.0, 0.3, 1.0]])
    top = np.array([[0.0, 2.0, 2.0], [2.0, 2.0, 2.0]])
    parts = [
        ("curb", lip, [0, -0.75, 0], 2.0),
        ("blocks", top, np.array([0, -2, -1]), 2.0),
    ]
    assert civil_wall.face_clearance(_shelf(), parts) == pytest.approx(0.3)
    assert civil_wall.face_clearance(_shelf(peak=0.55), parts) == pytest.approx(-0.25)
    assert civil_wall.face_clearance(_shelf(hole=True), parts) is None


def test_no_plinth_on_wrong_frame_manual_edits_or_other_runs():
    g = _guard()
    p = {"frame": "wrong", "method": "steep_ground_profile"}
    feature = {"id": "other", "properties": p}
    assert civil_wall.footing(feature, None, [], g) == []
    feature["id"] = min(civil_wall._TOES)
    with pytest.raises(ValueError, match="plinth"):
        civil_wall.footing(feature, None, [], g)
    p.update(frame="a4d5ebe7fbf8424ccc68", override=True)
    with pytest.raises(ValueError, match="plinth"):
        civil_wall.footing(feature, None, [], g)


def test_shield_retains_grade_and_hides_lower_corners_or_falls_back():
    base, heights, batter, outward, parts = _wall()
    base[:, 1] = 920
    heights = np.full_like(heights, 2.4)
    parts = roadside._wall(base, heights, batter, outward, base[:, 1])
    g = _guard()
    wall, status = visual_coping.continuous(base, heights, batter, outward, parts, g)
    assert status == "continuous"
    shield = civil_wall._shield(wall, base[:, 0], outward, g)
    assert shield is not None
    np.testing.assert_array_equal(wall[0][1][:, 1], shield[0][1][:, 1])
    k = 0
    for _, line, axis, _ in shield[1::6]:
        bottom = line + axis
        assert (bottom[:, 2] >= shield[0][1][k : k + len(line), 2] + 0.0299).all()
        k += len(line) - 1
    blocked = _guard(obstacles=[sh.box(2, 1.0, 3, 1.19)])
    assert civil_wall._shield(wall, base[:, 0], outward, blocked) is None
