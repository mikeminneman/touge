"""Static tyre contact uses a finite footprint and a registered offline patch."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import test_visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import wheel_contact as wheel
finally:
    sys.path.pop(0)

source = test_visual_grid.source


@pytest.mark.parametrize(
    "grade,bank",
    [(0.0, 0.0), (0.11, -0.045), (-0.2, 0.08), (3.0, 0.0), (0.0, 4.0), (-4.0, -1.2)],
)
def test_complete_analytic_support_of_an_inclined_plane(grade, bank):
    r, w = 0.32, 0.205
    xy = np.array([[-2, -2], [2, -2], [2, 2], [-2, 2]], float)
    points = np.column_stack([xy, xy @ [grade, bank] + 92.5])
    fit = wheel.Contact(points[[[0, 1, 2], [0, 2, 3]]])
    q = np.array([[0.0, 0.0], [0.05, 0.27], [-0.25, 0.1]])
    t = np.broadcast_to([1.0, 0.0], q.shape)
    z = fit.support(q, t, t[:, ::-1], r, w)
    exact = 92.5 + q @ [grade, bank] + r * np.hypot(1, grade) + w * 0.5 * abs(bank)
    np.testing.assert_allclose(z, exact, atol=1.0e-9, rtol=0)


def test_small_peak_on_triangle_edge_and_no_contact_outside():
    # The highest legal contact is an isolated peak inside the tread.
    points = np.array([[[0.1, 0.0, 1.0], [0.6, 0.0, 0.0], [0.1, 0.5, 0.0]]])
    fit = wheel.Contact(points)
    t = np.array([[1.0, 0.0]])
    y = fit.support(t * 0, t, t[:, ::-1], 0.3, 0.2)
    assert y[0] == pytest.approx(1.0 + np.sqrt(0.08))
    with pytest.raises(ValueError, match="empty"):
        fit.support(t * 2, t, t[:, ::-1], 0.3, 0.2)
    with pytest.raises(ValueError, match="axes"):
        fit.support(t * 0, t, t, 0.3, 0.2)
    with pytest.raises(ValueError, match="dimensions"):
        fit.support(t * 0, t, t[:, ::-1], -0.3, 0.2)


def patch():
    a = np.array([[0, 0, 1.0], [1, 0, 1.0], [1, 1, 1.0], [0, 1, 1.0], [0.5, 0.5, 0.75]])
    return a[[[0, 1, 2], [0, 2, 3]]], a[[[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]]


def test_only_complete_matching_unchanged_borders_are_accepted():
    before, after = patch()
    untouched = before.copy()
    assert np.array_equal(wheel._replace(before, before, after), after)
    assert np.array_equal(before, untouched)
    moved = after.copy()
    moved[moved[:, :, 0] == 0, 2] += 0.03
    with pytest.raises(ValueError, match="boundary"):
        wheel._replace(before, before, moved)
    with pytest.raises(ValueError, match="Stale"):
        wheel._replace(before + 10, before, after)
    with pytest.raises(ValueError, match="Reversed"):
        wheel._replace(before, before, after[:, ::-1])
    with pytest.raises(ValueError):
        wheel._replace(before, before, after[:3])
    with pytest.raises(ValueError):
        wheel._replace(before, before, np.vstack([after, after[:1]]))


@pytest.mark.parametrize("side", ["left", "right"])
def test_local_road_plane_with_yaw_and_incomplete_surface(side):
    x = np.arange(5, dtype=float)
    grid = np.zeros((5, 3, 3))
    grid[:, :, 0] = x[:, None]
    grid[:, :, 1] = [-2.0, 0.0, 2.0]
    grid[:, :, 2] = 0.1 * x[:, None] + 0.04 * grid[:, :, 1]
    xy = np.array([[-1, -4], [5, -4], [5, 4], [-1, 4]])
    points = np.c_[xy, xy @ [0.1, 0.04]]
    triangles = points[[[0, 1, 2], [0, 2, 3]]]
    rows = np.arange(1, 4)
    err = wheel.measure(grid, triangles, rows, side, 0.32, 0.205, 5.0)
    assert np.max(np.abs(err)) < 1e-9
    assert wheel.summary(err, rows)["loss_10cm"]["first_offset_m"] is None
    with pytest.raises(ValueError, match="sweep"):
        wheel.measure(grid, triangles[:1], rows, side, 0.32, 0.205, 5.0)


def test_stage_comparison_is_read_only_and_rejects_stale_control(source, tmp_path):
    stage = source[0]
    before = {p.name: p.read_bytes() for p in stage.iterdir() if p.is_file()}
    info = wheel.compare(stage, 95, 101, "left")
    assert info["rows"] == [95, 101] and "candidate" not in info
    assert info["control"]["loss_10cm"]["rows"] == 0
    with pytest.raises(ValueError, match="rows"):
        wheel.compare(stage, -1, 100, "left")
    (tmp_path / "audit.json").write_text(
        json.dumps({"surface_digests": {"collision": "stale"}})
    )
    with pytest.raises(ValueError, match="Stale control"):
        wheel.compare(stage, 95, 101, "left", tmp_path)
    # Replace one non-road triangle in memory. The measured asphalt and the
    # ground attachment must stay byte-identical on disk.
    grid, _, digest = wheel._stage(stage, 95, 101, "left", None, 2.0)
    _, doc, buf = wheel.terrain_ir._read(stage)
    points, faces = wheel.terrain_ir._arrays(doc, buf, 1, wheel.terrain_ir.GRASS)
    enu = points[:, [0, 2, 1]].astype(float) * [1, -1, 1]
    centre = grid[98, -1] + [0, 0.21, 0]
    idx = np.linalg.norm(enu[faces].mean(1) - centre, axis=1).argmin()
    original = enu[faces[idx]]
    candidate = np.vstack([original, original.mean(0) - [0, 0, 0.15]])
    np.savez(
        tmp_path / "control_collision.npz",
        east_north_height_m=original,
        faces=[[0, 1, 2]],
    )
    np.savez(
        tmp_path / "candidate_collision.npz",
        east_north_height_m=candidate,
        faces=[[0, 1, 3], [1, 2, 3], [2, 0, 3]],
    )
    (tmp_path / "audit.json").write_text(
        json.dumps({"surface_digests": {"collision": digest}})
    )
    result = wheel.compare(stage, 95, 101, "left", tmp_path)
    assert result["control"] == info["control"]
    assert result["nominally_inboard_max_abs_change_m"] == 0
    assert "candidate" in result
    with pytest.raises(ValueError, match="overlap"):
        wheel.compare(stage, 20, 25, "left", tmp_path)
    assert before == {p.name: p.read_bytes() for p in stage.iterdir() if p.is_file()}
