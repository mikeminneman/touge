"""Exercise the optional band-limited grade without private files or downloads."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from touge import visual

spec = importlib.util.spec_from_file_location(
    "valley", Path(__file__).resolve().parents[1] / "integrations/valley_trial.py"
)
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)


def test_shadows_recover_with_a_smooth_rim_and_distant_cutoff():
    distance = np.array([0, 29, 30, 49, 65, 180, 300, 375, 4000, np.inf])
    samples = np.tile(np.uint8([57, 81, 49]), (len(distance), 1))
    lean = visual.ridge(samples)
    result = trial.relief(samples, distance)
    assert result.dtype == np.uint8
    assert np.array_equal(result, trial.relief(samples, distance))
    assert np.array_equal(samples, np.tile([57, 81, 49], (len(distance), 1)))
    unchanged = (distance <= 30) | (distance >= 375)
    assert np.array_equal(result[unchanged], lean[unchanged])
    y = result @ trial.Y
    assert y[2] < y[3] < y[4] == y[5] > y[6] > y[7]
    r, g, b = result[4].astype(float)
    assert 2 < g - r < 10 and abs(g - b) < 5
    assert abs(y[4] - samples[4] @ trial.Y) < 4


def test_blues_neutral_rock_brights_and_very_dark_samples_are_protected():
    samples = np.uint8([[42, 78, 90], [66, 66, 66], [135, 158, 98], [8, 16, 11]])
    lean = visual.ridge(samples)
    assert np.array_equal(trial.relief(samples, [100] * len(samples)), lean)


@pytest.mark.parametrize("distance", [[-1], [np.nan], [], [[10]]])
def test_bad_rim_samples_rejected(distance):
    with pytest.raises(ValueError, match="rim distances"):
        trial.relief(np.uint8([[43, 80, 42]]), distance)


@pytest.mark.parametrize("defect", ["unchanged", "contact", "remote"])
def test_reject_misplaced_decoded_texture_changes(defect):
    vertices = np.array([[-2048, -2048], [2048, 2048]])
    rim = np.zeros((1, 2))
    control = np.zeros((512, 512, 3), dtype="u1")
    changed = control.copy()
    changed[256, 282] = 100
    stats = trial._inspect(control, changed, vertices, rim)
    assert stats["changed_pixels"] == 1
    if defect == "unchanged":
        changed[:] = 0
    elif defect == "contact":
        changed[256, 256] = 128
    else:
        changed[50, 100] = 64
    with pytest.raises(ValueError, match="review band"):
        trial._inspect(control, changed, vertices, rim)
