"""Synthetic troughs, a bank and independent checks for the offline review."""

import json

import numpy as np
import pytest

from touge import drainage_review as dr
from touge import road, survey, width


def returns():
    s, x = np.mgrid[0:6:0.05, -0.6:0.61:0.1].reshape(2, -1)
    floor = abs(x) < 0.15
    held = (np.rint(s * 20).astype(int) % 4) == 0
    return np.c_[
        s,
        x,
        np.where(floor, -0.12, 0),
        np.full(len(x), 2),
        np.where(floor, 50, 100),
        held,
    ]


def lit_photo():
    rgb = np.full((30, 21, 3), 120, "u1")
    rgb[:, 10] = 65
    return rgb


def test_supported_profile_alone_cannot_decide_open_or_covered():
    evidence = dr._geometry(returns(), 0.25, 5.75)
    assert (
        evidence["bins"] == evidence["tested_bins"] == evidence["confirmed_bins"] == 4
    )
    assert evidence["half_depth_width_m"] == pytest.approx(0.30)
    assert evidence["held_dip_m"] == pytest.approx(0.12)
    assert evidence["intensity_ratio"] == pytest.approx(0.5)
    photo = lit_photo()
    assert dr.classify(evidence | dr._photo(photo)) == "open_candidate"
    for brightness in [0, 30, 100, 180]:
        rgb = np.full_like(photo, brightness)
        if brightness < 45:
            rgb[:, 10] = 3
        assert dr.classify(evidence | dr._photo(rgb)) == "trough_only"
    photo[:18] = 0
    assert dr.classify(evidence | dr._photo(photo)) == "trough_only"


def test_two_height_populations_are_ambiguous_even_with_strong_contrast():
    ground = returns()
    high = ground[abs(ground[:, 1]) < 0.05].copy()
    high[:, 2] = 0
    high[:, 3] = 4
    result = dr._geometry(np.vstack([ground, high]), 0.25, 5.75)
    assert result["mixed_bins"] == 4
    assert dr.classify(result | dr._photo(lit_photo())) == "mixed_heights"


@pytest.mark.parametrize(
    "fault",
    ["flat_holdout", "shallow_holdout", "one_low_bank", "no_holdout", "no_coverage"],
)
def test_no_false_opening_from_shadow_and_missing_or_contradictory_lidar(fault):
    points = returns()
    if fault == "no_holdout":
        points = points[points[:, 5] == 0]
    if fault == "flat_holdout":
        points[points[:, 5] > 0, 2] = 0
    if fault == "shallow_holdout":
        points[points[:, 5] > 0, 2] *= 0.25
    if fault == "one_low_bank":
        points[points[:, 1] > 0.1, 2] = -0.2
    if fault == "no_coverage":
        points = points[:0]
    result = dr._geometry(points, 0.25, 5.75)
    assert result["confirmed_bins"] == 0
    label = dr.classify(result | dr._photo(lit_photo()))
    if fault == "flat_holdout":
        # Flat and deeply depressed neighbours can resemble two distinct elevations.
        assert label == "mixed_heights"
    else:
        assert label == ("insufficient" if fault.startswith("no_") else "inconsistent")


def fixture(sign):
    s = np.arange(0, 12, 0.5)
    fit = {
        "s": s,
        "arc": s,
        "xy": np.c_[42000 + s, np.full_like(s, -84000)],
        "z": 800.0 + 0.1 * s,
        "grade": np.full_like(s, 0.1),
        "flags": np.zeros(len(s), bool),
        "bank": np.full_like(s, 0.05),
        "crown": np.full_like(s, -0.006),
        "line": np.tile([2.8, 2.9], (len(s), 1)),
        "edges": np.full((len(s), 2), 3.0),
    }
    fit["frame"] = width.frame_id(fit)
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])

    def xyh(along, x):
        y = sign * (3.25 + x)
        z = (
            800.0
            + 0.1 * along
            + 0.05 * y
            - 0.006 * (y**2 - np.maximum(0, abs(y) - 3) ** 2)
        )
        return np.c_[42000 + along, -84000 + y, z]

    p = returns()
    cloud = np.c_[xyh(2.75 + p[:, 0], p[:, 1]), p[:, 3:5]]
    cloud[:, 2] += p[:, 2]
    stations = s[6:18]
    samples = np.c_[stations, xyh(stations, stations * 0)]
    samples[:, 3] -= 0.12
    props = {
        "frame": fit["frame"],
        "samples": samples.tolist(),
        "side": "left" if sign == 1 else "right",
        "category": "drainage_channel",
        "confidence": 0.77,
    }
    return fit, props, cloud


@pytest.mark.parametrize("sign", [-1, 1])
def test_grade_bank_crown_and_outward_sign_are_removed_on_both_sides(sign):
    fit, props, cloud = fixture(sign)
    frame = dr._frame(fit, props)
    local = dr._section(fit, frame, cloud)
    np.testing.assert_allclose(local[:, 1:3], returns()[:, 1:3], atol=1e-7)
    np.testing.assert_array_equal(local[:, 5], road.holdout(cloud))
    np.testing.assert_allclose(frame["edge"], -0.25)
    np.testing.assert_allclose(frame["cross"], sign * 0.05 - 0.036)
    np.testing.assert_allclose(frame["stripe"], -0.35 if sign == 1 else -0.45)
    np.testing.assert_allclose(dr._ribbon(frame)[:, 10, -1], -84000 + sign * 3.25)


@pytest.mark.parametrize("fault", ["station", "side", "frame", "nan"])
def test_reject_unregistered_samples(fault):
    fit, props, _ = fixture(1)
    if fault == "station":
        props["samples"][2][1] += 0.3
    if fault == "side":
        props["side"] = "right"
    if fault == "frame":
        props["frame"] = "old"
    if fault == "nan":
        props["samples"][0][3] = np.nan
    with pytest.raises(ValueError, match="Gutter|gutter"):
        dr._frame(fit, props)


def test_cloud_batches_remain_aligned_and_reject_inconsistent_lengths(tmp_path):
    path = tmp_path / "cloud.npz"
    p = np.c_[np.arange(20), np.ones(20), np.ones(20)]
    np.savez_compressed(path, p=p, cls=np.arange(20), intensity=np.arange(20) + 10)
    parts = list(dr._chunks(path, batch=7))
    assert [len(part[0]) for part in parts] == [7, 7, 6]
    near = dr._near(path, np.array([[2, 1], [18, 1]]))
    np.testing.assert_array_equal(near[:, 0], [1, 2, 3, 17, 18, 19])
    np.testing.assert_array_equal(near[:, 3], near[:, 0])
    np.testing.assert_array_equal(near[:, 4], near[:, 0] + 10)
    np.savez(path, p=p, cls=np.arange(19), intensity=np.arange(20))
    with pytest.raises(ValueError, match="Misaligned"):
        list(dr._chunks(path))


def test_review_writes_only_diagnostics_and_remains_offline_without_photos(
    tmp_path, monkeypatch
):
    fit, props, cloud = fixture(1)
    folder = tmp_path / "data" / "synthetic"
    folder.mkdir(parents=True)
    np.savez(folder / "road.npz", **fit)
    np.savez(
        folder / "cloud.npz",
        p=np.ascontiguousarray(cloud[:, :3]),
        cls=cloud[:, 3],
        intensity=cloud[:, 4],
    )
    features = [
        {"id": "trough", "properties": props},
        {"id": "skip", "properties": dict(props, skip=True)},
    ]
    survey.write_json(folder / "scenery.geojson", {"features": features})
    originals = {p.name: p.read_bytes() for p in folder.iterdir()}
    mobile = tmp_path / "mobile.npz"
    np.savez(
        mobile,
        p=np.ascontiguousarray(cloud[:, :3] + [100, 0, 0]),
        cls=cloud[:, 3],
        intensity=cloud[:, 4],
    )
    monkeypatch.setattr(
        survey.requests,
        "get",
        lambda *_a, **_kw: pytest.fail("Unexpected network access"),
    )
    out = tmp_path / "site/generated/projects/synthetic/drainage"
    out.mkdir(parents=True)
    (tmp_path / "site/pass.html").touch()
    summary = dr.review(folder, out, raw=tmp_path / "raw", mobile=mobile)
    assert summary["traces"] == 1 and summary["counts"]["open_candidate"] == 0
    assert originals == {p.name: p.read_bytes() for p in folder.iterdir()}
    review = json.loads((out / "review.json").read_bytes())
    assert review["ortho_sheets"] == [] and review["mobile"]["min_bbox_distance_m"] > 90
    card = review["references"][0]
    assert card["detector_confidence"] == 0.77 and card["lit_rows"] == 0
    assert (out / card["image"]).read_bytes().startswith(b"\x89PNG")
    page = (out / "index.html").read_text(encoding="utf8")
    assert "pass.html?project=synthetic" in page and "gutters=1" in page
    assert "CC BY 4.0" in page
