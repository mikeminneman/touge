"""Summarise matched local GL timers and camera costs. No game estimates."""

import json
import os
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge.project import sha

LOG = Path(".work/reviews/art-pass/skyline/review")
SITE = Path("site/generated/projects/skyline")
CANDIDATES = ("before", "lean", "detail", "route", "balanced", "roadside")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def distribution(values):
    a = np.asarray(values, dtype=float)
    require(
        a.ndim == 1 and len(a) > 0 and np.isfinite(a).all() and a.min() >= 0,
        "Missing or invalid timing",
    )
    return {
        k: round(float(v), 4)
        for k, v in zip(
            ("mean", "median", "p95", "p99", "max"),
            (a.mean(), *np.percentile(a, [50, 95, 99, 100])),
            strict=True,
        )
    }


def timing(data, passes=3):
    limits = data["tests"]
    count = data["frameCount"]
    entries = data["samples"]
    expected = Counter(
        (mode, j, a, i)
        for a, _, _ in limits
        for mode in CANDIDATES
        for j in range(passes)
        for i in range(count)
    )
    require(
        len({a for a, _, _ in limits}) == len(limits)
        and count > 0
        and passes >= 3
        and Counter((x["mode"], x["pass"], x["start"], x["i"]) for x in entries)
        == expected,
        "No paired timing set",
    )
    tables = {}
    for mode in CANDIDATES:
        r = [a for a in entries if a["mode"] == mode]
        require(
            all(x["gpu"] > 0 and (x["interval"] is None) == (x["i"] == 0) for x in r),
            "Missing GPU query or interval",
        )
        stats = {
            k: distribution([x[k] for x in r if x[k] is not None])
            for k in (
                "gpu",
                "submit",
                "interval",
                "calls",
                "ranges",
                "triangles",
                "brush",
                "shadow",
            )
        }
        stats["gpu_runs"] = [
            distribution([x["gpu"] for x in r if x["pass"] == j])["p95"]
            for j in range(passes)
        ]
        stats["over33"] = sum(a["gpu"] >= 33 for a in r)
        stats["worst"] = max(r, key=lambda x: x["gpu"])["start"]
        stats["frames"] = len(r)
        tables[mode] = stats
    # Each GPU timing is for the same submission geometry, camera and shadow updates.
    for key in ("calls", "triangles", "brush", "shadow"):
        require(
            all(v[key] == tables["before"][key] for v in tables.values()),
            "Mismatched camera workloads",
        )
    return tables


def cost(model, atlas, bank, toe):
    summary = model["summary"]
    total = sum(summary[k]["bytes"] for k in ("mixed", "rock"))
    texture = lambda k: model["tiles"][k]["bc1"]
    colors = texture("forest") + texture("straw")
    near = total + bank["bytes"]
    size = {k: atlas["textures"][str(k)]["bytes"] for k in [512, 1024]}
    return {
        "before": 0,
        "lean": near + texture("soil") + size[512] + bank["leaf"]["bytes"],
        "detail": near + colors + size[1024] + bank["leaf"]["bytes"],
        "route": near + colors + toe["bytes"],
        "balanced": near + texture("soil") + texture("straw") + size[512],
        "roadside": near + colors,
    }


def summary():
    browser = read(LOG / "motion-browser.json")
    data = read(LOG / "motion.json")
    model = read(SITE / "art-pass/index.json")
    atlas = read(SITE / "art-patches/balanced.json")
    bank = read(SITE / "art-bank/index.json")
    toe = read(SITE / "art-toe/98dddf837207f944/index.json")
    loads = read(LOG / "load.json")
    require(
        len(loads) == 6
        and browser["timer"]
        and browser["id"] == model["id"] == bank["ground"] == toe["ground"]
        and atlas["id"] == data["chart"]
        and data["width"] == 1280
        and data["height"] == 720
        and len(data["tests"]) == 10
        and data["frameCount"] == 32
        and data["msaa"] == 4,
        "Wrong comparison or drawing size",
    )
    timings = timing(data)
    costs = cost(model, atlas, bank, toe)
    cold = {}
    for key in ["raw", "deflate"]:
        subset = [a for a in loads if a["cost"]["transport"] == key]
        require(
            len(subset) == 3
            and all(
                a["id"] == browser["id"]
                and a["gpu"] == browser["gpu"]
                and a["cost"]["loaded"] == subset[0]["cost"]["loaded"]
                and all(
                    a["cost"][k] == browser["cost"][k]
                    for k in ("geometry", "texture", "instances", "msaa", "bc1")
                )
                for a in subset
            ),
            "Different local load controls",
        )
        cold[key] = {
            "bytes": subset[0]["cost"]["loaded"],
            "navigation_ms": distribution([a["time"] for a in subset]),
            "renderer_ms": distribution([a["ms"] for a in subset]),
        }
    return {
        "version": 1,
        "id": model["id"],
        "chart": atlas["id"],
        "bank": bank["id"],
        "browser": browser,
        "inputs": {
            file: sha(LOG / file)
            for file in ["motion.json", "motion-browser.json", "load.json"]
        },
        "views": data["tests"],
        "loads": cold,
        "timings": timings,
        "payload": costs,
    }


def publish():
    result = summary()
    folder = SITE / "art-cost"
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        output = Path(temp) / "new.json"
        output.write_bytes(
            json.dumps(result, indent=2, allow_nan=False).encode() + b"\n"
        )
        os.replace(output, folder / "index.json")
    for key, x in result["timings"].items():
        print(key, result["payload"][key], x["gpu"], x["gpu_runs"], x["over33"])


if __name__ == "__main__":
    publish()
