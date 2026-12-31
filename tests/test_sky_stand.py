"""Survey support, registration and sampling footprint tests for the stand trial."""

import hashlib
import json
import zlib

import numpy as np
import pytest
import shapely as sh

from integrations import sky_stand as st


def test_four_metre_lattice_keeps_real_survey_centres():
    xy = st.grid()
    assert xy.shape == (448, 320, 2)
    assert xy[0, 0].tolist() == [-62, -4830]
    assert xy[-1, -1].tolist() == [1214, -3042]
    for origin in (st.data.ORIGIN[:2], np.array([0.0, 0.0]), np.array([100.5, -200.5])):
        centres = st.centres(origin)
        assert centres.shape == (16, 2)
        assert ((centres >= -2) & (centres < 2)).all()
        first = centres + origin + xy[0, 0]
        np.testing.assert_allclose(first % 1, 0.5)
        joined = np.vstack([centres + origin + p for p in xy[:2, :2].reshape(-1, 2)])
        assert len(np.unique(joined, axis=0)) == 64


def test_filter_square_hits_segment_midpoint_or_held_corner():
    # Nearest road vertex is far away. The middle of the segment is close.
    guide = np.array([[0, -110], [0, 110]])
    points = np.array([[13.0, 0.0], [13.001, 0.0], [28.0, 8.0], [28.0, 7.98]])
    hold = sh.STRtree([sh.box(31.99, 11.99, 32.5, 12.5)])
    assert st.blocked_cells(points, guide, hold).tolist() == [True, False, True, False]
    with pytest.raises(ValueError, match="registration"):
        st.blocked_cells(points, guide[:1], hold)
    with pytest.raises(ValueError, match="registration"):
        st.blocked_cells(points * np.nan, guide, hold)


def inputs():
    shape = st.SHAPE
    return {
        k: np.full(shape, v)
        for k, v in {
            "valid": 16,
            "high": 16,
            "mid": 12,
            "green": True,
            "blocked": False,
            "top": 8.0,
            "lum": 76.0,
            "margin": 120.0,
        }.items()
    }


def test_vegetation_cannot_propagate_into_unknown_samples_or_road():
    d = inputs()
    for i, (field, value) in enumerate(
        [
            ("green", False),
            ("blocked", True),
            ("top", 3.99),
            ("high", 7),
            ("margin", 4.0),
        ]
    ):
        d[field][93, 90 + i] = value
    for j, count in enumerate((7, 8)):
        d["valid"][93, 95 + j] = count
        d["mid"][93, 95 + j] = d["high"][93, 95 + j] = 6
    d["valid"][92, 96] = 9
    d["high"][92, 96] = d["mid"][92, 96] = 5
    out = st.paint(**d)
    assert not out[93, 90:96].any()
    assert not out[92, 96].any()
    assert out[93, 96, 0] > 0
    assert (out[:, :, 1] <= out[:, :, 0]).all()


def test_changing_canopy_relief_preserves_coverage_and_heights():
    d = inputs()
    a = st.paint(**d)
    d["top"][64:67, 26:29] = 13.0
    b = st.paint(**d)
    np.testing.assert_array_equal(a[:, :, 0], b[:, :, 0])
    assert b[65, 27, 1] > a[65, 27, 1]
    np.testing.assert_array_equal(a[220:], b[220:])
    assert d["top"][65, 27] == 13.0


@pytest.mark.parametrize(
    ("key", "value"),
    [("high", 17), ("mid", 17), ("valid", -1), ("top", 46), ("top", np.nan)],
)
def test_invalid_evidence(key, value):
    d = inputs()
    d[key][211, 150] = value
    with pytest.raises(ValueError):
        st.paint(**d)


def test_wrong_lattice_rejected():
    d = inputs()
    d["green"] = d["green"].T
    with pytest.raises(ValueError):
        st.paint(**d)


def test_reject_repacked_or_repositioned_stand(monkeypatch):
    buf = b"dummy"
    digest = hashlib.sha256(buf).hexdigest()
    info = {"origin": [0, 0], "packet": {"file": digest + ".bin", "bytes": len(buf)}}
    raw = json.dumps(info, indent=2).encode()
    monkeypatch.setattr(st, "MANIFEST", hashlib.sha256(raw).hexdigest())
    assert st.checked(info, buf) == raw
    with pytest.raises(ValueError, match="packet"):
        st.checked(info, buf[::-1])
    with pytest.raises(ValueError, match="registration"):
        st.checked({**info, "origin": [4, 0]}, buf)


def test_local_packet_when_available():
    path = st.P / "stand.json"
    if not path.exists():
        pytest.skip("Private stand review is unavailable")
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == st.MANIFEST
    info = json.loads(raw)
    b = (st.P / info["packet"]["file"]).read_bytes()
    assert st.checked(info, b) == raw
    out = np.frombuffer(zlib.decompress(b), "u1").reshape(*st.SHAPE, 2)
    assert not out[[0, -1]].any() and not out[:, [0, -1]].any()
    assert (out[:, :, 1] <= out[:, :, 0]).all()
    assert (out[:, :, 0] > 0).sum() == 77379
