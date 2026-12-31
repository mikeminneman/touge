"""Browser-space review on a synthetic straight and gradient."""

import numpy as np
import pytest

from integrations import growth_bend_review as bend


@pytest.fixture
def path():
    g = np.linspace(0, 100, 201)
    return np.c_[g, g, g * 0, g * 0.03, g - 10, g * 0]


def test_browser_eye_follows_timed_station_and_tangent(path):
    eye = bend.eye(path, 10.0, -1.45, 1.4)
    assert np.allclose(eye, [20.0, 1.45, bend.view.control.ORIGIN[2] + 2.0])
    turned = path.copy()
    turned[:, 1:3] = path[:, [2, 1]]
    assert np.allclose(bend.eye(turned, 10.0, 1.45, 1.4), [1.45, 20, eye[2]])


def test_sweep_samples_around_the_seat_through_the_last_half_metre(path):
    probes = bend.rays(path, (10,))
    assert probes.shape == (9 * 3 * 2 * 62, 2, 3)
    distance = probes[:, 1, 0] - probes[:, 0, 0]
    assert set(np.unique(probes[:, 0, 0])) == set(np.arange(18, 22.1, 0.5))
    assert set(np.unique(probes[:, 1, 1])) == {-1.45, 0.0, 1.45}
    assert (distance.min(), distance.max()) == (10.0, 40.5)
    assert np.allclose(probes[:, 0, 1], 1.45)
    assert np.isfinite(probes).all()
