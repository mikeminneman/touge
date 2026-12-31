"""Optional CPU check of the private terrain depth sweep before individual trees.

Use existing slot 38 hits and the two registered sunlight directions. This
estimates colour only. Final weather, plant occlusion and native display cost
need separate render checks.
"""

import io
import json
import zlib

import numpy as np
import shapely as sh
from PIL import Image
from scipy.ndimage import map_coordinates

from integrations import sky_relief_review as rv
from integrations import sky_season_vista as v
from scripts.ground_survey import require

s = rv.s
sm = s.smooth
RELIEF = v.OUTPUT.parent / "relief"


def sample(page, pt):
    rc = ((pt[:, :2] - v.ORIGIN) / v.STEP - 0.5).T[::-1]
    return map_coordinates(page, rc, output="f4", order=1, mode="constant") / 255.0


def load(meta):
    depth = json.loads(v.pinned(RELIEF / "depth.json", rv.DEPTH))
    _, packet = v.build()
    page = np.frombuffer(zlib.decompress(packet), "u1").reshape(*v.SIZE[::-1])
    parents = {}
    for name, sha in v.PAGES.items():
        doc = json.loads(v.pinned(v.SOURCE / (name + ".json"), sha))
        parents[name] = (v.read_mask(doc), doc)
    entries = []
    for view, digest in depth:
        b = v.pinned(RELIEF / "depth" / (view + ".npz"), digest)
        with np.load(io.BytesIO(b)) as f:
            xyz = f["xyz"]
            w = sample(page, xyz)
            d = f["dist"]
            good = (d > 255.0) & (d < 2600.0) & (w > 0.002) & (xyz[:, 2] < 390.0)
            if good.any():
                row = {
                    k: f[k][good].astype("f8") for k in ["xyz", "dist", "norm", "uv"]
                }
                row.update(
                    {
                        "eye": np.broadcast_to(f["eye"], row["xyz"].shape),
                        "w": w[good].astype("f8"),
                        "name": np.repeat(view, int(good.sum())),
                    }
                )
                entries.append(row)
    fields = {k: np.concatenate([f[k] for f in entries]) for k in entries[0]}
    xy = fields["xyz"][:, :2]
    offset = np.array(meta["origin"][:2])
    require(
        contains(v.history(), xy + offset).all(), "Historical spill in camera replay"
    )
    return fields, parents


def contains(area, xy):
    sh.prepare(area)
    return sh.contains_xy(area, *xy.T)


def forest(rgb, pt, norm, d, sun, page, doc):
    tc = (pt[:, :2] - doc["origin"]) / doc["extent"]
    coverage, top = s.camera.sample(page, tc).T
    top = top / np.maximum(coverage, 0.002)
    coverage *= ((tc > 0) & (tc < 1)).all(axis=1)
    haze = sm(410.0, 1790.0, d)
    q = pt[:, :2] + pt[:, 2:3] * [0.09, -0.17]
    fold = s.noise(q / 33.8) - 0.5
    clump = s.noise(q / 11.6) - 0.5
    shade = (0.048 * fold + 0.055 * clump + 0.131 * (top - 0.44)) * (
        1.0 - 0.41 * haze
    ) + 0.023 * (np.maximum(0.0, norm @ sun) - 0.57)
    level = rgb @ s.LUMA - 0.039 + 0.026 * haze + shade
    tone = s.mix([-0.035, 0.014, -0.027], [-0.042, 0.011, 0.012], haze)
    reach = sm(255.0, 365.0, d) * (1.0 - sm(1910.0, 2600.0, d))
    return np.clip(
        s.mix(rgb, level[:, None] + tone, 0.86 * reach * coverage**0.74), 0, 1
    )


def tint(rgb, pt, d, w):
    # Candidate after stand overlays, before cloud weather.
    y = rgb @ s.LUMA
    q = pt[:, :2] + pt[:, 2:3] * [0.12, -0.13]
    stand = s.noise(q / 46.0) - 0.5
    spray = s.noise(q / 13.8) - 0.5
    high = sm(-76.0, 118.0, pt[:, 2])
    group = sm(0.05, 0.87, 0.43 + 0.83 * stand + 0.36 * spray + 0.24 * high)
    reach = (
        sm(255.0, 420.0, d)
        * (1.0 - sm(1450.0, 2600.0, d))
        * (1.0 - sm(235.0, 390.0, pt[:, 2]))
    )
    shade = (
        sm(0.07, 0.14, y)
        * (1.0 - sm(0.34, 0.53, y))
        * (1.0 - sm(0.035, 0.125, rgb[:, 2] - rgb[:, 1]))
    )
    weight = 0.68 * np.where(w > 0.002, w, 0.0) * reach * shade
    pigment = s.mix([1.04, 1.04, 0.70], [1.62, 0.87, 0.50], group)
    target = pigment * (y / (pigment @ s.LUMA))[:, None]
    return s.mix(rgb, target, weight)


def measure():
    meta = json.loads(v.pinned(v.SOURCE / "index.json", v.PARENT))
    fields, parents = load(meta)
    masks = s.masks(meta)
    record = meta["textures"]["38"]
    tex = v.pinned(v.SOURCE / record["file"], record["file"][:-4])
    with Image.open(io.BytesIO(tex)) as image:
        atlas = np.asarray(image.convert("RGB"))
    a, e = np.deg2rad([110.0, 26.0])
    low = np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)])
    pt, d, n, w = [fields[k] for k in ["xyz", "dist", "norm", "w"]]
    views = sorted(set(fields["name"]))
    for name, sun in [("original", s.SUN), ("low", low)]:
        rgb = np.zeros_like(pt)
        for pose in views:
            active = fields["name"] == pose
            frame = {k: x[active] for k, x in fields.items()}
            frame["eye"] = frame["eye"][0]
            _, rgb[active], _ = rv.evaluate(
                frame, atlas, masks, parents["lab-relief-edge"][0], sun, rv.fine
            )
        for k in ["lab-stand", "lab-second"]:
            rgb = forest(rgb, pt, n, d, sun, *parents[k])
        rgb = np.clip(rgb, 0, 1)
        warm = tint(rgb, pt, d, w)
        amount = 255 * (warm - rgb)
        delta = np.max(abs(amount), axis=1)
        require(
            np.isfinite(delta).all() and abs(amount @ s.LUMA).max() < 1.0e-8,
            "Unexpected brightness shift",
        )
        print(
            name,
            "views",
            len(views),
            "samples",
            len(delta),
            "maximum luma error",
            abs(amount @ s.LUMA).max(),
            "shift of at least four levels",
            np.sum(delta >= 4),
            "p50/90/99",
            np.percentile(delta, [50, 90, 99]).round(2),
        )
        ordered = []
        for station in views:
            selected = (fields["name"] == station) & (delta >= 4)
            if selected.any():
                ordered.append(
                    (
                        int(selected.sum()),
                        str(station),
                        np.rint(rgb[selected].mean(axis=0) * 255).astype(int).tolist(),
                        np.rint(warm[selected].mean(axis=0) * 255).astype(int).tolist(),
                        round(float(d[selected].mean()), 1),
                    )
                )
        ordered.sort(reverse=True)
        print(
            "views with colour change",
            len(ordered),
            "at least 100 pixels",
            sum(n >= 100 for n, *_ in ordered),
            "top",
            ordered[:8],
        )
        require(
            np.array_equal(rgb, tint(rgb, pt, np.full_like(d, 255.0), w))
            and np.array_equal(rgb, tint(rgb, pt, np.full_like(d, 2600.0), w))
            and np.array_equal(rgb, tint(rgb, pt, d, w * 0)),
            "Range or confidence spill",
        )


if __name__ == "__main__":
    measure()
