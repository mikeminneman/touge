"""Verify the Lean BC1 control, then compare original same-slot material trials."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import (
    roadside,
    valley_trial,
    visual_finish,
    visual_masonry,
    visual_planting,
)


def _masters():
    standard = {role: roadside.texture(role) for role in visual_finish.ROLES}
    blocks, cap = visual_masonry.finish(
        Image.fromarray(standard["blocks"]), Image.fromarray(standard["cap"]), lean=True
    )
    standard.update(blocks=np.array(blocks), cap=np.array(cap))
    return standard


def _measure(path):
    with Image.open(path) as img:
        a = np.asarray(img.convert("RGB"))
    rgb = a.reshape(-1, 3)
    y = rgb @ [0.2126, 0.7152, 0.0722]
    return {
        "sha256": sha(path),
        "bytes": path.stat().st_size,
        "side": len(a),
        "mean_rgb": np.round(rgb.mean(axis=0), 2).tolist(),
        "luma_5_50_95": np.round(np.percentile(y, [5, 50, 95]), 2).tolist(),
    }


def generate(prepared, output):
    _require(not output.exists(), "Choose a new finish directory")
    write = valley_trial._encoder()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "finish"
        control = _masters()
        report = {"stage": sha(prepared / "stage.json"), "profiles": {}}
        for version in ("lean", *visual_finish.PROFILES):
            folder = root / version
            folder.mkdir(parents=True)
            layers = {}
            for role, baseline in control.items():
                name = roadside.PREFIX + role
                path = folder / (name + ".dds")
                pixels = (
                    baseline
                    if version == "lean"
                    else visual_finish.albedo(role, version)
                )
                write(path, pixels)
                if version == "lean":
                    _require(
                        sha(path) == sha(prepared / "render" / path.name),
                        f"Wrong Lean control for {role}",
                    )
                layers[name] = _measure(path)
            report["profiles"][version] = {
                "bytes": sum(m["bytes"] for m in layers.values()),
                "maps": layers,
            }
        visual_planting._save(root, "finish", report)
        visual_planting._finish(root, output)
    return report


def attach(prepared, coatings, work, scene):
    """Only decode trials that reproduce the checked material and baseline."""
    report = json.loads((coatings / "finish.json").read_bytes())
    _require(
        report["stage"] == sha(prepared / "stage.json"), "Finish for another control"
    )
    with TemporaryDirectory(dir=work.parent) as tmp:
        _require(
            generate(prepared, Path(tmp) / "verify") == report,
            "Unexpected material fingerprint",
        )
    before = report["profiles"]["lean"]
    for name, spec in before["maps"].items():
        matching = [layer for layer in scene if layer["name"] == name]
        _require(
            len(matching) == 1 and "texture" in matching[0],
            "Expected a textured roadside strip",
        )
        source = prepared / "render" / (name + ".dds")
        _require(sha(source) == spec["sha256"], "Changed roadside DDS")
        with (
            Image.open(source) as img,
            Image.open(work / matching[0]["texture"]) as preview,
        ):
            _require(
                np.array_equal(
                    np.array(img.convert("RGB")), np.array(preview.convert("RGB"))
                ),
                "Unmatched Lean preview",
            )
    versions = {}
    for version, label in visual_finish.PROFILES.items():
        stats = report["profiles"][version]
        files = {}
        for name, expected in stats["maps"].items():
            source = coatings / version / (name + ".dds")
            _require(sha(source) == expected["sha256"], "Changed trial DDS")
            path = work / (version + "_" + name + ".png")
            _require(not path.exists(), "Duplicate finish map")
            with Image.open(source) as img:
                img.convert("RGB").save(path, compress_level=2)
            files[name] = {
                "file": path.name,
                "sha256": sha(path),
                "dds": expected["sha256"],
            }
        versions[version] = {"label": label, "bytes": stats["bytes"], "maps": files}
    return {"before": before["bytes"], "versions": versions}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prepared", type=Path)
    cli.add_argument("output", type=Path)
    result = generate(**vars(cli.parse_args()))
    for name, row in result["profiles"].items():
        print(name, row["bytes"], "DDS bytes")
        for role, stats in row["maps"].items():
            print(role, stats["side"], stats["mean_rgb"], stats["luma_5_50_95"])
