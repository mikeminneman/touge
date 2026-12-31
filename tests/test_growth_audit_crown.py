"""Checks for the separate Minami study and midpoint transfer."""

import numpy as np
import pytest

from integrations import growth_audit_crown as c
from integrations import growth_audit_interleave as shifted


def test_overlapping_surfaces_do_not_invent_continuity():
    assert c.union([(4, 7), (1, 4), (3, 6), (10, 11)]) == [(1, 7), (10, 11)]
    assert c.union([(1, 7), (7.001, 11)]) == [(1, 7), (7.001, 11)]
    assert c.shared([[(1, 7), (8, 12)], [(3, 10)]]) == [(3, 7), (8, 10)]
    assert not c.shared([[(1, 7)], [], [(2, 5)]])


def test_above_only_surface_cannot_be_a_facing_ascent():
    faces = np.array([(0, 1, 7, 10, 20, 1, 2), (1, 2, 1, 10, 20, 0, 1)], dtype=c.FACES)
    first, spans = c.spans(faces, 0.5, 2)
    assert first.tolist() == [1e9, 15]
    assert spans == [[], [(15, 20)]]


def test_seventeen_offsets_require_a_common_supported_length():
    soil = np.array([(n, 1, n, 10, 30, 0.0, 1.0) for n in range(17)], dtype=c.FACES)
    empty = np.empty(0, c.FACES)
    faces = [soil, empty, empty]
    _, data = c.profile(faces, [123], 0.5)
    assert data[0].tolist() == pytest.approx([20, 30, 10])
    soil["lo"][3] += 1
    soil["hi"][3] += 1
    _, data = c.profile(faces, [123], 0.5)
    assert data[0].tolist() == pytest.approx([21, 30, 10])
    soil["z0"][16] = 0.8
    _, data = c.profile(faces, [123], 0.5)
    assert data[0].tolist() == [0, 0, 0]


def test_interleaved_lattice_does_not_mix_sides():
    q = np.zeros((3, 2, 3, 2))
    q[:, :, :, 0] = np.arange(3)[:, None, None]
    q[:, 0, :, 1] = [4, 4.5, 5]
    q[:, 1, :, 1] = [-3, -3.5, -4]
    s = shifted.midpoints(q)
    assert s.shape == (2, 2, 2, 2)
    assert s[0, 0, 0].tolist() == [0.5, 4.25]
    assert s[1, 1, 1].tolist() == [1.5, -3.75]
    q[0, 0, 1, 0] = np.nan
    with pytest.raises(ValueError, match="edge coordinates"):
        shifted.midpoints(q)
