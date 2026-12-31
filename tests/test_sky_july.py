"""Analytic and registration checks. The archived stage remains private."""

import hashlib
import json
from math import hypot
from pathlib import Path
from unittest.mock import Mock

import pytest

from integrations import sky_july as july


def test_afternoon_utc_and_solar_time():
    sun = july.calculate()
    assert sun["local"] == "2025-07-15T16:30:00+09:00"
    assert sun["utc"] == "2025-07-15T07:30:00+00:00"
    assert sun["declination_deg"] == pytest.approx(21.4641524)
    assert sun["equation_minutes"] == pytest.approx(-6.0191519)
    assert sun["hour_angle_deg"] == pytest.approx(69.9667847)
    assert sun["true_azimuth_deg"] == pytest.approx(277.4780627)


def test_grid_north_and_toward_sun_direction():
    sun = july.calculate()
    assert sun["crs"] == "EPSG:6676"
    assert sun["convergence_deg"] == pytest.approx(0.27221804, abs=1e-7)
    assert sun["azimuth_deg"] == pytest.approx(277.20584467, abs=1e-7)
    assert sun["elevation_deg"] == pytest.approx(28.13519253, abs=1e-7)
    assert hypot(*sun["enu"]) == pytest.approx(1, abs=1e-14)
    assert sun["enu"] == pytest.approx([-0.874872562, 0.110612777, 0.471553617])
    assert sun["shadow_per_vertical_m_en"] == pytest.approx([1.855298, -0.234571])


def test_independent_projected_meridian_and_ephemeris():
    sun = july.calculate()
    check = sun["usno"]
    assert check["north_in_grid_deg"] == pytest.approx(-0.27221804, abs=1e-7)
    assert check["azimuth_deg"] == pytest.approx(277.2036414, abs=1e-7)
    assert check["elevation_deg"] == pytest.approx(28.1342652, abs=1e-7)
    assert sun["separation_deg"] == pytest.approx(0.00215291, abs=1e-7)


@pytest.mark.parametrize("fault", ["sign", "altitude"])
def test_disagreement_is_an_error(monkeypatch, fault):
    independent = july.calculate()["usno"]
    if fault == "sign":
        independent["north_in_grid_deg"] *= -1
    else:
        independent["enu"][2] += 0.01
    monkeypatch.setattr(july, "_usno", lambda *args: independent)
    with pytest.raises(ValueError, match="disagree"):
        july.calculate()


def test_private_spec_requires_digest_and_consistent_start(monkeypatch):
    start = {"Latitude": july.LAT, "Longitude": july.LON}
    sky = dict(start, Year=2025, Month=7, Day=15, TimeZone=9)
    registered = Mock(spec=Path)
    for offset in (9, 0):
        raw = json.dumps(
            {"Sky": {**sky, "TimeZone": offset}, "Variants": [{"Start": start}]}
        ).encode()
        registered.read_bytes.return_value = raw
        with pytest.raises(ValueError, match="archived"):
            july.verify_spec(registered)
        monkeypatch.setattr(july, "SPEC_SHA256", hashlib.sha256(raw).hexdigest())
        if offset == 9:
            july.verify_spec(registered)
        else:
            with pytest.raises(ValueError, match="differs"):
                july.verify_spec(registered)
