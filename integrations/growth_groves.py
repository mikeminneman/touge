"""Optional additive woodland, inside the first 30 m on Skyline Detailed.

Read pinned survey grids, the lead's local candidate lattice and civil limits.
Fit only to approved display surfaces. Emit two mutually exclusive JSONL plans
and a review ledger. No stage, engine, original plant or road is written.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter, uniform_filter
from scipy.spatial import cKDTree

from integrations import art_control as control
from integrations import art_vista, brush, growth_surface, sward_field
from integrations import grass_field as gf
from integrations import growth_sites as sites
from integrations import growth_species as species
from integrations.plant_envelopes import envelopes
from scripts import art_hills
from touge.project import sha

HOME = Path(".work/skyline/growth-groves")
PROBE = Path(".work/skyline/foliage-native/probe/bounds.json")
PREVIEW = gf.PREVIEW / "index.json"
PILOT = sward_field.OUTPUT / "field.json"
DETAILED = Path(".work/skyline/detail-native/detailed/summary.json")
PLAN = Path(".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/plant-plan.json")
TOP = art_vista.HOME / "heights/index.json"
PINS = {
    sites.SITES: "f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244",
    gf.FOLDER / "mesh.npz": sites.MESH,
    gf.FOLDER
    / "road.npz": "a9ea7158b9b7f76da808636f5d50a32c561fb68e5a55e68c2c9d8a6efee00593",
    sites.CACHE: sites.EVIDENCE,
    gf.ZONES: sites.brush_survey.MOE,
    PROBE: "b23c1170f853891a4e336615020d33b2a5eb927fbd97a80205c79aabfbbe2c26",
    PREVIEW: "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    PILOT: "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5",
    DETAILED: "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58",
    PLAN: "744e0bbc81513200878f27bc672e7d3db9a5ffc4a6fd83f9b8c57e944b4eaa82",
    TOP: "357aaadc1085b8287e6b003a9a8e11f1bc18085c2b6a5797fb20660e93c2faa6",
    art_vista.HOME / "sheets.json": art_vista.SHEETS,
    Path(
        "routes/skyline.overrides.json"
    ): "083593723e82a5eaf8ebf916b8c00b023b1bf2534b72030aef4b252ee6a601d4",
    Path(
        "routes/skylines.lanes.toml"
    ): "daa2480f8e016537ef8fcfed18202e34b802a362f5e06e4637792eb1b8dfc905",
    Path(
        "data/processed/hakone/osm.geojson"
    ): "f3bdf96ba6806c98c352b6ee7c68d32ebb6075c61634c5c546dd5347d718f620",
}
# Registered through lanes and service areas, including both toll approaches.
# Source windows from verge_corridor._register_routes and _registration_windows.
WINDOWS = (
    (0, 45, "north"),
    (213, 213, "entry"),
    (503.5, 920, "north toll"),
    (4880, 5100, "Kojiri"),
    (6689.5, 6715, "access"),
    (7105.5, 7227, "view"),
    (12800, 13120, "south toll"),
    (13970, 14006.4, "exit"),
)
SEED = 84013
LEAN, RICH = 3000, 8400
STATUS = (
    "lean",
    "rich_only",
    "habitat",
    "support",
    "slope",
    "distance",
    "canopy",
    "form",
    "reserve",
    "existing",
    "civil_clear",
    "contact",
    "summit",
    "lake",
    "competition",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def subset(data, ids):
    return {key: value[ids] for key, value in data.items()}


def measure(tiles, lower, pad=4):
    """Read the neighbouring sheets at their real locations, including corners."""
    nx, ny = art_hills.GRID
    z = np.zeros((nx + 2 * pad, ny + 2 * pad), np.float32)
    for i in (-nx, 0, nx):
        for j in (-ny, 0, ny):
            other = tiles.get((lower[0] + i, lower[1] + j))
            if other is None:
                continue
            x, y = max(-pad, i), max(-pad, j)
            r, t = min(nx + pad, i + nx), min(ny + pad, j + ny)
            z[x + pad : r + pad, y + pad : t + pad] = other[
                x - i : r - i, y - j : t - j
            ]
    high = (z >= 4).astype("f4")

    def mean(a, w):
        return uniform_filter(a, size=w, mode="constant")

    density = mean(high, 7)
    pooled = mean(z, 5) / np.maximum(mean(high, 5), 0.03)
    peak = maximum_filter(z, size=5, mode="constant")
    return np.stack([z, density, pooled, peak], axis=-1)[pad : pad + nx, pad : pad + ny]


def crowns(absolute):
    """Class-1 returns are a canopy proxy only after civil and survey screening."""
    registry = read(art_vista.HOME / "sheets.json")
    top = read(TOP)
    require(len(top) == 71 and set(top) == set(registry), "Height grid changed")
    tiles = {}
    for code, pin in sorted(top.items()):
        src = TOP.parent / (code + ".npz")
        require(sha(src) == pin, "Unregistered height file")
        with np.load(src) as f:
            t = f["tops"]
            require(
                f["cache"].item() == registry[code]["cache"]
                and t.shape == art_hills.GRID
                and np.isfinite(t).all()
                and ((t == 0) | ((t >= 4) & (t < 45))).all(),
                "Invalid heights",
            )
            tiles[tuple(art_hills.origin(code))] = t.astype("f4")
    out = np.zeros((len(absolute), 4), "f4")
    owner = np.floor(absolute / art_hills.GRID).astype(int) * art_hills.GRID
    for lower in tiles:
        take = np.flatnonzero((owner[:, 0] == lower[0]) & (owner[:, 1] == lower[1]))
        if len(take):
            i, j = np.floor(absolute[take] - lower).astype(int).T
            out[take] = measure(tiles, lower)[i, j]
    return out.T


def supported(g, obs, terrain, delta, distance):
    # Direct support is mandatory, even when a neighbouring cell has a crown.
    # No woodland in mapped lawns, urban fabric or natural grassland.
    wood = g == "wood"
    scrub = g == "scrub"
    bamboo = g == "bamboo"
    n = np.where(wood, 4, np.where(scrub, 6, 7))
    grade = np.hypot(*terrain[:, 1:3].T)
    return np.select(
        [
            ~(wood | scrub | bamboo),
            ~((distance > 9) & (distance < 30)),
            ~(np.isin(terrain[:, 3], (1, 2, 3)) & (grade < 0.88)),
            ~(
                (obs[:, 0] >= 6)
                & (obs[:, 3] >= n)
                & (obs[:, 2] >= 3)
                & (abs(delta) <= 0.28)
            ),
        ],
        [STATUS.index(k) for k in ("habitat", "distance", "slope", "support")],
        default=0,
    ).astype("u1")


def roll(xy, stream):
    x, y = np.rint(xy.T * 1e5).astype(np.int64)
    return species._random(x, y, SEED, stream)


def orbital(asset):
    require(
        asset["instanced"] and asset["path"].startswith("/Game/Foliage/Trees/"),
        "Expected existing instanced tree",
    )
    o, e = (np.asarray(asset[k]) for k in ("origin_m", "extent_m"))
    corners = np.abs(o) + e
    require((e > 0).all() and o[1] - e[1] < 0 and o[1] + e[1] > 0, "Invalid pivot")
    return np.array(
        [
            np.hypot(*corners[[0, 2]]),
            o[1] - e[1],
            o[1] + e[1],
            max(lod["triangles"] for lod in asset["lods"]),
        ]
    )


def forms(data, probe):
    """Choose a taller or subordinate silhouette in each supported patch."""
    xy = data["xy"]
    x, y = xy.T
    a, b, c = (roll(xy, i) for i in (1, 2, 3))
    core = species._clumps((0.8 * x + 0.6 * y) / 14, (0.8 * y - 0.6 * x) / 10, SEED, 5)
    lobe = species._clumps((0.6 * x - 0.8 * y) / 6, (0.8 * x + 0.6 * y) / 5, SEED, 6)
    habitat = data["habitat"]
    wood = habitat == "wood"
    bamboo = habitat == "bamboo"
    h = np.minimum(data["top"], 1.16 * data["mean"])
    near_peak = (data["peak"] - data["top"]) < 1.15
    short = (b < (0.29 + 0.30 * (1 - core) + 0.16 * bamboo)) & ~near_peak
    goal = h * (0.79 + 0.12 * a + 0.07 * core) * np.where(short, 0.62 + 0.19 * c, 1)
    goal = np.minimum(goal, np.where(wood, 16.5, np.where(bamboo, 7.0, 12.6)))
    pine = data["conifer"] & wood
    mix = 0.58 * c + 0.42 * lobe
    # Stock shapes are proxies for growth habit. Do not claim the species
    # encoded in an asset name was observed at the root.
    names = np.select(
        [
            goal < 4.95,
            pine & (goal >= 10.5) & (mix < 0.55),
            pine & (goal >= 7.5),
            (goal > 7.8) & (mix > 0.76),
            (goal > 6.35) & (mix < 0.28),
            goal > 10.9,
            (goal > 6.55) & (mix < 0.40) & ~bamboo,
            goal > 8.7,
        ],
        [
            "silverbirch04",
            "blackpine06",
            "blackpine03",
            "silverbirch14",
            "blackmaple02",
            "silverbirch12",
            "blackmaple03",
            "silverbirch12",
        ],
        default="silverbirch11",
    )
    keys, inv = np.unique(np.char.add("acrmg_decor_", names), return_inverse=True)
    r, lo, hi, cost = np.vstack([orbital(probe[k]) for k in keys])[inv].T
    scale = np.floor(np.minimum(goal / hi, 1.32) * 1e6) / 1e6
    radius = np.ceil((scale * r + 0.065) * 1e6) / 1e6
    # Target the measured outer structure, keep smaller companions along edges.
    score = (
        0.24 * core
        + 0.23 * lobe
        + 0.16 * data["density"]
        + 0.09 * near_peak
        + 0.28 * roll(xy, 7)
    )
    role = np.where(goal < 4.95, "thicket", np.where(short, "sapling", "canopy"))
    data.update(
        key=keys[inv],
        scale=scale,
        radius=radius,
        below=lo * scale - 0.035,
        above=np.ceil((hi * scale + 0.035) * 1e6) / 1e6,
        cost=cost.astype(int),
        role=role,
        yaw=roll(xy, 4) * 2 * np.pi,
        score=score,
        core=core,
        lobe=lobe,
    )
    return (
        (scale >= 0.48)
        & (goal >= 2.45)
        & (scale * hi + 0.035 < data["top"])
        & ((core + 0.72 * lobe + 0.41 * data["density"]) > 0.69)
    )


def inputs(stats):
    for file, pin in PINS.items():
        require(sha(file) == pin, f"Unregistered grove input {file}")
    scene = read(PREVIEW)
    require(
        tuple(scene["origin"]) == control.ORIGIN
        and scene["frame"] == control.FRAME
        and scene["hashes"]["mesh.npz"] == sites.MESH,
        "Wrong route frame",
    )
    with np.load(gf.FOLDER / "mesh.npz") as path:
        eyes = path["centerline"] + np.array([0, 0, 1.32])
    targets = np.asarray(read(PLAN)["plan"]["targets"]) - control.ORIGIN
    require(
        eyes.shape == (69960, 3) and targets.shape == (1, 3), "Missing summit control"
    )
    with np.load(sites.SITES) as raw:
        state = supported(
            raw["habitat"], raw["obs"], raw["terrain"], raw["residual"], raw["distance"]
        )
        good = state == 0
        data = {k: raw[k][good] for k in raw.files}
        data["site"] = np.flatnonzero(good)
    stats.update(total=len(good), direct=len(data["xy"]))
    data["distance"] = cKDTree(eyes[:, :2]).query(data["xy"])[0]
    absolute = data["xy"] + control.ORIGIN[:2]
    top, density, mean, peak = crowns(absolute)
    eligible = (
        (top >= 4)
        & (density >= np.where(data["habitat"] == "wood", 0.39, 0.61))
        & (top <= mean * 1.38 + 1.0)
        & (data["distance"] < 30)
    )
    data.update(top=top, density=density, mean=mean, peak=peak)
    state[data["site"][~eligible]] = STATUS.index("canopy")
    data = subset(data, eligible)
    stats["supported"] = len(data["xy"])
    # Separate plantation conifers from broadleaf groups inside mapped woods.
    names = sites.brush_survey.labels(read(gf.ZONES), absolute[eligible])
    require(
        np.array_equal(species.habitat_groups(names), data["habitat"]), "Habitat drift"
    )
    data["conifer"] = np.isin(names, ["スギ・ヒノキ・サワラ植林", "モミ植林"])
    form = forms(data, read(PROBE))
    stats["form"] = int(form.sum())
    guards = brush.guard(
        data["guide"], data["timed"], data["radius"], data["left"], WINDOWS
    )
    state[data["site"][~form]] = STATUS.index("form")
    state[data["site"][form & ~guards]] = STATUS.index("reserve")
    data = subset(data, form & guards)
    stats["guarded"] = len(data["xy"])
    return data, scene, eyes, targets[0], state


def separate(xy, new_r, centres, old_r):
    """All neighbours contribute, including a large stem behind a closer one."""
    new = cKDTree(xy)
    old = cKDTree(centres)
    near = new.sparse_distance_matrix(
        old, float(np.max(new_r) + np.max(old_r)), output_type="ndarray"
    )
    i, j = near["i"], near["j"]
    clear = np.ones(len(xy), bool)
    clear[i[near["v"] <= new_r[i] + old_r[j]]] = False
    return clear


def existing(data, scene):
    """Permit interlocking crowns, never a trunk in an existing crown centre."""
    xy = data["xy"]
    trees, cover = (envelopes(scene, k) for k in ("trees", "cover"))
    require(len(trees) == 3433 and len(cover) == 1417, "Unexpected parent roots")
    pilot = np.array([sward_field.row(i) for i in read(PILOT)["instances"]])
    require(len(pilot) == 21782, "Unexpected parent sward")
    # Upright cylinder also covers the maximum possible tilt of the fan.
    fan = np.hypot(pilot[:, 7:9].max(1) * 1.41, pilot[:, 9] * 2.29) + 0.025
    clear = separate(
        xy,
        np.full(len(xy), 0.34),
        np.vstack([cover[:, :2], pilot[:, :2]]),
        np.r_[cover[:, 3], fan],
    )
    clear &= separate(
        xy,
        np.maximum(1.15, 0.37 * data["radius"]),
        trees[:, :2],
        np.maximum(1.05, 0.60 * trees[:, 3]),
    )
    data["existing"] = cKDTree(trees[:, :2]).query(xy)[0]
    return clear


def civil(data, limits):
    r = data["radius"]
    h = data["above"]
    q = limits.query(data["xy"])
    data.update(edge=q.pavement_m - r, hard=q.hard_m - r, soft=q.soft_m - r)
    return q.allowed(r, h) & (data["edge"] >= 5.01)


def contact(query, xy, terrain, scale):
    """Check the pivot and a 12-point trunk collar against the exact TIN.

    The stock mesh supplies bounds, not the true per-vertex trunk foot.
    Keep the root upright. Sink enough to avoid an exposed downslope foot.
    """
    theta = np.arange(12) * np.pi / 6
    ring = np.c_[np.cos(theta), np.sin(theta)]
    width = np.clip(0.24 * scale, 0.145, 0.30)
    probes = np.vstack([np.zeros((1, 2)), ring])
    sample = xy[:, None] + width[:, None, None] * probes
    ground = query(sample.reshape(-1, 2), full=True).reshape(len(xy), len(probes), 4)
    floor = terrain[:, 0]
    valid = np.isfinite(ground).all((1, 2)) & np.isin(ground[:, :, 3], [1, 2, 3]).all(1)
    valid &= (np.abs(ground[:, 0] - terrain) < 1e-6).all(1)
    valid &= (np.hypot(ground[:, :, 1], ground[:, :, 2]) < 1.0).all(1)
    sink = np.maximum(0.087, floor - ground[:, :, 0].min(1) + 0.03)
    pivot = floor - sink
    depth = ground[:, :, 0] - pivot[:, None]
    bottom = depth.min(1)
    top = depth.max(1)
    valid &= (sink <= 0.27) & (bottom >= 0.025) & (top <= 0.515)
    return valid, pivot, bottom, top


def fit(data):
    n = len(data["xy"])
    valid = np.empty(n, bool)
    values = np.empty((3, n))
    with growth_surface.open_surface(directory=HOME / "sampler") as query:
        for first in range(0, n, 6000):
            sl = slice(first, first + 6000)
            result = contact(
                query, data["xy"][sl], data["terrain"][sl], data["scale"][sl]
            )
            valid[sl] = result[0]
            values[:, sl] = result[1:]
    data.update(pivot=values[0], shallow=values[1], deep=values[2])
    return valid


def summit(data, eyes, target):
    xy = data["xy"]
    keep = np.empty(len(xy), bool)
    for start in range(0, len(xy), 900):
        s = slice(start, start + 900)
        keep[s] = brush.summit_clear(
            eyes,
            target,
            xy[s],
            data["pivot"][s] + data["below"][s],
            data["pivot"][s] + data["above"][s],
            data["radius"][s],
        )
    return keep


def lake(data):
    return gf.lake(
        data["xy"],
        data["radius"],
        data["pivot"] + data["below"],
        data["pivot"] + data["above"],
        {"frame": control.FRAME, "archive": 43, "preview": PINS[PREVIEW]},
    )


def prepare():
    from integrations import growth_limits

    stats = {"civil": growth_limits.MANIFEST}
    data, scene, eyes, target, state = inputs(stats)
    print("support", stats, flush=True)
    for key, selector in [
        ("existing", lambda d: existing(d, scene)),
        ("civil_clear", lambda d: civil(d, growth_limits.load())),
        ("contact", fit),
        ("summit", lambda d: summit(d, eyes, target)),
        ("lake", lake),
    ]:
        keep = selector(data)
        state[data["site"][~keep]] = STATUS.index(key)
        data = subset(data, keep)
        stats[key] = len(data["xy"])
        print(key, stats[key], flush=True)
    return data, stats, state


def spacing(data):
    # The model box corners contain considerable empty air. Permit overlap at
    # the tips. Both trunk radii count, even when a nearby root is much larger.
    return np.maximum(1.06, 0.33 * data["radius"] + 0.19 + 0.24 * (1 - data["core"]))


def choose(data, cap=RICH):
    """Compete across section joins. Smaller companions gather near peaks.

    A common order for both populations retains every lean stem, with exactly
    the same transform. Local priorities favour connected woodland and openings
    in the previous tree line. The two options differ only in the cutoff.
    """
    xy = data["xy"]
    rank = data["score"] + 0.12 * np.clip((data["existing"] - 3) / 7, 0, 1)
    rank += 0.071 * (data["role"] == "sapling") + 0.016 * (data["role"] == "thicket")
    # Avoid spending the entire budget at the back of the woods.
    rank += 0.045 * np.clip((23 - data["distance"]) / 12, 0, 1)
    rad = spacing(data)
    order = np.lexsort((xy[:, 0], xy[:, 1], -rank))
    tree = cKDTree(xy)
    keep = []
    skip = np.zeros(len(xy), bool)
    reach = float(rad.max())
    for i in order:
        if skip[i]:
            continue
        keep.append(i)
        if len(keep) == cap:
            break
        near = np.asarray(tree.query_ball_point(xy[i], rad[i] + reach))
        near = near[~skip[near]]
        sep = np.linalg.norm(xy[near] - xy[i], axis=1)
        skip[near[sep <= rad[i] + rad[near]]] = True
    return np.array(keep, dtype=int)


def pack(data, i):
    x, y = data["xy"][i]
    a = data["yaw"][i] / 2
    s = float(data["scale"][i])
    # Parent Stage IR axes are east, up, south. Negate the Unreal ESU yaw.
    return [
        f"grove-{round(x * 1e5)}_{round(y * 1e5)}",
        str(data["key"][i]),
        float(x),
        float(data["pivot"][i] + control.ORIGIN[2]),
        float(-y),
        0.0,
        float(-np.sin(a)),
        0.0,
        float(np.cos(a)),
        s,
        s,
        s,
        float(data["radius"][i]),
        float(data["above"][i]),
        "tree",
        str(data["role"][i]),
    ]


def peak_window(guide, cost):
    order = np.argsort(guide, kind="stable")
    g = guide[order]
    end = np.searchsorted(g, g + 100)
    n = end - np.arange(len(g))
    cumul = np.r_[0, np.cumsum(cost[order])]
    tris = cumul[end] - cumul[:-1]
    k = int(np.argmax(tris))
    return {
        "max_count": int(n.max()),
        "max_triangles": int(tris[k]),
        "start_m": float(g[k]),
    }


def stats_for(data):
    n = len(data["xy"])
    d = cKDTree(data["xy"]).query(data["xy"], k=2)[0][:, 1]
    return {
        "count": n,
        "templates": dict(Counter(data["key"].tolist())),
        "roles": dict(Counter(data["role"].tolist())),
        "habitat": dict(Counter(data["habitat"].tolist())),
        "max_lod_triangles": int(data["cost"].sum()),
        "rolling_100m": peak_window(data["guide"], data["cost"]),
        "min_pavement_margin_m": float(data["edge"].min()),
        "min_hard_margin_m": float(data["hard"].min()),
        "min_soft_margin_m": float(data["soft"].min()),
        "max_distance_m": float(data["distance"].max()),
        "min_collar_depth_m": float(data["shallow"].min()),
        "max_collar_depth_m": float(data["deep"].max()),
        "min_old_tree_distance_m": float(data["existing"].min()),
        "height_deciles_m": np.percentile(data["above"], [10, 50, 90]).tolist(),
        "nearest_deciles_m": np.percentile(d, [10, 50, 90]).tolist(),
        "closer_than_5m": int((d < 5).sum()),
    }


def check_rows(rows, d, assets):
    """Audit the serialized axes, support evidence and complete orbital boxes."""
    require(
        len(rows) == len(d["xy"]) == len({i[0] for i in rows}) > 0,
        "Duplicate or missing roots",
    )
    require(
        all(
            len(i) == 16 and i[0].startswith("grove-") and i[14] == "tree" for i in rows
        ),
        "Unexpected growth schema",
    )
    keys = np.array([i[1] for i in rows])
    require(
        np.array_equal(keys, d["key"])
        and np.array_equal([i[15] for i in rows], d["role"]),
        "Template or role changed",
    )
    m = np.array([i[2:14] for i in rows])
    require(np.isfinite(m).all(), "Non-finite grove transform")
    x, z, south, qx, qy, qz, qw, sx, sz, sy, r, h = m.T
    xy = np.c_[x, -south]
    close = lambda a, b: np.allclose(a, b, rtol=0, atol=1e-8)
    require(
        close(xy, d["xy"]) and close(z - control.ORIGIN[2], d["pivot"]),
        "Stage registration shifted",
    )
    require(
        close(qy, -np.sin(d["yaw"] / 2))
        and close(qw, np.cos(d["yaw"] / 2))
        and close(qy * qy + qw * qw, 1)
        and close(qx, 0)
        and close(qz, 0),
        "Invalid tree yaw",
    )
    require(
        close(sx, sy) and close(sx, sz) and close(sx, d["scale"]) and (sx > 0).all(),
        "Nonuniform or reflected tree",
    )
    names, inv = np.unique(keys, return_inverse=True)
    radius, below, above, _ = np.vstack([orbital(assets[k]) for k in names])[inv].T
    require(
        close(r, d["radius"])
        and close(h, d["above"])
        and (r >= radius * sx + 0.06499).all()
        and (h >= above * sz + 0.03499).all()
        and (d["below"] <= below * sz - 0.03499).all(),
        "Clipped orbital bound",
    )
    require(
        (d["top"] >= h).all()
        and (d["distance"] < 30).all()
        and (d["edge"] >= 5).all()
        and (d["shallow"] >= 0.025).all(),
        "Unsupported height, pavement incursion or floating root",
    )
    rad = spacing(d)
    pairs = cKDTree(xy).query_pairs(rad.max() * 2, output_type="ndarray")
    i, j = pairs.T
    require(
        (np.linalg.norm(xy[i] - xy[j], axis=1) > rad[i] + rad[j]).all(),
        "Overlapping trunks",
    )


def profile(state, chosen, n):
    """Describe sampled gaps. No conversion of root or box counts to visible area."""
    with np.load(sites.SITES) as src:
        supported = np.isin(
            state,
            [
                STATUS.index(k)
                for k in (
                    "lean",
                    "rich_only",
                    "form",
                    "reserve",
                    "existing",
                    "civil_clear",
                    "contact",
                    "summit",
                    "lake",
                    "competition",
                )
            ],
        )
        xy = src["xy"][supported]
        guide = src["guide"][supported]
        left = src["left"][supported]
    baseline = envelopes(read(PREVIEW), "trees")
    prior = ~separate(xy, np.zeros(len(xy)), baseline[:, :2], baseline[:, 3])
    # An approximate leafy footprint, distinct from the conservative orbit
    # used in civil and view checks. Do not claim full occupancy inside a box.
    radius = np.minimum(0.70 * chosen["radius"], 0.30 * chosen["above"])
    lean = ~separate(xy, np.zeros(len(xy)), chosen["xy"][:n], radius[:n])
    rich = ~separate(xy, np.zeros(len(xy)), chosen["xy"], radius)
    samples = np.c_[np.ones(len(xy), bool), prior, prior | lean, prior | rich]

    def counts(mask):
        return samples[mask].sum(0).tolist()

    return {
        "columns": [
            "supported_samples",
            "baseline_proxy",
            "with_lean_proxy",
            "with_rich_proxy",
        ],
        "route": samples.sum(0).tolist(),
        "shakushi_left_8510_8570": counts(left & (guide >= 8510) & (guide < 8570)),
        "banks_right_11945_12005": counts(~left & (guide >= 11945) & (guide < 12005)),
        "per_100m": np.array(
            [
                np.bincount((guide[k] / 100).astype(int), minlength=141)
                for k in samples.T
            ]
        ).T.tolist(),
    }


def publish(data, stats, state, output):
    """Nested alternatives. Never append both populations to a package."""
    from integrations import growth_limits

    require(stats["civil"] == growth_limits.MANIFEST, "Changed civil screen")
    require(
        np.array_equal(np.flatnonzero(state == 0), data["site"]),
        "Missing candidate disposition",
    )
    ids = choose(data)
    chosen = subset(data, ids)
    n = min(LEAN, len(ids))
    require(len(ids) > n > 0, "Insufficient woodland support")
    state[data["site"]] = STATUS.index("competition")
    state[chosen["site"][:n]] = STATUS.index("lean")
    state[chosen["site"][n:]] = STATUS.index("rich_only")
    lines = [
        json.dumps(pack(chosen, i), separators=(",", ":"), allow_nan=False) + "\n"
        for i in range(len(ids))
    ]
    check_rows([json.loads(line) for line in lines], chosen, read(PROBE))
    require(lake(chosen).all(), "Residual lake occlusion")
    receipt = {
        "schema": 1,
        "origin": control.ORIGIN,
        "frame": control.FRAME,
        "inputs": {file.as_posix(): pin for file, pin in PINS.items()},
        "source": sha(Path(__file__)),
        "funnel": stats,
        "alternatives": {},
        "eyes": 69960,
        "clear_lake": 30116,
        "left_11691": 29,
        "left_13793": 504,
        "disposition": {key: int((state == i).sum()) for i, key in enumerate(STATUS)},
        "samples": profile(state, chosen, n),
    }
    output.mkdir(parents=True, exist_ok=True)
    ledger = output / "groves.npz"
    with ledger.open("xb") as out:
        np.savez_compressed(out, state=state, **chosen)
    receipt["ledger"] = sha(ledger)
    for count, file in [
        (n, output / "groves.jsonl"),
        (len(ids), output / "groves-rich.jsonl"),
    ]:
        variant = subset(chosen, slice(0, count))
        content = "".join(lines[:count])
        with file.open("x", encoding="utf-8", newline="\n") as out:
            out.write(content)
        check_rows(
            [json.loads(row) for row in file.read_bytes().splitlines()],
            variant,
            read(PROBE),
        )
        summary = {**stats_for(variant), "sha256": sha(file)}
        receipt["alternatives"][file.name] = summary
        print(file, count, summary["sha256"], flush=True)
    with (output / "groves.json").open("x", encoding="utf-8", newline="\n") as out:
        json.dump(receipt, out, indent=2, allow_nan=False)
        out.write("\n")
    print("Supported samples", receipt["samples"]["route"], flush=True)


def verify(output):
    """Independent replay from the serialized plans, including held-out views."""
    from integrations import growth_limits

    receipt = read(output / "groves.json")
    for file, pin in PINS.items():
        require(sha(file) == pin, f"Source drift {file}")
    require(
        receipt["funnel"]["civil"] == growth_limits.MANIFEST
        and receipt["frame"] == control.FRAME
        and tuple(receipt["origin"]) == control.ORIGIN,
        "Registration changed",
    )
    ledger = output / "groves.npz"
    require(sha(ledger) == receipt["ledger"], "Ledger changed")
    with np.load(ledger) as cache:
        d = dict(cache)
    state = d.pop("state")
    rich = output / "groves-rich.jsonl"
    lean = output / "groves.jsonl"
    require(rich.read_bytes().startswith(lean.read_bytes()), "Alternatives diverged")
    for file in (lean, rich):
        meta = receipt["alternatives"][file.name]
        require(sha(file) == meta["sha256"], "Plant list changed")
        rows = [json.loads(line) for line in file.read_bytes().splitlines()]
        require(len(rows) == meta["count"], "Unexpected root count")
        subset_data = subset(d, slice(0, len(rows)))
        check_rows(rows, subset_data, read(PROBE))
        require(
            np.array_equal(
                np.flatnonzero(state <= (file == rich)), np.sort(subset_data["site"])
            ),
            "Ledger mismatch",
        )
    with np.load(sites.SITES) as src:
        require(
            all(
                np.array_equal(d[k], src[k][d["site"]])
                for k in src.files
                if k != "distance"
            ),
            "Root moved away from its evidence",
        )
    require(
        not supported(
            d["habitat"], d["obs"], d["terrain"], d["residual"], d["distance"]
        ).any(),
        "Evidence weakened",
    )
    top, density, mean, peak = crowns(d["xy"] + control.ORIGIN[:2])
    require(
        all(
            np.array_equal(d[k], v)
            for k, v in zip(
                ("top", "density", "mean", "peak"),
                (top, density, mean, peak),
                strict=True,
            )
        ),
        "Canopy observations changed",
    )
    require(
        brush.guard(d["guide"], d["timed"], d["radius"], d["left"], WINDOWS).all(),
        "Reserved sightline",
    )
    require(existing(d, read(PREVIEW)).all(), "Retained root conflict")
    require(civil(d, growth_limits.load()).all(), "Civil conflict")
    pivots = d["pivot"].copy()
    require(
        fit(d).all() and np.allclose(pivots, d["pivot"], rtol=0, atol=1e-7),
        "Unseated trunk",
    )
    with np.load(gf.FOLDER / "mesh.npz") as path:
        eyes = path["centerline"] + np.array([0, 0, 1.32])
    require((cKDTree(eyes[:, :2]).query(d["xy"])[0] < 30).all(), "Outside near pass")
    target = np.asarray(read(PLAN)["plan"]["targets"])[0] - control.ORIGIN
    require(summit(d, eyes, target).all() and lake(d).all(), "View obstructed")
    print("Replayed both grove plans", len(d["xy"]), "roots", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--output", type=Path, default=HOME)
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
    else:
        require(not any(args.output.glob("groves*")), "Choose a fresh grove folder")
        publish(*prepare(), args.output)


if __name__ == "__main__":
    main()
