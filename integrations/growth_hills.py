"""Offline additive stock vegetation on the 4.201 middle and distant banks."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_hills_data as g
from integrations import growth_hills_field as f
from integrations import growth_hills_views as views
from integrations import growth_limits, marker_builder, visual_footprint
from scripts.ground_survey import require

HOLDS = Path(".work/reviews/brush/v5/hold.json")
HOLD_SHA = "00e806a7f13ac8be8c03cecc443796a62ffd15b044362ea0868ab2ad748b87a1"
LAYERS = ("tree", "shrub", "grass")


def occupied(stage, assets):
    """Bound every old reference, including tilted field models, around its pivot."""
    field = g.ar.pinned(
        g.ar.FIELD, "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"
    )
    items = [
        x
        for x in stage["objects"]["instances"]
        if x["template"].startswith("acrmg_decor_")
    ]
    require(
        len(items) == 4850 and len(field["instances"]) == 21782,
        "Wrong vegetation control",
    )
    items.extend(field["instances"])
    tr = [x["transform"] for x in items]
    xy = np.asarray([t["position"] for t in tr])[:, [0, 2]] * [1, -1]
    q = np.asarray([t["rotation"] for t in tr])
    scale = np.asarray([t["scale"] for t in tr])
    require(
        np.max(np.abs(np.linalg.norm(q, axis=1) - 1)) < 0.0001 and np.all(scale > 0),
        "Invalid existing pose",
    )
    rotation = Rotation.from_quat(q).as_matrix()[:, [0, 2], :]
    keys = np.array([i["template"] for i in items])
    radius = np.zeros(len(items))
    for key in sorted(set(keys)):
        mask = keys == key
        item = assets[key]
        extent = np.asarray(item["extent_m"])
        corners = (
            item["origin_m"]
            + np.array(np.meshgrid(*[[-1, 1]] * 3)).reshape(3, -1).T * extent
        )
        r = rotation[mask] @ (scale[mask, :, None] * corners.T)
        radius[mask] = np.linalg.norm(r, axis=1).max(axis=1) + 0.1
    return xy, radius


def clear_old(xy, radius, old, size, pad=0.2):
    # The nearest stem need not have the nearest crown.
    ok = np.ones(len(xy), bool)
    for bound in (1, 2, 4, 8, 16, 32):
        ids = np.flatnonzero((size <= bound) & ((size > bound * 0.5) | (bound == 1)))
        if len(ids):
            tree = cKDTree(old[ids])
            d, _j = tree.query(xy)
            possible = np.flatnonzero(ok & (d <= radius + pad + bound))
            if not len(possible):
                continue
            rows = tree.query_ball_point(xy[possible], radius[possible] + bound + pad)
            ii = np.repeat(possible, list(map(len, rows)))
            jj = ids[np.concatenate(rows).astype(int)]
            ok[
                ii[
                    np.linalg.norm(xy[ii] - old[jj], axis=1)
                    <= radius[ii] + size[jj] + pad
                ]
            ] = False
    require(np.all((size > 0) & (size <= 32)), "Unexpected existing radius")
    return ok


def barriers(xy, radius, guide, st, ir, archive, assets, apron, *, outer=False):
    spans, forbidden = g.obstacles(st, ir, archive)
    ok = np.ones(len(xy), bool)
    for start, stop in spans:
        if outer and (start, stop) in ((536, 910), (10925, 11010), (12810, 13055)):
            continue
        ok &= (guide < start - radius) | (guide > stop + radius)
    q = sh.points(xy)
    for tree, pad in (
        (forbidden, 1.0),
        (sh.STRtree(sh.points(g.ar.pinned(HOLDS, HOLD_SHA))), 2.0),
    ):
        i, _ = tree.query(q, predicate="dwithin", distance=radius + pad)
        ok[i] = False
    labels = g.ar.pinned(
        g.SURVEY / "scenery.geojson", archive["hashes"]["scenery.geojson"]
    )
    furniture = sh.STRtree(list(marker_builder.obstacles(st, labels)))
    i, _ = furniture.query(
        sh.points(xy * [1, -1]), predicate="dwithin", distance=radius + 0.65
    )
    ok[i] = False
    for mesh, buffer in (
        (apron, 3.0),
        (g.preview_mesh(g.ar.B43, archive, "touge_grove"), 1.55),
    ):
        v, t = mesh
        index = sh.STRtree(sh.convex_hull(sh.multipoints(v[t, :2])))
        i, _ = index.query(q, predicate="dwithin", distance=radius + buffer)
        ok[i] = False
    # Use the exact utility geometry and swept margins even beyond the core route.
    line = visual_footprint._utility(st, xy, radius)
    require(line is not None, "Missing utility anchors")
    ok &= line > 0.5
    old, size = occupied(st, assets)
    ok &= clear_old(xy, radius, old, size)
    return ok


def contact(meshes, xy):
    """Root contact on visible triangles. Don't infer through a join or hole."""
    z, s = g.surface(*meshes["mixed"], xy)
    v, t = meshes["vista"]
    p = v[t]
    area = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2]
    high, sl = g.surface(v, t[np.abs(area) > 0.0001], xy)
    both = np.isfinite(z) & np.isfinite(high)
    out = np.fmax(z, high)
    # A raised backing surface must not hide a trunk rooted on the wrong layer.
    out[both & (abs(z - high) > 0.025)] = np.nan
    return out, np.fmax(s, sl), ~np.isfinite(z)


def priority(d):
    h = d["top"]
    mid = d["mid"]
    tree = d["band"] == 0
    # Keep some natural boundaries; a solid centre is not the only valuable
    # part of a stand. Vary persistence with canopy relief and local support.
    edge = np.clip((h - d["crest"]) / 2.0, -0.5, 1)
    weight = np.where(
        tree, 0.32 * d["wood"] + 0.18 * edge, 0.3 * mid + 0.17 * d["mass"]
    )
    return weight + 0.38 * f.noise(d["en"], 31) - 0.09 * (d["gap"] / 150)


def thin(xy, radius, order, tree, guide, *, lean=False):
    """Greedy variable-spacing competition. A second tier can only delete roots."""
    bins = {}
    result = []
    budget = Counter()
    for i in order:
        # Spread the budget around hairpins instead of spending it in one basin.
        limit = (68 if tree[i] else 150) if lean else (190 if tree[i] else 530)
        key = (int(guide[i] // 100), bool(tree[i]))
        if budget[key] >= limit:
            continue
        a, b = xy[i]
        x, y = int(a // 16), int(b // 16)
        r = radius[i]
        fit = True
        for m in range(x - 1, x + 2):
            for n in range(y - 1, y + 2):
                for xx, yy, other, canopy in bins.get((m, n), ()):
                    # The yaw-swept box is larger than the average crown.
                    # Preserve trunk space while allowing foliage to interlock.
                    ratio = 0.65 if canopy and tree[i] else 0.57
                    if lean:
                        ratio += 0.2
                    distance = max(
                        3.2 if tree[i] and canopy else 1.15, ratio * (other + r)
                    )
                    if (a - xx) ** 2 + (b - yy) ** 2 < distance * distance:
                        fit = False
                        break
                if not fit:
                    break
            if not fit:
                break
        if fit:
            require(0 < r < 9.4, "Unexpected sweep diameter")
            bins.setdefault((x, y), []).append((a, b, r, tree[i]))
            result.append(i)
            budget[key] += 1
    return np.asarray(result, dtype=int)


def subset(d, mask):
    return {name: a[mask] for name, a in d.items()}


def prepare(strata, *, extension=False, outer=False, focus=None):
    require(
        focus is None or (focus in ("sky", "south") and not outer and not extension),
        "Independent trial must have one target",
    )
    st, ir, archive, receipt, path, target = g.stage()
    assets = f.inventory()
    tiles = g.sheets()
    d = f.proposals(tiles, g.ac.path(), strata, distant=focus == "sky")
    counts = {}

    def keep(name, mask):
        nonlocal d
        counts[name] = np.bincount(d["band"][mask], minlength=3).tolist()
        print(name, counts[name], flush=True)
        d = subset(d, mask)

    if focus == "south":
        keep(
            "south_bamboo",
            (d["guide"] >= 12945)
            & (d["guide"] <= 13050)
            & (d["zone"] == 250105)
            & (d["band"] == 1)
            & (d["gap"] <= 48),
        )
    if outer:
        # Local hold intervals in the original colour recipe protect the
        # road and plazas. Test only the outer shoulders in a separate layer.
        ranges = ((536, 910), (10925, 11010), (12810, 13055))
        keep(
            "outer_zones",
            np.logical_or.reduce(
                [(d["guide"] >= a) & (d["guide"] <= b) for a, b in ranges]
            ),
        )
    keep("evidence", np.ones(len(d["band"]), bool))
    keep("boundary", f.choose(d, assets))
    if focus == "sky":
        keep(
            "outer_stands",
            d["tree"] & (d["gap"] - d["radius"] > 180) & (d["above"] >= 6),
        )
    elif focus == "south":
        keep("short_only", ~d["tree"])
    if outer:
        keep("extra_setback", d["gap"] - d["radius"] >= 40)
    mesh = g.meshes(receipt)
    keep(
        "obstacles",
        barriers(
            d["xy"],
            d["radius"],
            d["guide"],
            st,
            ir,
            archive,
            assets,
            mesh["apron"],
            outer=outer or focus == "south",
        ),
    )
    z, slope, d["remote"] = contact(mesh, d["xy"])
    d["z"] = z
    d["slope"] = slope
    keep("contact", np.isfinite(z) & (slope < np.where(d["tree"], 0.93, 0.75)))
    z = d["z"] - d["sink"]
    d["base"] = z + d["below"] - 0.25
    d["cap"] = z + d["above"] + 0.25
    if not focus:
        wide = views.summit(
            path, target, d["xy"], d["base"], d["cap"], d["radius"] + 0.25
        )
    if extension or outer or focus:
        if not outer and not focus:
            keep("wide_hold", ~wide)
        guard = views.upper_guard(path, target, ir, mesh["vista"])
        keep(
            "upper_faces",
            views.frustum(d["xy"], d["radius"] + 0.25, d["base"], d["cap"], *guard),
        )
    else:
        keep("summit", wide)
    d["soil"] = f.heights(d["en"], tiles) - g.ORIGIN[2]
    bias = d["z"] - d["soil"]
    keep(
        "survey",
        np.isfinite(bias)
        & (abs(bias) < np.where(d["tree"], 0.7, 0.30))
        & (
            (d["band"] == 2)
            | (d["top"] == 0)
            | (bias + d["above"] - d["sink"] <= d["top"] + 0.04)
        ),
    )
    limits = growth_limits.load()
    keep("civil", limits.allowed(d["xy"], d["radius"] + 0.25, d["above"]))
    return d, counts


def records(d):
    """Encode XYZ as Stage IR east, absolute up, south. Vertical axis stays upright."""
    result = []
    for i, key in enumerate(d["key"]):
        x, y = d["xy"][i]
        angle = d["yaw"][i] * 0.5
        role = (
            ("plantation" if d["zone"][i] in f.PINE else "stand")
            if d["band"][i] == 0
            else (
                "bamboo"
                if d["zone"][i] == 250105
                else "wind"
                if d["zone"][i] == 190000
                else "edge"
            )
        )
        # Stable across tiers and candidate additions. Same XY always owns one bin.
        east, north = np.floor(d["en"][i]).astype(int)
        ident = f"hill-{east}-{abs(north)}"
        h = round(float(d["z"][i] - d["sink"][i] + g.ORIGIN[2]), 6)
        k = float(d["scale"][i])
        layer = (
            "tree"
            if d["tree"][i]
            else "shrub"
            if key.endswith("willow_01")
            else "grass"
        )
        result.append(
            [
                ident,
                str(key),
                round(float(x), 6),
                h,
                round(float(-y), 6),
                0.0,
                round(float(np.sin(angle)), 9),
                0.0,
                round(float(np.cos(angle)), 9),
                k,
                k,
                k,
                round(float(d["radius"][i]), 5),
                round(float(d["above"][i]), 5),
                layer,
                role,
            ]
        )
    require(len({r[0] for r in result}) == len(result), "Repeated growth ID")
    return result


def detail(d, rows, assets):
    keys = Counter(map(str, d["key"]))
    counts = np.asarray([assets[k]["lods"][0]["triangles"] for k in d["key"]])
    lod = np.asarray([assets[k]["lods"][-1]["triangles"] for k in d["key"]])
    stats = []
    for lo in range(0, 14001, 100):
        ids = (d["guide"] >= lo) & (d["guide"] < lo + 100)
        stats.append(
            {
                "guide": lo,
                "trees": int(d["tree"][ids].sum()),
                "low": int((~d["tree"][ids]).sum()),
                "lod0": int(counts[ids].sum()),
            }
        )
    model = {
        key: len(np.unique(np.floor(d["xy"][d["key"] == key] / 256), axis=0))
        for key in keys
    }
    return {
        "instances": len(rows),
        "templates": keys,
        "levels": Counter(row[14] for row in rows),
        "roles": Counter(row[15] for row in rows),
        "remote": int(d["remote"].sum()),
        "reach_m": np.percentile(d["gap"], [0, 50, 95, 100]).round(3).tolist(),
        "min_inner_envelope": float((d["gap"] - d["radius"]).min()),
        "max_survey_error": float(abs(d["z"] - d["soil"]).max()),
        "all_lod0": int(counts.sum()),
        "all_last_lod": int(lod.sum()),
        "bins_256_estimate": sum(model.values()),
        "occupied_intervals": sum(x["trees"] + x["low"] > 0 for x in stats),
        "intervals": stats,
    }


def build(d, counts, root):
    """Whole balanced set gets screened first. Lean is a strict shared-root subset."""
    order = np.argsort(-priority(d), kind="stable")
    chosen = thin(d["xy"], d["radius"], order, d["tree"], d["guide"])
    print("clustered", len(chosen), flush=True)
    d = subset(d, chosen)
    rays = views.water(root)
    deny, blocked = views.cylinders(
        rays, d["xy"], d["base"], d["cap"], d["radius"] + 0.25
    )
    before = int(deny.sum())
    print("lake holds", before, "affected rays", blocked.sum(), flush=True)
    d = subset(d, ~deny)
    assets = f.inventory()
    _, _, _, receipt, path, target = g.stage()
    require(
        views.summit(
            path, target, d["xy"], d["base"], d["cap"], d["radius"] + 0.25
        ).all(),
        "Unexpected skyline occlusion",
    )
    require(
        not views.cylinders(rays, d["xy"], d["base"], d["cap"], d["radius"] + 0.25)[
            1
        ].any(),
        "Lake changed",
    )
    report = {
        "frame": g.ac.FRAME,
        "origin": g.ORIGIN.tolist(),
        "parent": g.RECEIPT,
        "mesh": receipt["mesh_sha256"],
        "survey": g.av.SHEETS,
        "strata": f.STRATA,
        "assets": f.PIN,
        "filter_counts": counts,
        "civil": growth_limits.VERSION,
        "candidate_count": len(chosen),
        "held_for_water": before,
        "open_rays": [30116, 29, 504],
        "fuji_eyes": len(path),
    }
    both = {}
    for tier in ("balanced", "lean"):
        ids = np.arange(len(d["xy"]))
        if tier == "lean":
            ids = thin(d["xy"], d["radius"], ids, d["tree"], d["guide"], lean=True)
        data = subset(d, ids)
        rows = records(data)
        raw = b"".join(
            (json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n").encode()
            for row in rows
        )
        both[tier] = raw
        report[tier] = dict(
            detail(data, rows, assets),
            sha256=hashlib.sha256(raw).hexdigest(),
            bytes=len(raw),
        )
        print(
            tier, len(rows), report[tier]["levels"], report[tier]["sha256"], flush=True
        )
    require(
        set(both["lean"].splitlines()) < set(both["balanced"].splitlines()),
        "Unpaired growth tiers",
    )
    for tier, raw in both.items():
        with (root / (tier + ".jsonl")).open("xb") as stream:
            stream.write(raw)
    with (root / "report.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return report


def generate(output=g.ROOT):
    dest = Path(output).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()), "Only write inside private growth study"
    )
    require(
        not any(
            (dest / file).exists()
            for file in ("lean.jsonl", "balanced.jsonl", "report.json", "proof.npz")
        ),
        "Choose an empty review label",
    )
    dest.mkdir(parents=True, exist_ok=True)
    d, counts = prepare(g.ROOT / "strata")
    with (dest / "proof.npz").open("xb") as proof:
        np.savez(proof, **d)
    return build(d, counts, dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=g.ROOT)
    generate(parser.parse_args().output)
