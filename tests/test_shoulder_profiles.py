"""Current survey clips must register to the same driving surface in both runs."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import shoulder_profiles as shoulder
finally:
    sys.path.pop(0)


def sample():
    # Forward north, so the first vertex is the right edge and the last is left.
    grid = np.array(
        [[[1.0, 101.0, 0], [-1.0, 102.0, 0]], [[1.0, 101.0, -1], [-1.0, 102.0, -1]]]
    )
    z = np.full((2, 2, 25), 101.0)
    z[:, 1] += 1
    before = z.copy()
    after = z.copy()
    before[1, 0, 2] -= 0.22
    after[0, 1, 1] += 0.091
    return grid, np.array([100.0, 100.2]), np.array([True, False]), (z, before, after)


def test_sample_order_matches_full_road_grid():
    grid = sample()[0]
    query = shoulder.query_grid(grid)
    assert query.shape == (100, 2)
    np.testing.assert_allclose(
        query[[0, 24, 25, 49, 50, 99]],
        [
            [1.05, 0],
            [3.45, 0],
            [-1.05, 0],
            [-3.45, 0],
            [1.05, -1],
            [-3.45, -1],
        ],
    )
    grid[0, 0] = grid[0, 1]
    with pytest.raises(ValueError, match="Collapsed"):
        shoulder.query_grid(grid)


def test_profiles_retain_signed_heights_and_distinct_worst_rows():
    data = shoulder.profiles(*sample(), cases=())
    a, b = data["sections"]
    assert data["probes"] == 100
    assert (a["side"], a["row"], a["probe"], a["guide"]) == ("right", 1, 2, 100.2)
    assert a["heightCm"][1][2] == -22 and not a["widthReview"]
    assert (b["side"], b["row"], b["probe"]) == ("left", 0, 1)
    assert b["heightCm"][2][1] == 9.1 and b["widthReview"]
    assert data["before"]["over20"] == 1 and data["after"]["over10"] == 0
    assert data["before"]["worst"] == 22.0


def test_missing_sample_or_changed_station_stops_replay():
    inputs = sample()
    with pytest.raises(ValueError, match="Stale"):
        shoulder.profiles(*inputs, cases=[("bank", 1, 0, 1, 100.19)])
    inputs[-1][0][0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="Unpaired"):
        shoulder.profiles(*inputs, cases=())


@pytest.mark.parametrize(
    "change",
    ["collision", "source", "surface", "origin", "frame", "report", "order", "recipe"],
)
def test_rejects_mixed_archives(change):
    source = {"road": "R", "mesh": "M"}
    ride = {"project": "skyline", "frame": "F", "origin": [0, 0, 0]}
    builds = []
    archives = []
    for n in (18, 19):
        builds.append(
            {
                "archive": n,
                "recipe": {"terrain_guard": n == 19},
                "cost_receipt": True,
                "controls": {
                    "collision": "C",
                    "route": "route",
                    "survey_grid": "grid",
                    "compact_surface": str(n),
                },
                "registration": {"report": n, "source_road": "R", "source_mesh": "M"},
            }
        )
        archives.append(
            {
                **ride,
                "archive": n,
                "hashes": {
                    "report": n,
                    "render/touge_surface.glb": str(n),
                    "mesh.npz": "M",
                    "road.npz": "R",
                },
            }
        )
    shoulder.registered(*builds, ride, archives, source)
    if change == "collision":
        builds[1]["controls"]["collision"] = "different"
    elif change == "source":
        source["mesh"] = "stale"
    elif change == "surface":
        archives[0]["hashes"]["render/touge_surface.glb"] = "19"
    elif change == "report":
        archives[1]["hashes"]["report"] = 18
    elif change == "order":
        builds.reverse()
    elif change == "recipe":
        builds[0]["recipe"]["terrain_guard"] = True
    else:
        archives[0][change] = "wrong"
    with pytest.raises(ValueError):
        shoulder.registered(*builds, ride, archives, source)
