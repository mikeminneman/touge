"""A matched sweep cannot silently omit a side or move the camera."""

import copy
import json

import pytest

from scripts import sky_review as review


def report():
    base = {"w": 982, "h": 552, "plants": 12, "strata": 3, "guide": 515, "tufts": 4}
    return {
        "id": "bceeb93f22d4a11d",
        "sources": {"index.json": review.CONTROL},
        "flags": [
            {
                "leaf": False,
                "distance": False,
                "water": False,
                "broad": False,
                "sun": "",
            },
            {
                "leaf": True,
                "distance": True,
                "water": True,
                "broad": True,
                "sun": "overhead",
            },
        ],
        "query": "mode=after&width=982&woods=1&fields=1&paving=1&broad=1",
        "frames": [
            {
                "m": m,
                "side": side,
                "file": f"{m}-{side}.jpg",
                "yaw": 31 if side == "R" else -31,
                "pitch": -7,
                "height": 1.4,
                "lateral": -1.45,
                "fov": 94,
                "views": [base.copy(), base.copy()],
            }
            for m, side in sorted(review.EXPECTED)
        ],
    }


def test_paired_framing_is_complete():
    doc = report()
    review.validated(doc)
    for key, value in (
        ("m", 100),
        ("m", True),
        ("fov", 92),
        ("pitch", 0),
        ("side", "R"),
        ("file", "../unsafe"),
        ("height", 0),
    ):
        changed = copy.deepcopy(doc)
        changed["frames"][0][key] = value
        with pytest.raises(ValueError):
            review.validated(changed)
    doc["frames"][2]["views"][0]["plants"] += 1
    with pytest.raises(ValueError, match="placement"):
        review.validated(doc)
    del doc["frames"][2]
    with pytest.raises(ValueError, match="Incomplete"):
        review.validated(doc)


def test_no_notes_for_unreviewed_sections(tmp_path):
    assert review.reviews(tmp_path) == {}
    folder = tmp_path / "f"
    folder.mkdir()
    file = folder / "review.json"
    rows = [
        {
            "m": m,
            "side": s,
            "kind": "uncertain",
            "priority": 1,
            "note": "Check slope",
            "action": "Review",
        }
        for m, s in sorted(review.EXPECTED)
        if m >= 11300
    ]
    file.write_text(json.dumps(rows))
    assert len(review.reviews(tmp_path)) == 92
    for change in (
        {"m": 11250},
        {"m": 13550},
        {"priority": True},
        {"kind": "clear"},
        {"action": " "},
    ):
        file.write_text(json.dumps([{**rows[0], **change}, *rows[1:]]))
        with pytest.raises(ValueError):
            review.reviews(tmp_path)
    file.write_text(json.dumps(rows[:-1]))
    with pytest.raises(ValueError, match="Incomplete"):
        review.reviews(tmp_path)
