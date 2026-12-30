"""Offline route setup and the record of a local generation."""

import hashlib
import json
import math
import re
import tomllib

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


def guide_path(path, config):
    """Allow multiple independent stages on one versioned guide."""
    guide = config.get("guide", path.stem)
    if not isinstance(guide, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", guide):
        raise ValueError("Expected a guide ID in the same routes directory")
    source = path.with_name(guide + ".geojson")
    section = config.get("section", {})
    if section.get("centre_priors") and section.get("guide_sha256") != sha(source):
        raise ValueError("Centre priors need review against this guide")
    if type(section.get("sparse_photo_prior", False)) is not bool:
        raise ValueError("Expected a boolean for sparse_photo_prior")
    return source


def region_path(path, suffix):
    """Share a reviewed regional input, without inheriting another stage's edits."""
    if suffix not in {".satellite.json", ".lake.geojson", ".references.json"}:
        raise ValueError("Only regional imagery and water can be shared")
    config = path.with_suffix(".toml")
    name = path.stem
    if config.is_file():
        name = tomllib.loads(config.read_text(encoding="utf8")).get("region", name)
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Expected a local region ID")
    return path.with_name(name + suffix)


def batches(sheets):
    keys = list(sheets)
    return [keys[i : i + 8] for i in range(0, len(keys), 8)]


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
    budget = section.get("max_batches", 1)
    if type(budget) is not int or not 1 <= budget <= 3:
        raise ValueError("Choose between one and three survey batches")
    if len(sheets) > 8 * budget:
        raise ValueError("Split long projects into batches of at most eight tiles")
    return xy, sheets


def plan(path, config):
    guide = guide_path(path, config)
    line = survey.route(guide)
    section = config["section"]
    _, sheets = footprint(line, section)
    return {
        "project": path.stem,
        "guide": guide.name,
        "survey_batches": batches(sheets),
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
    write_config(path, config)
    return result


def write_config(path, config):
    """Save a new project's tables without replacing existing decisions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".toml").open("x", encoding="utf8", newline="\n") as stream:
        for title, fields in config.items():
            stream.write(f"[{title}]\n")
            for key, value in fields.items():
                stream.write(
                    f"{key} = {json.dumps(value, ensure_ascii=False, allow_nan=False)}\n"
                )
            stream.write("\n")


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


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def input_hashes(path, config):
    inputs = [guide_path(path, config)] + [
        path.with_suffix(ext)
        for ext in (
            ".toml",
            ".width.json",
            ".overrides.json",
            ".rails.toml",
            ".rail_links.toml",
            ".sections.json",
        )
    ]
    inputs.extend(
        region_path(path, ext)
        for ext in (".references.json", ".lake.geojson", ".satellite.json")
    )
    return {p.name: sha(p) for p in inputs if p.is_file()}


def receipt(path, config, folder, dest):
    report = plan(path, config)
    report["inputs_sha256"] = input_hashes(path, config)
    report["export_sha256"] = {
        key: sha(dest / key) for key in ("stage.json", "collision.glb")
    }
    for step in report["steps"]:
        step["present"] = (folder / step["output"]).is_file()
    survey.write_json(folder / "generation.json", report)
    return report
