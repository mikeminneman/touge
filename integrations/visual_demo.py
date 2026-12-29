"""Publish a versioned, local texture comparison from three private build receipts."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import stage_preview
import visual_cost

from touge.acr import _require
from touge.visual import PROFILES

MASTERS = {"touge_vista": 2048, "touge_side_blocks": 512, "touge_side_cap": 128}
CAP = "touge_side_cap"


def _check_version(profile, manifest, cost, index):
    """Strip only trial differences from the in-memory records for equality checks."""
    prepared = Path(json.loads(manifest.read_bytes())["prepared"])
    stage = json.loads((prepared / "stage.json").read_bytes())
    meta = stage["validation"]
    _require(
        meta["horizon"].pop("ridge_profile", "source") == profile
        and meta["roadside"].pop("wall_profile", "source") == profile,
        f"Wrong ridge or wall profile for {profile}",
    )
    hashes = index["hashes"]
    _require(
        hashes.pop("stage.json") == stage_preview.sha(prepared / "stage.json"),
        "Prepared stage changed during export",
    )
    hashes.pop("report")
    meta["horizon"].pop("albedo_sha256")
    meshes = {mesh["name"]: mesh for mesh in index["meshes"]}
    trial = {}
    for name, width in MASTERS.items():
        if profile == "lean" and name != CAP:
            width //= 2
        file = f"render/{name}.dds"
        texture = cost["textures"][file]
        _require(
            texture["width"] == texture["height"] == width
            and texture["packed_match"]
            and hashes.pop(file) == texture["sha256"]
            and meshes[name]["texture"] == name + ".png",
            f"Unexpected {profile} texture for {name}",
        )
        trial[name] = texture["sha256"], meshes[name].pop("texture_sha256")

    # Include prepared assets which the browser never loads, such as the menu
    # and placement reviews. The overview PNG is derived from the vista DDS.
    skip = {"stage.json", "render/touge_vista.png"} | {
        f"render/{name}.dds" for name in MASTERS
    }
    fixed = {
        file: stage_preview.sha(prepared / file)
        for file in cost["prepared_files"]
        if file not in skip
    }
    return (stage, fixed, index, cost["builder"]), trial


def export(base: Path, out: Path):
    """Keep a single mesh set. Count preview bytes before sharing identical files."""
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    results, trials = {}, {}
    with TemporaryDirectory(dir=out.parent) as scratch:
        shared = Path(scratch) / "source"
        for profile in PROFILES:
            manifest = base / (profile + ".json")
            paths = json.loads(manifest.read_bytes())
            _require(
                all(
                    Path(paths[k]).is_absolute()
                    for k in ("prepared", "report", "source")
                ),
                "Expected absolute private build paths",
            )
            folder = Path(scratch) / profile
            cost = visual_cost.audit(manifest)
            index = stage_preview.export(manifest, folder)
            fixed, trial = _check_version(profile, manifest, cost, index)
            trials[profile] = trial
            cost["preview_bytes"] = sum(f.stat().st_size for f in folder.iterdir())
            cost["overrides"] = {}
            results[profile] = cost
            if profile == "source":
                reference = fixed
                continue
            _require(
                fixed == reference, f"Geometry or shared assets changed in {profile}"
            )
            for name, (dds, png) in trial.items():
                source_dds, source_png = trials["source"][name]
                _require(
                    dds != source_dds and png != source_png,
                    f"Unchanged {profile} texture for {name}",
                )
                filename = f"{profile}_{name}.png"
                (folder / (name + ".png")).rename(shared / filename)
                cost["overrides"][name] = filename

        _require(trials["lean"][CAP] == trials["balanced"][CAP], "Coping differs")
        (shared / "comparison.json").write_text(
            json.dumps(results, indent=2, allow_nan=False), encoding="utf8"
        )
        # Claim a fresh destination only after all checks pass. Publish the
        # manifest last so an interrupted write cannot look like a valid demo.
        out.mkdir()
        for asset in sorted(
            shared.iterdir(), key=lambda p: p.name == "comparison.json"
        ):
            asset.rename(out / asset.name)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.base, args.out)
