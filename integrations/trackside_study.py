"""Publish a local paired study from one unplanted control, with optional prior grove."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import skyline_study, stage_preview, visual_planting


def _read(p):
    return json.loads(p.read_bytes())


def _previous(index, previous, output):
    """Keep only the former grove. Retain the current road and survey frame."""
    before = _read(previous / "index.json")
    keys = [
        "mesh.npz",
        "road.npz",
        "collision.glb",
        "render/vista.glb",
        "render/touge_vista.dds",
    ]
    _require(
        all(before[k] == index[k] for k in ("project", "frame", "origin", "axes"))
        and all(before["hashes"][k] == index["hashes"][k] for k in keys)
        and before["hashes"]["render/touge_grove.glb"]
        != index["hashes"]["render/touge_grove.glb"],
        "Grove must change in a common registered terrain frame",
    )
    layers = [m for m in before["meshes"] if m["name"] == "touge_grove"]
    _require(
        len(layers) == 1 and layers[0]["kind"] == "vista" and "texture" in layers[0],
        "Missing former grove",
    )
    # Copy into a separate temporary directory so no name collides with the
    # current mesh. All source streams are checked before they are renamed.
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        (layer,) = skyline_study.copy_scene(
            {"meshes": layers}, previous, work, keep_vistas=True
        )
        layer["name"] = "previous_grove"
        layer["source"] = {
            k: before["hashes"][k]
            for k in ("stage.json", "render/touge_grove.glb", "render/touge_grove.dds")
        }
        for key in ("file", "texture"):
            old = work / layer[key]
            layer[key] = "previous_grove" + old.suffix
            old.rename(output / layer[key])
    return layer


def _swaps(before, after):
    """Make it impossible for a new tree solution to masquerade as a retype."""
    from integrations.visual_banks import _choice

    trees = before["stand"]["stems"]
    later = after["stand"]["stems"]
    _require(
        before["proposals_sha256"] == after["proposals_sha256"]
        and len(before["sites"]) == len(after["sites"])
        and later[: len(trees)] == trees
        and len(later) - len(trees) == after["stand"].get("fringe", {}).get("added", 0),
        "Different roots, proposals or starting trees",
    )
    count = 0
    for old, new in zip(before["sites"], after["sites"], strict=True):
        if old != new:
            _require(
                old[5] == 2 and new == _choice(old), "Changed site in matched pair"
            )
            count += 1
    _require(
        count and count == len(after["checks"]["green_banks"]), "Missing bank swaps"
    )
    return count


def export(
    manifest,
    preview,
    survey,
    plans,
    destination,
    *,
    previous=None,
    coatings=None,
    earlier=None,
    fringe=None,
):
    """Verify all inputs before publishing a fresh snapshot, never replace one."""
    _require(not destination.exists(), "Use a new review version")
    _require(not fringe or earlier, "Provide the matching planting comparison")
    prepared, hashes = visual_planting._control(manifest, preview, survey)
    index = _read(preview / "index.json")
    stage = _read(prepared / "stage.json")
    _require(
        index["axes"] == "ENU"
        and index["project"] == stage["id"]
        and "native_cover" not in stage["validation"]
        and "grove" in stage["validation"]
        and index["hashes"]["render/touge_grove.glb"]
        == stage["validation"]["grove"]["glb_sha256"]
        and sum(
            m["name"] == "touge_grove" and m["kind"] == "vista" for m in index["meshes"]
        )
        == 1
        and "report" in index["hashes"],
        "Expected a matched unplanted control with registered grove",
    )
    with np.load(survey / "mesh.npz") as survey_data:
        path, length = stage_preview.station_path(stage, survey_data)
        _require(
            np.array_equal(index["origin"], survey_data["origin"])
            and index["length"] == length,
            "Survey does not match the preview",
        )
    first = -float(path[0, 0])
    path[:, 0] += first
    destination.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        work = Path(tmp) / "scene"
        work.mkdir()
        scene = skyline_study.copy_scene(index, preview, work, keep_vistas=True)
        if previous:
            scene.append(_previous(index, previous, work))
        path.astype("<f4").tofile(work / "path.bin")
        origin = "upper" if (plans / "upper").is_dir() else "wide"
        plan = fringe or plans / "lean.json"
        if earlier:
            control = skyline_study.native_sites(
                prepared, preview, plans / origin, earlier, work
            )
            (work / "native.bin").rename(work / "earlier.bin")
            control["file"] = "earlier.bin"
            control["swaps"] = _swaps(_read(earlier)["plan"], _read(plan)["plan"])
        native = skyline_study.native_sites(
            prepared, preview, plans / origin, plan, work
        )
        stats = _read(plan)["plan"]["checks"]
        result = {
            **index,
            "meshes": scene,
            "type": "trackside",
            "total": float(path[-1, 0]),
            "clockStart": first,
            "pathRows": len(path),
            "pathSha256": sha(work / "path.bin"),
            "previous": bool(previous),
            "native": native,
            "clearance": {k: v for k, v in stats.items() if k.endswith("_m")},
        }
        if coatings:
            from integrations.finish_study import attach

            result["coatings"] = attach(prepared, coatings, work, scene)
        if earlier:
            result["earlier"] = control
        _require(
            visual_planting._control(manifest, preview, survey) == (prepared, hashes),
            "Control changed during export",
        )
        (work / "index.json").write_text(
            json.dumps(
                result, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ),
            encoding="utf8",
        )
        size = sum(p.stat().st_size for p in work.iterdir())
        visual_planting._finish(work, destination)
    return {
        "bytes": size,
        "meshes": len(scene),
        "index": sha(destination / "index.json"),
        "plants": native["mixed"],
        "trees": len(native["trees"]),
        "lod0": native["lod0"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "preview", "survey", "plans", "destination"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--previous", type=Path)
    cli.add_argument("--coatings", type=Path)
    cli.add_argument("--earlier", type=Path)
    cli.add_argument("--fringe", type=Path)
    print(export(**vars(cli.parse_args())))
