"""Hillside review checks. The private B43 receipt is optional in CI."""

import numpy as np
import pytest

from integrations import lakeside_study as hill


def sample():
    xy = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [2, 1]], dtype="<f4")
    pts = np.zeros((len(xy), 8), "<f4")
    pts[:, :2] = xy
    pts[:, 5] = 1
    pts[:, 6:] = (hill.OFFSET + (xy * 0.5 + 0.25) * hill.SPAN) / 2048
    faces = np.array([[0, 2, 1], [1, 2, 3], [3, 4, 1]], "<u4")
    return pts, faces


def test_same_shared_edge_and_orientation():
    pts, faces = sample()
    keys, patch, local, _ = hill.remap(pts, faces, hill.LOW + [140, 190])
    assert list(keys) == [0, 1]
    assert len(patch) == 4
    assert np.array_equal(patch[local[1, [2, 0]], :6], pts[faces[2, [0, 2]], :6])
    assert patch[local, :6].tobytes() == pts[faces[:2], :6].tobytes()


@pytest.mark.parametrize("change", ["corner", "normal", "uv", "winding", "duplicate"])
def test_reject_corrupt_patch(change):
    pts, faces = sample()
    keys, patch, local, _ = hill.remap(pts, faces, hill.LOW + [140, 190])
    if change == "winding":
        local[1] = local[1, ::-1]
    elif change == "duplicate":
        keys[1] = keys[0]
    else:
        patch[1, {"corner": 2, "normal": 5, "uv": 6}[change]] += 0.0001
    with pytest.raises(ValueError):
        hill.verify(pts, faces, keys, patch, local)


def test_mismatched_frame_or_overlapping_chart_rejected():
    pts, faces = sample()
    with pytest.raises(ValueError, match="alias"):
        hill.remap(pts, faces, np.zeros(3))
    uv = np.tile([[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]], (2, 1))
    en = uv.copy()
    en[3:] += 4.0
    with pytest.raises(ValueError, match="Overlapping"):
        hill.coverage(uv, np.arange(6).reshape(2, 3), en, 32)


def test_bare_land_and_boundary_stay_clear():
    grid = np.indices((64, 64)).transpose(1, 2, 0) + hill.LOW + 30.0
    valid = np.ones((128, 128), bool)
    valid[55:70, 55:70] = False
    top = np.arange(128**2).reshape(128, 128) % 11 + 8.0
    grid[0] = np.nan
    rgb, alpha = hill.colour(grid, top, valid, 1.0)
    assert np.isfinite(rgb).all() and np.isfinite(alpha).all()
    assert np.all(alpha[:5] == 0) and np.all(alpha[26:39, 26:39] == 0)
    assert alpha.max() > 0.5
    with pytest.raises(ValueError, match="No measured"):
        hill.colour(grid, top, np.zeros_like(valid), 1.0)


@pytest.mark.skipif(
    not (hill.HISTORY / "index.json").exists(), reason="Local stage only"
)
def test_actual_hillside_registration():
    stage, _, pts, faces, _ = hill.atlas()
    keys, patch, local, _ = hill.remap(pts, faces, stage["origin"])
    assert len(local) == 1135 and len(patch) == 636
    restored = np.zeros_like(faces)
    restored[keys] = np.unique(faces[keys])[local]
    keep = np.ones(len(faces), bool)
    keep[keys] = False
    restored[keep] = faces[keep]
    assert np.array_equal(restored, faces)
