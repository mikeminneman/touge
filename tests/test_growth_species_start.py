"""Nagao placement trial. The warning and exclusion geometry are independent."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import growth_start

    return growth_start


def test_whole_envelope_and_view(trial):
    t = np.array([-14.9, 54.7, 21, 14.7, 27.8, 1.0, 12.0, 39.0])
    near = np.full(len(t), 5.0)
    near[5] = 4.5
    sight = np.full(len(t), 1.0)
    sight[6] = 0.5
    within, clear = trial.limits(t, 0.5, near, sight)
    assert within.tolist() == [False, False, True, True, True, True, True, True]
    assert clear.tolist() == [True, True, False, False, True, False, False, True]
    held = trial.brush.guard(np.arange(len(t)), t, np.full(len(t), 0.5), t > 0, [])
    assert not held.any()
    assert "brush.guard" in trial.NOTICE


def test_distributed_observations_and_missing_data(trial):
    base = np.linspace(-0.6, 0.6, 6)
    xy = np.stack(np.meshgrid(base, base), axis=-1).reshape(-1, 2)
    ground = np.c_[xy, 0.1 * xy[:, 0]]
    stems = np.vstack(
        (ground + [0, 0, 0.35], ground + [0, 0, 1.0], ground + [0, 0, 1.2])
    )

    def fit(surface, raised):
        labels = np.repeat([2, 1], [len(surface), len(raised)])
        return trial.observations(
            np.array([[0.0, 0.0], [500.0, 300.0]]),
            np.zeros(2),
            np.vstack((surface, raised)),
            labels,
        )

    good, evidence = fit(np.vstack((ground, ground)), stems)
    assert good.tolist() == [True, False]
    assert np.isfinite(evidence).all()
    assert not fit(np.vstack((ground, ground)), np.tile(ground + [0, 0, 0.6], (3, 1)))[
        0
    ].any()
    line = np.tile(ground, (2, 1))
    line[:, 1] = 0
    assert not fit(line, stems)[0].any()
    assert not fit(np.tile(ground, (2, 1)), np.abs(stems))[0].any()


def test_no_blossoms_or_stock_shrubs(trial):
    n = 500
    data = {
        "xy": np.c_[np.linspace(-600.0, -15.0, n), np.full(n, -150.0)],
        "habitat": np.full(n, "scrub"),
        "obs": np.full((n, 4), 8),
    }
    rows, _ = trial.shape(
        data,
        np.arange(n),
        np.linspace(0.84, 26, n),
        np.linspace(0.5, 17, n),
        np.ones((n, 8)),
    )
    keys = {trial.fit.TYPES[k] for k in rows["type"]}
    assert keys == set(trial.FORMS)
    assert all(
        not trial.sp.PALETTE[k].native and not trial.sp.PALETTE[k].plume for k in keys
    )
    assert rows["visible"].max() < 1
    assert rows[0]["visible"] < 0.14


@pytest.mark.skipif(
    not Path(".work/skyline/art/look24/bench/returns.npz").exists(),
    reason="local Nagao study",
)
def test_nagao_hollow_registration(trial):
    with np.load(trial.BENCH) as source:
        r = source["r"]
        deep = (
            (r[:, 4] == 2)
            & (r[:, 2] < source["z"] - 2.7)
            & (source["w"] < 10)
            & (source["v"] > 0)
        )
        xy = r[deep, :2] - trial.control.ORIGIN[:2]
    near, sight, report = trial.hollow(xy)
    assert len(xy) == 36 and (near == 0).all() and (sight < 0).all()
    assert report["left"]["samples"] == 70 and report["right"]["samples"] == 2307
    assert report["deep_left"]["convex_m2"] == pytest.approx(2.09265)
    assert report["deep_left"]["timed_m"] == pytest.approx(
        [20.17164, 21.65745], abs=0.00001
    )
