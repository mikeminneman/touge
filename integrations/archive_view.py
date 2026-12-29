"""Keep a verified local web view for matching a new stage to a past playtest."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from touge.acr import _require


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_lining(data, source, prepared, paths):
    """The two paint layers share one review PNG outside the mesh inventory."""
    if not (
        "white_finish" in paths or "white_finish" in data or "lining_review" in data
    ):
        return None
    from integrations import white_finish

    white = data.get("white_finish")
    review = data.get("lining_review")
    name = "touge_white.png"
    _require(
        paths.get("white_finish") is True
        and isinstance(white, dict)
        and isinstance(review, dict)
        and review.get("schema") == 1
        and review.get("texture") == name
        and all(m.get("texture") != name for m in data["meshes"])
        and review.get("source_sha256")
        == white.get("texture_sha256")
        == data["hashes"].get(white_finish.TILE)
        == white_finish.TEXTURE
        and (prepared / white_finish.TILE).is_file()
        and digest(prepared / white_finish.TILE) == white_finish.TEXTURE
        and (source / name).is_file()
        and digest(source / name) == review.get("texture_sha256"),
        "Missing or stale shared white pigment",
    )
    return name


def archive(manifest, source, number, output):
    _require(type(number) is int and 0 < number < 10000, "Invalid build number")
    paths = json.loads(manifest.read_bytes())
    report = manifest.parent / paths["report"]
    prepared = manifest.parent / paths["prepared"]
    doc = json.loads(report.read_bytes())
    data = json.loads((source / "index.json").read_bytes())
    hashes = data["hashes"]
    _require(
        data["project"] == doc["stage"]
        and re.fullmatch("[a-zA-Z0-9_-]+", doc["stage"])
        and doc["checks"]["done"] is True
        and doc["checks"]["failures"] == 0
        and digest(report) == hashes["report"]
        and digest(prepared / "stage.json") == hashes["stage.json"]
        and digest(prepared / "collision.glb") == hashes["collision.glb"]
        and data["build"]["triangles"] == doc["cell"]["visuals"]["triangles_total"]
        and data["meshes"],
        "Preview does not match the approved package",
    )
    target = output / data["project"] / "history" / f"b{number}"
    _require(not target.exists(), "Archived build already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as scratch:
        root = Path(scratch) / "view"
        root.mkdir()
        for m in data["meshes"]:
            for key, sha, suffix in (
                ("file", "sha256", "bin"),
                ("texture", "texture_sha256", "png"),
            ):
                if key == "texture" and key not in m:
                    continue
                name = m[key]
                _require(
                    re.fullmatch(r"[a-zA-Z0-9_-]+\." + suffix, name),
                    "Invalid preview asset name",
                )
                copyfile(source / name, root / name)
                _require(digest(root / name) == m[sha], "Stale preview asset")
        name = check_lining(data, source, prepared, paths)
        if name:
            copyfile(source / name, root / name)
            _require(
                digest(root / name) == data["lining_review"]["texture_sha256"],
                "Stale archived white pigment",
            )
        data["archive"] = number
        (root / "index.json").write_text(
            json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
        )
        root.rename(target)
    return target


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("preview", type=Path)
    parser.add_argument("number", type=int)
    args = parser.parse_args()
    projects = Path(__file__).resolve().parents[1] / "site/generated/projects"
    print(archive(args.manifest, args.preview, args.number, projects))
