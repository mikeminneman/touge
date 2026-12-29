"""Synthetic compact ground and coverage checks without a game or survey."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

from touge import acr, paint_ir, terrain_ir, visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import horizon, visual_cover
finally:
    sys.path.pop(0)


def _surface(dx=0):
    doc = {
        "materials": [
            {"name": name} for name in (acr.CODE, terrain_ir.GRASS, paint_ir.PAINT)
        ],
        "meshes": [
            {"primitives": [{"material": i, "attributes": {}} for i in range(3)]}
        ],
        "buffers": [{}],
    }
    vertices = np.array([[0, 0, 0], [0, 0, 4], [4, 0, 4], [4, 0, 0]], dtype="<f4")
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype="<u4")
    return visual_grid._encode(
        doc,
        vertices + np.array([dx, 0, 0], "f4"),
        faces,
        vertices + np.array([10, 0, 0], "f4"),
        faces[:1],
        faces[1:],
    )


def _mask(x=0, y=0, side=4):
    return visual_cover._PlanMask(
        {"min_x": x, "max_x": x + side, "min_z": y, "max_z": y + side}
    )


def test_compact_and_apron_use_the_reported_display_surface(tmp_path):
    render = tmp_path / "render"
    render.mkdir()
    surface = _surface()
    (render / "touge_surface.glb").write_bytes(surface)
    visuals = {"touge_surface_sha256": hashlib.sha256(surface).hexdigest()}
    report = {
        "cell": {"visuals": visuals},
        "placement": {
            "theta_deg": 0,
            "cx": 0,
            "cz": 0,
            "tx": 0,
            "tz": 0,
            "world": {"min_x": 0, "max_x": 4, "min_z": 0, "max_z": 4},
        },
    }
    plan = np.array(
        [
            [0, 0],
            [400, 0],
            [400, 400],
            [0, 400],
            [50, 50],
            [275, 50],
            [50, 275],
            [500, 175],
        ],
        "f4",
    )
    faces = np.array([[4, 5, 6], [5, 6, 7]])

    def check():
        return visual_cover.compact_cover(tmp_path, report, plan, faces, 4)

    expected = {
        "dropped_under_ground": 1,
        "vertices_sunk_under_ground": 2,
        "rim_vertices_sunk": 1,
        "uncovered_m2": 0.0,
    }
    assert check() == expected
    # A replacement mesh sits beyond the host bounds. Do not use it unless pinned.
    apron = _surface(5)
    (render / "touge_apron_surface.glb").write_bytes(apron)
    assert check() == expected
    visuals["touge_apron_surface_sha256"] = hashlib.sha256(apron).hexdigest()
    assert check()["dropped_under_ground"] == 0
    with pytest.raises(ValueError, match="Unconfirmed cover"):
        horizon.validate_cover(check(), expected)
    visuals["touge_apron_surface_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Stale touge_apron_surface"):
        check()
    (render / "touge_surface.glb").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Stale touge_surface"):
        check()


def test_host_origin_centroid_crop_and_negative_indices():
    mask = _mask(-0.27, -1, 2)
    p = np.array([[0, -0.75], [0.45, -0.75], [0.23, -0.25]])
    f = np.array([[0, 1, 2]])
    mask.add(p, f)
    # Centre (23, -50) cm lies inside, while the global cell centre (50, -50) misses.
    assert mask.covered(np.array([[0, -50], [-100, -50], [200, -50]])).tolist() == [
        True,
        False,
        False,
    ]
    shifted = _mask(0, -1, 2)
    shifted.add(p, f)
    assert not shifted.drawn.any()
    # The triangle reaches into the host but its centroid lies outside.
    clipped = _mask()
    clipped.add(np.array([[-6, 0], [-6, 4], [3, 0]]), f)
    assert not clipped.drawn.any() and not len(clipped.cells)


def test_shared_edge_determinant_rounds_before_double_grid_query():
    a, b, c, d = np.array(
        [[20.5, 39.7], [8.5, 123.4], [124.7, 47.6], [120.2, 173.4]], "f4"
    )
    tri = np.array([[a, b, c], [b, d, c]])
    centre = a * 1e-8 + (b.astype(float) + c) * (0.5 - 0.5e-8)
    mask = _mask(*((centre - 50) / 100), side=0.99)
    mask._raster(tri)
    assert not mask.drawn.any()
    # The exact point lies inside the first triangle. Promoting too early hides the miss.
    mask._raster(tri.astype(float))
    assert mask.drawn.all()


def test_interior_hole_coarse_exclusion_and_exposed_area():
    mask = _mask(side=7)
    plan = np.array(
        [[0, 0], [700, 0], [700, 700], [0, 700], [50, 50], [650, 50], [50, 650]], "f4"
    )
    f = np.array([[4, 5, 6]])
    mask.drawn[:] = True
    # All fine cells filled, but no ground vertices in the 100 m coarse cell.
    assert not mask.exclusions(plan, f, 4)["dropped_under_ground"]
    mask.cells = visual_cover._keys(plan[:1])
    good = mask.exclusions(plan, f, 4)
    assert good["dropped_under_ground"] == 1 and good["uncovered_m2"] == 0
    mask.drawn[2, 2] = False
    assert not mask.exclusions(plan, f, 4)["dropped_under_ground"]
    mask.drawn[2, 2] = True
    plan[:4] /= 7
    exposed = mask.exclusions(plan, f, 4)
    assert exposed["uncovered_m2"] > 0
    with pytest.raises(ValueError, match="Culling extends"):
        horizon.validate_cover(exposed, good)
