"""Synthetic packet checks, independent of any private Skyline sources."""

import hashlib
import zlib

import pytest

from scripts import sky_lab as lab


def shrub_cell(directory, packed):
    src = bytearray(3 * 36)
    src[30::36] = bytes([24, 26, 25])
    body = zlib.compress(src) if packed else src
    name = hashlib.sha256(body).hexdigest() + ".bin"
    (directory / name).write_bytes(body)
    return {"file": name, "n": 3, "compressed": packed}


@pytest.mark.parametrize("compressed", [True, False])
def test_only_hedges_can_keep_the_original_shape(tmp_path, monkeypatch, compressed):
    monkeypatch.setattr(lab.gv, "SITE", tmp_path)
    cell = shrub_cell(tmp_path, compressed)
    meta = {"proposal": {"cells": [cell]}, "habitat": {"cells": []}}
    name = cell["file"]
    lab.validate_holds(meta, {name: [0, 2]}, 2)
    for bad in [[0, 0], [2, 0], [0, -1], [2, 4], [0, True], [1], [2.0], []]:
        with pytest.raises(ValueError):
            lab.validate_holds(meta, {name: bad}, len(bad))
    with pytest.raises(ValueError, match="Missing"):
        lab.validate_holds(meta, {name: [0]}, 2)
    with pytest.raises(ValueError, match="Wrong"):
        lab.validate_holds(meta, {"not_a_packet": [0]}, 1)
    (tmp_path / name).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="Changed"):
        lab.validate_holds(meta, {name: [0]}, 1)


def test_wrong_registration_cannot_replace_an_existing_viewer(tmp_path, monkeypatch):
    monkeypatch.setattr(lab.gv, "SITE", tmp_path)
    monkeypatch.setattr(lab.gv, "PRIVATE", tmp_path)
    monkeypatch.setattr(lab, "LAB", tmp_path)
    dest = tmp_path / "lab-edge.json"
    dest.write_bytes(b"original")
    source = tmp_path / "bamboo" / "edge-screen"
    source.mkdir(parents=True)
    (source / "holds.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Changed"):
        lab.bamboo({}, "edge")
    assert dest.read_bytes() == b"original"


def test_verge_rejects_wrong_station_frame(tmp_path, monkeypatch):
    doc = lab.gv.encode({"frame": "elsewhere"})
    monkeypatch.setattr(lab, "VERGE", hashlib.sha256(doc).hexdigest())
    (tmp_path / "verge.json").write_bytes(doc)
    with pytest.raises(ValueError, match="frame"):
        lab.verge({"frame": "here"}, tmp_path)


def test_sky_bake_is_independently_registered(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(lab.gv, "SITE", tmp_path)
    monkeypatch.setattr(lab.gv, "PRIVATE", tmp_path)
    bad = tmp_path / "cloud.json"
    bad.write_text("{}")
    with pytest.raises(ValueError, match="Changed"):
        lab.clouds(tmp_path)
    raw = bytes(4194304)
    data = zlib.compress(raw)
    doc = {
        "version": 1,
        "size": [2048, 512],
        "format": "RGBA8",
        "sun": ["original", "overhead", "low"],
        "rawSha256": hashlib.sha256(raw).hexdigest(),
        "packet": {
            "compressed": True,
            "file": hashlib.sha256(data).hexdigest() + ".bin",
            "size": len(raw),
            "bytes": len(data),
        },
    }
    (tmp_path / doc["packet"]["file"]).write_bytes(data)

    def register():
        bad.write_text(json.dumps(doc))
        monkeypatch.setattr(lab, "CLOUD", lab.sha(bad))

    register()
    output = lab.clouds(tmp_path)
    doc["rawSha256"] = "0" * 64
    register()
    with pytest.raises(ValueError, match="Wrong"):
        lab.clouds(tmp_path)
    doc["sun"].reverse()
    register()
    with pytest.raises(ValueError, match="projection"):
        lab.clouds(tmp_path)
    assert lab.sha(tmp_path / "lab-cloud.json") == output


def test_horizon_cannot_substitute_a_different_terrain_packet(monkeypatch, tmp_path):
    import json

    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setattr(lab.gv, "SITE", site)
    monkeypatch.setattr(lab.gv, "PRIVATE", tmp_path)
    meta = {
        "id": "a",
        "frame": "b",
        "mesh": "c",
        "drive": {"file": "d"},
        "terrain": [{"id": "sky", "file": "s"}, {"id": "0_1", "file": "t"}],
    }
    doc = {
        "index": lab.CONTROL,
        "id": "a",
        "frame": "b",
        "mesh": "c",
        "sky": "s",
        "drive": "d",
        "adjacent": [[] for _ in range(282)],
        "near_end": 1220,
        "tiles": [{"id": "0_1", "source": "t"}],
    }
    source = tmp_path / "in"
    source.mkdir()
    f = source / "lab-horizon.json"
    f.write_text(json.dumps(doc))
    monkeypatch.setattr(lab, "HORIZON", lab.sha(f))
    assert lab.horizon(meta, source) == lab.sha(f)
    meta["terrain"][1]["file"] = "new"
    with pytest.raises(ValueError, match="Wrong original"):
        lab.horizon(meta, source)
    assert (site / f.name).read_bytes() == f.read_bytes()
