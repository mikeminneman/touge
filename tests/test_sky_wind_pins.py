"""Synthetic metre-scale fixtures, including adverse registration and motion."""

import hashlib
import zlib

import numpy as np
import pytest

from integrations import sky_wind_pins as pins


def instances(n=1, model=24):
    rows = np.zeros(n, pins.INSTANCE)
    rows["model"] = model
    rows["size"][:] = [1, 1, 1, 1, 2]
    rows["q"][:, 3] = 32767
    return rows


def shape(offset=0.0):
    return {
        "pos": [
            [0.0, -100 * offset - 1, 20],
            [0.0, -100 * offset - 1, 80],
            [0.0, -100 * offset - 3, 80],
        ],
        "uv": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]],
        "indices": [0, 1, 2],
    }


def test_signed_packet_rejects_path_traversal_bad_digest_and_changed_length(tmp_path):
    assert pins.INSTANCE.itemsize == 36
    raw = instances().tobytes()
    blob = zlib.compress(raw)
    filename = hashlib.sha256(blob).hexdigest() + ".bin"
    file = tmp_path / filename
    file.write_bytes(blob)
    info = {"compressed": True, "file": filename, "size": 36, "bytes": len(blob)}
    assert pins.packet(tmp_path, info) == raw
    with pytest.raises(ValueError, match="path"):
        pins.packet(tmp_path, dict(info, file="../" + filename))
    with pytest.raises(ValueError, match="length"):
        pins.packet(tmp_path, dict(info, size=35))
    file.write_bytes(blob + b"x")
    with pytest.raises(ValueError, match="digest"):
        pins.packet(tmp_path, info)


def test_endpoint_instrumentation_fails_on_changed_probe(monkeypatch):
    assert "ends.Write(aim.Z)" in pins.ray_program()
    monkeypatch.setattr(
        pins.road, "RAYS", pins.road.RAYS.replace("string ids=code", "changed")
    )
    with pytest.raises(ValueError, match="registration"):
        pins.ray_program()


def test_match_by_xyz_and_reject_unknown_seedling_scale_or_repeated_position():
    rows = instances(2)
    raw = np.array([[11, 22, 903, 1.0, 2.0], [11, 22, 904, 1.0, 2.0]])
    b = np.array([[11, 22, 902, 905, 1.0], [11, 22, 903, 906, 1.0]])
    rows["xyz"][:] = [[11, 22, 4], [11, 22, 3]]
    assert np.array_equal(pins.register(rows, raw, b, 900.0), b[::-1])
    rows["size"][0, 1] = 0
    with pytest.raises(ValueError, match="scale"):
        pins.register(rows, raw, b, 900.0)
    rows["size"][0, 1] = 1
    rows["xyz"][1] = rows["xyz"][0]
    with pytest.raises(ValueError, match="duplicated"):
        pins.register(rows, raw, b, 900.0)


def test_stock_bound_covers_protruding_corners_before_binning():
    rows = instances(model=15)
    b = pins.register(
        rows,
        np.array([[0, 0, 900, 1.0, 2.0]]),
        np.array([[0.0, 0.0, 900.0, 901.0, 1.0]]),
        900.0,
    )
    assert b[0, 4] > 1.04
    assert b[0, 3] >= 902 and b[0, 2] < 900


def test_continuous_contact_can_fall_between_samples_and_close_to_endpoint():
    rays = np.array([[[0, 0, 1], [8, 0, 1]], [[0, 0, 4], [0, 8, 4]]], float)
    bounds = np.array(
        [
            [4, 0.001, 0.99, 1.01, 0.005],  # exactly between broad-phase samples
            [8.04, 0.01, 0.8, 1.2, 0.1],
            [4, 0.0, 1.1, 1.2, 0.006],
            [4, 0.04, 0.99, 1.01, 0.006],
            [0, 8, 3, 5, 2.8],
        ]
    )
    assert pins.broad_phase(rays, bounds).tolist() == [[0, 0], [0, 1], [1, 4]]
    with pytest.raises(ValueError, match="ray"):
        pins.broad_phase(np.zeros((1, 2, 3)), bounds)


def test_swept_support_keeps_risky_intermediate_lod_and_stacked_roots():
    rows = instances(3)
    rows["xyz"][:, 0] = [2, 4, 6]
    rows["xyz"][2, 1] = 0.4
    rays = np.array([[[0, 0, 900.5], [8, 0, 900.5]]])
    active = np.array([[0, 0], [0, 1], [0, 2]])
    kit = {24: [shape(0.48), shape(0.04), shape(0.41)]}
    fixed = pins.hold(rows, kit, rays, active, 900.0)
    assert fixed.tolist() == [True, True, False]
    kit[24][1] = shape(0.4)
    assert pins.hold(rows, kit, rays, active, 900.0).tolist() == [False] * 3
    rows["model"][2] = 12
    assert pins.hold(rows, kit, rays, active, 900.0).tolist() == [False, False, True]


def test_vertical_drop_is_one_way_and_lateral_cap_cannot_hide_contact():
    # A horizontal ray onto a card wholly above, below or away from it.
    tri = np.array([[1, -0.1, 0.007], [1, 0.1, 0.007], [1, 0, 0.015]])
    vs = np.array([tri, -tri, tri + [0, 0.5, 0]])
    dirs = np.array([[1.0, 0, 0]] * 3)
    faces = np.array([[0, 1, 2]])
    still = np.zeros((3, 3))
    moving = still + 0.1
    assert pins.possible(vs, faces, dirs, still).tolist() == [False] * 3
    assert pins.possible(vs, faces, dirs, moving).tolist() == [True, False, False]


def test_all_card_lods_fit_the_signed_envelope_or_fail_closed():
    rows = instances()
    b = np.array([[0, 0, 899.9, 901, 1.0]])
    kit = {24: [shape(0.23), shape(0.04), shape(0.31)]}
    assert pins.check_sizes(rows, b, kit, 900.0) == 9
    kit[24][2] = shape(1.22)
    with pytest.raises(ValueError, match="exceeds"):
        pins.check_sizes(rows, b, kit, 900.0)
    kit[24].pop()
    with pytest.raises(ValueError, match="level"):
        pins.check_sizes(rows, b, kit, 900.0)


def test_bin_membership_is_local_to_a_packet_and_unique():
    a, b = "f" * 64 + ".bin", "3" * 64 + ".bin"
    cells = [{"file": a, "n": 3}, {"file": b, "n": 2}]
    fixed = np.array([True, False, True, False, True])
    table = pins.by_packet(cells, fixed)
    assert table == {a: [0, 2], b: [1]}
    counts = {"habitat": 1, "proposal": 2}
    source = pins.module(table, counts)
    assert "new Set([0,2])" in source and "new Set([1])" in source
    with pytest.raises(ValueError, match="Incomplete"):
        pins.by_packet(cells, fixed[:-1])
    with pytest.raises(ValueError, match="duplicate"):
        pins.module({a: [0, 0, 2]}, counts)


def test_changed_hedge_intersection_requires_a_hold_or_restored_old_shape():
    rows = instances()
    rows["xyz"][0, 0] = 2
    cells = [{"file": "tree", "n": 1}]
    bounds = np.array([[2.0, 0.0, 899.9, 901.0, 1.0]])
    rays = np.array([[[0, 0, 900.5], [4, 0, 900.5]]])
    hits = np.array([[0, 0]])
    kit = {24: [shape(0.4), shape(0.04), shape(0.4)]}

    def audit(saved, preserve):
        variants = {"edge": (kit, {"tree": [0]} if preserve else {}, "test")}
        return pins.lab_check(
            "proposal",
            variants,
            cells,
            rows,
            bounds,
            rays,
            hits,
            np.array([saved]),
            900.0,
        )["edge"]

    with pytest.raises(ValueError, match="Additional edge wind holds"):
        audit(False, False)
    assert audit(True, False)["fixedContacts"] == 1
    assert audit(False, True)["eligible"] == 0
