"""Registration, survey support and boundary tests for the second stand."""

import hashlib
import json
import zlib

import numpy as np
import pytest

from integrations import sky_second as sec


def scene():
    one = np.ones(sec.SIZE[::-1])
    return {
        "valid": 16 * one,
        "mid": 12 * one,
        "high": 12 * one,
        "top": 10 * one,
        "green": one > 0,
        "blocked": one < 0,
        "lum": 68 * one,
    }


def test_second_field_boundaries_and_no_shared_samples():
    grid = sec.grid()
    assert grid[0, 0].tolist() == [834, -6702]
    assert grid[-1, -1].tolist() == [1982, -5170]
    assert grid[:, :, 1].max() + sec.STEP < sec.first.grid()[:, :, 1].min() - sec.STEP
    pixels = sec.mask(scene())
    assert pixels[..., 0].max() == 177  # 12 of 16 sampled metres carry high returns.
    full = scene()
    full["high"][:] = 16
    assert sec.mask(full)[..., 0].max() == 255
    assert not pixels[:, [0, -1]].any() and not pixels[[0, -1]].any()
    assert (pixels[..., 1] <= pixels[..., 0]).all()
    distance = sec.cKDTree(sec.FOCUS).query(grid)[0]
    assert not pixels[distance >= 170].any()
    assert np.all(pixels[(distance > 128) & (distance < 160), 0] < 100)


@pytest.mark.parametrize(
    "name,bad", [("blocked", True), ("green", False), ("high", 5), ("top", 3.9)]
)
def test_local_hold_remains_empty(name, bad):
    layers = scene()
    a, b = 202, 120
    assert sec.mask(layers)[a, b, 0] > 0
    layers[name][a, b] = bad
    pixels = sec.mask(layers)
    assert not pixels[a, b].any()
    assert pixels[a - 1, b, 0] > 0


def test_detector_requires_repeated_views_not_one_camera():
    rows = np.array([[1186, -5700, m] for m in [7500, 7500, 7550, 7550, 7600, 7600]])
    assert sec.screen_focus(rows) == ((1184, -5728),)
    assert not sec.screen_focus(rows[:-1])
    rows[-2:, 2] = 7500
    assert not sec.screen_focus(rows)
    rows[1, 2] += 2
    with pytest.raises(ValueError):
        sec.screen_focus(rows)


def test_reject_bad_support():
    q = scene()
    q["top"] = q["top"].T
    with pytest.raises(ValueError):
        sec.mask(q)
    q = scene()
    q["high"][0, 0] = 17
    with pytest.raises(ValueError):
        sec.mask(q)
    with pytest.raises(ValueError):
        sec.describe(np.zeros((*sec.SIZE, 2), "u1"))


def test_reject_conflicting_mesh_or_packet(monkeypatch):
    # Pin a synthetic receipt here so all corruption tests run without local data.
    info, buf = sec.describe(sec.mask(scene()))
    encoded = json.dumps(info, indent=2, ensure_ascii=False, allow_nan=False).encode()
    monkeypatch.setattr(sec, "MANIFEST", hashlib.sha256(encoded).hexdigest())
    assert sec.checked(info, buf) == encoded
    assert len(zlib.decompress(buf)) == 221184
    with pytest.raises(ValueError):
        sec.checked(info, buf[:-1] + bytes([buf[-1] ^ 2]))
    for key, bad in [
        ("origin", [833, -6704]),
        ("size", [384, 288]),
        ("mesh", "changed"),
        ("frame", "changed"),
    ]:
        with pytest.raises(ValueError):
            sec.checked({**info, key: bad}, buf)


def test_registered_page_and_unsurveyed_hole_when_available():
    receipt = sec.OUT / "second.json"
    if not receipt.is_file():
        pytest.skip("Optional local woodland packet unavailable")
    info = json.loads(receipt.read_bytes())
    buf = (sec.OUT / info["packet"]["file"]).read_bytes()
    assert sec.checked(info, buf) == receipt.read_bytes()
    assert len(buf) == 60663 and info["cells"] == 32344
    field = np.frombuffer(zlib.decompress(buf), "u1").reshape(384, 288, 2)
    # The two views share an unsupported patch in 08MF9131. Check all
    # four texels of its central bilinear footprint, including relief.
    xy = (np.array([1386, -6025]) - sec.ORIGIN) / sec.STEP - 0.5
    x, y = np.floor(xy).astype(int)
    assert not field[y : y + 2, x : x + 2].any()


def test_screen_intersection_matches_all_regions():
    path = sec.OUT / "observations.npy"
    if not path.is_file():
        pytest.skip("Optional private shoulder observations unavailable")
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "23e1360bc54e2b68daa66cb6b69d18654eeec3a4c83e2b3f168e98c64a011563"
    )
    z = np.load(path)
    pairs = z[(z[:, 0] >= 7400) & (z[:, 0] < 9150) & (z[:, 6] > 0)]
    assert len(pairs) == 1272 and int(pairs[:, 7].sum()) == 520
    assert sec.screen_focus(pairs[:, [2, 3, 0]]) == sec.FOCUS
