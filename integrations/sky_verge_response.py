"""Estimate the first V9 verge shader response before plant occlusion and lighting.

CPU diagnostic of the shader in sky-verge.mjs 255feca39762 and the existing
art-pass-shaders.mjs value noise. This does not predict GPU pixel equality.
"""

import json

import numpy as np

from integrations import sky_verge as vg
from integrations import sky_verge_camera as cam
from integrations import sky_verge_check as check
from integrations import sky_verge_survey as src
from touge.acr import _require


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _corner(p):
    q = p.astype(np.int32).view(np.uint32)
    a = q[:, 0] * np.uint32(1664525) ^ q[:, 1] * np.uint32(22695477)
    a = (a ^ (a >> 16)) * np.uint32(2246822519)
    a = (a ^ (a >> 13)) * np.uint32(3266489917)
    return ((a ^ (a >> 16)) >> 8) / 16777216


def noise(p):
    i = np.floor(p)
    x, y = smooth(0, 1, p - i).T
    return (1 - y) * ((1 - x) * _corner(i) + x * _corner(i + [1, 0])) + y * (
        (1 - x) * _corner(i + [0, 1]) + x * _corner(i + 1)
    )


def widths(xyz, eye, frame, slope, width, pixels):
    """Use neighbouring rays within the same pixel quad on this triangle's plane."""
    depth = (xyz - eye) @ frame[2]
    direction = (xyz - eye) / depth[:, None]
    normal = np.c_[-slope, np.ones(len(slope))]
    dot = np.einsum("ij,ij->i", direction, normal)
    y, x = divmod(pixels, width)
    scale = 2 * np.tan(np.deg2rad(40.5)) / width
    lengths = []
    for axis, k, sign in [(frame[0], x, 1), (frame[1], y, -1)]:
        step = direction + axis * scale * sign * (1 - 2 * (k % 2))[:, None]
        denom = np.einsum("ij,ij->i", step, normal)
        ratio = np.divide(
            dot, denom, out=np.full(len(dot), np.inf), where=abs(denom) > 1e-10
        )
        deriv = depth[:, None] * (step[:, :2] * ratio[:, None] - direction[:, :2])
        lengths.append(np.linalg.norm(deriv, axis=1))
    return np.maximum(*lengths)


def response(p, axis, tips, footprint, power):
    medium = 1 - smooth(0.058, 0.18, footprint)
    fine = 1 - smooth(0.012, 0.044, footprint)
    broken = noise(p * 0.87) - 0.5
    grains = noise(p * 5.3) - 0.5
    grit = noise(p * 27.0) - 0.5
    st = p @ axis.T
    m = noise(st * [2.4, 6.8])
    straws = noise(st * [8.0, 39.0] + np.c_[grains, broken * 2])
    highlights = smooth(0.59, 0.83, straws) * fine * (0.28 + 0.72 * m)
    delta = power * np.where(
        tips,
        0.22 * broken + 0.37 * medium * (m - 0.5) + 0.35 * fine * (straws - 0.53),
        0.24 * broken + 0.31 * medium * grains + 0.47 * fine * grit,
    )
    return {
        "median_width_m": np.median(footprint),
        "medium": int((medium > 0).sum()),
        "fine": int((fine > 0).sum()),
        "tip_highlights": int((tips & (highlights > 0) & (power > 0)).sum()),
        "median_abs_factor": np.median(abs(delta)),
        "above_1pct": int((abs(delta) > 0.01).sum()),
        "above_2pct": int((abs(delta) > 0.02).sum()),
    }


def sample(idx, name, tile, d, width=1002, height=564):
    _require(
        width > 0 and height > 0 and width % 2 == height % 2 == 0,
        "Expected whole pixel quads",
    )
    view = cam.capture(idx, name, width, height)
    ids, _ = cam.gather(view, d)
    code = np.zeros(len(ids), "u1")
    code[ids >= 0] = tile[d["valid"]][ids[ids >= 0]]
    dist = np.linalg.norm(view["world"] - view["eye"], axis=1)
    live = (code > 0) & (dist < 36)
    _require(live.any(), "No projected verge")
    xyz = view["world"][live]
    p = xyz[:, :2]
    power = (code[live] % 128) / 127 * (1 - smooth(21.0, 36.0, dist[live]))
    tips = code[live] > 128
    bounds = np.r_[p.min(0) - 1, p.max(0) + 1]
    slope = src.surface(idx, p, bounds)[:, :2]
    _require(np.isfinite(slope).all(), "Unresolved camera plane")
    _, frame = cam.camera(idx, name)
    pixel = widths(xyz, view["eye"], frame, slope, width, np.flatnonzero(live))
    row, col = np.where(live.reshape(height, width))
    stats = dict(
        width=width,
        height=height,
        mask=int((code > 0).sum()),
        within_36m=len(power),
        tips=int(tips.sum()),
        min_range_m=dist[live].min(),
        bbox_inclusive_top_left=[
            int(col.min()),
            int(row.min()),
            int(col.max()),
            int(row.max()),
        ],
        median_power=np.median(power),
        sum_power=power.sum(),
        **response(p, d["axis"], tips, pixel, power),
    )
    return stats


def main():
    info = json.loads(src.gv.checked(vg.HOME / "verge.json", check.PIN))
    tiles = check.unpack(info, (vg.HOME / info["file"]).read_bytes())
    idx = src.registered()[0]
    result = {
        name: sample(idx, name, tile, vg.checked(name)) for name, tile in tiles.items()
    }
    with (vg.HOME / "projection.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(result)


if __name__ == "__main__":
    main()
