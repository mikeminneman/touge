import json
from pathlib import Path

import pytest
from PIL import Image, UnidentifiedImageError


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import skyline_capture as capture

    root = tmp_path / "demo"
    path = root / "history/b12/index.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"hashes": {"report": "a" * 64}}))
    source = tmp_path / "private-name.jpg"
    Image.new("RGB", (1920, 1080)).save(source)
    mods = tmp_path / "mods"
    views = [("start", source, " At rest ")]

    def dry(action, target, stage, apply):
        assert (action, target, stage, apply) == ("remove", mods, "skyline", False)
        return {"files": {"sample": "valid"}}

    def rows(folder, paths, live):
        assert folder == root and live == {"sample": "valid"}
        return [{"installed": False, "number": 10}, {"installed": True, "number": 12}]

    monkeypatch.setattr(capture.history.pilot_files, "pilot", dry)
    monkeypatch.setattr(capture.history, "rows", rows)
    return capture, (root, tmp_path, mods, 12, views)


def test_register_original_bytes_and_keep_existing_set(setup):
    capture, args = setup
    root, tmp, _, _, views = args
    park = tmp / "park.jpg"
    Image.new("RGB", (600, 500), "white").save(park)
    views.append(("park", park, "Door"))
    assert capture.register(*args) == {"start": "At rest", "park": "Door"}
    target = root / "drive/b12"
    assert (target / "start.jpg").read_bytes() == views[0][1].read_bytes()
    assert (target / "park.jpg").read_bytes() == park.read_bytes()
    data = (target / "captures.json").read_text()
    assert "private-name" not in data
    assert json.loads(data)["report"] == "a" * 64
    with pytest.raises(ValueError, match="already exists"):
        capture.register(*args)
    assert data == (target / "captures.json").read_text()


@pytest.mark.parametrize(
    "case",
    ["duplicate", "slot", "tag", "empty", "size", "rotation", "png", "caption", "old"],
)
def test_invalid_capture_leaves_no_partial_set(setup, case):
    capture, args = setup
    root, _, _, _, views = args
    source = views[0][1]
    if case == "duplicate":
        views.append(("park", source, "Door"))
    elif case == "slot":
        views.append(views[0])
    elif case == "tag":
        views[0] = ("../start", source, "At rest")
    elif case == "empty":
        views.clear()
    elif case == "size":
        Image.new("RGB", (320, 180)).save(source)
    elif case == "rotation":
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (1920, 1080)).save(source, exif=exif)
    elif case == "png":
        Image.new("RGB", (1920, 1080)).save(source, format="PNG")
    elif case == "caption":
        views[0] = ("start", source, " ")
    else:
        other = root / "drive/b1/start.jpg"
        other.parent.mkdir(parents=True)
        other.write_bytes(source.read_bytes())
    with pytest.raises((ValueError, UnidentifiedImageError)):
        capture.register(*args)
    assert not (root / "drive/b12").exists()


@pytest.mark.parametrize("case", ["absent", "mismatch", "changed"])
def test_registration_requires_a_stable_installation_record(setup, monkeypatch, case):
    capture, args = setup
    root, tmp, mods, _, views = args

    def rows(folder, manifests, live):
        if case == "changed":
            (root / "history/b12/index.json").write_text("{}")
        return [{"installed": True, "number": 3 if case == "mismatch" else 12}]

    monkeypatch.setattr(capture.history, "rows", rows)
    with pytest.raises(ValueError, match="required|Wrong installed|Archive changed"):
        capture.register(root, tmp, None if case == "absent" else mods, 12, views)
    assert not (root / "drive/b12").exists()
