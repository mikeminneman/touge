"""Check transfer to local midpoints of the original route cells.

The earlier 10 m interval score informed where to plant. This check shifts
the ground samples but does not supply a new set of independent intervals.
"""

import argparse
import json
import shutil

import numpy as np

from integrations import growth_audit_evidence as ev
from integrations import growth_audit_probe as probe
from integrations import growth_audit_source as src
from integrations.growth_audit import name
from touge.acr import _require
from touge.project import sha


def midpoints(q):
    _require(
        q.ndim == 4 and q.shape[1] == 2 and q.shape[3] == 2 and np.isfinite(q).all(),
        "Invalid edge coordinates",
    )
    return (q[1:, :, :-1] + q[:-1, :, :-1] + q[1:, :, 1:] + q[:-1, :, 1:]) * 0.25


def copy(source, out, parts):
    for part in parts:
        file = source / (part + ".bin")
        new = out / file.name
        shutil.copyfile(file, new)
        _require(sha(file) == sha(new), "Wrong scratch input")


def measure(source, before, after, shape, *, shifted=False):
    old = np.fromfile(before / "coverage.bin", ev.COVER)["flags"].reshape(shape)
    new = np.fromfile(after / "coverage.bin", ev.COVER)["flags"].reshape(shape)
    terrain = np.fromfile(source / "surface.bin", ev.SURFACE).reshape(shape)
    ground = terrain["slot"] > 0
    _require(((old & new) == old).all(), "Removed baseline vegetation")
    axis = np.load(src.SOURCE / "axis.npy")
    mid = (axis[:-1] + axis[1:]) * 0.5 if shifted else axis
    t = mid[:, None, None, 2]
    q = np.fromfile(source / "samples.bin", "<f4").reshape(*shape, 2)
    distance = np.linalg.norm(q - mid[:, None, None, 3:5], axis=-1)
    left = np.arange(2)[None, :, None] == 0
    arms = np.arange(shape[2])[None, None, :]
    results = {}
    for label, mask in (
        ("all", ground),
        ("unbuffered", ground & (terrain["flags"] == 0)),
        ("road edge within 2m", ground & (arms < 4)),
        (
            "bank",
            ground
            & left
            & (t >= 11325)
            & (t < 11355)
            & (distance >= 8)
            & (distance < 13),
        ),
        ("hollow", ground & (t >= 0) & (t <= 55)),
    ):
        results[label] = [
            int(v.sum())
            for v in (
                mask,
                mask & (old & 2 != 0),
                mask & (new & 2 != 0),
                mask & (new & 2 != 0) & (old & 2 == 0),
            )
        ]
    return results


def run(label, pairs):
    folder = name(label)
    folder.mkdir(exist_ok=False)
    source = folder / "inputs"
    source.mkdir()
    copy(
        src.SOURCE,
        source,
        ("mesh", "cards", "alpha", "trees", "stock", "cover", "original"),
    )
    points = np.fromfile(src.SOURCE / "samples.bin", "<f4").reshape(*ev.SHAPE, 2)
    shift = midpoints(points)
    shift.astype("<f4").tofile(source / "samples.bin")
    probe._run([probe.DLL.resolve(), source.resolve(), source.resolve(), "ground"])
    for key in set(pairs):
        old = name(key)
        summary = json.loads((src.ROOT / (key + ".json")).read_bytes())
        _require(
            summary["control"] == src.MESH
            and summary["coverage"] == sha(old / "coverage.bin"),
            "Wrong candidate registration",
        )
        out = folder / key
        out.mkdir()
        copy(
            old,
            out,
            (
                "cards",
                "mat",
                "mat-alpha",
                "hedge",
                "hedge-alpha",
                "brush",
                "low",
                "trees",
                "stock",
            ),
        )
        probe._run([probe.DLL.resolve(), source.resolve(), out.resolve(), "plants"])
    for a, b in zip(pairs[::2], pairs[1::2], strict=True):
        result = {
            "main": measure(src.SOURCE, name(a), name(b), ev.SHAPE),
            "shift": measure(
                source, folder / a, folder / b, shift.shape[:-1], shifted=True
            ),
        }
        (folder / (a + "-to-" + b + ".json")).write_text(
            json.dumps(result, indent=2), encoding="utf8"
        )
        print(a, b, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    parser.add_argument("pairs", nargs="+")
    args = parser.parse_args()
    _require(len(args.pairs) % 2 == 0, "Specify full pairs")
    run(args.folder, args.pairs)
