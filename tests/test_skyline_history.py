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
    assert not log.rows(tmp_path, [file])[0]["installed"]
    assert "local-private" not in json.dumps(rows)
    for key in log.FILES:
        with pytest.raises(ValueError, match="unique"):
            log.rows(tmp_path, [file], {**live, key: "f" * 64})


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
