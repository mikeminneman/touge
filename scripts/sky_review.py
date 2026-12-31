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
DRIVES = ("drive", "tour", "storm")
PASSES = ("horizon", "horizon2", "horizon3", "sectors", *DRIVES)
DRIVE_PACKS = (
    "sectors",
    "crest",
    "cloud",
    "edge",
    "hakone",
    "verge",
    "litter",
    "relief",
)
TOUR_PACKS = (
    "stand",
    "second",
    "shoulder2",
    "mikuni",
    "horizon-v4",
    "return",
    "ridge-hedge",
)
SPRAYS = "63f12793225325b8aa58abe955e434e5655bd79efa0524600ed2f11e78c18c78"
# Fixed scene queries, independent of later changes to live presets.
TOUR_BASE = (
    "mode=after&ref=v9&trees=1&woods=1&fields=1&paving=1&air=1&shade=1&radiance=1&"
    "clouds=1&water=1&distance=1&leaf=1&sprays=1&bank=1&shelf=1&sectors=1&"
    "cutface=1&grain=1&small=1&foliage=1&tips=1&flank=1&round=1&hakone=1&verge=1&"
    "soil=1&roll=1&litter=1&litterFine=1&relief=1&reliefFine=1&feather=2&crest=1&"
    "asphalt=1&aggregate=1&tufts=1&fineTufts=1&understory=1&wetTips=1&cover=1&"
    "cardEdges=1&cloudDome=1&cloudLight=1&horizonCache=1&reliefJoin=1&stand=1&"
    "returnTrees=1&meadowSoft=1&meadow=1&mikuni=1&mikuniChip=1&trim=1&canopy=1&"
    "canopyFine=1&second=1&shoulder2=1&atlasEdges=1"
)
QUERIES = {
    "tour": TOUR_BASE + "&wind=0.25&width=982&phase=7",
    "storm": TOUR_BASE
    + "&weather=shower&front=1&veil=1&cycle=1&rain=1&mirror=1&runoff=1&wetAprons=1&wind=0.65&width=982&phase=10",
}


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
    _require(
        report["id"] == "bceeb93f22d4a11d"
        and sources["index.json"] == CONTROL
        and all(
            sources["lab-" + k + ".json"] == sha(gv.SITE / ("lab-" + k + ".json"))
            for k in DRIVE_PACKS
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


def _scene(report, option):
    """Validate private inputs, independently of current viewer code revisions."""
    sources = report["sources"]
    query = report["query"]
    _require(
        option in QUERIES and query == QUERIES[option],
        "Changed gallery scene or phase",
    )
    packs = [*DRIVE_PACKS, *TOUR_PACKS]
    if option == "storm":
        packs.append("runoff")
    _require(sources.get(SPRAYS + ".bin") == SPRAYS, "Missing Sprays packet")
    required = [
        "woods.json",
        "surface.json",
        "ridge.json",
        "hardstanding.json",
        *("lab-" + k + ".json" for k in packs),
    ]
    _require(
        report["id"] == "bceeb93f22d4a11d"
        and report.get("length") == 13596.883177445034
        and sources.get("index.json") == CONTROL
        and all(sources.get(name) == sha(gv.SITE / name) for name in required)
        and report["flags"]
        == [{"mode": "split", "ref": "v9", "split": 100}, {"mode": "after"}],
        "Unexpected scene control or optional pack",
    )


def validated(report, option=None):
    if option == "drive":
        _drive(report)
    elif option in ("tour", "storm"):
        _scene(report, option)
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


def _counts(values, n):
    return (
        isinstance(values, list)
        and len(values) == n
        and all(type(i) is int and i >= 0 for i in values)
    )


def _population(a, b, option):
    """Count submitted roots once. Branches and tufts replace or refine them."""
    modern = option in ("tour", "storm")
    counters = ("added", "crests", "tufts", "rolled", "branches")
    if modern:
        counters += ("extended",)
    _require(
        all(
            _counts(v.get("plants"), 2)
            and isinstance(v.get("strata"), list)
            and len(v["strata"]) == 2
            and all(_counts(cohort, 3) for cohort in v["strata"])
            and all(type(v.get(k)) is int and v[k] >= 0 for k in counters)
            and [sum(cohort) for cohort in v["strata"]] == v["plants"]
            for v in (a, b)
        ),
        "Invalid driver population",
    )
    extended = b["extended"] if modern else 0
    _require(
        not any(a[k] for k in counters)
        and extended <= 192
        and b["crests"] <= 54
        and b["branches"] <= (sum(s[2] for s in b["strata"]) if modern else 0)
        and b["rolled"] <= b["tufts"]
        and b["plants"]
        == [a["plants"][0], a["plants"][1] + b["added"] + b["crests"] + extended]
        and b["strata"][0] == a["strata"][0]
        and all(
            new >= old for old, new in zip(a["strata"][1], b["strata"][1], strict=True)
        )
        and b["strata"][1][2] - a["strata"][1][2] >= b["crests"] + extended,
        "Unexpected driver population",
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
        if option in DRIVES:
            _population(a, b, option)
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


def collect(src, dest, notes, option=None, guides=None):
    report = json.loads((src / "report.json").read_bytes())
    validated(report, option)
    records = []
    for group in ("lab", "v9"):
        (dest / group).mkdir(parents=True, exist_ok=True)
    for frame in sorted(report["frames"], key=lambda f: (f["m"], f["side"])):
        m, side = pair = frame["m"], frame["side"]
        if guides is not None:
            guide = frame["views"][0]["guide"]
            if option is None:
                guides[pair] = guide
            else:
                _require(guide == guides[pair], "Changed guide at matched address")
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
            if option in DRIVES:
                count = b["plants"][1] - a["plants"][1]
                if option != "drive":
                    records[-1].update(extended=b["extended"], crests=b["crests"])
            else:
                count = b["added" if option == "sectors" else "horizon"]
            records[-1].update(count=count, changed=a["sha256"] != b["sha256"])
    return records


def build(src, dest, notes, runs=None):
    guides = {}
    records = collect(src, dest, notes, guides=guides)
    pins = {}
    queries = {"driveQuery": None}
    for key, path in (runs or {}).items():
        digest = sha(path / "report.json")
        compare = collect(path, dest, notes, key, guides)
        for row, new in zip(records, compare, strict=True):
            _require(
                (row["m"], row["side"]) == (new["m"], new["side"]), "Unmatched address"
            )
            fields = ("count", "changed", "images")
            if key in ("tour", "storm"):
                fields += ("extended", "crests")
            row[key] = {k: new[k] for k in fields}
        if key in DRIVES:
            queries[key + "Query"] = json.loads((path / "report.json").read_bytes())[
                "query"
            ]
        _require(digest == sha(path / "report.json"), "Sweep changed while collecting")
        pins[key] = digest
    payload = gv.encode(
        {
            "schema": 1,
            "control": CONTROL,
            "sweep": sha(src / "report.json"),
            "runs": pins,
            **queries,
            "rows": records,
        }
    )
    tmp = dest / "index.tmp"
    tmp.write_bytes(payload)
    tmp.replace(dest / "index.json")
    return hashlib.sha256(payload).hexdigest()


def retain(home, index, runs):
    """Adding one new scene to the local gallery must keep its previous passes."""
    if not index.is_file():
        return runs
    current = json.loads(index.read_bytes())
    _require(
        current["schema"] == 1
        and current["control"] == CONTROL
        and current["sweep"] == sha(home / "sweep" / "report.json"),
        "Different first sweep",
    )
    missing = current["runs"].keys() - runs.keys()
    if not missing:
        return runs
    _require(missing.issubset(PASSES), "Unknown existing comparison")
    by_digest = {
        sha(path): path.parent
        for path in sorted(home.glob("*/report.json"))
        if re.fullmatch(r"[a-z][a-z0-9-]{0,31}", path.parent.name)
    }
    combined = runs.copy()
    for key in sorted(missing):
        digest = current["runs"][key]
        _require(digest in by_digest, "Missing earlier sweep for " + key)
        combined[key] = by_digest[digest]
    return {name: combined[name] for name in PASSES if name in combined}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in PASSES:
        parser.add_argument("--" + name)
    runs = {}
    for key, label in vars(parser.parse_args()).items():
        if label:
            _require(
                re.fullmatch(r"[a-z][a-z0-9-]{0,31}", label), "Use a local sweep name"
            )
            runs[key] = LAB / label
    runs = retain(LAB, TARGET / "index.json", runs)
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
