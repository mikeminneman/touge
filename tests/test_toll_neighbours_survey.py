"""Roof refits and registration without reading any private archive."""

import numpy as np
import pytest
import shapely as sh

from integrations import toll_neighbours_survey as nbr


def test_clean_checkout_load_has_original_five_and_retains_canopy_separation():
    data = nbr.load()
    assert tuple(data["roofs"]) == nbr.IDS
    assert sum(r["fit"]["n"] for r in data["roofs"].values()) == 24151
    for item in nbr.anchors():
        record = data["roofs"][item["id"]]
        site = record["site"]
        assert record["original"] == item
        assert item["guide_m"] == data["sites"][site]["guide_anchor_m"]
        ring = nbr.outline(item)
        assert np.allclose(ring, record["outline_uv_m"], rtol=0, atol=1e-6)
        canopy = sh.box(-8, -10, 9, 9) if site == "hakone" else sh.box(-6, -6, 6, 15)
        assert sh.Polygon(ring).distance(canopy) > 4
        assert len(record["flight_strips"]) >= 2
        assert record["fit"]["p95_abs_m"] < 0.06
        assert record["fit"]["median_abs_m"] < record["prior_fit"]["median_abs_m"]
        assert record["original_plane_inliers_in_placed_outline"] == item["inliers"] + (
            2 if item["id"] == "N1" else 0
        )
        if item["slopes"][0]:
            ridge = np.array(record["ridge_uvz_m"])
            np.testing.assert_allclose(
                nbr.roof_z(record, ridge[:, :2]), ridge[:, 2], atol=2e-5, rtol=0
            )
            assert sh.dwithin(
                sh.Polygon(ring).boundary, sh.points(ridge[:, :2]), 1e-5
            ).all()
        else:
            assert record["ridge_uvz_m"] is None


@pytest.mark.parametrize("id_", ["N1", "N2", "S1", "S2", "S3"])
def test_synthetic_rotated_roof_recovery_with_outliers(id_):
    item = next(i for i in nbr.anchors() if i["id"] == id_)
    ring = nbr.outline(item)
    u, v = np.meshgrid(
        *(np.linspace(a, b, 48) for a, b in zip(ring.min(0), ring.max(0), strict=True))
    )
    inside = sh.contains_xy(sh.Polygon(ring), u, v)
    uv = np.column_stack([u[inside], v[inside]])
    gable = item["slopes"][0] > 0
    model = {
        "center_uv_m": item["centre"],
        "yaw_deg": item["angle_deg"] + (0.32 if gable else 0),
        "z0_m": item["top_z_m"] - 0.02,
        "slope_x_lo": 0.32 if gable else -0.003,
        "slope_x_hi": -0.28 if gable else -0.003,
        "slope_y": 0.002,
    }
    heights = nbr.roof_z(model, uv)
    noisy = heights.copy()
    noisy[::25] += 0.15
    result = nbr.fit_panel(item, np.column_stack([uv, noisy]))
    assert np.max(abs(nbr.roof_z(result, uv) - heights)) < 0.003
    assert result["yaw_deg"] == pytest.approx(model["yaw_deg"], abs=0.02)
    grid = uv[:24].reshape(3, 8, 2)
    np.testing.assert_allclose(nbr.roof_z(model, grid), heights[:24].reshape(3, 8))


def test_cross_gable_fitted_across_approach_pitch():
    u, v = np.meshgrid(np.linspace(-46.9, -45.7, 18), np.linspace(12.8, 17.0, 44))
    h = 960.89 - 0.405 * abs(v - 14.87)
    cloud = np.column_stack([u.ravel(), v.ravel(), h.ravel(), np.ones((u.size, 2))])
    fit = nbr.cross_gable(cloud)
    np.testing.assert_allclose(fit["anchor_uvz_m"], [-46.0, 14.87, 960.89], atol=1e-5)
    assert fit["slope_v_lo"] == pytest.approx(0.405)
    assert fit["slope_v_hi"] == pytest.approx(-0.405)
    with pytest.raises(ValueError, match="Weak"):
        nbr.cross_gable(cloud[cloud[:, 1] < 14])


def test_missing_plane_or_wrong_class_fails():
    item = nbr.anchors()[1]
    u, v = np.meshgrid(np.linspace(-46, -43, 19), np.linspace(9, 17, 33))
    p = np.column_stack(
        [
            u.ravel(),
            v.ravel(),
            np.full(u.size, 960.0),
            np.full(u.size, 2),
            np.full(u.size, 141),
        ]
    )
    with pytest.raises(ValueError, match="Both pitches"):
        nbr.fit_panel(item, p)
    with pytest.raises(ValueError, match="Changed original LP support"):
        nbr.fit_roof(item, p)
    with pytest.raises(ValueError, match="Sparse"):
        nbr.returns(p, [-50, 8, 959], [-40, 18, 962])


def test_shifted_envelope_or_register_rejected(monkeypatch, tmp_path):
    changed = tmp_path / "landmarks.toml"
    changed.write_bytes(nbr.LANDMARKS.read_bytes().replace(b"-21.1", b"-21.9"))
    with monkeypatch.context() as patch:
        patch.setattr(nbr, "LANDMARKS", changed)
        with pytest.raises(ValueError, match="anchors"):
            nbr.load()
    replay = tmp_path / "changed.json"
    replay.write_bytes(nbr.REGISTER.read_bytes().replace(b"N1", b"Q1"))
    monkeypatch.setattr(nbr, "REGISTER", replay)
    with pytest.raises(ValueError, match="Changed neighbour register"):
        nbr.load()


def test_different_guide_axis_cannot_use_wrong_sheet():
    with pytest.raises(ValueError, match="Wrong neighbour sheet"):
        nbr.cloud("hakone", [46055, -90232], np.eye(2))
