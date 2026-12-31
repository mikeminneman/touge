"""Check every joint of the close-up fine grass against its signed envelope.

The previous Fine model is still drawn at distance. The additional sections
must collapse to those exact triangles at the handoff and remain within the
placement, motion and road constraints throughout the continuous approach.
"""

import json
import subprocess

import numpy as np

from integrations import growth_surface, sector_c_sites, sky_tufts
from integrations.sky_tufts import wind
from touge.acr import _require
from touge.project import sha

LAB = sky_tufts.LAB.parent / "roll"
LOADER = """
import fs from "node:fs";
import {rollMesh,rollGLSL} from "./site/sky-roll.mjs";
const data=JSON.parse(fs.readFileSync(0,"utf8"));
const kit=Object.fromEntries(Object.entries(data).map(([key,fine])=>{
 const mesh=rollMesh(fine,Number(key));
 return [key,{...mesh,roll:[...mesh.roll]}];
}));
process.stdout.write(JSON.stringify({kit,rollGLSL}));
"""


def rolled(data):
    obj = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", LOADER],
            input=json.dumps(data).encode(),
            check=True,
            capture_output=True,
        ).stdout
    )
    _require(
        "offset*(1.-smoothstep(6.,10.,d))" in obj["rollGLSL"]
        and set(map(int, obj["kit"])) == set(sky_tufts.ELIGIBLE),
        "Changed roll position",
    )
    return obj["kit"]


def normal(m):
    return np.cross(m[:, 1] - m[:, 0], m[:, 2] - m[:, 0])


def continuity(rest, full):
    """Oriented area is quadratic in the morph weight.

    Check its Bernstein coefficients against the final face normal.
    A collapsed intermediate pair may start with zero area. Positive
    middle and final components forbid a fold anywhere in (0,1].
    """
    a, c = normal(rest), normal(full)
    b = 2 * normal(0.5 * (rest + full)) - 0.5 * (a + c)
    dots = [np.sum(v * c, axis=1) for v in (a, b, c)]
    _require(
        np.all(dots[0] >= 0) and np.all(dots[1] > 1e-16) and np.all(dots[2] > 1e-16),
        "Inverted or collapsed rolling joint",
    )
    _require(
        np.all((dots[0] > 0) | (np.linalg.norm(a, axis=1) == 0)),
        "Unmatched start normal",
    )
    return dots[0] > 0


def paired(mesh, fine):
    """Verify every position, UV and blade weight in order at the handoff."""
    a = np.array(mesh["vertices"], "<f4").reshape(-1, 6)
    b = np.array(fine["vertices"], "<f4").reshape(-1, 6)
    roll = np.array(mesh["roll"], "<f4").reshape(-1, 3)
    _require(
        roll.shape == a[:, :3].shape and np.isfinite(roll).all(), "Invalid offsets"
    )
    q = a.copy()
    q[:, :3] += roll
    full, faces = sky_tufts.fan({**mesh, "vertices": q})
    _, control = sky_tufts.fan(fine)
    rest = a[:, :3].astype(float)
    feet = rest[:, 2] < 0
    _require(
        np.all(roll[feet] == 0) and np.array_equal(full[:, 2] < 0, feet),
        "Displaced anchor",
    )
    live = continuity(rest[faces], full[faces])
    _require(np.array_equal(a[faces[live]], b[control]), "Handoff differs from Fine")
    return rest, full, faces


def roll_lines(model, rows, pinned, rest, full, faces, rays, hits, up):
    """Check one convex support spanning both poses and all wind phases."""
    line, index = hits.T
    p = rows[index]
    d = np.linalg.norm(p["xyz"] + [0, 0, up] - rays[line, 0], axis=1)
    near = hits[(p["model"] == model) & ~pinned[index] & (d <= 10.02)]
    points = np.vstack((rest, full))
    spans = np.column_stack((faces, faces + len(rest)))
    for start in range(0, len(near), 24):
        line, index = near[start : start + 24].T
        inst = rows[index]
        eye, end = rays[line].transpose(1, 0, 2)
        _, world, s = wind.oriented(inst, points)
        sweep = sky_tufts.LIMIT * s[:, :3].min(1)[:, None] * (points[:, 2] >= 0)
        contact = wind.possible(
            world + (inst["xyz"] + [0, 0, up] - eye)[:, None], spans, end - eye, sweep
        )
        _require(not contact.any(), "Possible rolling blade road obstruction")
    return len(near)


def turns(steps):
    unit = steps / np.linalg.norm(steps, axis=-1, keepdims=True)
    dot = np.sum(unit[..., :-1, :] * unit[..., 1:, :], axis=-1)
    return np.degrees(np.arccos(np.clip(dot.min(-1), -1, 1)))


def curves(model, fine, rest, full):
    """Extract longitudinal centre-lines for every main blade."""
    stride = 17 if model == 27 else 5
    source = np.array(fine["vertices"], "<f4").reshape(-1, stride, 6)[:, :, :3]
    start = 0
    for blade in source:
        _require(
            np.array_equal(rest[start : start + 2], blade[:2]), "Changed basal chord"
        )
        tip = start + 2
        while tip < len(rest) and np.array_equal(rest[tip], blade[2]):
            tip += 2
        _require(
            tip in (start + 6, start + 8) and np.array_equal(rest[tip], blade[4]),
            "Missing tip",
        )
        centre = full[start:tip].reshape(-1, 2, 3).mean(1)
        yield (
            np.array([centre[0], blade[2:4].mean(0), full[tip]]),
            np.vstack((centre, full[tip])),
        )
        start = tip + stride - 4
    _require(start == len(full), "Unmatched stem")


def angles(model, fine, rest, full, scales):
    """Peak turn at each joint in model and populated 3-D space.

    A rotation and a reflection preserve angles. Only the three scale
    components need to enter the exhaustive instance sweep.
    """
    pairs = list(curves(model, fine, rest, full))
    controls = np.stack([p for p, _ in pairs])
    result = {"stems": len(pairs), "count": len(scales) * len(pairs)}
    for name, sets in (
        ("fine", [controls]),
        (
            "rolled",
            [
                np.stack([v for _, v in pairs if len(v) == n])
                for n in (4, 5)
                if any(len(v) == n for _, v in pairs)
            ],
        ),
    ):
        bins = np.zeros(1801, dtype=np.int64)
        for group in sets:
            steps = np.diff(group, axis=1)
            for k in range(0, len(scales), 2048):
                x = turns(steps[None] * scales[k : k + 2048, None, None, :])
                _require(np.isfinite(x).all(), "Singular blade centreline")
                bins += np.bincount(
                    np.floor(x * 10).astype(int).ravel(), minlength=len(bins)
                )
        _require(int(bins.sum()) == result["count"], "Incomplete blade sweep")
        result[name] = {
            "p50_p95_max_deg": (
                np.searchsorted(bins.cumsum(), bins.sum() * np.array([0.5, 0.95, 1.0]))
                / 10
            ).tolist(),
            "at_least_60": int(bins[600:].sum()),
            "at_least_90": int(bins[900:].sum()),
        }
    return result


def proof():
    LAB.mkdir(exist_ok=True, parents=True)
    meta, rows, pinned, kit, data = sky_tufts.read(fine=True)
    add = rolled(data["kit"])
    up = meta["origin"][2]
    name, raw_sha, bound_sha = wind.PROFILE["layers"]["proposal"]
    root = wind.src.ROOT / name
    _require(
        sha(root / "declared.bin") == raw_sha and sha(root / "bounds.bin") == bound_sha,
        "Changed proposal registration",
    )
    bounds = wind.register(
        rows,
        np.fromfile(root / "declared.bin", "<f8").reshape(-1, 5),
        np.fromfile(root / "bounds.bin", "<f8").reshape(-1, 5),
        up,
    )
    rays, total = wind.endpoints(wind.LAB / "probe", wind.PROFILE, False)
    ix = np.flatnonzero(np.isin(rows["model"], sky_tufts.ELIGIBLE))
    hits = wind.broad_phase(rays, bounds[ix])
    hits[:, 1] = ix[hits[:, 1]]
    result = {
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "index": wind.PROFILE["index"],
        "line_count": total,
        "open_lines": len(rays),
        "extra_holds": len(data["extra"]),
        "models": {},
    }
    with growth_surface.open_surface(
        sector_c_sites.display(), LAB / "sampler"
    ) as query:
        for m, original in kit.items():
            fine = data["kit"][str(m)]
            rest, full, faces = paired(add[str(m)], fine)
            vertices, prior = sky_tufts.fan(fine)
            original_pts = wind.shape(original)[0]
            margin, feet = sky_tufts.validate(original_pts, full, faces)
            initial, bases = sky_tufts.validate(original_pts, vertices, prior)
            _require(np.array_equal(feet, bases), "Changed registered roots")
            chosen = rows["model"] == m
            active = chosen & ~pinned
            r = rows[active]
            depth = sky_tufts.contact(r, feet, query)
            wind.check_sizes(r, bounds[active], {m: [original] * 3}, up)
            count = sky_tufts.test_lines(
                m, rows, pinned, vertices, prior, rays, hits, up
            )
            close = roll_lines(m, rows, pinned, rest, full, faces, rays, hits, up)
            out = {
                "eligible": len(r),
                "held": int((chosen & pinned).sum()),
                "far": len(prior),
                "near": len(faces),
                "feet": len(feet) * len(r),
                "min_depth_m": depth,
                "wind_clearance_m": min(margin, initial) - sky_tufts.LIMIT,
                "open_ray_candidates": count,
                "close_candidates": close,
            }
            result["models"][str(m)] = out
            print(m, out, flush=True)
    for m in kit:
        fine = data["kit"][str(m)]
        rest, full, _ = paired(add[str(m)], fine)
        scales = rows["size"][(rows["model"] == m) & ~pinned, :3].astype(float)
        out = angles(m, fine, rest, full, scales)
        result["models"][str(m)]["angles"] = out
        print(m, out, flush=True)
    path = LAB / "proof.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n")
    print(sha(path))


if __name__ == "__main__":
    proof()
