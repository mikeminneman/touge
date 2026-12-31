"""Validate packed instances as the local client reads them, at all three LODs."""

import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_plants as audit
from integrations import growth_banks as banks
from integrations import growth_limits_turf as turf
from integrations import growth_mix
from integrations import sector_a_fit as fit
from scripts import growth_view as gv
from touge.acr import _require
from touge.project import sha

OPTION = turf.HOME / "v9/optional.jsonl"
OPTION_SHA = "ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a"


def geometry():
    models = {}
    feet = {}
    cost = {}
    for name, key, path, pin in (
        ("Skirt", turf.MODEL, turf.KIT, turf.KIT_PIN),
        ("Coppice", "touge_hedge_coppice", banks.hedges.KIT, banks.KIT_PIN),
        ("Bamboo", "touge_hedge_bamboo", banks.hedges.KIT, banks.KIT_PIN),
    ):
        manifest = path / "hashes.json"
        _require(sha(manifest) == pin, "Changed plant manifest")
        control = json.loads(manifest.read_bytes())
        points = []
        roots = []
        tris = []
        for lod in range(3):
            rel = f"{name}/grass-{lod}.json"
            _require(sha(path / rel) == control[rel], "Changed plant LOD")
            raw = json.loads((path / rel).read_bytes())
            v = np.array(raw["pos"]) * 0.01
            f = np.array(raw["indices"]).reshape(-1, 3)
            points.append(v)
            tris.append(len(f))
            for i, j in ((0, 1), (1, 2), (2, 0)):
                p, q = v[f[:, i]], v[f[:, j]]
                basal = (p[:, 2] < 0) & (q[:, 2] < 0)
                for t in (0, 0.25, 0.50, 0.75, 1):
                    roots.append(p[basal] * (1 - t) + q[basal] * t)
        cloud = np.unique(np.vstack(points), axis=0)
        root = np.unique(np.vstack(roots).round(9), axis=0)
        ends = cloud[cloud[:, 2] < 0]
        _require(
            len(ends) == (26 if key == turf.MODEL else 48)
            and (cKDTree(root).query(ends)[0] < 1e-8).all(),
            "Missing contact vertices",
        )
        models[key] = cloud
        feet[key] = root
        cost[key] = tris
    return models, feet, cost


def quantized(item):
    """Round-trip the V9 half scales, normalised quaternion and float32 pivot."""
    x, y, z, a, b, c, w, sx, sy, sz, r, h, model, layer, _ = gv.INSTANCE.unpack(
        gv.encode_patch(item)
    )
    q = np.array([-a, -c, -b, w], float)
    _require(
        np.linalg.norm(q) > 1
        and gv.TEMPLATES[model] == item[1]
        and gv.LAYERS[layer] == item[14],
        "Invalid packet",
    )
    return [
        *item[:2],
        x,
        z + turf.ORIGIN_Z,
        -y,
        *(q / np.linalg.norm(q)).tolist(),
        sx,
        sz,
        sy,
        r,
        h,
        *item[14:],
    ]


def contacts(query, items, models, feet):
    names, _, frame, extent, excess = audit.field(items, set(), models)
    radius = extent[:, 4]
    top = extent[:, 3] - frame[:, 2]
    valid = (excess <= 0).all(1)
    valid &= np.where(names == turf.MODEL, top < 0.18, True)
    bottom = frame[:, 2] - turf.ORIGIN_Z
    floor = query(frame[:, :2], full=True)
    sink = floor[:, 0] - bottom
    valid &= np.isin(floor[:, 3], [1.0, 2.0]) & (sink > 0.0005) & (sink < 0.07)
    samples = np.zeros(len(items), int)
    depth = np.zeros((len(items), 2))
    for name, root in feet.items():
        mask = names == name
        if not mask.any():
            continue
        f = frame[mask]
        xy = f[:, :2]
        basis = f[:, 3:].reshape(-1, 3, 3)
        support = root @ basis
        samples[mask] = len(root)
        probe = (xy[:, None, :] + support[:, :, :2]).reshape(-1, 2)
        surface = query(probe, full=True).reshape(len(xy), len(root), 4)
        dz = surface[:, :, 0] - bottom[mask, None] - support[:, :, 2]
        depth[mask] = np.c_[dz.min(1), dz.max(1)]
        valid[mask] &= (
            np.isin(surface[:, :, 3], [1.0, 2.0])
            & (dz > 0.006)
            & (dz < (0.10 if name == turf.MODEL else 0.35))
        ).all(1)
    return valid, {
        "depth": depth,
        "sample": samples,
        "sink": sink,
        "radius": radius,
        "top": top,
        "bottom": extent[:, 2],
        "xy": frame[:, :2],
        "excess": excess,
    }


def review(query, items, kit):
    models, feet, _ = kit
    keep, authored = contacts(query, items, models, feet)
    approved, packed = contacts(query, [quantized(p) for p in items], models, feet)
    drift = np.linalg.norm(packed["xy"] - authored["xy"], axis=1)
    keep &= approved & (drift < 0.00015)
    return keep, authored, packed


def root_distances(xy, r, prior):
    _require(len(xy) > 1 and (r < 2).all(), "Unexpected sample")
    distance, _ = cKDTree(xy).query(xy, k=2)
    closest = distance[:, 1].min()
    i, j = cKDTree(xy).query_pairs(4, output_type="ndarray").T
    separation = np.linalg.norm(xy[i] - xy[j], axis=1)
    _require(
        closest > fit.ROOT and (separation >= fit.SPACING * (r[i] + r[j])).all(),
        "Duplicate or crowded new roots",
    )
    earlier = cKDTree(prior[:, :2]).query(xy)[0]
    cap = fit.previous_cap(xy, prior)
    _require((r < cap).all() and (earlier > fit.ROOT).all(), "Infringes V9 spacing")
    return {
        "new_min_m": closest,
        "prior_min_m": earlier.min(),
        "old_crown_slack_m": (cap - r).min(),
        "prior_tree_m": cKDTree(prior[prior[:, 4] == 2, :2]).query(xy)[0].min(),
    }


def confirm(d, u, prior, rows, items, query, kit):
    _require(
        len(items) == len(rows)
        and all(k[0].startswith("sector-a-") and len(k) == 16 for k in items),
        "Invalid A records",
    )
    _require(items == fit.records(d, rows), "Changed proposal transform")
    ok, source, packed = review(query, items, kit)
    _require(ok.all(), "Unsupported plant or undersized bound")
    i = rows["site"]
    xy = d["xy"][i]
    short = rows["role"] == "mow"
    allow, high = fit.signals(d, u)
    _require(np.where(short, allow[i], high[i]).all(), "Unverified support")
    _require(np.allclose(xy, source["xy"], atol=1e-8, rtol=0), "Unregistered location")
    _require(
        np.allclose(query(xy, full=True), d["terrain"][i], atol=1e-6, rtol=0),
        "TIN changed",
    )
    _require(
        abs(d["screen"][i, 2] - d["terrain"][i, 0]).max() < 0.001,
        "Display register changed",
    )
    _require(np.unique(i).size == len(rows), "Reused source site")
    _require(
        np.where(
            short,
            rows["high"] - rows["pivot"] <= 0.18,
            rows["high"] - rows["pivot"] <= d["tall_m"][i],
        ).all(),
        "Excess height",
    )
    for check in (source, packed):
        _require(
            (check["bottom"] >= rows["low"] + turf.ORIGIN_Z).all(),
            "Underestimated lower bound",
        )
    result = root_distances(xy, rows["radius"], prior)
    root_distances(packed["xy"], packed["radius"], prior)
    _require(sha(OPTION) == OPTION_SHA, "Changed V9 thickets")
    optional = growth_mix.positions(OPTION)
    _require(len(optional) == 24459, "Missing optional roots")
    result["prior_optional_m"] = cKDTree(optional).query(xy)[0].min()
    _require(result["prior_optional_m"] > 10, "Overlapping optional population")
    result.update(
        contact_samples_each=int(source["sample"].sum()),
        max_location_drift_m=np.max(np.linalg.norm(xy - packed["xy"], axis=1)),
        max_tin_to_display_z_m=abs(d["screen"][i, 2] - d["terrain"][i, 0]).max(),
        max_survey_dz_m=abs(u["plane"][i, 6] - d["terrain"][i, 0]).max(),
        max_rms_m=u["plane"][i, 7].max(),
        max_packet_overreach_m=packed["excess"].max(),
        low_count=int(short.sum()),
        tall_count=int((~short).sum()),
        no_previous_grid_record=int((u["cache"]["owner"][i] == 0).sum()),
    )
    for label, take in (("low", short), ("tall", ~short)):
        if take.any():
            dep = np.vstack([check["depth"][take] for check in (source, packed)])
            result[label + "_depth_m"] = [dep.min(), dep.max()]
            result[label + "_height_m"] = np.quantile(
                (rows["high"] - rows["pivot"])[take], [0, 0.5, 1]
            ).tolist()
    return result
