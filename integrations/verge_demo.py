"""Publish a new, immutable set of preview-only plants on a frozen material comparison."""

import argparse
import hashlib
import json
import re
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from touge.acr import _require

if __package__:
    from . import verge_sites
else:
    import verge_sites


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pack_region(control, trial):
    """Deflate both states of one changed rectangle, in WebGL RGBA row order."""

    def pixels(path):
        with Image.open(path) as image:
            return np.array(image.convert("RGBA"))

    before, after = pixels(control), pixels(trial)
    _require(before.shape == after.shape == (1024, 1024, 4), "Unexpected map size")
    y, x = np.where((before != after).any(axis=2))
    _require(len(x) > 0, "Unchanged valley")
    i, j = int(x.min()), int(y.min())
    width, height = int(x.max()) + 1 - i, int(y.max()) + 1 - j
    rect = np.s_[j : j + height, i : i + width]
    data = zlib.compress(before[rect].tobytes() + after[rect].tobytes(), 9)
    frames = np.frombuffer(zlib.decompress(data), dtype="u1").reshape(
        2, height, width, 4
    )
    restored = before.copy()
    for expected, frame in ((after, frames[1]), (before, frames[0])):
        restored[rect] = frame
        _require(np.array_equal(restored, expected), "Lossy valley round trip")
    return [i, j, width, height], data


def export(preview: Path, review: Path, out: Path, *, valley=None, seed=7325):
    if out.exists():
        raise FileExistsError(out)
    _require(
        re.fullmatch(r"v[1-9]\d*", preview.name), "Expected a versioned material demo"
    )
    index = json.loads((preview / "index.json").read_bytes())
    report = json.loads((preview / "comparison.json").read_bytes())["lean"]
    for spec in index["meshes"]:
        _require(
            digest(preview / spec["file"]) == spec["sha256"], "Altered preview geometry"
        )
    trial = verge_sites.generate(preview, review, seed=seed)
    trial.update(
        base=preview.name,
        stage=report["stage_ucas_sha256"],
        indexHashes=index["hashes"],
        meshes=[m["sha256"] for m in index["meshes"]],
        length=index["length"],
        kind="Procedural verge proposals, no physics or survey claims",
        layout="local ENU xyz, radius, height, form, seed, timed metres, run index",
        materials={
            name: digest(preview / file) for name, file in report["overrides"].items()
        },
    )
    if valley:
        image = valley / "relief.png"
        info = json.loads((valley / "relief.json").read_bytes())
        _require(
            info["control_match"]
            and info["control_png_sha256"] == trial["materials"]["touge_vista"]
            and info["png_sha256"] == digest(image),
            "Valley trial does not match this material set",
        )
        rect, packed = pack_region(preview / report["overrides"]["touge_vista"], image)
        trial["valley"] = {
            "rect": rect,
            "sha256": hashlib.sha256(packed).hexdigest(),
            "bytes": len(packed),
            "report": info,
        }
    payload = json.dumps(
        trial, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    out.mkdir(parents=True)
    if valley:
        (out / "relief.bin").write_bytes(packed)
    (out / "sites.json").write_text(payload, encoding="utf8")
    return trial["stats"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--valley", type=Path)
    parser.add_argument("--seed", type=int, default=7325)
    args = parser.parse_args()
    print(
        export(args.preview, args.review, args.out, valley=args.valley, seed=args.seed)
    )
