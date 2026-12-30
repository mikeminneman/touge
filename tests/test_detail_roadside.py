"""Stock native channel packing and survey-backed bank shading."""

import math
import struct

import numpy as np
import pytest

from integrations import detail_roadside as detail


def test_unregistered_visual_is_rejected_before_work():
    with pytest.raises(ValueError, match="Wrong rally visual export"):
        detail.bake(b"other build", verge=True)


def test_native_conditional_order_and_underlayers():
    raw = np.array(
        [[0, 0, 255, 0], [0, 255, 255, 0], [255, 255, 255, 0], [255, 255, 255, 255]],
        "u1",
    )
    np.testing.assert_array_equal(detail._shares(raw), np.eye(4))
    a = 128 / 255
    np.testing.assert_allclose(
        detail._shares(np.array([[128, 128, 255, 128]], "u1"))[0],
        [(1 - a) ** 3, a * (1 - a) ** 2, a * (1 - a), a],
    )


def test_stock_seam_fully_stone_and_no_red_edit():
    n = 4
    raw = np.array(
        [[0, 0, 255, 0], [0, 255, 255, 0], [255, 255, 255, 0], [0, 255, 255, 255]], "u1"
    )
    field = np.zeros((n, 4), "u1")
    field[:, 3] = 255
    out = detail._paint(raw, field, np.zeros(n, "u1"), np.zeros((n, 4), "i1"))
    np.testing.assert_array_equal(out, np.tile([0, 0, 255, 255], (4, 1)))
    np.testing.assert_array_equal(raw[:, 1], [0, 255, 255, 255])


def test_survey_channels_have_distinct_material_responses():
    n = 8
    raw = np.tile(np.array([0, 0, 255, 0], "u1"), (n, 1))
    field = np.zeros((n, 4), "u1")
    field[:4] = np.eye(4, dtype="u1") * 255
    tags = np.zeros(n, "u1")
    tags[4:6] = [127, 255]
    proxy = np.zeros((n, 4), "i1")
    proxy[6, 3] = 127
    result = detail._paint(raw, field, tags, proxy)
    np.testing.assert_array_equal(result[:, 2], 255)
    np.testing.assert_array_equal(result[7], raw[7])
    share = detail._shares(result)
    np.testing.assert_allclose(share.sum(1), np.ones(n))
    assert share[0, 1] > 0.6
    assert share[1, 2] > 0.36
    assert share[2, 0] > 0.50 and share[2, 2] > 0.36
    assert share[3, 3] == 1
    assert share[4, 3] > 0.29 and share[5, 1] > 0.53
    assert share[6, 2] > 0.40


def test_tilted_enu_normal_and_tangent_are_orthogonal():
    n = np.array([[0.0, 0.0, 1.0]])
    t = np.array([[0.0, 1.0, 0.0]])
    proxy = np.array([[50, 0, 117, 127]], "i1")
    normal, tan, stats = detail._shade(n, t, proxy, math.pi / 2)
    assert abs(normal[0, 0]) < 1e-6 and normal[0, 1] < -0.25
    assert 15 < stats["max_angle_deg"] < 22
    assert stats["max_abs_dot"] < 1e-6 and stats["max_length_error"] < 1e-6
    assert np.dot(tan[0], t[0]) > 0.9
    assert np.dot(normal[0], tan[0]) == pytest.approx(0, abs=1e-6)
    np.testing.assert_array_equal(n, [[0, 0, 1]])


@pytest.mark.parametrize(
    "proxy", [[0, 0, -127, 125], [125, 0, 24, 110], [0, 0, 127, 0], [0, 0, 0, 117]]
)
def test_invalid_normal_or_steep_rotation_aborts(proxy):
    with pytest.raises(ValueError):
        detail._shade(
            np.array([[0.0, 0.0, 1.0]]),
            np.array([[0.0, 1.0, 0.0]]),
            np.array([proxy], "i1"),
            0.0,
        )


def sparse_input():
    rows = np.array([[0, 0, 127, 1], [0, 0, 127, 31]], "i1").view("<u4")[:, 0]
    return np.array([1, 2 * 256 + 255], "<u4"), np.column_stack(
        (np.array([1, 3], "<u4"), rows)
    )


def test_sparse_toe_slots_and_tag_high_bit():
    tags, toe = sparse_input()
    tag, mixed, verge = detail._sparse(tags, toe, (3, 1, 1))
    np.testing.assert_array_equal(tag, [1, 0, 255])
    np.testing.assert_array_equal(mixed[:, 3], [0, 1, 0])
    np.testing.assert_array_equal(verge[:, 3], [31])


@pytest.mark.parametrize(
    "kind", ["tag", "repeated", "misplaced", "badnormal", "unknown"]
)
def test_unregistered_sparse_rows_fail_closed(kind):
    tags, toe = sparse_input()
    if kind == "tag":
        tags[0] = 128
    if kind == "repeated":
        tags[1] = tags[0]
    if kind == "misplaced":
        toe[0, 0] = toe[1, 0]
    if kind == "badnormal":
        toe[0, 1] = 0
    if kind == "unknown":
        toe[1, 0] = 4
    with pytest.raises(ValueError):
        detail._sparse(tags, toe, (3, 1, 1))


def test_one_omitted_uv_cannot_shift_subsequent_verge_rows():
    header = b"\x80\x0b\x08" + struct.pack("<I", 3)
    full = b"\0\x11" + bytes(143)
    reduced = b"\x80\x11\x10" + bytes(127)
    buf = header + full + reduced + full + struct.pack("<4I", 3, 0, 1, 2) + bytes(50)
    starts, f = detail._addresses(buf, 3, 1, 12)
    np.testing.assert_array_equal(starts, [9, 155, 284])
    np.testing.assert_array_equal(f, [[0, 1, 2]])
    with pytest.raises(ValueError):
        detail._addresses(buf[:-1], 3, 1, 12)
