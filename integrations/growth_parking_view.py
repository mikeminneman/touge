"""Publish the two reviewed service-area material masks to the local viewer."""

import json
import math

from integrations import growth_limits as gl
from scripts import growth_view as gv
from touge.acr import _require

SOURCE = gv.WORK / "growth-limits/parking"
PIN = "37976d80ac215c7d7b0fadb9b5eb0ffeb50fd24bfafbc00d49aa5558b0f35ea1"
STATIONS = ("hakone", "minami")


def masks(folder, pin):
    """Verify both stations before publishing either of them."""
    doc = json.loads(gv.checked(folder / "parking.json", pin))
    _require(
        doc["frame"] == gl.FRAME
        and doc["mesh"] == gv.MESH
        and doc["slots"] == [1, 12]
        and doc["values"] == {"off": 0, "pavement": 128, "paint": 255}
        and set(doc["stations"]) == set(STATIONS),
        "Unregistered parking study",
    )
    grids = []
    for name in STATIONS:
        site = doc["stations"][name]
        size = [site["width"], site["height"]]
        origin = site["origin_xy"]
        _require(
            site["file"] == name + ".r8"
            and site["pixel_m"] == 0.1
            and len(origin) == 2
            and all(
                type(n) in (int, float) and math.isfinite(n) and abs(n) < 16384
                for n in origin
            )
            and all(type(n) is int and 0 < n <= 4096 for n in size),
            "Bad station projection",
        )
        raw = gv.checked(folder / (name + ".r8"), site["sha256"])
        _require(
            len(raw) == math.prod(size) and {0, 128} <= set(raw) <= {0, 128, 255},
            "Unexpected parking samples",
        )
        grids.append((origin, size, raw))
    (a, na, _), (b, nb, _) = grids
    _require(
        any(a[k] + na[k] * 0.1 <= b[k] or b[k] + nb[k] * 0.1 <= a[k] for k in (0, 1)),
        "Overlapping station masks",
    )
    return grids


def paint(station):
    """Project the centre of the surveyed [-.03, +.10] m strip into local EN."""
    origin = station["anchor_xy"]
    forward, left = station["forward_left"]
    lines = []
    for stroke in station["strokes"]:
        a, b = stroke["start_uv"], stroke["end_uv"]
        length = math.dist(a, b)
        _require(
            length > 0 and abs(length - stroke["length_m"]) < 1e-5,
            "Invalid paint segment",
        )
        dx = -0.035 * (b[1] - a[1]) / length
        dy = 0.035 * (b[0] - a[0]) / length
        lines.append(
            [
                round(origin[k] + (u + dx) * forward[k] + (v + dy) * left[k], 8)
                for u, v in (a, b)
                for k in (0, 1)
            ]
        )
    _require(len(lines) == 2, "Missing or extra parking stripe")
    return lines


def generate(*, manifests=gv.SITE):
    active = json.loads((manifests / "index.json").read_bytes())
    _require(active["frame"] == gl.FRAME and active["mesh"] == gv.MESH, "Stale preview")
    doc = {
        "frame": gl.FRAME,
        "mesh": gv.MESH,
        "cell": 0.1,
        "lines": paint(
            json.loads(gv.checked(SOURCE / "parking.json", PIN))["stations"]["minami"]
        ),
        "halfWidth": 0.065,
        "areas": [
            {"origin": origin, "size": size, "packet": gv.publish(raw, compress=True)}
            for origin, size, raw in masks(SOURCE, PIN)
        ],
    }
    tmp = gv.PRIVATE / "hardstanding.tmp"
    tmp.write_bytes(gv.encode(doc))
    tmp.replace(manifests / "hardstanding.json")
    return doc


if __name__ == "__main__":
    print(generate())
