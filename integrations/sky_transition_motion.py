"""Fixed-camera replay of the archived moving clips. Uses the private V9 data.

The two moving captures differ in speed and switches. Only the first compares
Trim to the baseline. The second supplies additional projection matrices.
"""

import argparse
import json
import struct
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import sky_canopy as art
from integrations import sky_canopy_fine as fine
from integrations import sky_horizon as terrain
from integrations import sky_horizon_raster as raster
from integrations.sky_transition import HEIGHT, OUT, WIDTH, label, require
from touge.project import sha

REPORTS = {
    "trimroll": "345b6eafdd07325902d7a36e1680faedb417cfcebd4d0819d8462b8a3ded4f2a",
    "settled01": "cc33e886b6bce1d25786169c0b874b9a0d97e5552a8a06d6080fdb242ac0ba76",
}
PREPARED = {
    "actions.bin": "0863edaaf708b9f1519d713f311f1d0e61b5cc5df916a7db673aac6ee1868ab3",
    "replay.bin": "c101ab3eb6ca38d9f90826ee6ffde7d853a1da8f25e8d3ee2ba0a098120e32d9",
}
SHAPES = """
import {crown} from "./site/growth-crown.mjs";
import {canopyTrim} from "./site/sky-canopy-trim.mjs";
const meshes=[];
for(const make of [crown,canopyTrim]){
 for(let shape=17;shape<=22;shape++)for(let lod=0;lod<3;lod++)meshes.push(make(shape,lod));
}
console.log(JSON.stringify(meshes));
"""
LIMITS = (65.0, 172.0)
COLUMNS = (
    "prior",
    "current",
    "owner_change",
    "tree_added",
    "tree_lost",
    "flag_tile_change",
    "owner_swap",
)


def write_world(file, doc, roots, held):
    """Write only to a private scratch file. Every byte is checked before use."""
    atlas = Image.open(BytesIO(art.kit.checked(art.HOME / "atlas.png", art.ATLAS)))
    base = np.asarray(atlas.convert("RGBA"))
    _, leaves = fine.kit(base)
    _, alpha, _ = fine.sampler(base, leaves)
    models = json.loads(art.node(SHAPES))
    shapes = art.shapes(roots)
    with file.open("xb") as out:
        out.write(struct.pack("<i", len(alpha)))
        out.write(alpha)
        out.write(struct.pack("<i", len(models)))
        for model in models:
            v, f = art.arrays(model)
            out.write(struct.pack("<ii", len(v), len(f)))
            out.write(v[:, :5].astype("<f4").tobytes())
            out.write(f.astype("<i4").tobytes())
        out.write(struct.pack("<i", len(roots)))
        for i, row in enumerate(roots):
            theta = 6.283185 * float(np.float32(row["seed"] / 2**32))
            out.write(
                struct.pack(
                    "<6f2i",
                    *row["xyz"],
                    row["radius"] * np.sin(theta),
                    row["radius"] * np.cos(theta),
                    row["height"],
                    int(shapes[i]) - 17,
                    int(held[i]),
                )
            )
        for tile in doc["terrain"]:
            if tile["id"] == "sky":
                continue
            for part, v, f, _ in terrain.parts(tile, terrain.trace.packet(tile)):
                out.write(struct.pack("<ii6f", len(v), len(f), *part[3:]))
                out.write(v.astype("<f4").tobytes())
                out.write(f.astype("<i4").tobytes())
        out.write(struct.pack("<i", 0))


def lod(distance):
    return np.searchsorted(LIMITS, distance, side="right")


def active(frame, points, radii, reach):
    """Apply the archived root-sphere tests to the actual reported projection."""
    require((frame["w"], frame["h"]) == (WIDTH, HEIGHT), "Changed camera resolution")
    pose = np.asarray(frame["projection"], float)
    require(
        pose.shape == (14,) and np.isfinite(pose).all() and (pose[12:] > 0).all(),
        "Invalid camera basis",
    )
    delta = points - pose[:3]
    distance = np.linalg.norm(delta, axis=1)
    z = delta @ pose[3:6]
    use = (z + radii > 0.12) & (distance <= reach)
    for axis, tan in [(pose[6:9], pose[12]), (pose[9:12], pose[13])]:
        use &= np.abs(delta @ axis) <= tan * z + radii * np.hypot(1, tan)
    return use, distance


def pair(visible, prior_visible, current, previous, held):
    """Never make a new or culled root count as a geometric handoff."""
    changed = visible & prior_visible & ~held & (current != previous)
    return np.where(changed, previous, current), changed


def write_camera(out, frame, previous, peak, distance, visible, current, prior):
    ids = np.flatnonzero(visible & (distance < 270))
    out.write(
        struct.pack(
            "<5i28f",
            len(ids),
            WIDTH,
            HEIGHT,
            peak["col"],
            peak["row"],
            *frame["projection"],
            *previous["projection"],
        )
    )
    out.write(np.c_[ids, current[ids], prior[ids]].astype("<i4").tobytes())


def clips(file, doc, packets, roots, held):
    controls = []
    points = roots["xyz"].astype(float)
    radii = np.hypot(roots["radius"].astype(float), roots["height"].astype(float))
    reach = np.array(doc["proposal"]["ranges"])[roots["flags"] >> 2, 1].astype(float)
    parent = sum(p["n"] for group, p in packets if group == "parent")
    reach[:parent] = 700
    require(reach.min() > 300, "Shorter tree range")
    with file.open("xb") as out:
        for name, pin in REPORTS.items():
            report = json.loads(art.kit.checked(OUT.parent / name / "report.json", pin))
            require(report["registration"]["id"] == doc["id"], "Changed V9 identity")
            for group in report["captures"]:
                previous = None
                for i, row in enumerate(group["rows"]):
                    frame = group["trial"]["results"][i]
                    base = group["control"]["results"][i]
                    require(
                        frame["projection"] == base["projection"]
                        and frame["m"] == row["m"]
                        and frame["cells"] == base["cells"],
                        "Unmatched moving frames",
                    )
                    visible, distance = active(frame, points, radii, reach)
                    level = lod(distance)
                    if name == "trimroll":
                        require(
                            int((visible & ~held).sum()) == frame["branches"],
                            "Changed branch selection",
                        )
                    if previous is not None:
                        before, old_visibility, old_level = previous
                        prior, changed = pair(
                            visible, old_visibility, level, old_level, held
                        )
                        write_camera(
                            out,
                            frame,
                            before,
                            row["peak"],
                            distance,
                            visible,
                            level,
                            prior,
                        )
                        transitions = np.minimum(level, old_level)[changed]
                        controls.append(
                            {
                                "clip": name,
                                "centre": group["centre"],
                                "step": i,
                                "timed_m": row["m"],
                                "near": int((transitions == 0).sum()),
                                "far": int((transitions == 1).sum()),
                                "flags": row["flags"],
                                "block": row["peak"],
                            }
                        )
                    previous = frame, visible, level
    require(len(controls) == 672, "Expected 672 camera transitions")
    return controls


def prepare(folder):
    doc, packets, roots = art.registry()
    ledger = json.loads(art.kit.checked(fine.FOLDER / "rows.json", fine.LEDGER))
    pins = {(key, index) for key, _, ids in ledger for index in ids}
    held = np.array([(p["file"], i) in pins for _, p in packets for i in range(p["n"])])
    require(held.sum() == 951, "Changed canopy exceptions")
    write_world(folder / "replay.bin", doc, roots, held)
    controls = clips(folder / "actions.bin", doc, packets, roots, held)
    for name, digest in PREPARED.items():
        require(sha(folder / name) == digest, "Changed signed motion input " + name)
    return controls


def summarize(counts):
    result = {}
    for i, distance in enumerate(LIMITS):
        table = counts[:, 7 * i : 7 * i + 7]
        changes = table[:, 2]
        require(
            np.array_equal(changes, table[:, 3] + table[:, 4] + table[:, 6]),
            "Changed owner accounting",
        )
        totals = {
            key: int(col.sum()) for key, col in zip(COLUMNS, table.T, strict=True)
        }
        result[str(int(distance))] = {
            **totals,
            "p95": float(np.quantile(changes, 0.95)),
            "peak": int(changes.max()),
            "nonzero": int((changes > 0).sum()),
        }
    return result


def replay(folder):
    folder.mkdir(parents=True, exist_ok=False)
    controls = prepare(folder)
    source = Path(__file__).with_name("sky_transition_depth.cs")
    (folder / "Motion.csproj").write_text(raster.PROJECT, encoding="utf8")
    (folder / "Motion.cs").write_bytes(source.read_bytes())
    raster.run(
        folder,
        [
            "build",
            "Motion.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
    )
    raster.run(folder, ["out/Motion.dll"])
    counts = np.loadtxt(folder / "action-coverage.csv", delimiter=",").reshape(
        len(controls), 2, 21
    )
    require(np.isfinite(counts).all(), "Invalid depth output")
    summary = {}
    for j, variant in enumerate(["baseline", "trim"]):
        for rec, m in zip(controls, counts[:, j], strict=True):
            rec[variant] = {
                "65": dict(zip(COLUMNS, map(int, m[:7]), strict=True)),
                "172": dict(zip(COLUMNS, map(int, m[7:14]), strict=True)),
                "mixed": int(m[14]),
                "coverage": int(m[15]),
                "flag_tree_pixels": int(m[16]),
                "depth_m": float(m[17]),
                "motion_px": float(m[18]),
                "largest_root": int(m[19]) if m[20] else None,
                "largest_change": int(m[20]),
            }
        for name in REPORTS:
            ids = [i for i, row in enumerate(controls) if row["clip"] == name]
            summary.setdefault(name, {})[variant] = summarize(counts[ids, j])
    result = {
        "input_sha256": PREPARED,
        "worker_sha256": sha(source),
        "summary": summary,
        "steps": controls,
    }
    (folder / "screen.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label", type=label)
    args = parser.parse_args()
    print(json.dumps(replay(OUT / args.label), indent=2))
