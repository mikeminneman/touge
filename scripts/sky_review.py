"""Publish the private matched sweep, joining independently delivered sector notes."""

import argparse
import hashlib
import json
import re
from urllib.parse import parse_qsl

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


def _drive(report):
    sources = report["sources"]
    expected = (
        "sectors",
        "crest",
        "cloud",
        "edge",
        "hakone",
        "verge",
        "litter",
        "relief",
    )
    _require(
        report["id"] == "bceeb93f22d4a11d"
        and sources["index.json"] == CONTROL
        and all(
            sources["lab-" + k + ".json"] == sha(gv.SITE / ("lab-" + k + ".json"))
            for k in expected
        )
        and report["flags"]
        == [{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}],
        "Unexpected daylight control or optional pack",
    )
    toggles = (
        "trees woods fields paving air shade radiance clouds water distance leaf edge bank "
        "shelf sectors cutface grain small foliage tips flank round hakone verge soil roll "
        "litter litterFine relief reliefFine crest asphalt aggregate tufts fineTufts understory wetTips"
    )
    wanted = dict.fromkeys(toggles.split(), "1")
    wanted.update(
        mode="after", ref="v9", feather="2", wind="0.25", width="982", phase="7"
    )
    pairs = parse_qsl(report["query"], keep_blank_values=True, strict_parsing=True)
    _require(
        len(pairs) == len(wanted) and dict(pairs) == wanted, "Changed daylight study"
    )


def validated(report, option=None):
    if option == "drive":
        _drive(report)
    elif option:
        _require(
            option in ("horizon", "horizon2", "horizon3", "sectors"),
            "Unknown follow-up",
        )
        source = (
            "lab-horizon-v" + option[-1] + ".json"
            if option in ("horizon2", "horizon3")
            else "lab-" + option + ".json"
        )
        _require(
            report["id"] == "bceeb93f22d4a11d"
            and report["sources"]["index.json"] == CONTROL
            and report["sources"][source] == sha(gv.SITE / source)
            and report["query"]
            == "mode=after&width=982&woods=1&fields=1&paving=1&" + option + "=1"
            and report["flags"]
            == [{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}],
            "Mismatched second pass",
        )
    else:
        baseline(report)
    cameras(report, option)


def baseline(report):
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


def cameras(report, option=None):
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
        if option == "drive":
            _require(
                all(
                    type(v[k]) is int and v[k] >= 0
                    for v in (a, b)
                    for k in ("added", "crests", "tufts", "rolled", "branches")
                )
                and not any(
                    a[k] for k in ("added", "crests", "tufts", "rolled", "branches")
                )
                and 0 <= b["crests"] <= 54
                and b["branches"] == 0
                and b["rolled"] <= b["tufts"]
                and b["plants"]
                == [a["plants"][0], a["plants"][1] + b["added"] + b["crests"]]
                and b["strata"][0] == a["strata"][0]
                and all(
                    sum(v["strata"][i]) == v["plants"][i]
                    for v in (a, b)
                    for i in (0, 1)
                )
                and all(
                    new >= old
                    for old, new in zip(a["strata"][1], b["strata"][1], strict=True)
                )
                and b["strata"][1][2] - a["strata"][1][2] >= b["crests"],
                "Unexpected driver population",
            )
            a = {**a, "plants": b["plants"], "strata": b["strata"], "tufts": b["tufts"]}
        if option == "sectors":
            extra = b["added"]
            _require(
                type(extra) is int
                and 0 <= extra
                and a["added"] == 0
                and len(b["plants"]) == 2
                and b["plants"] == [a["plants"][0], a["plants"][1] + extra]
                and b["strata"][0] == a["strata"][0]
                and len(b["strata"]) == 2
                and sum(b["strata"][1]) == sum(a["strata"][1]) + extra
                and (extra or a["sha256"] == b["sha256"]),
                "Changes outside additions",
            )
            a = {**a, "plants": b["plants"], "strata": b["strata"]}
        _require(
            (a["w"], a["h"]) == (982, 552)
            and all(
                a[k] == b[k] for k in ("w", "h", "plants", "strata", "guide", "tufts")
            ),
            "Changed placement or framing",
        )
        seen.add(pair)
    _require(seen == EXPECTED, "Incomplete review sweep")


def collect(src, dest, notes, option=None):
    report = json.loads((src / "report.json").read_bytes())
    validated(report, option)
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
        if option:
            a, b = frame["views"]
            records[-1].update(
                count=(b["added"] + b["crests"])
                if option == "drive"
                else b["added" if option == "sectors" else "horizon"],
                changed=a["sha256"] != b["sha256"],
            )
    return records


def build(src, dest, notes, runs=None):
    records = collect(src, dest, notes)
    pins = {}
    for key, path in (runs or {}).items():
        compare = collect(path, dest, notes, key)
        for row, new in zip(records, compare, strict=True):
            _require(
                (row["m"], row["side"]) == (new["m"], new["side"]), "Unmatched address"
            )
            row[key] = {k: new[k] for k in ("count", "changed", "images")}
        pins[key] = sha(path / "report.json")
    payload = gv.encode(
        {
            "schema": 1,
            "control": CONTROL,
            "sweep": sha(src / "report.json"),
            "runs": pins,
            "driveQuery": json.loads((runs["drive"] / "report.json").read_bytes())[
                "query"
            ]
            if runs and "drive" in runs
            else None,
            "rows": records,
        }
    )
    tmp = dest / "index.tmp"
    tmp.write_bytes(payload)
    tmp.replace(dest / "index.json")
    return hashlib.sha256(payload).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--horizon")
    parser.add_argument("--horizon2")
    parser.add_argument("--horizon3")
    parser.add_argument("--sectors")
    parser.add_argument("--drive")
    runs = {}
    for key, label in vars(parser.parse_args()).items():
        if label:
            _require(
                re.fullmatch(r"[a-z][a-z0-9-]{0,31}", label), "Use a local sweep name"
            )
            runs[key] = LAB / label
    notes = reviews(LAB / "sectors")
    print(
        build(LAB / "sweep", TARGET, notes, runs),
        len(notes),
        "reviewed",
        len(EXPECTED),
        "pairs",
    )


if __name__ == "__main__":
    main()
