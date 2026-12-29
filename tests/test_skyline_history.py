import json
from pathlib import Path

import pytest

from touge.survey import write_json


@pytest.fixture
def log(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import skyline_history

    return skyline_history


def fixture_files(tmp_path, log):
    job = tmp_path / "check"
    out = job / "local-private-path"
    out.mkdir(parents=True)
    report = job / "run.json"
    manifest = job / "paths.json"
    for f in log.FILES:
        (out / f).write_bytes(f.encode())
    live = {f: log.sha(out / f) for f in log.FILES}
    write_json(report, {"stage": "skyline"})
    write_json(
        manifest,
        {
            "id": "TougeSkylinePilot",
            "report": "run.json",
            "source": out.name,
            "fixtures": True,
            "grove": True,
        },
    )
    write_json(
        job / "paths.cost.json",
        {
            "stage": "skyline",
            "stage_ucas_sha256": live[log.FILES[1]],
            "package_bytes": 42,
            "builder": {"merged_triangles": 8},
            "collision_sha256": "a" * 64,
        },
    )
    write_json(
        tmp_path / "history/b9/index.json",
        {
            "archive": 9,
            "project": "skyline",
            "hashes": {"report": log.sha(report), "collision.glb": "a" * 64},
            "build": {"triangles": 8, "trees": 3, "package_bytes": 42},
        },
    )
    return manifest, live


def test_receipt_must_match_registry_and_stage(tmp_path, log):
    file, live = fixture_files(tmp_path, log)
    rows = log.rows(tmp_path, [file], live)
    assert rows[0]["features"] == ["Signs", "Distant forest"]
    assert rows[0]["installed"] is True
    assert rows[0]["manifest"] == log.sha(file)
    assert rows[0]["preview"] == log.sha(tmp_path / "history/b9/index.json")
    assert not log.rows(tmp_path, [file])[0]["installed"]
    assert "local-private" not in json.dumps(rows)
    for key in log.FILES:
        with pytest.raises(ValueError, match="unique"):
            log.rows(tmp_path, [file], {**live, key: "f" * 64})


def test_sign_finish_needs_complete_registered_history(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    paths = json.loads(file.read_bytes())
    paths.update(sign_finish=True, sign_finish_sha256="e" * 64)
    write_json(file, paths)
    with pytest.raises(ValueError, match="sign finish"):
        log.rows(tmp_path, [file])
    data["hashes"]["render/touge_sign_finish.json"] = "e" * 64
    data["sign_finish"] = {
        "sha256": "e" * 64,
        "header_rows": 28,
        "owners": {"indigo": "K4", "oxide": "K5"},
    }
    write_json(archive, data)
    assert "Kojiri sign finish" in log.rows(tmp_path, [file])[0]["features"]
    data["sign_finish"]["owners"]["oxide"] = "unknown"
    write_json(archive, data)
    with pytest.raises(ValueError, match="sign finish"):
        log.rows(tmp_path, [file])


def test_warm_bands_label_is_bound_to_the_archived_trial(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    paths = json.loads(file.read_bytes())
    paths.update(
        flank_trial="extended", flank_sha256="a" * 64, flank_reference="private-control"
    )
    write_json(file, paths)
    with pytest.raises(ValueError, match="flank trial"):
        log.rows(tmp_path, [file])
    data["flank_paint"] = {"trial": "extended", "sha256": "a" * 64}
    write_json(archive, data)
    rows = log.rows(tmp_path, [file])
    assert "Warm bands (extended)" in rows[0]["features"]
    assert "private-control" not in json.dumps(rows)
    write_json(file, {**paths, "flank_trial": "core"})
    with pytest.raises(ValueError, match="flank trial"):
        log.rows(tmp_path, [file])


def test_archive_with_wrong_report_or_inconsistent_mesh_rejected(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    cost = file.with_suffix(".cost.json")
    data = json.loads(cost.read_bytes())
    write_json(cost, {**data, "collision_sha256": "2" * 64})
    with pytest.raises(ValueError, match="review"):
        log.rows(tmp_path, [file])
    write_json(file.parent / "run.json", {"changed": True})
    with pytest.raises(ValueError, match="matched"):
        log.rows(tmp_path, [file])


def test_local_capture_must_match_both_photo_and_report(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    folder = tmp_path / "drive/b9"
    folder.mkdir(parents=True)
    view = folder / "start.jpg"
    view.write_bytes(b"fixture")
    path = folder / "captures.json"
    entry = {
        "report": log.sha(file.parent / "run.json"),
        "views": {"start": {"sha256": log.sha(view), "caption": "Stopped at start"}},
    }
    assert not log.rows(tmp_path, [file])[0]["captures"]
    write_json(path, entry)
    assert log.rows(tmp_path, [file])[0]["captures"] == {"start": "Stopped at start"}
    write_json(path, {**entry, "report": "0" * 64})
    with pytest.raises(ValueError, match="another package"):
        log.rows(tmp_path, [file])
    write_json(path, {**entry, "views": {"../other": entry["views"]["start"]}})
    with pytest.raises(ValueError, match="Unrecognised"):
        log.rows(tmp_path, [file])
    write_json(path, entry)
    view.write_bytes(b"different")
    with pytest.raises(ValueError, match="Changed"):
        log.rows(tmp_path, [file])


def test_approach_history_binds_feature_to_both_digests(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    paths = json.loads(file.read_bytes())
    digest = "2" * 64
    paths.update(approach_paint=True, approach_sha256=digest)
    write_json(file, paths)
    with pytest.raises(ValueError, match="approach markings"):
        log.rows(tmp_path, [file])
    data["approach_paint"] = {"sha256": digest}
    data["hashes"]["render/touge_approach_paint.json"] = digest
    write_json(archive, data)
    assert "Approach markings" in log.rows(tmp_path, [file])[0]["features"]
    paths["approach_sha256"] = "1" * 64
    write_json(file, paths)
    with pytest.raises(ValueError, match="approach markings"):
        log.rows(tmp_path, [file])


def test_utility_label_requires_the_same_verified_strips(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    paths = json.loads(file.read_bytes())
    paths.update(utility_spans=True, utility_sha256="7" * 64)
    write_json(file, paths)
    with pytest.raises(ValueError, match="utility spans"):
        log.rows(tmp_path, [file])
    data["utility_spans"] = {
        "sha256": "7" * 64,
        "poles": 4,
        "wires": 7,
        "triangles": 752,
    }
    write_json(archive, data)
    assert "Utility lines" in log.rows(tmp_path, [file])[0]["features"]
    write_json(file, {**paths, "utility_sha256": "6" * 64})
    with pytest.raises(ValueError, match="utility spans"):
        log.rows(tmp_path, [file])


def test_path_fence_archive_inferred_label_matches_run(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    paths = json.loads(file.read_bytes())
    paths.update(path_fence="survey", path_fence_sha256="7" * 64)
    write_json(file, paths)
    with pytest.raises(ValueError, match="path fence"):
        log.rows(tmp_path, [file])
    data["path_fence"] = {
        "mode": "survey",
        "sha256": "7" * 64,
        "measured_posts": 14,
        "inferred_posts": 28,
        "triangles": 2928,
    }
    write_json(archive, data)
    assert "Path fence + inferred posts" in log.rows(tmp_path, [file])[0]["features"]
    write_json(file, {**paths, "path_fence": "measured"})
    with pytest.raises(ValueError, match="path fence"):
        log.rows(tmp_path, [file])


def test_archived_finish_requires_tin_and_review(tmp_path, log):
    file, _ = fixture_files(tmp_path, log)
    archive = tmp_path / "history/b9/index.json"
    data = json.loads(archive.read_bytes())
    run = json.loads(file.read_bytes())
    write_json(file, {**run, "island_finish": True, "island_finish_sha256": "a" * 64})
    data["island_finish"] = {"sha256": "a" * 64, "binary_sha256": "b" * 64}
    data["hashes"]["render/touge_island_finish.json"] = "a" * 64
    write_json(archive, data)
    with pytest.raises(ValueError, match="island finish"):
        log.rows(tmp_path, [file])
    data["hashes"]["render/touge_island_finish.bin"] = "b" * 64
    write_json(archive, data)
    assert "Welded island turf" in log.rows(tmp_path, [file])[0]["features"]


def test_control_pair_uses_manifest_identity_not_previous_number(log):
    baseline = {"collision": "a", "triangles": 6, "trees": 5, "plants": 1}
    white = "Muted white lines"
    forest = "Grove colour trial"
    rows = [
        {**baseline, "number": n, "features": flags}
        for n, flags in [(1, []), (2, []), (4, [white]), (6, [white, forest])]
    ]
    refs = {"white_reference_sha256": "first"}
    records = {
        1: ("first", {}),
        2: ("next", {}),
        4: ("light", refs),
        6: ("last", {**refs, "grove_finish_reference_sha256": "light"}),
    }
    log.link_controls(rows, records)
    assert rows[2]["control"] == {"check": "paint", "number": 1}
    assert rows[3]["control"] == {"check": "ridge", "number": 4}
    assert "first" not in json.dumps(rows)


@pytest.mark.parametrize(
    "fault", ["missing", "ambiguous", "mesh", "features", "future"]
)
def test_inconclusive_controls_do_not_resolve(log, fault):
    row = {"collision": "a", "triangles": 6, "trees": 5, "plants": 1, "features": []}
    ref = {**row, "number": 4 if fault == "future" else 1}
    test = {**row, "number": 3, "features": ["Muted white lines"]}
    records = {
        ref["number"]: ("first", {}),
        2: ("first" if fault == "ambiguous" else "next", {}),
        3: ("last", {"white_reference_sha256": "first"}),
    }
    if fault == "mesh":
        ref["collision"] = "b"
    if fault == "features":
        ref["features"] = ["Other changes"]
    rows = [{**row, "number": 2}, test]
    if fault != "missing":
        rows.append(ref)
    log.link_controls(rows, records)
    assert all("control" not in r for r in rows)
