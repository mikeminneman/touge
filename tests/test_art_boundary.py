"""Small offline fixtures, no stage files or game dependencies."""

from __future__ import annotations

import struct

import numpy as np
import pytest

from integrations import art_control as tp
from touge import art_boundary as g


def _mesh(points, triangles):
    return tp.Mesh(
        np.asarray(points, dtype=float), np.asarray(triangles, dtype=np.int64)
    )


def slabs():
    # Two adjacent materials. UV duplication along both diagonals and a shared middle point.
    mixed = _mesh(
        [
            [0, 0, 0],
            [1, 0, 0],
            [0, 1, 0],
            [1, 0, 0],
            [1, 1, 0],
            [0, 1, 0],
            [0, 1, 0],
            [1, 1, 0],
            [0, 2, 0],
            [1, 1, 0],
            [1, 2, 0],
            [0, 2, 0],
            [99, 99, 99],
        ],
        np.arange(12).reshape(4, 3),
    )
    rock = _mesh(
        [[1, 0, 0], [2, 0, 0], [1, 1, 0], [2, 1, 0], [1, 2, 0], [2, 2, 0]],
        [[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]],
    )
    return {"mixed": mixed, "rock": rock}


def shifted(distance):
    m = slabs()
    for xyz, _ in m.values():
        xyz[(xyz == [1, 1, 0]).all(axis=1), 0] += distance
    return m


def test_exact_weld_uv_and_unused():
    b = g.boundary(**slabs())
    assert b.audit["unused"] == 1
    assert len(b.xyz) == 9 and len(b.edges) == 2
    assert len(b.mixed_open) == 4 and len(b.rock_open) == 4
    i, a = g.bends(b.xyz, b.edges)
    np.testing.assert_array_equal(b.xyz[i], [[1, 1, 0]])
    np.testing.assert_allclose(a, [0])


def test_component_counts_do_not_round_or_force_t_junctions():
    m = slabs()
    m["rock"].xyz[:, 0] += 0.000001
    assert not len(g.boundary(**m).edges)
    # A long edge shares endpoints only with the two shorter ones on the other surface.
    long = _mesh([[1, 0, 0], [2, 0, 0], [1, 2, 0]], [[0, 1, 2]])
    assert not len(g.boundary(slabs()["mixed"], long).edges)


def test_boundary_invariant_under_reordering_and_reflection():
    a = slabs()
    b = g.boundary(**a)
    rev = g.boundary(**{k: _mesh(x, t[::-1, ::-1]) for k, (x, t) in a.items()})
    np.testing.assert_array_equal(rev.xyz[rev.edges], b.xyz[b.edges])
    assert rev.audit == b.audit


def test_pair_accepts_consistent_motion_and_resplit_uv():
    m = shifted(0.1)
    xyz, f = m["rock"]
    m["rock"] = _mesh(xyz[f].reshape(-1, 3), np.arange(f.size).reshape(-1, 3))
    a, b = g.corresponding(slabs(), m)
    assert np.count_nonzero((a.xyz != b.xyz).any(axis=1)) == 1
    np.testing.assert_allclose(np.linalg.norm(a.xyz - b.xyz, axis=1).max(), 0.1)
    assert g.bends(b.xyz, b.edges)[1].item() > 0


def test_split_twin_rejected_and_overtravel_rejected():
    m = shifted(0.1)
    m["mixed"].xyz[4, 0] = 1  # one copy stays put
    with pytest.raises(ValueError):
        g.corresponding(slabs(), m)
    with pytest.raises(ValueError, match="Excessive"):
        g.corresponding(slabs(), shifted(0.3))


def test_disallow_reversed_face_pair_even_where_boundaries_match():
    m = slabs()
    m["rock"].faces[1] = [2, 3, 1]  # no shared edge, same boundary counts
    with pytest.raises(ValueError, match="Inverted"):
        g.corresponding(slabs(), m)


def test_seams_require_opposite_directions():
    m = slabs()
    assert g.boundary(**m).audit["same_direction"] == 0
    m["rock"].faces[0] = [2, 1, 0]
    assert g.boundary(**m).audit["same_direction"] == 1
    with pytest.raises(ValueError):
        g.corresponding(slabs(), m)


def test_surface_transfer_can_land_on_neighbour_not_source_triangle():
    m = slabs()
    q = np.asarray([[1.10, 0.1, 0], [1.1, 0.1, 0.0004], [0.1, 0.1, 0.009]])
    d = g.support(q, list(m.values()), radius=0.001)
    np.testing.assert_allclose(d, [0, 0.0004, np.inf], atol=1e-12)
    assert np.isinf(g.support(q, [m["mixed"]])).all()


def test_nonmanifold_and_zero_leg_not_eligible():
    x = np.array([[0.0, 0, 0], [0, 0.005, 0], [0, 1, 0], [1, 0, 0]])
    assert not len(g.bends(x, np.array([[0, 1], [1, 2]]))[0])
    assert not len(g.bends(x, np.array([[0, 1], [1, 2], [1, 3]]))[0])


def test_placement_handedness_origin_roundtrip():
    placement = {
        "cx": 10,
        "cz": -12,
        "tx": -1,
        "tz": -2,
        "dy": 3,
        "theta_deg": 90,
        "ground_offset_m": 0,
    }
    # East from (10,12) decrements UE-Y, north decrements UE-X, Up increments UE-Z.
    src = np.array(
        [
            [-100, -200, 80300],
            [-100, -300, 80300],
            [-200, -200, 80300],
            [-100, -200, 80400],
        ]
    )
    local = tp.local(src, placement, 800)
    np.testing.assert_allclose(
        local, [[10, 12, 0], [11, 12, 0], [10, 13, 0], [10, 12, 1]], atol=1e-12
    )
    assert np.linalg.det(src[1:] - src[0]) < 0 < np.linalg.det(local[1:] - local[0])
    for k, v in (("theta_deg", np.nan), ("ground_offset_m", 0.01)):
        with pytest.raises(ValueError):
            tp.local(src, {**placement, k: v}, 800)


def test_station_finite_guide_not_ride_arc():
    p = np.zeros((3, 8))
    p[:, 0] = [0, 2, 4]
    p[:, 1:4] = [[0, 0, 1], [2, 0, 2], [4, 0, 3]]
    p[:, 7] = [100, 103, 108]
    s = g.station([[1, 2, 2], [3, -4, 2], [5, 0, 3], [2, 1, 0]], p)
    np.testing.assert_allclose(s.guide, [101.5, 105.5, 108, 103])
    np.testing.assert_allclose(s.left, [2, -4, 0, 1])
    np.testing.assert_allclose(s.distance, [2, 4, 1, 1])
    np.testing.assert_allclose(s.rise, [0.5, -0.5, 0, -2])
    np.testing.assert_array_equal(s.segment, [0, 1, 1, 0])
    np.testing.assert_array_equal(s.ties, [1, 1, 1, 2])
    with pytest.raises(ValueError):
        g.station([[1, 2, 3]], p[::-1])


def test_distance_uses_triangle_footprint_and_sweeps():
    m = _mesh([[0, 0, 0], [10, 0, 0], [0, 10, 0]], [[0, 1, 2]])
    d = g.clearance([[4, 4, 50], [8, -0.4, 0], [12, 0, 0]], m)
    np.testing.assert_allclose(d, [0, 0.4, np.inf])
    # Neither endpoint touches, but the moving segment passes through the strip.
    assert g.clearance([[[-2, 1, 50], [10, 1, 50]]], m)[0] == 0
    # Vertical face collapses to an EN segment and must still block.
    wall = _mesh([[0, 0, 0], [0, 1, 0], [0, 0, 1]], [[0, 1, 2]])
    assert g.clearance([[0.1, 0.5, 40]], wall)[0] == pytest.approx(0.1)


def _strip():
    rows = bytearray(b"\x80\x0b\x08" + struct.pack("<I", 3))
    for i, h in enumerate((b"\x00\x11", b"\x80\x11\x10", b"\x80\x11\x20")):
        row = bytearray(145 if len(h) == 2 else 130)
        row[: len(h)] = h
        struct.pack_into("<3d", row, len(h), i, -i, 3)
        row[len(h) + 48 : len(h) + 51] = b"\x80\x05\x02"
        rows.extend(row)
    rows.extend(struct.pack("<4I", 3, 0, 1, 2) + bytes(48) + b"\x01\x01")
    return rows


def test_variable_uv_stride_and_final_shortened_row():
    stream = _strip()
    p, f, end = tp._road(memoryview(stream), 0, 3, 1)
    assert end == len(stream)
    np.testing.assert_array_equal(p, [[0, 0, 3], [1, -1, 3], [2, -2, 3]])
    np.testing.assert_array_equal(f, [[0, 1, 2]])
    bad = _strip()
    bad[7 + 145 + 2] = 0x30
    with pytest.raises(ValueError):
        tp._road(memoryview(bad), 0, 3, 1)
    bad = _strip()
    struct.pack_into("<I", bad, len(bad) - 54, 4)
    with pytest.raises(ValueError):
        tp._road(memoryview(bad), 0, 3, 1)
    with pytest.raises(ValueError):
        tp._road(memoryview(stream[:-1]), 0, 3, 1)


def test_refuse_stale_registration(tmp_path):
    f = tmp_path / "registration.json"
    f.write_bytes(b"{}")
    with pytest.raises(ValueError):
        tp._json(f, "0" * 64)
    with pytest.raises(ValueError):
        tp.load("unexpected")
    with pytest.raises(ValueError):
        tp.load("mixed", variant="other")
