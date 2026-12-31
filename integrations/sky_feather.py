"""Diagnose the compressed skirt and straw edges on the private V7 overlay.

All positions in local east, north and up metres, all model coordinates
in east, south and up after conversion from centimetres. Keep unsupported
samples, pre-existing discrepancies and signed holds visible in the report.
"""

import json

import numpy as np
from scipy.spatial.transform import Rotation

from integrations import growth_surface, sector_c_sites, sky_tufts
from integrations.sky_tufts import wind
from touge.acr import _require
from touge.project import sha

LAB = sky_tufts.LAB.parent / "feather"
IDS = (26, 28)
EYES = "395218ed9638d6258d74d2273bbd5add1ffdcead1ad92ba6ed54fe6c02532c7e"


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def strength(scale):
    return 1.0 - smooth(0.46, 1.01, scale)


def coverage(opacity, xy, uv, weight):
    x, y = xy.T
    u, v = np.mod(uv * 2.0, 1.0).T
    radius = np.hypot(x, y)
    fleck = 0.047 * np.sin(43 * x - 27 * y) + 0.026 * np.sin(19 * x + 61 * y)
    curl = 0.075 * smooth(0.19, 0.48, np.abs(u - 0.5)) + 0.052 * (1.0 - v)
    fade = weight * smooth(0.176, 0.548, radius + fleck + curl)
    return np.where(fade <= 0.0, opacity, np.minimum(opacity, 0.265 - 0.220 * fade))


def inclination(inst, terrain):
    """Compare rotated model up to the exact local support plane at the root."""
    v = Rotation.from_quat(inst["q"].astype(float)).as_matrix()[:, :, 2] * [1, -1, 1]
    n = np.column_stack((-terrain[:, 1:3], np.ones(len(inst))))
    n /= np.linalg.norm(n, axis=1)[:, None]
    return np.degrees(np.arccos(np.clip((n * v).sum(1), -1.0, 1.0)))


def status(rows, models, query):
    """A separate basal query for every unique anchor across all three LODs."""
    lod = [wind.shape(m)[0] for m in models]
    points, inv = np.unique(np.concatenate(lod), axis=0, return_inverse=True)
    first = inv.ravel()[: len(lod[0])]
    feet = points[:, 2] < 0
    top = first[points[first, 2] > 0]
    _require(
        feet.sum() == 26 and np.allclose(points[feet, 2], -0.058),
        "Unexpected basal shape",
    )
    packed = []
    for start in range(0, len(rows), 4096):
        r = rows[start : start + 4096]
        root = query(r["xyz"][:, :2], True)
        p = wind.oriented(r, points)[1] + r["xyz"][:, None]
        floor = query(p[:, :, :2].reshape(-1, 2)).reshape(p.shape[:2])
        error = p[:, :, 2] - floor
        base = error[:, feet]
        high = error[:, top]
        packed.append(
            np.column_stack(
                (
                    r["xyz"][:, 2] - root[:, 0],
                    inclination(r, root),
                    base.min(1),
                    base.max(1),
                    high.min(1),
                    np.median(high, axis=1),
                    high.max(1),
                    (~np.isfinite(error)).sum(1),
                    root[:, 3],
                )
            )
        )
    return np.concatenate(packed), int(feet.sum()), len(points)


def quantiles(row):
    finite = row[np.isfinite(row)]
    _require(len(finite) > 0, "Unresolved terrain sample")
    return np.percentile(finite, [0, 5, 50, 95, 100]).round(6).tolist()


def summary(m, pinned, x):
    _require(len(x) == len(pinned) == len(m), "Changed root indices")
    active = (~pinned) & (strength(m["size"][:, 2].astype(float)) > 0)
    result = {
        "input": len(m),
        "pinned": int(pinned.sum()),
        "eligible": int(active.sum()),
    }
    for label, q in (("all", x), ("treated", x[active])):
        result[label] = {
            "unknown_base": int((~np.isfinite(q[:, 3])).sum()),
            "unknown_corner": int((q[:, 7] > 0).sum()),
            "any_exposed_base": int((q[:, 3] > 0).sum()),
            "all_bases_above": int((q[:, 2] > 0).sum()),
            "anchor_above": int((q[:, 0] > 0).sum()),
            "normal_above_10deg": int((q[:, 1] > 10).sum()),
            "normal_above_20deg": int((q[:, 1] > 20).sum()),
            "anchor_error_m": quantiles(q[:, 0]),
            "inclination_deg": quantiles(q[:, 1]),
            "highest_base_m": quantiles(q[:, 3]),
            "highest_lod0_m": quantiles(q[:, 6]),
        }
    return result


def project(eyes, rows, up, m, yaw):
    """Recover browser pixel centres at 1002 by 564 from an existing eye."""
    cam = eyes[(eyes[:, 0] == m) & (eyes[:, 1] == yaw)]
    _require(len(cam) == 1, "Missing driver camera")
    cam = cam[0].astype(float)
    v = (rows["xyz"] - (cam[3:6] - [0, 0, up])) @ cam[6:15].reshape(3, 3).T
    depth = v[:, 0]
    z = np.maximum(0.12, depth)
    fx = 501 / cam[2]
    return np.column_stack((501 + fx * v[:, 1] / z, 282 - fx * v[:, 2] / z, depth))


def inspect_vertices(rows, kind, xyz, folders):
    """Test the actual 4800 L screen region and preserve private identities."""
    output = []
    for m, yaw, x0, x1, y0, y1 in (
        (4800, -31, 640, 752, 320, 560),
        (5700, -31, 0, 425, 308, 560),
    ):
        views = folders["eyes"]
        screen = project(views, rows, folders["up"], m, yaw)
        x, y, d = screen.T
        ids = np.flatnonzero(
            (x >= x0) & (x < x1) & (y >= y0) & (y < y1) & (d > 0.12) & (d <= 22)
        )
        for i in ids:
            output.append(
                [
                    m,
                    yaw,
                    kind,
                    int(folders["ix"][i]),
                    *screen[i].round(3).tolist(),
                    *[None if not np.isfinite(v) else float(v) for v in xyz[i]],
                ]
            )
    return output


def main():
    LAB.mkdir(exist_ok=True, parents=True)
    meta, rows, pinned, _, _ = sky_tufts.read()
    kit = json.loads(wind.packet(wind.WEB, meta["mats"]["lod"]))
    eyes = sky_tufts.LAB / "views/eyes.bin"
    cams = np.fromfile(eyes, "<f4").reshape(-1, 17)
    _require(len(cams) == 816 and sha(eyes) == EYES, "Incomplete camera ledger")
    report = {
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "eyes": sha(eyes),
        "models": {},
    }
    local = []
    with growth_surface.open_surface(
        sector_c_sites.display(), LAB / "support"
    ) as query:
        for kind in IDS:
            ix = np.flatnonzero(rows["model"] == kind)
            r = rows[ix]
            models = kit[kind - 26]
            x, count, n = status(r, models, query)
            result = summary(r, pinned[ix], x)
            result.update({"distinct_bases": count, "distinct_lod_points": n})
            report["models"][str(kind)] = result
            np.save(LAB / f"support-{kind}.npy", x)
            local += inspect_vertices(
                r, kind, x, {"eyes": cams, "up": meta["origin"][2], "ix": ix}
            )
            print(kind, result, flush=True)
    report["details"] = [
        "timed",
        "yaw",
        "model",
        "row",
        "screen_x",
        "screen_y",
        "depth_m",
        "anchor_m",
        "tilt_deg",
        "base_min_m",
        "base_max_m",
        "canopy_min_m",
        "canopy_med_m",
        "canopy_max_m",
        "unknown",
        "terrain",
    ]
    report["rows"] = local
    out = LAB / "support.json"
    out.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(sha(out))


if __name__ == "__main__":
    main()
