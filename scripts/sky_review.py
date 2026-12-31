"""Publish the private matched sweep, joining independently delivered sector notes."""

import hashlib
import json

from scripts import growth_view as gv
from scripts.sky_lab import CONTROL, LAB
from touge.acr import _require
from touge.project import sha

SIDES = ("L", "R")
STARTS = dict(zip("ABCDEF", (0, 2200, 4500, 6800, 9050, 11300), strict=True))
EXPECTED = {(m, side) for m in range(0, 13600, 50) for side in SIDES}
KINDS = ("open", "growing", "thin", "bare", "uncertain")
TARGET = gv.SITE.parent / "sky-review"


def section(m):
    return max(key for key, start in STARTS.items() if start <= m)


def reviews(home):
    notes = {}
    for k in STARTS:
        file = home / k.lower() / "review.json"
        if not file.is_file():
            continue
        rows = json.loads(file.read_text(encoding="utf-8-sig"))
        ids = set()
        for row in rows:
            m, side = row["m"], row["side"]
            pair = (m, side)
            _require(
                type(m) is int
                and pair in EXPECTED
                and section(m) == k
                and pair not in ids,
                "Invalid review address in " + k,
            )
            _require(
                row["kind"] in KINDS
                and type(row["priority"]) is int
                and 0 <= row["priority"] <= 3,
                "Invalid status",
            )
            _require(
                all(
                    isinstance(row[key], str) and 0 < len(row[key].strip()) <= 800
                    for key in ("note", "action")
                ),
                "Missing review or action",
            )
            notes[pair] = {
                key: row[key] for key in ("kind", "priority", "note", "action")
            }
            ids.add(pair)
        _require(
            ids == {p for p in EXPECTED if section(p[0]) == k},
            "Incomplete review for " + k,
        )
    return notes


def validated(report):
    _require(
        report["id"] == "bceeb93f22d4a11d"
        and report["sources"]["index.json"] == CONTROL
        and report["flags"]
        == [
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
        ]
        and report["query"] == "mode=after&width=982&woods=1&fields=1&paving=1&broad=1",
        "Mismatched V9 and experiment",
    )
    seen = set()
    for frame in report["frames"]:
        m, side = frame["m"], frame["side"]
        pair = (m, side)
        _require(
            pair in EXPECTED
            and type(m) is int
            and pair not in seen
            and frame["file"] == f"{m}-{side}.jpg",
            "Invalid camera key",
        )
        _require(
            frame["yaw"] == (-31 if side == "L" else 31)
            and frame["pitch"] == -7
            and frame["height"] == 1.4
            and frame["lateral"] == -1.45
            and frame["fov"] == 94,
            "Unmatched cameras",
        )
        a, b = frame["views"]
        _require(
            (a["w"], a["h"]) == (982, 552)
            and all(
                a[k] == b[k] for k in ("w", "h", "plants", "strata", "guide", "tufts")
            ),
            "Changed placement or framing",
        )
        seen.add(pair)
    _require(seen == EXPECTED, "Incomplete review sweep")


def build(src, dest, notes):
    report = json.loads((src / "report.json").read_bytes())
    validated(report)
    records = []
    for group in ("lab", "v9"):
        (dest / group).mkdir(parents=True, exist_ok=True)
    for frame in sorted(report["frames"], key=lambda f: (f["m"], f["side"])):
        m, side = pair = frame["m"], frame["side"]
        names = []
        for folder, view in zip(("v9", "lab"), frame["views"], strict=True):
            raw = gv.checked(src / folder / frame["file"], view["sha256"])
            _require(raw[:2] == b"\xff\xd8" and raw[-2:] == b"\xff\xd9", "Invalid JPEG")
            rel = folder + "/" + view["sha256"] + ".jpg"
            target = dest / rel
            if not target.is_file():
                target.write_bytes(raw)
            _require(sha(target) == view["sha256"], "Stored frame changed")
            names.append(rel)
        records.append(
            {
                "m": m,
                "side": side,
                "section": section(m),
                "images": names,
                "review": notes.get(pair),
            }
        )
    payload = gv.encode(
        {
            "schema": 1,
            "control": CONTROL,
            "sweep": sha(src / "report.json"),
            "rows": records,
        }
    )
    tmp = dest / "index.tmp"
    tmp.write_bytes(payload)
    tmp.replace(dest / "index.json")
    return hashlib.sha256(payload).hexdigest()


def main():
    notes = reviews(LAB / "sectors")
    print(
        build(LAB / "sweep", TARGET, notes),
        len(notes),
        "reviewed",
        len(EXPECTED),
        "pairs",
    )


if __name__ == "__main__":
    main()
