"""Build only the reviewed static portfolio files, without local dashboard data."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image

FILES = (
    "hero.webp",
    "index.html",
    "mark.svg",
    "page.css",
    "profile.js",
    "shoulder.html",
    "skyline.json",
)


def validate(root):
    if {p.name for p in root.iterdir()} != set(FILES):
        raise ValueError("Unexpected showcase inventory")
    for name in FILES:
        path = root / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
            raise ValueError(f"Unexpected file {name}")
        if name.endswith(".webp"):
            with Image.open(path) as image:
                if (
                    image.format != "WEBP"
                    or image.size != (2000, 1160)
                    or image.getexif()
                ):
                    raise ValueError("Expected the public relief illustration")
            continue
        raw = path.read_text(encoding="utf-8").lower()
        if any(
            s in raw
            for s in (
                "localhost",
                "127.0.0.1",
                "file://",
                ".work/",
                "site/generated",
                "c:/users/",
                "private draft",
            )
        ):
            raise ValueError(f"Local reference in {name}")
    table = json.loads((root / "skyline.json").read_bytes())
    if (
        set(table) != {"metres", "points"}
        or len(table["points"]) != 681
        or not all(
            len(p) == 3 and all(type(v) is int for v in p) for p in table["points"]
        )
    ):
        raise ValueError("Unexpected profile layout")


def package(root, dest):
    validate(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(dest, "w") as archive:
        for name in FILES:
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(
                info, (root / name).read_bytes(), compress_type=ZIP_DEFLATED
            )
    return dest


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=Path("dist/touge-showcase.zip"))
    print(package(Path("showcase"), p.parse_args().output))
