"""Check isolation, fingerprints and mismatch diagnostics without real surveys."""

import json
from pathlib import Path

import pytest

from touge import cli, survey


@pytest.fixture
def fake_project(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import check_repeatability as check

    route = tmp_path / "route.geojson"
    route.write_text("{}")
    route.with_suffix(".toml").write_text("[section]\nrefine_width = true")
    raw = tmp_path / "data/raw"
    (raw / "index").mkdir(parents=True)
    (raw / "fake.zip").write_bytes(b"LAS")
    (raw / "index/2019_LP_Ground_08_MF_80.json").write_text(
        json.dumps({"08MF8027": {"key": "fake.zip", "bytes": 3}})
    )
    monkeypatch.chdir(tmp_path)
    return check, route, raw


def fake_export(args):
    assert args.command == "export" and args.route.is_absolute()
    assert survey.fetch("08MF8027", "Ground").read_bytes() == b"LAS"
    dest = Path("build/route") / ("reverse" if args.reverse else "stage")
    dest.mkdir(parents=True)
    (dest / "collision.glb").write_bytes(b"mesh")
    (dest / "stage.json").write_bytes(b"reverse" if args.reverse else b"forward")
    data = Path("data/processed/route")
    data.mkdir(parents=True)
    (data / "width-audit.json").write_bytes(b"audit")


def test_identical_runs_and_override_change(fake_project, monkeypatch):
    check, route, raw = fake_project
    monkeypatch.setattr(cli, "job", fake_export)
    a = check.run_once(route, raw, False)
    b = check.run_once(route, raw, False)
    assert check.compare(a, b)["identical"]
    assert a["route"]["route.width.json"] is None
    assert a["archives"]["fake.zip"] == check.digest(raw / "fake.zip")
    assert len(a["outputs"]["width-audit.json"]) == 64
    route.with_suffix(".width.json").write_text('{"anchors":[]}')
    changes = check.compare(a, check.run_once(route, raw, True))
    assert not changes["identical"]
    assert changes["differences"].keys() == {
        "route/route.width.json",
        "outputs/stage.json",
    }
    assert not Path("build").exists()


def test_failed_export_cannot_replace_existing_build(fake_project, monkeypatch):
    check, route, raw = fake_project
    real = Path("build/route/stage/collision.glb")
    real.parent.mkdir(parents=True)
    real.write_bytes(b"keep")
    original = survey.fetch
    folders = []

    def failed(args):
        folders.append(Path.cwd())
        fake_export(args)
        raise ValueError("synthetic failure")

    monkeypatch.setattr(cli, "job", failed)
    with pytest.raises(ValueError, match="synthetic failure"):
        check.run_once(route, raw, False)
    assert survey.fetch is original
    assert real.read_bytes() == b"keep"
    assert not folders[0].exists()


def test_incomplete_cache_fails_without_downloading(fake_project, monkeypatch):
    check, route, raw = fake_project
    monkeypatch.setattr(cli, "job", fake_export)
    (raw / "fake.zip").write_bytes(b"no")
    with pytest.raises(ValueError, match="Wrong archive size"):
        check.run_once(route, raw, False)
    assert (raw / "fake.zip").read_bytes() == b"no"


def test_mismatch_lists_file_and_both_digests(fake_project):
    check, _, _ = fake_project
    a = {"outputs": {"collision.glb": "first"}}
    b = {"outputs": {"collision.glb": "other"}}
    assert check.compare(a, b)["differences"] == {
        "outputs/collision.glb": ["first", "other"]
    }
