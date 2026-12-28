import numpy as np

from touge.cli import reverse_mesh
from touge.road import mesh


def test_reversal_flips_the_banks_and_keeps_mesh_winding():
    s = np.linspace(0, 120, 121)
    m = mesh(
        {
            "arc": s,
            "xy": np.c_[s, 0 * s],
            "width": 6 + 0.01 * s,
            "z": 100 - 0.07 * s,
            "bank": 0.025 + 0 * s,
            "crown": -0.002 + 0 * s,
        }
    )
    rev = reverse_mesh(m)
    assert np.allclose(rev["centerline"], m["centerline"][::-1])
    assert np.allclose(rev["grade"], 0.07)
    assert np.allclose(rev["bank"], -0.025)
    a, b, c = rev["vertices"][rev["faces"].T]
    assert np.all(np.cross(b - a, c - a)[:, 2] > 0)
    for k, v in reverse_mesh(rev).items():
        np.testing.assert_allclose(v, m[k])
