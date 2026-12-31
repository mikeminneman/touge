"""Publish two checked, local camera sweeps as a separate Skyline gallery."""

import argparse
import hashlib
import io
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qsl

from PIL import Image

from scripts import growth_view as gv
from scripts import sky_review as review
from scripts.sky_lab import CONTROL, LAB
from touge.acr import _require
from touge.project import sha

TARGET = review.TARGET.parent / "sky-pair"
PARENT = "9b061f426e0ecbdfaf3021e65abc88f183a1f3715f4ea7fa27c8350176db73f6"
MODES = {"ridge": "tour", "rainy": "storm"}
ROOTS = ("guide", "plants", "strata", "added", "crests", "extended")
EXTRAS = "landmark gain glass lake soilface rim brush threshold footing ink cast course"
PINS = {
    "ridge": "f6ea31584c1eea8747c34f5aed3850844d504fa6e57eb76cccc66bb13d14b392",
    "rainy": "eba1f1c191a6cc90c0c0992acfbf5a04eb9957c5621d8225a31773f5e4f90349",
}
RERUN = {
    "primary": "811590845453cdd6629557a362b1a15fc0acc65f05e3fb38d2c30a47358f82ce",
    "fallback": "0e2546746d71427e00729189e41dd1bdd97daf7b73c3e30e4e2485763f778cb7",
}
RETRY_FILE = "1300-R.jpg"
HEX = re.compile(r"[a-f0-9]{64}")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def option(query, name, expected):
    """Pin the exact UTF-8 query independently of later preset changes."""
    _require(
        name in MODES and digest(query.encode()) == expected, "Changed scene query"
    )
    pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True)
    settings = dict(pairs)
    fixed = dict(parse_qsl(review.QUERIES[MODES[name]]))
    fixed.update(dict.fromkeys(EXTRAS.split(), "1"))
    if name == "rainy":
        fixed.update(wetGrain="1", impacts="1", filmEdges="1")
    _require(
        len(settings) == len(pairs) and fixed == settings,
        "Unmatched weather, clock or view",
    )
    return settings


def sources(report, settings, old):
    """Verify the captured data, without pinning the future viewer's code."""
    data = report["sources"]
    _require(
        all(HEX.fullmatch(v) for v in data.values())
        and data.get("index.json") == CONTROL
        and data.get(review.SPRAYS + ".bin") == review.SPRAYS,
        "Missing registration",
    )
    for file, pin in old["sources"].items():
        if file.endswith(".json"):
            _require(data.get(file) == pin, "Changed original registration " + file)
    for key in (
        "growth.mjs",
        "growth-render.mjs",
        "growth-shaders.mjs",
        "sky-scenes.mjs",
    ):
        _require(key in data, "Missing viewer source " + key)
    for file, pin in data.items():
        if file.endswith((".bin", ".dds")):
            _require(file == pin + Path(file).suffix, "Wrong packet digest")
    for flag in ("landmark", "threshold", "rim", "ink", "course"):
        if settings.get(flag) != "1":
            continue
        file = "lab-" + flag + ".json"
        _require(file in data, "Missing registration " + file)
        doc = json.loads(gv.checked(gv.SITE / file, data[file]))
        packet = doc["packet"]["file"]
        _require(
            packet in data and packet.endswith((".bin", ".dds")),
            "Unloaded " + flag + " packet",
        )


def matched(report, name, pin, old):
    settings = option(report["query"], name, pin)
    _require(
        all(report[k] == old[k] for k in ("id", "length", "flags")),
        "Changed registration, length or V9 split",
    )
    sources(report, settings, old)
    review.cameras(report, MODES[name])
    _require(
        len({row["views"][1]["sha256"] for row in report["frames"]})
        == len(review.EXPECTED),
        "Duplicate camera photo",
    )
    return {(row["m"], row["side"]): row for row in report["frames"]}


def images(frame):
    a, b = frame["views"]
    _require(all(HEX.fullmatch(v["sha256"]) for v in (a, b)), "Invalid photo digest")
    return {
        "images": ["v9/" + a["sha256"] + ".jpg", "lab/" + b["sha256"] + ".jpg"],
        "count": b["plants"][1] - a["plants"][1],
        "extended": b["extended"],
        "crests": b["crests"],
        "changed": a["sha256"] != b["sha256"],
    }


def aligned(original, other):
    for before, after in zip(original["views"], other["views"], strict=True):
        _require(
            all(before[field] == after[field] for field in ROOTS),
            "Changed guide or planting at " + original["file"],
        )
    _require(
        original["views"][0]["sha256"] == other["views"][0]["sha256"],
        "Different V9 pixels at " + original["file"],
    )


def rerun(primary, fallback, old, pin):
    """Use one whole repeated exposure only when its original V9 control failed."""

    def header(doc):
        return {k: v for k, v in doc.items() if k != "frames"}

    def metadata(frame):
        return {
            **frame,
            "views": [
                {k: v for k, v in view.items() if k != "sha256"}
                for view in frame["views"]
            ],
        }

    _require(
        primary.get("version") and header(primary) == header(fallback),
        "Different browser, inputs or options in reshoot",
    )
    baseline = {v["file"]: v["views"][0]["sha256"] for v in old["frames"]}
    first, second = (matched(doc, "rainy", pin, old) for doc in (primary, fallback))
    changes = []
    for pair, frame in first.items():
        other = second[pair]
        _require(
            metadata(frame) == metadata(other), "Camera or draw changed in reshoot"
        )
        file = frame["file"]
        if frame["views"][0]["sha256"] != baseline[file]:
            _require(
                file == RETRY_FILE and other["views"][0]["sha256"] == baseline[file],
                "No exact registered reshoot for " + file,
            )
            changes.append((frame, other))
    _require(len(changes) == 1, "Reshoot must repair exactly one control")
    original, repeated = changes[0]
    receipt = {
        **RERUN,
        "file": RETRY_FILE,
        "primaryControl": original["views"][0]["sha256"],
        "fallbackControl": repeated["views"][0]["sha256"],
        "primaryCandidate": original["views"][1]["sha256"],
        "fallbackCandidate": repeated["views"][1]["sha256"],
    }
    selected = [repeated if f["file"] == RETRY_FILE else f for f in primary["frames"]]
    return {**primary, "frames": selected}, receipt


def paired(parent, earlier, reports, pins):
    """Match by address, including the independent candidate population by stratum."""
    _require(
        parent["schema"] == 1 and parent["control"] == CONTROL,
        "Unregistered parent gallery",
    )
    old, current = {}, {}
    for name, previous in MODES.items():
        prior = earlier[previous]
        review.validated(prior, previous)
        old[name] = {(r["m"], r["side"]): r for r in prior["frames"]}
        current[name] = matched(reports[name], name, pins[name], prior)
    dry, wet = (reports[key]["sources"] for key in MODES)
    _require(
        all(dry[key] == wet[key] for key in dry.keys() & wet.keys()),
        "Inconsistent sources between captures",
    )
    rows = []
    for pair, row in zip(sorted(review.EXPECTED), parent["rows"], strict=True):
        _require((row["m"], row["side"]) == pair, "Wrong parent camera order")
        result = {"m": pair[0], "side": pair[1]}
        for name, previous in MODES.items():
            base, frame = old[name][pair], current[name][pair]
            _require(images(base) == row[previous], "Unmatched parent receipt")
            aligned(base, frame)
            result[name] = images(frame)
        left, right = (current[key][pair] for key in MODES)
        aligned(left, right)
        a, b = left["views"][1], right["views"][1]
        _require(
            all(a[k] == b[k] for k in ("tufts", "rolled", "branches")),
            "Different submitted vegetation at " + left["file"],
        )
        rows.append(result)
    return rows


def photo(path, pin):
    raw = gv.checked(path, pin)
    _require(raw.endswith(b"\xff\xd9"), "Truncated photo")
    with Image.open(io.BytesIO(raw), formats=["JPEG"]) as img:
        _require(img.size == (982, 552) and img.mode == "RGB", "Wrong JPEG framing")
        img.load()
    return raw


def store(path, raw):
    """Write new content first and replace only the separate index at the end."""
    if path.is_file() and path.suffix == ".jpg":
        _require(sha(path) == path.stem, "Changed stored photo")
        return
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        handle.write(raw)
    tmp = Path(handle.name)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def build(runs, pins, home=LAB, gallery=review.TARGET, dest=TARGET, *, fallback=None):
    expected = gallery.parent.resolve() / "sky-pair"
    _require(
        dest.resolve() == expected
        and gallery.resolve() != expected
        and all((dest / k).resolve() == expected / k for k in ("v9", "lab")),
        "Only the separate sky-pair folder may receive images",
    )
    source = gallery / "index.json"
    parent = json.loads(gv.checked(source, PARENT))
    earlier = {
        old: json.loads(
            gv.checked(home / (old + "01gallery") / "report.json", parent["runs"][old])
        )
        for old in MODES.values()
    }
    files = {k: runs[k] / "report.json" for k in MODES}
    raw = {k: files[k].read_bytes() for k in MODES}
    reports = {k: json.loads(value) for k, value in raw.items()}
    hashes = {k: digest(value) for k, value in raw.items()}
    extra = {}
    if fallback is not None:
        _require(
            hashes["rainy"] == RERUN["primary"], "Unregistered primary weather sweep"
        )
        repeat = json.loads(gv.checked(fallback / "report.json", RERUN["fallback"]))
        original = reports["rainy"]
        reports["rainy"], extra["rerun"] = rerun(
            original, repeat, earlier["storm"], pins["rainy"]
        )
        # Check the unselected files too. Never synthesize a V9/candidate pair.
        for folder, report in ((runs["rainy"], original), (fallback, repeat)):
            for frame in report["frames"]:
                if (frame["file"] == RETRY_FILE) == (folder == fallback):
                    continue
                for branch, view in zip(("v9", "lab"), frame["views"], strict=True):
                    gv.checked(folder / branch / frame["file"], view["sha256"])
    rows = paired(parent, earlier, reports, pins)
    for row in rows:
        filename = f"{row['m']}-{row['side']}.jpg"
        reference = row["ridge"]["images"][0]
        photo(gallery / reference, Path(reference).stem)
        for k in MODES:
            folder = (
                fallback
                if k == "rainy" and fallback is not None and filename == RETRY_FILE
                else runs[k]
            )
            ref, candidate = row[k]["images"]
            control = gv.checked(folder / "v9" / filename, Path(ref).stem)
            if k == "rainy":
                store(dest / reference, control)
            store(
                dest / candidate,
                photo(folder / "lab" / filename, Path(candidate).stem),
            )
    _require(
        sha(source) == PARENT
        and all(sha(files[k]) == hashes[k] for k in MODES)
        and (fallback is None or sha(fallback / "report.json") == RERUN["fallback"]),
        "A gallery changed during verification",
    )
    content = gv.encode(
        {
            "schema": 1,
            "control": CONTROL,
            "parent": PARENT,
            "runs": hashes,
            **extra,
            **{k + "Query": reports[k]["query"] for k in MODES},
            "rows": rows,
        }
    )
    store(dest / "index.json", content)
    return digest(content)


def local(label):
    _require(re.fullmatch(r"[a-z][a-z0-9-]{0,31}", label), "Use a local sweep name")
    place = LAB / label
    _require(place.resolve().parent == LAB.resolve(), "Not a local sweep")
    return place


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in MODES:
        parser.add_argument("--" + k, required=True)
    parser.add_argument("--rainy-rerun")
    args = vars(parser.parse_args())
    paths = {k: local(args[k]) for k in MODES}
    fallback = local(args["rainy_rerun"]) if args["rainy_rerun"] else None
    print(build(paths, PINS, fallback=fallback), len(review.EXPECTED), "paired cameras")


if __name__ == "__main__":
    main()
