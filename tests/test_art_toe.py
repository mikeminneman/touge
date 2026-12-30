import numpy as np
import pytest

from touge import art_toe as toe
from touge import ground_art as ga


def demo():
    p = np.array(
        [
            [6.0, 3, 0],
            [7.0, 3, 0],
            [7.0, 4, 0],
            [13.0, 3, 0],
            [14.0, 3, 0],
            [14.0, 4, 0],
        ]
    )
    f = np.arange(6).reshape(-1, 3)
    x = np.arange(20.0)
    road = {"xy": np.column_stack([x, x * 0]), "s": x, "edges": np.full((20, 2), 2.0)}
    rules = {
        "windows": [[2.0, 18.0]],
        "fade_m": 2,
        "side": "left",
        "setback": [0.05, 3.0],
    }
    grid = ga.Grid.along(road["xy"])
    field = ga.empty_field(grid.size)
    field["ok"] = True
    field["upper"] = 4
    field["v"] = 0.16
    hold = np.zeros(6, bool)

    def draw():
        return toe.finish(p, f, road, [0, 0, 0], grid, field, rules, hold)

    return p, field, rules, hold, draw


def test_toe_registration_respects_incident_faces_and_static_shape():
    p, field, _, hold, draw = demo()
    saved = p.copy()
    result, detail = draw()
    assert detail["nonzero"] == 6
    assert (result[:, 3] > 0).all() and (result[:, 2] > 0).all()
    assert (result[:, 1] < 0).all()
    assert np.array_equal(saved, p)
    hold[0] = True
    assert not draw()[0][:3].any()
    field["ok"] = False
    with pytest.raises(ValueError):
        draw()


@pytest.mark.parametrize(
    "fault", ["height", "road", "cover", "side", "overlap", "reach"]
)
def test_height_and_cover_are_independent_of_matching_guide(fault):
    p, field, rules, _, draw = demo()
    if fault == "height":
        p[:, 2] += 1.0
    if fault == "road":
        p[:, 1] -= 0.98
    if fault == "cover":
        field["upper"] = 0
    if fault == "side":
        rules["side"] = "right"
    if fault == "overlap":
        rules["windows"].append([5.0, 14.0])
    if fault == "reach":
        rules["setback"][0] = 0.0
    with pytest.raises(ValueError):
        draw()
