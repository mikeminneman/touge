"""Synthetic seam, soil support and rejection tests for the preview-only shelf."""

import numpy as np
import pytest
import shapely as sh

from integrations import sky_bench as bench
from integrations import sky_bench_fit as fit
from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_source as src


def raw_overlay():
    r = (1.0, 2.0, 3.0, 0, 0, 0, 32767, 1.0, 1.0, 1.0, 0.6, 0.1, 26, 28, 123456789)
    raw = mats.INSTANCE.pack(*r) * 10505
    rows = [
        {
            "row": i,
            "x": 1.0,
            "y": 2.0,
            "old": 3.0,
            "z": 2.875,
            "seed": r[-1],
            "model": r[12],
        }
        for i in mats.ROWS
    ]
    return raw, rows


def test_only_selected_z_changes():
    raw, rows = raw_overlay()
    edited = mats.patch(raw, rows)
    assert edited != raw
    a, b = [np.frombuffer(data, "u1").reshape(-1, 36) for data in [raw, edited]]
    assert np.array_equal(a[:, :8], b[:, :8])
    assert np.array_equal(a[:, 12:], b[:, 12:])
    assert tuple(np.flatnonzero((a != b).any(1))) == mats.ROWS
    assert mats.INSTANCE.unpack_from(raw, 36 * 7290)[2] == 3.0


def test_reject_changed_flags_or_wrong_packet_size():
    raw, rows = raw_overlay()
    with pytest.raises(ValueError, match="length"):
        mats.patch(raw[:-1], rows)
    data = bytearray(raw)
    data[7290 * 36 + 31] ^= 4
    with pytest.raises(ValueError, match="binding"):
        mats.patch(data, rows)


@pytest.mark.parametrize(
    "change",
    [
        {"row": 9414},
        {"row": 9525},
        {"row": 7335},
        {"x": 1.5},
        {"y": 3.0},
        {"model": 28},
        {"seed": 99},
        {"old": 3.01},
        {"z": 3.0},
        {"z": 2.29},
        {"z": 2.8000001},
    ],
)
def test_reject_stale_or_unrepresentable_binding(change):
    raw, rows = raw_overlay()
    rows[0].update(change)
    with pytest.raises(ValueError, match="row|binding|Z edit"):
        mats.patch(raw, rows)


def sample():
    # Flat ends of a basal chord do not show the dip in the middle.
    q = np.array(
        [
            [x, y, -0.10 if x == 1.0 else 0.0]
            for x in (0.0, 1.0, 2.0)
            for y in (0.0, 1.0)
        ]
    )
    faces = np.array([[0, 2, 3], [0, 3, 1], [2, 4, 5], [2, 5, 3]])
    seg = np.array([[[0.1, 0.25, -0.05], [1.9, 0.25, -0.05]]])
    return q, faces, seg


def test_crossing_catches_sag():
    q, faces, seg = sample()
    pts, _ = mats.basal_knots(q, faces, seg)

    def support(x):
        return mats.project(q, faces, x[:, :2]) @ q[:, 2] - x[:, 2]

    assert min(support(seg[0])) > 0
    assert min(support(pts)) == pytest.approx(-0.05)


def test_reject_missing_child():
    q, faces, seg = sample()
    with pytest.raises(ValueError, match="coverage"):
        mats.basal_knots(q, faces[[0, 1, 2]], seg)
    with pytest.raises(ValueError, match="Unsupported"):
        mats.project(q, faces, np.array([[0.2, 1.01]]))


def test_overlap_cannot_hide_an_unsupported_segment():
    q, faces, seg = sample()
    with pytest.raises(ValueError, match="coverage"):
        mats.basal_knots(q, faces[[0, 1, 0, 1]], seg)


def test_edge_overlap_is_checked_across_pieces():
    q, faces, _ = sample()
    # All terrain corners are outside the sliver.
    edge = sh.STRtree([sh.box(0.99, 0.12, 1.01, 0.14)])
    w = fit.pavement(q, faces, edge)
    assert min(w @ q[:, 2]) == pytest.approx(-0.1)
    assert np.allclose(w @ np.ones(len(q)), 1.0)


def test_reject_regraded_fixed_root():
    q, faces, _ = sample()
    roots = np.array([[0.3, 0.2, 0.05], [1.05, 0.2, 0.08]])
    edit = q.copy()
    edit[4:, 2] -= 0.003
    with pytest.raises(ValueError, match="Back-bank"):
        bench.holds(q[faces], edit[faces], roots, np.zeros(2, bool), 1, {})


def test_mortar_pin_includes_vertex_attributes():
    v = np.zeros(3, src.gv.VERTEX)
    v["slot"] = 30
    cell = {"parts": [[30, 3, 3]]}
    data = v.tobytes() + np.arange(3, dtype="<u4").tobytes()
    other = bytearray(data)
    other[17] = 42
    with pytest.raises(ValueError, match="masonry"):
        bench.compare((cell, data), (cell, data), (cell, other))


def test_reflection_is_after_rotation():
    # The preview uses ESU local coordinates and reflects into ENU after rotation.
    r = (11.0, 20.0, 1.0, 0, 0, 1, 1, 1.0, 2.0, 0.5)
    mat = mats.Mat(r, [])
    assert np.allclose(mat.world(np.array([[1.0, 0.0, 0.25]])), [[11.0, 19.0, 1.125]])
