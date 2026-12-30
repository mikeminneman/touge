"""Bundle just the documented public sample, local viewer and generation tools."""

import json
from pathlib import Path

from geotiff_kit import FILES, MODULES, ROOT, write_archive
from manx_altimetry import queries
from prepare_blackboards import CONTOUR, encode, read_window

from touge import acr, geotiff, project

PUBLIC = [
    CONTOUR.as_posix(),
    "docs/BLACKBOARDS.md",
    "routes/blackboards.geojson",
    "routes/blackboards.toml",
    "src/touge/terrain.py",
    "src/touge/pass_preview.py",
    "scripts/manx_altimetry.py",
    "scripts/manx_ride.py",
    "scripts/prepare_blackboards.py",
    "tests/test_manx_altimetry.py",
    "tests/test_manx_ride.py",
    "tests/test_prepare_blackboards.py",
    "site/pass.html",
    "site/pass.css",
    "site/pass.js",
    "site/gate-timing.mjs",
    "site/stage-render.js",
    "site/cover-proxy.mjs",
    "site/generated/projects/blackboards/geotiff.json",
    "site/generated/projects/blackboards/ride/index.json",
    "site/generated/projects/blackboards/ride/ground.bin",
    "site/generated/projects/blackboards/ride/road.bin",
    "data/raw/blackboards/ground.tif",
    "data/raw/blackboards/route.geojson",
    "data/raw/manx-sources/icesat2/sources.json",
    "data/processed/blackboards/generation.json",
    "data/processed/blackboards/altimetry.json",
    "build/blackboards/stage/stage.json",
    "build/blackboards/stage/collision.glb",
]


def check():
    raw = ROOT / "data/raw/blackboards"
    reports = ROOT / "data/processed/blackboards"
    demo = ROOT / "site/generated/projects/blackboards"
    stage = ROOT / "build/blackboards/stage"
    source = read_window(raw / "ground.tif")
    if (ROOT / CONTOUR).read_bytes() != encode(source, contour=True):
        raise ValueError("Regenerate the separate Contour trial with --contour")
    acr.validate(stage)
    record = json.loads((reports / "generation.json").read_bytes())
    inputs = [
        raw / "ground.tif",
        raw / "route.geojson",
        ROOT / "routes/blackboards.toml",
    ]
    preview = demo / "geotiff.json"
    ride = json.loads((demo / "ride/index.json").read_bytes())
    laser = json.loads((reports / "altimetry.json").read_bytes())
    exports = [stage / "stage.json", stage / "collision.glb"]
    if (
        record["inputs_sha256"] != geotiff.hashes(inputs)
        or record["export_sha256"] != geotiff.hashes(exports)
        or inputs[1].read_bytes() != (ROOT / "routes/blackboards.geojson").read_bytes()
        or laser["profile_sha256"] != project.sha(preview)
        or laser["inputs_sha256"] != record["inputs_sha256"]
        or json.loads(preview.read_bytes())["export_sha256"] != record["export_sha256"]
        or ride["frame"] != project.sha(exports[0])[:20]
    ):
        raise ValueError(
            "Blackboards inputs, exports or previews changed. Regenerate first."
        )
    expected = {row["file"]: row["sha256"] for row in laser["sources"]}
    for name, _ in queries():
        if project.sha(ROOT / "data/raw/manx-sources/icesat2" / name) != expected[name]:
            raise ValueError("Changed OpenAltimetry source")


if __name__ == "__main__":
    check()
    names = [
        *FILES,
        *PUBLIC,
        *(f"src/touge/{name}.py" for name in MODULES),
        *(f"data/raw/manx-sources/icesat2/{name}" for name, _ in queries()),
    ]
    files = {name: name for name in names}
    files["README.md"] = "docs/BLACKBOARDS.md"
    files["site/index.html"] = "site/geotiff.html"
    print(write_archive(Path("dist/Blackboards-Manx-2026.zip"), "Blackboards", files))
