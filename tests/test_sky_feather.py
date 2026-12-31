import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from integrations import sky_feather as f
from integrations import sky_feather_view as view


def test_pressed_height_and_cutout_bound_every_sample():
    scales = np.linspace(0.12, 1.61, 256)
    power = f.strength(scales)
    assert np.all(power[scales <= 0.46] == 1)
    assert np.all(power[scales >= 1.01] == 0)
    assert np.all(np.diff(power) <= 0)
    uv = np.column_stack((scales - 0.05, 1 - scales))
    xy = np.column_stack((np.sin(scales * 7), np.cos(scales * 9)))
    opacity = np.arange(256)[:, None] / 255
    x = f.coverage(opacity, xy, uv, power)
    assert np.all((x >= 0) & (x <= opacity))
    assert np.all(x[:, scales >= 1.01] == opacity)
    assert not np.any(x[0])
    assert np.all(f.coverage(opacity, xy * 0, uv, power) == opacity)
    # Same clamp in the .1 shadow test and .155 single-sample colour pass.
    for k in (0.1, 0.155):
        assert np.all((x >= k) <= (opacity >= k))
        assert np.any((x < k) & (opacity >= k))


def test_model_south_axis_and_unknown_terrain():
    a = np.zeros(3, dtype=[("q", "f8", 4)])
    a["q"] = Rotation.from_euler("x", [[0], [-45], [0]], degrees=True).as_quat()
    terrain = np.array([[0.0, 0, 1, 0], [0, 0, 1, 0], [0, np.nan, 0, 0]])
    assert np.allclose(
        f.inclination(a, terrain), [45.0, 0, np.nan], atol=1e-5, equal_nan=True
    )


def test_report_does_not_lose_unsupported_or_frozen_mats():
    roots = np.zeros(4, dtype=[("size", "f4", 5)])
    roots["size"][:, 2] = [0.2, 0.4, 1.31, 0.24]
    x = np.zeros((4, 9))
    x[:, 2:4] = [[-0.01, 0.1], [-0.01, np.nan], [-0.01, -0.01], [0.1, 0.2]]
    x[1, 7] = 1
    out = f.summary(roots, np.array([False, False, False, True]), x)
    assert (out["eligible"], out["pinned"]) == (2, 1)
    assert out["treated"]["unknown_base"] == out["treated"]["unknown_corner"] == 1
    assert out["treated"]["any_exposed_base"] == 1
    assert out["treated"]["all_bases_above"] == 0
    assert out["all"]["all_bases_above"] == 1


def test_replay_is_bound_to_two_registered_models_and_camera_sequence():
    source = view.instrument()
    assert "kind is 10 or 12" in source and "s.Seed>=0" in source
    assert "Q.Lerp(a.Local,b.Local,w)" in source
    assert "if(d<=filtered[i])continue;" in source
    assert "if(Feather(local,st)>.5f)continue;" in source
    assert ">=40;" in source
    keys = (
        "m yaw visible eligible changed blank ground bank road new_mask other_changed"
    )
    d = np.zeros(816, dtype=[(k, int) for k in keys.split()])
    d["m"] = np.repeat(np.arange(0, 13600, 50), 3)
    d["yaw"] = np.tile([-31, 0, 31], 272)
    view.validate(d)
    for key in ("new_mask", "other_changed", "blank", "road", "m", "yaw"):
        s = d.copy()
        s[key][-1] += 1
        with pytest.raises(ValueError):
            view.validate(s)
