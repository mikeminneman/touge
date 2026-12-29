"""Independent Minami height study. No running editor or private input required."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import susuki_height

    return susuki_height


@pytest.mark.parametrize("lod", range(3))
def test_keep_fans_winding_and_every_root(lab, lod):
    original = lab.art.mesh(lod)
    base = np.array(original["pos"])
    for key, (leaf, plume) in lab.SHAPES.items():
        model = lab.shape(key, lod)
        points = np.asarray(model["pos"])
        uv = np.asarray(model["uv"])
        assert model["indices"] == original["indices"]
        assert np.array_equal(points[:, :2], base[:, :2])
        assert np.array_equal(points[base[:, 2] < 0], base[base[:, 2] < 0])
        assert (points[:, 2] >= base[:, 2]).all()
        assert np.all((0 <= uv) & (uv <= 1))
        heads = (uv[:, 0] < 0.5) & (uv[:, 1] > 0.5)
        assert heads.any() == bool(plume)
        if plume:
            assert points[heads, 2].max() == pytest.approx(plume * 105)
            assert points[~heads, 2].max() < points[heads, 2].max()
            assert plume > leaf


def test_deterministic_maintained_shoulder_and_tall_pockets(lab):
    d = np.linspace(1.1, 32, 4000)
    xy = np.c_[d * 3, d * 5]
    scale = np.interp(d, [1, 4, 6.8], [0.21, 0.3, 1])
    tops = {
        key: np.array([0.94 * leaf, 1.03 * plume])
        for key, (leaf, plume) in lab.SHAPES.items()
    }
    selected = lab.distribute(xy, d, scale, tops)
    assert np.array_equal(selected, lab.distribute(xy, d, scale, tops))
    assert np.all(selected[d <= 4] == "Cut")
    assert all(lab.SHAPES[name][1] == 0 for name in selected[d < 5.4])
    heights = np.array([tops[name].max() for name in selected]) * scale
    assert 1.30 < np.median(heights[d > 6.8]) < 1.70
    assert 1.70 < heights.max() <= 2


def test_sightline_hold_keeps_low_original_dimensions(lab, monkeypatch):
    rows = np.tile([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0], (3, 1))
    rows[:, 0] = [1.0, 2.0, 3.0]

    # One root fails the summit test, a second fails the lake view.
    def summit(eyes, target, xy, low, high, r):
        return (xy[:, 0] != 1) | (high < 1.2)

    def lake(xy, r, low, high, stamp):
        return (xy[:, 0] != 2) | (high < 1.2)

    monkeypatch.setattr(lab.field.brush, "summit_clear", summit)
    monkeypatch.setattr(lab.field, "lake", lake)
    selected = np.array(["Field"] * 3)
    levels = [lab.shape("Field", i) for i in range(3)]
    audit = lab.screen(
        rows, np.zeros(3), selected, {"Field": levels}, None, [[1, 0, 0]], {}
    )
    assert audit == {"width": 0, "fuji": 1, "lake": 1}
    assert selected.tolist() == ["Cut", "Cut", "Field"]
    levels[0]["pos"][0][2] = -99
    with pytest.raises(ValueError, match="Root depth"):
        lab.screen(
            rows, np.zeros(3), selected, {"Field": levels}, None, [[1, 0, 0]], {}
        )


def test_refuse_mismatched_ground_controls(lab):
    img = np.zeros((20, 30, 3), np.int16)
    before, after = img.copy(), img.copy()
    before[:2] = 25
    after[:5] = 25
    diff = lab.compare(before, after, img, img)
    assert diff == {"bare_changed": 0, "changed": 90, "before": 60, "after": 150}
    with pytest.raises(ValueError, match="Bare"):
        lab.compare(before, after, img, before)


@pytest.mark.parametrize("lod,triangles", [(0, 32), (1, 16), (2, 10)])
def test_low_cover_keeps_short_fans_and_anchored_feet(lab, lod, triangles):
    from integrations import sward

    mesh = sward.mesh(lod)
    points = np.asarray(mesh["pos"])
    uv = np.asarray(mesh["uv"])
    roots = points[points[:, 2] < 0]
    assert len(mesh["indices"]) == 3 * triangles
    assert len(roots) == (10 if lod == 2 else 16)
    assert not np.any((uv[:, 0] < 0.5) & (uv[:, 1] > 0.5))
    assert all(tuple(p) in set(map(tuple, sward.mesh(0)["pos"])) for p in roots)
    a, b, c = points[np.reshape(mesh["indices"], (-1, 3))].transpose(1, 0, 2)
    assert (np.linalg.norm(np.cross(b - a, c - a), axis=1) > 0.01).all()


def test_cover_contour_and_priority(lab):
    from integrations import sward

    xy = np.array([[0.0, 0], [0.4, 0], [1.0, 0], [0.0, 1.0]])
    row = np.array([[0.0, 0, 0, 0, 0, 0, 1, 1, 1, 1]])
    assert (sward.footprints(xy, row) == 0).all()
    row[0, 3:7] = sward.Rotation.from_euler("y", 45, degrees=True).as_quat()
    assert sward.footprints(xy, row).tolist() == [0, 0, -1, 0]
    selected = sward.select_first(
        xy[:2], np.ones(2), np.array([False, True]), np.random.default_rng(0)
    )
    assert list(selected) == [1]


def test_negative_combined_sightline_and_native_registration(lab, monkeypatch):
    from integrations import sward_export

    rows = np.array([[0.0, 0, 0, 0, 0, 0, 1, 1, 1, 1]])
    model = np.array(["Cut"])
    shapes = {"Cut": [lab.shape("Cut", 0)]}
    monkeypatch.setattr(lab.field, "lake", lambda *args: np.array([False]))
    with pytest.raises(Exception, match="Combined field"):
        lab.screen(rows, np.zeros(3), model, shapes, [], [], {}, strict=True)
    raw = {"instances": [{"id": "pilot", "transform": {}}]}
    with pytest.raises(Exception, match="Changed original transform"):
        sward_export.instances("Nagao", raw, rows, {"Cut": [0]})


def test_gap_register_rejects_unknown_area_and_site_drift(lab):
    from integrations import sward_export

    values = {
        "edge": np.array([4.0]),
        "timed": np.array([120.0]),
        "left": [True],
        "reason": np.array(["spacing"]),
    }
    audit = {"samples": 1, "counts": {"spacing": 1}, "timestamp_range": [0, 200]}
    points = sward_export.diagram(audit, values)
    assert points["points"][0][:2] == [120, -4]
    assert "spacing" in points["unknown"]
    for key, wrong in [("timed", [-1]), ("edge", [32.01]), ("reason", ["bare"])]:
        with pytest.raises(Exception, match="Unregistered gap"):
            sward_export.diagram(audit, {**values, key: np.array(wrong)})
