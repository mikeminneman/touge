"""Make a private archive index for the Skyline drive log. All game access is read-only."""

import argparse
import hashlib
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


def _gutter_extension(run, data):
    """Match the last pre-verge terrain partition to its archived preview."""
    from integrations import gutter_extension as extra

    hashes = data.get("hashes", {})
    manifest = "render/" + extra.MANIFEST
    surface = "render/" + extra.SURFACE
    if not (
        "gutter_extension" in run
        or "gutter_extension_sha256" in run
        or "gutter_extension" in data
        or manifest in hashes
        or surface in hashes
    ):
        return None
    info = data.get("gutter_extension", {})
    prior = data.get("tapered_median", {})
    mode = run.get("gutter_extension")
    _require(
        run.get("tapered_median") is True
        and mode in ("section", "both")
        and mode == info.get("mode")
        and info.get("collision_changed") is False
        and info.get("sha256")
        == run.get("gutter_extension_sha256")
        == hashes.get(manifest)
        and info.get("surface_sha256") == hashes.get(surface)
        and info.get("input_sha256") == prior.get("surface_sha256")
        and all(
            re.fullmatch("[0-9a-f]{64}", info.get(k, ""))
            for k in ("sha256", "surface_sha256", "input_sha256")
        )
        and all(type(info.get(k)) is int and info[k] > 0 for k in extra.COUNTS)
        and info["input_ground"] == prior.get("output_ground")
        and info["output_ground"] + info["extra_gutter"]
        == info["input_ground"] + info["added_triangles"]
        and info["output_gutter"] == info["input_gutter"] + info["extra_gutter"]
        and all(
            [m.get("indices") for m in data.get("meshes", []) if m.get("name") == name]
            == [3 * info[key]]
            for name, key in (
                ("ground", "output_ground"),
                ("touge_gutter", "output_gutter"),
            )
        ),
        "Archived terminal gutters differ from package",
    )
    return mode


def link_controls(builds, records):
    """Resolve the immediate pigment control by manifest bytes, never by build order."""
    archives = {}
    for row in builds:
        digest, _ = records[row["number"]]
        archives.setdefault(digest, []).append(row)
    for row in builds:
        _, run = records[row["number"]]
        if run.get("grove_finish_reference_sha256"):
            experiment = "ridge"
            ref = run["grove_finish_reference_sha256"]
        elif run.get("white_reference_sha256"):
            experiment = "paint"
            ref = run["white_reference_sha256"]
        else:
            continue
        matches = archives.get(ref, [])
        if len(matches) != 1:
            continue
        control = matches[0]
        if control["number"] >= row["number"] or any(
            row[key] != control[key]
            for key in ("collision", "triangles", "trees", "plants")
        ):
            continue
        flag = {"paint": "Muted white lines", "ridge": "Grove colour trial"}[experiment]
        before = set(control["features"])
        if flag not in before and set(row["features"]) == before | {flag}:
            row["control"] = {"check": experiment, "number": control["number"]}


def rows(root, manifests, live=None):
    """Only the local archive and public-friendly measurements enter the web page."""
    candidates = {}
    records = {}
    for file in manifests:
        raw = file.read_bytes()
        run = json.loads(raw)
        if run.get("id") != "TougeSkylinePilot":
            continue
        report = file.parent / run["report"]
        costs = file.with_suffix(".cost.json")
        if report.exists() and costs.exists():
            candidates[sha(report)] = (
                run,
                file.parent,
                json.loads(costs.read_bytes()),
                hashlib.sha256(raw).hexdigest(),
            )
    out = []
    for path in (root / "history").glob("b*/index.json"):
        index_bytes = path.read_bytes()
        data = json.loads(index_bytes)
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
        run, base, cost, manifest_hash = candidates[digest]
        records[number] = manifest_hash, run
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
                ("slip_road", "Access roads"),
                ("coping", "Continuous coping"),
                ("fork_paint", "Fork paint"),
                ("center_dashes", "Centre dashes"),
                ("approach_paint", "Approach markings"),
                ("turn_paint", "Kojiri turn markings"),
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
        if (
            "park_control" in run
            or "park_control_sha256" in run
            or "park_control_sha256" in data
        ):
            _require(
                run.get("park_control")
                and run.get("park_control_sha256") == data.get("park_control_sha256")
                and re.fullmatch("[0-9a-f]{64}", data.get("park_control_sha256", "")),
                "Missing archived park control",
            )
            flags.append("Service park trial")
        if (
            "approach_sha256" in run
            or "approach_paint" in data
            or run.get("approach_paint")
        ):
            _require(
                run.get("approach_paint") is True
                and data.get("approach_paint", {}).get("sha256")
                == run.get("approach_sha256")
                == data["hashes"].get("render/touge_approach_paint.json")
                and re.fullmatch("[0-9a-f]{64}", run.get("approach_sha256", "")),
                "Archived approach markings differ from their package",
            )
        if (
            "turn_paint" in run
            or "turn_sha256" in run
            or "turn_rim_sha256" in run
            or "turn_paint" in data
        ):
            turns = data.get("turn_paint", {})
            _require(
                run.get("turn_paint") is True
                and run.get("slip_road") is True
                and run.get("approach_paint") is True
                and turns.get("sha256") == run.get("turn_sha256")
                and turns.get("rim_sha256") == run.get("turn_rim_sha256")
                and re.fullmatch("[0-9a-f]{64}", run.get("turn_sha256", ""))
                and re.fullmatch("[0-9a-f]{64}", run.get("turn_rim_sha256", "")),
                "Archived turn paint differs from its package",
            )
        if (
            "south_dashes" in run
            or "south_dashes" in data
            or any(k.startswith("south_dashes_") for k in run)
            or "render/touge_south_dashes.json" in data["hashes"]
        ):
            dash = data["south_dashes"]
            _require(
                run.get("south_dashes") is True
                and run.get("south_dashes_reference")
                and re.fullmatch(
                    "[0-9a-f]{64}", run.get("south_dashes_reference_sha256", "")
                )
                and run.get("south_dashes_sha256")
                == dash["sha256"]
                == data["hashes"]["render/touge_south_dashes.json"]
                and re.fullmatch("[0-9a-f]{64}", dash["sha256"])
                and dash["triangles"] > 0
                and dash["paired_edges"] > 0,
                "Archived southern dashes differ from package",
            )
            flags.append("Southern dashes")
        if (
            "inscription" in run
            or "inscription" in data
            or any(k.startswith("inscription_") for k in run)
            or any(k.startswith("render/touge_inscription.") for k in data["hashes"])
        ):
            from integrations import inscription_builder

            ink = data["inscription"]
            _require(
                run.get("inscription") is True
                and run.get("inscription_reference")
                and re.fullmatch(
                    "[0-9a-f]{64}", run.get("inscription_reference_sha256", "")
                )
                and run.get("inscription_sha256") == ink["sha256"]
                and all(
                    re.fullmatch("[0-9a-f]{64}", ink[k])
                    and ink[k] == data["hashes"][file]
                    for k, file in zip(
                        ("sha256", "binary_sha256"),
                        inscription_builder.FILES,
                        strict=True,
                    )
                )
                and ink["triangles"] > 0
                and ink["paired_edges"] > 0,
                "Archived inscription differs from package",
            )
            flags.append("Toll warning")
        if (
            "vermilion" in run
            or "vermilion" in data
            or any(k.startswith("vermilion_") for k in run)
            or any(k.startswith("render/touge_vermilion.") for k in data["hashes"])
        ):
            from integrations import vermilion_control

            red = data["vermilion"]
            _require(
                run.get("vermilion") is True
                and run.get("vermilion_reference")
                and re.fullmatch(
                    "[0-9a-f]{64}", run.get("vermilion_reference_sha256", "")
                )
                and run.get("vermilion_sha256") == red["sha256"]
                and red["texture_sha256"]
                == cost["textures"][vermilion_control.TILE]["sha256"]
                and all(
                    re.fullmatch("[0-9a-f]{64}", red[k])
                    and red[k] == data["hashes"][file]
                    for k, file in zip(
                        ("sha256", "binary_sha256", "texture_sha256"),
                        vermilion_control.FILES,
                        strict=True,
                    )
                )
                and type(red["panels"]) is int
                and red["panels"] > 0
                and red["paired_edges"] > 0,
                "Archived vermilion panels differ from their package",
            )
            flags.append(f"{red['panels']} red panels")
        if (
            any(k.startswith("white_") for k in run)
            or "white_finish" in data
            or "render/touge_white.dds" in data["hashes"]
        ):
            from integrations import white_finish

            pigment = data["white_finish"]
            _require(
                run.get("white_finish") is True
                and run.get("white_reference")
                and re.fullmatch("[0-9a-f]{64}", run.get("white_reference_sha256", ""))
                and run.get("white_finish_sha256")
                == pigment["sha256"]
                == data["hashes"][white_finish.REGISTER]
                and re.fullmatch("[0-9a-f]{64}", pigment["sha256"])
                and pigment["texture_sha256"]
                == data["hashes"][white_finish.TILE]
                == cost["textures"][white_finish.TILE]["sha256"]
                == white_finish.TEXTURE,
                "Wrong archived white pigment",
            )
            flags.append("Muted white lines")
        from integrations import grove_finish

        if grove_finish.archive(data, cost, run):
            flags.append("Grove colour trial")
        sign_register = "render/touge_sign_finish.json"
        if (
            "sign_finish" in run
            or "sign_finish_sha256" in run
            or "sign_finish" in data
            or sign_register in data["hashes"]
        ):
            review = data.get("sign_finish", {})
            _require(
                run.get("sign_finish") is True
                and run.get("fixtures") is True
                and review.get("owners") == {"indigo": "K4", "oxide": "K5"}
                and review.get("header_rows") == 28
                and run.get("sign_finish_sha256")
                == review.get("sha256")
                == data["hashes"].get(sign_register)
                and re.fullmatch("[0-9a-f]{64}", review.get("sha256", "")),
                "Archived sign finish differs from its package",
            )
            flags.append("Kojiri sign finish")
        if (
            "marker_finish" in run
            or "marker_finish_sha256" in run
            or "marker_finish" in data
        ):
            _require(
                run.get("marker_finish") is True
                and data.get("marker_finish", {}).get("kind") == "procedural"
                and run.get("marker_finish_sha256")
                == data["marker_finish"].get("sha256")
                and re.fullmatch(
                    "[0-9a-f]{64}", data["marker_finish"].get("sha256", "")
                ),
                "Missing archived marker finish",
            )
            flags.append("Slender markers")
        if (
            "island_finish" in run
            or "island_finish_sha256" in run
            or "island_finish" in data
        ):
            finish = data.get("island_finish", {})
            _require(
                run.get("island_finish") is True
                and finish.get("sha256")
                == run.get("island_finish_sha256")
                == data["hashes"].get("render/touge_island_finish.json")
                and re.fullmatch("[0-9a-f]{64}", finish.get("sha256", ""))
                and finish.get("binary_sha256")
                == data["hashes"].get("render/touge_island_finish.bin")
                and re.fullmatch("[0-9a-f]{64}", finish.get("binary_sha256", "")),
                "Archived island finish differs from package",
            )
            flags.append("Welded island turf")
        if (
            "tapered_median" in run
            or "tapered_median_sha256" in run
            or "tapered_median" in data
        ):
            median = data.get("tapered_median", {})
            _require(
                run.get("tapered_median")
                is run.get("turn_paint")
                is run.get("island_finish")
                is True
                and median.get("sha256")
                == run.get("tapered_median_sha256")
                == data["hashes"].get("render/touge_tapered_median.json")
                and re.fullmatch("[0-9a-f]{64}", median.get("sha256", ""))
                and median.get("surface_sha256")
                == data["hashes"].get("render/touge_tapered_surface.glb")
                and re.fullmatch("[0-9a-f]{64}", median.get("surface_sha256", ""))
                and median.get("omitted") == 26,
                "Archived tapered median differs from package",
            )
            flags.append("Kojiri tapered median")
        mode = _gutter_extension(run, data)
        if mode:
            flags.append(f"Extended gutters ({mode})")
        if "path_fence" in run or "path_fence_sha256" in run or "path_fence" in data:
            fence = data.get("path_fence", {})
            _require(
                run.get("path_fence") == fence.get("mode")
                and fence.get("mode") in ("measured", "survey")
                and fence.get("sha256") == run.get("path_fence_sha256")
                and re.fullmatch("[0-9a-f]{64}", fence.get("sha256", ""))
                and all(
                    type(fence.get(k)) is int and fence[k] > 0
                    for k in ("measured_posts", "triangles")
                )
                and type(fence.get("inferred_posts")) is int
                and fence["inferred_posts"] >= 0
                and (fence["inferred_posts"] > 0) == (fence["mode"] == "survey"),
                "Archived path fence differs from its package",
            )
            flags.append(
                "Path fence + inferred posts"
                if fence["inferred_posts"]
                else "Measured path fence"
            )
        if "utility_spans" in run or "utility_sha256" in run or "utility_spans" in data:
            utility = data.get("utility_spans", {})
            _require(
                run.get("utility_spans") is True
                and utility.get("sha256") == run.get("utility_sha256")
                and re.fullmatch("[0-9a-f]{64}", utility.get("sha256", ""))
                and all(
                    type(utility.get(k)) is int and utility[k] > 0
                    for k in ("poles", "wires", "triangles")
                ),
                "Archived utility spans differ from their package",
            )
            flags.append("Utility lines")
            if "camera_sha256" in utility or "utility_camera_sha256" in run:
                _require(
                    utility.get("camera_sha256") == run.get("utility_camera_sha256")
                    and re.fullmatch("[0-9a-f]{64}", utility.get("camera_sha256", "")),
                    "Archived replay camera differs from package",
                )
                flags.append("Nagao replay")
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
        from integrations import minami_control

        if minami_control.archive(data, cost, run):
            flags.append("Minami canopy")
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
                "stage": data["hashes"].get("stage.json"),
                "manifest": manifest_hash,
                "preview": hashlib.sha256(index_bytes).hexdigest(),
            }
        )
    _require(out, "No matched archives")
    out.sort(key=lambda r: r["number"])
    link_controls(out, records)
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
