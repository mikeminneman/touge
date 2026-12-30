import shutil
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts import package_showcase as web
from scripts.public_profile import FRAME, profile


def test_deterministic_public_zip(tmp_path):
    a, b = [
        web.package(Path("showcase"), tmp_path / name)
        for name in ("one.zip", "two.zip")
    ]
    assert a.read_bytes() == b.read_bytes()
    with ZipFile(a) as archive:
        assert tuple(archive.namelist()) == web.FILES
        assert archive.testzip() is None


def test_unreviewed_file_and_local_reference_fail(tmp_path):
    root = tmp_path / "page"
    shutil.copytree("showcase", root)
    (root / "index.html").write_text("http://127.0.0.1:8711/")
    with pytest.raises(ValueError, match="Local reference"):
        web.validate(root)
    (root / "capture.jpg").write_bytes(b"no")
    with pytest.raises(ValueError, match="inventory"):
        web.validate(root)


def test_clock_clips_approach_and_finish():
    ride = {
        "project": "skyline",
        "frame": FRAME,
        "origin": [0, 0, 900],
        "path": [[0, 3, 4, 5, 0, 0, 0, 0], [1, 5, 8, 9, 0, 0, 0, 100]],
    }
    timing = {
        "project": "skyline",
        "frame": FRAME,
        "length_m": 13596.883,
        "samples": [[25, 0], [75, 13596.883]],
    }
    p = profile(ride, timing)
    assert p["points"][0] == [0, 0, 906] and p["points"][-1] == [1, 2, 908]
    with pytest.raises(ValueError, match="clock"):
        profile(ride, dict(timing, samples=list(reversed(timing["samples"]))))
    with pytest.raises(ValueError, match="alignment"):
        profile(ride, dict(timing, frame="stale"))
