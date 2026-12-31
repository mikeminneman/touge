"""Registered static driver rays and matched local stills for the soil trial.

The CPU check computes exact per-triangle pixel gradients at a sparse screen
grid, clipping to the nearest visible static surface. Instances, antialiasing
and extra viewer coverage layers are left for the independent image pairs.
"""

import argparse
import hashlib
import json

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from integrations import sky_feather, sky_soil, sky_tufts, sky_tufts_pairs
from touge.acr import _require
from touge.project import sha

PROBES = (
    (0, 0),
    (0, -31),
    (0, 31),
    (50, 0),
    (4800, -31),
    (5700, -31),
    (11250, -31),
    (13150, -31),
)
CAPTURE = "38eaae3d605deb99a67c176b4cdde8119fdf417d4e17d38ea5890a89df4c26f3"
STEP = 4
W, H = 1002, 564


def near(eye, box):
    region = np.asarray(box, float).reshape(2, 3)
    return np.linalg.norm(np.clip(eye, *region) - eye) < 38.0


def fragments(xyz, eye, axes, focal):
    """Return candidates and analytic differentials on each parent plane.

    A row ray r=(1,u,v) in forward, right, up axes intersects a triangle
    with rows T at r T^-1, divided by the sum of that vector. The reciprocal
    sum is forward depth and differentiating it gives both pixel gradients.
    """
    cam = (xyz - eye) @ axes.T
    tx = 0.5 * W / focal
    ty = 0.5 * H / focal
    x, y, z = np.moveaxis(cam, 2, 0)
    inside = (x.max(1) > 0.12) & (x.min(1) < 38)
    for gap in (tx * x + y, tx * x - y, ty * x + z, ty * x - z):
        inside &= gap.max(1) >= 0
    inside &= np.abs(np.linalg.det(cam)) > 1e-9
    ids = np.flatnonzero(inside)
    if not len(ids):
        return
    corners = cam[ids]
    screen = corners[:, :, 1:] / np.maximum(0.12, corners[:, :, :1]) * [
        focal,
        -focal,
    ] + [W / 2, H / 2]
    lo = np.ceil((screen.min(1) - 0.5) / STEP).astype(int)
    hi = np.floor((screen.max(1) - 0.5) / STEP).astype(int)
    # A clipped vertex may extend either way. A full screen bound for
    # near-plane crossings avoids omitting a sliver of the closest face.
    crossing = corners[:, :, 0].min(1) <= 0.12
    lo[crossing] = 0
    hi[crossing] = [W, H]
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [(W - 1) // STEP, (H - 1) // STEP])
    spans = np.maximum(0, hi - lo + 1)
    count = spans.prod(1)
    cumulative = count.cumsum()
    inverse = np.linalg.inv(corners)
    for start in range(0, int(cumulative[-1]), 100000):
        flat = np.arange(start, min(start + 100000, cumulative[-1]))
        j = np.searchsorted(cumulative, flat, side="right")
        offset = flat - cumulative[j] + count[j]
        column = lo[j, 0] + offset % spans[j, 0]
        row = lo[j, 1] + offset // spans[j, 0]
        r = np.column_stack(
            (
                np.ones(len(flat)),
                (column * STEP + 0.5 - W / 2) / focal,
                (H / 2 - row * STEP - 0.5) / focal,
            )
        )
        bary = np.einsum("ij,ijk->ik", r, inverse[j])
        total = bary.sum(1)
        valid = (bary.min(1) >= -1e-12) & (total > 1 / 38) & (total < 1 / 0.12)
        if not valid.any():
            continue
        use = j[valid]
        depth = 1 / total[valid, None]
        point = (r[valid] @ axes) * depth
        derivative = inverse[use].sum(2)
        dx = (axes[1] - point * derivative[:, 1:2]) * depth / focal
        dy = (point * derivative[:, 2:3] - axes[2]) * depth / focal
        pixel = row[valid] * ((W + STEP - 1) // STEP) + column[valid]
        yield pixel, ids[use], point, dx, dy, bary[valid] * depth


def visible(meta, cam):
    eye = cam[3:6] - [0, 0, meta["origin"][2]]
    axes = cam[6:15].reshape(3, 3)
    focal = W / 2 / cam[2]
    path = []
    for record in meta["terrain"]:
        if not near(eye, record["box"]):
            continue
        for part, (s, pts, idx) in zip(
            record["parts"], sky_soil.triangles(record), strict=True
        ):
            if not near(eye, part[3:]):
                continue
            for pix, t, point, dx, dy, b in fragments(
                pts["xyz"][idx], eye, axes, focal
            ):
                field = pts[idx[t]]
                norm = (b[:, :, None] * field["normal"]).sum(1)
                norm /= np.linalg.norm(norm, axis=1, keepdims=True)
                shares = (b[:, :, None] * field["bgra"]).sum(1) / 255
                dist = np.linalg.norm(point, axis=1)
                path.append(
                    np.column_stack(
                        (
                            pix,
                            dist,
                            np.full(len(b), s),
                            point + eye,
                            dx,
                            dy,
                            norm,
                            shares,
                        )
                    )
                )
    all_rows = np.concatenate(path)
    order = all_rows[:, 1].argsort()
    _, first = np.unique(all_rows[order, 0], return_index=True)
    selected = all_rows[order[first]]
    return selected[selected[:, 1] < 38].astype("f")


def sample(meta, cam):
    data = visible(meta, cam)
    _require(np.isfinite(data).all(), "Unresolved terrain projection")
    dist, s = data[:, 1:3].T
    xyz, dx, dy, n, shares = np.split(data[:, 3:], [3, 6, 9, 12], axis=1)
    values = sky_soil.response(xyz, dx, dy, n, shares, s, dist)
    soft = np.isin(s, list(sky_soil.SOFT))
    _require(not np.any(values[~soft, 0]), "Changed hard surface")
    widths = np.linalg.norm(np.stack((dx, dy)), axis=2).max(0)
    result = {"static": len(data), "excluded": int((~soft).sum()), "views": {}}
    for name, mask in (
        ("all", soft),
        ("close", soft & (dist < 8)),
        ("8_to_16", soft & (dist >= 8) & (dist < 16)),
        ("outer", soft & (dist >= 16)),
        ("grazing", soft & (widths >= 0.08)),
    ):
        if not mask.any():
            continue
        result["views"][name] = {
            **sky_soil.describe(values[mask]),
            "width_median_mm": round(float(np.median(widths[mask])) * 1000, 2),
        }
    return result


def cameras():
    meta = sky_soil.registration()
    path = sky_tufts.LAB / "fine/views/eyes.bin"
    _require(
        sha(path) == sky_feather.EYES and sha(sky_soil.SHADER) == sky_soil.PROFILE,
        "Changed soil registration",
    )
    eyes = np.fromfile(path, "<f4").reshape(-1, 17).astype(float)
    report = {
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "eyes": sky_feather.EYES,
        "shader": sky_soil.PROFILE,
        "poses": {},
    }
    for timed, yaw in PROBES:
        i = np.flatnonzero((eyes[:, 0] == timed) & (eyes[:, 1] == yaw))
        _require(len(i) == 1, "Missing soil pose")
        entry = sample(meta, eyes[i[0]])
        print(timed, yaw, entry["static"], entry["views"].get("all"), flush=True)
        report["poses"][f"{timed}/{yaw}"] = entry
    return report


def exposure(im):
    g = im.astype("f") @ sky_tufts_pairs.LUMA
    return (
        np.round(
            [
                g.mean(),
                g.std(),
                (g - gaussian_filter(g, 1.0)).std(),
                (g - gaussian_filter(g, 4.0)).std(),
            ],
            4,
        )
        .astype(float)
        .tolist()
    )


def pairs():
    folder = sky_soil.LAB.parent / "soil1"
    out = sky_tufts_pairs.inspect(folder, (0, 1))
    hashes = "".join(h for row in out["frames"] for h in row["sha256"])
    _require(
        hashlib.sha256(hashes.encode()).hexdigest() == CAPTURE, "Changed capture set"
    )
    _require(
        all(a == b for a, b in (r["costs"] for r in out["frames"])), "Changed draw cost"
    )
    im = []
    for j in (0, 1):
        with Image.open(folder / f"{j}-0.png") as img:
            im.append(np.asarray(img.convert("RGB"), float))
    out["patches"] = {}
    for title, x, y, w, h in (
        ("soil", 0, 330, 113, 82),
        ("verge", 0, 464, 42, 66),
        ("road", 400, 365, 220, 186),
        ("sky", 100, 140, 500, 50),
    ):
        a, b = [i[y : y + h, x : x + w] for i in im]
        if title in {"road", "sky"}:
            _require(np.array_equal(a, b), "Changed ground control")
        out["patches"][title] = [exposure(a), exposure(b)]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", action="store_true")
    captures = parser.parse_args().pairs
    sky_soil.LAB.mkdir(exist_ok=True, parents=True)
    result = pairs() if captures else cameras()
    path = sky_soil.LAB / ("hardware-soil.json" if captures else "views.json")
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n")
    print(sha(path))


if __name__ == "__main__":
    main()
