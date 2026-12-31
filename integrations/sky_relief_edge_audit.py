"""Evaluate paired atlas boundaries on actual projected terrain and across both shoulders."""

import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import detail_vista as vista
from integrations import sky_relief_edge as edge
from integrations import sky_relief_review as review
from integrations import sky_relief_trace as trace
from scripts.ground_survey import require
from touge import patch_art
from touge.project import sha

s = review.s
P = edge.P


def vertices(doc):
    pieces = []
    polygons = []
    base = 0
    for packet in doc["terrain"]:
        if not any(row[0] == 38 for row in packet["parts"]):
            continue
        raw = trace.trace.packet(packet)
        off = 0
        for slot, n, k, *_ in packet["parts"]:
            if slot == 38:
                points = np.frombuffer(raw, "<f4", n * 7, offset=off).reshape(n, 7)
                normals = (
                    np.frombuffer(raw, "i1", n * 28, offset=off)
                    .reshape(n, 28)[:, 12:15]
                    .astype(float)
                    / 127
                )
                pieces.append(np.column_stack([points[:, :3], normals, points[:, 4:6]]))
                polygons.append(
                    base
                    + np.frombuffer(raw, "<u4", k, offset=off + 28 * n).reshape(-1, 3)
                )
                base += n
            off += 28 * n + 4 * k
        require(off == len(raw), "Bad packet")
    return np.vstack(pieces), np.vstack(polygons)


def canonical(rows):
    values = np.sort(rows, axis=1)
    return values[np.lexsort(values.T)]


def partition(pts, faces, a, t):
    local = edge.classify(pts[:, 6:])
    require(
        np.array_equal(local[faces].all(1), local[faces].any(1)), "Mixed chart triangle"
    )
    inset = np.flatnonzero(local)
    ids = np.full(len(pts), -1)
    uv = a[:, 6:8] * 0.25 + [0.625, 0.125]
    dist, ii = cKDTree(uv).query(pts[inset, 6:])
    require(
        np.max(dist) < 4.0e-8 and len(np.unique(ii)) == len(a),
        "Changed chart endpoints",
    )
    ids[inset] = ii
    iv = np.empty(len(a), int)
    iv[ii] = inset
    require(
        np.array_equal(pts[inset], pts[iv[ii]])
        and np.array_equal(canonical(t), canonical(ids[faces[local[faces].all(1)]])),
        "Changed local faces",
    )
    # Use exact display positions, including the lowered contact skirt.
    main = np.flatnonzero(~local)
    di, jj = cKDTree(pts[iv, :3]).query(pts[main, :3])
    both = di == 0
    ids[main[both]] = jj[both]
    old = np.zeros(len(a), int)
    old[jj[both]] = main[both]
    require(
        np.array_equal(pts[main[both]], pts[old[jj[both]]]), "Ambiguous regional join"
    )
    outer = ids[faces[~local[faces].any(1)]]
    pairs = outer[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    linked = {tuple(row) for row in pairs[(pairs >= 0).all(1)]}
    boundary = patch_art.edges(t)
    shared = np.array([tuple(pair[::-1]) in linked for pair in boundary])
    require(len(boundary) == 954 and shared.sum() == 918, "Boundary membership changed")
    ix = np.unique(boundary[shared])
    require(
        np.array_equal(pts[iv[ix], :6], pts[old[ix], :6])
        and np.max(abs(pts[old[ix], 6:] - a[ix, 8:] * 0.5)) < 4.0e-8,
        "Different position, normal or UV",
    )
    return np.column_stack([pts[iv, :8], pts[old, 6:]]), boundary[shared]


def quantify(a, b):
    diff = np.abs((a - b) * 255.0)
    return [
        round(float(v), 4) for v in (diff.mean(), np.percentile(diff, 95), diff.max())
    ]


def joins(doc, pages):
    info = json.loads(vista._read(vista.PATCH / "index.json", vista.CHART))
    mesh, tri = vista._chart(info)
    verts, indices = vertices(doc)
    sample, shared = partition(verts, indices, mesh, tri)
    t = np.linspace(0, 1, 33)[None, :, None]
    ab = sample[shared]
    cut = (ab[:, :1] + t * (ab[:, 1:] - ab[:, :1])).reshape(-1, 10)
    pos = cut[:, :3]
    norm = cut[:, 3:6]
    norm /= np.linalg.norm(norm, axis=1, keepdims=True)
    charts = [cut[:, 8:], cut[:, 6:8]]
    tex = s.camera.textures(doc)[38]
    fields = s.masks(doc)
    rgb = [s.camera.sample(tex, uv) for uv in charts]
    results = {
        "paired": len(shared),
        "exposed": 954 - len(shared),
        "samples": len(pos),
        "texture": quantify(*rgb),
    }
    names = {"7500-R", "8650-L", "4750-L", "4400-R", "13150-L"}
    for key in sorted(names):
        with np.load(P / "depth" / (key + ".npz")) as frame:
            eye = frame["eye"]
        d = np.linalg.norm(pos - eye, axis=1)
        control = []
        for colour, uv in zip(rgb, charts, strict=True):
            args = (pos, norm, d, uv)
            base = s.original(colour, *args, fields)
            sky = s.trial(base, colour, *args, eye, fields[0])
            control.append(edge.rel.shelf.shade(sky, *args, fields[1], s.SUN))
        summary = {"off": quantify(*control)}
        for name, (page, bridge) in pages.items():
            treatments = []
            weights = []
            for uv, source in zip(charts, control, strict=True):
                output, w = edge.compare(
                    {"xyz": pos, "norm": norm, "uv": uv, "eye": eye, "dist": d},
                    source,
                    page,
                    bridge,
                )
                treatments.append(output)
                weights.append(w)
            if bridge:
                require(np.array_equal(*weights), "Asymmetric chart weights")
            changed = weights[0] > 0.001
            summary[name] = {
                "supported": int(changed.sum()),
                "all": quantify(*treatments),
                "increment": quantify(
                    treatments[0] - control[0], treatments[1] - control[1]
                ),
                "weight_jump": round(float(np.max(abs(weights[0] - weights[1]))), 4),
            }
        results[key] = summary
    return results


def inventory():
    primary = review.read(P / "depth.json", review.DEPTH)
    extra = review.read(P / "edges/manifest.json", edge.EDGE)
    for (name, h), (other, j) in zip(primary, extra, strict=True):
        require(
            name == other
            and sha(P / "depth" / (name + ".npz")) == h
            and sha(P / "edges" / (name + ".npz")) == j,
            "Changed camera identity",
        )
        with (
            np.load(P / "depth" / (name + ".npz")) as base,
            np.load(P / "edges" / (name + ".npz")) as added,
        ):
            yield (
                name,
                {
                    **{
                        k: np.concatenate([base[k], added[k]])
                        for k in ("idx", "matched", "uv", "xyz", "norm", "dist")
                    },
                    "eye": base["eye"],
                },
            )


def across(f):
    ids = np.full((184, 327), -1)
    ids.ravel()[f["idx"]] = np.arange(len(f["idx"]))
    a = np.r_[ids[:-1].ravel(), ids[:, :-1].ravel()]
    b = np.r_[ids[1:].ravel(), ids[:, 1:].ravel()]
    k = (a >= 0) & (b >= 0)
    a, b = a[k], b[k]
    local = edge.classify(f["uv"])
    boundary = local[a] != local[b]
    # Screen neighbours may be on opposite sides of a valley. Reject large depth jumps.
    continuous = (
        abs(f["dist"][a] - f["dist"][b])
        <= np.minimum(f["dist"][a], f["dist"][b]) * 0.035
    )
    return a[boundary & continuous], b[boundary & continuous]


def screen(pages):
    rows = []
    for name, f in inventory():
        if not len(f["idx"]):
            rows.append(
                {
                    "view": name,
                    "pairs": 0,
                    "local": 0,
                    "impact": {k: [0, 0, 0] for k in pages},
                }
            )
            continue
        a, b = across(f)
        local = edge.classify(f["uv"])
        support = {}
        for variant, (page, bridge) in pages.items():
            v, _ = edge.weight(page, f["xyz"], f["uv"], f["dist"], bridge)
            d = f["dist"]
            support[variant] = (
                np.power(v, 0.625)
                * 0.88
                * s.smooth(255, 465, d)
                * (1 - s.smooth(2020, 4150, d))
                * (1 - s.smooth(235, 390, f["xyz"][:, 2]))
            )
        impact = {}
        for variant, k in support.items():
            jump = np.abs(k[a] - k[b])
            inc = k - support["fine"]
            impact[variant] = [
                int((jump > 0.2).sum()),
                int((inc > 0.1).sum()),
                int(((inc > 0.1) & f["matched"]).sum()),
            ]
        rows.append(
            {"view": name, "pairs": len(a), "local": int(local.sum()), "impact": impact}
        )
    return rows


def variants():
    data, base = edge.observations()
    observed, combo = edge.masks(data, base, edge.historic(data))
    return {
        "fine": (base, False),
        "charts": (base, True),
        "observed": (observed, True),
        "combo": (combo, True),
    }


def audit():
    pages = variants()
    scores = joins(trace.trace.control(), pages)
    print(scores["7500-R"], flush=True)
    rows = screen(pages)
    print(
        "views",
        len(rows),
        "chart",
        sum(row["local"] > 0 for row in rows),
        "joins",
        sum(row["pairs"] for row in rows),
    )
    for key in pages:
        summary = np.asarray([row["impact"][key] for row in rows])
        print(
            key,
            "samples",
            summary.sum(0),
            "views",
            (summary > 0).sum(0),
            "44+",
            (summary >= 44).sum(0),
        )
        print(
            "largest",
            [
                (rows[i]["view"], summary[i, 2].item())
                for i in np.argsort(-summary[:, 2])[:4]
            ],
        )
    return {"joins": scores, "poses": rows}


if __name__ == "__main__":
    result = audit()
    f = P / "joins.json"
    if f.exists():
        require(json.loads(f.read_bytes()) == result, "Changed edge audit")
    else:
        with f.open("x", encoding="utf8") as out:
            json.dump(result, out, indent=1)
