"""Synthetic controls only. No local archives or GPU required."""

import numpy as np
import pytest

from integrations import sky_distance as s
from integrations import sky_distance_review as review
from integrations import sky_distance_water as water


def sample(distances, rgb=(0.21, 0.23, 0.24), z=0.0):
    d = np.asarray(distances, dtype=float)
    n = len(d)
    pt = np.tile([3200.0, -4910.0, z], (n, 1))
    axis = np.tile([0.38, 0.0, np.sqrt(1.0 - 0.38**2)], (n, 1))
    return (
        np.full((n, 3), 0.26),
        np.tile(rgb, (n, 1)),
        pt,
        axis,
        d,
        np.full((n, 2), 0.22),
        np.zeros(3),
        np.full((3, 4, 2), 255, "u1"),
    )


def test_no_effect_on_near_or_air_off():
    args = sample([0, 230, 585, 1000, 2600, 12200])
    before = args[0]
    np.testing.assert_array_equal(before, s.trial(*args, air=False))
    out = s.trial(*args)
    np.testing.assert_array_equal(before[:3], out[:3])
    assert (np.abs(out[3:] - before[3:]).max(axis=1) > 0.01).all()
    assert out[-1].mean() > out[-2].mean()


def test_woodland_does_not_leak_across_mask_or_chart():
    args = sample([1880] * 6)
    pt, n, d, uv = args[2:6]
    pt[1, 0] = 1599.99
    pt[2, 1] = -1919.99
    pt[3, 2] = 449.0
    uv[4, 0] = 0.5
    n[5] = [0, 0, 1]
    full = s.trial(*args)
    bare = s.trial(*args, woodland=False)
    blank = s.trial(*args[:-1], np.zeros_like(args[-1]))
    np.testing.assert_array_equal(blank, bare)
    np.testing.assert_array_equal(full[1:], bare[1:])
    # Green, not blue, should become the dominant channel on this supported fold.
    assert full[0, 1] > full[0, 2] and bare[0, 1] < bare[0, 2]
    assert not s.support(args[-1], pt, uv, n, d, np.full(6, 0.43))[0].any()


def test_no_pop_at_range_thresholds():
    boundaries = np.array(
        [
            230.0,
            585.0,
            950.0,
            1420.0,
            1570.0,
            1990.0,
            2250.0,
            3000.0,
            4150.0,
            4270.0,
            4360.0,
            5000.0,
            5300.0,
            13800.0,
        ]
    )
    before = s.trial(*sample(boundaries - 0.01))
    after = s.trial(*sample(boundaries + 0.01))
    assert np.max(np.abs(before - after)) * 255 < 0.05


def test_summit_needs_both_light_source_and_altitude():
    ice = s.trial(*sample([25200], (0.77, 0.78, 0.77), 2600))
    rock = s.trial(*sample([25200], (0.27, 0.28, 0.27), 2600))
    low = s.trial(*sample([25200], (0.77, 0.78, 0.77), 0.0))
    assert (ice @ s.LUMA - rock @ s.LUMA)[0] > 0.18
    # The bright low ground still varies with atmospheric range. The snow
    # response is saturated on this high slope for both viewing distances.
    high2 = s.trial(*sample([18000], (0.77, 0.78, 0.77), 2600))
    low2 = s.trial(*sample([18000], (0.77, 0.78, 0.77), 0.0))
    np.testing.assert_allclose(ice, high2, atol=1e-10)
    assert np.max(np.abs(low - low2)) > 0.002
    assert rock[0, 2] > rock[0, 0]


def test_sun_response_uses_caller_light_axis():
    args = sample([2150, 25000])
    lights = [np.array([x, 0, 0.6]) for x in (-0.8, 0.8)]
    dark, lit = (s.trial(*args, light=axis) for axis in lights)
    assert (lit @ s.LUMA > dark @ s.LUMA).all()
    assert np.all(np.isfinite(lit))


def test_registration_guard_rejects_wrong_input(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="Deep Blue"):
        water.baseline({"textures": {"21": {"file": "old.dds"}}}, {})
    bad = tmp_path / "woods.json"
    bad.write_bytes(b'{"mesh":"wrong"}')
    monkeypatch.setattr(s.growth_view, "SITE", tmp_path)
    with pytest.raises(ValueError, match="east shore mask"):
        s.masks({"mesh": "control"})
    monkeypatch.setattr(s, "WOODS", s.sha(bad))
    with pytest.raises(ValueError, match="east shore registration"):
        s.masks({"mesh": "control"})


def test_separate_slots_and_range_are_enforced():
    frame = {
        "slot": np.array([38, 38, 38, 21, 2, 0]),
        "dist": np.array([232, 585, 586, 1000, 3333, 10000]),
    }
    pair = np.zeros((2, 6, 3), "u1")
    pair[1, 2, 0] = 3
    assert review.metrics(frame, pair)["changed"] == 1
    for j in [0, 1, 3, 4, 5]:
        pair[1, j, 0] = 1
        with pytest.raises(ValueError, match="outside"):
            review.metrics(frame, pair)
        pair[1, j, 0] = 0


def test_wrong_camera_or_companion_cannot_masquerade_as_pair():
    base = {"url": "?m=12&mode=after", "faces": 12, "roots": [42, 9], "m": 12}
    after = {**base, "url": base["url"] + "&distance=1&verge=1"}
    review.match(base, after)
    for change in [
        {"roots": [41, 9]},
        {"faces": 13},
        {"url": after["url"] + "&sun=low"},
        {"url": after["url"] + "&m=12"},
        {"url": base["url"] + "&distance=1"},
    ]:
        with pytest.raises(ValueError):
            review.match(base, {**after, **change})


def test_wind_is_stable_preserves_blue_and_varies_with_reflection():
    eye = np.array([3100.0, -6800.0, -40.0])
    pts = np.column_stack(
        [np.linspace(3350, 5860, 511), np.full(511, -5800.0), np.full(511, -185.0)]
    )
    d = np.linalg.norm(pts - eye, axis=1)
    base = np.broadcast_to([0.2, 0.26, 0.36], pts.shape)
    result = water.water(base, pts, eye, d)
    assert np.all(result[:, 2] > result[:, 1])
    assert abs(np.median((result - base) @ s.LUMA)) < 0.05
    assert 0.005 < np.std(result @ s.LUMA) < 0.1
    for step in (1, 5):
        out = water.water(base[::step], pts[::step], eye, d[::step])
        np.testing.assert_allclose(out, result[::step], atol=1e-10)
    shifted = eye + [0.56, 0.0, 0.0]
    out = water.water(base, pts, shifted, np.linalg.norm(pts - shifted, axis=1))
    assert np.abs(out - result).max() < 1 / 255
    other = water.water(base, pts, eye, d, axis=np.array([0.8, 0.6, 0.0]))
    assert np.max(abs(other - result)) > 0.03


def test_preview_raster_and_reflection_depth():
    # Synthetic straight east road, two vertical panels and one water placeholder.
    drive = np.zeros((17491, 6), "<f8")
    drive[:, 0] = drive[:, 1] = drive[:, 4] = np.arange(len(drive)) - 1
    parts = []
    blocks = []
    for x, slot in [(20, 38), (16, 21), (10, 12)]:
        a = np.zeros(4, dtype=s.camera.trace.view.VERTEX)
        a["xyz"] = [
            [x, 1.45 + y, z] for y, z in [(-28, -1), (28, -1), (28, 18), (-28, 18)]
        ]
        a["normal"] = [-127, 0, 0]
        a["uv"] = [[0, 0], [1, 0], [1, 1], [0, 1]]
        parts.append([slot, 4, 6])
        blocks.append(a.tobytes() + np.array([0, 1, 2, 2, 3, 0], "<u4").tobytes())
    args = (drive.tobytes(), parts, blocks, (0, 0, 0), 32)
    field = s.camera.draw(*args)
    ix = 9 * 32 + 15
    assert field["slot"][ix] == 12
    assert field["xyz"][ix, 0] == pytest.approx(10)
    assert np.allclose(field["norm"][ix], [-1, 0, 0])
    expected = [(field["xyz"][ix, 1] - 1.45 + 28) / 56, (field["xyz"][ix, 2] + 1) / 19]
    assert np.allclose(field["uv"][ix], expected)
    mirror = s.camera.draw(*args, mirror=0)
    # The nearer panel lies before the water crossing. Skip the water itself.
    assert mirror["slot"][10 * 32 + 15] == 38
    assert mirror["slot"][15 * 32 + 15] == 12
    assert mirror["slot"][ix] == 0
    assert not (mirror["slot"] == 21).any()


def test_composition_rejects_mixed_view_or_road_changes():
    px = np.zeros((4, 564, 1002, 3), "u1")
    px[1, 261, 23] = [10, 20, 30]
    px[2, 160, 28] = [32, 14, 12]
    px[3] = px[1] + px[2]
    assert review.capture.verify(px)["residual"] == 0
    px[3, 200, 700, 2] = 1
    assert review.capture.verify(px)["rounded_pixels"] == 1
    px[3, 200, 700, 2] = 2
    with pytest.raises(ValueError, match="interaction"):
        review.capture.verify(px)
    px[3, 200, 700, 2] = 0
    px[1, 501, 300] = px[3, 501, 300] = [0, 0, 1]
    with pytest.raises(ValueError, match="Foreground"):
        review.capture.verify(px)


def test_preview_card_source_order_and_local_scope():
    full = review.card(True, True)
    offline = review.card(False, False)
    assert "{{" not in full + offline
    assert "const live=true" in full and 'data-pair="base water"' in full
    assert "const live=false" in offline and 'data-pair="ridges both"' in offline
    assert "http:" not in full + offline and "https:" not in full + offline
    with pytest.raises(ValueError, match="local review"):
        review.run("../paired")
