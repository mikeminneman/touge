"""Register original, operator-selected Free Practice JPEGs in the local review archive."""

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import skyline_history as history


def register(root, checks, mods, number, views):
    """Create one new capture set. Read the installation without changing it."""
    _require(type(number) is int and 1 <= number <= 9999, "Invalid build number")
    _require(mods is not None, "Installation check required")
    _require(views, "No captures selected")
    drive = root / "drive"
    folder = drive / f"b{number}"
    index = root / "history" / folder.name / "index.json"
    _require(not folder.exists(), "Capture folder already exists")
    snapshot = index.read_bytes()
    report = json.loads(snapshot)["hashes"]["report"]
    seen = {sha(p) for p in drive.glob("b*/*.jpg")}
    photos = {}
    info = {}
    for tag, source, caption in views:
        _require(tag in history.SHOTS and tag not in photos, "Unknown or repeated view")
        _require(
            isinstance(caption, str) and 1 <= len(caption.strip()) <= 500,
            "Invalid caption",
        )
        raw = Path(source).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        _require(digest not in seen, "Capture already used")
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as picture:
            _require(picture.getexif().get(274, 1) == 1, "Rotated capture")
            if tag == "start":
                _require(
                    picture.size == (1920, 1080),
                    "Start comparison requires 1920 x 1080",
                )
            picture.load()
        seen.add(digest)
        photos[tag] = raw
        info[tag] = {"sha256": digest, "caption": caption.strip()}

    # The operator identifies the session. A valid JPEG alone cannot establish provenance.
    live = history.pilot_files.pilot("remove", mods, stage="skyline", apply=False)[
        "files"
    ]
    builds = history.rows(root, checks.glob("*/paths.json"), live)
    _require(
        [r["number"] for r in builds if r["installed"]] == [number],
        "Wrong installed build",
    )
    _require(snapshot == index.read_bytes(), "Archive changed during registration")
    drive.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=drive) as scratch:
        staged = Path(scratch) / folder.name
        staged.mkdir()
        for tag, raw in photos.items():
            path = staged / f"{tag}.jpg"
            path.write_bytes(raw)
            _require(sha(path) == info[tag]["sha256"], "Copy mismatch")
        (staged / "captures.json").write_text(
            json.dumps({"report": report, "views": info}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf8",
        )
        _require(not folder.exists(), "Capture folder already exists")
        staged.rename(folder)
    return history.captures(root, number, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mods", type=Path, required=True, help="Read-only ACR mod inventory"
    )
    parser.add_argument("--build", type=int, required=True)
    parser.add_argument(
        "--view",
        nargs=3,
        action="append",
        required=True,
        metavar=("SLOT", "JPEG", "CAPTION"),
        help="Repeat for start, park or intro",
    )
    args = parser.parse_args()
    root = Path("site/generated/projects/skyline")
    checks = Path(".work/acr/checks")
    captures = register(root, checks, args.mods, args.build, args.view)
    print(f"Registered Build {args.build}", ", ".join(captures))
    print("Matched installed builds", history.publish(root, checks, args.mods))


if __name__ == "__main__":
    main()
