"""Portable road artwork, with no Skyline or local survey files."""

import zlib

import numpy as np
import pytest

from touge import art_strip
from touge import ground_art as ga
from touge import ground_profile as gp


def route():
    x = np.arange(0, 10.5, 0.5)
    z = np.zeros(len(x))
    origin = np.array([514.0, -218.0, 71.0])
    xy = np.column_stack([x, z])
    widths = np.tile([2.5, 3.75], (len(x), 1))
    road = {
        "s": x + 530,
        "xy": xy + origin[:2],
        "arc": x,
        "z": z + origin[2],
        "bank": z + 0.02,
        "crown": z,
        "edges": widths,
    }
    mid = np.column_stack([xy, z])
    mesh = {
        "station": x,
        "origin": origin,
        "centerline": mid,
        "vertices": np.stack([mid + [0, -2.5, -0.05], mid + [0, 3.75, 0.075]], axis=1),
    }
    grid = ga.Grid.along(road["xy"])
    data = ga.empty_field(grid.size)
    data["ok"] = True
    data["upper"] = 3
    data["middle"] = 5
    data["height"] = origin[2]
    return road, mesh, grid, data


def test_layout_metres_right_left_and_unknown():
    road, _mesh, grid, data = route()
    guide, layers = gp.profiles(road, grid, data)
    assert len(guide) == 11
    assert guide[1] == pytest.approx([531.0, 71.0, 2.5, 3.75, 70.95, 71.075])
    assert (layers[..., 2] == 14).all()
    assert layers[2, 1, 3, 3] > 0
    assert gp.pack(guide, layers).shape == (11, 102)
    data["ok"] = False
    _, empty = gp.profiles(road, grid, data)
    assert not empty.any()
    empty[0, 1, 3, 3] = 0.33
    with pytest.raises(ValueError, match="Unsupported"):
        gp.pack(guide, empty)
    empty[0, 1, 3] = [0, 0, gp.AMBIGUOUS, 0, 0, 0]
    assert gp.pack(guide, empty)[0, 6 + 8 * 6 + 3 * 6 + 2] == gp.AMBIGUOUS


def test_other_road_no_cloud_does_not_inherit_a_mask():
    _road, mesh, _, _ = route()
    guide, layers = gp.road_only(mesh, 530)
    packed = gp.pack(guide, layers)
    assert layers is None
    assert packed.shape == (21, 6)
    assert packed[2] == pytest.approx([531.0, 71.0, 2.5, 3.75, 70.95, 71.075])
    guide[-1, 0] = guide[-2, 0] + 1e-9
    with pytest.raises(ValueError, match="precision"):
        gp.pack(guide, None)
    guide[0, 2] = 0
    with pytest.raises(ValueError, match="station profile"):
        gp.pack(guide, None)


def test_strip_probe_identity_and_missing_support():
    road, mesh, grid, data = route()
    vertices = mesh["vertices"].copy()
    ground = (
        np.array([(x, y, 0.0) for x in range(-1, 12) for y in range(-17, 18)])
        + mesh["origin"]
    )
    out, audit = gp.probe(road, mesh, ground, grid, data)
    assert audit["state"] == "tested" and audit["nonzero"] > 0
    assert audit["vertices"] == 21 * 2 * 11
    assert not out[:, :, 0].any() and not out[..., 2:].any()
    np.testing.assert_array_equal(mesh["vertices"], vertices)
    out, report = gp.probe(road, mesh, ground + [30, 0, 0], grid, data)
    assert out is None and report["state"] == "held"
    with pytest.raises(ValueError, match="Insufficient"):
        gp.probe(road, mesh, ground[:3], grid, data)


def test_portable_strip_owns_the_same_edge_and_never_hides_a_flipped_deck():
    road, mesh, grid, data = route()
    mesh["vertices"] = mesh["vertices"].reshape(-1, 3)
    count = len(mesh["station"]) - 1
    rows = 2 * np.arange(count).reshape(-1, 1)
    mesh["faces"] = np.vstack([rows + [0, 2, 3], rows + [0, 3, 1]])
    points = (
        np.array([(x, y, 0.0) for x in range(-1, 12) for y in range(-17, 18)])
        + mesh["origin"]
    )
    snap = {}
    weights, _ = gp.probe(road, mesh, points, grid, data, capture=snap)
    saved = mesh["vertices"].copy()
    blob, proof = art_strip.pack(mesh, snap)
    assert proof["held"] == 0
    assert proof["deck_faces"] == count * 2
    decoded = zlib.decompress(blob)
    assert len(decoded) == proof["size"]
    view = np.frombuffer(decoded, offset=16 * (count + 1), dtype="<f4").reshape(
        count + 1, -1, 4
    )
    np.testing.assert_array_equal(
        view[:, 10:12, :3].reshape(-1, 3), saved.astype("<f4")
    )
    buf = view.view("u1").reshape(count + 1, -1, 16)
    assert not buf[:, 10:12, 12:].any()
    np.testing.assert_array_equal(buf[:, 9::-1, 12:14], weights[:, 0, 1:, :2])
    np.testing.assert_array_equal(buf[:, 12:, 12:14], weights[:, 1, 1:, :2])
    assert blob == art_strip.pack(mesh, snap)[0]
    mesh["faces"][1] = mesh["faces"][1, ::-1]
    with pytest.raises(ValueError, match="diagonal"):
        art_strip.pack(mesh, snap)
    mesh["faces"][1] = mesh["faces"][1, ::-1]
    snap["strip"][3, 0, 1, 1] += 2
    assert art_strip.pack(mesh, snap)[1]["held"] > 0
    snap["strip"][3, 0, 0, 0] += 0.001
    with pytest.raises(ValueError, match="contact"):
        art_strip.pack(mesh, snap)
    np.testing.assert_array_equal(mesh["vertices"], saved)
