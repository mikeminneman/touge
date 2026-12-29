"""Projected grove detail must not displace a vertex or reverse any UV faces."""

import numpy as np
import pytest
from scipy import ndimage as ndi

from touge import grove
from touge import visual_leaves as leaves


def patch(step=2):
    cfg = {"box": [120, -360, 216, -264], "step_m": step}
    xy, t, _ = grove._vertices(cfg)
    # One section of steep canopy with a small gap down the centre.
    selected = (xy[:, 0] > 179) & (xy[:, 0] < 196) & (abs(xy[:, 1] + 314) > 6)
    t = t[selected[t].all(1)]
    ids, faces = np.unique(t.ravel(), return_inverse=True)
    xy = xy[ids]
    z = 862 + 5 * np.sin(xy[:, 0] / 3) + 1.2 * np.sin(xy[:, 1])
    v = np.column_stack([xy, z])
    return (
        v,
        faces.reshape(-1, 3),
        cfg,
        np.array([[80.0, -400.0], [85.0, -320.0], [86.0, -190.0]]),
    )


@pytest.mark.parametrize("step", [2, 3, 4])
def test_shared_lattice_keeps_mip_zero_registration(step):
    v, t, cfg, guide = patch(step)
    box = np.asarray(cfg["box"])
    uv = leaves._layout(v, t, box, step, guide)
    assert uv.dtype == np.dtype("<f4")
    assert np.all((uv > 0) & (uv < 1))
    np.testing.assert_array_equal(uv, leaves._layout(v, t, box, step, guide[::-1]))
    valid, xyz = leaves._locate(v, t, uv, 512)
    raster = np.zeros((512, 512, 3))
    raster[valid] = xyz
    pad = ndi.distance_transform_edt(
        ~valid, return_indices=True, return_distances=False
    )
    field = raster[tuple(pad)]
    # Both sides of the gap and every outer edge, including its endpoints.
    edges, n = np.unique(
        np.sort(t[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1),
        axis=0,
        return_counts=True,
    )
    lip = edges[n == 1]
    s = np.linspace(0, 1, 65)
    w = np.column_stack([s, 1 - s])
    truth = (w @ v[lip]).reshape(-1, 3)
    st = (w @ uv[lip]).reshape(-1, 2)
    read = np.column_stack(
        [
            ndi.map_coordinates(x, (512 * st[:, ::-1] - 0.5).T, order=1, mode="nearest")
            for x in field.transpose(2, 0, 1)
        ]
    )
    assert np.linalg.norm(read[:, :2] - truth[:, :2], axis=1).max() < 1.0
    assert np.all(np.diff(uv[v[:, 1] == v[0, 1], 0]) > 0)


@pytest.mark.parametrize("strength", [np.nan, -0.05, 1.1, np.inf])
def test_strength_bounds(strength):
    with pytest.raises(ValueError, match="strength"):
        leaves.finish(*patch(), None, strength=strength)


def test_soft_finish_preserves_layout_and_is_repeatable():
    args = (*patch(), np.full((512, 512, 3), [64, 78, 55], dtype=np.uint8))
    uv, default = leaves.finish(*args)
    assert np.array_equal(default, leaves.finish(*args, strength=0.93)[1])
    softer_uv, softer = leaves.finish(*args, strength=0.73)
    assert np.array_equal(uv, softer_uv)
    assert not np.array_equal(softer, default)
    assert np.array_equal(softer, leaves.finish(*args, strength=0.73)[1])
    assert np.std(np.diff(softer.astype(float), axis=0)) < np.std(
        np.diff(default.astype(float), axis=0)
    )


def test_original_vertex_and_texel_inputs_remain_unchanged():
    v, t, cfg, guide = patch()
    base = np.full((512, 512, 3), [64, 78, 55], dtype=np.uint8)
    inputs = [v, t, guide, base]
    before = [a.copy() for a in inputs]
    uv, rgb = leaves.finish(v, t, cfg, guide, base)
    reverse, repeat = leaves.finish(v, t, cfg, guide[::-1], base)
    assert rgb.dtype == np.uint8 and rgb.shape == base.shape
    assert np.std(rgb[..., 1]) > 4
    np.testing.assert_array_equal(uv, reverse)
    np.testing.assert_array_equal(rgb, repeat)
    for a, b in zip(inputs, before, strict=True):
        np.testing.assert_array_equal(a, b)


@pytest.mark.parametrize(
    "mode", ["missing", "moved", "spun", "outside", "far", "zero", "nan", "source"]
)
def test_wrong_origin_and_bad_uv_inputs_fail(mode):
    v, t, cfg, guide = patch()
    base = np.zeros((512, 512, 3), np.uint8)
    if mode == "missing":
        t = t[:0]
    elif mode == "moved":
        v[:, 0] -= cfg["box"][0]
    elif mode == "spun":
        t[0] = t[0, ::-1]
    elif mode == "outside":
        t[0, 1] = len(v)
    elif mode == "far":
        guide += 5000
    elif mode == "zero":
        guide[1] = guide[0]
    elif mode == "nan":
        v[0, 2] = np.nan
    elif mode == "source":
        base = base[:128]
    with pytest.raises(ValueError):
        leaves.finish(v, t, cfg, guide, base)


def test_inverted_or_degenerate_uv_triangles_cannot_be_painted():
    v, t, cfg, guide = patch()
    uv = leaves._layout(v, t, np.asarray(cfg["box"]), 2, guide)
    uv[t[0, 0]] = uv[t[0, 1]]
    with pytest.raises(ValueError, match="Folded"):
        leaves._locate(v, t, uv, 512)
