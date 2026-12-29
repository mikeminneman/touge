"""Synthetic repeatable upper canopy and ground registration checks."""

from pathlib import Path

import numpy as np
import pytest

from touge import grove


def scene():
    origin = np.array([100, -200])
    z = np.full((96, 96), 700.0)
    grid = origin, z, np.zeros_like(z), np.full_like(z, 9.0), np.ones_like(z, bool)
    cfg = {
        "box": [104, -196, 192, -108],
        "step_m": 2,
        "clearance_m": 110,
        "max_triangles": 6000,
    }
    road = np.array([[-100, -150], [-100, -149.6]])

    def flat(q):
        return np.full(len(q), 700.0)

    return cfg, grid, road, flat


def test_config_and_source_fail_closed(tmp_path, monkeypatch):
    template = Path("routes/skyline.grove.toml")
    cfg = grove.read_config(template)
    f = tmp_path / "box.toml"
    for a, b in [
        ("08MF7046", "08MF7045"),
        ("6676", "6677"),
        ("100", "10"),
        ("crown", "unknown"),
    ]:
        f.write_text(template.read_text(encoding="utf8").replace(a, b), encoding="utf8")
        with pytest.raises(ValueError):
            grove.read_config(f)
    monkeypatch.setattr(grove.survey, "fetch", lambda *_: f)
    with pytest.raises(ValueError, match="Changed canopy"):
        grove.read_grid(cfg)


@pytest.mark.parametrize("step", [2, 3, 4])
def test_faces_share_vertices_have_upward_normals_and_sunk_boundaries(step):
    cfg, grid, road, flat = scene()
    cfg["step_m"] = step
    p, f, s = grove.envelope(cfg, grid, road, flat)
    assert np.array_equal(np.unique(f), np.arange(len(p)))
    assert len(np.unique(p[:, :2], axis=0)) == len(p)
    assert (np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])[:, 2] > 0).all()
    u, n = np.unique(
        np.sort(f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1),
        axis=0,
        return_counts=True,
    )
    assert n.max() == 2 and np.all(p[u[n == 1], 2] < 700)
    assert len(np.unique(u[n == 1])) == s["boundary_vertices"]
    assert s["triangles"] == len(f) and p[:, 2].max() == 709
    assert s["nearest_guide_vertex_m"] > 110


def test_no_crossing_unobserved_or_ground_conflict_strips():
    cfg, grid, road, flat = scene()
    grid[4][31:39, :] = False
    surface = lambda q: flat(q) + np.where(q[:, 0] > 160, 3.5, 0)
    p, f, _ = grove.envelope(cfg, grid, road, surface)
    x = p[f, 0]
    assert np.all((x.max(1) <= 131) | (x.min(1) >= 139))
    assert x.max() <= 160 and x.max() > 139
    with pytest.raises(ValueError, match="excessive"):
        grove.envelope(cfg, grid, road, lambda q: flat(q) - 8)
    with pytest.raises(ValueError, match="excessive"):
        grove.envelope(cfg, grid, road + [250, 0], flat)
    with pytest.raises(ValueError, match="excessive"):
        grove.envelope(dict(cfg, max_triangles=2), grid, road, flat)
    with pytest.raises(ValueError, match="guide"):
        grove.envelope(cfg, grid, road * 4, flat)


def test_crown_setback_preserves_bounds_and_stretches_with_tree_height():
    _, grid, _, _ = scene()
    d = np.arange(40, dtype=float)
    q = np.c_[d + 106.5, np.full_like(d, -145.5)]
    ground = np.full_like(d, 700)
    reaches = []
    for h in (6, 15, 25):
        grid[3][:] = h
        top = np.full_like(d, h)
        z = grove.crown_edge(grid, q, d, ground, top, ground, 2)
        assert z[0] == pytest.approx(698.6)
        assert z[-1] == pytest.approx(700 + h)
        assert np.all(np.diff(z) >= 0)
        assert np.max(np.diff(z)) < 1.4
        reaches.append(np.flatnonzero(z >= 700 + h - 1e-6)[0])
    assert reaches[0] < reaches[1] < reaches[2]


def test_crown_option_does_not_invent_footprint_or_fill_holes():
    cfg, grid, road, flat = scene()
    grid[4][37:49, 33:56] = False
    grid[3][:, 50:] = 14
    original, faces, stats = grove.envelope(cfg, grid, road, flat)
    crown, changed, new = grove.envelope(
        dict(cfg, transition="crown"), grid, road, flat
    )
    assert stats == new and np.array_equal(changed, faces)
    assert np.array_equal(original[:, :2], crown[:, :2])
    assert np.array_equal(original[:, 2] < 699, np.isclose(crown[:, 2], 698.6))
    assert np.max(np.abs(original[:, 2] - crown[:, 2])) > 2
    assert crown[:, 2].max() == pytest.approx(714)


def test_grove_edge_check_rejects_between_vertex_cliff():
    cfg, grid, road, flat = scene()

    def drop(q):
        off_grid = np.any(np.abs(q % 1 - 0.5) > 0.01, axis=1)
        return flat(q) - np.where(off_grid, 3.0, 0.0)

    with pytest.raises(ValueError, match="edge"):
        grove.envelope(cfg, grid, road, drop)


def test_ground_sampling_excludes_wheel_surface_and_open_space():
    z = np.array([[0, 0, 680], [10, 0, 690], [10, 10, 690], [0, 10, 680]])
    f = np.array([[0, 1, 2], [0, 2, 3]])
    rim = np.array([[0, 0], [5, 0], [5, 5], [0, 5]])
    query = grove.surface(z, f, rim, [1, 1, 8, 8])
    h = query(np.array([[1, 1], [6, 1], [20, 5]]))
    assert np.isnan(h[0]) and h[1] == 686 and np.isnan(h[2])
    with pytest.raises(ValueError, match="beyond"):
        grove.surface(z, f, rim, [100, 100, 101, 101])


def test_forest_albedo_uses_registered_east_north_grid():
    cfg, grid, _, _ = scene()

    def satellite(en):
        return np.tile(np.where(en[:, 0:1] > 148, 96, 40).astype("u1"), (1, 3))

    args = grid, cfg["box"], satellite, 64
    a = grove.albedo(*args)
    assert a.dtype == np.uint8 and np.array_equal(a, grove.albedo(*args))
    assert a[:, :32].mean() < a[:, 32:].mean() - 40
    uv = grove.uv(np.array([[104, -108], [192, -196]]), cfg["box"])
    assert np.array_equal(uv, [[0, 0], [1, 1]])


def test_render_envelope_tracks_whole_pixel_edges_and_skips_behind_camera(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import check_grove

    cam = {
        "orientation_deg": [0, 0, 0],
        "eye_enh_m": [0, 0, 0],
        "focal_px": 10,
        "frame_px": [20, 20],
    }
    p = np.array([[-4, 10, 0], [0, 10, 4], [4, 10, 0], [1, -2, 0]])
    pix = check_grove.project_screen(p, cam)
    np.testing.assert_allclose(pix[:3], [[6, 10], [10, 6], [14, 10]])
    assert not np.isfinite(pix[-1]).any()
    f = np.array([[0, 1, 2], [0, 1, 3]])
    edge = check_grove.skyline(pix, f, np.arange(5, 16))
    assert np.isinf(edge[[0, -1]]).all()
    np.testing.assert_allclose(edge[1:-1], [10, 9, 8, 7, 6, 7, 8, 9, 10])
    # A horizontal footprint occupies its entire projected width, without bin dilation.
    tile = np.array([[6.0, 7], [6, 10], [12, 10], [12, 7]])
    q = check_grove.skyline(tile, np.array([[0, 1, 2, 3]]), np.arange(6, 13))
    np.testing.assert_allclose(q, 7)
