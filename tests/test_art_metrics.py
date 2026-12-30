from copy import deepcopy

import pytest

from scripts.art_metrics import CANDIDATES, distribution, timing


def timing_pair():
    return {
        "tests": [[201, 10, 3]],
        "frameCount": 3,
        "samples": [
            dict(
                mode=mode,
                start=201,
                i=i,
                **{"pass": run},
                gpu=6 + i,
                submit=2,
                interval=16 if i else None,
                calls=75,
                triangles=42000,
                ranges=112,
                brush=33,
                shadow=7,
            )
            for mode in CANDIDATES
            for run in range(3)
            for i in range(3)
        ],
    }


def test_timer_collects_worst_view_and_rejects_different_tours():
    original = timing_pair()
    x = timing(original)
    assert (
        x["detail"]["gpu_runs"] == [7.9, 7.9, 7.9] and x["detail"]["gpu"]["mean"] == 7
    )
    for k, value in [
        ("start", 203),
        ("triangles", 65),
        ("gpu", float("nan")),
        ("interval", 22),
        ("pass", 1),
    ]:
        altered = deepcopy(original)
        altered["samples"][0][k] = value
        with pytest.raises(ValueError):
            timing(altered)
    original["samples"].pop()
    with pytest.raises(ValueError):
        timing(original)
    with pytest.raises(ValueError):
        distribution([])
