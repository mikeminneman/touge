"""Check the isolated common-sheet chain at distance. No routes modified."""

import json

import numpy as np
from scipy.spatial import ConvexHull

from integrations import sky_canopy as art
from integrations import sky_canopy_bridge as bridge
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_guard as guard
from integrations import sky_canopy_proof as proof
from integrations import sky_canopy_span as span
from integrations.growth_sites import require

HOME = art.HOME / "range"


def selected():
    r = json.loads((bridge.HOME / "span.json").read_text())["1.23"]["order"]
    return [
        {"size": 1.23, "which": ids[: 30 + (14 if i in (2, 3) else 12)]}
        for i, ids in enumerate(r)
    ]


def models(choices):
    js = (
        """
import {crown} from "./site/growth-crown.mjs";
import {canopyFine} from "./site/sky-canopy-fine.mjs";
import {readFileSync} from "node:fs";
const all=JSON.parse(readFileSync(0));
"""
        + bridge.MODULE
        + span.ANCHORS
        + """
const result=all.map((c,i)=>[1,2].map(l=>[crown(i+17,l),stacks(i+17,c,l===2)]));
console.log(JSON.stringify(result));
"""
    )
    return json.loads(art.node(js, json.dumps(choices).encode()))


def check(s, lod, old, trial, near):
    v, f = art.arrays(old)
    u, g = art.arrays(trial)
    n = 8 if lod == 2 else 12
    nf = 6 if lod == 2 else 10
    require(
        np.array_equal(v[:n], u[:n]) and np.array_equal(f[:nf], g[:nf]),
        "Different trunk",
    )
    require(
        np.isfinite(u).all()
        and len(g) <= len(f)
        and len(g) > nf
        and np.min(g[nf:]) >= n
        and np.array_equal(np.unique(g), np.arange(len(u))),
        "Invalid distance topology",
    )
    uv = np.floor(4 * u[:, 3:5])
    require(
        np.all(uv[n:, 1] == (s - 17) // 2)
        and np.all((uv[n:, 0] >= 0) & (uv[n:, 0] < 3))
        and not np.any(np.ptp(uv[g], axis=1)),
        "Wrong distance tile",
    )
    a, b, c = u[g, :3].transpose(1, 0, 2)
    vec = np.cross(b - a, c - a)
    require(np.min(np.linalg.norm(vec, axis=1)) > 1.0e-8, "Collapsed common panel")
    hull = ConvexHull(art.arrays(near)[0][:, :3]).equations
    escape = np.max(u[n:, :3] @ hull[:, :3].T + hull[:, 3])
    require(escape <= 1.0e-6, "Outside approved Fine spray hull")

    # Exact azimuth-averaged orthographic projected area at level eye for
    # triangles, including any overlap. Units of radius times height.
    def lateral(x, t):
        a, b, c = x[t, :3].transpose(1, 0, 2)
        return float(
            np.linalg.norm(np.cross(b - a, c - a)[:, :2], axis=1).sum() / np.pi
        )

    return {
        "triangles": [len(f), len(g)],
        "lateral": [lateral(v, f), lateral(u, g)],
        "max_escape": float(escape),
    }


def test_screens(data, chain, keep):
    doc, _, rows = data[:3]
    flags, pairs = guard.broad(rows, doc["origin"])
    counts = []
    for lod in [0, 1]:
        m = [item[lod] for item in chain]
        new, touch = guard.refine(flags, pairs, m, rows, doc["origin"])
        hits = np.any(list(new.values()), axis=0)
        extra = np.flatnonzero(hits & ~keep)
        counts.append(
            {
                "additional": extra.tolist(),
                "original": int((touch[:, 0] > 0).sum()),
                "trial": int((touch[:, 1] > 0).sum()),
            }
        )
        print(lod + 1, counts[-1], flush=True)
    return counts


def run():
    HOME.mkdir(parents=True, exist_ok=True)
    choices = selected()
    chain = models(choices)
    data = proof.assets()
    near, _ = fine.kit(data[4])
    stats = [
        [check(17 + i, j + 1, *pair, near[i][1]) for j, pair in enumerate(lods)]
        for i, lods in enumerate(chain)
    ]
    for lod in [0, 1]:
        print(
            "projected",
            lod,
            np.array([v[lod]["lateral"] for v in stats]).round(3).tolist(),
            flush=True,
        )
    report = {"forms": stats, "choices": choices, "widths": {}}
    render = bridge.studio()
    for width in [1002, 2150]:
        notes = span.check(render, choices, width)
        report["widths"][width] = notes
        for reach, d in notes.items():
            a = np.asarray(d["samples"])[:, 3:5].reshape(-1, 2, 2)
            print(width, reach, d["summary"], "area", a.sum(0).tolist(), flush=True)
    ledger = json.loads(art.kit.checked(fine.FOLDER / "rows.json", fine.LEDGER))
    held = {(name, i) for name, n, ids in ledger for i in ids}
    keep = np.array([(p["file"], i) in held for _, p in data[1] for i in range(p["n"])])
    require(keep.sum() == 951, "Changed exceptions")
    additions = test_screens(data, chain, keep)
    report["checks"] = additions
    for changes in additions:
        keep[np.asarray(changes["additional"], int)] = True
    report["retained"] = int(keep.sum())
    (HOME / "proof.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    (HOME / "rows.json").write_text(
        json.dumps(guard.manifest(data[1], keep), separators=(",", ":")) + "\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    run()
