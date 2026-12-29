"""Packed-visual tests on synthetic triangles."""

import struct

import numpy as np
import pytest

from integrations import neighbour_mesh_check as check


def model():
    src = np.array(
        [
            [0, 0, 0, 0, 0, 1, 0.2, 0.3],
            [1, 0, 0, 0, 0, 1, 0.4, 0.3],
            [0, 1, 0, 0, 0, 1, 0.2, 0.7],
        ],
        dtype="<f4",
    )
    return check._project(src, 920.0), np.array([[0, 1, 2]], dtype="<u4")


def test_section_bytes_indices_colour_tangent_and_flags():
    part = model()
    v, t = check._combine([part, part])
    assert t.tolist() == [[0, 1, 2], [3, 4, 5]]
    assert np.all(v["colour"] == 0xFFFFFFFF)
    np.testing.assert_array_equal(v["normal"][0], [0, 0, 1])
    np.testing.assert_array_equal(v["tangent"][0], [0, -1, 0])
    assert v["xyz"][0, 2] == np.float32((920.0 - 479.45233154296875) * 100)
    buf = check._section(v, t)
    assert len(buf) == 61 + 6 * 98 + 2 * 12 and buf[-2:] == b"\x01\x01"
    assert struct.unpack_from("<I", buf, 7 + 6 * 98) == (6,)
    bounds = np.frombuffer(buf, "<f8", offset=len(buf) - 50, count=6)
    np.testing.assert_array_equal(bounds, np.r_[v["xyz"].min(0), v["xyz"].max(0)])


def test_unsupported_uv_and_split_vertices_rejected():
    v, t = model()
    with pytest.raises(ValueError, match="unused"):
        check._combine([(v, np.array([[0, 1, 1]]))])
    v["uv"][0] = 0
    with pytest.raises(ValueError, match="atlas"):
        check._section(v, t)


def fixture():
    v, t = model()
    expected = check._section(v, t)
    a = b"roadoldkerbbeforematerials"
    b = b"road" + expected + b"kerb" + expected + b"materials"
    sections = [(22, 4, 3, 3, 3, 1, expected), (35, 11, 6, 1, 3, 1, expected)]
    return a, b, sections


def test_shifted_sections_preserve_gaps_and_suffix():
    a, b, sections = fixture()
    records, delta = check._compare(a, b, sections)
    assert delta == -2
    assert records["35"]["offset"] == 4 + len(sections[0][-1]) + 4
    assert records["22"]["sha256"] == records["35"]["sha256"]


@pytest.mark.parametrize(
    "offset", [0, 4, 8, 15, 42, 64, 94, 4 + 7 + 3 * 98 + 5, 370, -12, -1]
)
def test_any_geometry_index_attribute_gap_or_material_change_fails(offset):
    a, b, sections = fixture()
    edit = bytearray(b)
    edit[offset] ^= 1
    with pytest.raises(ValueError):
        check._compare(a, edit, sections)


def test_wrong_parent_and_trailing_bytes_rejected():
    a, b, sections = fixture()
    with pytest.raises(ValueError, match="original"):
        check.verify(a, b)
    for edit in [b[:-1], b + b"x"]:
        with pytest.raises(ValueError):
            check._compare(a, edit, sections)
