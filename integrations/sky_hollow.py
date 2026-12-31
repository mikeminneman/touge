"""Optional unflowered Nagao turf. Preserve the ordinary approach warning."""

import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_limits as civil
from integrations import growth_limits_lawn as lawn
from integrations import growth_start as start
from integrations import sector_a_check as check
from integrations import sector_a_fit as fit
from integrations import sector_a_survey as survey
from integrations import sector_a_views as views
from integrations import sky_hollow_beams as beams
from integrations import sky_verge as verge
from integrations.growth_sites import require
from touge.project import sha

HOME = Path(".work/skyline/lab/hollow")
SECTORS = {
    "a": "f2f5e94b128145ad648e7bfab20cde95c464f97b710c183c269836be2da7f6f5",
    "b": "a827f6cc998885528c23c7f6dfb481a0d893496ba8120fcc059542325e9b48cc",
    "c": "255751bfc252c006f841fc1cf004132d3ffcadb536a55a15fa1ece0db7667740",
    "d": "8390d882204fc86e563305c4839b4b6574e8cf63446f53bfd35608b40f60e74b",
    "e": "21f21c313ee6d745fbf9035bd647942d8e915740a5a617b68590035b53953c83",
}
MODEL = check.turf.MODEL
WARNING = start.NOTICE
PAD = 0.018
HEIGHT = 0.14


def population():
    """Recorded V9 tree, brush and grass extents, including all optional layers."""
    prior = survey.read()["prior"]
    require(prior.shape == (217177, 6), "Incomplete V9 neighbours")
    sectors = []
    for section, pin in SECTORS.items():
        p = HOME.parent / "sectors" / section / "plants.jsonl"
        require(sha(p) == pin, "Changed sector " + section)
        for line in p.read_text(encoding="utf8").splitlines():
            item = json.loads(line)
            require(len(item) == 16, "Nonstandard sector record")
            k = ("grass", "shrub", "tree").index(item[14])
            sectors.append(
                [item[2], -item[4], item[12] + 0.001, item[13] + 0.001, k, 3]
            )
    return np.vstack([prior, sectors])


def margins(xy, uv, q, near, t, prior):
    """Maximum possible fitted radius at each surveyed origin, in metres."""
    points = sh.points(xy)
    caps = {
        "window": np.minimum(t + 15, 55 - t) - 0.06,
        "shelf": abs(t - 21) - 6.05,
        "samples": near - 4.05,
        "pavement": q.pavement_m - fit.PAVEMENT,
        "hard": q.hard_m - fit.R1,
        "soft": q.soft_m - fit.SOFT,
        "drive": views.gap(views.road()[0], points, 0) - 0.255,
        "utility": sh.distance(sh.points(uv), sh.box(*verge.KEEP_OUT["nagao"][0]))
        - 0.04,
    }
    for name, tree in views.groups().items():
        caps[name] = views.gap(tree, points, 0) - 2.005
    caps["roots"] = fit.previous_cap(xy, prior)
    gap = cKDTree(prior[:, :2]).query(xy)[0]
    caps["prior_centre"] = np.where(gap > fit.ROOT + 0.002, 1.0, -1.0)
    return caps


def selected(raw):
    supported, plants, _ = verge.evidence(raw)
    t = raw["timed"]
    r, g, b = raw["rgb"].astype(float).T
    # Require green at the centre as well as the direct short-return rule.
    green = (2 * g - r - b > 14) & (g - b > 9) & ((r + g + b) / 3 < 148)
    return (
        supported
        & plants
        & green
        & ~raw["parking"]
        & (t > -14.94)
        & (t < 54.94)
        & (abs(t - 21) > 6.05)
        & (raw["near"] > 4.05)
        & (raw["sight"] <= 0.05)
    )


def signal(xy, terrain):
    """Direct low support and green ortho at neighbouring locations."""
    file = start.gf.NAGAO.cloud
    require(sha(file) == start.gf.NAGAO.digest, "Changed point cloud")
    with np.load(file) as raw:
        p = raw["p"] - start.control.ORIGIN
        labels = raw["cls"]
    local = ((p[:, :2] >= xy.min(0) - 1.25) & (p[:, :2] <= xy.max(0) + 1.25)).all(1)
    p, labels = p[local], labels[local]
    ok, data = lawn.source.measure(xy, terrain[:, 0], p, labels)
    rgb, names = fit.source.orthos(xy)
    require(names == ["08MF7047"], "Unreviewed sheet")
    return ok & fit.vegetation(rgb), data, rgb


def evidence():
    raw = verge.checked("nagao")
    prior = population()
    initial = np.flatnonzero(selected(raw))
    d = {
        key: raw[key][initial]
        for key in ("xy", "uv", "plane", "timed", "lp", "rgb", "near", "sight")
    }
    d["source"] = initial
    xy = d["xy"]
    require(civil.MANIFEST == start.R1, "Changed R1")
    limits = civil.load()
    q = limits.query(xy)
    caps = margins(xy, d["uv"], q, d["near"], d["timed"], prior)
    cap = np.minimum.reduce(list(caps.values())) - 0.003
    d["cap"] = np.minimum(0.375, cap)
    d["terrain"] = np.c_[
        d["plane"][:, [2, 0, 1]], np.where(d["plane"][:, -1] == 12, 2, 1)
    ]
    origin, targets, _upper, left, _clock = beams.control()
    print("Grid and civil", len(initial), int((cap > 0.13).sum()), flush=True)
    allowed = np.flatnonzero(cap > 0.13)
    good, data, rgb = signal(xy[allowed], d["terrain"][allowed])
    print("Local evidence", good.sum(), flush=True)
    take = allowed[good]
    d = {k: v[take] for k, v in d.items()}
    d["sensors"] = data[good]
    d["cross"] = rgb[good]
    if len(take):
        # A trial is allowed to retry with smaller width. Reserve conservative
        # top for the first test and verify the final fitted cylinder again.
        margin, _, scope = beams.sweep(
            origin,
            targets,
            left,
            d["xy"],
            d["terrain"][:, 0] + HEIGHT,
            np.full(len(take), 0.13),
        )
        d["beam"] = margin
        print("Beam room", int((margin > 0).sum()), scope, flush=True)
    return (
        d,
        prior,
        limits,
        {
            "grid": len(raw["xy"]),
            "evidence": len(initial),
            "civil": len(allowed),
            "local": len(take),
        },
    )


def frame(d, query, kit):
    xy = d["xy"]
    terrain = query(xy, full=True)
    require(np.all(np.isfinite(terrain)), "Ambiguous local TIN")
    require(
        np.all(abs(terrain[:, 0] - d["terrain"][:, 0]) < 0.001)
        and np.all(np.isin(terrain[:, 3], [1, 2])),
        "Ground registration mismatch",
    )
    d["terrain"] = terrain
    cloud, feet = kit[0][MODEL], kit[1][MODEL]
    n = len(xy)
    seed = np.random.default_rng(711041).uniform(size=(n, 3))
    state = np.zeros(n, bool)
    out = np.zeros(n, lawn.ROW)
    out["site"] = np.arange(n)
    out["role"] = "mow"
    for step in range(6):
        ids = np.flatnonzero(~state)
        if not len(ids):
            break
        p = xy[ids]
        z = terrain[ids, 0]
        grad = terrain[ids, 1:3]
        limit = np.minimum(d["cap"][ids], d["beam"][ids] + 0.128)
        angle, w, a = lawn.inclined(grad, seed[ids], step, limit)
        rot = fit.source.field.gf.tangent(grad, angle)
        quat = np.round(Rotation.from_matrix(rot).as_quat(), 8)
        rot = Rotation.from_quat(quat).as_matrix()
        sz = lawn.scale(rot, cloud, w, a, 0.103 + 0.014 * seed[ids, 1])
        basis = (rot * np.c_[w, a, sz][:, None, :]).transpose(0, 2, 1) * [1, -1, 1]
        local = cloud @ basis
        radius = np.linalg.norm(local[:, :, :2], axis=2).max(1) + PAD
        top = local[:, :, 2].max(1) + PAD
        ok = (w >= 0.115) & (a >= 0.103) & (radius < limit) & (top <= HEIGHT - 0.001)
        depth = check.turf.contacts(query, p, z, basis, feet)
        sink = np.maximum(0.002, 0.011 - depth.min(1))
        pivot = np.round(z + check.turf.ORIGIN_Z - sink, 8) - check.turf.ORIGIN_Z
        depth += z[:, None] - pivot[:, None]
        ok &= (
            (depth.min(1) > 0.007)
            & (depth.max(1) < 0.098)
            & (sink < 0.04)
            & (sink < sz * 0.08)
        )
        for key, val in {
            "quat": quat,
            "width": w,
            "across": a,
            "scale": sz,
            "radius": radius,
            "pivot": pivot,
            "low": pivot + local[:, :, 2].min(1) - PAD,
            "high": pivot + top,
            "visible": top - sink,
            "embed_min": depth.min(1),
            "embed_max": depth.max(1),
        }.items():
            out[key][ids[ok]] = val[ok]
        state[ids[ok]] = True
    return out[state]
