"""Sparse static camera check of the Mikuni proposal in local ENU metres."""

import argparse
import json
import subprocess

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter

from integrations import sky_mikuni as m
from integrations import sky_soil
from integrations import sky_soil_view as screen
from touge.acr import _require
from touge.project import sha

POSES = (
    (6840, 20, -4, 81),
    (6850, 31, -7, 94),
    (6868, 55, -10, 81),
    (6880, 66, -10, 81),
    (6900, 31, -7, 94),
    (6920, 26, -6, 81),
    (6945, 67, -11, 81),
    (6950, 31, -7, 94),
    (6980, 36, -6, 81),
    (7000, 31, -7, 94),
)
CAMERA = """
import fs from 'node:fs';
import {drive,viewpoint} from './site/growth-model.mjs';
const b=fs.readFileSync(0),path=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
const rows=JSON.parse(process.argv[1]).map(([m,yaw,pitch,fov])=>{
  const v=viewpoint(path,{m,yaw,pitch,fov,lateral:-1.45,height:1.4},16/9);
  return [m,yaw,v.tx,...v.eye,...v.forward,...v.right,...v.up];
});
console.log(JSON.stringify(rows));
"""


def sample(xy, slot, mask):
    """Mirror shader indices with zero lookup for every hard surface."""
    q = np.floor((xy - m.ORIGIN) * 10).astype(int)
    keep = ((q >= 0) & (q < m.SIZE)).all(1) & np.isin(slot, list(sky_soil.SOFT))
    out = np.zeros(len(xy), dtype="u1")
    out[keep] = mask[q[keep, 1], q[keep, 0]]
    return out


def visible(meta, cam):
    """Near and middle surfaces within 114 m, at a 4 pixel stride.

    Uniform scaling allows the same registered soil projection kernel
    to use a 36 cm near plane and 114 m far plane in this test.
    """
    eye = cam[3:6] / 3
    axes = cam[6:15].reshape(3, 3)
    focal = screen.W / 2 / cam[2]
    path = []
    for record in meta["terrain"]:
        if not screen.near(eye, np.asarray(record["box"]) / 3):
            continue
        for part, (slot, pts, ix) in zip(
            record["parts"], sky_soil.triangles(record), strict=True
        ):
            if not screen.near(eye, np.asarray(part[3:]) / 3):
                continue
            for pix, _, point, *_ in screen.fragments(
                pts["xyz"][ix].astype(float) / 3, eye, axes, focal
            ):
                dist = np.linalg.norm(point, axis=1) * 3
                path.append(
                    np.column_stack(
                        (pix, dist, np.full(len(pix), slot), (point + eye) * 3)
                    )
                )
    rows = np.concatenate(path)
    _require(np.isfinite(rows).all(), "Invalid Mikuni projection")
    order = rows[:, 1].argsort()
    _, first = np.unique(rows[order, 0], return_index=True)
    selected = rows[order[first]]
    return selected[selected[:, 1] < 114.0]


def compare(directory, index, rows=None):
    images = [
        np.asarray(Image.open(directory / f"{n}-{index}.png").convert("RGB"))
        for n in range(4)
    ]
    _require(
        all(a.shape == (screen.H, screen.W, 3) for a in images),
        "Mismatched hardware frame",
    )
    changed = np.any(images[0] != images[1], axis=2)
    report = {
        "pixels": int(changed.sum()),
        "mean_rgb8": [round(float(a[changed].mean()), 2) for a in images]
        if changed.any()
        else [],
    }
    if rows is not None:
        ids = rows[np.isin(rows[:, 2], [2, 3, 6, 11]), 0].astype(int)
        report["road_samples"] = int(ids.size)
        report["road_sample_deltas"] = int(
            changed[:: screen.STEP, :: screen.STEP].ravel()[ids].sum()
        )
        gap = distance_transform_edt(changed)[:: screen.STEP, :: screen.STEP].ravel()[
            ids
        ]
        report["road_delta_to_unchanged_px"] = float(gap.max(initial=0))
        report["road_deltas_interior"] = int((gap > 1.5).sum())
    return report


def detail(directory, index):
    images = [
        np.asarray(Image.open(directory / f"{n}-{index}.png").convert("RGB"))
        for n in range(5)
    ]
    _require(
        all(a.shape == (screen.H, screen.W, 3) for a in images), "Changed detail frame"
    )
    for j in (0, 1):
        control = Image.open(directory.parent / "miku1" / f"{j}-{index}.png").convert(
            "RGB"
        )
        _require(
            np.array_equal(np.asarray(control), images[j]), "Changed first-run image"
        )
    mask = np.any(images[0] != images[1], axis=2)
    delta = np.any(images[1] != images[2], axis=2)
    outside = delta & ~mask
    _require(
        not outside.any()
        or (mask.any() and distance_transform_edt(~mask)[outside].max() <= 1.5),
        "Unexpected chip footprint",
    )
    valid = distance_transform_edt(mask) > 4
    report = {
        "pixels": int(delta.sum()),
        "edge": int(outside.sum()),
        "interior": int(valid.sum()),
        "luma": [],
    }
    if valid.any():
        for image in images[1:]:
            y = image @ np.array([0.2126, 0.7152, 0.0722])
            report["luma"].append(
                [
                    round(float(y[valid].mean()), 2),
                    round(float((y - gaussian_filter(y, 1))[valid].std()), 2),
                ]
            )
    return report


def analyse(meta, cam, mask, paired=False):
    rows = visible(meta, cam)
    slot, xy = rows[:, 2], rows[:, 3:5]
    alpha = sample(xy, slot, mask)
    used = alpha > 0
    first = xy[:, 1] > -4576
    _require(
        not np.any(used & ~np.isin(slot, [1, 12])), "Unexpected changed hard surface"
    )
    result = {
        "m": int(cam[0]),
        "yaw": int(cam[1]),
        "first_hits": len(rows),
        "north": int((used & first).sum()),
        "south": int((used & ~first).sum()),
        "full_strength": int((alpha == 255).sum()),
        "road_and_paint_unchanged": int(np.isin(slot, [2, 3, 6, 11]).sum()),
        "nearest_m": round(float(rows[used, 1].min()), 2) if used.any() else None,
    }
    if paired and result["m"] in (6840, 6868, 6880, 6920, 6945):
        result["paired"] = compare(m.LAB.parent / "miku1", result["m"], rows)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--paired", action="store_true", help="Check the local miku1 hardware captures"
    )
    parser.add_argument(
        "--chips", action="store_true", help="Include the second texture trial miku2"
    )
    args = parser.parse_args()
    meta = sky_soil.registration()
    source = m.LAB / "lab-mikuni.json"
    _require(sha(source) == m.PIN, "Changed Mikuni pair")
    doc = json.loads(source.read_bytes())
    _require(sha(m.LAB / "Mikuni.r8") == doc["raw"], "Changed Mikuni mask")
    mask = np.fromfile(m.LAB / "Mikuni.r8", dtype="u1").reshape(m.SIZE[::-1])
    cmd = ["node", "--input-type=module", "-e", CAMERA, json.dumps(POSES)]
    data = sky_soil.sky_tufts.wind.packet(m.WEB, meta["drive"])
    cams = np.asarray(json.loads(subprocess.check_output(cmd, input=data)))
    results = [analyse(meta, cam, mask, args.paired or args.chips) for cam in cams]
    if args.paired or args.chips:
        directory = m.LAB.parent / "miku1"
        controls = {i: compare(directory, i)["pixels"] for i in (3, 14, 7000)}
        _require(not any(controls.values()), "Mikuni changed unrelated controls")
        stats = json.loads((directory / "stats.json").read_bytes())
        for index in (3, 9, 14, 6800, 6840, 6868, 6880, 6920, 6945, 7000):
            states = [
                {k: v for k, v in row.items() if k != "j"}
                for row in stats
                if row["i"] == index
            ]
            _require(
                len(states) == 4 and all(row == states[0] for row in states),
                "Unexpected scene budget change",
            )
        print("Control deltas", controls)
        if args.chips:
            alt = directory.parent / "miku2"
            extra = json.loads((alt / "stats.json").read_bytes())
            for row in extra:
                ref = next(r for r in stats if r["i"] == row["i"] and r["j"] == 0)
                _require({**ref, "j": row["j"]} == row, "Detail scene budget changed")
            keys = (3, 9, 14, 6800, 6840, 6868, 6880, 6920, 6945, 7000)
            _require(
                sorted((r["i"], r["j"]) for r in extra)
                == [(k, j) for k in keys for j in range(5)],
                "Missing chip captures",
            )
            chips = {index: detail(alt, index) for index in keys}
            (m.LAB / "detail.json").write_text(
                json.dumps(chips, indent=2) + "\n", encoding="utf8", newline="\n"
            )
    _require(
        results[0]["north"] and max(r["south"] for r in results) > 0,
        "No visible Mikuni lot",
    )
    (m.LAB / "camera.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    for r in results:
        print(r)


if __name__ == "__main__":
    main()
