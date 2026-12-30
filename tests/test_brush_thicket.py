"""Dense bamboo still fits the original pilot's screened cylinders."""

import hashlib
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def thicket(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_thicket

    return brush_thicket


@pytest.mark.parametrize(
    "lod,faces,stamp",
    [
        (0, 3528, "94be6a4c388c8cd3055d391a69bf0964874bef124de1881e8dae46039b0870d3"),
        (1, 900, "4279fbc1b68446ec002067e347be2e39928ddb706fcb0856bbd3eb43da516886"),
    ],
)
def test_matched_thicket_models(thicket, lod, faces, stamp):
    p, c, f = thicket.stand(lod)
    assert len(f) == faces and p[:, 2].min() == 0
    assert np.linalg.norm(p - [0, 0, 0.85], axis=1).max() < 1.5
    assert np.linalg.norm(p[p[:, 2] == 0, :2], axis=1).max() < 0.32
    assert hashlib.sha256(thicket.assets.glb("bamboo", p, c, f)).hexdigest() == stamp
    # A large share of leaf geometry now belongs to the shorter shoots.
    assert (p[:, 2] < 0.55).mean() > 0.23


def test_thicket_bounds_reject_lift_sink_and_overhang(thicket):
    geometry = thicket.stand(0)
    sites = {(3, 5): [3, 5, 4, 1.45, 1.70]}
    for root in ([3, 5, 4.1, 0, 1], [3, 5, 3.71, 0, 1], [3, 5, 3.85, 0, 1.1]):
        with pytest.raises(ValueError, match="registered envelope"):
            thicket.verify(geometry, [root], sites)
    thicket.verify(geometry, [[3, 5, 3.91, 0, 1]], sites)
    with pytest.raises(ValueError, match="Unknown"):
        thicket.stand(3)


def test_no_unregistered_pilot(thicket, tmp_path):
    fake = tmp_path / "wrong.json"
    fake.write_text("{}")
    with pytest.raises(ValueError, match="Wrong Minami"):
        thicket.build(fake, fake, tmp_path / "out")
    assert not (tmp_path / "out").exists()
