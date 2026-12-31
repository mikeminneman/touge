"""Link the final E proposal to width warnings and independent neighbour packets."""

import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import sector_e as e
from integrations.growth_sites import require
from touge import width
from touge.project import sha

ROAD = Path("data/processed/skyline/road.npz")
WARN = ROAD.with_name("width-audit.json")
D = e.ROOT.parent / "d/under/plants.jsonl"
D_PIN = "8390d882204fc86e563305c4839b4b6574e8cf63446f53bfd35608b40f60e74b"
PINS = {
    ROAD: "a9ea7158b9b7f76da808636f5d50a32c561fb68e5a55e68c2c9d8a6efee00593",
    WARN: "e9dcab33f48dcacf9d524bbdd29a2def6425c63a1f43bfd8b53248086fed4a89",
    D: D_PIN,
    e.ROOT
    / "plants.jsonl": "21f21c313ee6d745fbf9035bd647942d8e915740a5a617b68590035b53953c83",
    e.ROOT
    / "receipt.json": "7200044545761467edf28e7fc02b9e4d2fec7cc6f777ac5389f330f3679b1ca9",
    e.review.TIMING: e.review.PINS[e.review.TIMING],
}


def records(path):
    data = [json.loads(row) for row in path.read_bytes().splitlines()]
    return np.array([[a[2], -a[4], a[12]] for a in data], float)


def neighbour(u, v):
    """Enumerate all close pairs. The nearest pivot may miss a broader canopy."""
    require(len(u) > 0 and len(v) > 0, "Missing neighbour")
    left = cKDTree(u[:, :2])
    right = cKDTree(v[:, :2])
    nearest = float(left.query(v[:, :2])[0].min())
    # Every excluded pair has a larger edge gap than even the closest centres.
    limit = nearest + u[:, 2].max() + v[:, 2].max() + 0.01
    pairs = left.sparse_distance_matrix(right, limit, output_type="coo_matrix")
    margin = float((pairs.data - u[pairs.row, 2] - v[pairs.col, 2]).min())
    require(margin > 0.002, "Neighbour envelopes intersect")
    return {"min_root_distance_m": nearest, "min_edge_gap_m": margin}


def warnings(rows, arc, guide, link, timed):
    """Joined-road audit uses road arc. Convert through guide to timing."""
    notes = []
    held = np.zeros(len(timed), bool)
    require(
        np.all(np.diff(arc) > 0)
        and np.all(np.diff(guide) > 0)
        and np.all(np.diff(link, axis=0) > 0),
        "Non-monotone registration",
    )
    for row in rows:
        ab = row["start"], row["end"]
        require(arc[0] <= ab[0] <= ab[1] <= arc[-1] + 0.001, "Out-of-range warning")
        g = np.interp(ab, arc, guide)
        a, b = np.interp(g, *link.T)
        if b < e.review.START or a >= e.review.END:
            continue
        pick = (timed >= a) & (timed <= b)
        held |= pick
        notes.append(
            {
                "warning": row["reason"],
                "arc": list(ab),
                "guide": g.tolist(),
                "timed": [a, b],
                "proposed_centres": int(pick.sum()),
            }
        )
    return {
        "runs": notes,
        "reasons": Counter(n["warning"] for n in notes),
        "centres_in_warning": int(held.sum()),
    }


def audit():
    for p, h in PINS.items():
        e.review.check(p, h)
    book = json.loads(WARN.read_bytes())
    link = np.array(json.loads(e.review.TIMING.read_bytes())["samples"])
    plants = records(e.ROOT / "plants.jsonl")
    with np.load(e.ROOT / "sites.npz") as cache, np.load(ROAD) as road:
        require(
            np.allclose(cache["xy"], plants[:, :2], rtol=0, atol=1e-7),
            "Site packet mismatch",
        )
        require(
            np.allclose(cache["rows"]["radius"], plants[:, 2], rtol=0, atol=1e-7),
            "Radius mismatch",
        )
        require(
            book["summary"]["frame"] == width.frame_id(road) == e.review.FRAME,
            "Width warning mismatch",
        )
        timed = np.interp(cache["guide"], *link.T)
        require(
            np.allclose(timed, cache["timed"], rtol=0, atol=1e-7)
            and e.ownership(timed).all(),
            "Wrong timing",
        )
        doc = warnings(book["runs"], road["arc"], road["s"], link, timed)
    doc["D"] = neighbour(records(D), plants)
    doc["flags"] = (
        "Review only. No width, road surface, exclusion or warning was changed."
    )
    doc["sources"] = {p.as_posix(): h for p, h in PINS.items()}
    doc["sites"] = sha(e.ROOT / "sites.npz")
    (e.ROOT / "audit.json").write_text(
        json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf8"
    )
    print(doc["D"], doc["reasons"], doc["centres_in_warning"])


def check_packet(plants, payload):
    from scripts.growth_view import encode_patch

    size = e.guard.DTYPE.itemsize
    expected = Counter(encode_patch(row) for row in plants)
    actual = Counter(payload[i : i + size] for i in range(0, len(payload), size))
    require(
        bool(plants) and actual == expected,
        "Unexpected viewer transform or multiplicity",
    )


def viewer():
    folder = e.guard.PACKETS
    source = e.ROOT / "plants.jsonl"
    index = json.loads((folder / "lab-sectors.json").read_bytes())
    require(
        index["frame"] == e.review.FRAME and index["parent"] == e.guard.art.V9_SHA,
        "Changed registration",
    )
    [section] = [s for s in index["sections"] if s["name"] == "e"]
    require(section["sha256"] == sha(source) == PINS[source], "Mismatched E pass")
    require(
        sum(n for x, y, n in section["cells"]) == section["total"] == 5403,
        "Wrong number of roots",
    )
    raw = e.guard.packet(section["data"])
    check_packet([json.loads(row) for row in source.read_bytes().splitlines()], raw)
    print("Viewer records verified", section["total"], section["data"]["file"])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viewer", action="store_true")
    args = parser.parse_args()
    audit()
    if args.viewer:
        viewer()
