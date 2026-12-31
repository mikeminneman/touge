"""An optional companion pass for the exact Rich population, preview only.

Use original survey cells for lower woody companions and occasional new crowns.
Every trunk has repeated upper evidence. Alternate approach permissions are
flagged explicitly. No edits to source plant lists or protective masks.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import art_review, growth_limits, growth_mix
from integrations import growth_groves as g
from integrations import growth_start as start
from integrations.growth_groves import require
from touge.project import sha

RICH = g.HOME / "groves-rich.jsonl"
LEDGER = g.HOME / "groves.npz"
V3 = Path(".work/skyline/growth/v3/ticket.json")
V4 = Path(".work/skyline/growth/v4/ticket.json")
START = start.HOME / "start.jsonl"
PINS = {
    **g.PINS,
    RICH: "a5535bbca3cc30d700aeb103a82f7997f5ae1db6eb750aa87bdacdfad284fcc9",
    LEDGER: "b34a66846cfd22827b82c2d037e8601d3f274308834c35a87afcc0716ce7e670",
    START: "58ea156436cee7873f590db72fd728aa57df676d15b6ea324094aae6c8e15246",
    start.BENCH: start.PINS[start.BENCH],
    start.TIMING: start.sites.TIMING,
    V3: "f04e30b06f731acd9ec544a73973981807a4aaf5be4a436b2ba80b411c72acbe",
    V4: "46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc",
}
# Keep the parking window, complete booth extents with both lane buffers,
# and all other registration windows from the original base.
GUARDS = tuple(row for row in g.WINDOWS if "toll" not in row[2]) + (
    (503.5, 587, "parking"),
    (705, 769, "Hakone booth"),
    (12920, 12960, "Minami booth"),
)
FOCUS = (
    (-15, 55),
    (55, 140),
    (285, 465),
    (465, 655),
    (5650, 5800),
    (8300, 8440),
    (11220, 11300),
    (11850, 12000),
    (12520, 12790),
    (13190, 13580),
)
NOTICE = (
    "Companions are additive to Rich only. Retain the original start and "
    "approach flags. Recombine and screen all inner grass layers before integration."
)
CAP = 9600


def parent():
    for file, pin in PINS.items():
        require(sha(file) == pin, f"Stale companion input {file}")
    require(growth_limits.MANIFEST == start.R1, "Recheck civil version")
    with np.load(LEDGER) as cache:
        rich = dict(cache)
    rows = list(growth_mix.records(RICH))
    g.check_rows(rows, rich, g.read(g.PROBE))
    require(len(rows) == g.RICH, "Wrong Rich population")
    return rich


def proposal(rich):
    # Reuse the parent observation classification, including previously held
    # sites, and reconstruct heights from the independently registered grids.
    mask = np.isin(
        rich["state"],
        [
            g.STATUS.index(k)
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
    require(mask.sum() == 209083, "Inconsistent upper support")
    with np.load(g.sites.SITES) as src:
        data = {k: src[k][mask] for k in src.files}
    data["site"] = np.flatnonzero(mask)
    require(
        not g.supported(
            data["habitat"],
            data["obs"],
            data["terrain"],
            data["residual"],
            data["distance"],
        ).any(),
        "Stale local structure record",
    )
    sky = data["xy"] + g.control.ORIGIN[:2]
    top, density, pool, peak = g.crowns(sky)
    require(
        (
            (top >= 4)
            & (density >= np.where(data["habitat"] == "wood", 0.39, 0.61))
            & (top <= pool * 1.38 + 1.0)
        ).all(),
        "Unexpected original canopy",
    )
    names = g.sites.brush_survey.labels(g.read(g.gf.ZONES), sky)
    woods = np.isin(names, ["スギ・ヒノキ・サワラ植林", "モミ植林"])
    with np.load(g.gf.FOLDER / "mesh.npz") as src:
        eyes = src["centerline"] + [0, 0, 1.32]
    target = np.asarray(g.read(g.PLAN)["plan"]["targets"]) - g.control.ORIGIN
    require(
        eyes.shape == (69960, 3) and target.shape == (1, 3), "Missing sightline input"
    )
    distance = cKDTree(eyes[:, :2]).query(data["xy"])[0]
    require((distance < 30).all(), "Wrong near canopy extent")
    data.update(
        top=top, density=density, mean=pool, peak=peak, conifer=woods, distance=distance
    )
    # Each cell gets one independently sampled position on the opposite side
    # of its centre. It can only compete after a fresh TIN and survey check.
    # Distinct axis signs keep it within the original owned 1 m square.
    delta = sky - np.floor(sky)
    local = np.where(delta > 0.5, 0.15, 0.85)
    other = (np.floor(sky) + local - g.control.ORIGIN[:2]).round(5)
    require(
        np.array_equal(np.floor(other + g.control.ORIGIN[:2]), np.floor(sky)),
        "Companion migrated to a different metre",
    )
    extra = data.copy()
    extra["site"] = data["site"] + len(mask)
    path = g.control.path()
    station = g.sites.art_boundary.station(np.c_[other, np.zeros(len(other))], path)
    timing = np.array(g.read(start.TIMING)["samples"])
    extra.update(
        guide=station.guide,
        left=station.left > 0,
        timed=np.interp(station.guide, *timing.T),
        distance=cKDTree(eyes[:, :2]).query(other)[0],
    )
    extra["xy"] = other
    with g.growth_surface.open_surface(directory=g.HOME / "sampler") as query:
        extra["terrain"] = query(other, full=True)
    absolute = other + g.control.ORIGIN[:2]
    grid, field = g.sites.read_evidence()
    residual, obs = g.sites.observations(
        absolute, extra["terrain"][:, 0] + g.control.ORIGIN[2], grid, field
    )
    del grid, field
    extra.update(residual=residual, obs=obs)
    kinds = g.sites.brush_survey.labels(g.read(g.gf.ZONES), absolute)
    eligible = (kinds == names) & (
        g.supported(
            extra["habitat"], obs, extra["terrain"], residual, extra["distance"]
        )
        == 0
    )
    combined = {k: np.concatenate((v, extra[k][eligible])) for k, v in data.items()}
    return unique_positions(combined), eyes, target[0]


def unique_positions(data):
    """Two nearby lattice samples may address one half of one metre."""
    order = np.argsort(data["site"], kind="stable")
    _, keep = np.unique(data["xy"][order], axis=0, return_index=True)
    return g.subset(data, order[np.sort(keep)])


def shape(d, rich, trees, assets):
    """Interlock lower broad forms with narrow upper stems in the first pass."""
    xy = d["xy"]
    x, y = xy.T
    a, b, c, j = (g.roll(xy, i) for i in range(20, 24))
    parent_xy = np.vstack((rich["xy"], trees[:, :2]))
    dist, nearest = cKDTree(parent_xy).query(xy)
    parent_h = np.r_[rich["above"], trees[:, 4]][nearest]
    short_edge = (parent_h > 5) & (dist < 6)
    wide = g.species._clumps(
        (0.8 * x - 0.6 * y) / 9.0, (0.6 * x + 0.8 * y) / 11.0, g.SEED, 24
    )
    clump = g.species._clumps(
        (0.6 * x + 0.8 * y) / 4.0, (0.6 * y - 0.8 * x) / 5.0, g.SEED, 25
    )
    h = np.minimum(d["top"], 1.14 * d["mean"])
    # Leafy low stock canopy rather than another line of full-height trunks.
    high = (h > 5.85) & (
        a + 0.48 * wide > np.where(short_edge, 0.94, np.where(dist < 5.5, 0.81, 0.62))
    )
    short_h = np.minimum(0.89 * h, 2.02 + 1.13 * wide + 0.75 * clump + 1.72 * b)
    tall_h = np.minimum(11.5, h * (0.76 + 0.19 * b))
    height = np.where(high, tall_h, short_h)
    pine = d["conifer"]
    names = np.select(
        [
            height < 4.95,
            pine & (height >= 7.6),
            (height >= 7.8) & (c > 0.73),
            (height >= 6.25) & (c < 0.37),
            (height >= 6.60) & (c < 0.72),
            height >= 9.0,
        ],
        [
            "silverbirch04",
            "blackpine03",
            "silverbirch14",
            "blackmaple02",
            "blackmaple03",
            "silverbirch12",
        ],
        default="silverbirch11",
    )
    keys, inv = np.unique(np.char.add("acrmg_decor_", names), return_inverse=True)
    radius, lo, hi, cost = np.vstack([g.orbital(assets[k]) for k in keys])[inv].T
    scale = np.floor(np.minimum(height / hi, 1.32) * 1e6) / 1e6
    r = np.ceil((scale * radius + 0.065) * 1e6) / 1e6
    # Favour existing groups and the inside 18 m, backed by independent
    # support. Small islands and gaps cross tile boundaries with the same seed.
    join = np.clip(1 - abs(dist - 3.65) / 3.4, 0, 1)
    gap = np.clip((dist - 5.0) / 6.0, 0, 1)
    focus = np.maximum.reduce(
        [
            np.clip(1.0 - np.maximum(lo - d["timed"], d["timed"] - hi) / 58, 0, 1)
            for lo, hi in FOCUS
        ]
    )
    score = (
        0.19 * wide
        + 0.30 * clump
        + 0.12 * j
        + 0.08 * d["density"]
        + 0.15 * join
        + 0.095 * gap
        + 0.058 * short_edge
        + 0.08 * high
        + 0.145 * focus
        + 0.09 * np.clip((23 - d["distance"]) / 13, 0, 1)
    )
    role = np.where(
        height < 4.95, "thicket", np.where(height < 6.6, "sapling", "canopy")
    )
    d.update(
        key=keys[inv],
        scale=scale,
        radius=r,
        below=lo * scale - 0.035,
        role=role,
        above=np.ceil((scale * hi + 0.035) * 1e6) / 1e6,
        cost=cost.astype(int),
        yaw=g.roll(xy, 26) * np.pi * 2,
        score=score,
        core=wide,
        lobe=clump,
        rich_gap=dist,
        focus=focus,
    )
    return (
        (scale >= 0.48)
        & (height >= 2.30)
        & (scale * hi + 0.035 < d["top"])
        & (wide + clump + 0.35 * d["density"] > 0.59)
    )


def guard(data):
    """Keep the old warnings and protect actual structures and sightlines."""
    xy, t, r = data["xy"], data["timed"], data["radius"]
    guide, left = data["guide"], data["left"]
    legacy = ~g.brush.guard(guide, t, r, left, g.WINDOWS)
    start_area = (t + r >= -15) & (t - r <= 55)
    ok = g.brush.guard(guide, t, r, left, GUARDS)
    here = np.flatnonzero(start_area)
    if len(here):
        near, sight, _ = start.hollow(xy[here])
        inside, hollow = start.limits(t[here], r[here], near, sight)
        ok[here] = inside & hollow
    # Never turn a plan-view permission into evidence of a clear view.
    *_, holds = art_review.bind()
    distance = np.full(len(t), np.inf)
    for shapes, margin in holds.values():
        require(margin == 2.0, "New event controls")
        gap = sh.distance(sh.points(xy), sh.union_all(shapes)) - r
        distance = np.minimum(distance, gap)
    data.update(legacy=legacy, events=distance, start=start_area)
    return ok & (distance > 2.0)


def neighbours(data, rich):
    # Parent and companion competition use both radii. Preserve all prior
    # roots, including the v3 banks and trial grass in the start window.
    xy = data["xy"]
    keep = g.separate(xy, g.spacing(data), rich["xy"], g.spacing(rich))
    keep &= cKDTree(growth_mix.positions(START)).query(xy)[0] > 0.48
    for item in g.read(V3)["layers"]:
        name = item["name"]
        if name in ("near", "middle", "groves"):
            continue
        file = Path(item["file"])
        require(sha(file) == item["sha256"], "Changed v3 layer")
        roots = growth_mix.positions(file)
        gap = cKDTree(roots).query(xy)[0]
        minimum = (
            1.9 if name.startswith("hills") else (0.60 if name == "banks" else 0.38)
        )
        keep &= gap > minimum
    return keep


def select(data, cap=CAP):
    """Select near an established stem or a second measured companion.

    A disconnected point cannot be prioritized by score alone. Reserve a
    candidate pair, then require every output to have a nearby neighbour.
    """
    xy = data["xy"]
    tree = cKDTree(xy)
    rad = g.spacing(data)
    reach = rad.max()
    order = np.lexsort((xy[:, 0], xy[:, 1], -data["score"]))
    blocked = np.zeros(len(xy), bool)
    kept = []
    for i in order:
        if blocked[i]:
            continue
        kept.append(i)
        if len(kept) >= cap * 2:
            break
        near = np.asarray(tree.query_ball_point(xy[i], reach + rad[i]))
        dist = np.linalg.norm(xy[i] - xy[near], axis=1)
        blocked[near[dist <= rad[i] + rad[near]]] = True
    ids = np.array(kept)
    points = xy[ids]
    lower = points[:cap]
    near = cKDTree(points)
    gap, j = near.query(lower, k=2)
    final = set()
    for pos in range(len(lower)):
        fresh = {pos}
        if data["rich_gap"][ids[pos]] > 5.8:
            if gap[pos, 1] > 5.8:
                continue
            fresh.add(int(j[pos, 1]))
        if len(final | fresh) > cap:
            continue
        final.update(fresh)
        if len(final) == cap:
            break
    return ids[sorted(final)]


def prepare():
    rich = parent()
    data, eyes, target = proposal(rich)
    scene = g.read(g.PREVIEW)
    trees = g.envelopes(scene, "trees")
    disposition = np.full(2 * len(rich["state"]), -1, dtype=np.int8)
    stages = []
    print(NOTICE, flush=True)
    for key, rule in [
        ("shape", lambda d: shape(d, rich, trees, g.read(g.PROBE))),
        ("reserved", guard),
        ("original", lambda d: g.existing(d, scene)),
        ("competing", lambda d: neighbours(d, rich)),
        ("civil", lambda d: g.civil(d, growth_limits.load())),
        ("contact", g.fit),
        ("summit", lambda d: g.summit(d, eyes, target)),
        ("lake", g.lake),
    ]:
        valid = rule(data)
        disposition[data["site"][~valid]] = len(stages)
        stages.append(key)
        data = g.subset(data, valid)
        print(key, "retained", len(data["xy"]), flush=True)
    pick = select(data)
    disposition[data["site"]] = len(stages)
    stages.append("spacing_or_budget")
    disposition[data["site"][pick]] = len(stages)
    stages.append("selected")
    out = g.subset(data, pick)
    return out, disposition, stages


def compare(d, rich):
    """Proxy samples only. Count nearby stems and occupants of repeated upper cells."""
    samples = np.isin(
        rich["state"],
        [
            g.STATUS.index(k)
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
    with np.load(g.sites.SITES) as src:
        xy = src["xy"][samples]
        t = src["timed"][samples]
    old = g.envelopes(g.read(g.PREVIEW), "trees")
    before = ~g.separate(xy, np.zeros(len(xy)), old[:, :2], old[:, 3])

    def hit(data):
        return ~g.separate(
            xy,
            np.zeros(len(xy)),
            data["xy"],
            np.minimum(0.70 * data["radius"], 0.30 * data["above"]),
        )

    base = before | hit(rich)
    both = base | hit(d)

    def count(lo, hi):
        m = (t >= lo) & (t < hi)
        a = (d["timed"] >= lo) & (d["timed"] < hi)
        b = (rich["timed"] >= lo) & (rich["timed"] < hi)
        return {
            "samples": int(m.sum()),
            "proxy_rich": int((m & base).sum()),
            "proxy_both": int((m & both).sum()),
            "rich": int(b.sum()),
            "extras": int(a.sum()),
            "left": int((a & d["left"]).sum()),
        }

    existing = rich["xy"]
    before_dist = cKDTree(np.vstack((existing, old[:, :2]))).query(existing, k=2)[0][
        :, 1
    ]
    after_dist = cKDTree(np.vstack((existing, old[:, :2], d["xy"]))).query(
        existing, k=2
    )[0][:, 1]
    return {
        "route": count(-300, 15000),
        "windows": {f"{lo}..{hi}": count(lo, hi) for lo, hi in FOCUS},
        "rich_stems_isolated_over_5m": [
            int((z > 5.0).sum()) for z in (before_dist, after_dist)
        ],
    }


def overlaps(d):
    """Quantify proposed v4 roots within 45 cm. Leave recombination to the caller."""
    gaps = {}
    tree = cKDTree(d["xy"])
    for layer in g.read(V4)["layers"]:
        src = Path(layer["file"])
        require(sha(src) == layer["sha256"], "Preview register changed")
        xy = growth_mix.positions(src)
        gap = tree.query(xy, distance_upper_bound=1.5)[0]
        gaps[layer["name"]] = {
            "within_10cm": int((gap <= 0.10).sum()),
            "within_45cm": int((gap <= 0.45).sum()),
            "min_capped_at_1_5m": float(min(1.5, gap.min())),
        }
    return gaps


def check(d, rich, rows):
    """Check the final combined tree file, including cross-population spacing."""
    g.check_rows(rows, d, g.read(g.PROBE))
    require(
        not ({a[0] for a in rows} & {a[0] for a in growth_mix.records(RICH)}),
        "A Rich root would be replaced",
    )
    require(
        g.separate(d["xy"], g.spacing(d), rich["xy"], g.spacing(rich)).all(),
        "Rich and companion spacing conflict",
    )
    parent_xy = g.envelopes(g.read(g.PREVIEW), "trees")[:, :2]
    all_roots = np.vstack((d["xy"], rich["xy"], parent_xy))
    distance = cKDTree(all_roots).query(d["xy"], k=2)[0][:, 1]
    require((distance <= 5.8).all(), "Isolated new tree")
    require((d["events"] > 2).all(), "Event violation")
    require((d["top"] >= 4).all() and (d["obs"][:, 3] >= 4).all(), "No upper evidence")
    return distance


def publish(d, disposition, stages, output):
    rich = parent()
    lines = [
        json.dumps(g.pack(d, i), separators=(",", ":"), allow_nan=False) + "\n"
        for i in range(len(d["xy"]))
    ]
    distance = check(d, rich, [json.loads(line) for line in lines])
    require(g.lake(d).all(), "Residual lake obstruction")
    summary = g.stats_for(d)
    summary.update(
        source=sha(Path(__file__)),
        frame=g.control.FRAME,
        origin=g.control.ORIGIN,
        comparison=compare(d, rich),
        v4=overlaps(d),
        warning=NOTICE,
        registered={file.as_posix(): pin for file, pin in PINS.items()},
        parent=sha(RICH),
        civil=growth_limits.MANIFEST,
        flags={
            "start": int(d["start"].sum()),
            "toll": int((d["legacy"] & ~d["start"]).sum()),
        },
        furthest_neighbour_m=float(distance.max()),
        min_event_margin_m=float(d["events"].min()),
        eyes=69960,
        open_lake=30116,
        left_11691=29,
        left_13793=504,
        stages={str(k): int((disposition == i).sum()) for i, k in enumerate(stages)},
        combined_100m=g.peak_window(
            np.r_[rich["guide"], d["guide"]], np.r_[rich["cost"], d["cost"]]
        ),
    )
    output.mkdir(exist_ok=True, parents=True)
    file = output / "groves-companions.jsonl"
    register = file.with_suffix(".npz")
    with register.open("xb") as out:
        np.savez_compressed(
            out, **d, disposition=disposition, stages=np.asarray(stages)
        )
    with file.open("x", encoding="utf8", newline="\n") as out:
        out.writelines(lines)
    check(d, rich, list(growth_mix.records(file)))
    summary.update(sha256=sha(file), ledger=sha(register))
    with file.with_suffix(".json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(summary, out, indent=2, allow_nan=False)
        out.write("\n")
    print(file, len(lines), summary["sha256"], summary["comparison"], flush=True)


def verify(output):
    rich = parent()
    file = output / "groves-companions.jsonl"
    doc = g.read(file.with_suffix(".json"))
    ledger = file.with_suffix(".npz")
    require(
        doc["sha256"] == sha(file) and doc["ledger"] == sha(ledger),
        "Changed companion records",
    )
    with np.load(ledger) as source:
        d = dict(source)
    check(d, rich, list(growth_mix.records(file)))
    require(
        np.array_equal(
            np.flatnonzero(d["disposition"] == len(d["stages"]) - 1), np.sort(d["site"])
        ),
        "Lost disposition",
    )
    sky = d["xy"] + g.control.ORIGIN[:2]
    grid, field = g.sites.read_evidence()
    residual, obs = g.sites.observations(
        sky, d["terrain"][:, 0] + g.control.ORIGIN[2], grid, field
    )
    del grid, field
    top, density, _, _ = g.crowns(sky)
    names = g.sites.brush_survey.labels(g.read(g.gf.ZONES), sky)
    require(
        np.array_equal(g.species.habitat_groups(names), d["habitat"])
        and np.array_equal(top, d["top"])
        and np.array_equal(density, d["density"])
        and np.array_equal(obs, d["obs"])
        and np.allclose(residual, d["residual"], atol=1e-6)
        and not g.supported(
            d["habitat"], obs, d["terrain"], residual, d["distance"]
        ).any(),
        "Unconfirmed companion support",
    )
    require(
        guard(d).all()
        and g.existing(d, g.read(g.PREVIEW)).all()
        and neighbours(d, rich).all()
        and g.civil(d, growth_limits.load()).all(),
        "Companion conflict",
    )
    pivots = d["pivot"].copy()
    require(
        g.fit(d).all() and np.allclose(d["pivot"], pivots, rtol=0, atol=1e-7),
        "Bad trunk contact",
    )
    with np.load(g.gf.FOLDER / "mesh.npz") as m:
        eyes = m["centerline"] + [0, 0, 1.32]
    target = np.asarray(g.read(g.PLAN)["plan"]["targets"])[0] - g.control.ORIGIN
    require(g.summit(d, eyes, target).all() and g.lake(d).all(), "Obstructed view")
    print("Companion replay passed", len(d["xy"]), NOTICE, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=g.HOME)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
    else:
        require(
            not any(args.output.glob("groves-companions.*")), "Choose a fresh folder"
        )
        publish(*prepare(), args.output)


if __name__ == "__main__":
    main()
