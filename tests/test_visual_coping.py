"""Continuous coping changes only the top and block strips of an accepted wall."""

import itertools
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from scipy.spatial.transform import Rotation


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import roadside, visual_coping

    return roadside, visual_coping


def wall(rs, *, offset=1.0, samples=None, batter=0.4):
    s = (
        np.array([0, 0.5, 1.7, 2.0, 3.2, 4.1, 5.0, 6.2, 7.0, 8.4, 9.8, 10.5, 12.0])
        if samples is None
        else np.asarray(samples)
    )
    base = np.column_stack([s, 900 - 0.03 * s, np.full(len(s), offset)])
    h = np.where(s < 5.0, 1.9, 2.85)
    o = np.tile([0.0, 0.0, 1.0], (len(s), 1))
    parts = rs._wall(base, h, batter, o, base[:, 1] + 0.15 + 0.08 * np.sin(s * 3))
    return base, h, batter, o, parts


def surface(*, peak=900.0, hole=False):
    # The narrow crest or missing strip at 2.50 m lies between two samples.
    v = np.array(
        [
            [x, peak if x == 2.5 else 900.0, z]
            for x in (-2.0, 2.49, 2.5, 2.51, 16.0)
            for z in (0.0, 5.0)
        ]
    )
    f = np.array(
        [
            [a, b, c]
            for i in range(0, 8, 2)
            if not (hole and i == 2)
            for a, b, c in [(i, i + 1, i + 2), (i + 1, i + 2, i + 3)]
        ]
    )
    return v, f


def survey(vc, *, ground=None, markers=((20.0, 1.0),), obstacles=(), road=None):
    return vc.Guard(
        sh.box(-50, -10, 50, 0) if road is None else road,
        *(surface() if ground is None else ground),
        markers,
        0.1161,
        obstacles=obstacles,
    )


def budget(parts):
    out = Counter()
    for name, p, _, _ in parts:
        out[name] += 4 * (len(p) - 1)
    return out


def test_same_lip_fixed_roles_and_closed_serialized_seams(modules):
    rs, vc = modules
    args = wall(rs)
    base, h, batter, _, before = args
    ref = [rs._strip(str(i), *part) for i, part in enumerate(before)]
    guard = survey(vc)
    after, status = vc.continuous(*args, guard)
    assert status == "continuous"
    assert budget(before) == budget(after)
    assert [p[0] for p in after] == [p[0] for p in before]
    assert [rs._strip(str(i), *part) for i, part in enumerate(before)] == ref
    rebuilt = []
    for i, (part, old) in enumerate(zip(after, before, strict=True)):
        tpl, inst = rs._strip(str(i), *part)
        assert tpl["decor"] and not tpl["bodies"][0]["shapes"]
        if part[0] == "curb":
            assert part is old and (tpl, inst) == ref[i]
        if part[0] == "blocks":
            assert part[2][2] / part[2][1] == pytest.approx(batter)
        if i % 6 == 4:
            tr = inst["transform"]
            rebuilt.append(
                Rotation.from_quat(tr["rotation"]).apply(tpl["acr_strip"]["line"])
                + tr["position"]
            )
    assert len(rebuilt) >= 2
    for a, b in itertools.pairwise(rebuilt):
        assert np.linalg.norm(a[-1] - b[0]) < 5e-6
    fascia = np.vstack([rebuilt[0]] + [p[1:] for p in rebuilt[1:]])
    np.testing.assert_allclose(fascia[:, 0], base[:, 0], atol=2e-6)
    assert np.all(fascia[:, 1] <= base[:, 1] + h + 2e-6)
    assert np.max(abs(np.diff(fascia[:, 1]))) < 0.6
    replay, _ = vc.continuous(*args, guard)
    assert [rs._strip("w", *p) for p in after] == [rs._strip("w", *p) for p in replay]


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"ground": surface(peak=902.0)}, "cap-burial"),
        ({"ground": surface(hole=True)}, "ground-gap"),
        ({"markers": [[2.5, 1.75]]}, "marker-overlap"),
        ({"obstacles": [sh.box(2.51, 1.86, 2.52, 1.87)]}, "obstacle-overlap"),
        (
            {"road": sh.union(sh.box(-50, -10, 50, 0), sh.box(2.48, -1, 2.52, 0.87))},
            "pavement-clearance",
        ),
    ],
)
def test_catches_intrusion_or_gap_between_samples_and_keeps_entire_wall(
    modules, kwargs, reason
):
    rs, vc = modules
    args = wall(rs)
    out, status = vc.continuous(*args, survey(vc, **kwargs))
    assert status == reason and out is args[-1]


def test_unfit_and_two_knot_runs_remain_unchanged(modules):
    rs, vc = modules
    guard = survey(vc)
    for args, reason in [
        (wall(rs, offset=0.25, batter=0.8), "infeasible-panels"),
        (wall(rs, samples=[0.0, 2.0]), "short-run"),
    ]:
        result, status = vc.continuous(*args, guard)
        assert result is args[-1] and status == reason


def test_missing_or_incompatible_inputs_cannot_replace_the_wall(modules):
    rs, vc = modules
    v, f = surface()
    with pytest.raises(ValueError, match="terrain"):
        survey(vc, ground=(v, f + 1))
    for bad in (None, [], [[0.0, np.nan]], [[0.0, 1.0, 2.0]]):
        with pytest.raises(ValueError, match="markers"):
            survey(vc, markers=bad)
    base, h, b, o, old = wall(rs)
    guard = survey(vc)
    with pytest.raises(ValueError, match="survey differ"):
        vc.continuous(base + [1.0, 0.0, 0.0], h, b, o, old, guard)
    with pytest.raises(ValueError, match="survey differ"):
        vc.continuous(base + [0.0, 10.0, 0.0], h, b, o, old, guard)
    with pytest.raises(ValueError, match="original wall strips"):
        vc.continuous(base, h, b, o, old[:-1], guard)
    with pytest.raises(ValueError, match="coping inputs"):
        vc.continuous(base, h, b, o, old, None)


def test_guard_keeps_its_surface_and_rejects_wrong_vertical_reference(modules):
    rs, vc = modules
    v, f = surface()
    guard = survey(vc, ground=(v, f))
    v[:, 1] -= 900
    args = wall(rs)
    assert vc.continuous(*args, guard)[1] == "continuous"
    out, status = vc.continuous(*args, survey(vc, ground=(v, f)))
    assert out is args[-1] and status == "ground-height"


def curved(rs, reverse=False):
    # Three level panels along a concave bend. Their original 14 cm top
    # overlap opens to about 10 cm of separation below the raked faces.
    distance = np.arange(-6, 6.1, 0.5)
    if reverse:
        distance = distance[::-1]
    t = distance / 30
    base = np.column_stack(
        [30 * np.sin(t), np.full(len(t), 900.0), 31 - 30 * np.cos(t)]
    )
    normals = np.column_stack([-np.sin(t), np.zeros(len(t)), np.cos(t)])
    heights = np.full(len(t), 4.5)
    old = rs._wall(base, heights, 0.4, normals, base[:, 1])
    return base, heights, 0.4, normals, old


def bend_guard(vc, **kwargs):
    v = np.array([[-15, 900, 0], [15, 900, 0], [15, 900, 5], [-15, 900, 5]], float)
    f = np.array([[0, 1, 2], [0, 2, 3]])
    return survey(vc, ground=(v, f), **kwargs)


def lap_depths(rs, parts, normals):
    # Read the rounded strip transforms back. Sample throughout each pair's
    # common height, projecting along the measured run tangent.
    faces = []
    for part in parts[1::6]:
        tpl, obj = rs._strip("wall", *part)
        tr = obj["transform"]
        rot = Rotation.from_quat(tr["rotation"])
        spec = tpl["acr_strip"]
        faces.append(
            (
                rot.apply(spec["line"]) + tr["position"],
                rot.apply([0, -spec["height_m"], 0]),
            )
        )
    k = 0
    for (a, u), (b, v) in itertools.pairwise(faces):
        k += len(a) - 1
        t = np.cross([0, 1, 0], normals[k])
        if t @ (a[-1] - a[0]) < 0:
            t = -t
        y = np.linspace(
            max(a[-1, 1] + u[1], b[0, 1] + v[1]), min(a[-1, 1], b[0, 1]), 41
        )[:, None]
        first = a[-1] + u * ((y - a[-1, 1]) / u[1])
        second = b[0] + v * ((y - b[0, 1]) / v[1])
        yield (first - second) @ t


@pytest.mark.parametrize("reverse", [False, True])
def test_curved_laps_close_without_changing_visible_cap_or_lip(
    modules, monkeypatch, reverse
):
    rs, vc = modules
    args = curved(rs, reverse)
    guard = bend_guard(vc)
    with monkeypatch.context() as patch:
        patch.setattr(vc, "_joint_laps", lambda *a: False)
        earlier, status = vc.continuous(*args, guard)
    assert status == "continuous"
    revised, status = vc.continuous(*args, guard)
    assert status == "continuous" and budget(revised) == budget(earlier)
    previous = np.array(list(lap_depths(rs, earlier, args[3])))
    current = np.array(list(lap_depths(rs, revised, args[3])))
    assert previous.shape == (2, 41) and np.all(previous.min(axis=1) < -0.1)
    assert np.all(current >= 0.01) and np.all(current >= previous)
    for i, (old, new) in enumerate(zip(earlier, revised, strict=True)):
        np.testing.assert_array_equal(new[2], old[2])
        np.testing.assert_array_equal(new[1][:, 1], old[1][:, 1])
        if old[0] == "curb" or i % 6 == 4:
            np.testing.assert_array_equal(new[1], old[1])
    for parts in (earlier, revised):
        for k in range(1, len(parts), 6):
            face = parts[k][1]
            np.testing.assert_array_equal(parts[k + 4][1][0], face[0])
            np.testing.assert_array_equal(parts[k + 5][1][0], face[-1])
    np.testing.assert_array_equal(earlier[1][1][0], revised[1][1][0])
    np.testing.assert_array_equal(earlier[-6][1][-1], revised[-6][1][-1])


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"markers": [[2.016, 0.834]]}, "marker-overlap"),
        ({"obstacles": [sh.Point(-1.975, 1.413).buffer(0.005)]}, "obstacle-overlap"),
    ],
)
def test_new_lap_hits_return_the_whole_original_wall(
    modules, monkeypatch, kwargs, reason
):
    rs, vc = modules
    args = curved(rs)
    guard = bend_guard(vc, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(vc, "_joint_laps", lambda *a: False)
        assert vc.continuous(*args, guard)[1] == "continuous"
    result, status = vc.continuous(*args, guard)
    assert result is args[-1] and status == reason


def test_infeasible_lap_rolls_back_and_old_fallback_stays_locked(modules, monkeypatch):
    rs, vc = modules
    args = curved(rs)
    monkeypatch.setattr(vc, "_lap_extension", lambda *a: None)
    result, status = vc.continuous(*args, bend_guard(vc))
    assert result is args[-1] and status == "infeasible-joint"
    monkeypatch.setattr(
        vc, "_joint_laps", lambda *a: pytest.fail("Retried a rejected wall")
    )
    result, status = vc.continuous(*args, bend_guard(vc, markers=[[0, 2]]))
    assert result is args[-1] and status == "marker-overlap"
