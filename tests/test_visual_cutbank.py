import hashlib
import tomllib

import pytest

from integrations import visual_cutbank as cut

BASE = b"""[native_ground]
class_rock = ["rock"]
class_dirt = ["other", "study/T_Stones_On_Soil_B"]
class_grass = ["green"]
tile_rock_m = 4
slope_rock_deg = 55
slope_dirt_deg = 35
[stage]
"""
SOIL = "study/T_Stones_On_Soil_B"


def control():
    return {
        "sections": [
            {
                "class": "rock",
                "triangles": 31891,
                "tile_m": 4,
                "relief": True,
                "look": "rock",
            }
        ],
        "mixed": {"looks": {SOIL: {"maps": ["orm", "normal"]}}},
    }


def test_cutbank_changes_only_the_existing_rock_look(monkeypatch):
    raw = BASE.replace(b"\n", b"\r\n")
    monkeypatch.setattr(cut, "PARENT", hashlib.sha256(raw).hexdigest())
    expected = tomllib.loads(raw.decode())
    expected["native_ground"]["class_rock"] = [SOIL]
    revised = cut.stone_trial(raw, control())
    assert tomllib.loads(revised.decode()) == expected
    assert revised.count(b"\r\n") == raw.count(b"\r\n")
    with pytest.raises(ValueError, match="parent"):
        cut.stone_trial(revised, control())


def test_cutbank_rejects_stale_and_ambiguous_sources(monkeypatch):
    monkeypatch.setattr(cut, "PARENT", hashlib.sha256(BASE).hexdigest())
    for key, value in [
        ("triangles", 31890),
        ("tile_m", 8),
        ("look", "other"),
        ("relief", False),
    ]:
        row = control()
        row["sections"][0][key] = value
        with pytest.raises(ValueError, match="section"):
            cut.stone_trial(BASE, row)
    row = control()
    row["mixed"]["looks"][SOIL]["maps"] = []
    with pytest.raises(ValueError, match="binding"):
        cut.stone_trial(BASE, row)
    for raw in [
        BASE.replace(b"55", b"60"),
        BASE + b'class_rock = ["override"]\n',
        BASE.replace(b'"other"', b'"study/T_Stones_On_Soil_B"'),
    ]:
        with pytest.raises(ValueError, match="binding"):
            cut._replace(raw.decode(), control()["mixed"])


def test_fresh_stage_override_retains_the_original_base(monkeypatch):
    parent = BASE + b"\r\n"
    monkeypatch.setattr(cut, "PARENT", hashlib.sha256(parent).hexdigest())
    trial = BASE + b'class_rock = ["study/T_Stones_On_Soil_B"]\n\r\n'
    assert cut.stage_override(parent, control()) == {"class_rock": [SOIL]}
    assert cut.verify_generated(trial, control()) == {"class_rock": [SOIL]}
    for stale in (
        parent,
        trial.replace(b"55", b"58"),
        trial.replace(b"study", b"elsewhere"),
        trial[:-2] + b"tile_rock_m = 8\n\r\n",
    ):
        with pytest.raises(ValueError):
            cut.verify_generated(stale, control())
