"""Register a reviewed drive on the local dashboard, preserving the original JPEGs."""

import argparse
import hashlib
import io
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from touge.acr import _require
from touge.project import sha

SITE = Path("site/generated/projects/skyline")
FIELDS = {"file", "sha256", "km", "clock", "penalty", "tag", "note", "context"}
CONTEXTS = ("lane", "reverse", "off", "finish", "start", "uncertain")
DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", re.IGNORECASE)


def _name(value, pattern):
    return (
        isinstance(value, str)
        and re.fullmatch(pattern, value)
        and not DEVICE.fullmatch(value.split(".")[0].rstrip())
    )


def _archive(site, number, manifest):
    _require(type(number) is int and 0 < number < 10000, "Invalid build number")
    rows = json.loads((site / "builds.json").read_bytes())["builds"]
    matches = [row for row in rows if row["number"] == number]
    _require(len(matches) == 1, "Missing or ambiguous build")
    row = matches[0]
    raw = (site / "history" / f"b{number}" / "index.json").read_bytes()
    archive = json.loads(raw)
    _require(
        all(
            isinstance(row.get(key), str) and re.fullmatch("[0-9a-f]{64}", row[key])
            for key in ("manifest", "stage", "collision")
        )
        and manifest == row["manifest"]
        and row["preview"] == hashlib.sha256(raw).hexdigest()
        and archive["project"] == "skyline"
        and archive["archive"] == number
        and isinstance(archive["frame"], str)
        and archive["frame"].strip()
        and archive["hashes"]["stage.json"] == row["stage"]
        and archive["hashes"]["collision.glb"] == row["collision"],
        "Archive differs from the selected build",
    )
    return archive, row


def _copy(frames, photos, folder, length):
    seen = set()
    size = previous = None
    for i, frame in enumerate(frames, 1):
        _require(isinstance(frame, dict) and frame.keys() == FIELDS, "Invalid fields")
        name, clock, km, penalty = (
            frame[k] for k in ("file", "clock", "km", "penalty")
        )
        _require(
            _name(name, r"(?i)[a-z0-9_-][a-z0-9_. -]*\.jpe?g")
            and isinstance(clock, str)
            and re.fullmatch(r"[0-9]{2}:[0-5][0-9]\.[0-9]{3}", clock)
            and (previous is None or clock > previous)
            and type(km) in (int, float)
            and 0 <= km <= length / 1000 + 0.05
            and (penalty is None or (type(penalty) is int and penalty >= 0))
            and frame["context"] in CONTEXTS
            and isinstance(frame["tag"], str)
            and frame["tag"].strip()
            and isinstance(frame["note"], str),
            f"Invalid observation at frame {i}",
        )
        # Recovery or reversing may reduce the displayed distance. Keep HUD order.
        previous = clock
        source = photos / name
        _require(source.resolve().parent == photos, "Capture outside photo folder")
        raw = source.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        _require(digest == frame["sha256"] and digest not in seen, f"Check frame {i}")
        seen.add(digest)
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as picture:
            _require(
                picture.getexif().get(274, 1) == 1 and size in (None, picture.size),
                f"Different orientation or dimensions at frame {i}",
            )
            picture.load()
            size = picture.size
        dest = folder / f"{i:03d}.jpg"
        dest.write_bytes(raw)
        _require(sha(dest) == digest, "Copy mismatch")
        yield {**frame, "file": dest.name}


def publish(selection, photos, site=SITE):
    """Use the operator's session identification. A photo cannot prove its build."""
    original = selection.read_bytes()
    data = json.loads(original)
    _require(
        isinstance(data, dict)
        and data.keys() == {"id", "build", "manifest", "frames"}
        and _name(data["id"], "[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
        and isinstance(data["frames"], list)
        and data["frames"],
        "Invalid drive selection",
    )
    number, manifest = data["build"], data["manifest"]
    archive, row = _archive(site, number, manifest)
    runs = site / "runs"
    target = runs / data["id"]
    _require(runs.resolve() == site.resolve() / "runs", "Unexpected runs directory")
    _require(not target.exists(), "Run already exists")
    runs.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=runs) as scratch:
        folder = Path(scratch) / "run"
        folder.mkdir()
        frames = _copy(data["frames"], photos.resolve(), folder, archive["length"])
        record = {
            **data,
            "stage": row["stage"],
            "collision": row["collision"],
            "frame": archive["frame"],
            "frames": list(frames),
        }
        (folder / "index.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
        )
        _require(
            original == selection.read_bytes()
            and (archive, row) == _archive(site, number, manifest),
            "Selection or build changed during import",
        )
        _require(not target.exists(), "Run already exists")
        folder.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--photos", type=Path, required=True)
    parser.add_argument("--site", type=Path, default=SITE)
    args = parser.parse_args()
    print("Registered", publish(args.selection, args.photos, args.site))
