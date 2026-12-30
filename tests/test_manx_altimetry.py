"""Local relief comparisons must not turn sparse laser tracks into a road fit."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import manx_altimetry as audit
finally:
    sys.path.pop(0)


class Terrain:
    def sample(self, points):
        return np.asarray(points)[..., 1] * 0.05


def test_paired_relative_changes_cancel_constant_vertical_offset():
    xy = np.array([[0, 0], [0, 100], [0, 200]])
    z = np.array([61, 68, 72])
    m = Terrain()
    ground = audit.samples(xy, z, m)
    rows = list(audit.pairs(xy, z, ground, m))
    assert rows == list(audit.pairs(xy, z + 900, ground, m))
    assert [r["signed_m"] for r in rows] == [-2, 1]
    assert audit.stats(rows)["median_signed_m"] == -0.5
    assert audit.stats(rows)["median_absolute_m"] == 1.5
    assert audit.stats([]) == {"pairs": 0}


@pytest.mark.parametrize("end", [[0, -100], [0, 200], [100, 0], [0, 50], [0, 0]])
def test_discard_reversed_gap_duplicate_and_wrong_track(end):
    xy = np.array([[0, 0], end])
    assert not list(audit.pairs(xy, [4, 5], [6, 7], Terrain()))


def test_no_bridge_across_bad_data():
    class Hole(Terrain):
        def sample(self, points):
            if np.any(
                (np.asarray(points)[..., 1] > 40) & (np.asarray(points)[..., 1] < 60)
            ):
                raise ValueError("NoData or invalid height")
            return super().sample(points)

    xy = np.array([[0, 0], [0, 100], [0, 200]])
    z = np.array([3, 4, 3.4e38])
    ground = audit.samples(xy, z, Hole())
    assert np.isnan(ground[-1])
    assert not list(audit.pairs(xy, z, ground, Hole()))


def test_keep_beams_separate_and_reject_wrong_coordinate_order():
    a = [54.115, -4.56, 70, 3.4e38]
    b = [54.1159, -4.56015, 71, 3.4e38]
    line = sh.LineString([audit.PROJECT.transform(lon, lat) for lat, lon, *_ in (a, b)])
    track = {
        "product": "ATL08",
        "trackId": 321,
        "series": [
            {"beam": "gt2l", "lat_lon_elev_canopy": [a]},
            {"beam": "gt2r", "lat_lon_elev_canopy": [b]},
        ],
    }
    assert not any(row["changes"] for row in audit.compare(track, line, Terrain()))
    with pytest.raises(ValueError, match="latitude"):
        audit.positions([[a[1], a[0], a[2]]], line)
    with pytest.raises(ValueError, match="321"):
        audit.compare({**track, "trackId": 213}, line, Terrain())
    out = audit.photon_counts(
        [
            {
                "beam_name": "gt2l",
                "series": [
                    {"name": "Noise", "data": [a[:3]]},
                    {"name": "High", "data": [a[:3], b[:3]]},
                ],
            }
        ],
        line,
    )
    assert out[0]["within_2_5m"] == out[0]["high_signal"] == 2
