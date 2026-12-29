"""The junction rim remains conditional on the upstream survey and mesh."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import aprons

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import triangle_rim as rim
finally:
    sys.path.pop(0)


@pytest.fixture
def config():
    return aprons.read(ROOT / "routes/skyline.triangle-rim.toml")


def test_registered_v_stays_off_the_base_and_interior(config):
    mask = rim._outline(config)
    assert mask.area == pytest.approx(1.84493606)
    assert not mask.interiors and mask.bounds[1] > 1.3
    assert mask.distance(sh.Point(-8.4, 3)) == pytest.approx(0.97657026)
    assert not mask.covers(sh.Point(-9.67, 3.0))


@pytest.mark.parametrize(
    "change", ["bright", "confidence", "photo", "flights", "stroke", "edge", "thicker"]
)
def test_rim_refuses_overclaim_or_floating_stroke(config, change):
    mark = config["mark"][0]
    if change == "bright":
        mark["mobile_cells"] = [900, 200]
    if change == "confidence":
        mark["confidence"] = "high"
    if change == "photo":
        mark["ortho_cells"] = [1000, 50]
    if change == "flights":
        mark["flights_bright"] = [15, 17, 0]
    if change == "stroke":
        mark["outline_uv"][0][0][2][0] += 0.025
    if change == "edge":
        config["margin"]["padding_m"] = 0.05
    if change == "thicker":
        mark["width_m"] = 0.17
    with pytest.raises(ValueError, match="triangle rim"):
        rim._outline(config)


def test_margin_protects_all_prior_acceptances_and_rejections():
    old = {
        "faces": [11, 15, 17],
        "branch_review": {
            "groups": {"rim": {"faces": [12]}, "mobile": {"faces": [15]}}
        },
        "slip_review": {
            "sections": [
                {"groups": {"hold": {"faces": [13]}}},
                {"groups": {"other": {"faces": [14, 17]}}},
            ]
        },
    }
    assert rim._locked(old).tolist() == [11, 12, 13, 14, 15, 17]
    old["slip_review"]["sections"][0]["groups"]["hold"]["faces"].append(12)
    with pytest.raises(ValueError, match="exclusion"):
        rim._locked(old)


def test_registration_pins_coordinates_winding_and_source_surfaces():
    xyz = np.arange(18, dtype="<f4").reshape((2, 3, 3))
    key = rim._positions(xyz)
    assert rim._positions(xyz[::-1]) == key
    assert rim._positions(xyz[:, ::-1]) != key
    xyz[1, 2, 1] += 0.001
    assert rim._positions(xyz) != key


def test_new_strip_never_splits_a_locked_neighbour(monkeypatch):
    v = np.asarray([[0, 0, 0], [0, 0, 1], [1, 0, 0], [1, 0, 1]], dtype="<f4")
    f = np.array([[0, 1, 2], [1, 3, 2]])
    after = f.copy()
    after[0] = [1, 0, 2]
    monkeypatch.setattr(
        rim.branch,
        "_refine",
        lambda *_: (np.vstack([v, v[:1]]), after, np.arange(2), 0),
    )
    cfg = {
        "paving": 1,
        "positions_sha256": rim._positions(v[f[1:]]),
        "added_vertices": 1,
        "padding_m": 0.08,
    }
    with pytest.raises(ValueError, match="protected"):
        rim._split(
            v,
            f,
            np.array([0]),
            sh.box(0.45, 0.45, 0.8, 0.8),
            (np.zeros(2), np.eye(2)),
            cfg,
        )


@pytest.mark.parametrize("fault", ["mobile", "ground", "photo", "survey"])
def test_rechecks_footprint_with_both_sensors_and_registered_tile(
    config, tmp_path, monkeypatch, fault
):
    p = tmp_path / "junctions"
    p.mkdir()
    np.savez(
        p / "cloud.npz", p=np.zeros((4, 3)), cls=np.full(4, 2), intensity=np.zeros(4)
    )
    if fault != "survey":
        config["cloud_sha256"] = rim.project.sha(p / "cloud.npz")

    def photos(x, tiles):
        if fault != "photo":
            tiles.update(config["margin"]["ortho"])
        return np.zeros((len(x), 3))

    monkeypatch.setattr(rim.aprons, "photos", photos)
    monkeypatch.setattr(
        rim.aprons,
        "classify",
        lambda *_: np.array(["raised" if fault == "ground" else "supported"]),
    )
    monkeypatch.setattr(rim.landing_mobile, "surface", lambda *_: None)
    monkeypatch.setattr(
        rim.landing_mobile,
        "check",
        lambda *_: (np.array([2 if fault == "mobile" else 1]), None, None),
    )
    with pytest.raises(ValueError, match="triangle"):
        rim._survey(
            tmp_path,
            config,
            {},
            np.zeros(2),
            np.zeros(2),
            np.eye(2),
            np.zeros((1, 3, 3)),
        )
