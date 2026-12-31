"""Synthetic edge, replay and provenance checks for the local V4 study."""

import numpy as np
import pytest

from integrations import sky_horizon_v4 as v4


def masks():
    x = np.zeros((4, 2, 16), "<u2")
    x[1, 0, 8] = 16
    return x, np.zeros_like(x)


def test_buffer_clips_at_both_signed_tile_edges_and_preserves_the_source_mask():
    v3, extra = masks()
    extra[0, 0, 0] = 1
    extra[3, 1, 15] = 32768
    before = (v3.tobytes(), extra.tobytes())
    visible = v4.combine(v3, extra, [])
    assert np.array_equal(visible[0, 0, :2], [3, 3])
    assert np.array_equal(visible[3, 1, -2:], [49152, 49152])
    assert np.count_nonzero(visible) == 5
    assert not (v3 & ~visible).any()
    assert (v3.tobytes(), extra.tobytes()) == before


def test_angular_evidence_stays_in_band_and_each_direct_ray_gets_one_neighbour():
    v3, extra = masks()
    extra[1, 0, 12] = 4
    out = v4.combine(v3, extra, [(0, 1, 0), (3, 1, 255)])
    assert np.array_equal(out[1, 0, 11:14], [14] * 3)
    assert np.count_nonzero(out[:, 0]) == 4
    assert np.array_equal(out[:2, 1, :2], np.full((2, 2), 3))
    assert np.array_equal(out[2:, 1, -2:], np.full((2, 2), 49152))
    assert np.count_nonzero(out[:, 1]) == 8


@pytest.mark.parametrize(
    "address", [(-1, 1, 0), (4, 0, 2), (1, 2, 3), (1, 0, -1), (1, 1, 256)]
)
def test_malformed_coverage_address_cannot_wrap(address):
    original, extra = masks()
    with pytest.raises(ValueError, match="Wrong ray address"):
        v4.combine(original, extra, [address])


def test_changed_lattice_and_lost_prior_groups_fail_registration():
    original, extra = masks()
    for invalid in [extra.astype("<u4"), extra[:, :, :15], extra[:1]]:
        with pytest.raises(ValueError, match="Unexpected coverage mask"):
            v4.combine(original, invalid, [])
    with pytest.raises(ValueError, match="Lost an existing"):
        v4.encode(None, None, None, original, extra)
    with pytest.raises(ValueError, match="Unregistered"):
        v4.encode(None, None, None, original, original)


def test_earlier_holdouts_cannot_be_claimed_as_validation(tmp_path):
    assert sum(len(xs) for rows in v4.WATCH.values() for xs in rows.values()) == 71
    for seed in [*v4.WATCH, -1]:
        with pytest.raises(ValueError, match="independent"):
            v4.audit(
                tmp_path / "must-not-exist",
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                seed,
            )
    assert not (tmp_path / "must-not-exist").exists()


def test_physical_ray_must_hit_the_nearest_distant_local_soil(monkeypatch):
    desc = {"id": "0_17", "box": [0, 2200, 0, 16, 2200, 16]}
    xyz = np.array([[0, 2200, 0], [15, 2200, 0], [0, 2200, 15]], "<f4")
    faces = np.array([[0, 1, 2]], "<u4")

    def parts(d, raw):
        yield [1, 3, 3, *d["box"]], xyz, faces, None

    monkeypatch.setattr(v4.h, "parts", parts)
    monkeypatch.setattr(v4.h.trace, "packet", lambda d: b"")
    direction = np.array([[0, 1, 0]], float)
    good = [(np.array([2, 0, 1]), direction, 7)]
    assert v4.nearest([desc], good) == [(7, 0, 48)]
    for eye in [[14, 0, 14], [1, 1700, 1], [1, 2300, 1]]:
        with pytest.raises(ValueError, match="distant"):
            v4.nearest([desc], [(np.array(eye), direction, 7)])
    with pytest.raises(ValueError, match="distant"):
        v4.nearest([{**desc, "id": "sky"}], good)
