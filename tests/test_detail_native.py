"""Regression checks for stage-only signed export and texture replacements."""

import hashlib
import json
import struct

import pytest

from integrations import detail_native as detail


def _texture(width):
    levels = width.bit_length()
    start = 80
    base = start + 32 * levels
    h = (
        0,
        base + 96,
        3,
        0,
        0,
        800 + 44 * levels,
        base,
        base,
        base,
        base + 72,
        base + 72,
        base + 72,
        base + 80,
        base + 72,
        base + 72,
    )
    out = bytearray(h[1])
    struct.pack_into("<15I", out, 0, *h)
    struct.pack_into("<Q", out, start - 8, 32 * levels)
    body = bytearray(109)
    body[:4] = b"\x04\x04\x19\x03"
    body[93:101] = b"PF_DXT1\0"
    for offset in (4, 77):
        struct.pack_into("<II", body, offset, width, width)
    struct.pack_into("<I", body, 105, levels)
    for level in range(levels):
        w = width >> level
        n = max(1, w // 4) ** 2 * 8
        struct.pack_into("<QqQQ", out, start + 32 * level, len(body) + 4, -1, n, 72)
        body += struct.pack("<I", level) + bytes(n) + struct.pack("<III", w, w, 1)
    body += bytes(12)
    struct.pack_into("<Q", body, 53, len(body) - 61)
    struct.pack_into("<Q", out, base + 8, len(body))
    return out + body + b"\xc1\x83\x2a\x9e"


def test_texture_larger_smaller_and_same_mip_count():
    for a, b in ((8, 16), (16, 8), (8, 8)):
        old = _texture(a)
        new = _texture(b)
        new[-33] ^= 1
        assert detail._check_texture(old, new)["mips"] == b.bit_length()


@pytest.mark.parametrize("position", [20, 60, 72, 80, 104, 260, -24, -1])
def test_wrong_legacy_size_name_inline_offsets_and_trailer(position):
    old = _texture(8)
    new = _texture(16)
    new[position] ^= 1
    with pytest.raises(ValueError):
        detail._check_texture(old, new)


def test_rebase_preserves_other_export_sizes_and_metadata():
    data = bytearray(60 + 3 * 72)
    struct.pack_into("<I", data, 4, len(data))
    struct.pack_into("<II", data, 32, 60, len(data))
    for i in range(3):
        struct.pack_into("<QQ56s", data, 60 + 72 * i, 7 * i, 7, bytes([i]) * 56)
    for n in (1, 123):
        adjusted = detail._resize(data, 3, 1, n)
        assert adjusted[:132] == data[:132]
        assert struct.unpack_from("<QQ", adjusted, 132) == (7, n)
        assert struct.unpack_from("<QQ", adjusted, 204) == (7 + n, 7)
        assert adjusted[148:204] == data[148:204] and adjusted[220:] == data[220:]
    data[204] ^= 1
    with pytest.raises(ValueError, match="contiguous"):
        detail._resize(data, 3, 1, 3)


def test_ticket_rejects_wrong_scope_and_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(detail, "texture_stems", lambda: ("T_own",))
    asset = tmp_path / "texture"
    asset.write_bytes(b"control")
    item = {"file": asset.name, "sha256": detail.grass.digest(asset)}
    path = tmp_path / "ticket.json"

    def save(name):
        path.write_text(json.dumps({"textures": {name: item}}), encoding="utf8")
        return hashlib.sha256(path.read_bytes()).hexdigest()

    digest = save("T_own")
    assert detail._approve(path, digest) == {
        detail._texture("T_own"): (asset, item["sha256"])
    }
    asset.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Unregistered"):
        detail._approve(path, digest)
    with pytest.raises(ValueError, match="Unknown texture"):
        detail._approve(path, save("../other"))
    with pytest.raises(ValueError, match="Incorrect ticket"):
        detail._approve(path, digest)


def test_fresh_requires_isolated_unused_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(detail.grass, "WORK", tmp_path)
    monkeypatch.setattr(detail, "ROOT", tmp_path / "tests")
    assert detail._fresh("new") == detail.ROOT / "new"
    for bad in ("new", "../old", "mods/live"):
        with pytest.raises(ValueError):
            detail._fresh(bad)
