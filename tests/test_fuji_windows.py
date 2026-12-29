"""The drive-by samples and road path must belong to the chosen control."""

from pathlib import Path

import pytest


@pytest.fixture
def scan(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts.fuji_windows import samples

    return samples


def row(**kw):
    return {
        "guide_m": "821",
        "direction": "N",
        "eye": "centre",
        "cap": "13",
        "framed": "11",
        "solid_clear": "8",
        "survey_clear": "6",
        "trial_clear": "5",
        "mesh_result": "clear",
        **kw,
    }


def test_original_inventory_controls_the_peak_label(scan):
    assert scan([row(mesh_result="ground")], "centre", 850)[("N", 821)] == [
        13,
        8,
        6,
        5,
        0,
    ]
    assert scan([row(mesh_result="fringe_eleven")], "centre", 850)[("N", 821)][4] == 1


@pytest.mark.parametrize(
    "entries",
    [
        [row(), row()],
        [row(trial_clear="7")],
        [row(framed="14")],
        [row(eye="low-left")],
        [row(direction="W")],
        [row(guide_m="852")],
        [row(trial_clear="-1")],
    ],
)
def test_invalid_visibility_never_reaches_a_clip(scan, entries):
    with pytest.raises(ValueError, match="visibility"):
        scan(entries, "centre", 850)
