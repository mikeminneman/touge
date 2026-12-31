"""Prove the fade-only extension preserves parent registration and ownership."""

import json
import struct
import zlib
from hashlib import sha256

import numpy as np
import pytest

from integrations import sky_return as build
from integrations import sky_return_publish as pub
from integrations import sky_return_rank as rank


def test_rank_ignores_hidden_rows_and_preserves_stable_ties():
    assert rank.order(np.array([0, 8, 1, 8, 0, 4], dtype="u1")).tolist() == [1, 3, 5, 2]
    for bad in ([1, -1], [1, np.inf], [np.nan, 1], [[1, 2]]):
        with pytest.raises(ValueError):
            rank.order(np.array(bad))


def sample():
    x, y = [43877.5, -86365.5] - build.data.ORIGIN[:2]
    z = 40.0
    p = bytearray(36)
    struct.pack_into("<fff", p, 0, x, y, z)
    struct.pack_into("<eeBB", p, 26, 3.0, 9.0, 12, 54)
    name = "hill-43877-86366"
    row = [
        name,
        "",
        x,
        z + build.data.ORIGIN[2],
        -y,
        0,
        0,
        0,
        1,
        1,
        1,
        1,
        3.0,
        9.0,
        "tree",
        "",
    ]
    return name, p, row


@pytest.mark.parametrize(
    ("offset", "fmt", "value"),
    [
        (0, "f", np.nan),
        (8, "f", 40.1),
        (26, "e", 3.5),
        (28, "e", 10.0),
        (30, "B", 2),
        (31, "B", 2),
    ],
)
def test_changed_location_prop_dimensions_and_fade(offset, fmt, value):
    name, p, row = sample()
    assert build.identify(p, {name: row}) == [(name, 0)]
    struct.pack_into("<" + fmt, p, offset, value)
    with pytest.raises(ValueError):
        build.identify(p, {name: row})
    with pytest.raises(ValueError):
        build.identify(p[1:], {name: row})


def source(tmp_path):
    _, p, _ = sample()
    raw = bytes(p) + bytes(p[:32]) + b"seed"
    buf = zlib.compress(raw)
    file = sha256(buf).hexdigest() + ".bin"
    (tmp_path / file).write_bytes(buf)
    cell = {
        "n": 2,
        "xy": [0, 1],
        "file": file,
        "trees": True,
        "size": 72,
        "bytes": len(buf),
        "compressed": True,
    }
    meta = {
        "id": "viewer",
        "mesh": "mesh",
        "frame": "frame",
        "proposal": {"ranges": [None] * 13 + [[800, 1100]], "cells": [cell]},
    }
    info = {
        "control": "viewer",
        "mesh": "mesh",
        "frame": "frame",
        "cells": [{"file": file, "xy": [0, 1], "n": 2, "rows": [0, 1]}],
        "count": 2,
    }
    return meta, info, raw


def test_independent_reconstruction_checks_exact_seed_and_order(tmp_path):
    meta, info, raw = source(tmp_path)
    pub.verify_rows(meta, info, raw, tmp_path)
    with pytest.raises(ValueError):
        pub.verify_rows(meta, info, raw[:36] * 2, tmp_path)
    with pytest.raises(ValueError):
        pub.verify_rows(meta, info, raw[36:] + raw[:36], tmp_path)
    with pytest.raises(ValueError):
        pub.verify_rows(meta, {**info, "frame": "other"}, raw, tmp_path)
    with pytest.raises(ValueError):
        pub.verify_rows(meta, {**info, "cells": info["cells"] * 2}, raw, tmp_path)


@pytest.mark.parametrize("bad", [[0, 0], [0, 2], [-1, 1], [1, 0], []])
def test_duplicate_empty_or_invalid_source_indices(tmp_path, bad):
    meta, info, raw = source(tmp_path)
    info["cells"][0]["rows"] = bad
    with pytest.raises(ValueError):
        pub.verify_rows(meta, info, raw, tmp_path)


@pytest.mark.parametrize("conflict", [0, 1])
def test_readonly_preflight_finds_changes_without_creating_files(tmp_path, conflict):
    files = [(tmp_path / "data.bin", b"a"), (tmp_path / "index.json", b"b")]
    pub.check_targets(tmp_path, files)
    assert not list(tmp_path.iterdir())
    path, expected = files[conflict]
    path.write_bytes(expected)
    pub.check_targets(tmp_path, files)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Existing preview differs"):
        pub.check_targets(tmp_path, files)
    assert path.read_bytes() == b"changed"
    assert not files[1 - conflict][0].exists()


def test_existing_preview_cannot_be_overwritten(tmp_path):
    target = tmp_path / "private"
    target.mkdir()
    files = [(target / "data.bin", b"a"), (target / "index.json", b"b")]
    files[-1][0].write_bytes(b"old")
    with pytest.raises(ValueError):
        pub.write_checked(target, files)
    with pytest.raises(ValueError):
        pub.write_checked(target, [(tmp_path / "elsewhere", b"new")])
    assert files[-1][0].read_bytes() == b"old" and not files[0][0].exists()
    assert not (tmp_path / "elsewhere").exists()
    pub.write_checked(target, files[:1])
    pub.write_checked(target, files[:1])
    assert files[0][0].read_bytes() == b"a"


def test_verify_real_source_rows_when_private_snapshot_is_present():
    if (
        not (build.OUT / "return.json").exists()
        or not (pub.TARGET / "index.json").exists()
    ):
        pytest.skip("Optional local study unavailable")
    files = pub.sidecars()
    assert len(files) == 2
    assert json.loads(files[-1][1])["count"] == 192
    assert len(files[0][1]) == 5026
