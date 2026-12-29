"""Paint must follow the road surface, with no duplicate or exposed edges."""

import numpy as np
import pytest

from touge import paint_ir, terrain_ir


def sample():
    rows, cols = 25, 41
    r, c = np.indices((rows, cols), dtype=float)
    lateral = c * 0.2 - 4
    grid = np.stack(
        (r, 900 - 0.08 * r + lateral * 0.035 - lateral**2 * 0.01, -lateral), axis=-1
    ).astype("f4")
    s = np.arange(rows, dtype=float)
    samples = {
        "arc": s,
        "edges": np.full((rows, 2), 4.0),
        "line": np.column_stack(
            (3.15 + 0.5 * np.cos(s / 3), 3.45 + 0.72 * np.sin(s / 4))
        ),
    }
    return grid, terrain_ir._faces(rows, cols), samples


def test_paint_subdivision_preserves_profile_and_perimeter():
    grid, faces, samples = sample()
    cuts = paint_ir.stripe_edges(grid, samples)
    v, tarmac, paint = paint_ir.divide(grid, faces, cuts)
    assert len(paint) > 0
    original = grid.reshape(-1, 3)
    np.testing.assert_array_equal(v[: len(original)], original)
    # Evaluate the original piecewise linear crowned cross-section at every new vertex.
    x, y, z = v.astype(float).T
    expected = np.interp(-z, -grid[0, :, 2], grid[0, :, 1]) - 0.08 * x
    np.testing.assert_allclose(expected, y, rtol=0, atol=1e-4)
    all_faces = np.vstack([tarmac, paint])
    assert paint_ir.verify_edges(all_faces, grid.shape[:2]) > 0
    with pytest.raises(ValueError, match="Paint seam"):
        paint_ir.verify_edges(all_faces[:-1], grid.shape[:2])
    with pytest.raises(ValueError, match="Paint seam"):
        paint_ir.verify_edges(np.vstack([all_faces, paint[:1]]), grid.shape[:2])
    a, b, c = v[all_faces.T].astype(float)
    area = np.cross(b - a, c - a)[:, 1].sum() / 2
    assert area == pytest.approx(24 * 8, abs=1e-5)


def test_asymmetric_stripes_do_not_move_with_the_mesh_midpoint():
    grid, faces, samples = sample()
    samples["edges"][:] = [3.6, 4.4]
    cuts = paint_ir.stripe_edges(grid, samples)
    assert cuts[10, 2:4].mean() == pytest.approx(18)
    reverse = paint_ir.stripe_edges(grid[::-1, ::-1], samples, True)
    np.testing.assert_allclose(reverse, 40 - cuts[::-1, ::-1], atol=1e-5)
    assert cuts[:, 0].min() == 0
    assert cuts.min() >= 0 and cuts.max() <= 40
    v, road, paint = paint_ir.divide(grid, faces, cuts)
    assert paint_ir.verify_edges(np.vstack([road, paint]), grid.shape[:2]) > 0
    assert np.isfinite(v).all()


def test_guard_against_outdated_or_crossed_line_samples():
    grid, _, samples = sample()
    samples["edges"][5, 0] += 0.03
    with pytest.raises(ValueError, match="Stale"):
        paint_ir.stripe_edges(grid, samples)
    samples["edges"][5, 0] -= 0.03
    samples["line"][10, 1] = 0.06
    with pytest.raises(ValueError, match="Overlapping"):
        paint_ir.stripe_edges(grid, samples)


def test_long_stage_float_rounding_is_local_and_does_not_hide_a_shift():
    grid, _, samples = sample()
    xyz = grid.astype(float)
    xyz[:, :, 2] = xyz[:, :, 2] * 1.000025 + 2400.0
    samples["edges"] *= 1.000025
    stored = xyz.astype("f4")
    assert abs(float(np.ptp(stored[0, :, 2])) - 8.0002) > 0.00015
    paint_ir.stripe_edges(stored, samples)
    samples["edges"][2, 0] += 0.001
    with pytest.raises(ValueError, match="Stale"):
        paint_ir.stripe_edges(stored, samples)


@pytest.fixture
def finish_report():
    return {
        "cell": {
            "visuals": {
                "sections": ["posts", "road", "terrain:lining_paint"],
                "materials": ["MI_posts", "asphalt", "MI_lining_paint"],
                "edge_posts": 8,
            }
        },
        "baked": {"dr2_triangles_per_material": {"RoadLine": 123, "TSD+": 456}},
    }


def test_report_checks_paint_and_post_materials(finish_report):
    assert paint_ir.verify_finish(finish_report) == {
        "paint_triangles": 123,
        "paint_material": "MI_lining_paint",
        "edge_posts": 8,
        "post_material": "MI_posts",
    }


@pytest.mark.parametrize("slot", [0, 2])
def test_missing_visual_section_or_wrong_material_slot(finish_report, slot):
    visuals = finish_report["cell"]["visuals"]
    materials = visuals["materials"]
    materials[slot], materials[1] = materials[1], materials[slot]
    with pytest.raises(ValueError, match="section using"):
        paint_ir.verify_finish(finish_report)
    visuals["sections"].pop(slot)
    with pytest.raises(ValueError, match="section and material"):
        paint_ir.verify_finish(finish_report)
    materials.pop(1)
    with pytest.raises(ValueError, match="section using"):
        paint_ir.verify_finish(finish_report)


@pytest.mark.parametrize("count", [None, 0, 3, True])
def test_reject_hidden_or_unpaired_post_section(finish_report, count):
    visuals = finish_report["cell"]["visuals"]
    if count is None:
        del visuals["edge_posts"]
    else:
        visuals["edge_posts"] = count
    with pytest.raises(ValueError, match="paired roadside posts"):
        paint_ir.verify_finish(finish_report)


def test_reject_disabled_posts_or_missing_baked_paint(finish_report):
    finish_report["options"] = {"visuals_edge_posts": False}
    with pytest.raises(ValueError, match="paired roadside posts"):
        paint_ir.verify_finish(finish_report)
    del finish_report["options"]
    baked = finish_report["baked"]["dr2_triangles_per_material"]
    baked["RoadLine"] = 0
    with pytest.raises(ValueError, match="RoadLine"):
        paint_ir.verify_finish(finish_report)
    del baked["RoadLine"]
    with pytest.raises(ValueError, match="RoadLine"):
        paint_ir.verify_finish(finish_report)
