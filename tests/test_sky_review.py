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


def test_additive_sweep_rejects_subtraction_or_image_drift():
    doc = report()
    for row in doc["frames"]:
        for v in row["views"]:
            v.update(
                plants=[10, 12], strata=[[2, 3, 5], [1, 3, 8]], added=0, sha256="a" * 64
            )
    review.cameras(doc, "sectors")
    variant = doc["frames"][2]["views"][1]
    variant.update(sha256="b" * 64)
    with pytest.raises(ValueError, match="outside additions"):
        review.cameras(doc, "sectors")
    variant.update(added=2, plants=[10, 14], strata=[[2, 3, 5], [1, 5, 8]])
    review.cameras(doc, "sectors")
    for key, value in (
        ("added", True),
        ("plants", [11, 14]),
        ("strata", [[2, 3, 5], [1, 3, 8]]),
        ("added", -1),
    ):
        before = variant[key]
        variant[key] = value
        with pytest.raises(ValueError, match="outside additions"):
            review.cameras(doc, "sectors")
        variant[key] = before


def test_horizon_requires_matched_source_and_query(monkeypatch):
    doc = report()
    monkeypatch.setattr(review, "sha", lambda path: "123")
    doc.update(
        query="mode=after&width=982&woods=1&fields=1&paving=1&horizon=1",
        flags=[{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}],
    )
    doc["sources"]["lab-horizon.json"] = "123"
    review.validated(doc, "horizon")
    doc["sources"]["lab-horizon.json"] = "wrong"
    with pytest.raises(ValueError, match="Mismatched second"):
        review.validated(doc, "horizon")
    with pytest.raises(ValueError, match="Unknown follow-up"):
        review.validated(doc, "custom")


def test_daylight_requires_the_pinned_surface_and_controls(monkeypatch):
    doc = report()
    doc["flags"] = [{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}]
    doc["query"] = (
        "mode=after&ref=v9&trees=1&woods=1&fields=1&paving=1&air=1&shade=1&radiance=1&clouds=1&water=1&distance=1&leaf=1&edge=1&bank=1&shelf=1&sectors=1&cutface=1&grain=1&small=1&foliage=1&tips=1&flank=1&round=1&hakone=1&verge=1&soil=1&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&feather=2&crest=1&asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1&wind=0.25&width=982&phase=7"
    )
    names = ["sectors", "crest", "cloud", "edge", "hakone", "verge", "litter", "relief"]
    doc["sources"].update({"lab-" + k + ".json": k for k in names})
    monkeypatch.setattr(review, "sha", lambda path: path.stem[4:])
    review._drive(doc)
    for changed in (
        doc["query"] + "&phase=7",
        doc["query"].replace("wind=0.25", "wind=0"),
    ):
        with pytest.raises(ValueError, match="Changed daylight"):
            review.validated({**doc, "query": changed}, "drive")
    doc["sources"]["lab-cloud.json"] = "unregistered"
    with pytest.raises(ValueError, match="Unexpected daylight"):
        review.validated(doc, "drive")


def test_daylight_rejects_drift_in_crest_tuft_or_plant_accounting():
    doc = report()
    for frame in doc["frames"]:
        a, b = frame["views"]
        for v in (a, b):
            v.update(
                added=0,
                crests=0,
                tufts=0,
                rolled=0,
                branches=0,
                plants=[15, 17],
                strata=[[9, 1, 5], [4, 2, 11]],
            )
        b.update(
            added=9,
            crests=54,
            tufts=180,
            rolled=140,
            plants=[15, 80],
            strata=[[9, 1, 5], [13, 2, 65]],
        )
    review.cameras(doc, "drive")
    row = doc["frames"][-1]["views"][1]
    for key, value in (
        ("branches", 1),
        ("crests", 55),
        ("crests", True),
        ("rolled", 181),
        ("added", 5),
        ("strata", [[9, 1, 5], [14, 2, 64]]),
    ):
        old = row[key]
        row[key] = value
        with pytest.raises(ValueError, match="driver population"):
            review.cameras(doc, "drive")
        row[key] = old
