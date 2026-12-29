"""Registration and rollback checks for the optional Nagao return trees."""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import grove, survey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import visual_fringe
finally:
    sys.path.pop(0)


def config(name):
    with (ROOT / "routes" / name).open("rb") as f:
        return tomllib.load(f)


@pytest.fixture
def pair():
    first = config("skyline.fringe.toml")
    supplement = config("skyline.fringe15.toml")
    return first, supplement, {k: first[k] for k in ("project", "frame")}


def test_optional_return_keeps_original_register_and_prefix(pair):
    first, extra, index = pair
    cells = visual_fringe._cells
    assert len(first["cells_en"]) == 11
    assert len(extra["cells_en"]) == 15
    assert dict(extra, cells_en=extra["cells_en"][:11]) == first
    np.testing.assert_array_equal(cells(extra, index, 11), cells(first, index, 11))
    assert cells(extra, index, 15).tolist() == extra["cells_en"]
    with pytest.raises(ValueError, match="limits"):
        cells(first, index, 15)


def test_return_cells_must_not_collide_with_the_existing_screen(pair):
    first, extra, index = pair
    x, y = first["cells_en"][0]
    extra["cells_en"][-1] = [x, y + 1]
    with pytest.raises(ValueError, match="Crowded"):
        visual_fringe._cells(extra, index, 15)


@pytest.mark.parametrize("failure", ["frame", "axis", "sheet", "centre"])
def test_return_rejects_stale_or_misplaced_inputs(pair, failure):
    _, extra, index = pair
    if failure == "frame":
        index["frame"] += "-different-road"
    elif failure == "axis":
        extra["cells_en"][-1].reverse()
    elif failure == "sheet":
        extra["sheets"].popitem()
    else:
        extra["cells_en"][-1][0] -= 0.5
    with pytest.raises(ValueError, match="fringe register"):
        visual_fringe._cells(extra, index, 15)


def test_private_ground_returns_back_all_four_proposals(pair, monkeypatch):
    # Optional local replay. Never initiate a transfer when testing a checkout.
    _, extra, index = pair
    folder = ROOT / "data/raw/2019/LP/Ground/08/MF/70"
    paths = {key: folder / (key + ".zip") for key in extra["sheets"]}
    if not all(p.is_file() for p in paths.values()):
        pytest.skip("Local Nagao LP tiles are absent")

    def local(code, kind):
        assert kind == "Ground"
        return paths[code]

    monkeypatch.setattr(survey, "fetch", local)
    grid = grove.read_grid(extra)
    en = visual_fringe._cells(extra, index, 15)[11:]
    _, tops, fraction, maxima = visual_fringe._measure(grid, en)
    assert maxima.all()
    np.testing.assert_allclose(fraction, 1.0, atol=1e-9, rtol=0)
    np.testing.assert_allclose(tops, [8.218, 8.626, 9.133, 8.466], atol=0.00051, rtol=0)
