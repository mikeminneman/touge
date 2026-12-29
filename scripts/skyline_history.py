"""Make a private archive index for the Skyline drive log. All game access is read-only."""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import pilot_files

FILES = pilot_files.STAGES["skyline"]
SHOTS = ("start", "intro", "park")


def captures(root, number, report):
    """Only include locally registered game captures for this exact review."""
    folder = root / "drive" / f"b{number}"
    path = folder / "captures.json"
    if not path.is_file():
        return {}
    entry = json.loads(path.read_bytes())
    _require(entry.get("report") == report, "Capture registered for another package")
    result = {}
    for tag, view in entry["views"].items():
        _require(tag in SHOTS, "Unrecognised view")
        photo = folder / f"{tag}.jpg"
        _require(
            photo.is_file()
            and sha(photo) == view["sha256"]
            and isinstance(view["caption"], str)
            and 1 <= len(view["caption"]) <= 500,
            "Changed or incomplete capture",
        )
        result[tag] = view["caption"]
    return result


def rows(root, manifests, live=None):
    """Only the local archive and public-friendly measurements enter the web page."""
    candidates = {}
    for file in manifests:
        run = json.loads(file.read_bytes())
        if run.get("id") != "TougeSkylinePilot":
            continue
        report = file.parent / run["report"]
        costs = file.with_suffix(".cost.json")
        if report.exists() and costs.exists():
            candidates[sha(report)] = (run, file.parent, json.loads(costs.read_bytes()))
    out = []
    for path in (root / "history").glob("b*/index.json"):
        data = json.loads(path.read_bytes())
        number = data["archive"]
        _require(
            type(number) is int
            and 0 < number < 10000
            and path.parent.name == f"b{number}"
            and data["project"] == "skyline",
            "Invalid history folder",
        )
        digest = data["hashes"]["report"]
        if digest not in candidates:
            continue
        run, base, cost = candidates[digest]
        index = data["build"]
        _require(
            cost["stage"] == "skyline"
            and cost["collision_sha256"] == data["hashes"]["collision.glb"]
            and index["triangles"] == cost["builder"]["merged_triangles"]
            and index["package_bytes"] == cost["package_bytes"]
            and re.fullmatch("[0-9a-f]{64}", cost["stage_ucas_sha256"]),
            "Archive does not match its package review",
        )
        matches = False
        if live is not None and live.get(FILES[1]) == cost["stage_ucas_sha256"]:
            source = base / run["source"]
            matches = all(
                (source / k).is_file() and sha(source / k) == live[k] for k in FILES
            )
        flags = [
            name
            for key, name in (
                ("foothills", "Surveyed slopes"),
                ("apron_edges", "Paving edges"),
                ("apron_review", "Surveyed inlets"),
                ("branch_apron", "Branch paving"),
                ("coping", "Continuous coping"),
                ("fork_paint", "Fork paint"),
                ("center_dashes", "Centre dashes"),
                ("fixtures", "Signs"),
                ("island", "Island"),
                ("gutters", "Gutters"),
                ("grove", "Distant forest"),
                ("canopy_shade", "Shaded verge"),
                ("terrain_guard", "Refined shoulders"),
                ("grove_detail", "Leaf texture"),
            )
            if run.get(key) is True
        ]
        if run.get("walls") in ("weathered", "compact"):
            flags.append(run["walls"].capitalize() + " roadsides")
        if "flank_trial" in run or "flank_paint" in data:
            trial = run.get("flank_trial")
            review = data.get("flank_paint", {})
            _require(
                trial in ("core", "extended")
                and review.get("trial") == trial
                and review.get("sha256") == run.get("flank_sha256")
                and re.fullmatch("[0-9a-f]{64}", review.get("sha256", "")),
                "Archived flank trial differs from its package",
            )
            flags.append(
                "Warm bands (core)" if trial == "core" else "Warm bands (extended)"
            )
        if index.get("ground_cover"):
            flags.append("Understory")
        out.append(
            {
                "number": number,
                "captures": captures(root, number, digest),
                "features": flags,
                "installed": matches,
                "triangles": index["triangles"],
                "size": index["package_bytes"],
                "trees": index["trees"],
                "plants": index.get("ground_cover", 0),
                "collision": cost["collision_sha256"],
            }
        )
    _require(out, "No matched archives")
    out.sort(key=lambda r: r["number"])
    if live is not None:
        _require(
            sum(r["installed"] for r in out) == 1,
            "Installed package has no unique archive",
        )
    return out


def publish(root, checks, mods=None):
    installed = None
    if mods is not None:
        # This is the installer's read-only inventory and checksum check.
        installed = pilot_files.pilot("remove", mods, stage="skyline", apply=False)[
            "files"
        ]
    builds = rows(root, checks.glob("*/paths.json"), installed)
    payload = {
        "checked": datetime.now().astimezone().isoformat(timespec="minutes"),
        "builds": builds,
    }
    with TemporaryDirectory(dir=root) as tmp:
        file = Path(tmp) / "builds.json"
        file.write_text(
            json.dumps(payload, allow_nan=False, indent=2) + "\n", encoding="utf8"
        )
        file.replace(root / file.name)
    return [r["number"] for r in builds if r["installed"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mods",
        type=Path,
        help="Read and verify the installed Skyline package against its receipt",
    )
    args = parser.parse_args()
    print(
        "Matched installed builds",
        publish(
            Path("site/generated/projects/skyline"), Path(".work/acr/checks"), args.mods
        ),
    )
