"""Driver crops, overlap and fixed-angle LOD comparisons for the ridge."""

import json
import subprocess

import numpy as np
from PIL import Image, ImageDraw

from integrations import sky_bamboo_proof as proof
from integrations import sky_bamboo_ridge as ridge
from integrations import sky_bamboo_ridge_road as road
from integrations import sky_bamboo_sector_proof as camera
from integrations.growth_sites import require

kit = ridge.kit
OUT = ridge.HOME / "proof"
RECT = {
    4200: (522, 87, 982, 301),
    4800: (295, 145, 755, 359),
    5200: (522, 145, 982, 359),
    5700: (441, 150, 901, 364),
    6200: (304, 156, 764, 370),
    6400: (410, 161, 870, 375),
}


def pair(a, b):
    union = (a | b).sum()
    require(union > 0, "Empty profile")
    return {
        "overlap": float((a & b).sum() / union),
        "lost": int((a & ~b).sum()),
        "gained": int((b & ~a).sum()),
        "delta": int(b.sum() - a.sum()),
    }


def metrics(pic, texture):
    stats = proof.measure(pic, texture)
    mask = np.isfinite(pic.z)
    # Crown width as a fraction of lower mass. Independently measure the
    # top height distribution across the occupied internal width in metres.
    z = np.flatnonzero(mask.any(0))
    tips = 2 - np.argmax(mask[:, z], axis=0) / 128
    stats["tip_spread_m"] = float(np.percentile(tips, 90) - np.percentile(tips, 10))
    stats["crown_to_stem"] = stats["crown_opaque_m"] / stats["stem_opaque_m"]
    return stats


def average(values):
    return {k: round(float(np.mean([v[k] for v in values])), 5) for k in values[0]}


def profiles(edge, option, texture):
    sheet = Image.new("RGB", (1120, 1312), proof.PAPER)
    draw = ImageDraw.Draw(sheet)
    proof.label(draw, 16, 13, "Ridge     /     Fixed contacts at three distances", 26)
    proof.label(
        draw,
        16,
        51,
        "Original alpha and colour   ·   two metres square   ·   unlit   ·   24 azimuths in the numerical comparison",
        16,
    )
    table = {}
    for model, name in enumerate(kit.PLANTS):
        table[name] = {}
        for k, (label, group) in enumerate((("Edge", edge), ("Ridge", option))):
            slot = 16 + 554 * model + 268 * k
            proof.label(draw, slot, 88, name + "     /     " + label, 18)
            stats = [[], [], []]
            transition = [[], []]
            for angle in range(0, 360, 15):
                masks = []
                for j, model_mesh in enumerate(group[name]):
                    pic = proof.profile(model_mesh, texture, angle)
                    masks.append(np.isfinite(pic.z))
                    stats[j].append(metrics(pic, texture))
                    if angle == 0 or (angle == 90 and j == 0):
                        y = 138 + (j + int(j > 0 or angle > 0)) * 292
                        sheet.paste(pic.image(texture), (slot, y))
                        proof.label(
                            draw, slot, y - 20, f"LOD {j}     /     {angle}°", 14
                        )
                for j in (0, 1):
                    transition[j].append(pair(masks[j], masks[j + 1]))
            table[name][label] = {
                "lod": [average(s) for s in stats],
                "transition": [average(s) for s in transition],
            }
    sheet.save(OUT / "profiles.png")
    return table


def frame(m):
    meta = json.loads(kit.checked(kit.V9 / "index.json", kit.V9_SHA))
    drive = ridge.guard.packet(meta["drive"])
    params = {
        "m": m,
        "yaw": 31,
        "pitch": -7,
        "height": 1.4,
        "lateral": -1.45,
        "fov": 94,
    }
    eye, _, _ = camera.raster.trace.rays(meta, (m, 31, -7), np.zeros((1, 2)))
    blocks, parts = [], []
    for item in meta["terrain"]:
        a, b = np.reshape(item["box"], (2, 3))
        if np.linalg.norm(eye - np.clip(eye, a, b)) <= 145:
            blocks.append(ridge.guard.packet(item))
            parts.extend(row[:3] for row in item["parts"])
    head = {
        "width": 982,
        "height": 552,
        "mirror": None,
        "camera": params,
        "parts": parts,
        "driveSize": len(drive),
    }
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", camera.raster.RASTER],
        input=b"".join([json.dumps(head).encode(), b"\n", drive, *blocks]),
    )
    axis = np.frombuffer(raw, "<f8", count=14)
    require(np.allclose(axis[:3], eye, atol=1e-6, rtol=0), "Unexpected camera origin")
    depth = np.frombuffer(raw, "<f4", offset=112).reshape(552, 982, 7)[:, :, 0]
    return axis, depth


def band(mask):
    """Evaluate the same four upright groups at 4800 m right in both modes."""
    sub = mask[243 - 145 : 267 - 145, 380 - 295 : 537 - 295]
    active = np.flatnonzero(sub.any(0))
    require(len(active) > 1, "Missing 4800 clumps")
    gaps = np.diff(active) - 1
    return {
        "lower_pixels": int(sub.sum()),
        "empty_columns": int(157 - len(active)),
        "interior_gaps_px": gaps[gaps > 0].tolist(),
        "longest_interior_gap_px": int(gaps.max()),
    }


def exposure(m, rows, held, swapped, models, texture):
    a, b, c, d = RECT[m]
    axis, depth = frame(m)
    # Reuse the original angular thresholds at each root and the same
    # terrain raster. Retain both row flags after the frustum filter.
    table = {p["xyz"].tobytes(): i for i, p in enumerate(rows)}
    require(len(table) == len(rows), "Duplicate root")
    active, lods = camera.selection(rows, axis, RECT[m])
    ids = np.array([table[p["xyz"].tobytes()] for p in active], int)
    matrices = ridge.guard.transforms(active)
    terrain = depth[b:d, a:c]
    result = {
        "lod_counts": np.bincount(lods, minlength=3).tolist(),
        "held": int(held[ids].sum()),
        "ridge": int(swapped[ids].sum()),
    }
    images, masks = [], []
    for mode in ("Edge", "Ridge"):
        pic = proof.Mask(c - a, d - b)
        coverage = np.zeros_like(pic.z, dtype=int)
        for i, r, lod, mat in zip(ids, active, lods, matrices, strict=True):
            g = 0 if held[i] else 2 if mode == "Ridge" and swapped[i] else 1
            v, uv, faces = models[g][kit.PLANTS[int(r["model"]) - 24]][lod]
            pos = camera.project(v @ mat.T + r["xyz"], axis) - [a, b, 0]
            require((pos[:, 2] > 0).all(), "Near clipping needed")
            # Draw each plant independently, recording true overlap after
            # terrain occlusion. Then depth resolve the combined exposure.
            local = proof.Mask(c - a, d - b)
            local.draw(pos, uv, faces, v[:, 2], texture, True)
            opaque = (local.z > 0) & (
                (terrain <= 0) | (np.maximum(local.z, 0) * terrain >= 1)
            )
            coverage += opaque
            show = opaque & (local.z > pic.z)
            pic.z[show] = local.z[show]
            pic.surf[show] = local.surf[show]
            pic.fragments += local.fragments
        mask = coverage > 0
        result[mode] = {
            "pixels": int(mask.sum()),
            "overlap_px": int((coverage >= 2).sum()),
            "fragments": pic.fragments,
        }
        if m == 4800:
            result[mode].update(band(mask))
        images.append(pic.image(texture))
        masks.append(mask)
    result["paired"] = pair(*masks)
    return result, images


def vehicles(edge, option, texture):
    roots, names, held, _, _, pick = road.registration()
    use = np.array([k[2] == "proposal" for k in names])
    board = Image.new("RGB", (978, 1642), proof.PAPER)
    draw = ImageDraw.Draw(board)
    proof.label(
        draw, 19, 14, "Ridge    /    Right shoulder    /    Unchanged roots", 25
    )
    proof.label(
        draw,
        19,
        51,
        "Hedge masks through 56 m   ·   terrain depth only   ·   94° horizontal   ·   unlit, static crops at 1×",
        16,
    )
    sets = [
        {name: kit.baseline(kit.source(), name) for name in kit.PLANTS},
        edge,
        option,
    ]
    meshes = [
        {k: [kit.arrays(l) for l in levels] for k, levels in group.items()}
        for group in sets
    ]
    data = {}
    for i, m in enumerate(RECT):
        result, pics = exposure(m, roots[use], held[use], pick[use], meshes, texture)
        data[m] = result
        for j, label in enumerate(("Edge", "Ridge")):
            x, y = 18 + 481 * j, 115 + 254 * i
            proof.label(
                draw,
                x,
                y - 24,
                f"{m:,} m    /    {label}    /    {result[label]['pixels']:,} opaque pixels",
                16,
            )
            board.paste(pics[j], (x, y))
        print(m, result, flush=True)
    board.save(OUT / "driver.png")
    return data


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    edge, option = ridge.read_edge(), ridge.variant()
    texture = proof.atlas(kit.source()["color.dds"])
    result = {
        "kit": road.KIT,
        "selector": road.SEL,
        "views": vehicles(edge, option, texture),
        "profiles": profiles(edge, option, texture),
    }
    (OUT / "comparison.json").write_bytes(ridge.encode(result))


if __name__ == "__main__":
    run()
