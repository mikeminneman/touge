"""Exercise import, review and generation receipts independently of the survey cache."""

import json
import shutil
import tomllib
from argparse import Namespace
from pathlib import Path

import pytest

from touge import cli, notes, project, survey


@pytest.fixture
def guide(tmp_path, monkeypatch):
    source = Path("routes/hakone.geojson").resolve()
    monkeypatch.chdir(tmp_path)
    path = Path("routes/trial-pass.geojson")
    path.parent.mkdir()
    shutil.copy2(source, path)
    return path


def setup_args(**kw):
    return Namespace(
        **(
            {
                "start": 3910,
                "length": 860,
                "credit": 'Source "A" 日本',
                "name": "Trial Pass",
            }
            | kw
        )
    )


def test_import_is_offline_and_does_not_replace(guide, monkeypatch):
    monkeypatch.setattr(survey, "listing", lambda *_: pytest.fail("must not fetch"))
    plan = project.create(guide, setup_args())
    config = tomllib.loads(guide.with_suffix(".toml").read_text(encoding="utf8"))
    assert project.plan(guide, config) == plan
    assert plan["requested_sheets"] == ["08MF8027", "08MF8037", "08MF8038"]
    assert config["stage"]["route_credit"] == setup_args().credit
    assert project.identity(guide.stem, config["stage"])["location"] == "Trial Pass"
    with pytest.raises(FileExistsError):
        project.create(guide, setup_args(name="Changed"))
    assert "Changed" not in guide.with_suffix(".toml").read_text(encoding="utf8")


@pytest.mark.parametrize(
    "args",
    [
        {"start": -1},
        {"length": 1},
        {"length": float("nan")},
        {"length": 9000},
        {"credit": " "},
    ],
)
def test_import_rejects_bad_sections(guide, args):
    with pytest.raises(ValueError):
        project.create(guide, setup_args(**args))
    assert not guide.with_suffix(".toml").exists()


def test_build_names_are_project_specific():
    assert project.builder_ids("hakone", False) == ("TougeHakone", "TougeHakonePilot")
    assert project.builder_ids("new-road", True)[1].endswith("Reverse")
    assert (
        len(
            {
                project.builder_ids(k, False)[0]
                for k in ["new-road", "newroad", "new_road"]
            }
        )
        == 3
    )
    with pytest.raises(ValueError):
        project.identity("other", {})


@pytest.fixture
def book(guide):
    folder = Path("data/processed") / guide.stem
    doc = {
        "version": 1,
        "project": guide.stem,
        "frame": "abc",
        "sections": [
            {
                "start": 3.5,
                "end": 4,
                "label": "Narrow",
                "step": "Trace",
                "id": "a",
                "state": "open",
                "note": "Two lines",
                "source": "Laser",
            }
        ],
    }
    survey.write_json(guide.with_suffix(".sections.json"), doc)
    evidence = {
        "project": guide.stem,
        "frame": "abc",
        "version": 1,
        "rows": [{"s": 0}, {"s": 10}],
        "runs": [{"start": 1, "end": 3.5}, {"start": 4.1, "end": 5}],
    }
    survey.write_json(folder / "demo/width.json", evidence)
    return folder, doc


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "../x"},
        {"start": True},
        {"start": -1},
        {"end": 11},
        {"end": float("inf")},
        {"state": "done"},
        {"extra": "x"},
        {"source": " "},
        {"start": 5},
        {"label": "a" * 101},
    ],
)
def test_reject_invalid_notes(guide, book, changes):
    folder, doc = book
    doc["sections"][0].update(changes)
    with pytest.raises(ValueError):
        notes.validate(doc, json.loads((folder / "demo/width.json").read_bytes()))


def test_drafts_and_skill_review_read_only(guide, book, capsys):
    folder, doc = book
    command = Namespace(
        command="notes", route=guide, check=Path("draft.json"), site=False
    )
    survey.write_json(command.check, doc)
    cli.job(command)
    assert json.loads(capsys.readouterr().out) == doc
    packet = notes.review(guide, folder, "a")
    assert packet["warnings"] == [{"start": 1, "end": 3.5}]
    assert len(packet["survey_sha256"]) == 64
    assert packet["section"] == doc["sections"][0]
    assert not (folder / "demo/sections.json").exists()
    for patch in (
        {"frame": "old"},
        {"project": "wrong"},
        {"sections": doc["sections"] * 2},
    ):
        survey.write_json(command.check, doc | patch)
        with pytest.raises(ValueError):
            cli.job(command)
    assert json.loads(guide.with_suffix(".sections.json").read_bytes()) == doc


def test_empty_book_after_removing_source(guide, book):
    folder, doc = book
    assert notes.publish(guide, folder) == doc
    guide.with_suffix(".sections.json").unlink()
    notes.publish(guide, folder)
    assert not json.loads((folder / "demo/sections.json").read_bytes())["sections"]


def test_generate_log_has_digests(guide, book):
    folder, _ = book
    project.create(guide, setup_args())
    config = tomllib.loads(guide.with_suffix(".toml").read_text(encoding="utf8"))
    stage = Path("build")
    stage.mkdir()
    for name in ("stage.json", "collision.glb"):
        (stage / name).write_bytes(b"fixture")
    before = project.receipt(guide, config, folder, stage)
    notes.publish(guide, folder)
    after = project.receipt(guide, config, folder, stage)
    assert before["export_sha256"] == after["export_sha256"]
    assert "trial-pass.sections.json" in before["inputs_sha256"]
    assert not before["steps"][-1]["present"]
    assert after["steps"][-1]["present"]
