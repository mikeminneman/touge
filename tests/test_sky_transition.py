"""Screen comparison controls using synthetic data only."""

import json
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from integrations import sky_transition as ctrl
from integrations import sky_transition_motion as motion


def report():
    return [
        {
            "mode": mode,
            "side": side,
            "m": spot.timed_m + offset,
            "t": 17,
            "lod": [[1, 2, 3], [4, 5, 6]],
            "branches": 0 if mode == "base" else 5,
        }
        for spot in ctrl.SPOTS
        for mode in ctrl.MODES
        for side, offset in zip(ctrl.SIDES, (-0.002, 0.002), strict=True)
    ]


def test_capture_keys_keep_every_signed_pair_and_require_two_different_modes():
    rows = ctrl.validate(report())
    assert len(rows) == 24
    assert rows[329, "base", "left"]["m"] == pytest.approx(329.8660837)
    assert rows[11944, "trim", "right"]["m"] == pytest.approx(11944.3094351)
    for change in [
        {"side": "right"},
        {"m": 329.862},
        {"mode": "old"},
        {"branches": 1},
        {"lod": [[0, 2, 3], [4, 5, 6]]},
        {"lod": [[1], []]},
        {"t": 0},
    ]:
        data = report()
        data[0].update(change)
        with pytest.raises(ValueError):
            ctrl.validate(data)
    with pytest.raises(ValueError):
        ctrl.validate(report()[:-1])


def test_half_open_boxes_count_each_pixel_once_and_do_not_wrap_negative_offsets():
    old = np.zeros((40, 40, 3), np.uint8)
    new = old.copy()
    old[0, 0, 0] = 255
    new[0, 1, 1] = 16
    new[0, 2, 2] = 15
    new[3, 2, 0] = 40
    new[-1, -1, 1] = 100
    result = ctrl.changes(old, new, (0, 0, 3, 3))
    assert result["tree"]["pixels"] == 9
    assert result["tree"]["rgb8"] == 3
    assert result["tree"]["rgb16"] == 2
    assert result["tree"]["rgb32"] == 1
    assert result["tree"]["luma16"] == 1
    assert result["rim"]["rgb16"] == 1
    assert result["outside"]["rgb16"] == 2
    assert ctrl.changes(new, old, (0, 0, 3, 3)) == result
    with pytest.raises(ValueError):
        ctrl.changes(old, new, (-1, 0, 3, 3))
    with pytest.raises(ValueError):
        ctrl.changes(old, new[1:], (0, 0, 3, 3))
    with pytest.raises(ValueError):
        ctrl.changes(old, new, (0, 0, 40, 40))


def test_registration_rejects_filename_and_payload_drift(tmp_path):
    files = {"report.json": json.dumps(report()).encode()}
    for n, mode, side in ctrl.validate(report()):
        name = f"{n}-{mode}-{side}.png"
        files[name] = name.encode()
    for name, content in files.items():
        (tmp_path / name).write_bytes(content)
    digest = ctrl.signature(files)
    assert ctrl.load(tmp_path, digest) == files
    (tmp_path / "329-base-right.png").write_bytes(files["329-base-left.png"])
    with pytest.raises(ValueError, match="Changed switch capture"):
        ctrl.load(tmp_path, digest)
    assert ctrl.signature({"a": b"ab"}) != ctrl.signature({"aa": b"b"})
    for bad in ["..", "../a", "x/y", "C:", "/"]:
        with pytest.raises(ValueError):
            ctrl.label(bad)


def test_empty_frames_transparency_and_resampling_fail():
    for dims, rgba in [
        ((982, 552), (10, 20, 30, 0)),
        ((982, 552), (50, 50, 50, 255)),
        ((982, 552), (31, 103, 240, 255)),
        ((982, 554), (0, 0, 0, 255)),
    ]:
        buf = BytesIO()
        Image.new("RGBA", dims, rgba).save(buf, format="PNG")
        with pytest.raises(ValueError):
            ctrl.decode(buf.getvalue())


def test_switches_use_3d_root_distance_and_strict_near_limit():
    basis = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0.8]
    frame = {"w": 982, "h": 552, "projection": basis}
    points = np.array([[64.99, 0, 0], [60, 0, 25], [172, 0, 0], [-10, 0, 0]])
    active, distance = motion.active(frame, points, np.ones(4), np.full(4, 200))
    assert active.tolist() == [True, True, True, False]
    assert motion.lod(distance).tolist() == [0, 1, 2, 0]
    with pytest.raises(ValueError, match="camera"):
        motion.active({**frame, "h": 554}, points, np.ones(4), np.full(4, 200))


def test_one_camera_swap_excludes_arrivals_departures_and_manual_exceptions():
    now = np.array([True, True, False, True, True])
    before = np.array([True, False, True, True, True])
    hold = np.array([False, False, False, True, False])
    current = np.array([0, 0, 1, 1, 2])
    previous = np.array([1, 1, 2, 2, 2])
    prior, changed = motion.pair(now, before, current, previous, hold)
    assert prior.tolist() == [1, 0, 1, 1, 2]
    assert changed.tolist() == [True, False, False, False, False]
    assert current.tolist() == [0, 0, 1, 1, 2]


def test_owner_change_accounting_excludes_motion_without_a_switch():
    raw = np.zeros((2, 21))
    raw[0, :7] = [14, 17, 9, 4, 1, 0, 4]
    report = motion.summarize(raw)
    assert report["65"]["owner_change"] == 9
    assert report["65"]["tree_lost"] == 1
    assert report["172"]["peak"] == 0
    raw[0, 2] = 8
    with pytest.raises(ValueError, match="accounting"):
        motion.summarize(raw)
