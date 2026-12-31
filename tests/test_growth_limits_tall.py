"""Synthetic negative checks for the two higher bank proposals."""

import numpy as np
import pytest

from integrations import growth_limits_tall as tall
from integrations import growth_limits_tall_sites as source


def test_third_height_needs_own_repeated_returns_and_ground():
    # One well supported metre, a neighbouring roof with no soil, and one lone high point.
    z = np.array(
        [10] * 5 + [11.2, 11.6, 11.7, 12.2, 14, 16] + [13] * 7 + [10] * 5 + [30]
    )
    group = np.repeat([0, 1, 2], [11, 7, 6])
    classes = np.where(z == 10, 2, 1)
    top, count, above = source.meter(np.zeros((3, 2)), group, np.c_[z, z, z], classes)
    assert top.tolist() == pytest.approx([2.2, 0, 0])
    assert count.tolist() == [5, 0, 5]
    assert above[2] == 1


def test_distant_large_prior_can_veto_even_if_nearest_is_small():
    prior = np.array([[0.0, 0.0, 0.19], [0.7, 0.0, 0.79]])
    good, dist = source.avoid(np.array([[0.21, 0.0], [-0.22, 0.0]]), prior)
    assert dist.tolist() == pytest.approx([0.21, 0.22])
    assert good.tolist() == [False, True]


def test_no_tall_authority_for_flat_roof_or_isolated_meter():
    rng = np.random.default_rng(917)
    e, n = tall.field.control.ORIGIN[:2]
    centre = np.array([0.5 - e, 0.5 - n])
    xy = rng.uniform(-1.55, 1.55, (1350, 2)) + centre
    floor = np.c_[xy, np.full(len(xy), 23.0)]
    canopy = floor.copy()
    canopy[:, 2] += rng.uniform(1.5, 3.5, len(xy))

    def supported(upper):
        labels = np.r_[np.full(len(floor), 2), np.full(len(upper), 1)]
        return source.strong(
            centre[None], np.array([[23.0, 0.0, 0.0, 1.0]]), np.r_[floor, upper], labels
        )[0][0]

    assert supported(canopy)
    assert not supported(floor + [0, 0, 2.7])
    assert not supported(canopy[(abs(xy - centre) < 0.49).all(1)])


def test_old_tollbank_file_is_retained(tmp_path):
    dest = tmp_path / "tollbank.jsonl"
    dest.write_bytes(b"saved")
    with pytest.raises(ValueError, match="Refusing to replace"):
        tall.generate(tmp_path)
    assert dest.read_bytes() == b"saved"
