import numpy as np
import pytest

from integrations import sky_meadow as s
from integrations import sky_meadow_view as views


def test_two_sides_and_three_distinct_reserves():
    assert sum(views.eligible(m) for m in range(0, 13597, 50)) * 2 == 384
    assert all(
        not views.eligible(m) for m in (0, 700, 4000, 4800, 7000, 13050, 13150, 13200)
    )
    a = np.array([(0, -700), (0, -2800), (0, -4750), (3168, -8420), (3420, -8420)])
    assert not s.area(a).any()
    b = np.array([(0, -780), (0, -2700), (0, -4830), (3100, -8420), (3500, -8420)])
    assert np.all(s.area(b) == 1)


def test_no_abrupt_transition_at_a_packet_or_reserve_boundary():
    p = np.array(
        [
            [128.0, -1024.0],
            [640.0, -4750.0],
            [3300.0, -8400.0],
            [3168.0, -8350.0],
            [3420.0, -8400.0],
        ]
    )
    for dx in ([1e-6, 0], [0, 1e-6]):
        for f in (s.area, s.pattern):
            assert np.max(np.abs(f(p + dx) - f(p - dx))) < 3e-6


def test_zero_contrast_mask_shifts_and_highlights():
    x = np.zeros((3, 4, 3), dtype=np.uint8)
    x[0, 0] = [58, 64, 47]
    x[2, 2] = [255, 255, 255]
    y = x.copy()
    y[0, 0] = [67, 64, 47]
    y[2, 2] = 0
    mask = np.zeros((3, 4), bool)
    assert s.colours(x, y, mask) == {"n": 0}
    mask[0, 0] = True
    q = s.colours(x, y, mask)
    assert q["before"][2] == -6 and q["after"][2] == 3 and q["maximum"] == 9
    assert s.colours(x, x, mask)["changed"] == 0
    with pytest.raises(ValueError, match="Mismatched"):
        s.colours(x, y, mask.T)


def test_one_owner_for_each_first_hit_and_every_retained_tuft():
    code = views.instrument()
    assert code.count("filtered[i]=d;") == 1 and "normalOwners[i]=nowHere;" in code
    assert "if(slot==-31&&d>cover[i])tuftOwners[i]=nowHere;" in code
    assert "extra?tuftOwners[i]:normalOwners[i]" in code
    assert "owner.Seed<0" in code


@pytest.mark.skipif(
    not (s.LAB / "probe/meadow.csv").exists(), reason="Private camera suite is absent"
)
def test_registered_meadow_model_census():
    result = s.census()
    assert result["all"] == 384 and result["with_model"] == 372
    assert result["ranked"]["low"][0] == ("8100L", 67504)
    assert result["ranked"]["bamboo"][0] == ("2700L", 57869)
    assert result["poses"]["11450L"]["m26"] == 18011
