"""Optional survey-led understory for a forward road window. All dimensions in metres.

We preserve the complete original placement list and use fresh IDs for
additions. Evidence comes from the nearest registered LP metre. The choice of
template, shape, orientation and exact pivot is a deterministic interpretation.
"""

import json
from collections import Counter

import numpy as np
from scipy.spatial.transform import Rotation

from integrations import growth_audit_summit as summit
from integrations import growth_fit as fit
from integrations import sector_c_returns as lidar
from integrations import sector_c_sites as sampling
from touge.acr import _require
from touge.project import sha

HOME = sampling.HOME
MOTION = sampling.motion
ORIGIN = sampling.ORIGIN
BANK = sampling.banks
FIELD = BANK.field
HEDGE = ("touge_hedge_bamboo", "touge_hedge_coppice")
LOW = ("touge_susuki_cover", "touge_mat_leaf", "touge_susuki_cut")
TEMPLATES = HEDGE + LOW
# The individual geometry controls are keyed by the corresponding V9 model.
WEB_IDS = (24, 25, 0, 27, 2)
RETURN_PIN = "6159a78eb67b0d4ff69f67a435569cb0b33888b7dd0d6070613c4688719fdf2d"
VARIANTS = {
    "edge": "7966fef64052fad5afdab13dcabcb6e65e3f20405b36126a4b13e05c24cd2e5c.bin",
    "broad": "25519cce42d1423b95cb3bdc3fe5f73335810e4809ff5b9bdb162699afc3b587.bin",
    "bamboo": "098907dc871c35787ea548196d8c909f3b409c0a5a4dfd35ea1d4727be6281df.bin",
}


def source():
    _require(sha(HOME / "prospects.npz") == lidar.SOURCE, "Changed soil registration")
    stamp = json.loads((HOME / "returns.json").read_bytes())
    _require(
        stamp["prospects"] == lidar.SOURCE
        and sha(HOME / "returns.npz") == stamp["sha256"] == RETURN_PIN,
        "Changed height measurements",
    )
    with np.load(HOME / "prospects.npz") as p, np.load(HOME / "returns.npz") as r:
        _require(len(r["soil"]) == len(p["xy"]), "Different survey sample count")
        return dict(p), dict(r)


def clouds():
    """Every foot and all vertices, including alternate shrub forms."""
    web = MOTION.WEB
    _require(sha(web / "index.json") == MOTION.PROFILE["index"], "Different kit")
    meta = json.loads((web / "index.json").read_bytes())
    _require(
        tuple(meta["models"][i] for i in WEB_IDS) == TEMPLATES, "Incorrect model order"
    )
    kit = json.loads(MOTION.packet(web, meta["lod"])) + [None] * 16
    for family in ("hedges", "mats"):
        kit += json.loads(MOTION.packet(web, meta[family]["lod"]))
    extra = {}
    for name, expected in VARIANTS.items():
        desc = json.loads((web / f"lab-{name}.json").read_bytes())
        extra[name] = desc["lod"]["file"]
        _require(extra[name] == expected, "Changed hedge geometry")
        for j, levels in enumerate(json.loads(MOTION.packet(web, desc["lod"]))):
            kit[24 + j].extend(levels)
    geom = {
        k: np.unique(np.vstack([a["pos"] for a in kit[i]]), axis=0) * 0.01
        for k, i in enumerate(WEB_IDS)
    }
    return geom, extra


def solve(xy, root, matrices, cloud):
    """Padded radial/vertical volume of the complete shape across LODs."""
    n = len(xy)
    radius = np.zeros(n)
    low = radius.copy()
    high = radius.copy()
    for a in range(0, n, 512):
        k = slice(a, a + 512)
        p = cloud @ matrices[k].transpose(0, 2, 1)
        radius[k] = np.linalg.norm(p[:, :, :2], axis=2).max(1) + 0.022
        low[k] = root[k] + p[:, :, 2].min(1) - 0.022
        high[k] = root[k] + p[:, :, 2].max(1) + 0.022
    return radius, low, high


def choose(d, v):
    """Keep the understory patchy and follow the measured vertical layers."""
    xy = d["xy"] + ORIGIN[:2]
    x, y = xy.T
    random = BANK.hills.noise(xy * 11, 23)
    yaw = BANK.hills.noise(xy * 15, 53) * 2 * np.pi
    # Spatially coherent patches in metres. No station or tile phase resets.
    mass = (
        0.49
        + 0.22 * np.sin(0.26 * x - 0.15 * y)
        + 0.19 * np.cos(0.41 * y + 0.13 * x)
        + 0.10 * np.sin(0.78 * x + 0.68 * y)
    )
    measured = (v["soil"] >= 3) & (v["rms"] < 0.15) & (abs(v["bias"]) < 0.10)
    habitat = d["habitat"]
    shade = (v["upper"] >= 3) & (d["obs"][:, 3] >= 4)
    far = d["paved"] >= 16
    sheltered = (mass > 0.38) | d["exposed"] | (d["clear"] & (mass > 0.26))
    observed = v["understory_m"]
    low = v["low_m"]
    high = measured & (observed >= 1.26) & (d["obs"][:, 2] >= 5) & (d["middle"] >= 3)
    high &= (d["grade"] < 0.97) & (d["space"] > 0.65) & (d["paved"] > 3.4)
    high &= sheltered & (d["exposed"] | d["clear"] | (mass > 0.68))
    # Taller thickets require surrounding support and an open pocket.
    high &= d["clear"] | d["exposed"] | (v["understory"] >= 6)
    short = measured & (low > 0.285) & (d["low"] >= 3) & (d["obs"][:, 1] >= 3)
    short &= (mass > 0.22) | d["clear"] | d["exposed"]
    # The lower type can also fit a gap in a sheltered middling stand, but
    # only when the lower band independently has three distinct returns.
    kind = np.where(
        high,
        np.where(habitat == "bamboo", 0, 1),
        np.where(
            shade & ((random < 0.68) | (habitat == "wood")), 3, np.where(far, 2, 4)
        ),
    )
    ceiling = np.where(high, observed, low)
    height = np.minimum(ceiling * (0.69 + 0.17 * random), np.where(high, 1.55, 0.56))
    height = np.where(
        high, np.minimum(height, 0.79 + 0.20 * (d["paved"] - 3.4)), height
    )
    target = np.where(high, 0.42 + 0.29 * height, 0.25 + 0.29 * height)
    width = target * (0.93 + 0.28 * mass)
    # Use all neighbouring low plants, including the optional supplement.
    room = np.minimum.reduce((d["space"], d["hard"] - 0.11, d["soft"] - 0.13))
    width = np.minimum(width, np.where(high, 0.91, 0.80) * room)
    priority = (
        2.4 * d["exposed"]
        + 0.92 * d["clear"]
        + 0.62 * high
        + 0.38 * mass
        + 0.15 * random
    )
    return high | short, kind, width, height, yaw, priority, ceiling


def fit_one(query, d, i, name, cloud, w, h, yaw, ceiling):
    """Place real card feet on their own packed TIN. Keep stems near vertical."""
    xy = d["xy"][i]
    grade = d["terrain"][i, 1:3].copy()
    ground = d["terrain"][i, 0]
    tall = name < 2
    if tall:
        grade *= np.minimum(
            1.0, 0.17 / np.maximum(0.001, np.linalg.norm(grade, axis=1))
        )[:, None]
    orientation = FIELD.gf.tangent(grade, yaw)
    scale = h / cloud[:, 2].max()
    radial = np.linalg.norm(cloud[:, :2], axis=1).max()
    scale_xy = w / radial
    affine = orientation * np.c_[scale_xy, scale_xy, scale][:, None, :]
    shallow, deep = fit.contact(query, xy, ground, affine, cloud[cloud[:, 2] < 0])
    sink = np.maximum(0.004, 0.014 - shallow)
    pivot = ground - sink
    r, lo, hi = solve(xy, pivot, affine, cloud)
    ok = np.isfinite(shallow + deep + hi + lo + r)
    ok &= (
        (sink < 0.060)
        & (deep + sink < (0.32 if tall else 0.15))
        & (shallow + sink >= 0.010)
    )
    ok &= (w >= (0.47 if tall else 0.22)) & (scale >= (0.43 if tall else 0.15))
    ok &= (r <= d["space"][i]) & (r < 1.55) & (hi - ground <= ceiling)
    # Avoid a steep bank lifting tilted foliage beyond its own observed top.
    ok &= (hi - ground >= 0.11) & (pivot > ground - 0.061)
    rows = np.zeros(len(i), dtype=fit.ROW)
    rows["site"] = i
    rows["type"] = name
    rows["width"] = scale_xy
    rows["scale"] = scale
    rows["role"] = "thicket" if tall else "understory"
    rows["pivot"] = pivot
    rows["quat"] = Rotation.from_matrix(orientation).as_quat()
    rows["radius"] = r
    rows["low"] = lo
    rows["high"] = hi
    rows["embed_min"] = shallow + sink
    rows["embed_max"] = deep + sink
    return rows[ok]


def understory(d, v, occupied):
    """Try a smaller, separately observed form where a full clump could not fit.

    Neither a high return nor proximity to a mature tree is evidence of a
    lower layer by itself. Only the near and mid banks get this second pass.
    """
    xy = d["xy"] + ORIGIN[:2]
    seed = BANK.hills.noise(xy * 8, 541)
    low = v["low_m"]
    selected = (v["soil"] >= 3) & (v["rms"] < 0.15) & (abs(v["bias"]) < 0.10)
    selected &= (low > 0.235) & (d["low"] >= 3) & (d["obs"][:, 1] >= 3)
    selected &= (d["paved"] < 16) & (d["space"] > 0.325)
    selected[occupied] = False
    shade = (v["upper"] >= 3) | (d["habitat"] == "wood")
    kind = np.where((d["grade"] > 0.52) | (shade & (seed > 0.20)), 3, 2)
    yaw = BANK.hills.noise(xy * 17, 909) * 2 * np.pi
    h = np.minimum(0.18 + 0.085 * seed, low * 0.69)
    w = np.minimum(0.228 + 0.072 * seed, d["space"] * 0.78)
    priority = 1.2 * d["exposed"] + 0.8 * d["clear"] + 0.4 * seed
    return selected, kind, w, h, yaw, priority, low


def qualify(d, models, selection):
    selected, kind, w, h, yaw, priority, ceiling = selection
    with sampling.growth_surface.open_surface(
        meshes=sampling.display(), directory=HOME / "visual"
    ) as query:
        pieces = []
        for name, cloud in models.items():
            ids = np.flatnonzero(selected & (kind == name))
            for block in range(0, len(ids), 1024):
                i = ids[block : block + 1024]
                rows = fit_one(query, d, i, name, cloud, w[i], h[i], yaw[i], ceiling[i])
                pieces.append(rows)
    checks = {
        "observed": int(selected.sum()),
        "height_median": float(np.median(h[selected])),
    }
    rows = np.concatenate(pieces)
    checks["contact"] = len(rows)
    ids = rows["site"]
    clear = sampling.growth_limits.load().query(d["xy"][ids])
    ok = FIELD.qualified(clear, d, rows, ids)
    ok &= (clear.hard_m > rows["radius"] + 0.1) & (clear.soft_m > rows["radius"] + 0.12)
    ok &= clear.pavement_m > rows["radius"] + 1.12
    rows = rows[ok]
    checks["civil"] = len(rows)
    return rows, priority, checks


def sight(d, rows, checks):
    # Use both original screens, then independently replay every larger
    # diameter guard at absolute survey elevation. No occlusion exception.
    state = np.zeros(len(d["xy"]), np.uint8)
    rows = FIELD.protect(d, rows, state)
    checks["summit_held"] = int((state == FIELD.REASONS.index("summit")).sum())
    checks["lake_held"] = int((state == FIELD.REASONS.index("lake")).sum())
    path = sampling.src.SOURCE / "sight.bin"
    _require(sha(path) == summit.SIGHT_PIN, "Sightline registration changed")
    direct = np.fromfile(path, "<f8").reshape(-1, 2, 3)
    xy = d["xy"][rows["site"]]
    lo, hi = rows["low"] + ORIGIN[2], rows["high"] + ORIGIN[2]
    i, _, _, _ = summit.contacts(direct[:69960], xy, lo, hi, rows["radius"])
    ok = np.ones(len(rows), bool)
    ok[i] = False
    checks["extra_summit_held"] = int((~ok).sum())
    box = np.c_[xy, lo, hi, rows["radius"]]
    rays, _ = MOTION.endpoints(MOTION.LAB / "probe", MOTION.PROFILE, False)
    contacts = MOTION.broad_phase(rays, box)
    ok[contacts[:, 1]] = False
    checks["road_lines_tested"] = len(rays)
    checks["road_envelope_holds"] = len(np.unique(contacts[:, 1]))
    checks["pre_spacing"] = int(ok.sum())
    return rows[ok]


def pack(rows, d):
    result = []
    for row in rows:
        key = row["type"]
        values = fit.pack_row(row, d["xy"][row["site"]], ORIGIN[2])
        values[0] = "sector-c-" + values[0].removeprefix("growth-")
        values[1] = TEMPLATES[key]
        values[14] = "shrub" if key < 2 else "grass"
        result.append(values)
    return result


def separate(xy, radius, priority):
    """Test both a minimum pivot gap and the sum of the local envelopes."""
    return BANK.select(xy, np.maximum(radius, 0.278), priority, spacing=0.60)


def build(out, short=True):
    d, v = source()
    models, extras = clouds()
    rows, priority, checks = qualify(d, models, choose(d, v))
    rows = sight(d, rows, checks)
    ids = rows["site"]
    use = separate(d["xy"][ids], rows["radius"], priority[ids])
    rows = rows[use]
    if short:
        first = len(rows)
        lower, scores, extra = qualify(d, models, understory(d, v, rows["site"]))
        lower = sight(d, lower, extra)
        rows = np.concatenate([rows, lower])
        ids = rows["site"]
        scores[ids[:first]] = 8 + priority[ids[:first]]
        keep = separate(d["xy"][ids], rows["radius"], scores[ids])
        _require(keep[:first].all(), "Understory changed accepted first pass")
        rows = rows[keep]
        extra["added"] = len(rows) - first
        checks["lower"] = extra
    rows = rows[np.argsort(rows["site"])]
    ids = rows["site"]
    records = pack(rows, d)
    checks["accepted"] = len(records)
    checks["templates"] = dict(Counter(p[1] for p in records))
    out.mkdir(parents=True, exist_ok=True)
    file = out / "plants.jsonl"
    with file.open("w", encoding="utf8", newline="\n") as f:
        for rec in records:
            f.write(json.dumps(rec, separators=(",", ":"), allow_nan=False) + "\n")
    np.savez_compressed(out / "fit.npz", rows=rows)
    stamp = {
        "prospects": lidar.SOURCE,
        "returns": sha(HOME / "returns.npz"),
        "plant_sha256": sha(file),
        "fit_sha256": sha(out / "fit.npz"),
        "alternate_kits": extras,
        "checks": checks,
    }
    (out / "receipt.json").write_text(
        json.dumps(stamp, indent=2) + "\n", encoding="utf8"
    )
    print(checks, stamp["plant_sha256"], flush=True)


if __name__ == "__main__":
    build(HOME / "revision")
