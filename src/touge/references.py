"""Import reviewed Wikimedia Commons stills for the private stage and local viewer."""

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

import requests

from .survey import write_json


def catalog(path):
    data = json.loads(path.read_bytes())
    seen = set()
    for item in data["photos"]:
        file = item["file"]
        if not re.fullmatch(r"[\w @().-]+\.jpg", file) or file.casefold() in seen:
            raise ValueError("Expected unique JPEG filenames")
        seen.add(file.casefold())
        if (
            not re.fullmatch(
                "https://upload\\.wikimedia\\.org/wikipedia/commons/[0-9a-f]/[0-9a-f]{2}/"
                + re.escape(file),
                item["download"],
            )
            or item["source"] != f"https://commons.wikimedia.org/wiki/File:{file}"
        ):
            raise ValueError("Only reviewed Wikimedia Commons photos are supported")
        if (
            item["license"] not in ("CC BY 2.0", "CC BY 3.0", "CC BY 4.0")
            or item["terms"]
            != "https://creativecommons.org/licenses/by/"
            + item["license"].split()[-1]
            + "/"
            or not item["creator"].strip()
            or not item["title"].strip()
            or not re.fullmatch("[0-9a-f]{64}", item["sha256"])
        ):
            raise ValueError("Missing or inconsistent credit, terms or SHA-256")
    if data.get("menu_photo") and data["menu_photo"] not in {
        p["file"] for p in data["photos"]
    }:
        raise ValueError("Menu photo has no matching reference")
    return data


def acquire(item, cache):
    path = cache / item["file"]
    if path.exists():
        raw = path.read_bytes()
    else:
        response = requests.get(
            item["download"],
            allow_redirects=False,
            timeout=60,
            headers={"User-Agent": "Touge/0.1 (https://github.com/mikeminneman/touge)"},
        )
        response.raise_for_status()
        raw = response.content
    if hashlib.sha256(raw).hexdigest() != item["sha256"]:
        raise ValueError(
            f"Unreviewed content for {path.name}, verify the file and license again"
        )
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return path


def _bundle(generated, data):
    """Package the untouched JPEGs with human and machine readable attribution."""
    credits = [
        "Touge | Original photographs from Wikimedia Commons",
        "Files are unchanged. Each photograph retains its own license.",
    ]
    with zipfile.ZipFile(generated / "references.zip", "w") as archive:
        for item in data["photos"]:
            file = item["file"]
            raw = (generated / "references" / file).read_bytes()
            archive.writestr(zipfile.ZipInfo(file), raw)
            credits.extend(
                [
                    "",
                    file,
                    item["title"] + " by " + item["creator"],
                    item["source"],
                    item["license"] + " " + item["terms"],
                    item["note"],
                ]
            )
        archive.writestr(zipfile.ZipInfo("CREDITS.txt"), "\n".join(credits) + "\n")
        archive.writestr(
            zipfile.ZipInfo("references.json"),
            (generated / "references.json").read_bytes(),
        )


def import_photos(root, name, site=False, menu_only=False):
    if site and menu_only:
        raise ValueError("The local gallery requires every reference")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("Invalid project")
    from .project import region_path

    manifest = region_path(root / "routes" / name, ".references.json")
    if menu_only and not manifest.is_file():
        return None
    data = catalog(manifest)
    generated = root / "site/generated"
    if name != "hakone":
        generated = generated / "projects" / name / "generated"
    selected = None
    for item in data["photos"]:
        menu = item["file"] == data.get("menu_photo")
        if menu_only and not menu:
            continue
        local = acquire(item, root / "data/raw/references")
        if menu:
            selected = local, item
        if site:
            dest = generated / "references" / local.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, dest)
    if site:
        write_json(generated / "references.json", data)
        _bundle(generated, data)
    return selected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--site", action="store_true")
    args = parser.parse_args()
    import_photos(Path.cwd(), args.project, site=args.site)
    print("Verified project references", args.project)
