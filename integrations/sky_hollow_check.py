"""Read-only validation of the separate, static Nagao review receipt."""

import hashlib
import json

import numpy as np

from integrations import sky_hollow as h
from integrations import sky_hollow_review as review
from integrations.growth_sites import require

PINS = {
    "plants.jsonl": "9b0bbf5ab8e837f090a370f4bef38f12fc6c821da0c66dd6aff91289d225e872",
    "exceptions.jsonl": "b1fbc3f1c77e7dfe51cf84b52688ae000e33a6d08ce0dbec5992478b93ec733b",
    "receipt.json": "32e9edcbf172890a34954d8d1ad71dc364e8a78b2cec695e186ecba06b245cbc",
}


def row(item, note):
    require(
        note["id"] == item[0] and review.digest(review.dump(item)) == note["digest"],
        "Unmatched row",
    )
    require(
        len(item) == 16 and item[1] == h.MODEL and item[14:] == ["grass", "mow"],
        "Expected an unflowered patch",
    )
    require(
        item[12] > 0
        and 0 < item[13] <= 0.14
        and 0.0 < note["reach_above_floor_m"] <= 0.14
        and note["bound_top_m"] == item[13],
        "Excess reach",
    )
    require(
        note["ordinary_guard"] is False
        and note["old_plan_margin_m"] < 0
        and note["status"] == "separate preview only",
        "Missing protected status",
    )
    require(
        note["station_clearance_m"] > 6.05
        and note["low_clearance_m"] > 4.05
        and min(note["slack_m"].values()) > 0,
        "Shelf or civil infringement",
    )
    require(
        len(note["approach_sweep_margin_m"]) == 2
        and min(note["approach_sweep_margin_m"]) > 0
        and all(
            note["rays"].get(k) is True
            for k in ("raised", "historical", "summit", "water", "toll")
        ),
        "Beam or guard failure",
    )
    require(
        note["aerial_green_votes"] == 1
        and note["ground_support"][8] >= 2
        and note["vegetation_support"][4] >= 3,
        "Missing vegetation evidence",
    )
    depths = np.asarray(note["contact_m"])
    require(
        depths.shape == (2, 2)
        and np.all((depths > 0.006) & (depths < 0.1))
        and note["contacts_per_pass"] == 65,
        "Embedded contact failure",
    )


def audit(folder=h.HOME / "trial"):
    documents = {}
    for name, pin in PINS.items():
        raw = (folder / name).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == pin, "Changed " + name)
        documents[name] = raw
    summary = json.loads(documents["receipt.json"])
    require(
        summary["batch_sha256"] == PINS["plants.jsonl"]
        and summary["ledger_sha256"] == PINS["exceptions.jsonl"]
        and summary["pins"]["V9"] == review.PIN
        and summary["pins"]["sectors"] == h.SECTORS
        and summary["preview_only"]
        and not summary["default"]
        and summary["warning"] == h.WARNING,
        "Changed registration",
    )
    proposals = [json.loads(s) for s in documents["plants.jsonl"].splitlines()]
    notes = [json.loads(s) for s in documents["exceptions.jsonl"].splitlines()]
    require(
        len(proposals)
        == len(notes)
        == len({p[0] for p in proposals})
        == summary["count"]
        == 33,
        "Changed population",
    )
    for item, note in zip(proposals, notes, strict=True):
        row(item, note)
    return summary


if __name__ == "__main__":
    print(audit()["stats"])
