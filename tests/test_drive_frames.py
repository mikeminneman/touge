import json
from pathlib import Path

import pytest
from PIL import Image, UnidentifiedImageError

from touge.project import sha


@pytest.fixture
def drive(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import drive_frames

    site = tmp_path / "demo"
    archive = site / "history/b2/index.json"
    archive.parent.mkdir(parents=True)
    archive.write_text(
        json.dumps(
            {
                "archive": 2,
                "frame": "test-road",
                "project": "skyline",
                "length": 13596.88,
                "hashes": {"stage.json": "a" * 64, "collision.glb": "b" * 64},
            }
        )
    )
    row = {
        "number": 2,
        "stage": "a" * 64,
        "collision": "b" * 64,
        "manifest": "c" * 64,
        "preview": sha(archive),
        "installed": False,
    }
    (site / "builds.json").write_text(json.dumps({"builds": [row]}))
    selection = tmp_path / "selection.json"
    photos = tmp_path / "private"
    photos.mkdir()
    frames = []
    for i, colour in enumerate(("red", "blue")):
        source = photos / f"owner{i}.jpg"
        Image.new("RGB", (96, 54), colour).save(source)
        frames.append(
            {
                "file": source.name,
                "sha256": sha(source),
                "km": 0.6 - i / 10,
                "clock": f"00:0{i}.234",
                "penalty": None if i == 0 else 5,
                "tag": "Toll",
                "note": "",
                "context": "reverse",
            }
        )
    data = {"id": "test2", "build": 2, "manifest": row["manifest"], "frames": frames}

    def publish():
        selection.write_text(json.dumps(data))
        return drive_frames.publish(selection, photos, site)

    return publish, data, site, photos


def test_reverse_run_retains_order_original_bytes_and_build(drive):
    publish, data, site, photos = drive
    run = publish()
    assert run == site / "runs/test2"
    raw = (run / "index.json").read_bytes()
    assert b"owner" not in raw and b"private" not in raw
    index = json.loads(raw)
    expected = []
    for i, frame in enumerate(data["frames"], 1):
        name = f"{i:03d}.jpg"
        assert (run / name).read_bytes() == (photos / frame["file"]).read_bytes()
        expected.append({**frame, "file": name})
    assert index == {
        **data,
        "stage": "a" * 64,
        "collision": "b" * 64,
        "frame": "test-road",
        "frames": expected,
    }
    with pytest.raises(ValueError, match="already exists"):
        publish()
    assert (run / "index.json").read_bytes() == raw


@pytest.mark.parametrize(
    "key,value",
    [
        ("id", "../escape"),
        ("id", "NUL"),
        ("build", True),
        ("manifest", "d" * 64),
        ("frames", []),
        ("file", "../name.jpg"),
        ("file", r"C:\name.jpg"),
        ("file", "LPT1.jpg"),
        ("sha256", "a" * 64),
        ("clock", "00:60.000"),
        ("clock", "00:00.234"),
        ("clock", "00:00.001"),
        ("km", -1),
        ("km", 13.7),
        ("km", False),
        ("penalty", True),
        ("penalty", -1),
        ("tag", " "),
        ("note", None),
        ("context", "fast"),
        ("extra", "private"),
    ],
)
def test_invalid_selection_leaves_no_run(drive, key, value):
    publish, data, site, _ = drive
    record = data if key in data else data["frames"][1]
    record[key] = value
    with pytest.raises(ValueError):
        publish()
    assert not list((site / "runs").glob("*"))


@pytest.mark.parametrize("case", ["duplicate", "png", "rotation", "size", "truncated"])
def test_reject_bad_captures_even_with_correct_digest(drive, case):
    publish, data, site, photos = drive
    second = data["frames"][1]
    file = photos / second["file"]
    if case == "duplicate":
        file.write_bytes((photos / data["frames"][0]["file"]).read_bytes())
    elif case == "truncated":
        file.write_bytes(file.read_bytes()[:-20])
    elif case == "png":
        Image.new("RGB", (96, 54), "yellow").save(file, format="PNG")
    else:
        exif = Image.Exif()
        exif[274] = 6 if case == "rotation" else 1
        size = (98, 54) if case == "size" else (96, 54)
        Image.new("RGB", size).save(file, exif=exif)
    second["sha256"] = sha(file)
    with pytest.raises((ValueError, UnidentifiedImageError, OSError)):
        publish()
    assert not list((site / "runs").glob("*"))


@pytest.mark.parametrize("case", ["stale", "collision", "stage", "duplicate", "empty"])
def test_reject_unmatched_archive(drive, case):
    publish, _, site, _ = drive
    path = site / "builds.json"
    rows = json.loads(path.read_bytes())["builds"]
    if case == "stale":
        archive = site / "history/b2/index.json"
        archive.write_text(archive.read_text() + " ")
    elif case == "duplicate":
        rows *= 2
    elif case == "empty":
        rows.clear()
    else:
        rows[0][case] = "d" * 64
    path.write_text(json.dumps({"builds": rows}))
    with pytest.raises(ValueError):
        publish()
    assert not (site / "runs").exists()


def test_recheck_selection_before_publication(drive, monkeypatch):
    publish, _, site, _ = drive
    read_bytes = Path.read_bytes

    def change_after_read(file):
        raw = read_bytes(file)
        if file.name == "selection.json":
            file.write_bytes(raw + b" ")
        return raw

    monkeypatch.setattr(Path, "read_bytes", change_after_read)
    with pytest.raises(ValueError, match="changed"):
        publish()
    assert not list((site / "runs").glob("*"))
