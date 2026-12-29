"""No native data is required to verify the placement math and guardrails."""

import math

import numpy as np
import pytest
from shapely.geometry import box

from integrations import event_plan as plan


class Surface:
    def sample(self, points):
        return 995.75 + points[..., 0] * 0.035 + points[..., 1] * 0.055


def test_angled_bay_suspension_proxies_follow_the_same_surface():
    yaw = plan.assets.heading("security_car", 19.205)
    rot = plan._orient(yaw, [0.035, 0.055])
    pos, spread = plan._position(Surface(), np.zeros(2), "security_car", rot, False)
    assert spread < 1e-10
    assert abs(pos[1] - 995.76) < 0.001
    assert np.allclose(
        rot.apply([0, 1, 0]) * np.linalg.norm([-0.035, 1, 0.055]), [-0.035, 1, 0.055]
    )
    assert np.linalg.det(rot.as_matrix()) == pytest.approx(1)


def test_rounded_slope_does_not_excuse_unseated_wheels():
    with pytest.raises(ValueError, match="ground varies"):
        plan._position(
            Surface(), np.zeros(2), "security_car", plan._orient(0, (0, 0)), False
        )


def test_contact_is_checked_even_when_wider_area_is_level():
    class Sample:
        def reference(self, *a, pad=0):
            return {"ok": bool(pad), "reasons": ["slope"]}

    with pytest.raises(ValueError, match="contact rejected"):
        plan._site(Sample(), "layby", 0, ["rin_pockets", 0, 1, 180])


@pytest.mark.parametrize("shift", [0, 1, 1.03])
def test_occupied_sites_fail(shift):
    occupied = {"desk": box(0, 0, 1, 1)}
    with pytest.raises(ValueError, match="too close"):
        plan._separation(occupied, box(shift, 0, shift + 1, 1), "crew")
    assert list(occupied) == ["desk"]


def test_tables_and_people_use_the_same_local_yaw():
    rot = plan._orient(math.pi / 2, [0, 0])
    assert np.allclose(rot.apply([0, 0, 1]), [1, 0, 0])
    assert np.allclose(rot.apply([0, 1, 0]), [0, 1, 0])
