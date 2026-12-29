"""Summarise a stage recipe and match selected local archives for the dashboard.

No builder or game commands are executed. Source and output paths stay local.
"""

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import stage_recipe as recipe
from scripts.stage_recipe import require


def matches(items, steps):
    """Explicit associations, never inferred from digits in a step name."""
    result = {}
    for value in items:
        key, _, raw = value.partition("=")
        require(
            key in steps
            and key not in result
            and re.fullmatch(r"[1-9][0-9]{0,3}", raw),
            "Expected one STEP=ARCHIVE association per named step",
        )
        require(int(raw) not in result.values(), "Archive assigned twice")
        result[key] = int(raw)
    for key in result:
        require(
            set(steps[key]["depends_on"]) <= result.keys(),
            "Include the earlier controls",
        )
    return result


def parameters(argv):
    flags = {}
    i = 4  # PowerShell launcher and script are fixed by the planner.
    while i < len(argv):
        name = argv[i]
        require(name.startswith("-") and name[1:] not in flags, "Invalid recipe flag")
        i += 1
        pair = i < len(argv) and not argv[i].startswith("-")
        flags[name[1:]] = argv[i] if pair else True
        i += int(pair)
    return flags


def verify_options(run, flags):
    """Compare recorded recipe choices. Reject unrecognised switches."""
    slots = set(recipe.REFERENCES.values()) | {"MinamiStand"}
    commands = {"Package", "Review", "Ir"}
    names = {v: k for k, v in recipe.SWITCHES.items()}
    names.update({v[0]: k for k, v in recipe.CHOICES.items()})
    names.update(
        {
            "CompactSurface": "compact",
            "Id": "id",
            "LocationRow": "location",
            "MaxLengthM": "maximum_m",
            "WorldMarginM": "margin_m",
            "TurnPaint": "turn_paint",
            "IslandFinish": "island_finish",
            "TaperedMedian": "tapered_median",
            "UtilitySpans": "utility_spans",
            "PathFence": "path_fence",
            "FlankTrial": "flank_trial",
            "GutterExtension": "gutter_extension",
        }
    )
    require(
        "Review" in flags and "Package" in flags, "Only review archives can be matched"
    )
    require(set(flags) <= slots | commands | names.keys(), "Unknown recorded choice")
    defaults = {
        "ridge": "source",
        "walls": "source",
        "relief": "off",
        "leaf_strength": "0.93" if "GroveDetail" in flags else None,
    }
    derived = {
        "coping": "CopingControl",
        "chords": "ChordControl",
        "white_finish": "WhiteReference",
        "grove_finish": "GroveFinishReference",
        **{k.removesuffix("_reference"): v[0] for k, v in recipe.ROAD_CUTS.items()},
    }
    for field, flag in derived.items():
        require(run.get(field, False) is (flag in flags), f"Unmatched {field}")
    unknown = {
        key
        for key, value in run.items()
        if value is True and key not in names.values() and key not in derived
    }
    require(not unknown, "Unrecognised archived switch")
    for flag, field in names.items():
        if flag in flags:
            expected = flags[flag]
            actual = run.get(field)
            require(
                (actual is True if expected is True else str(actual) == expected),
                f"Archive differs on {flag}",
            )
        elif field in defaults:
            require(
                run.get(field, defaults[field]) == defaults[field],
                f"Unexpected archived {flag}",
            )
        else:
            require(not run.get(field), f"Unexpected archived {flag}")


def controls(row):
    return [
        {key: item[key] for key in ("kind", "from")}
        for item in row["requires"]
        if "from" in item
    ]


def prove_links(row, run, parents, home):
    """Check each recorded comparison input against its exact earlier file."""
    links = controls(row)
    for role in set(recipe.REFERENCES) - {"plant_from"}:
        require(
            bool(run.get(role)) == any(link["kind"] == role for link in links),
            f"Unmatched control {role}",
        )
    for role, field in (("plant_from", "plant_plan"), ("minami_stand", "minami_stand")):
        require(
            bool(run.get(field)) == any(link["kind"] == role for link in links),
            f"Unmatched {role}",
        )
    for link in links:
        role = link["kind"]
        prior = parents[link["from"]]
        if role == "gutter_extension":
            # A separate post-build comparison. No builder input points to this manifest.
            continue
        if role in ("plant_from", "minami_stand"):
            main = role == "plant_from"
            plan = home / run["plant_plan" if main else role]
            require(
                sha(plan) == run["plant_sha256" if main else "minami_sha256"],
                "Changed planting plan",
            )
            body = json.loads(plan.read_bytes())["plan"]
            require(
                body["preview_sha256"] in prior["previews"], "Different planting origin"
            )
            if not main:
                require(
                    body["parent_file_sha256"] == run["plant_sha256"],
                    "Different planting parent",
                )
        else:
            require(
                role in recipe.REFERENCES
                and run.get(role + "_sha256") == prior["manifest"]
                and sha(home / run[role]) == prior["manifest"],
                "Different control for " + role,
            )


def lookup(folder, project, wanted):
    receipts = {}
    for path in folder.glob("*/paths.json"):
        run = json.loads(path.read_bytes())
        report = path.parent / run["report"]
        if run.get("id") != project or not report.is_file():
            continue
        digest = sha(report)
        if digest in wanted:
            require(digest not in receipts, "Ambiguous archive receipt")
            doc = json.loads(report.read_bytes())
            require(
                doc["checks"]["done"] is True and doc["checks"]["failures"] == 0,
                "Failed package checks",
            )
            receipts[digest] = (path, run, doc)
    require(wanted == receipts.keys(), "Missing private receipt")
    return receipts


def preview_digests(path, view):
    """A plan can be registered immediately before or after archiving.

    Reproduce the exact pre-archive serialization from skyline_preview.
    Nothing except the numeric archive tag and JSON encoding may differ.
    """
    original = {k: v for k, v in view.items() if k != "archive"}
    raw = json.dumps(
        original, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    return {sha(path), hashlib.sha256(raw.encode("utf8")).hexdigest()}


def inspect_archives(site, checks, project, steps, bindings):
    previews = {}
    for name, number in bindings.items():
        index = site / "history" / f"b{number}" / "index.json"
        data = json.loads(index.read_bytes())
        require(
            data["project"] == project and data["archive"] == number, "Wrong archive"
        )
        previews[name] = (index, data)
    ids = {parameters(steps[name]["argv"])["Id"] for name in bindings}
    wanted = {data["hashes"]["report"] for _, data in previews.values()}
    require(
        len(wanted) == len(bindings) and len(ids) == 1,
        "Expected distinct reviews of one project",
    )
    found = lookup(checks, ids.pop(), wanted)
    results = {}
    for name, step in steps.items():
        if name not in bindings:
            continue
        path, view = previews[name]
        hashes = view["hashes"]
        manifest, run, doc = found[hashes["report"]]
        verify_options(run, parameters(step["argv"]))
        prove_links(step, run, results, manifest.parent)
        build = view["build"]
        cost = json.loads(manifest.with_suffix(".cost.json").read_bytes())
        require(
            doc["stage"] == project == cost["stage"]
            and cost["collision_sha256"] == hashes["collision.glb"]
            and build["triangles"]
            == doc["cell"]["visuals"]["triangles_total"]
            == cost["builder"]["merged_triangles"]
            and build["package_bytes"] == cost["package_bytes"],
            "Inconsistent build totals",
        )
        require(
            build["sections"]
            == cost["builder"]["sections"]
            == len(doc["cell"]["visuals"]["sections"])
            and build["trees"] == len(view["trees"])
            and build.get("ground_cover", 0) == len(view["cover"]),
            "Inconsistent section or instance counts",
        )
        results[name] = {
            "number": bindings[name],
            "previews": preview_digests(path, view),
            "manifest": sha(manifest),
            "collision": hashes["collision.glb"],
            "ground_cover": build.get("ground_cover", 0),
            **{
                k: build[k] for k in ("triangles", "package_bytes", "trees", "sections")
            },
        }
    return results


def assemble(project, assignments=()):
    plan = recipe.plan(project)
    steps = {r["name"]: r for r in plan["steps"]}
    bindings = matches(assignments, steps)
    root = recipe.ROOT
    results = (
        inspect_archives(
            root / "site/generated/projects" / project,
            root / ".work/acr/checks",
            project,
            steps,
            bindings,
        )
        if bindings
        else {}
    )
    order = tomllib.loads(
        (root / "routes" / (project + ".recipe.toml")).read_text("utf-8-sig")
    )["step"]
    rows = []
    for record in order:
        key = record["name"]
        item = steps[key]
        flags = parameters(item["argv"])
        saved = results.get(key)
        rows.append(
            {
                "id": key,
                "mode": item["mode"],
                "parents": item["depends_on"],
                "inputs": controls(item),
                "options": {
                    k: v
                    for k, v in flags.items()
                    if k not in {"Ir", "Id", "LocationRow", "Review", "Package"}
                },
                "unsupported": item["unsupported_parameters"],
                "missing": len(item["missing_inputs"]),
                "review": None
                if saved is None
                else {
                    k: v for k, v in saved.items() if k not in {"previews", "manifest"}
                },
            }
        )
    return {
        "project": project,
        "schema": 1,
        "recipe": plan["recipe_sha256"],
        "steps": rows,
    }


def publish(doc):
    parent = recipe.ROOT / "site/generated/projects" / doc["project"]
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=parent) as scratch:
        file = Path(scratch) / "recipe.json"
        file.write_text(
            json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
            encoding="utf8",
        )
        file.replace(parent / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("project")
    parser.add_argument("--match", nargs="+", metavar="STEP=ARCHIVE", default=[])
    args = parser.parse_args()
    try:
        report = assemble(args.project, args.match)
        publish(report)
    except (ValueError, OSError, KeyError, TypeError) as e:
        parser.error(
            f"Review stopped ({type(e).__name__}). Check the recipe, archive assignments and local receipts."
        )
    print(len(report["steps"]), "steps,", len(args.match), "local archives")
