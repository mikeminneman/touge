"""The foreground lip must keep bare cells, open views and the road clear."""

import numpy as np

from integrations.lakeside_lip import FOOT, RES, SIDE, contact, shade


def test_single_surface_or_no_contact():
    tri = np.array([[[0.0, 0.0, 1.0], [1.0, 0.0, 2.0], [0.0, 1.0, 2.0]]])
    root = np.array([0.2, 0.4])
    assert np.isclose(contact(root, tri), 1.6)
    assert contact(root + 1, tri) is None
    assert contact(root, np.vstack([tri, tri + [0, 0, 0.01]])) is None
    assert contact(root, tri * 0) is None


def test_shade_stops_at_unobserved_ground_and_road():
    soil = np.stack(np.indices((SIDE, SIDE)), axis=-1).reshape(-1, 2) + FOOT + 0.5
    ground = np.column_stack([soil, np.ones(len(soil)), np.full(len(soil), 2)])
    over = ground[soil[:, 0] > FOOT[0] + 24] + [0, 0, 8, -1]
    wood = np.vstack([ground, over, over, over])
    trial = shade(wood, np.array([FOOT + [35, 5]]))
    assert trial.shape == (RES, RES) and trial.dtype == np.uint8
    assert not trial[:4].any() and not trial[-4:].any()
    assert not trial[:, :80].any() and not trial[:70, 125:165].any()
    assert trial[160:200, 150:200].mean() > 50
    assert not shade(ground, np.array([FOOT])).any()
    assert np.array_equal(trial, shade(wood, np.array([FOOT + [35, 5]])))
