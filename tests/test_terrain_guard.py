"""Exercise planar edge crossings with an exactly shared road rim."""

import numpy as np
import pytest
from scipy.spatial import cKDTree

from touge import terrain_guard as guard
from touge import terrain_ir


def shell():
    inner = np.array([[0, 0], [2, 0], [2, -2], [0, -2]], float)
    outer = inner * 3 + [-2, 2]
    x, z = np.vstack([inner, outer, (inner + outer) / 2]).T
    xyz = np.column_stack([x, np.zeros_like(x), z]).astype("<f4")
    xyz[8, 1] = 1.2
    faces = []
    for i, j in [(0, 8), (8, 4)]:
        for k in range(4):
            n = (k + 1) % 4
            faces.extend([[j + k, j + n, i + k], [i + k, j + n, i + n]])
    display = np.asarray(faces, dtype="<u4")
    source = display.copy()
    source[:2] = [[8, 9, 1], [8, 1, 0]]
    grid = xyz[[0, 3, 1, 2]].reshape(2, 2, 3)
    return xyz, source, display, grid


def run(xyz, source, display, grid):
    return guard.refine(grid, xyz, source, 4, 4, xyz.copy(), display, {"discarded": 0})


def test_opposite_diagonal_probes_when_no_vertex_was_discarded():
    xyz, source, display, grid = shell()
    terrain_ir._check_tin(grid, xyz, source, 4)
    before = [part.copy() for part in (xyz, source, display, grid)]
    points, faces, stats = run(xyz, source, display, grid)
    assert all(
        np.array_equal(a, b)
        for a, b in zip(before, (xyz, source, display, grid), strict=True)
    )
    assert np.array_equal(points[: len(xyz)], xyz)
    assert np.array_equal(faces[2 : len(display)], display[2:])
    assert terrain_ir._check_tin(grid, points, faces, 4)[1] == 4
    audit = stats["guard"]
    assert audit["before"]["max_m"] == pytest.approx(0.4)
    assert audit["after"]["max_m"] < 1e-6
    assert audit["added_triangles"] == 2 and audit["added_vertices"] == 1
    assert np.allclose(points[-1], [1, 0.4, 1 / 3])
    assert stats["discarded"] == 0
    v, f, repeat = run(xyz, source, display, grid)
    assert stats == repeat and np.array_equal(v, points) and np.array_equal(f, faces)


def test_identical_or_flat_geometry_needs_no_additions():
    xyz, source, display, grid = shell()
    for lifted, faces in [(True, source), (False, display)]:
        if not lifted:
            xyz[:, 1] = 0
        v, f, stats = run(xyz, source, faces, grid)
        assert stats["guard"]["added_triangles"] == 0
        assert np.array_equal(v, xyz) and np.array_equal(f, faces)


def test_detached_or_missing_display_face_rejected():
    xyz, source, display, grid = shell()
    moved = grid.copy()
    moved[0, 0, 1] += 0.03
    with pytest.raises(ValueError, match="rim"):
        run(xyz, source, display, moved)
    with pytest.raises(ValueError, match="Unpaired|count"):
        run(xyz, source, display[1:], grid)
    displaced = xyz.copy()
    displaced[8, 1] += 0.1
    with pytest.raises(ValueError, match="points moved"):
        guard.refine(grid, xyz, source, 4, 4, displaced, display, {"discarded": 0})


def test_near_endpoint_or_rim_splits_refused():
    xyz, _, _, _ = shell()
    sample = (np.array([0]), np.array([0.5]), xyz[:1], np.array([0.5]), np.array([0.4]))
    keys, extra = guard._choose(xyz, np.array([[0, 1]]), sample, 4, 1)
    assert not len(keys) and not len(extra)
    near = (sample[0], np.array([0.001]), *sample[2:])
    assert not len(guard._choose(xyz, np.array([[0, 8]]), near, 4, 1)[0])
    assert not len(guard._choose(xyz, np.array([[0, 8]]), sample, 4, 0)[0])


def test_guard_restores_dropped_point_inside_and_on_shared_edge():
    xyz, _, faces, grid = shell()
    tree = cKDTree(xyz[:4, ::2])
    for pos in [xyz[faces[0]].mean(0), xyz[[9, 0]].mean(0)]:
        pos[1] += 0.11
        source = np.vstack([xyz, pos])
        moved = faces.copy()
        # Simulate a changed incident face by treating the last existing
        # intermediate ring as added.
        v, f, restored = guard._restore(xyz, moved, 8, source, np.array([12]), tree)
        assert restored.tolist() == [12]
        assert np.array_equal(v[-1], pos) and len(f) == len(faces) + 2
        terrain_ir._check_tin(grid, v, f, 4)
        assert guard._audit(v, f, source, np.array([12]), tree)["max_height_m"] < 1e-6
        with pytest.raises(ValueError, match="discarded"):
            guard._audit(xyz, faces, source, np.array([12]), tree)


def test_steep_spike_is_limited_or_withheld_on_both_sides():
    xyz, _, display, grid = shell()
    codes = np.array([9])
    extra = np.array([[1, 140, 1 / 3]], dtype="<f4")
    v, f, _ = guard._split(xyz, display, codes, extra)
    area, altitude, grade = guard._geometry(v[f].astype(float))
    assert grade.max() <= guard.GRADE and area.min() > 0 and altitude.min() >= 0.003
    terrain_ir._check_tin(grid, v, f, 4)


def test_fixed_probe_positions_detect_crossings_and_keep_holes_visible():
    xyz, source, display, grid = shell()
    before = guard.corridor(grid, xyz, source, xyz, display)
    v, f, _ = run(xyz, source, display, grid)
    after = guard.corridor(grid, xyz, source, v, f)
    assert before["probes"] == after["probes"] == 100
    assert before["paired"] == after["paired"] == 80
    assert before["max_m"] == pytest.approx(0.195)
    assert before["worst"] == {"row": 0, "side": "right", "offset_m": 0.65}
    assert after["max_m"] < 1e-6
    missing = guard.corridor(grid, xyz, source, xyz, source[2:])
    assert missing["missing_source"] == 20 and missing["missing_display"] == 40
    assert missing["paired"] == 60
    with pytest.raises(ValueError, match="Collapsed"):
        guard.corridor(grid[:, [0, 0]], xyz, source, xyz, display)


def rim_case():
    xyz, _, display, grid = shell()
    xyz[8, 1] = 1.8
    # Source has one additional row. Each long edge has a midpoint. Only
    # the near edge has a large disagreement outside the rim.
    mids = xyz[[0, 3]] * 0.5 + xyz[[1, 2]] * 0.5
    source = np.vstack([xyz[0], mids[0], xyz[1:3], mids[1], xyz[3:]])
    full = np.stack([grid[0], mids, grid[1]])
    mapping = np.array([0, 2, 3, 5, *range(6, 14)], np.int64)
    triangles = mapping[display]
    top = [[10, 11, 1], [0, 10, 1], [1, 11, 2]]
    bottom = [[3, 13, 4], [4, 13, 5]]
    faces = np.vstack([top, triangles[2:5], bottom, triangles[6:]]).astype("<u4")
    terrain_ir._check_tin(full, source, faces, 4)
    return grid, source, faces, 6, 4, xyz, display, {"discarded": 0}


def test_only_the_affected_rim_interval_gets_a_fan():
    args = rim_case()
    grid, _, _, _, _, xyz, display, _ = args
    v, f, stats = guard.refine(*args)
    assert stats["guard"]["before"]["max_m"] > 0.25
    assert stats["guard"]["after"]["max_m"] < 0.04
    assert stats["guard"]["fan_patches"] == 1
    assert np.array_equal(v[: len(xyz)], xyz)
    assert np.array_equal(f[2 : len(display)], display[2:])
    assert np.allclose(v[len(xyz)], [1, 0, guard.SUPPORT_M])
    assert terrain_ir._check_tin(grid, v, f, 4)[1] == 4
    assert guard._geometry(v[f].astype(float))[2].max() < guard.GRADE
    x, y, _ = guard.refine(*args)
    assert np.array_equal(x, v) and np.array_equal(y, f)


def test_no_fan_across_pavement_join_or_unpaired_patch_boundary():
    args = rim_case()
    _, source, source_faces, old_edge, _, points, faces, _ = args
    tree = cKDTree(source[:old_edge, ::2])
    full, initial, match = guard._unpaired(source, source_faces, points, faces, tree)
    # The first compact diagonal belongs to the sample patch.
    hit = np.flatnonzero((initial == [0, 9]).all(1))
    assert len(hit) == 1
    sample = hit, None, None, np.array([0.36]), np.array([0.2])

    def attempt(changed, mapping, budget=4000):
        v, f, _, n = guard._rim_fans(
            source,
            changed,
            old_edge,
            points,
            faces,
            mapping,
            full,
            initial,
            sample,
            budget,
        )
        assert n == 0 and np.array_equal(v, points) and np.array_equal(f, faces)

    attempt(source_faces, match, 0)
    # Additional retained road interval in the same patch.
    joined = match.copy()
    joined[8] = 4
    attempt(source_faces, joined)
    # The source fan now reaches one vertex beyond the compact boundary.
    moved = source_faces.copy()
    moved[0, 1] = 12
    attempt(moved, match)
