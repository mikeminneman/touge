"""Independent synthetic controls for width, shoulder limits, and edit replay."""

import json

import numpy as np
import pytest

from touge import cli, road, seams, survey, width


def fixture(n=121):
    s = np.arange(n) * 0.5
    return {
        "arc": s,
        "xy": np.c_[s, s * 0],
        "z": 100 - s * 0.08,
        "bank": s * 0 + 0.04,
        "crown": s * 0 - 0.003,
        "width": s * 0 + 6.0,
    }


def fake_power(y):
    """Asymmetric painted lines and a deliberately displaced centre stripe."""
    x = width.OFFSETS[None, :]
    return 750 + sum(
        2350 * np.exp(-0.5 * ((x - v) / 0.09) ** 2) for v in (y, y - 3.1, y + 3.4)
    )


def test_scenery_follows_registered_stripes_not_raw_paint_or_shoulders(tmp_path):
    r = fixture(41)
    r["xy"] += [43000, -84900]
    r.update(
        s=r["arc"],
        paint=np.zeros((41, 3, 2)),
        signal=np.zeros((41, 3)),
        center_support=np.ones(41),
        signal_lidar=np.tile([0, 1], (41, 1)),
        line=np.tile([3.1, 3.4], (41, 1)),
        edges=np.tile([4.0, 4.0], (41, 1)),
    )
    cli.export_markings(tmp_path, r)
    features = json.loads((tmp_path / "markings.geojson").read_bytes())["features"]
    for feature, y, score in zip(features, [-3.1, 0, 3.4], [0, 1, 1], strict=True):
        coords = np.asarray(feature["geometry"]["coordinates"])
        xy = np.column_stack(survey.FWD.transform(*coords.T))
        np.testing.assert_allclose(xy, r["xy"] + [0, y], atol=0.001, rtol=0)
        assert "intensity" in feature["properties"]["source"]
        assert feature["properties"]["confidence"] == score


def test_registration_then_stripe_width_without_external_scale():
    r = fixture()
    phase = np.linspace(-0.65, 1.25, len(r["arc"]))[:, None]
    shift, q = width.center_shift({"power": fake_power(phase)})
    assert np.all(q > 0.5)
    np.testing.assert_allclose(shift, phase[:, 0], atol=0.09)
    r["signal"] = np.ones((len(shift), 3))
    r["paint"] = r["xy"][:, None] + np.array([[0, -3.25], [0, 0], [0, 3.25]])
    o = {
        "power": fake_power(phase - shift[:, None]),
        "residual": np.zeros((len(shift), 121)),
        "raw": np.full((len(shift), 2), 3.25),
    }
    a = width.stripes(r, o)
    assert np.all(a["strength"] > 0.2)
    assert np.max(abs(a["line"].sum(axis=1) - 6.5)) < 0.20
    np.testing.assert_allclose(a["line"][:, 0], 3.1, atol=0.1)
    np.testing.assert_allclose(a["line"][:, 1], 3.4, atol=0.1)


def test_unlit_gap_and_broad_verge_do_not_create_false_stripe():
    p = np.ones((20, 121)) * 750
    p[:, 95:] = 2300
    p[:5, 20:87] = np.nan
    assert not width.contrast(p).any()
    shift, quality = width.center_shift({"power": p})
    assert np.all(shift == 0) and np.all(quality == 0)


def test_lip_and_drain_are_upper_bounds_for_auto_mesh():
    line = np.full((121, 2), 3.05)
    features = {k: np.full_like(line, np.nan) for k in ("pavement", "barrier", "drain")}
    features["pavement"][:, 1] = 3.85
    features["support"] = np.isfinite(features["pavement"]).astype(float)
    features["drain"][65:75, 1] = 3.55
    features["barrier"][80, 1] = 3.60
    auto = width.limits(line, features)
    np.testing.assert_allclose(auto[:, 0], line[:, 0])
    assert np.all(auto[65:75, 1] <= 3.4 + 1e-9)
    assert auto[80, 1] <= 3.45 + 1e-9
    assert auto[20, 1] == pytest.approx(3.75, abs=0.02)
    features["barrier"][75, 1] = 1.7
    with pytest.raises(ValueError, match="Obstruction"):
        width.limits(line, features)


def correction(r, **fields):
    anchor = {
        "side": "left",
        "s": 20.0,
        "distance": 3.4,
        "radius": 5.0,
        "note": "chosen at lip",
    } | fields
    return {
        "version": 1,
        "frame": width.frame_id(r),
        "project": "demo",
        "anchors": [anchor],
    }


def apply(r, patch):
    return width.apply_anchors(
        r["arc"], np.full((len(r["arc"]), 2), 3.0), patch, "demo", width.frame_id(r)
    )


def test_edit_changes_only_selected_edge_and_preserves_surface(tmp_path):
    r = fixture()
    patch = correction(r)
    path = tmp_path / "demo.width.json"
    path.write_text(json.dumps(patch))
    edges = apply(r, patch)
    np.testing.assert_array_equal(edges, apply(r, json.loads(path.read_bytes())))
    assert np.all(edges[:, 0] == 3)
    assert edges[40, 1] == 3.4 and edges[45, 1] == pytest.approx(3.2)
    assert np.all(edges[50:, 1] == 3)
    r.update(edges=edges, width=edges.sum(axis=1))
    m = road.mesh(r)
    grid = m["vertices"].reshape(len(m["station"]), -1, 3) + m["origin"]
    i = abs(m["station"] - 20).argmin()
    np.testing.assert_allclose(grid[i, [0, -1], 1], [-3.0, 3.4])
    x, y, z = grid.transpose(2, 0, 1)
    np.testing.assert_allclose(z, 100 - x * 0.08 + y * 0.04 - 0.003 * y**2, atol=1e-7)
    np.testing.assert_allclose((z[:, -1] - z[:, 0]) / m["widths"], m["bank"])
    seams.grid_steps(m)
    r["xy"][0, 1] += 0.5
    with pytest.raises(ValueError, match="frame"):
        apply(r, patch)


@pytest.mark.parametrize(
    "field,value",
    [
        ("distance", float("nan")),
        ("distance", 6.1),
        ("radius", 0),
        ("radius", True),
        ("side", "both"),
        ("note", 15),
        ("s", -1),
        ("s", 65),
    ],
)
def test_reject_bad_anchors(field, value):
    r = fixture()
    with pytest.raises(ValueError):
        apply(r, correction(r, **{field: value}))


def test_conflicting_edits_and_review_interval_coverage():
    r = fixture()
    p = correction(r)
    p["anchors"] += correction(r, s=23.5)["anchors"]
    with pytest.raises(ValueError, match="larger radius"):
        apply(r, p)
    np.testing.assert_array_equal(
        width.intervals([1, 1, 0, 1, 0, 1]), [[0, 2], [3, 4], [5, 6]]
    )
