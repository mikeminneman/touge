"""Build the local source-only GeoTIFF starter ZIP from an explicit file list."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ".gitignore",
    "pyproject.toml",
    "uv.lock",
    "Check GeoTIFF.cmd",
    "docs/GEOTIFF.md",
    "routes/ridge-demo.toml",
    "scripts/serve.py",
    "site/geotiff.html",
    "site/geotiff.css",
    "site/geotiff.mjs",
    "site/geotiff.test.mjs",
    "site/geography.js",
    "site/stage.css",
    "site/stage-model.mjs",
    "site/mark.svg",
    "tests/test_geotiff.py",
    "tests/test_dtm.py",
    "tests/test_dtm_copy.py",
]
MODULES = [
    "__init__",
    "acr",
    "cli",
    "dtm",
    "dtm_copy",
    "geotiff",
    "gutters",
    "margins",
    "notes",
    "project",
    "ridge_demo",
    "road",
    "roadside",
    "scenery",
    "seams",
    "survey",
    "width",
]


def write_archive(destination, prefix, files):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "w") as kit:
        for name, source in sorted(files.items()):
            path = ROOT / source
            if path.resolve() != path:
                raise ValueError(f"Unexpected linked file in the kit: {source}")
            data = path.read_bytes()
            if name.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            kit.writestr(ZipInfo(prefix + "/" + name), data, compress_type=ZIP_DEFLATED)
    return destination


def build(destination):
    files = {name: name for name in FILES + [f"src/touge/{m}.py" for m in MODULES]}
    # In the small kit the home link returns to the project chooser.
    files.update(
        {"README.md": "docs/GEOTIFF.md", "site/index.html": "site/geotiff.html"}
    )
    return write_archive(destination, "Touge-GeoTIFF", files)


if __name__ == "__main__":
    print(build(Path("dist/Touge-GeoTIFF.zip")))
