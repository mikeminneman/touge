"""Independent pixel-centre terrain checks, excluding plants and the HUD."""

import argparse
import json
import subprocess
import zlib

import numpy as np
import shapely as sh
from PIL import Image

from integrations import sky_litter as kit
from integrations import sky_verge_camera as camera
from integrations import sky_verge_survey as src
from touge.project import sha

POINTS = (
    (4800, -31),
    (5400, 31),
    (5700, -31),
    (11350, -31),
    (0, 0),
    (483, 0),
    (12670, 0),
)
SCRIPT = r"""import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([m,yaw])=>
  viewpoint(d,{m,yaw,pitch:-7,lateral:-1.45,height:1.4,fov:94},982/552))));"""


def occupancy(cells, bank, xy):
    lookup = np.zeros((256, 256), int)
    for i, c in enumerate(cells):
        x, y = c["xy"]
        lookup[128 + y, 128 + x] = i + 1
    q = xy * 2 - 0.5
    base = np.floor(q).astype(int)
    f = q - base
    power = np.zeros(len(q))
    for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
        u, v = (base + [i, j]).T
        page = lookup[128 + v // 256, 128 + u // 256] - 1
        points = (page >= 0) & bank[page, v & 255, u & 255]
        power += (
            points * (f[:, 0] if i else 1 - f[:, 0]) * (f[:, 1] if j else 1 - f[:, 1])
        )
    return power


def samples(idx, pose):
    eye = np.array(pose["eye"])
    axes = np.array([pose[k] for k in ("right", "up", "forward")])
    tx, ty = pose["tx"], pose["ty"]
    x, y = eye[:2]
    tri = []
    slots = []
    for k, v, f in src.triangles(idx, (x - 52, y - 52, x + 52, y + 52)):
        if k in (0, 15, 21, 38):
            continue
        q = (v["xyz"][f] - eye) @ axes.T
        valid = (q[:, :, 2].min(1) > 0.12) & (q[:, :, 2].min(1) < 42.0)
        for i, w in enumerate([tx, ty]):
            valid &= ((q[:, :, i] - w * q[:, :, 2]).min(1) < 0) & (
                (q[:, :, i] + w * q[:, :, 2]).max(1) > 0
            )
        if valid.any():
            tri.append(q[valid])
            slots.append(np.full(valid.sum(), k))
    y, x = np.indices((276, 491))
    rays = np.column_stack(
        [((x.ravel() + 0.5) / 491 * 2 - 1) * tx, (1 - (y.ravel() + 0.5) / 276 * 2) * ty]
    )
    z, slot = camera.screen_hits(np.concatenate(tri), np.concatenate(slots), rays)
    xyz = eye + np.column_stack([rays, np.ones(len(rays))]) * z[:, None] @ axes
    keep = (
        (z > 0)
        & (np.linalg.norm(xyz - eye, axis=1) < 40)
        & np.isin(slot, [1, 5, 12, 13, 14])
    )
    return xyz[keep, :2], slot[keep]


def tally(v):
    a, b = np.unique(v, return_counts=True)
    return {str(k): int(n) for k, n in zip(a, b, strict=True)}


REGISTERED = "9960a571ac44d161227b2b8faea39db72e383e0a28883a72a3360bb760bdc26c"


def checked_mask(folder):
    manifest = folder / "lab-litter.json"
    kit.require(sha(manifest) == REGISTERED, "Changed litter registration")
    data = json.loads(manifest.read_bytes())
    bank = kit.unpack(np.fromfile(folder / "support.bin", "u1").reshape(-1, kit.SIDE))
    payload = folder / data["mask"]["file"]
    kit.require(
        sha(folder / "support.bin") == kit.PROOF and sha(payload) == payload.stem,
        "Changed litter content",
    )
    full = np.frombuffer(zlib.decompress(payload.read_bytes()), "u1").reshape(
        kit.SIDE, kit.SIDE
    )
    mask = kit.unpack(full[kit.ROWS :])
    kit.require(
        not np.any(mask & ~bank) and int(mask.sum()) == data["eligible"],
        "Expanded soil support",
    )
    kit.require(not full[: kit.ROWS, :540].any(), "Overlapping verge data")
    return mask


TOE = "fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61"


def toe(folder):
    idx, field, _ = kit.checked_source()
    bank = checked_mask(folder)
    path = src.gv.SITE / "lab-toe.json"
    kit.require(sha(path) == TOE, "Stale wall toe study")
    proposed = json.loads(path.read_bytes())
    projected = []
    for case in proposed["cells"]:
        original = next(t for t in idx["terrain"] if t["id"] == case["key"])
        kit.require(original["file"] == case["original"] + ".bin", "Changed toe parent")

        def faces(packet, slots=case["slots"]):
            return src.triangles(
                {"terrain": [packet]}, (-20000, -20000, 20000, 20000), set(slots)
            )

        for before, after in zip(faces(original), faces(case["cell"]), strict=True):
            k, v, t = before
            q, w, f = after
            a, b = v["xyz"][t], w["xyz"][f]
            kit.require(k == q and a.shape == b.shape, "Unmatched toe slot")
            change = (a != b).any((1, 2))
            projected.extend([a[change, :, :2], b[change, :, :2]])
    shapes = sh.convex_hull(sh.multipoints(np.concatenate(projected).astype(float)))
    check, near = kit.protect_walls(field["cells"], bank, shapes)
    kit.require(np.array_equal(bank, check), "Changed toe overlaps the litter mask")
    proof = {"toe": TOE, "original_and_changed_triangles": len(shapes), "min_m": near}
    print(proof)
    with (folder / "toe.json").open("xb") as out:
        out.write((json.dumps(proof, indent=2) + "\n").encode())


def review(folder):
    idx, field, _ = kit.checked_source()
    poses = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", SCRIPT, json.dumps(POINTS)],
            input=src.packet(idx["drive"]),
        )
    )
    limits = kit.limits.load()
    bank = checked_mask(folder)
    views = []
    for (m, yaw), pose in zip(POINTS, poses, strict=True):
        xy, slot = samples(idx, pose)
        soil = np.isin(slot, [1, 12])
        xy = xy[soil]
        d = limits.query(xy)
        f = src.field_values(field, xy)
        selected = occupancy(field["cells"], bank, xy) > 0
        kit.require(
            not np.any(selected & ~d.allowed(0, 0.19)), "Protected foreground sample"
        )
        kit.require(
            not np.any(selected & (kit.route.reserve_fade(xy) <= 0)), "Inside a reserve"
        )
        low = d.pavement_m < kit.limits.MOW_M
        held = (d.hard_m <= 0.08) & ~low
        summary = {
            "m": m,
            "yaw": yaw,
            "terrain": tally(slot),
            "soil": len(xy),
            "mown": int(low.sum()),
            "other_holds": tally(d.hard_reason[held]),
            "screened": int(selected.sum()),
            "strong": int((selected & (f[:, 0] > 0.4)).sum()),
        }
        if selected.any():
            summary["minimum_m"] = [
                round(float(v[selected].min()), 4)
                for v in (d.hard_m, d.soft_m, d.pavement_m)
            ]
        print(summary, flush=True)
        views.append(summary)
    with (folder / "final-views.json").open("xb") as out:
        out.write((json.dumps(views, indent=2) + "\n").encode())


def frame_pair(folder, a, b):
    for row in (a, b):
        kit.require(
            type(row["i"]) is int and type(row["j"]) is int, "Unknown frame labels"
        )
        kit.require(
            all(k in row for k in ("t", "calls", "plants", "tufts")),
            "Missing draw counts",
        )
    kit.require(a["j"] != b["j"] and {**a, "j": b["j"]} == b, "Unmatched render counts")
    left, right = [folder / f"{x['j']}-{x['i']}.png" for x in (a, b)]
    with Image.open(left) as i, Image.open(right) as j:
        kit.require(
            i.size == j.size and i.mode == j.mode and i.mode in ("RGBA", "RGB"),
            "Unmatched images",
        )
        delta = np.abs(
            np.asarray(i, dtype=np.int16) - np.asarray(j, dtype=np.int16)
        ).max(2)
    y, x = np.nonzero(delta)
    result = {
        "id": a["i"],
        "same_bytes": sha(left) == sha(right),
        "changed": len(y),
        "over_5": int((delta > 5).sum()),
        "over_15": int((delta > 15).sum()),
        "max": int(delta.max()),
    }
    if len(x):
        result["box"] = [int(x.min()), int(y.min()), int(x.max()), int(y.max())]
    return result


def frames(folder, left, right):
    rows = json.loads((folder / "stats.json").read_bytes())
    table = {(row["i"], row["j"]): row for row in rows}
    kit.require(len(table) == len(rows) and table, "Repeated or missing frame")
    result = []
    for i in sorted({row["i"] for row in rows}):
        kit.require((i, left) in table and (i, right) in table, "Missing paired state")
        result.append(frame_pair(folder, table[i, left], table[i, right]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--toe", action="store_true")
    mode.add_argument("--frames", nargs=2, type=int, metavar=("LEFT", "RIGHT"))
    args = parser.parse_args()
    if args.frames:
        print(
            json.dumps(
                frames(kit.ROOT.parent / kit.study(args.label).name, *args.frames),
                indent=2,
            )
        )
    elif args.toe:
        toe(kit.study(args.label))
    else:
        review(kit.study(args.label))
