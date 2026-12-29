import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from integrations import toll_survey as ts
from touge import aprons, survey


def synthetic(site):
    """Two noise-free independent design sections sampled above a tilted road."""
    x, y = np.meshgrid(np.linspace(-1, 1, 107), np.linspace(-8.65, 8.65, 867))
    x, y = x.ravel(), y.ravel()
    if site == "hakone":
        a = abs(y)
        z = 967.26 - 0.6 * np.minimum(a, 3.1) - 0.24 * np.maximum(a - 3.1, 0)
        x *= 7.8 + (z - 967.26) * 0.25
        z[a >= 7.95] = 963.97
        z[a >= 8.4] = 964.18
        center, yaw = [0.65, -0.22], 0.15
        datum = 958.46
    else:
        x *= 3.85
        z = 913.33 + 0.004 * x - 0.016 * y
        center, yaw = [0, 4.1], -6.5
        datum = 907.98
    uv = np.column_stack([x, y]) @ ts.rotation(np.radians(yaw)) + center
    roof = np.column_stack([uv, z, np.ones((len(z), 2))])
    u, v = np.meshgrid(np.arange(-11, 11.1, 0.25), np.arange(-9, 14, 0.2))
    u, v = u.ravel(), v.ravel()
    road = np.column_stack([u, v, datum + 0.017 * u - 0.004 * v, u * 0 + 2, u * 0 + 1])
    return np.vstack([roof, road])


def test_gable_knee_recess_and_projecting_ridge():
    roof = ts.roof_fit("hakone", synthetic("hakone"))
    np.testing.assert_allclose(roof["center_uv_m"], [0.65, -0.22], atol=0.01)
    assert roof["yaw_deg"] == pytest.approx(0.15, abs=0.01)
    assert roof["knee_m"] == pytest.approx(3.1, abs=0.01)
    assert roof["pitch_inner"] == pytest.approx(0.6, abs=0.001)
    assert roof["pitch_outer"] == pytest.approx(0.24, abs=0.001)
    assert roof["profile_lengths_m"][6] - roof["profile_lengths_m"][0] == pytest.approx(
        1.5, abs=0.05
    )
    y, z = roof["profile_yz_m"].T
    assert np.all(np.diff(y) > 0)
    assert z[0] > z[2] < z[4] < z[5] < z[6]


def test_skewed_low_roof_preserves_left_fall_and_road_plane():
    p = synthetic("minami")
    roof = ts.roof_fit("minami", p)
    np.testing.assert_allclose(roof["center_uv_m"], [0, 4.1], atol=0.04)
    assert roof["yaw_deg"] == pytest.approx(-6.5, abs=0.2)
    assert roof["slope_y"] == pytest.approx(-0.016, abs=0.0001)
    assert roof["slope_x"] == pytest.approx(0.004, abs=0.0001)
    road = ts.road_fit("minami", p)
    np.testing.assert_allclose(
        [road[k] for k in ("z0_m", "slope_u", "slope_v")],
        [907.98, 0.017, -0.004],
        atol=1e-6,
    )


def test_reject_missing_approach_reversed_axes_and_missing_gutters():
    p = synthetic("hakone")
    with pytest.raises(ValueError, match="both road approaches"):
        ts.road_fit("hakone", p[p[:, 0] > 0])
    with pytest.raises(ValueError, match="gutter"):
        ts.roof_fit("hakone", p[abs(p[:, 1] + 0.22) < 7.9])
    with pytest.raises(ValueError):
        ts.roof_fit("hakone", p[:, [1, 0, 2, 3, 4]])
    p[0, 2] = np.nan
    with pytest.raises(ValueError, match="Invalid survey"):
        ts.measure("hakone", p)


def test_survey_registered_guide_and_profiles(tmp_path):
    raw = Path("routes/skyline.toll-survey.json").read_bytes()
    data = json.loads(raw)
    ts.write_register(tmp_path / "copy.json", data)
    assert raw == (tmp_path / "copy.json").read_bytes()
    assert b"\r" not in raw
    assert data["guide_sha256"] == hashlib.sha256(ts.GUIDE.read_bytes()).hexdigest()
    at = aprons.frame(survey.route(ts.GUIDE))
    for site, (station, sheet, digest) in ts.SITES.items():
        record = data["gates"][site]
        assert record["guide_anchor_m"] == station
        assert record["sheet"] == sheet
        assert record["archive_sha256"] == digest
        origin, axes = ts.frame(at, station)
        np.testing.assert_allclose(origin, record["origin_EN_m"], rtol=0, atol=1e-6)
        np.testing.assert_allclose(
            axes, [record["forward_EN"], record["left_EN"]], rtol=0, atol=1e-7
        )
        roof = record["roof"]
        y, z = np.array(roof["profile_yz_m"]).T
        assert np.all(np.diff(y) > 0)
        assert len(y) == len(roof["profile_lengths_m"])
        assert np.ptp(y) == pytest.approx(roof["width_m"], abs=2e-6)
        assert max(roof["profile_lengths_m"]) == roof["length_m"]
        assert roof["panel_fit"]["p95_abs_m"] < 0.04
        assert record["road"]["fit"]["p95_abs_m"] < 0.09
        assert len(record["flight_strips"]) >= 2
        if site == "hakone":
            assert record["road"]["central_samples"] == 0
            assert 2.9 < np.ptp(z) < 3.5 and len(y) == 13
        else:
            assert -0.30 < z[-1] - z[0] < -0.26
            assert -7 < roof["yaw_deg"] < -6


def test_wrong_sheet_and_unregistered_guide_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ts, "GUIDE", tmp_path / "bad.geojson")
    ts.GUIDE.write_text("{}")
    with pytest.raises(ValueError, match="Unregistered guide"):
        ts.run()
    with pytest.raises(ValueError, match="Unregistered survey sheet"):
        ts.crop([43161, -82569], np.eye(2), "08NF0105", "")
