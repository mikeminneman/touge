"""CPU proofs of the V9 hedge option. No editor, driver, wind or GPU calls.

Use common original colour at a fixed alpha cutoff, before scene lighting.
Exact V9 geometry can be compared separately with both art toggles.
"""

import json
from io import BytesIO
from math import cos, radians, sin, tan
from urllib.parse import parse_qs

import numpy as np
from PIL import Image, ImageDraw

from integrations import sky_bamboo as art
from integrations import sky_bamboo_guard as guard

LEAF = (
    art.WORK
    / "growth-botany/795eccccb186579eacd6f6c961bb1336d151481fc7d0cdcf47588f8b8699f9e4.dds"
)
BG = (91, 102, 110)
PAPER = (26, 32, 35)


def atlas(raw):
    return np.array(Image.open(BytesIO(raw)).convert("RGBA"))


class Mask:
    """Two-sided, pixel-centre coverage test. Flat background reveals holes."""

    def __init__(self, w, h):
        self.z = np.full((h, w), -np.inf)
        self.rgb = np.full((h, w, 3), BG, dtype=np.uint8)
        self.surf = np.full((h, w, 2), -1, dtype=np.int16)
        self.fragments = 0

    def draw(self, pos, uv, faces, heights, texture, perspective=False):
        h, w = self.z.shape
        vertices = pos[faces]
        low = np.maximum(0, np.floor(vertices[:, :, :2].min(1)).astype(int))
        high = np.minimum([w, h], np.ceil(vertices[:, :, :2].max(1)).astype(int))
        for i in np.flatnonzero((low < high).all(1)):
            a, b, c = vertices[i]
            ux, uy = (b - a)[:2]
            vx, vy = (c - a)[:2]
            det = ux * vy - vx * uy
            if abs(det) < 1e-7:
                continue
            x0, y0 = low[i]
            x1, y1 = high[i]
            xs = np.arange(x0, x1) + 0.5 - a[0]
            ys = np.arange(y0, y1)[:, None] + 0.5 - a[1]
            s = (xs * vy - ys * vx) / det
            t = (ys * ux - xs * uy) / det
            coverage = (s >= 0) & (t >= 0) & (s + t <= 1)
            self.fragments += int(coverage.sum())
            z = a[2] + s * (b[2] - a[2]) + t * (c[2] - a[2])
            y, x = np.nonzero(coverage & (z > self.z[y0:y1, x0:x1]))
            if not len(x):
                continue
            weights = np.column_stack((1 - s[y, x] - t[y, x], s[y, x], t[y, x]))
            depth = z[y, x]
            if perspective:
                weights *= vertices[i, :, 2] / depth[:, None]
            uv_px = np.clip((weights @ uv[faces[i]] * 1024).astype(int), 0, 1023)
            # This is a root-plane crop. No claim about actual terrain pixels.
            keep = (texture[uv_px[:, 1], uv_px[:, 0], 3] > 25) & (
                weights @ heights[faces[i]] >= 0
            )
            x = x[keep] + x0
            y = y[keep] + y0
            self.z[y, x] = depth[keep]
            self.surf[y, x] = uv_px[keep]

    def image(self, texture):
        take = self.z > -np.inf
        x, y = self.surf[take].T
        self.rgb[take] = texture[y, x, :3]
        return Image.fromarray(self.rgb)


def profile(mesh, texture, angle, scale=128):
    """Orthographic model profile with no below-soil pixels."""
    xyz, uv, idx = art.arrays(mesh)
    x, y, z = xyz.T
    c, s = cos(radians(angle)), sin(radians(angle))
    pic = Mask(2 * scale, 2 * scale)
    pic.draw(
        np.c_[(1 + x * c + y * s) * scale, (2 - z) * scale, y * c - x * s],
        uv,
        idx,
        z,
        texture,
    )
    return pic


def measure(pic, texture, scale=128):
    hit = pic.z > -np.inf
    image = np.array(pic.image(texture)).astype(float)
    luma = image @ [0.2126, 0.7152, 0.0722]
    rows = (len(hit) - np.arange(len(hit)) - 0.5) / scale
    answer = {"fragments": pic.fragments, "covered": int(hit.sum())}
    for label, lo, hi in [
        ("foot", 0.03, 0.33),
        ("stem", 0.33, 0.77),
        ("crown", 1.1, 1.62),
    ]:
        band = (rows >= lo) & (rows < hi)
        masks = hit[band]
        width = np.where(
            masks.any(1), masks.shape[1] - masks.argmax(1) - masks[:, ::-1].argmax(1), 0
        )
        answer[label + "_width_m"] = width.mean() / scale
        answer[label + "_opaque_m"] = masks.sum(1).mean() / scale
        answer[label + "_dark_m"] = (masks & (luma[band] < 65)).sum(1).mean() / scale
    return answer


def label(draw, x, y, text, size=18, color=(231, 234, 219)):
    draw.text((x, y), text, fill=color, font_size=size)


def profiles(groups, texture, folder=art.LAB):
    results = {}
    board = Image.new("RGB", (1136, 1300), PAPER)
    draw = ImageDraw.Draw(board)
    label(draw, 20, 16, "ASHINOKO     /     Slope-side hedge profiles", 26)
    label(
        draw,
        20,
        58,
        "V9 colour and alpha held fixed    /    2 metres across    /    2 metres tall    /    No scene light or wind",
        16,
    )
    for i, plant in enumerate(art.PLANTS):
        results[plant] = []
        left = 20 + i * 560
        for j, shape in enumerate(("V9", "Cut face")):
            label(draw, left + 272 * j, 98, plant + "    /    " + shape)
        for k, (lod, angle) in enumerate([(0, 0), (0, 75), (1, 0), (2, 0)]):
            y = 154 + k * 286
            label(draw, left, y - 23, f"LOD {lod}   /   {angle} degrees", 14)
            for j, kit in enumerate(groups):
                board.paste(
                    profile(kit[plant][lod], texture, angle, 256)
                    .image(texture)
                    .resize((256, 256), Image.Resampling.LANCZOS),
                    (left + 272 * j, y),
                )
        for lod in range(3):
            item = []
            for kit in groups:
                samples = [
                    measure(profile(kit[plant][lod], texture, angle), texture)
                    for angle in range(0, 360, 15)
                ]
                item.append(
                    {
                        name: round(float(np.mean([v[name] for v in samples])), 4)
                        for name in samples[0]
                    }
                )
            results[plant].append(item)
    board.save(folder / "profiles.png")
    return results


def kits(*, edge=False):
    files = art.source()
    control = {plant: art.baseline(files, plant) for plant in art.PLANTS}
    alt = {plant: art.models(plant, control[plant], edge=edge) for plant in art.PLANTS}
    return [control, alt], atlas(files["color.dds"])


def camera(path, url):
    """Reproduce stage-model.camera from the stored V9 URL and six-column drive."""
    q = {
        k: float(v[0])
        for k, v in parse_qs(url[1:]).items()
        if k in ("m", "yaw", "pitch", "side", "height", "fov")
    }
    guide = np.interp(q["m"], path[:, 4], path[:, 0])

    def position(g):
        return np.array([np.interp(g, path[:, 0], path[:, j]) for j in [1, 2, 3]])

    x, y, z = position(guide + 5) - position(guide - 2)
    direction = np.arctan2(y, x)
    c, s = cos(direction), sin(direction)
    eye = position(guide) + np.array([s * q["side"], -c * q["side"], q["height"]])
    angle = direction - radians(q["yaw"])
    c, s = cos(angle), sin(angle)
    tilt = np.arctan2(z, np.hypot(x, y)) + radians(q["pitch"])
    t, u = sin(tilt), cos(tilt)
    basis = np.array([[s, -c, 0], [-t * c, -t * s, u], [u * c, u * s, t]])
    return eye, basis, tan(radians(q["fov"]) * 0.5)


def perspective(path, url, roots, refs, held, groups, texture):
    """Compare only near hedges, at recorded pose and image dimensions."""
    w, h = 982, 554
    eye, basis, tx = camera(path, url)
    ty = tx * h / w
    centers = (roots["xyz"] - eye) @ basis.T
    x, y, z = centers.T
    d = np.linalg.norm(centers, axis=1)
    r = np.hypot(roots["height"].astype(float), roots["radius"].astype(float))
    study = "habitat=thickets" in url
    selection = (
        (d <= 16)
        & (z + r > 0.12)
        & (abs(x) <= tx * z + r * np.hypot(1, tx))
        & (abs(y) <= ty * z + r * np.hypot(1, ty))
    )
    pick = [
        i for i in np.argsort(d) if selection[i] and (study or refs[i][2] == "proposal")
    ]
    transforms = guard.transforms(roots[pick])
    pics = [Mask(w, h) for _ in groups]
    changed = 0
    for i, frame in zip(pick, transforms, strict=True):
        size = 1.47 * float(roots["scale"][i].max()) / (tx * max(0.12, d[i]))
        lod = 0 if size >= 0.105 else 1 if size >= 0.043 else 2
        name = art.PLANTS[int(roots["model"][i]) - 24]
        use = refs[i][:2] not in held
        changed += int(use)
        for j, pic in enumerate(pics):
            pos, uv, ids = art.arrays(groups[j if use else 0][name][lod])
            a, b, c = ((pos @ frame.T) @ basis.T + centers[i]).T
            if c.min() <= 0.12:
                raise ValueError("Too close to near plane")
            screen = np.c_[
                w * 0.5 * (1 + a / c / tx), h * 0.5 * (1 - b / c / ty), 1 / c
            ]
            pic.draw(screen, uv, ids, pos[:, 2], texture, perspective=True)
    results = {
        "pose": url,
        "eye_enu_m": eye.tolist(),
        "basis": basis.tolist(),
        "eligible": len(pick),
        "alternate": changed,
        "v9_holds": len(pick) - changed,
        "triangle_samples": [p.fragments for p in pics],
        "opaque_pixels": [int(np.isfinite(p.z).sum()) for p in pics],
    }
    return pics, results


def drive_views(groups, texture, folder=art.LAB):
    import hashlib

    meta = json.loads(art.checked(art.V9 / "index.json", art.V9_SHA))
    caps = json.loads(
        art.checked(
            art.V9 / "captures.json",
            "f20d4fab91b3c479963993c8b2f2022b3813090b76b06aaa7a5b178373b2997d",
        )
    )
    path = np.frombuffer(guard.packet(meta["drive"]), "<f8").reshape(-1, 6)
    roots, refs = guard.read()
    holds = (folder / "holds.json").read_bytes()
    record = json.loads(holds)
    if record["kit_sha256"] != art.sha((folder / "kit" / "hashes.json").read_bytes()):
        raise ValueError("Rebuild the envelope checks first")
    retained = {(file, row) for file, rows in record["packets"].items() for row in rows}
    colors = atlas(art.checked(LEAF, LEAF.stem))
    result = {
        "v9": meta["id"],
        "kit": record["kit_sha256"],
        "holds": hashlib.sha256(holds).hexdigest(),
    }
    shots = [
        ("after", 17, "Minami verge   /   11,222 m   /   -39 degrees"),
        (
            "habitat",
            12,
            "Minami bank   /   11,250 m   /   -39 degrees   /   Thickets enabled",
        ),
        ("after", 1, "Nagao   /   105 m   /   -22 degrees"),
    ]
    sheet = Image.new("RGB", (1560, 1060), PAPER)
    draw = ImageDraw.Draw(sheet)
    label(draw, 20, 12, "V9     /     Cab view of near hedge shapes", 24)
    label(
        draw,
        20,
        48,
        "Root centres within 16 m    /    Vegetation only    /    Unlit, original alpha    /    Flat cut at root height",
        16,
    )
    for j, head in enumerate(["Original", "Cut face", "Cut face with seasonal colour"]):
        label(draw, 20 + 514 * j, 86, head)
    for k, (mode, n, title) in enumerate(shots):
        url = next(c for c in caps if c["i"] == n)[mode]["url"]
        pics, result[mode + str(n)] = perspective(
            path, url, roots, refs, retained, groups, texture
        )
        y = 143 + 315 * k
        label(draw, 20, y - 23, title, 15)
        frames = [pics[0].image(texture), pics[1].image(texture), pics[1].image(colors)]
        for j, im in enumerate(frames):
            sheet.paste(
                im.resize((496, 280), Image.Resampling.LANCZOS), (20 + j * 514, y)
            )
    sheet.save(folder / "vehicle.png")
    (folder / "vehicle.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge", action="store_true")
    args = parser.parse_args()
    folder = art.EDGE if args.edge else art.LAB
    generated = kits(edge=args.edge)
    (folder / "profile.json").write_text(
        json.dumps(profiles(*generated, folder), indent=2) + "\n", encoding="utf8"
    )
    drive_views(*generated, folder)
