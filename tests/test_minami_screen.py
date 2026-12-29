"""Offline replay tests using only synthetic geometry and the pinned proof."""

import json
import zlib
from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from integrations import minami_screen as screen


def encoded(data):
    return b64encode(zlib.compress(data)).decode("ascii")


def archive(positions, triangles):
    packed = np.zeros((len(positions), 8), "<f4")
    packed[:, :3] = positions
    raw = packed.tobytes() + triangles.astype("<u4").tobytes()
    spec = {
        "name": "ground",
        "kind": "ground",
        "file": "ground.bin",
        "vertices": len(positions),
        "indices": triangles.size,
        "sha256": sha256(raw).hexdigest(),
    }
    return {
        "project": "synthetic",
        "axes": "ENU",
        "surface": "visual",
        "origin": [100, 200, 300],
        "frame": "local",
        "meshes": [spec],
    }, raw


@pytest.fixture
def scene(monkeypatch):
    """Full public call on a two-face sheet with one required replay eye."""
    folder = Path("synthetic-enu")
    v = np.array([[8, -12, 0], [32, -12, 0], [32, 12, 0], [8, 12, 0]], float)
    ix = np.array([[0, 1, 2], [2, 3, 0]])
    index, ground = archive(v, ix)
    faces = screen._oriented(v[ix])
    path = np.array([[i, i - 1.0, 0.2, 18.675] for i in range(3)])
    eyes = np.array([[80.0 + i, 0.2, 20.0] for i in range(93)])
    eyes[90] = [0, 0.2, 20]
    guards = np.array([[40.0, 0.2 + i / 100, -21.0, -19.0, 0.8] for i in range(16)])
    target = np.array([500.0, 0.2, -480.0])
    partitions = [[[[0, 1, [1, 0]]], [[90, [1, 0]]]] for _ in guards]
    record = {
        "scheme": screen.SCHEME,
        "inputs": screen._pins(index, path, eyes, guards, target),
        "path_points": len(path),
        "segments": 32,
        "replay": 16,
        "patches": 32,
        "faces": 64,
        "unique_faces": 2,
        "geometry_sha256": sha256(faces).hexdigest(),
        "keys": b64encode(screen._keys(faces)).decode("ascii"),
        "partitions": encoded(json.dumps(partitions).encode()),
        "membership": encoded(bytes([0b11000000]) * 32),
        "min_separation_m": 16,
        "min_boundary_m": 2,
    }
    raw = json.dumps(record).encode()
    files = {
        folder / "index.json": json.dumps(index).encode(),
        folder / "ground.bin": ground,
        screen._RECORD: raw,
    }
    original = Path.read_bytes
    monkeypatch.setattr(
        Path, "read_bytes", lambda p: files[p] if p in files else original(p)
    )
    monkeypatch.setattr(screen, "RECORD_SHA256", sha256(raw).hexdigest())
    args = [folder, index, path, eyes, guards, target]
    return args, files, v, ix, record, partitions


def test_registered_record():
    raw = screen._RECORD.read_bytes().replace(b"\r\n", b"\n")
    assert sha256(raw).hexdigest() == screen.RECORD_SHA256
    r = json.loads(raw)
    assert r["segments"] == 12406 and r["replay"] == 16 and r["patches"] == 773
    assert r["unique_faces"] == 4937 and r["faces"] == 139290
    assert len(b64decode(r["keys"])) == 8 * r["unique_faces"]
    assert len(json.loads(zlib.decompress(b64decode(r["partitions"])))) == 16


def test_replay_and_reindexed_dry_ground(scene):
    args, files, v, ix, *_ = scene
    reference = screen.verify_screen(*args)
    assert reference["segments"] == 32 and reference["replay"] == 16
    assert reference["min_boundary_m"] >= 2
    # Insert unrelated land, permute vertex indices, reorder and cycle faces.
    changed = np.vstack([v[::-1], v[:3] + [0, 60, 2]])
    tri = np.vstack(([4, 5, 6], np.roll(3 - ix[::-1], 1, axis=1)))
    args[1], files[args[0] / "ground.bin"] = archive(changed, tri)
    files[args[0] / "index.json"] = json.dumps(args[1]).encode()
    result = screen.verify_screen(*args)
    assert result["ground_sha256"] != reference["ground_sha256"]
    for key in ("geometry_sha256", "min_separation_m", "min_boundary_m", "patches"):
        assert result[key] == reference[key]


@pytest.mark.parametrize(
    "damage", ["reversed", "missing", "duplicate", "moved", "nonfinite"]
)
def test_changed_ground_despite_fresh_archive_hash(scene, damage):
    args, files, v, ix, *_ = scene
    if damage == "reversed":
        ix[0] = ix[0, ::-1].copy()
    if damage == "missing":
        ix = ix[1:]
    if damage == "duplicate":
        ix = np.vstack((ix, ix[0]))
    if damage == "moved":
        v[0, 2] = 1e-6
    if damage == "nonfinite":
        v[0, 2] = np.nan
    args[1], files[args[0] / "ground.bin"] = archive(v, ix)
    files[args[0] / "index.json"] = json.dumps(args[1]).encode()
    with pytest.raises(ValueError, match="ground face|Invalid preview mesh"):
        screen.verify_screen(*args)


def test_short_key_is_not_sufficient(scene):
    _, _, v, ix, record, _ = scene
    v[0, 2] += 0.001
    record["keys"] = b64encode(screen._keys(screen._oriented(v[ix]))).decode("ascii")
    with pytest.raises(ValueError, match="changed ground"):
        screen._match(v, ix, np.zeros(2), record)


@pytest.mark.parametrize(
    "which", ["index", "mesh", "record", "frame", "origin", "surface"]
)
def test_registration(scene, which):
    args, files, *_ = scene
    path = args[0] / "index.json"
    if which == "index":
        files[path] = b"{}"
    if which == "mesh":
        files[args[0] / "ground.bin"] += b"x"
    if which == "record":
        files[screen._RECORD] += b" "
    if which in ("frame", "surface", "origin"):
        args[1][which] = [100, 201, 300] if which == "origin" else "other"
        files[path] = json.dumps(args[1]).encode()
    with pytest.raises(ValueError):
        screen.verify_screen(*args)


@pytest.mark.parametrize(
    "which",
    [
        "station",
        "guide",
        "shape",
        "eyes",
        "inactive",
        "nan",
        "radius",
        "height",
        "order",
        "aim",
    ],
)
def test_all_inputs_pinned(scene, which):
    args = scene[0]
    _, _, path, eyes, guards, target = args
    if which == "station":
        path[2, 0] = path[1, 0]
    if which == "guide":
        path[-1, -1] += 0.001
    if which == "shape":
        args[2] = path[:, 1:]
    if which == "eyes":
        args[3] = eyes[:-1]
    if which == "inactive":
        eyes[0, 0] += 0.001
    if which == "nan":
        eyes[90, 0] = np.nan
    if which == "radius":
        guards[-1, -1] += 1e-7
    if which == "height":
        guards[0, 2] = guards[0, 3]
    if which == "order":
        args[4] = guards[::-1]
    if which == "aim":
        target[0] += 0.001
    with pytest.raises(ValueError):
        screen.verify_screen(*args)


@pytest.mark.parametrize(
    "sweeps,cameras",
    [
        ([[0, 0, [1, 0]]], [[90, [1, 0]]]),
        ([[0, 1, [1, 0]], [1, 1, [1, 0]]], [[90, [1, 0]]]),
        ([[-1, 1, [1, 0]]], [[90, [1, 0]]]),
        ([[0, 2, [1, 0]]], [[90, [1, 0]]]),
        ([[0, 1, [1, 0]]], []),
        ([[0, 1, [1, 0]]], [[89, [1, 0]]]),
        ([[0, 1, [1, 0]]], [[90, [1, 0]], [90, [1, 0]]]),
        ([[0, 1, [2, 1]]], [[90, [1, 0]]]),
        ([[0, 1, [True, 0]]], [[90, [1, 0]]]),
        ([[0, 1, [0, [1, 0]]]], [[90, [1, 0]]]),
        ([[0, 1, [3, [1, 0], [1, 0]]]], [[90, [1, 0]]]),
    ],
)
def test_invalid_coverage_and_signed_count(scene, sweeps, cameras):
    args, _, _, _, record, partitions = scene
    partitions[0] = [sweeps, cameras]
    record["partitions"] = encoded(json.dumps(partitions).encode())
    with pytest.raises(ValueError):
        screen._verify(*args, record)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_shared_split_is_closed(axis):
    original = screen._box([-3.0, 1.0, 8.0], [4.0, 3.0, 10.0])
    (a, _), (b, _) = screen._parts(original, [axis, [1, 0], [2, 1]])
    np.testing.assert_array_equal(a.min(0), original.min(0))
    np.testing.assert_array_equal(b.max(0), original.max(0))
    assert a[:, axis].max() == b[:, axis].min()


@pytest.mark.parametrize(
    "case",
    ["hole", "hairline", "graze", "duplicate", "flipped", "near", "back", "cancel"],
)
def test_signed_barrier_rejections(scene, case):
    _, _, v, ix, *_ = scene
    p = v[ix]
    eye = screen._box([-1, -0.8, 19], [1, 1.2, 21])
    tree = screen._box([39, -0.8, -21], [41, 1.2, -19])
    assert screen._screen(p, eye, tree, (1, 0))[0] >= 19
    expected = (1, 0)
    if case == "hole":
        p = p[1:]
    if case == "hairline":
        p[0, 2, 2] += 1e-10
    if case == "graze":
        eye[:, 1] -= 0.2
        tree[:, 1] -= 0.2
    if case == "duplicate":
        p = np.vstack([p, p[:1]])
    if case == "flipped":
        p[0] = p[0, ::-1].copy()
    if case == "near":
        eye[:, 0] += 18
        eye[:, 2] -= 18.95
    if case in ("back", "cancel"):
        # A plane rising more steeply toward the eye crosses from behind.
        other = p.copy()
        other[:, :, 2] = 2 * (20 - p[:, :, 0]) - 4
        if case == "back":
            p, expected = other, (0, 1)
        else:
            p, expected = np.vstack([p, other]), (1, 1)
    with pytest.raises(ValueError):
        screen._screen(p, eye, tree, expected)


def test_large_numerical_residual_is_not_a_witness(scene, monkeypatch):
    args, *_ = scene
    solve = np.linalg.solve
    monkeypatch.setattr(np.linalg, "solve", lambda m, y: solve(m, y) + 1e-6)
    with pytest.raises(ValueError, match="invalid crossing"):
        screen.verify_screen(*args)


def test_diagonal_guard_and_expanded_replay():
    eye = np.zeros((1, 3))
    forward, side = np.array([[1.0, 1.0, 0.0], [-1.0, 1.0, 0.0]]) / np.sqrt(2)
    target = 10000 * forward
    centre = 100 * forward + 15.2 * side
    tree = screen._box(centre - [2.5, 2.5, 0.1], centre + [2.5, 2.5, 0.1])
    assert screen._risk(eye, np.sqrt(2) * 2.6, tree, target).tolist() == [True]
    assert screen._risk(eye, 2.5, tree, target).tolist() == [False]
    t = screen._box([99.99, 8.90, -0.01], [100.01, 8.92, 0.01])
    assert not screen._risk(eye, 0.0, t, np.array([1000.0, 0, 0])).any()
    assert screen._risk(eye, np.sqrt(3) * 0.1, t, np.array([1000.0, 0, 0])).all()
    with pytest.raises(ValueError, match="inseparable"):
        screen._risk(eye, 0.1, t, np.zeros(3))
