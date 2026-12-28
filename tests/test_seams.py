import numpy as np
import pytest

from touge.road import mesh
from touge.seams import borders, grid_steps


def test_sheet_jump_and_mesh_crack_are_distinct():
    s = np.arange(0.0, 30.1, 0.5)
    road = {
        "arc": s,
        "xy": np.c_[s - 15, 110 + s * 0],
        "width": s * 0 + 6,
        "bank": s * 0 + 0.08,
        "crown": s * 0,
        "z": 100 + 0.10 * s,
    }
    x, y = np.meshgrid(np.arange(-15, 15, 0.09), np.arange(-3, 3, 0.09))
    road["ground"] = np.c_[
        x.ravel(),
        110 + y.ravel(),
        (101.5 + 0.10 * x + 0.08 * y + 0.03 * (x > 0)).ravel(),
    ]
    road["test"] = np.zeros(x.size, dtype=bool)
    m = mesh(road)
    assert grid_steps(m)["max_longitudinal_change_m"] < 1e-8
    checks = borders(road, m)
    assert len(checks) == 1
    np.testing.assert_allclose(checks[0]["source_deltas_m"], 0.03, atol=1e-6)
    # An entire patch displaced by 3 cm still has shared indices but a bad step.
    m["vertices"][m["vertices"][:, 0] >= 15, 2] += 0.03
    with pytest.raises(ValueError, match="Abrupt"):
        grid_steps(m)
