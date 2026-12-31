"""Private preview replay with synthetic, public fixtures."""

import zlib
from hashlib import sha256

import pytest

from integrations import growth_parking_view as paving
from scripts import growth_preview as preview


def test_paint_uses_local_left_and_never_extends_endpoints():
    entry = {
        "anchor_xy": [2, 4],
        "forward_left": [[0, -1], [1, 0]],
        "strokes": [
            {"start_uv": [0, 0], "end_uv": [2, 0], "length_m": 2},
            {"start_uv": [5, 0], "end_uv": [6, 0], "length_m": 1},
        ],
    }
    assert paving.paint(entry) == [[2.035, 4, 2.035, 2], [2.035, -1, 2.035, -2]]
    entry["strokes"][0]["end_uv"] = [1, 1]
    with pytest.raises(ValueError, match="segment"):
        paving.paint(entry)


@pytest.mark.parametrize("compressed", [True, False])
def test_nested_packet_checks_name_hash_and_lengths(tmp_path, compressed):
    raw = b"local-only synthetic clump"
    data = zlib.compress(raw) if compressed else raw
    name = sha256(data).hexdigest() + ".bin"
    (tmp_path / name).write_bytes(data)
    row = {"file": name, "bytes": len(data), "size": len(raw), "compressed": compressed}
    assert list(preview.packets({"main": [[row], 0], "mips": {"root": row}})) == [
        row,
        row,
    ]
    assert preview.packet(tmp_path, row) == data
    for bad in [{"file": "../" + name}, {"size": 0}, {"bytes": 4}]:
        with pytest.raises(ValueError):
            preview.packet(tmp_path, row | bad)
    (tmp_path / name).write_bytes(data[::-1])
    with pytest.raises(ValueError, match="Changed"):
        preview.packet(tmp_path, row)


def test_reject_stale_preview_before_any_named_output_moves(tmp_path, monkeypatch):
    live = tmp_path / "live"
    live.mkdir()
    stage = tmp_path / "draft"
    stage.mkdir()
    monkeypatch.setattr(preview.view, "SITE", live)
    monkeypatch.setattr(preview, "PAGE", live / "frames.html")
    for name in ("index.json", "atlas.json", "frames.html"):
        (live / name).write_bytes(b"registered")
        (stage / name).write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="Changed"):
        preview.publish(stage)
    assert all(p.read_bytes() == b"registered" for p in live.iterdir())
