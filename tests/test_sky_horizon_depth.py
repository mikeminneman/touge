"""Synthetic coverage, movement and geometric seam controls for the preview."""

from copy import deepcopy

import numpy as np
import pytest

from integrations import sky_horizon_depth as d
from integrations import sky_horizon_guard as g
from integrations import sky_horizon_moving as moving
from integrations import sky_horizon_raster as raster
from integrations import sky_horizon_v3 as v3


def tile(x):
    return {
        "id": str(x) + "_0",
        "box": [x, 0, 0, x + 2, 2, 2],
        "file": "tile",
        "parts": [[1, 3, 3, x, 0, 0, x + 2, 2, 2]],
    }


def test_centroid_floor_on_signed_lattice_never_reassigns_faces():
    p = np.array(
        [
            [254, -129],
            [257, -128],
            [257, -127],
            [264, -119],
            [263, -122],
            [265, -119],
            [380, -5],
            [386, -1],
            [390, 0],
        ],
        "<f4",
    )
    f = np.arange(9).reshape(3, 3)
    assert raster.bins(p, f, "2_-1").tolist() == [0, 17, 255]
    assert raster.bins(p, f[:, ::-1], "2_-1").tolist() == [0, 17, 255]


def test_guide_and_xy_margin_do_not_wrap_at_seams():
    t = tile(1390)
    old = np.ones((282, 1), bool)
    box = np.array([t["box"]])
    poses = [{"eye": [0, 0, 0], "guide": 100}]
    hits = np.zeros((1, 1, 9), "<i4")
    hits[0, 0, 0] = 1
    hits[0, 0, 1] = 1
    mask = d.visibility(old.shape, poses, box, hits)
    assert np.flatnonzero(mask.any((1, 2))).tolist() == [1, 2, 3]
    assert mask[2, 0].tolist() == [7, 7, 7] + [0] * 13
    assert d.missing(poses, box, hits, mask, old)["misses"] == 0
    mask[2, 0, 0] = 6
    assert d.missing(poses, box, hits, mask, old)["v1_misses"] == 1
    # Near ring lends the complete tile only when the selection is nonempty.
    box[0, 0] = 1260
    assert d.missing(poses, box, hits, mask, old)["misses"] == 0
    mask[2, 0] = 0
    assert d.missing(poses, box, hits, mask, old)["misses"] == 1


def test_mask_roundtrip_rejects_empty_and_unknown_subsets():
    t = tile(2000)
    mask = np.zeros((282, 1, 16), "<u2")
    mask[27:30, 0, -1] = 32768
    doc = d.record({}, [t], mask)
    assert len(doc["masks"]) == 1
    assert np.array_equal(d.decode(doc, [t]), mask)
    for n in (-1, 65536, 0, 3.7):
        altered = deepcopy(doc)
        altered["masks"][0][-1] = n
        with pytest.raises(ValueError):
            d.decode(altered, [t])
    for k in (-1, 1, 0.2):
        altered = deepcopy(doc)
        altered["windows"][28] = [k]
        with pytest.raises(ValueError):
            d.decode(altered, [t])


def test_open_projected_edge_and_three_centimetre_crack_cannot_hide_a_ridge():
    p = np.array([[0, 0, 1], [16, 0, 1], [16, 16, 1], [0, 16, 1]], "<f4")
    faces = p[[[0, 1, 2], [2, 3, 0]]]

    def inspect(mesh):
        return g.envelope(mesh, np.zeros(2), 4, 4, 4)

    box = inspect(faces)
    assert np.isfinite(box[1:3, 1:3]).all()
    assert box[1, 1, 0] < 1 < box[1, 1, 1]
    assert not np.isfinite(box[0]).any()
    assert len(g.unmatched(faces)) == 4
    cracked = faces.copy()
    cracked[1, :, 2] += 0.03
    assert len(g.unmatched(cracked)) == 6
    assert not np.isfinite(inspect(cracked)[1, 1]).any()
    assert not np.isfinite(inspect(faces[:1])[1, 1]).any()
    with pytest.raises(ValueError, match="Folded"):
        inspect(faces[:, ::-1])


def test_all_guide_eye_positions_and_relief_guards():
    line = np.array([[0, 0, 10, 1], [5000, 5000, 10, 1], [14100, 14100, 10, 1.0]])
    bounds = g.eyes(line)
    assert bounds.shape == (282, 5, 6)
    assert np.all(bounds[:, :, :3] < bounds[:, :, 3:])
    assert np.all(bounds[:, :, 1] <= 6) and np.all(bounds[:, :, 4] >= 14)
    assert np.all(bounds[:, :, 2] <= 1.55) and np.all(bounds[:, :, 5] >= 15)


def test_occlusion_omits_only_explicit_pairs_and_never_overwrites_a_mask(tmp_path):
    base = np.zeros((3, 1, 16), "<u2")
    base[2, 0, -1] = 1
    np.array([[1, 0, 255], [2, 0, 255]], "<i4").tofile(tmp_path / "ids.bin")
    np.array([0, 1], "u1").tofile(tmp_path / "occluded.bin")
    restored = g.combine(tmp_path, base)
    assert restored[:, :, -1].ravel().tolist() == [0, 32768, 1]
    assert base.sum() == 1
    for bad in ([1], [2, 1]):
        np.array(bad, "u1").tofile(tmp_path / "occluded.bin")
        with pytest.raises(ValueError):
            g.combine(tmp_path, base)


def test_station_change_reuses_near_origin_but_updates_band():
    old = np.zeros((282, 3), bool)
    v2 = np.zeros((282, 3, 16), "<u2")
    v2[1, 1, 0] = 2
    v2[1, 2, 0] = 8
    boxes = np.array([tile(x)["box"] for x in (1219, 1259, 1270)])
    poses = [
        {"eye": [0, 0, 0], "guide": 24, "prior": 0},
        {"eye": [-7, 0, 0], "guide": 26, "prior": 0},
        {"eye": [-13, 0, 0], "guide": 30, "prior": 0},
    ]
    full = moving.masks_for(poses, boxes, old, v2, v2)
    assert np.all(full[:2, :, 0] == 65535)
    assert np.all(full[2, :, 0] == 0)
    assert full[:, 1, 1, 0].tolist() == [0, 65535, 2]
    assert full[:, 1, 2, 0].tolist() == [0, 8, 8]
    with pytest.raises(ValueError):
        moving.masks_for(poses, boxes, old, v2, np.zeros_like(v2))
    assert "seen[j]|=access[id]" in moving.compare_source()


def test_nonlocal_replay_labels_rejected():
    for name in ("../one", "", "a/../../b", "stage\\other"):
        with pytest.raises(ValueError):
            v3.study_folder(name)


def test_registered_sweeps_keep_camera_options_and_signed_colour_deltas():
    from integrations import sky_horizon_sweep as sweep

    good = {"query": "width=982&horizon=1", "sources": {"lab-horizon.json": sweep.PIN}}
    assert sweep.registration(good) == ["width=982"]
    for bad in (
        {"query": "horizon=1&horizon2=1"},
        {"query": "width=982"},
        {"sources": {}},
    ):
        with pytest.raises(ValueError):
            sweep.registration({**good, **bad})
    a = np.array([[[255, 255, 255], [0, 0, 0], [0, 11, 0]]], "u1")
    b = np.array([[[0, 0, 0], [61, 65, 62], [16, 11, 0]]], "u1")
    assert sweep.pixels(a, b).tolist() == [3, 1, 1, 255]
