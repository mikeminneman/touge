"""Test visual-only road and ground adaptation without game tools or downloads."""

import json
import shutil

import numpy as np
import pytest
import shapely as sh
from scipy.spatial import Delaunay, cKDTree

from touge import acr, paint_ir, terrain, terrain_ir, visual_grid


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "processed"
    folder.mkdir()
    target = tmp_path / "stage"
    s = np.linspace(0, 120, 601)
    axis = np.c_[s, 0 * s, 0.03 * s]
    cross = np.linspace(-3, 3, 9)
    xyz = axis[:, None] + cross[None, :, None] * [0, 1, 0.04]
    xyz[:, :, 2] -= 0.003 * cross**2
    # A small real bump and a two-centimetre lateral shift in between regular samples.
    xyz[209, :, 2] += 0.009
    xyz[299, :, 1] += 0.02
    verts = xyz.reshape(-1, 3)
    acr.export_stage(
        target,
        verts,
        visual_grid._faces(len(xyz), len(cross)),
        xyz[:, 4],
        np.full(len(s), 6.0),
    )
    np.savez(folder / "mesh.npz", vertices=verts, origin=np.zeros(3))
    np.savez(
        folder / "road.npz",
        arc=s,
        s=s,
        edges=np.full((len(s), 2), 3.0),
        line=np.full((len(s), 2), 2.8),
        single_lane=[[55.5, 68]],
    )
    grid = xyz[:, :, [0, 2, 1]] * [1, 1, -1]
    x, y = np.mgrid[-20:141:0.5, -22:23:0.5].reshape(2, -1)
    ground = np.c_[x, y, 0.03 * x + 0.04 * y]
    tin, _ = terrain.terrain_mesh(
        grid, [0, 0], ground, sh.box(-18, -20, 138, 20), reach=13, profile="long"
    )
    terrain_ir.add_terrain(target, tin)
    paint_ir.add_paint(target, folder)
    return target, folder, grid.astype("f4"), tin


def test_visual_copy_is_repeatable_preserves_physics_and_stitches_to_vista(
    source, tmp_path
):
    target, folder, grid, tin = source
    before = [(target / name).read_bytes() for name in ("stage.json", "collision.glb")]
    audit = visual_grid.prepare(target, folder)
    assert audit == visual_grid.prepare(target, folder)
    assert before == [
        (target / name).read_bytes() for name in ("stage.json", "collision.glb")
    ]
    render = target / "render"
    assert json.loads((render / "touge_surface.json").read_bytes()) == audit
    assert audit["triangles"] < 0.6 * audit["source_triangles"]
    assert audit["open_interior_edges"] == audit["max_shared_gap_m"] == 0
    assert audit["terrain"]["discarded"] > 0
    assert audit["terrain"]["max_height_within_8m"] <= 0.10
    assert audit["road"]["max_plan_m"] <= 0.008
    assert audit["road"]["max_height_m"] <= 0.002
    assert audit["road"]["max_span_m"] <= 1.2 + 1e-10
    assert audit["road"]["stripe_transitions"] >= 2
    # Reopen the display asset independently. The collision file stays in place.
    (tmp_path / "stage.json").write_text("{}")
    shutil.copyfile(render / "touge_surface.glb", tmp_path / "collision.glb")
    _, doc, data = terrain_ir._read(tmp_path)
    v, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    land, _ = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    rows = audit["road"]["retained_rows"]
    display = v[: rows * 9].reshape(rows, 9, 3)
    # Neither the vertical bump nor the lateral jog can be skipped.
    for i in [0, 209, 299, len(grid) - 1]:
        assert (display == grid[i]).all(axis=(1, 2)).any()
    old = len(terrain.perimeter(grid))
    new = len(terrain.perimeter(display))
    outer = tin["outer_count"]
    np.testing.assert_array_equal(
        land[new : new + outer], tin["positions"][old : old + outer]
    )


@pytest.mark.parametrize(
    "fault,reason",
    [("outer", "rim"), ("inner", "attachment"), ("hole", "triangle count")],
)
def test_rim_damage_rejected_before_publishing(source, monkeypatch, fault, reason):
    target, folder, _, _ = source
    original = visual_grid._terrain

    def broken(grid, *args):
        land, faces, stats = original(grid, *args)
        if fault == "hole":
            faces = faces[:-1]
        else:
            i = len(terrain.perimeter(grid)) if fault == "outer" else 3
            land[i, 1] += 0.03
        return land, faces, stats

    monkeypatch.setattr(visual_grid, "_terrain", broken)
    with pytest.raises(ValueError, match=reason):
        visual_grid.prepare(target, folder)
    assert not (target / "render" / "touge_surface.glb").exists()


def test_stale_stripe_metadata_cannot_repaint_a_physics_mesh(source):
    target, folder, _, _ = source
    file = folder / "road.npz"
    with np.load(file) as saved:
        data = dict(saved)
    data["line"][25, 1] -= 0.08
    np.savez(file, **data)
    with pytest.raises(ValueError, match="paint contours"):
        visual_grid.prepare(target, folder)


def test_selector_preserves_both_ends_of_stripe_changes():
    grid = np.zeros((25, 9, 3))
    grid[:, :, 0] = np.arange(25)[:, None] * 0.2
    grid[:, :, 2] = -np.arange(9)
    cuts = np.tile([0.2, 0.4, 3.9, 4.1, 7.5, 7.7], (len(grid), 1))
    cuts[3:7, 0] = 0
    cuts[14:17, 2:4] = 4
    cuts[21, 4:6] -= 0.04
    keep, audit = visual_grid._select_rows(grid, cuts, 0.2)
    assert {2, 3, 6, 7, 13, 14, 16, 17, 21} <= set(keep)
    assert audit["max_height_m"] == 0
    with pytest.raises(ValueError, match="spacing"):
        visual_grid._select_rows(grid, cuts, 1.21)


def test_walking_triangle_locator_reproduces_omitted_plan_positions():
    rng = np.random.default_rng(7)
    points = np.vstack(
        ([[0, 0], [20, 0], [20, 5], [0, 5]], rng.random((160, 2)) * [20, 5])
    )
    query = rng.random((300, 2)) * [20, 5]
    tri = Delaunay(points)
    cells, weights, _ = visual_grid._locate(tri, query)
    np.testing.assert_array_equal(cells, tri.find_simplex(query))
    np.testing.assert_allclose(
        (points[tri.simplices[cells]] * weights[:, :, None]).sum(axis=1),
        query,
        atol=1e-12,
    )
    with pytest.raises(ValueError, match="outside"):
        visual_grid._locate(tri, np.array([[20.1, 3.0]]))


def test_terrain_refinement_restores_an_outlier_inside_a_coarse_cell(source):
    _, _, grid, tin = source
    n = len(terrain.perimeter(grid))
    count = tin["outer_count"]
    verts = tin["positions"].copy()
    interior = verts[n + count :]
    xy = interior[:, [0, 2]] * [1, -1]
    distance = cKDTree(verts[:n, [0, 2]] * [1, -1]).query(xy)[0]
    dropped = ~visual_grid._initial_samples(xy, distance)
    index = np.flatnonzero(dropped & (distance > 3) & (distance < 7))[0]
    interior[index, 1] += 1
    visible, _, stats = visual_grid._terrain(grid[::6], verts, n, count)
    assert (visible == interior[index]).all(axis=1).any()
    assert stats["max_height_within_2_5m"] <= 0.04
    assert stats["max_height_within_8m"] <= 0.10


def test_guard_on_private_surface_keeps_collision_and_road_primitives(source):
    target, folder, *_ = source
    original = (target / "collision.glb").read_bytes()
    control = visual_grid.prepare(target, folder)
    audit = visual_grid.prepare(target, folder, guard=True)
    assert (target / "collision.glb").read_bytes() == original
    assert "guard" not in control["terrain"]
    assert audit["terrain"]["guard"]["added_triangles"] >= 0
    assert audit["open_interior_edges"] == audit["max_shared_gap_m"] == 0
    for field in (
        "collision_sha256",
        "attachment_edges",
        "paint_triangles",
        "road_triangles",
        "road",
    ):
        assert audit[field] == control[field]


def test_shoulders_compare_identical_positions_and_reject_a_different_stage(
    source, tmp_path, monkeypatch
):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import check_shoulders

    target, folder, grid, _ = source
    with pytest.raises(ValueError, match="compact"):
        check_shoulders.check(target)
    visual_grid.prepare(target, folder)
    control = tmp_path / "compact"
    shutil.copytree(target, control)
    visual_grid.prepare(target, folder, guard=True)
    result = check_shoulders.compare(target, control)
    for item in (result, result["baseline"]):
        assert item["sample"]["paired"] == len(grid) * 2 * 25
    info = json.loads((control / "stage.json").read_bytes())
    info["id"] = "other"
    (control / "stage.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="different"):
        check_shoulders.compare(target, control)
