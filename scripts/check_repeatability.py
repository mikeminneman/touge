"""Compare two independent, offline Touge Stage IR exports from cached survey archives.

Each run starts in a fresh process and a disposable directory. Both rebuild the
crop, fit, mesh and export. Existing builds, processed files and demos are untouched.
The report covers the road, not the game package, scenery or timing benchmarks.
"""

import argparse
import hashlib
import io
import json
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor
from contextlib import chdir, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def route_files(route):
    files = {}
    for suffix in (".geojson", ".toml", ".width.json", ".overrides.json"):
        path = route.with_suffix(suffix)
        required = suffix in (".geojson", ".toml")
        files[path.name] = digest(path) if required or path.exists() else None
    return files


def run_once(route, raw, reverse):
    """Invoke the CLI's export job, replacing only network access with local reads."""
    from touge import cli, survey

    files = route_files(route)
    config = tomllib.loads(route.with_suffix(".toml").read_text(encoding="utf8"))
    reverse = reverse or config.get("stage", {}).get("reverse", False)
    archives = {}

    def cached_listing(prefix):
        path = raw / "index" / (prefix.replace("/", "_") + ".json")
        return json.loads(path.read_bytes())

    def cached_fetch(code, kind):
        info = cached_listing(f"2019/LP/{kind}/08/{code[2:4]}/{code[4:6]}")[code]
        path = (raw / info["key"]).resolve()
        key = path.relative_to(raw).as_posix()
        if path.stat().st_size != info["bytes"]:
            raise ValueError(f"Wrong archive size for {key}")
        archives[key] = digest(path)
        return path

    args = argparse.Namespace(
        command="export", route=route, reverse=reverse, site=False
    )
    with (
        TemporaryDirectory(prefix="touge-repeat-") as folder,
        chdir(folder),
        patch.object(survey, "listing", cached_listing),
        patch.object(survey, "fetch", cached_fetch),
        redirect_stdout(io.StringIO()),
    ):
        cli.job(args)
        if route_files(route) != files:
            raise ValueError("Route or override files changed during export")
        dest = Path("build") / route.stem / ("reverse" if reverse else "stage")
        outputs = {f: digest(dest / f) for f in ("collision.glb", "stage.json")}
        if config["section"].get("refine_width"):
            audit = Path("data/processed") / route.stem / "width-audit.json"
            outputs["width-audit.json"] = digest(audit)
        return {"route": files, "archives": archives, "outputs": outputs}


def compare(first, second):
    changes = {}
    for group in first:
        a, b = first[group], second[group]
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) != b.get(key):
                changes[f"{group}/{key}"] = [a.get(key), b.get(key)]
    return {"identical": not changes, "sha256": first, "differences": changes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--route",
        type=Path,
        default=ROOT / "routes/hakone.geojson",
        help="Local route GeoJSON with sibling TOML (default Hakone)",
    )
    parser.add_argument("--reverse", action="store_true", help="Check reverse exports")
    args = parser.parse_args()
    route = args.route.resolve()
    if route.suffix != ".geojson":
        parser.error("--route must be a .geojson file")
    runs = []
    try:
        with ProcessPoolExecutor(max_workers=1, max_tasks_per_child=1) as pool:
            for run in (1, 2):
                print(f"Export {run}/2 for {route.name}", file=sys.stderr, flush=True)
                runs.append(
                    pool.submit(
                        run_once, route, ROOT / "data/raw", args.reverse
                    ).result()
                )
    except (OSError, ValueError, KeyError) as exc:
        parser.error(
            f"Export {len(runs) + 1} failed: {exc}. Check route inputs and run touge fetch first if the cache is incomplete."
        )
    report = compare(*runs)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
