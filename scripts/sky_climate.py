"""Audit the inputs to an ACR stage's weather selection without running a builder.

Only plain JSON and literal dictionaries in local Python source are read.
No imports from external tools and no game access.
"""

import argparse
import ast
import hashlib
import json
import math
from datetime import date
from pathlib import Path


def settings(file: Path, names: set[str]) -> dict:
    found = {}
    for stmt in ast.parse(file.read_text(encoding="utf-8-sig")).body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target = stmt.targets[0]
        elif isinstance(stmt, ast.AnnAssign):
            target = stmt.target
        else:
            continue
        if isinstance(target, ast.Name) and target.id in names:
            if target.id in found:
                raise ValueError("Ambiguous climate metadata")
            found[target.id] = ast.literal_eval(stmt.value)
    if set(found) != names:
        raise ValueError("Unsupported builder metadata")
    return found


def forecast(folder: Path, country: str) -> dict:
    weather = folder / "weather.py"
    source = folder / "export" / "scenery.py"
    profile = settings(
        weather, {"TEMPLATE", "REGIONS", "COUNTRY_REGION", "PALETTE_REGION"}
    )
    values = settings(source, {"COUNTRY_PALETTE", "DEFAULT_PALETTE"})
    code = country.strip().upper()
    if len(code) != 2 or not code.isascii() or not code.isalpha():
        raise ValueError("Expected two-letter country")
    direct = profile["COUNTRY_REGION"].get(code)
    palette = values["COUNTRY_PALETTE"].get(code)
    region = direct or profile["PALETTE_REGION"].get(
        palette or values["DEFAULT_PALETTE"]
    )
    if region not in profile["REGIONS"]:
        raise ValueError("Unknown climate assignment")
    return {
        "country": code,
        "available": sorted(profile["REGIONS"]),
        "template_reference": profile["TEMPLATE"],
        "auto_inference": region,
        "basis": "country" if direct else "palette" if palette else "fallback",
        "source_pins": [
            hashlib.sha256(p.read_bytes()).hexdigest() for p in (weather, source)
        ],
    }


def inspect(spec):
    sky = spec["Sky"]
    for field, bound in (("Latitude", 90), ("Longitude", 180), ("TimeZone", 14)):
        value = sky[field]
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or abs(value) > bound
        ):
            raise ValueError("Invalid sky location")
    day = date(sky["Year"], sky["Month"], sky["Day"])
    climate = spec.get("Weather")
    if climate is not None and (not isinstance(climate, str) or not climate.strip()):
        raise ValueError("Invalid explicit region")
    return {
        "stage": spec["Id"],
        "sky": {
            "lat": sky["Latitude"],
            "lon": sky["Longitude"],
            "utc_offset": sky["TimeZone"],
            "date": day.isoformat(),
        },
        "location_template": spec["Location"]["Template"],
        "track_template": spec["Track"]["Template"],
        "variant_templates": [row["Template"] for row in spec["Variants"]],
        "explicit_region": climate,
        "runtime_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument(
        "--builder-source", type=Path, help="Local acr_map_generator Python directory"
    )
    parser.add_argument("--country")
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    report = inspect(json.loads(raw))
    report["spec_sha256"] = hashlib.sha256(raw).hexdigest()
    if bool(args.builder_source) != bool(args.country):
        parser.error("Pass builder-source and country together")
    if args.builder_source:
        report["separate_builder_estimate"] = forecast(
            args.builder_source, args.country
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
