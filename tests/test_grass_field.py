"""Grass pilot contact, coverage, Stage IR and Unreal registration invariants."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation


@pytest.fixture
def field(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import grass_field

    return grass_field


def bank(grade, peak=0):
    xy = np.array([[-3, -3], [3, -3], [3, 3], [-3, 3], [0.4, 0.5]])
    z = xy @ grade + 20
    z[-1] += peak
    return np.c_[xy, z], np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])


def test_wrong_survey_or_display_fails_before_sampling(field, tmp_path, monkeypatch):
    manifest = tmp_path / "paths.json"
    for name in ("CLOUD", "ZONES"):
        source = tmp_path / name
        source.write_bytes(b"changed source")
        monkeypatch.setattr(field, name, source)
    with pytest.raises(ValueError, match="Changed Minami survey"):
        field.build(manifest)
    monkeypatch.setattr(field, "CLOUD_SHA", field.sha(field.CLOUD))
    with pytest.raises(ValueError, match="Changed Minami survey"):
        field.build(manifest)
    monkeypatch.setattr(field.survey, "MOE", field.sha(field.ZONES))
    monkeypatch.setattr(field, "PREVIEW", tmp_path)
    manifest.write_text(json.dumps({"prepared": str(tmp_path)}))
    display = {"project": "skyline", "archive": 44}
    (tmp_path / "index.json").write_text(json.dumps(display))
    with pytest.raises(ValueError, match="Expected the registered Build 43 display"):
        field.build(manifest)


def test_lattice_keeps_timed_bounds_and_side(field):
    t = np.arange(11140, 11461, 0.2)
    path = np.c_[t, t, np.zeros((len(t), 2))]
    grid = path[:, None, 1:] + np.array([[0, -4, 0], [0, 4, 0]])
    xy, timed, left, d = field.lattice(path, grid, np.random.default_rng(field.SEED))
    np.testing.assert_allclose(timed, xy[:, 0])
    np.testing.assert_allclose(d, np.abs(xy[:, 1]) - 4)
    np.testing.assert_array_equal(left, xy[:, 1] > 0)
    assert left.any() and (~left).any()
    assert field.START <= timed.min() < timed.max() <= field.END
    assert 1.1 <= d.min() < d.max() <= field.REACH


def test_nagao_uses_timing_gate_and_keeps_entire_footprint_out_of_hollow(field):
    pilot = field.NAGAO
    t = np.arange(-40, 241, 0.2)
    path = np.c_[t, t + 250, np.zeros((len(t), 2))]
    grid = path[:, None, 1:] + np.array([[0, -4, 0], [0, 4, 0]])
    xy, timed, left, _ = field.lattice(
        path, grid, np.random.default_rng(pilot.seed), pilot.start, pilot.end
    )
    np.testing.assert_allclose(timed, xy[:, 0] - 250)
    assert 0 <= timed.min() < 1 and 199 < timed.max() <= 200
    radius = np.full_like(timed, 0.75)
    allowed = field.brush.guard(xy[:, 0], timed, radius, left, [])
    np.testing.assert_array_equal(allowed, timed - radius > 55)
    assert np.any(allowed & left) and np.any(allowed & ~left)


def test_fit_on_sloping_surface_and_buried_root(field):
    slope = [0.47, -0.2]
    ok, grad, pivot, deep, shallow = field.fit_surface(
        bank(slope), np.array([[0.0, 0.0]]), np.array([20.0]), np.ones(1), np.ones(1)
    )
    assert ok[0]
    np.testing.assert_allclose(grad[0], slope)
    assert pivot[0] == pytest.approx(20)
    assert deep[0] == pytest.approx(0.1 * np.linalg.norm([*slope, 1]))
    assert shallow[0] == pytest.approx(deep[0])


@pytest.mark.parametrize("failure", ["peak", "hole", "steep", "dip"])
def test_reject_hidden_relief_holes_or_wall(field, failure):
    v, f = bank(
        [0.95 if failure == "steep" else 0.05, 0],
        {"peak": 0.34, "dip": -0.33}.get(failure, 0),
    )
    if failure == "hole":
        f = f[[0, 2, 3]]
    ok, *_ = field.fit_surface(
        (v, f), np.array([[0.0, 0.0]]), np.array([20.0]), np.ones(1), np.ones(1)
    )
    assert not ok[0]


def test_ue_preview_and_builder_share_full_basis(field):
    xy = np.array([[3.0, -7.0], [4.0, 2.0]])
    h = np.array([902.9, 938.12])
    grad = np.array([[0.52, -0.37], [-0.13, 0.18]])
    yaw = np.array([1.91, -0.37])
    sizes = np.array([[0.83, 1.03, 0.6], [0.72, 0.73, 1.01]])
    patches, instances = field.transforms(xy, h, grad, yaw, sizes)
    swap = np.eye(3)[[0, 2, 1]]
    for i, (row, instance) in enumerate(zip(patches, instances, strict=True)):
        tr = instance["transform"]
        ue = Rotation.from_quat(row[3:7]).as_matrix()
        ir = Rotation.from_quat(tr["rotation"]).as_matrix()
        np.testing.assert_allclose(swap @ tr["position"], [row[0], -row[1], row[2]])
        np.testing.assert_allclose(
            ue @ np.diag(row[7:]), swap @ ir @ np.diag(tr["scale"]) @ swap, atol=1e-7
        )
        g = np.array([-grad[i, 0], grad[i, 1], 1])
        np.testing.assert_allclose(ue[:, 2], g / np.linalg.norm(g), atol=1e-7)
        assert np.linalg.det(ue) == pytest.approx(1)
    with pytest.raises(ValueError, match="Duplicate"):
        field.transforms(np.zeros_like(xy), h, grad, yaw, sizes)
    with pytest.raises(ValueError, match="Invalid"):
        field.transforms(xy, h, grad, yaw, -sizes)


def test_swept_envelope_includes_tilted_extremes(field):
    gradient = np.array([[-0.61, 0.52]])
    size = np.array([[1.02, 0.89, 1.09]])
    radius, low, high = field.envelope(np.array([0.0]), gradient, size)
    a = np.arange(128) * np.pi / 64
    for yaw in (0.0, 1.44, -2.3):
        r = field.tangent(gradient, np.array([yaw]))[0]
        for height in [-field.BOTTOM, field.TOP]:
            pts = np.c_[
                field.CANOPY * np.cos(a),
                field.CANOPY * np.sin(a),
                np.full_like(a, height),
            ]
            esu = (pts * size) @ r.T
            assert np.linalg.norm(esu[:, :2], axis=1).max() < radius[0]
            assert esu[:, 2].min() > low[0] and esu[:, 2].max() < high[0]


def test_packing_measures_real_gaps_and_preserves_islands(field):
    xy = np.array([[0, 0], [0.7, 0], [1.5, 0], [12, 0]], float)
    chosen = field.arrange(xy, np.ones(4), np.arange(4))
    assert chosen.tolist() == [0, 2, 3]
    size = np.ones((4, 3))
    assert field.density(xy, np.zeros_like(xy), size, chosen).all()
    assert not field.density(xy, np.zeros_like(xy), size, chosen[:2])[-1]


def test_private_minami_lods_and_transform_parity(field):
    """Replay every actual bottom vertex against the registered display TIN."""
    folder = Path(".work/reviews/brush/grass")
    source = folder / "field.json"
    assets = [folder / "assets" / f"grass-{lod}.json" for lod in range(3)]
    if not all(p.is_file() for p in [source, *assets, field.PREVIEW / "index.json"]):
        pytest.skip("Private Minami study absent")
    doc = json.loads(source.read_bytes())
    assert doc["archive"] == 43 and doc["stage_sha256"] == field.survey.STAGE
    index = field.PREVIEW / "index.json"
    assert doc["preview"] == field.sha(index)
    preview = json.loads(index.read_bytes())
    assert doc["origin"] == preview["origin"] and doc["frame"] == preview["frame"]
    assert doc["instances_sha256"] == field.native.digest(doc["instances"])
    p = np.asarray(doc["patches"])
    assert len(p) == len(doc["instances"]) == doc["count"] > 0
    assert len({r["id"] for r in doc["instances"]}) == len(p)
    tr = [r["transform"] for r in doc["instances"]]
    swap = np.eye(3)[[0, 2, 1]]
    np.testing.assert_array_equal(
        np.array([r["position"] for r in tr]) @ swap, p[:, :3] * [1, -1, 1]
    )
    np.testing.assert_array_equal(np.array([r["scale"] for r in tr]) @ swap, p[:, 7:])
    ir = Rotation.from_quat([r["rotation"] for r in tr]).as_matrix()
    ue = Rotation.from_quat(p[:, 3:7]).as_matrix()
    np.testing.assert_allclose(swap @ ir @ swap, ue, atol=1e-7)
    center = p[:, :3] - [0, 0, doc["origin"][2]]
    v, tri = field.sites._mesh(field.PREVIEW, preview, "ground")
    a, b = center[:, :2].min(0) - 3, center[:, :2].max(0) + 3
    mask = (v[tri, :2].max(1) >= a).all(1) & (v[tri, :2].min(1) <= b).all(1)
    for path in assets:
        vertices = np.asarray(json.loads(path.read_bytes())["pos"]) / 100
        assert vertices[:, 2].min() == pytest.approx(-field.BOTTOM)
        assert vertices[:, 2].max() <= field.TOP + 1e-6
        assert np.linalg.norm(vertices[:, :2], axis=1).max() <= field.CANOPY
        roots = vertices[np.isclose(vertices[:, 2], -field.BOTTOM)]
        assert (
            len(roots) > 0 and np.linalg.norm(roots[:, :2], axis=1).max() <= field.FOOT
        )
        offsets = np.einsum("nij,nkj->nki", ue, roots[None, :, :] * p[:, None, 7:])
        feet = (center[:, None, :] + offsets * [1, -1, 1]).reshape(-1, 3)
        ground, _ = field.sites._surface(v, tri[mask], feet[:, :2])
        assert np.isfinite(ground).all() and np.all(ground >= feet[:, 2])
        assert np.all(
            ground - feet[:, 2] <= 0.29 * np.repeat(p[:, 9], len(roots)) + 1e-6
        )
