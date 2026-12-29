"""Offline route setup and the record of a local generation."""

import hashlib
import json
import math
import re

import numpy as np
import shapely as sh

from . import acr, survey

STEPS = [
    (
        "fetch",
        "Check licensed survey coverage and cache ground + imagery",
        "cloud.json",
    ),
    (
        "reconstruct",
        "Trace paint and review shoulders, drains and barriers",
        "width-audit.json",
    ),
    ("validate", "Check height residuals, crossfall and mesh seams", "mesh.npz"),
    ("export", "Verify collision geometry and timing", "report.json"),
    ("scenery", "Review geographic objects and saved corrections", "scenery.geojson"),
    ("notes", "Check section decisions against the fitted frame", "demo/sections.json"),
]


def footprint(line, section):
    start, length, radius = (section[k] for k in ("start", "length", "radius"))
    if (
        not all(math.isfinite(v) for v in (start, length, radius, line.length))
        or start < 0
        or length < 100
        or start + length > line.length
        or radius <= 0
    ):
        raise ValueError(
            "Choose a complete section within the route, at least 100 m, with a positive radius"
        )
    xy = survey.stations(
        line, np.linspace(start, start + length, int(np.ceil(length)) + 1)
    )
    sheets = survey.tiles(sh.LineString(xy).buffer(max(10, radius)))
    if len(sheets) > 8:
        raise ValueError("Split long projects into batches of at most eight tiles")
    return xy, sheets


def plan(path, config):
    line = survey.route(path)
    section = config["section"]
    _, sheets = footprint(line, section)
    return {
        "project": path.stem,
        "guide_metres": round(line.length, 2),
        "section": section,
        "provider": "Virtual Shizuoka FY2019 LP",
        "requested_sheets": sorted(sheets),
        "coverage": "Grid intersection only. Fetch checks provider availability.",
        "steps": [
            {"command": cmd, "purpose": purpose, "output": output}
            for cmd, purpose, output in STEPS
            if section.get("refine_width") or cmd != "notes"
        ],
        "optional": "Review ambiguous sections with a person or skill. Build privately after validation.",
    }


def create(path, args):
    if args.length is None or not (args.credit or "").strip():
        raise ValueError(
            "Provide --length in metres and --credit for your route source"
        )
    name = (args.name or path.stem.replace("_", " ").title()).strip()
    if not name:
        raise ValueError("Enter a stage name")
    section = {
        "start": args.start,
        "length": args.length,
        "spacing": 0.2,
        "across": 0.2,
        "radius": 35,
        "refine_width": True,
    }
    config = {
        "section": section,
        "stage": {"name": name, "location": name, "route_credit": args.credit.strip()},
    }
    result = plan(path, config)
    with path.with_suffix(".toml").open("x", encoding="utf8", newline="\n") as stream:
        for title, fields in config.items():
            stream.write(f"[{title}]\n")
            for key, value in fields.items():
                stream.write(
                    f"{key} = {json.dumps(value, ensure_ascii=False, allow_nan=False)}\n"
                )
            stream.write("\n")
    return result


def identity(name, stage):
    credit = stage.get(
        "route_credit", acr.HAKONE_CREDITS[0] if name == "hakone" else ""
    )
    if not credit.strip():
        raise ValueError("Set stage.route_credit to the source of the guide")
    return {
        "location": stage.get("location", name.title()),
        "attribution": [credit, acr.HAKONE_CREDITS[1]],
    }


def builder_ids(name, reverse):
    slug = re.sub("[^a-zA-Z0-9]", "", name)
    if not slug:
        raise ValueError("Use letters or digits for a build ID")
    location = "Touge" + slug[0].upper() + slug[1:]
    if slug != name:
        location += hashlib.sha256(name.encode()).hexdigest()[:8]
    return location, location + ("Reverse" if reverse else "Pilot")


def receipt(path, config, folder, dest):
    def sha(file):
        with file.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    inputs = [
        path.with_suffix(ext)
        for ext in (
            ".geojson",
            ".toml",
            ".width.json",
            ".overrides.json",
            ".sections.json",
            ".references.json",
            ".lake.geojson",
            ".satellite.json",
        )
    ]
    report = plan(path, config)
    report["inputs_sha256"] = {p.name: sha(p) for p in inputs if p.is_file()}
    report["export_sha256"] = {
        key: sha(dest / key) for key in ("stage.json", "collision.glb")
    }
    for step in report["steps"]:
        step["present"] = (folder / step["output"]).is_file()
    survey.write_json(folder / "generation.json", report)
    return report
