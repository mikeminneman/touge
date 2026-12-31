"""Matched Nagao views with the Section A hedge packets and terrain occlusion only."""

import json
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from integrations import sky_bamboo_proof as proof
from integrations import sky_bamboo_sector as sector
from integrations import sky_distance_raster as raster
from integrations.growth_sites import require

kit = sector.kit
guard = sector.guard
# x0, y0, x1, y1, lower band start and stop in the 982 by 552 left sweeps.
VIEWS = {
    350: ("Coppice", 305, 196, 569, 264, 235, 252),
    450: ("Bamboo", 0, 44, 395, 122, 91, 108),
}
KEYS = ("V9", "Edge", "Nagao")


def frame(m):
    meta = json.loads(kit.checked(kit.V9 / "index.json", kit.V9_SHA))
    drive = guard.packet(meta["drive"])
    yaw = -31
    camera = {
        "m": m,
        "yaw": yaw,
        "pitch": -7,
        "height": 1.4,
        "lateral": -1.45,
        "fov": 94,
    }
    eye, _, _ = raster.trace.rays(meta, (m, yaw, -7), np.zeros((1, 2)))
    blocks, parts = [], []
    for item in meta["terrain"]:
        a, b = np.reshape(item["box"], (2, 3))
        if np.linalg.norm(eye - np.clip(eye, a, b)) <= 145:
            blocks.append(guard.packet(item))
            parts.extend(row[:3] for row in item["parts"])
    head = {
        "width": 982,
        "height": 552,
        "mirror": None,
        "camera": camera,
        "parts": parts,
        "driveSize": len(drive),
    }
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", raster.RASTER],
        input=b"".join([json.dumps(head).encode(), b"\n", drive, *blocks]),
    )
    axis = np.frombuffer(raw, "<f8", count=14)
    require(np.allclose(axis[:3], eye, rtol=0, atol=1e-6), "Unexpected lens origin")
    depth = np.frombuffer(raw, "<f4", offset=112).reshape(552, 982, 7)[:, :, 0]
    return axis, depth


def project(v, axis):
    eye, fwd, right, up = axis[:12].reshape(4, 3)
    tx, ty = axis[12:]
    d = v - eye
    z = d @ fwd
    return np.column_stack(
        [(1 + (d @ right) / (z * tx)) * 491, (1 - (d @ up) / (z * ty)) * 276, 1 / z]
    )


def selection(rows, axis, rect):
    a, b, c, d = rect
    eye, fwd = axis[:6].reshape(2, 3)
    v = rows["xyz"] - eye
    z = v @ fwd
    depth = np.linalg.norm(v, axis=1)
    keep = (z > 4) & (depth < 56)
    pts = rows[keep]
    centres = project(pts["xyz"], axis)
    r = np.hypot(pts["radius"].astype(float), pts["height"])
    pad = 2.0 * 491 * r / np.maximum(0.12, z[keep] - r) / axis[12]
    use = np.all(
        (centres[:, :2] + pad[:, None] > [a, b])
        & (centres[:, :2] - pad[:, None] < [c, d]),
        1,
    )
    size = 1.47 * pts["scale"].astype(float).max(1) / (axis[12] * depth[keep])
    lod = np.where(size >= 0.105, 0, np.where(size >= 0.043, 1, 2))
    return pts[use], lod[use]


def study(m, models, packed, texture, lens):
    axis, depth = lens
    name, a, b, c, d, low, high = VIEWS[m]
    kind = kit.PLANTS.index(name) + 24
    rows, lods = selection(packed[packed["model"] == kind], axis, (a, b, c, d))
    pic = proof.Mask(c - a, d - b)
    geometry = [kit.arrays(leaf) for leaf in models[name]]
    for row, mat, lod in zip(rows, guard.transforms(rows), lods, strict=True):
        xyz, uv, ids = geometry[lod]
        pos = project(xyz @ mat.T + row["xyz"], axis) - [a, b, 0]
        require((pos[:, 2] > 0).all(), "Eye clipping required")
        pic.draw(pos, uv, ids, xyz[:, 2], texture, True)
    surface = depth[b:d, a:c]
    pic.z[(surface > 0) & (np.maximum(pic.z, 0) * surface < 1)] = -np.inf
    hit = pic.z > 0
    lower = hit[low - b : high - b]
    columns = lower.any(0)
    active = np.flatnonzero(columns)
    require(len(active) > 1, "Expected lower foliage")
    inside = columns[active[0] : active[-1] + 1]
    metrics = {
        "lod_counts": np.bincount(lods, minlength=3).tolist(),
        "pixels": int(hit.sum()),
        "lower_pixels": int(lower.sum()),
        "lower_columns": int(columns.sum()),
        "lower_empty_interior": int((~inside).sum()),
        "longest_lower_gap": int(np.diff(active).max() - 1),
        "fragments": pic.fragments,
    }
    return pic.image(texture), metrics


def compare(proposal, folder=sector.HOME):
    _, rows = sector.inputs()
    groups, texture = proof.kits(edge=True)
    groups.append(proposal)
    board = Image.new("RGB", (1400, 680), proof.PAPER)
    painter = ImageDraw.Draw(board)
    proof.label(
        painter,
        24,
        18,
        "Nagao    /    Section A only    /    Matched terrain depth and fixed roots",
        24,
    )
    proof.label(
        painter,
        24,
        58,
        "2x crops   ·   Cutout silhouettes without lighting, wind, buildings or other planting",
        17,
    )
    data = {}
    for col, m in enumerate(VIEWS):
        x = 24 + col * 562
        name = VIEWS[m][0]
        lens = frame(m)
        proof.label(painter, x, 105, f"{m} m left    /    {name}", 22)
        data[m] = {}
        for k, (title, models) in enumerate(zip(KEYS, groups, strict=True)):
            panel, stats = study(m, models, rows, texture, lens)
            data[m][title] = stats
            proof.label(
                painter,
                x,
                148 + k * 174,
                f"{title}     /     {stats['lower_pixels']:,} lower pixels",
                16,
            )
            board.paste(
                panel.resize(
                    (panel.width * 2, panel.height * 2), Image.Resampling.NEAREST
                ),
                (x, 170 + k * 174),
            )
    folder.mkdir(parents=True, exist_ok=True)
    board.save(folder / "comparison.png")
    return data


def raised():
    """Probe the full admitted bush envelope along both approaches at 0.5 m."""
    from io import BytesIO

    from integrations import sector_a_fit as fit
    from integrations import sector_e as e

    rows = np.load(BytesIO(kit.checked(sector.AREA / "first.npy", sector.FIRST)))
    rows = rows[rows["role"] != "mow"]
    d, _, _ = fit.read()
    xy = d["xy"][rows["site"]]
    timed = d["timed"][rows["site"]]
    require(
        len(rows) == 511 and timed.min() > 350 and timed.max() < 660, "Shifted stand"
    )
    path = np.frombuffer(kit.checked(e.DRIVE, e.bend.DRIVE), "<f8").reshape(-1, 6)
    result = {}
    for direction, sign in (("forward", 1), ("reverse", -1)):
        count = np.zeros((2, 2), int)
        for t in np.array_split(np.arange(290.0, 720.01, 0.5), 17):
            m, dist, side, h = np.array(
                np.meshgrid(
                    t, np.arange(10.0, 55.01, 0.5), [-1.45, 0, 1.45], [0.4, 1.2]
                )
            ).reshape(4, -1)
            rays = np.stack(
                [
                    e.bend.eye(path, m, -sign * 1.45, 1.4),
                    e.bend.eye(path, m + sign * dist, side, h),
                ],
                1,
            )
            _, hit = e.sight.cylinders(
                rays,
                xy,
                rows["low"] + e.ORIGIN[2] - 0.055,
                rows["high"] + e.ORIGIN[2] + 0.055,
                rows["radius"] + 0.055,
            )
            for j, bucket in enumerate((dist <= 40, dist > 40)):
                count[j] += [bucket.sum(), (hit & bucket).sum()]
        require(count[:, 1].sum() == 0, "Check raised sightline through stand")
        result[direction] = {
            "tested_and_blocked_10_40": count[0].tolist(),
            "tested_and_blocked_40_55": count[1].tolist(),
        }
    return result


def run():
    trial = sector.variant()
    report = compare(trial, sector.HOME / "selected")
    data = {
        "sha": kit.sha(sector.bundle(trial)["hashes.json"]),
        "views": report,
        "raised": raised(),
    }
    (sector.HOME / "selected/comparison.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return data


if __name__ == "__main__":
    print(run())
