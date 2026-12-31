"""Portable synthetic regression checks. No Skyline inputs or GPU needed."""

import hashlib

import numpy as np
import pytest

from integrations import sector_f as f
from integrations import sector_f_capture as capture
from integrations import sector_f_shelf as shelf
from integrations import sector_f_trace as trace


def test_bins_partition_and_preserve_short_last_interval():
    assert len(f.stations()) == 92
    t = np.array([11299.9, 11300, 11350, 13550, f.END, f.END + 0.0001])
    left = np.array([1, 0, 0, 1, 0, 0], bool)
    assert sum(f.bin_mask(t, left, *k) for k in f.stations()).tolist() == [
        0,
        1,
        1,
        1,
        1,
        0,
    ]
    assert f.bin_mask(t, left, 11300, "R").tolist() == [0, 1, 0, 0, 0, 0]
    assert f.bin_mask(t, left, 11300, "R", end=11350).sum() == 2
    assert not f.bin_mask(t, left, 13550, "L")[4]


def test_bins_require_independent_review():
    r = {
        "m": 11300,
        "side": "L",
        "kind": "thin",
        "priority": 2,
        "note": "Sparse face",
        "action": "Survey",
    }
    keys = [(11300, "L"), (11300, "R")]
    with pytest.raises(ValueError, match="Incomplete"):
        f.validate_review([r], keys)
    with pytest.raises(ValueError, match="Invalid"):
        f.validate_review([r, r], keys)
    assert len(f.validate_review([r, {**r, "side": "R"}], keys)) == 2


def test_reject_mismatched_camera_or_image(tmp_path):
    shot = {
        "guide": 11555.72,
        "w": 982,
        "h": 552,
        "sha256": hashlib.sha256(b"sample").hexdigest(),
    }
    row = dict(
        **trace.camera_spec(11300, "L", 982)["camera"],
        side="L",
        file="11300-L.jpg",
        views=[shot, shot],
    )
    for label in f.VIEWS:
        (tmp_path / label).mkdir()
        (tmp_path / label / row["file"]).write_bytes(b"sample")
    f.verify_frame(row, tmp_path)
    for bad in (
        {"file": "../11300-L.jpg"},
        {"yaw": 31},
        {"fov": 81},
        {"views": [shot, {**shot, "guide": 11555.8}]},
        {"views": [shot, {**shot, "sha256": "0" * 64}]},
    ):
        with pytest.raises(ValueError):
            f.verify_frame({**row, **bad}, tmp_path)


def evidence(name="meadow"):
    xy = shelf.footprint(shelf.WINDOWS[name])
    n = len(xy)
    obs = np.ones((n, 4), "u1")
    if name == "meadow":
        obs[:, 1:] = 0
    return [
        xy,
        np.tile([42, 70, 36], (n, 1)),
        np.full(n, 4),
        obs,
        np.zeros(n, bool),
        np.full(n, 101.0),
    ]


@pytest.mark.parametrize("name", ["stand", "meadow"])
def test_whole_support_and_dilated_edge(name):
    xy, rgb, scl, obs, block, road = evidence(name)
    dist = shelf.radius(xy, shelf.WINDOWS[name])
    assert dist.max() > 1
    assert shelf.validate(name, xy, rgb, scl, obs, block, road)["ground"] == len(xy)
    block[dist.argmax()] = True
    with pytest.raises(ValueError, match="hold"):
        shelf.validate(name, xy, rgb, scl, obs, block, road)


@pytest.mark.parametrize(
    "key,value",
    [
        (0, [0, 0]),
        (1, [140, 60, 60]),
        (2, 6),
        (3, [0, 1, 0, 0]),
        (5, 71.9),
        (5, np.nan),
    ],
)
def test_reject_registration_cloud_road_or_bad_returns(key, value):
    args = evidence()
    args[key][0] = value
    with pytest.raises(ValueError):
        shelf.validate("meadow", *args)


def test_habitat_cannot_be_swapped():
    for name in ["meadow", "stand"]:
        args = evidence(name)
        args[3][:, 1:] = int(name == "meadow")
        with pytest.raises(ValueError, match="evidence"):
            shelf.validate(name, *args)


def evaluate(xy, dist=380, chart=0.2, cover=255, source=None):
    n = len(xy)
    pt = np.column_stack([xy, np.full(n, -43.0)])
    base = np.full((n, 3), 0.32) if source is None else source
    return shelf.shade(
        base,
        pt,
        np.tile([0, 0, 1], (n, 1)),
        np.broadcast_to(dist, (n,)),
        np.column_stack([np.broadcast_to(chart, (n,)), np.zeros(n)]),
        np.full((8, 8, 2), cover, "u1"),
    )


@pytest.mark.parametrize("window", [shelf.STAND, shelf.MEADOW])
def test_local_and_regional_uv_chart_continuity(window):
    # The original experimental regional-only gate exposed a triangular seam.
    xy = np.tile(window[:2], (2, 1))
    colour = evaluate(xy, chart=[0.49999, 0.50001], cover=0)
    np.testing.assert_array_equal(colour[0], colour[1])
    assert abs(colour[0] - 0.32).max() > 0.02


def test_falloff_and_existing_exclusions():
    ref = np.full((6, 3), 0.32)
    xy = np.array([[3800, -8030]] * 4 + [[2110, -8030], [3800, -6810]])
    rgb = evaluate(
        xy,
        [72.0, 1390.0, 390.0, 390.0, 390.0, 390.0],
        chart=[0.1, 0.1, 0.5, 0.6, 0.1, 0.1],
    )
    np.testing.assert_array_equal(rgb, ref)
    np.testing.assert_array_equal(evaluate(xy, cover=0), ref)
    assert np.any(evaluate(xy) != ref)
    t = evaluate(xy, [72, 73, 76, 1385, 1300, 1100])
    assert abs(t[1] - 0.32).max() < 0.001 and abs(t[3] - 0.32).max() < 0.001


def test_shader_scope_and_window_pins():
    source = shelf.SHADER.read_text(encoding="utf8")
    assert "export const shelfShader" in source
    assert "textureLod(maskAshi,t,0.).ba" in source
    assert (
        "discard" not in source and "uniform " not in source and "sampler" not in source
    )
    assert hashlib.sha256(source.encode()).hexdigest() == capture.SHADER


def test_foliage_camera_check_rejects_missing_or_changed_passes():
    rows = [
        {"i": 15, "j": i, "t": 5000, "plants": [10, 121], "calls": 32} for i in range(3)
    ]
    assert capture.stats(rows, 15) == (5000, [10, 121], 32)
    with pytest.raises(ValueError):
        capture.stats(rows[:2], 15)
    rows[1]["calls"] = 33
    with pytest.raises(ValueError):
        capture.stats(rows, 15)
