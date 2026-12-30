"""Synthetic, asset-free coverage of the compressed atlas and native corner split."""

import numpy as np
import pytest

from integrations import detail_vista as vista


def _surface():
    v = np.zeros(4, vista.mesh.VERTEX)
    v["header"] = b"\x80\x11\xe0"
    v["tangent_header"] = b"\x80\x05\x02"
    v["normal"][:, 2] = 1
    v["tangent"][:, 0] = 1
    v["colour"] = 0xFFFFFFFF
    v["xyz"][:, :2] = [[0, 0], [1, 0], [1, 1], [0, 1]]
    v["uv"] = 0.2 + 0.6 * v["xyz"][:, :2]
    f = np.array([[0, 1, 2], [0, 2, 3]], "<u4")
    a = np.zeros((3, 10), float)
    # Different order and winding may occur when the native builder clips a rim.
    a[:, 8:] = v["uv"][[1, 0, 2]]
    a[:, 6:8] = [[0.2, 0.2], [0.9, 0.2], [0.2, 0.9]]
    tri = np.array([[0, 1, 2]])
    return v, f, a, tri


def test_shared_corners_keep_geometry_and_split_uv():
    v, f, a, tri = _surface()
    src, selected = vista._map(v, f, a, tri)
    uv = a[:, 6:8]
    after, faces, old = vista._remap(v, f, src, selected, uv)
    slot = vista.mesh._section(after, faces)
    assert len(after) == 6
    assert not set(faces[0]) & set(faces[1])
    assert np.array_equal(after["xyz"][faces], v["xyz"][f])
    assert vista._verify(slot, v, f, src, selected, uv, old) < 0.00013
    assert np.allclose(after["uv"][faces[0]], uv[[1, 0, 2]] * 0.25 + [0.625, 0.125])
    assert np.allclose(after["uv"][faces[1]], v["uv"][f[1]] * 0.5)


@pytest.mark.parametrize(
    "key", ["normal", "tangent", "xyz", "colour", "source", "island", "winding"]
)
def test_reject_geometry_or_uv_change(key):
    v, f, a, tri = _surface()
    src, selected = vista._map(v, f, a, tri)
    uv = a[:, 6:8]
    after, faces, old = vista._remap(v, f, src, selected, uv)
    if key == "winding":
        faces[0] = faces[0, ::-1]
    elif key == "colour":
        after["colour"][0] = 0
    elif key in ("source", "island"):
        after["uv"][faces[1 if key == "source" else 0, 0], 1] += 0.001
    else:
        after[key][-1, 0] += 0.001
    with pytest.raises(ValueError):
        vista._verify(vista.mesh._section(after, faces), v, f, src, selected, uv, old)


@pytest.mark.parametrize("defect", ["duplicate", "moved", "missing", "extra"])
def test_ambiguous_registration_fails(defect):
    v, f, a, tri = _surface()
    if defect == "duplicate":
        v["uv"][3] = v["uv"][2]
    elif defect == "moved":
        a[1, 8] += 1e-6
    elif defect == "missing":
        f = f[1:]
    elif defect == "extra":
        f = np.vstack([f, f[0]])
    with pytest.raises(ValueError):
        vista._map(v, f, a, tri)


def test_unregistered_inputs_rejected():
    v, f, _, _ = _surface()
    payload = vista.mesh._section(v, f)
    with pytest.raises(ValueError, match="Unknown control"):
        vista.section(payload, None, None)
    for raw in (
        b"",
        payload[:60],
        payload[:-1],
        payload + b"\x00",
        payload[:-1] + b"\x03",
    ):
        with pytest.raises(ValueError):
            vista._unpack(raw)
    with pytest.raises(ValueError, match="trial name"):
        vista.build("../../invalid")


def _selectors(blocks):
    bits = np.arange(32, 64, 2, dtype="<u8")
    planes = (blocks[:, :, None] >> bits) & 3
    n = len(blocks)
    return planes.reshape(n, n, 4, 4).transpose(0, 2, 1, 3).reshape(4 * n, 4 * n)


def test_wrap_preserves_outer_pixels_and_endpoint_colours():
    src = np.random.default_rng(888).integers(0, 2**64, size=(8, 8), dtype="<u8")
    out = vista._extend(src)
    for image, observed in [
        (_selectors(src), _selectors(out)),
        (src & 0xFFFFFFFF, out & 0xFFFFFFFF),
    ]:
        n = len(image)
        axis = np.r_[np.arange(n), np.full(n // 2, n - 1), np.zeros(n // 2, int)]
        assert np.array_equal(observed, image[axis[:, None], axis[None, :]])


@pytest.mark.parametrize("n", [4, 8, 32, 64])
def test_island_pixels_unchanged(n):
    rng = np.random.default_rng(256)
    region = rng.integers(0, 2**64, size=(n, n), dtype="<u8")
    patch = rng.integers(0, 2**64, size=(n // 2, n // 2), dtype="<u8")
    atlas = vista._combine(region, patch)
    assert np.array_equal(atlas[:n, :n], region)
    assert np.array_equal(atlas[n // 4 : 3 * n // 4, 5 * n // 4 : 7 * n // 4], patch)
    with pytest.raises(ValueError):
        vista._combine(region, patch[1:])


def test_perimeter_includes_bilinear_neighbours():
    grid = np.zeros((16, 16), dtype="<u8")
    change = np.ones_like(grid)
    # Exactly on a block corner. All four neighbouring BC1 blocks must remain unchanged.
    uv = np.array([[8, 8], [10, 8], [8, 10]]) / 64
    result = vista._guard(grid, change, uv, np.array([[0, 1, 2]]), 64)
    assert np.all(result[1:3, 1:3] == 0)
    assert result[3, 3] == 1


@pytest.mark.parametrize("n", [4, 8, 16])
def test_coarse_chart_guards_both_regional_wrap_edges(n):
    base = np.zeros((n // 4, n // 4), "<u8")

    def decode(raw, w, h):
        return np.full((h, w, 3), 200 if raw == b"test" else 11, dtype="u1")

    def encode(rgb):
        assert rgb.shape == (2 * n, 2 * n, 3)
        assert np.all(rgb[:n, : n + 1] == 11)
        assert np.all(rgb[:n, -1] == 11)
        assert np.all(rgb[n // 4 : 3 * n // 4, 5 * n // 4 : 7 * n // 4] == 200)
        return bytes(8 * (n // 2) ** 2)

    # Use a sentinel BC1 payload for the exact 8² patch, including all four blocks.
    def sentinel(raw, w, h):
        return decode(b"test" if raw == bytes([123]) * 32 else raw, w, h)

    out = vista._coarse(base, bytes([123]) * 32, sentinel, encode)
    assert np.array_equal(out[: n // 4, : n // 4], base)
    if n == 16:
        assert out[1:3, 5:7].tobytes() == bytes([123]) * 32
