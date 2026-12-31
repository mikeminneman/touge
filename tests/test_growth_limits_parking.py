"""Registration, evidence and material isolation for the optional parking mask."""

from contextlib import nullcontext

import numpy as np
import pytest
import shapely as sh

from integrations import growth_limits_parking as pk


def test_pixel_grid_east_first_outer_origin_south_row_and_voids():
    origin, grid = pk.draw_grid(sh.box(40.3, -428.6, 45, -425.4))
    assert origin.tolist() == [39, -430]
    assert grid[1, 3].tolist() == pytest.approx([39.35, -429.85])
    assert grid.shape[1] % 4 == 0
    mask = np.zeros(grid.shape[:2], dtype=bool)
    mask[1:5, 2:7] = True
    mask[2, 3] = False
    mask[6, 17:19] = True
    poly = pk.pixels(mask, origin)
    assert poly.is_valid and poly.area == pytest.approx(0.21)
    assert sh.contains_xy(poly, 39.25, -429.85)
    assert not sh.contains_xy(poly, 39.35, -429.75)
    assert np.array_equal(sh.contains_xy(poly, grid[:, :, 0], grid[:, :, 1]), mask)
    rings = pk.ring_list(poly)
    assert sh.union_all([sh.Polygon(p["outer"], p["holes"]) for p in rings]).equals(
        poly
    )
    with pytest.raises(ValueError, match="binary"):
        pk.pixels(np.where(mask, 128, 0), origin)


def synthetic_holds(monkeypatch, classification=2):
    monkeypatch.setattr(
        pk, "PATCHES", {"fixture": (0, {"A": [(1, 1), (10, 1), (10, 8), (1, 8)]})}
    )
    monkeypatch.setattr(pk, "frame", lambda *_: (np.zeros(2), np.eye(2)))
    xy = np.stack(
        np.meshgrid(np.arange(0, 7, 0.2), np.arange(0, 9, 0.2)), axis=-1
    ).reshape(-1, 2)
    ground = np.c_[xy, np.ones(len(xy))]
    monkeypatch.setattr(
        pk.survey_data,
        "materials",
        lambda *_: (ground, np.full(len(xy), classification), []),
    )
    return (
        np.array([sh.box(2, 0, 11, 6)]),
        np.array([sh.box(4, 3, 4.8, 4)]),
        sh.box(5, 2, 6, 3),
    )


def test_whole_pixel_inside_reserve_outside_objects_and_survey_gaps(monkeypatch):
    reserve, obstacles, turf = synthetic_holds(monkeypatch)
    mask, poly, info = pk.raster("fixture", None, (reserve, obstacles, turf))
    assert poly.within(reserve[0])
    assert poly.disjoint(turf) and poly.distance(obstacles[0]) >= 0.10
    assert info["unconfirmed_samples_held"] > 0
    assert not sh.contains_xy(poly, 9, 4)
    assert sh.contains_xy(poly, 3, 4)
    assert set(np.unique(mask)) == {0, 128}


def test_raised_returns_cannot_support_paving(monkeypatch):
    with pytest.raises(ValueError, match="Missing parking ground"):
        pk.raster("fixture", None, synthetic_holds(monkeypatch, 1))


def test_no_extrapolated_or_unconfirmed_paint(monkeypatch):
    monkeypatch.setattr(
        pk, "STROKES", [((1.0, 2.0), (2.0, 2.0)), ((3.0, 2.0), (4.0, 2.0))]
    )
    _, xy = pk.draw_grid(sh.box(0, 0, 5, 3))

    def ortho(images, p):
        v = p[..., 1] - pk.civil.art_control.ORIGIN[1]
        y = np.where(abs(v - 2) < 0.11, 200, 120)
        rgb = np.repeat(y[..., None], 3, axis=2)
        if images == "bad" and p.shape[1] == 25:
            rgb[0, 12] = [248, 247, 70]
        return rgb

    monkeypatch.setattr(pk.survey, "orthophoto", ortho)

    def paint(m, src="good"):
        return pk.white_lines(np.zeros(2), np.eye(2), xy, m, src)

    mask = np.full(xy.shape[:2], 128, dtype=np.uint8)
    assert len(paint(mask)) == 2
    assert (mask == 255).sum() == 20
    assert (mask[(xy[..., 0] > 2) & (xy[..., 0] < 3)] == 128).all()
    with pytest.raises(ValueError, match="Unverified paint pixel"):
        paint(np.full_like(mask, 128), "bad")
    with pytest.raises(ValueError, match="outside measured"):
        paint(np.zeros_like(mask))
    monkeypatch.setattr(
        pk.survey, "orthophoto", lambda images, p: np.full((*p.shape[:2], 3), 200)
    )
    with pytest.raises(ValueError, match="contrast"):
        paint(np.full_like(mask, 128))


def test_one_empty_slot_allowed_but_reject_displaced_or_duplicate_geometry(monkeypatch):
    monkeypatch.setattr(pk.civil, "native", lambda: nullcontext(None))
    mesh = np.array([[0, 0], [2, 0], [0, 2]], dtype=float)
    indices = np.array([[0, 1, 2]])
    monkeypatch.setattr(
        pk.civil, "mesh", lambda raw, k: (mesh + (5 if k == 12 else 0), indices)
    )
    patch = {"sample": sh.box(0, 0, 1, 1)}
    report = pk.slots(patch)["sample"]
    assert report == {
        "1": {"faces": 1, "area_m2": 1.0},
        "12": {"faces": 0, "area_m2": 0.0},
    }
    with pytest.raises(ValueError, match="Displaced"):
        pk.slots({"bad": sh.box(50, 50, 51, 51)})
    monkeypatch.setattr(pk.civil, "mesh", lambda raw, k: (mesh, indices))
    with pytest.raises(ValueError, match="overlapping"):
        pk.slots(patch)


def test_replay_does_not_overwrite_existing_mask(tmp_path):
    saved = tmp_path / "hakone.r8"
    saved.write_bytes(b"unchanged")
    with pytest.raises(ValueError, match="destination exists"):
        pk.generate(tmp_path)
    assert saved.read_bytes() == b"unchanged"
