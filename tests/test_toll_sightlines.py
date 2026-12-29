import numpy as np
import pytest

from integrations import toll_sightlines as sight

BASE = np.array([43165.0, -82567.0, 958.4])


def path(_name):
    # Use distinct station and guide axes with a mild slope and camber.
    s = np.arange(-74, 75, dtype=float)
    return (
        BASE + np.column_stack([s, s * 0, 0.012 * s]),
        749 + 1.08 * s,
        s * 0 - 0.015,
        s * 0 + 0.006,
    )


def panel(bottom, top):
    corners = BASE + np.array(
        [[0, -1, bottom], [0, 1, bottom], [0, 1, top], [0, -1, top]]
    )
    return corners[[[0, 1, 2], [0, 2, 3]]]


def test_segment_winding_shared_seam_and_coplanar_hits():
    faces = sight.Segments(np.vstack([panel(0, 2), panel(0, 2) + [2, 0, 0]]))
    a, b = BASE + [-4, 0, 1], BASE + [4, 0, 1]
    assert faces.first(a, b)[1] == pytest.approx(4)
    assert faces.first(b, a)[1] == pytest.approx(2)
    assert faces.first(a, a + [1, 0, 0]) is None
    assert faces.first(a + [0, 0, 2], b + [0, 0, 2]) is None
    assert faces.first(BASE + [0, -2, 1], BASE + [0, 2, 1])[1] == pytest.approx(1)
    assert faces.first(BASE + [0, -2, 3], BASE + [0, 0, 3]) is None


def test_registered_path_uses_arc_distance_and_crossfall():
    sample, guides = sight.sample_path(749, path("hakone"))
    np.testing.assert_allclose(
        sample([10], 0.03, 0.65)[0],
        BASE + [10, 0.65, 0.12 + 0.03 - 0.015 * 0.65 + 0.006 * 0.65**2],
    )
    np.testing.assert_allclose(guides, 749 + 1.08 * sight.POSITIONS)
    with pytest.raises(ValueError, match="Incomplete view path"):
        sight.sample_path(749, tuple(a[:90] for a in path("hakone")))


@pytest.mark.parametrize(
    ("low", "high", "driver", "replay"),
    [(4.0, 5.0, False, False), (0.1, 1.2, True, False), (1.8, 2.3, False, True)],
)
def test_both_approaches_with_separate_camera_occlusions(
    monkeypatch, low, high, driver, replay
):
    monkeypatch.setattr(sight, "registered_path", path)
    results = sight.audit("hakone", panel(low, high))
    assert results["driver_rays"] == 2538 and results["replay_rays"] == 282
    assert results["clear"] == (not (driver or replay))
    assert bool(results["examples"]) == (driver or replay)
    for direction in ("forward", "reverse"):
        sample = results["directions"][direction]
        assert bool(sample["driver_blocked"]) == driver
        assert bool(sample["replay_blocked"]) == replay


def test_reject_bad_faces_and_frame(monkeypatch):
    monkeypatch.setattr(sight, "registered_path", path)
    with pytest.raises(ValueError, match="Wrong site"):
        sight.audit("hakone", panel(0, 1) - BASE)
    with pytest.raises(ValueError, match="Degenerate"):
        sight.audit("hakone", np.zeros((1, 3, 3)))
    with pytest.raises(ValueError, match="finite"):
        sight.audit("hakone", panel(np.nan, 1))


def test_reject_changed_archive_and_unknown_site(monkeypatch):
    monkeypatch.setattr(sight, "sha", lambda f: "changed")
    with pytest.raises(ValueError, match="Unregistered B43"):
        sight.audit("minami", panel(0, 2))
    with pytest.raises(ValueError, match="Unknown toll"):
        sight.audit("kojiri", panel(0, 2))
