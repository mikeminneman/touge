"""Offline replay of the Skyline July afternoon light in projected ENU.

Run with python -m integrations.sky_july. The optional --spec compares with
the archived private registration. This module never writes a viewer preset.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from math import asin, atan2, cos, degrees, dist, radians, sin, tan
from pathlib import Path

from pyproj import Proj

SPEC_SHA256 = "f4dc2a462b5bbe27052c1f6ce1a544e00f039a8c4d1662833bc65c79a9be7ace"
LAT = 35.257136590881906
LON = 138.9715727098027
JULY = datetime(2025, 7, 15, 16, 30, tzinfo=timezone(timedelta(hours=9)))
J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)


def verify_spec(path: Path) -> None:
    """Check the private input without including paths or other stage data."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SPEC_SHA256:
        raise ValueError("Expected the archived Skyline spec")
    spec = json.loads(raw)
    place = {"Latitude": LAT, "Longitude": LON}
    expected = {
        **place,
        "Year": JULY.year,
        "Month": JULY.month,
        "Day": JULY.day,
        "TimeZone": JULY.utcoffset() / timedelta(hours=1),
    }
    if spec["Sky"] != expected or spec["Variants"][0]["Start"] != place:
        raise ValueError("Archived sky or start differs")


def _noaa(days: float, utc_minutes: float, lat: float, lon: float) -> dict:
    """NOAA/Meeus geometric elevation, without atmospheric refraction."""
    t = days / 36525
    mean = radians((280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360)
    anomaly = radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    centre = (
        (1.914602 - t * (0.004817 + 0.000014 * t)) * sin(anomaly)
        + (0.019993 - 0.000101 * t) * sin(2 * anomaly)
        + 0.000289 * sin(3 * anomaly)
    )
    node = radians(125.04 - 1934.136 * t)
    longitude = mean + radians(centre - 0.00569 - 0.00478 * sin(node))
    arcsec = 21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))
    tilt = radians(23 + 26 / 60 + arcsec / 3600 + 0.00256 * cos(node))
    dec = asin(sin(tilt) * sin(longitude))
    y = tan(tilt / 2) ** 2
    equation = 4 * degrees(
        y * sin(2 * mean)
        - 2 * ecc * sin(anomaly)
        + 4 * ecc * y * sin(anomaly) * cos(2 * mean)
        - 0.5 * y * y * sin(4 * mean)
        - 1.25 * ecc * ecc * sin(2 * anomaly)
    )
    hour = radians((utc_minutes + equation + 4 * lon) % 1440 / 4 - 180)
    phi = radians(lat)
    az = atan2(sin(hour), cos(hour) * sin(phi) - tan(dec) * cos(phi))
    altitude = asin(sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(hour))
    return {
        "declination_deg": degrees(dec),
        "equation_minutes": equation,
        "hour_angle_deg": degrees(hour),
        "true_azimuth_deg": (degrees(az) + 180) % 360,
        "elevation_deg": degrees(altitude),
    }


def _usno(days: float, utc_minutes: float, lat: float, lon: float, grid: Proj) -> dict:
    """Cross-check with USNO solar coordinates and the projected meridian.

    Use the Sun's equatorial vector directly. Local meridian angle is local
    mean hour angle + mean longitude, from USNO's equation of time.
    """
    anomaly = radians(357.529 + 0.98560028 * days)
    mean = radians((280.459 + 0.98564736 * days) % 360)
    ecliptic = mean + radians(1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly))
    tilt = radians(23.439 - 0.00000036 * days)
    x = cos(ecliptic)
    y = cos(tilt) * sin(ecliptic)
    z = sin(tilt) * sin(ecliptic)
    meridian = mean + radians(utc_minutes / 4 + lon - 180)
    phi = radians(lat)
    along = x * cos(meridian) + y * sin(meridian)
    east = y * cos(meridian) - x * sin(meridian)
    north = z * cos(phi) - along * sin(phi)
    up = along * cos(phi) + z * sin(phi)

    # Symmetric projected chord along a meridian, about 222 m long. This
    # avoids assuming a sign convention for the projection's convergence.
    e1, n1 = grid(lon, lat - 0.001, errcheck=True)
    e2, n2 = grid(lon, lat + 0.001, errcheck=True)
    angle = atan2(e2 - e1, n2 - n1)
    return {
        "north_in_grid_deg": degrees(angle),
        "azimuth_deg": degrees(atan2(east, north) + angle) % 360,
        "elevation_deg": degrees(asin(up)),
        "enu": [
            east * cos(angle) + north * sin(angle),
            north * cos(angle) - east * sin(angle),
            up,
        ],
    }


def calculate() -> dict:
    """Return directions toward the Sun and the horizontal post shadow."""
    utc = JULY.astimezone(UTC)
    days = (utc - J2000) / timedelta(days=1)
    minutes = utc.hour * 60 + utc.minute
    grid = Proj(6676)
    convergence = grid.get_factors(LON, LAT, errcheck=True).meridian_convergence
    sky = _noaa(days, minutes, LAT, LON)
    azimuth = (sky["true_azimuth_deg"] - convergence) % 360
    a, h = radians(azimuth), radians(sky["elevation_deg"])
    enu = [sin(a) * cos(h), cos(a) * cos(h), sin(h)]
    proof = _usno(days, minutes, LAT, LON, grid)
    if abs(convergence + proof["north_in_grid_deg"]) > 1e-6:
        raise ValueError("Projected meridian disagrees with grid convergence")
    difference = degrees(2 * asin(dist(enu, proof["enu"]) / 2))
    if not difference < 0.01:
        raise ValueError("Solar directions disagree by at least 0.01 degrees")
    return {
        "local": JULY.isoformat(),
        "utc": utc.isoformat(),
        "latitude": LAT,
        "longitude": LON,
        "crs": "EPSG:6676",
        **sky,
        "convergence_deg": convergence,
        "azimuth_deg": azimuth,
        "enu": enu,
        "shadow_per_vertical_m_en": [-enu[0] / enu[2], -enu[1] / enu[2]],
        "usno": proof,
        "separation_deg": difference,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, help="Verify the private Skyline spec")
    args = parser.parse_args()
    if args.spec:
        verify_spec(args.spec)
    print(json.dumps({**calculate(), "spec_checked": bool(args.spec)}, indent=2))


if __name__ == "__main__":
    main()
