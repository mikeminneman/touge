"""No private input, SDK or game is required for the default mat fit tests."""

import base64
import os
import struct

import numpy as np
import pytest

from integrations import sky_matfit as fit


def triangle(reverse=False):
    start, end = (0.3, 0.1) if reverse else (0.1, 0.3)
    source = {
        "pos": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
        "uv": [[0.1, start], [0.3, start], [0.1, end]],
        "indices": [0, 1, 2],
    }
    raw = np.array([127, 0, 0, 0, 0, 0, -127, 127], "i1")
    signed = raw.copy()
    if not reverse:
        signed[7] = -127
    return source, {
        **source,
        "normals": [[0, 0, -1]] * 3,
        "tangents": [[1, 0, 0]] * 3,
        "basis": base64.b64encode(raw.tobytes() * 3),
        "alternative": base64.b64encode(signed.tobytes() * 3),
    }


def test_model_code_is_standalone_and_has_no_package_calls():
    text = fit.console()
    assert "new Model(s, inputs.Length > 1)" in text
    assert "Packed(m.N[i], 127)" in text
    assert "d.Srgb ==" in text
    for token in (
        "Build(",
        "Package",
        "CUE4Parse",
        "File.",
        "writer.",
        "provider.",
        "/Game/",
    ):
        assert token not in text


@pytest.mark.parametrize("reverse", [False, True])
def test_positive_and_negative_uv_parity(reverse):
    result = fit.frame(*triangle(reverse))
    assert result["reverse_v_triangles"] == int(not reverse)
    assert result["sign_bytes_changed"] == (0 if reverse else 3)
    assert result["corrected_reverse_v_triangles"] == 0
    assert result["min_v_coefficient"] == 1
    assert result["min_projected_u_coefficient"] == 1


def test_original_constant_sign_fails_mirrored_triangle():
    source, result = triangle()
    result["alternative"] = result["basis"]
    with pytest.raises(ValueError, match="Unproven"):
        fit.frame(source, result)


@pytest.mark.parametrize("offset", range(8))
def test_candidate_must_retain_every_vector_and_sign_consistency(offset):
    source, result = triangle()
    raw = bytearray(base64.b64decode(result["alternative"]))
    raw[offset] ^= 1
    result["alternative"] = base64.b64encode(raw)
    with pytest.raises(ValueError, match="packed basis|face signs"):
        fit.frame(source, result)


def test_corner_checks_alone_are_insufficient_for_conservative_bound():
    # Rotations around V agree at each vertex but fail a mixed N_i × T_j term.
    packed = np.array(
        [
            [64, 0, -110, 0, 110, 0, 64, 127],
            [64, 0, 110, 0, -110, 0, 64, 127],
            [127, 0, 0, 0, 0, 0, 127, 127],
        ],
        "i1",
    ).reshape(3, 2, 4)
    t, n = (packed[:, k, :3] / 127 for k in range(2))
    assert (np.cross(n, t)[:, 1] > 0).all()
    with pytest.raises(ValueError, match="Unproven"):
        fit.corrected(
            packed,
            packed,
            np.array([[0, 1, 2]]),
            np.array([[1.0, 0.0, 0.0]]),
            np.array([[0.0, 1.0, 0.0]]),
        )


@pytest.mark.parametrize("bad", ["code", "quadrant", "area", "moved"])
def test_no_collapsed_relocated_or_repacked_mesh(bad):
    source, result = triangle()
    if bad == "code":
        result["basis"] = result["alternative"]
    if bad == "quadrant":
        source["uv"][1][0] = 0.7
    if bad == "area":
        source["uv"][2] = source["uv"][1]
    if bad == "moved":
        result["pos"] = [[0, 0, 0], [1.001, 0, 0], [0, 1, 0]]
    with pytest.raises(ValueError):
        fit.frame(source, result)


def blank(name):
    # Smallest authored blocks repeated through an eleven-level chain.
    block = 8 if name == "spec" else 16
    encoded = bytearray(128 if name == "color" else 148)
    encoded[:4] = b"DDS "
    struct.pack_into("<7I", encoded, 4, 124, 0xA1007, 1024, 1024, block * 65536, 0, 11)
    struct.pack_into("<2I", encoded, 76, 32, 4)
    encoded[84:88] = b"DXT5" if name == "color" else b"DX10"
    struct.pack_into("<I", encoded, 108, 0x401008)
    if name != "color":
        struct.pack_into("<5I", encoded, 128, 71 if name == "spec" else 77, 3, 0, 1, 0)
    return bytes(encoded) + bytes(block * (sum(4**i for i in range(9)) + 2))


@pytest.mark.parametrize("name", ["color", "normal", "spec"])
def test_original_mip_layout_and_colour_semantics(name):
    data = blank(name)
    meta, pixels = fit.texture(name, data)
    assert pixels.shape == (1024, 1024, 4)
    assert meta["Srgb"] == (name == "color")
    assert meta["Codec"] == (1 if name == "spec" else 3)
    assert len(meta["Mips"]) == 11
    with pytest.raises(ValueError, match="codec"):
        fit.texture("color" if name != "color" else "normal", data)
    with pytest.raises(ValueError, match="Truncated"):
        fit.texture(name, data[:-1])
    with pytest.raises(ValueError, match="Trailing"):
        fit.texture(name, data + b"\x00")


@pytest.mark.skipif(
    os.getenv("TOUGE_MATFIT_REPLAY") != "1",
    reason="Requires the private authored kit and local SDK",
)
def test_registered_probe():
    result = fit.geometry()
    levels = [level for model in result["geometry"].values() for level in model["lods"]]
    assert len(levels) == 9
    assert sum(v["vertices"] for v in levels) == 402
    assert sum(v["triangles"] for v in levels) == 246
    assert sum(v["reverse_v_triangles"] for v in levels) == 114
    assert sum(v["sign_bytes_changed"] for v in levels) == 186
    assert sum(v["corrected_reverse_v_triangles"] for v in levels) == 0
    assert min(v["min_projected_u_coefficient"] for v in levels) > 0.49
    assert min(v["min_v_coefficient"] for v in levels) > 0.30
    assert max(v["max_basis_error_deg"] for v in levels) < 0.322
    stats = fit.culls()
    assert stats["counts"] == fit.COUNTS
    assert (
        sum(sum(v["models"].values()) for v in stats["layers"] if not v["used"]) == 8287
    )
    assert (
        sum(
            sum(v["models"].values())
            for v in stats["layers"]
            if v["preview_cm"] == [4500, 7000]
        )
        == 80055
    )
