"""Produce local native planting plans from a verified compact stage preview.

Run at the project root. The two proposal profiles share a survey and sightline
set. Only requested native plans are emitted at the output root. Stand and
upper spans use forward timed metres. The IR and survey are read-only.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import (
    verge_banks,
    verge_corridor,
    verge_undergrowth,
    visual_native,
    visual_woods,
)


def _save(root, name, doc):
    path = root / (name + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as stream:
        json.dump(
            doc, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    return path


def _finish(work, output):
    """A Windows sync client may keep a new folder open for a moment."""
    for delay in (0, 0.1, 0.3, 1, 2, 4):
        if delay:
            time.sleep(delay)
        _require(not output.exists(), "Output already exists")
        try:
            work.rename(output)
            return
        except PermissionError:
            if delay == 4:
                raise


def _control(manifest, preview, survey):
    """Bind both build records and all preview source digests to this pass."""
    paths = verge_corridor._read(manifest)
    prepared = manifest.parent / paths["prepared"]
    index = preview / "index.json"
    hashes = verge_corridor._read(index)["hashes"]
    files = {"report": manifest.parent / paths["report"]}
    if paths.get("markers"):
        files["markers"] = manifest.parent / paths["markers"]
    for key in ("mesh.npz", "road.npz", "scenery.geojson"):
        files[key] = survey / key
    _require(
        {"stage.json", "collision.glb", *files} <= hashes.keys()
        and ("markers" in hashes) == ("markers" in files),
        "Incomplete manifest or preview",
    )
    pins = {"manifest": sha(manifest), "index": sha(index)}
    for key, digest in hashes.items():
        pins[key] = sha(files.get(key, prepared / key))
        _require(pins[key] == digest, f"Stale preview input {key}")
    for key in (*visual_native.INPUTS, visual_native.APRON):
        if key not in pins:
            pins[key] = sha(prepared / key)
    return prepared, pins


def generate(
    manifest,
    preview,
    survey,
    output,
    *,
    targets,
    routes=Path("routes"),
    cloud=None,
    upper_cloud=None,
    upper_start=None,
    upper_end=None,
    side=None,
    stand=None,
    cap=None,
    allow_refined=None,
    tall=False,
    dual=False,
):
    """Stage all results privately. Publish the new folder only after rechecking."""
    _require(not output.exists(), "Choose a new output directory")
    upper = upper_start is not None or upper_end is not None
    if upper:
        _require(
            tall and upper_start is not None and upper_end is not None,
            "Use --tall and both upper limits",
        )
        verge_undergrowth._interval(
            upper_start,
            upper_end,
            verge_corridor._read(preview / "index.json")["length"],
            side,
        )
    if stand is not None or cap is not None:
        _require(
            stand and stand[0] < stand[1] and cap and 0 < cap <= 100,
            "Use an ordered --stand span and --cap between 1 and 100",
        )
    _require(
        (bool(upper_cloud) and side in verge_corridor.SIDES)
        if upper or stand
        else (upper_cloud is None and side is None),
        "Supply --upper-cloud and --side with an upper or stand span",
    )
    prepared, pins = _control(manifest, preview, survey)
    if stand:
        _require(
            (survey / "scenery.sqlite").is_file(), "Missing canopy observation database"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp) / "plans"
        common = prepared, survey, preview
        for level in ("lean", "mixed"):
            base = verge_corridor.generate(
                prepared,
                survey,
                profile=level,
                routes=routes,
                preview=preview,
                targets=targets,
            )
            _save(work / "base", level, base)
        pair = work / "wide"
        for name, doc in verge_banks.generate(
            *common, work / "base", routes=routes, cloud=cloud
        ).items():
            _save(pair, name, doc)
        if upper:
            docs = verge_undergrowth.generate(
                *common,
                pair,
                routes=routes,
                cloud=upper_cloud,
                start=upper_start,
                end=upper_end,
                side=side,
            )
            pair = work / "upper"
            for name, doc in docs.items():
                _save(pair, name, doc)
        plans = {}
        for level in ("lean", "mixed") if dual else ("lean",):
            proposals = pair / (level + ".json")
            result = visual_native.plan(*common, proposals, tall=tall)
            if allow_refined:
                result = visual_native.allow_refined(result, prepared, allow_refined)
            if stand:
                low = _save(work / "ground", level, result)
                result = visual_woods.generate(
                    *common,
                    proposals,
                    low,
                    routes=routes,
                    cloud=upper_cloud,
                    span=stand,
                    side=side,
                    cap=cap,
                )
            plan = visual_native._read_plan(result, prepared)
            file = _save(work, level, result)
            trees = plan.get("stand", {}).get("stats", {})
            plans[level] = {
                "sha256": sha(file),
                "plan_sha256": result["plan_sha256"],
                "plants": len(plan["sites"]),
                "trees": trees.get("added", 0),
                "lod0_triangles": plan["lod0_triangles"]
                + trees.get("lod0_triangles", 0),
            }
        _require(
            _control(manifest, preview, survey) == (prepared, pins),
            "Control changed while generating plans",
        )
        report = {"inputs": pins, "plans": plans}
        _save(work, "report", report)
        _finish(work, output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "preview", "survey", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument(
        "--target",
        dest="targets",
        type=float,
        nargs=3,
        action="append",
        required=True,
        metavar=("E", "N", "H"),
        help="Absolute summit in survey metres",
    )
    parser.add_argument("--cloud", type=Path, help="Wider apron survey crop")
    parser.add_argument(
        "--upper-cloud", type=Path, help="Wider survey for upper plants and canopy"
    )
    parser.add_argument("--upper-start", type=float)
    parser.add_argument("--upper-end", type=float)
    parser.add_argument("--side", choices=verge_corridor.SIDES)
    parser.add_argument("--stand", nargs=2, type=float, metavar=("START", "END"))
    parser.add_argument("--cap", type=int)
    parser.add_argument("--allow-refined", type=Path)
    parser.add_argument(
        "--tall", action="store_true", help="Enable tall low-cover clumps"
    )
    parser.add_argument("--dual", action="store_true", help="Also emit the Mixed plan")
    try:
        report = generate(**vars(parser.parse_args()))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(report["plans"], indent=2))


if __name__ == "__main__":
    main()
