"""Recipe review uses public-friendly totals and explicit file associations."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import recipe_review as rv
finally:
    sys.path.pop(0)


@pytest.mark.parametrize(
    "args",
    [
        ["base=0"],
        ["base=4", "base=5"],
        ["base=1", "paint=1"],
        ["paint=7"],
        ["missing=8"],
        ["base=+1"],
        ["base=1.0"],
        ["base=01"],
        ["base=10000"],
    ],
)
def test_no_impersonation_or_skipped_controls(args):
    steps = {"base": {"depends_on": []}, "paint": {"depends_on": ["base"]}}
    with pytest.raises(ValueError):
        rv.matches(args, steps)


def test_no_matching_by_digits():
    result = rv.assemble("skyline")
    assert all(row["review"] is None for row in result["steps"])
    assert all(
        not ({"Ir", "Id", "LocationRow"} & row["options"].keys())
        for row in result["steps"]
    )
    assert all(
        v not in json.dumps(result)
        for v in (".work", "program files", "TougeSkylinePilot")
    )
    by_id = {row["id"]: row for row in result["steps"]}
    assert by_id["b38"]["parents"][-1] == "b37"
    assert by_id["b38"]["options"]["WhiteReference"] == "<b37.paths.json>"
    assert by_id["b37"]["inputs"][-1]["kind"] == "vermilion_reference"


def test_pre_archive_hash_replays_only_the_original_encoding(tmp_path):
    doc = {"project": "富士", "value": 0.123, "archive": 27}
    path = tmp_path / "index.json"
    path.write_text(json.dumps(doc), encoding="utf8")
    other = '{"project":"富士","value":0.123}'.encode()
    digests = rv.preview_digests(path, doc)
    assert digests == {rv.sha(path), hashlib.sha256(other).hexdigest()}
    assert hashlib.sha256(other.replace(b"123", b"124")).hexdigest() not in digests
    assert doc["archive"] == 27


def write(root, name, doc):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf8")
    return path


@pytest.mark.parametrize(
    "problem",
    [
        None,
        "options",
        "collision",
        "stale",
        "source",
        "control",
        "alias",
        "budget",
        "broken",
        "extra",
        "unknown",
        "default",
        "derived",
        "sections",
        "trees",
        "cover",
        "checks",
        "ambiguous",
    ],
)
def test_review_compares_exact_origin_and_totals(tmp_path, problem):
    out = tmp_path / "previews"
    checks = tmp_path / "private"
    steps = {}
    links = {}
    origin = None
    for n, name in enumerate(("raw", "walls"), 7):
        report = {
            "stage": "hill",
            "checks": {"done": True, "failures": 0},
            "number": n,
            "cell": {"visuals": {"triangles_total": 25, "sections": [1, 2, 3]}},
        }
        if problem == "checks" and n == 8:
            report["checks"]["failures"] = 1
        base = checks / name
        file = write(base, "report.json", report)
        run = {
            "id": "Pilot",
            "location": "Place",
            "report": "report.json",
            "ridge": "balanced",
            "grove": True,
        }
        row = {
            "argv": [
                "pwsh",
                "-NoProfile",
                "-File",
                "script",
                "-Id",
                "Pilot",
                "-LocationRow",
                "Place",
                "-Grove",
                "-Ridge",
                "balanced",
                "-Package",
                "-Review",
            ],
            "requires": [],
        }
        if n == 8:
            row["requires"].append({"from": "raw", "kind": "coping_control"})
            row["argv"] += ["-CopingControl", "<raw.paths.json>"]
            run.update(
                coping_control="../raw/paths.json",
                coping_control_sha256=rv.sha(origin),
                coping=True,
            )
            if problem == "unknown":
                run["new_feature"] = True
            if problem == "default":
                run["walls"] = "weathered"
            if problem == "derived":
                run.pop("coping")
            if problem == "options":
                run["ridge"] = "lean"
            if problem == "extra":
                run["utility_spans"] = True
            if problem == "source":
                run["coping_control"] = "../raw/report.json"
            if problem == "control":
                run["coping_control_sha256"] = "b" * 64
            if problem == "ambiguous":
                write(checks / "second", "paths.json", run)
                write(checks / "second", "report.json", report)
        manifest = write(base, "paths.json", run)
        if n == 7:
            origin = manifest
        write(
            base,
            "paths.cost.json",
            {
                "stage": "hill",
                "builder": {
                    "merged_triangles": 25,
                    "sections": 4 if problem == "sections" else 3,
                },
                "collision_sha256": "b" if problem == "collision" else "a",
                "package_bytes": 500,
            },
        )
        info = {
            "trees": [None] * (3 if problem == "trees" else 4),
            "cover": [None] if problem == "cover" else [],
            "hashes": {"report": rv.sha(file), "collision.glb": "a"},
            "build": {"triangles": 25, "trees": 4, "sections": 3, "package_bytes": 500},
            "project": "hill",
            "archive": n,
        }
        if problem == "broken":
            info["project"] = "other"
        if problem == "budget":
            info["build"]["package_bytes"] = 501
        if problem == "alias":
            info["archive"] = 123
        write(out / f"history/b{n}", "index.json", info)
        if problem == "stale":
            file.write_text("{}")
        links[name] = n
        steps[name] = row
    if problem:
        with pytest.raises(ValueError):
            rv.inspect_archives(out, checks, "hill", steps, links)
    else:
        saved = rv.inspect_archives(out, checks, "hill", steps, links)
        assert saved["raw"]["ground_cover"] == 0
        assert saved["walls"]["number"] == 8


def test_plan_requires_own_previews_and_matching_companion(tmp_path):
    parents = {"dry": {"previews": {"a"}}}
    row = {
        "requires": [
            {"from": "dry", "kind": "plant_from"},
            {"from": "dry", "kind": "minami_stand"},
        ]
    }
    plan = write(tmp_path, "plan.json", {"plan": {"preview_sha256": "a"}})
    second = write(
        tmp_path,
        "stand.json",
        {"plan": {"preview_sha256": "a", "parent_file_sha256": rv.sha(plan)}},
    )
    run = {
        "plant_plan": plan.name,
        "plant_sha256": rv.sha(plan),
        "minami_stand": second.name,
        "minami_sha256": rv.sha(second),
    }
    rv.prove_links(row, run, parents, tmp_path)
    with pytest.raises(ValueError, match="origin"):
        rv.prove_links(row, run, {"dry": {"previews": {"b"}}}, tmp_path)
    second = write(
        tmp_path,
        "stand.json",
        {"plan": {"preview_sha256": "a", "parent_file_sha256": "b"}},
    )
    with pytest.raises(ValueError, match="parent"):
        rv.prove_links(row, {**run, "minami_sha256": rv.sha(second)}, parents, tmp_path)
    with pytest.raises(ValueError, match="Changed planting"):
        rv.prove_links(row, run, parents, tmp_path)
