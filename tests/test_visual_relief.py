"""The old regional lattice stays exact at the join. Never require private survey data."""

import numpy as np
import pytest
from scipy.spatial import Delaunay

from touge import horizon
from touge import visual_relief as vr


def ring():
    xx, yy = np.mgrid[-384:385:96, -384:385:96]
    v = np.c_[xx.ravel(), yy.ravel(), np.full(xx.size, 41.625)]
    f = Delaunay(v[:, :2]).simplices
    v, f = horizon._skirts(v, f, np.zeros(2), 384)
    settings = {
        "crs": "EPSG:6676",
        "north_m": 1152,
        "west_m": 1920,
        "focus_en_m": [-1500, 960],
        "tiles": {"tile": "pin"},
    }
    return v.astype("<f4"), f.astype("<u4"), settings


def prepare(v, f, spec, profile="lean"):
    return vr.extend(
        v, f, np.zeros(2), spec, profile, lambda xy: (xy[:, 0] * 0.1, {"tile": "pin"})
    )


def test_preserve_original_surface_reconstruct_outer_skirt_and_uv():
    v, f, s = ring()
    results = [prepare(v, f, s, profile) for profile in ("lean", "balanced", "lean")]
    for x, g, h in results:
        assert np.array_equal(v[:-32], x[: len(v) - 32])
        assert np.array_equal(f[:-64], g[: len(f) - 64])
        assert g.max() < len(x)
        faces = g[g.max(1) < np.unique(x[:, :2], axis=0).shape[0]]
        pairs = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edge, count = np.unique(np.sort(pairs, axis=1), axis=0, return_counts=True)
        outer = x[edge[count == 1], :2]
        assert count.max() == 2
        assert np.all(
            ((outer == x[:, :2].min(0)).all(1) | (outer == x[:, :2].max(0)).all(1)).any(
                1
            )
        )
        uv = vr.uv(x[:, :2], h)
        assert np.all((uv > 0) & (uv < 1))
        assert np.allclose(
            vr.offsets(uv.astype(float), h) * [1, -1] + h["center_en_m"],
            x[:, :2],
            rtol=0,
            atol=0.001,
        )
        assert h["triangles_added"] == len(g) - len(f)
    assert np.array_equal(results[0][1], results[2][1])
    assert len(results[0][1]) < len(results[1][1])


def test_open_flipped_or_duplicate_face_cannot_hide_behind_old_skirt():
    v, f, s = ring()
    index = np.flatnonzero((v[f[:-64], 0] == v[:, 0].min()).sum(1) == 2)[0]
    flipped = f.copy()
    flipped[index] = f[index, ::-1]
    for bad in [np.delete(f, index, axis=0), flipped, np.vstack([f[index], f])]:
        with pytest.raises(ValueError, match="perimeter"):
            prepare(v, bad, s)
    v[1, 1] += 0.25
    with pytest.raises(ValueError, match="skirt|perimeter"):
        prepare(v, f, s)


def test_wrong_crs_extents_focus_and_unreviewed_source():
    v, f, s = ring()
    for k, w in [
        ("crs", "EPSG:32654"),
        ("west_m", 1921),
        ("focus_en_m", [0, 0]),
        ("tiles", {"tile": "old"}),
    ]:
        with pytest.raises(ValueError):
            prepare(v, f, {**s, k: w})


def test_old_clamped_pad_replaced_on_both_axes():
    size = 512
    info = {
        "core_span_m": 21504,
        "center_en_m": [0.0, 0.0],
        "band": vr.BAND,
        "west_m": 23040,
        "north_m": 14400,
    }
    rgb = np.full((size, size, 3), 255, np.uint8)

    def sample(xy):
        x, y = xy.T
        return np.column_stack(
            [(x + 33792) / 350, (25152 - y) / 300, np.zeros_like(x)]
        ).astype("u1")

    atlas = vr.atlas(rgb, np.zeros(2), info, sample, lambda c: c)
    seam = 114  # 112 pixels of band + 2 of old padding
    assert not np.any(atlas[:seam, :, 2]) and not np.any(atlas[:, :seam, 2])
    assert np.all(atlas[seam:, seam:] == 255)
    assert (
        atlas[300, 113, 0] > atlas[300, 110, 0]
        and atlas[113, 300, 1] > atlas[110, 300, 1]
    )
    assert vr.overview(atlas, info, width=100).size == (100, 81)


def test_only_reviewed_snow_survives_without_altering_original_classes():
    classes = np.array([[4, 11], [9, 2]], "u1")
    bounds = [60, 60, 100, 100]
    clean, count = vr.reviewed_mask(classes, bounds, [80, 80, 100, 100])
    assert count == 1 and classes[0, 1] == 11 and clean.tolist() == [[4, 5], [9, 2]]
    with pytest.raises(ValueError, match="Unreviewed"):
        vr.reviewed_mask(classes, bounds, [60, 60, 80, 80])
    with pytest.raises(ValueError, match="Unknown"):
        vr.reviewed_mask(classes + 1, bounds, bounds)


def test_window_time_zone_and_bounds_checked_before_io(tmp_path):
    from types import SimpleNamespace

    scene = {
        "id": "S2A_T54SUD_20230517T013459_L2A",
        "epsg": 32654,
        "bounds": [100, 100, 200, 200],
        "time": "2023-05-17T01:37:37Z",
    }
    base = SimpleNamespace(
        transform=None,
        rgb=None,
        metadata={"bounds": scene["bounds"], "epsg": 32654, "scenes": [scene]},
    )
    for k, v in (
        ("time", "2024-05-17T01:37:37Z"),
        ("bounds", [99, 100, 200, 200]),
        ("epsg", 32655),
    ):
        with pytest.raises(ValueError):
            vr.Mosaic(base, {"windows": [{**scene, k: v}]}, tmp_path)
    with pytest.raises(ValueError, match="Duplicate"):
        vr.Mosaic(base, {"windows": [scene, scene]}, tmp_path)
