import json
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from integrations import inscription, vermilion
from touge import pavement_text

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "routes/skyline.inscription.toml"


def registered():
    cfg = pavement_text.read(REGISTER)
    review = {
        "frame": cfg["frame"],
        "station_m": cfg["station_m"],
        "origin": [500.0, 300.0],
        "axes": [[0.0, -1.0], [1.0, 0.0]],
        "rows": 36,
        "flagged": 36,
    }
    cfg["evidence_sha256"] = vermilion._digest(review)
    return cfg, review


def test_reflection_uses_east_and_south_without_reversing_the_word():
    cfg, review = registered()
    footprint = inscription._notice(cfg, review, np.array([497, 302]))
    original = sh.union_all([pavement_text.outline(g) for g in cfg["glyph"]])
    assert footprint.area == pytest.approx(original.area)
    u0, v0, u1, v1 = original.bounds
    assert footprint.bounds == pytest.approx((v0 + 3, u0 + 2, v1 + 3, u1 + 2))
    assert footprint.is_valid and len(footprint.geoms) > 5


@pytest.mark.parametrize(
    "change",
    [
        {"frame": "other"},
        {"origin": [500.0, 300.01]},
        {"station_m": 12869},
        {"flagged": 35},
        {"axes": [[0, 1], [-1, 0]]},
    ],
)
def test_evidence_is_bound_to_the_review(change):
    cfg, review = registered()
    with pytest.raises(ValueError, match="different inscription"):
        inscription._notice(cfg, {**review, **change}, np.zeros(2))


@pytest.mark.parametrize("field,value", [("station_m", 12868), ("frame", "old")])
def test_review_hash_alone_cannot_move_a_notice(field, value):
    cfg, review = registered()
    with pytest.raises(ValueError, match="different inscription"):
        inscription._notice({**cfg, field: value}, review, np.zeros(2))


def test_replay_requires_exact_manifest_and_binary(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    path = stage / inscription.REGISTER
    path.parent.mkdir(parents=True)
    good = {
        "placement": {"world": [0, 0, 0]},
        "control": {},
        "input_road": 10,
        "collision_changed": False,
    }

    def rebuild(root, placement, count, control, *, record):
        assert root == stage and count == 10 and control == {}
        assert record["placement"] == placement == good["placement"]
        return good, b"mask", None

    monkeypatch.setattr(inscription, "_compute", rebuild)
    path.write_text(json.dumps(good))
    wire = path.with_suffix(".bin")
    wire.write_bytes(b"mask")
    assert inscription.check(stage)["sha256"] == inscription.project.sha(path)
    wire.write_bytes(b"mass")
    with pytest.raises(ValueError, match="changed transfer"):
        inscription.check(stage)
    wire.write_bytes(b"mask")
    path.write_text(json.dumps({**good, "collision_changed": True}))
    with pytest.raises(ValueError, match="Stale inscription"):
        inscription.check(stage)
