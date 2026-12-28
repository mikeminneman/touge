"""Section observations belong to one survey frame. They never edit the mesh."""

import hashlib
import json
import math
import re
import shutil
import tomllib
from pathlib import Path

from .survey import write_json

LIMITS = {"label": 100, "step": 60, "source": 240, "note": 4000}
FIELDS = {"id", "start", "end", "state", *LIMITS}


def validate(document, survey):
    if (
        not isinstance(document, dict)
        or document.keys() != {"version", "project", "frame", "sections"}
        or type(document["version"]) is not int
        or document["version"] != 1
        or document["project"] != survey["project"]
        or document["frame"] != survey["frame"]
        or not isinstance(document["sections"], list)
    ):
        raise ValueError(
            "Section notes must match the current project and survey frame"
        )
    seen = set()
    rows = survey["rows"]
    for i, item in enumerate(document["sections"]):
        if not isinstance(item, dict) or item.keys() != FIELDS:
            raise ValueError(f"Unexpected fields in section {i + 1}")
        key = item["id"]
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
            or key in seen
        ):
            raise ValueError(f"Invalid or duplicate section id at {i + 1}")
        seen.add(key)
        for field, limit in LIMITS.items():
            value = item[field]
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f"{key} needs {field} (1–{limit} characters)")
        if item["state"] not in ("open", "checked", "verified"):
            raise ValueError(f"{key} has an unknown review state")
        a, b = item["start"], item["end"]
        if (
            not all(
                type(x) in (float, int)
                and rows[0]["s"] <= x <= rows[-1]["s"]
                and math.isfinite(x)
                for x in (a, b)
            )
            or a > b
        ):
            raise ValueError(f"{key} needs an ordered range inside this survey")
    return document


def load(path, folder, draft=None):
    data = json.loads((folder / "demo/width.json").read_bytes())
    if data["project"] != path.stem:
        raise ValueError("Wrong project in width evidence")
    source = draft or path.with_suffix(".sections.json")
    if draft or source.exists():
        document = json.loads(source.read_bytes())
    else:
        document = {key: data[key] for key in ("version", "project", "frame")}
        document["sections"] = []
    return validate(document, data), data


def review(path, folder, key):
    """Print a focused handoff for a person, skill or model. No network call."""
    document, survey = load(path, folder)
    section = next((s for s in document["sections"] if s["id"] == key), None)
    if section is None:
        raise ValueError("Choose a saved note ID from touge notes")
    start, end = section["start"], section["end"]
    evidence = folder / "demo/width.json"
    return {
        "project": path.stem,
        "frame": survey["frame"],
        "section": section,
        "survey": evidence.as_posix(),
        "survey_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
        "notes": path.with_suffix(".sections.json").as_posix(),
        "warnings": [
            r for r in survey["runs"] if start <= r["end"] and end >= r["start"]
        ],
        "instruction": "Use $touge-road-review. Record evidence, uncertainty and a proposed action in a separate section draft. Preserve observations, coordinates and unresolved warnings.",
    }


def publish(path, folder, *, site=False, full=False):
    document, _ = load(path, folder)
    demo = folder / "demo"
    write_json(demo / "sections.json", document)
    if site:
        generated = Path("site/generated")
        if path.stem == "hakone":
            if full:
                shutil.copy2(path, "site/route.geojson")
                shutil.copytree(demo, generated, dirs_exist_ok=True)
        else:
            root = generated / "projects" / path.stem
            root.mkdir(parents=True, exist_ok=True)
            for asset in (
                "style.css",
                "mark.svg",
                "width.html",
                "width.css",
                "width.js",
                "width-model.js",
                "width-plots.js",
                "sections.html",
                "sections.css",
                "sections.js",
            ):
                shutil.copy2(Path("site") / asset, root / asset)
            generated = root / "generated"
            config = tomllib.loads(path.with_suffix(".toml").read_text(encoding="utf8"))
            survey = json.loads((demo / "width.json").read_bytes())
            survey["routeCredit"] = config["stage"]["route_credit"]
            write_json(generated / "width.json", survey)
        generated.mkdir(parents=True, exist_ok=True)
        if path.stem == "hakone" and not full:
            shutil.copy2(demo / "width.json", generated / "width.json")
        shutil.copy2(demo / "sections.json", generated / "sections.json")
    return document
