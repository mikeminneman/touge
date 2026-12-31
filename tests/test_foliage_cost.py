"""Small, local driver projections. No archive, game or measured route required."""

import json
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from integrations import foliage_cost as cost
from integrations import foliage_cost_options as options
from integrations import foliage_cost_view as visual
from integrations import foliage_native_mat as mat


def test_mat_distance_defaults_and_independent_override(tmp_path, monkeypatch):
    monkeypatch.setattr(mat.grass, "WORK", tmp_path)
    path = tmp_path / "field.jsonl"
    path.write_text("[]\n", encoding="utf8")
    raw = {"name": "weave", "file": str(path), "sha256": mat.grass.digest(path)}
    (defaults,) = mat.layers([raw])
    assert defaults["cull_cm"]["touge_mat_straw"] == [7000, 10500]
    assert defaults["cull_cm"]["touge_hedge_bamboo"] == [14000, 20500]
    controls = {"mat": [42, 81], "touge_mat_leaf": [48, 85]}
    (item,) = mat.layers([{**raw, "cull_m": controls}])
    assert controls == {"mat": [42, 81], "touge_mat_leaf": [48, 85]}
    assert item["cull_cm"]["touge_mat_leaf"] == [4800, 8500]
    assert item["cull_cm"]["touge_mat_skirt"] == [4200, 8100]
    with pytest.raises(ValueError):
        mat.layers([{**raw, "cull_m": {"mat": [82, 80]}}])


def test_two_sided_bins_and_unit_length():
    samples = visual.directions()
    np.testing.assert_allclose(np.linalg.norm(samples, axis=1), 1.0)
    for scale in (1, 5, -3):
        np.testing.assert_array_equal(
            visual.bins(samples * scale), np.arange(len(samples))
        )


def test_alpha_threshold_and_angular_card_area(tmp_path):
    root = tmp_path / "Model"
    root.mkdir()
    item = {
        "pos": [[0, 0, 0], [100, 0, 0], [0, 100, 0]],
        "uv": [[0, 0], [1, 0], [0, 1]],
        "indices": [0, 1, 2],
    }
    (root / "grass-0.json").write_text(json.dumps(item), encoding="utf8")
    for alpha, expected in ((25, 0.0), (26, 1.0)):
        Image.new("RGBA", (8, 8), (12, 13, 14, alpha)).save(
            tmp_path / "color.dds", format="PNG"
        )
        table, info = visual.card_table(
            {"m": root}, {"m": {"lods": [{"triangles": 1}]}}
        )
        assert info["m"] == [{"area_m2": 0.5, "masked_fraction": expected}]
        i = visual.bins(np.array([[0.0, 0.0, 1.0]]))[0]
        assert table[0, 0, i, 0] == pytest.approx(0.5, abs=0.002)
        assert table[0, 0, i, 1] == pytest.approx(expected * 0.5, abs=0.002)


def test_horizontal_angle_and_timing():
    axis = np.zeros((12, 10))
    axis[:, 0] = np.arange(len(axis)) + 0.5
    axis[:, 2] = axis[:, 0] * 0.99 - 250
    axis[:, 3] = np.arange(len(axis))
    address, eyes, poses = visual.cameras(axis, 5)
    np.testing.assert_allclose(address[:, 0], [0.5, 5.5, 10.5])
    np.testing.assert_allclose(address[:, 1], address[:, 0] * 0.99 - 250)
    np.testing.assert_allclose(eyes[:, 2], 1.33)
    np.testing.assert_allclose(poses[0] @ poses[0].T, np.eye(3), atol=1e-10)
    assert poses[0, 0, 1] < 0 and poses[0, 2, 2] < 0


def test_stage_rotation_and_scale():
    obj = {"origin_m": [0, 1, 0], "radius_m": 1.25}
    row = ["a", "leaf", 120, 900, 80, 0, 0, 0, 1, 1, 2, 3]
    field = {"metres": 32, "cull_cm": {"leaf": [1000, 2200]}, "name": "weave"}
    group = cost._group(field, [row], {"leaf": obj}, None, 5)
    np.testing.assert_allclose(group["centre"], [[120, -80, 902]])
    np.testing.assert_allclose(group["radius"], [3.75])
    np.testing.assert_allclose(group["volume"], [6])
    np.testing.assert_allclose(group["inverse"][0], np.diag([1, -1 / 3, 1 / 2]))
    assert group["parts"].tolist() == [5]


def test_fov_sensitivity_and_backface_rejection():
    axis = np.zeros((2, 10))
    axis[1, 3] = 1
    centres = np.array([[10, 2, 1], [10, -7, 1], [-2, -1, 1], [20, 0, 1]], float)
    data = SimpleNamespace(
        centre=centres,
        radius=np.full(4, 0.1),
        model=np.zeros(4, int),
        layer=np.zeros(4, int),
        layers=["test"],
        cull=np.tile([10, 15], (4, 1)),
        inverse=np.tile(np.eye(3), (4, 1, 1)),
        volume=np.ones(4),
        parts=np.zeros(4, int),
        nparts=1,
        tris=np.array([[10, 6, 2, 0]]),
        authored=np.ones(1, bool),
        thresholds=np.array([[0.025, 0.01, 0]]),
    )
    lookup = np.ones((1, 4, 3 * visual.RES**2, 2))
    lookup[..., 1] *= 0.25
    _, result = visual.project(data, axis, lookup)
    assert result.shape == (1, 3, 2, 1, len(visual.COLUMNS))
    assert result[0, 0, :, 0, 0].tolist() == [1.0, 0.0]
    assert result[0, 1, :, 0, 0].tolist() == [1.0, 1.0]
    assert result[0, 0, 0, 0, 2] == 10
    assert result[0, 2, 0, 0, 2] == 6
    np.testing.assert_allclose(result[..., 5] * 0.25, result[..., 6])
    assert result[..., 7].sum() == 0


def test_nominal_lod_boundary():
    ss = np.array([0.43, 0.105, 0.104, 0.043, 0.042])
    levels = visual.lod_index(ss, np.tile([0.105, 0.043, 0], (len(ss), 1)))
    np.testing.assert_array_equal(levels, [0, 0, 1, 1, 2])


def test_profile_alternatives_preserve_anchors():
    fields = [{"name": x} for x in ("near", "carpet", "skirt", "middle")]
    groups = cost.preview_groups(fields)
    assert groups["control"] == [0]
    assert groups["preview"] == [0, 1, 2, 3, 4]
    assert groups["without_mats"] == [0, 1, 4]
    assert groups["without_carpet"] == [0, 1, 3, 4]


def test_draw_distance_preview_is_immutable():
    group = {"parts": [0, 1], "cull": np.asarray([[70, 105], [70, 105]])}
    assert options._rerange(group, (40, 65)).tolist() == [[40, 65], [40, 65]]
    for pair in ((-1, 2), (105, 105), (70, 106)):
        with pytest.raises(ValueError):
            options._rerange(group, pair)
    assert group["cull"].tolist() == [[70, 105], [70, 105]]


def test_stress_station_matches_the_projected_side():
    address = np.array([[0, -250], [5, -245], [10, -240]])
    raw = np.zeros((3, len(visual.FOVS), 2, 1, len(visual.COLUMNS)))
    raw[1, 1, 0, 0, 2] = 300
    raw[1, 1, 1, 0, 2] = 200
    raw[2, 1, 0, 0, 2] = 499
    report = cost._summarize(address, raw)["81"]["triangles"]
    assert (report["guide_m"], report["timed_m"], report["left"], report["right"]) == (
        5,
        -245,
        300,
        200,
    )
    assert report["max"] == 500
