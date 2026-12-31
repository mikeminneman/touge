"""Reconstruct the original Minami study's withheld shapes for an independent ray replay."""

import csv
import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_source as src
from integrations import growth_audit_summit as peak
from touge.acr import _require
from touge.project import sha

TICKET = "46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc"
TRIAL = "7eb38461e02d328ca38bae7f1410b9407594bbb256e44c356344e614fb609fe1"
LEDGER = "3a59d713bab719050e56e1248c6b54ff2c6a181db400fb14f4a3faf1980d16f5"
ROOT = src.ROOT / "bend"


def replay():
    """Use the producer only to recover shapes missing from the exported 34."""
    from integrations import growth_habitat as h

    home = src.WORK / "growth"
    v4 = src.ROOT / "v4"
    _require(
        sha(home / "habitat/ledger.npz") == LEDGER
        and sha(home / "v4/ticket.json") == TICKET,
        "Changed Minami input",
    )
    controls = json.loads((src.ROOT / "v4.json").read_bytes())["audit"]
    _require(controls["ticket"] == TICKET, "Wrong control")
    refs = {}
    plants = np.fromfile(v4 / "declared.bin", "<f8").reshape(-1, 5)
    offset = 0
    for file in controls["plants"]["files"]:
        end = offset + file["count"]
        refs[file["layer"]] = plants[offset:end, :2]
        offset = end
    _require(len(plants) == offset == 991772, "Wrong V4 count")
    with np.load(home / "habitat/ledger.npz") as ledger:
        selected = (ledger["timed"] >= 11250) & (ledger["timed"] < 11275)
        ids = ledger["site"][selected]
        measured = ledger["measured"][selected]
        state = ledger["reason"][selected]
    series = {}
    with (
        np.load(home / "sites.npz") as original,
        np.load(home / "limits.npz") as margins,
        np.load(home / "weave/bank.npz") as bank,
    ):
        for k in (
            "xy",
            "terrain",
            "obs",
            "guide",
            "timed",
            "left",
            "habitat",
            "residual",
            "hard_m",
            "soft_m",
            "pavement_m",
        ):
            series[k] = np.concatenate(
                [(margins if k.endswith("_m") else original)[k], bank[k]]
            )[ids]
    use = series["left"]
    data = {k: v[use] for k, v in series.items()}
    parameters = h.candidates(data, measured[use], refs)
    rows, _ = h.banks.fit_banks(data, data, *parameters, ROOT / "sampler")
    _require(len(rows) == len(data["xy"]) == 122, "Lost bend candidates")
    source = rows["site"]
    return (
        rows,
        data["xy"][source],
        state[use][source],
        data["terrain"][source, 0],
        data["pavement_m"][source],
        data["timed"][source],
    )


def lake(rays, xy, radius, base, top):
    """Chord parameters in horizontal metres. Include every previous clear ray."""
    direction = rays[:, 1] - rays[:, 0]
    length = np.linalg.norm(direction[:, :2], axis=1)
    _require(np.all(length > 0), "Unknown lake vector")
    direction /= length[:, None]
    hits = []
    for p, r, low, high in zip(xy, radius + 0.25, base - 0.25, top + 0.25, strict=True):
        q = p - rays[:, 0, :2]
        side = abs(q[:, 0] * direction[:, 1] - q[:, 1] * direction[:, 0])
        along = np.einsum("ij,ij->i", q, direction[:, :2])
        half = np.sqrt(np.maximum(0, r * r - side * side))
        a, b = np.maximum(0, along - half), np.minimum(length, along + half)
        za = rays[:, 0, 2] + a * direction[:, 2]
        zb = rays[:, 0, 2] + b * direction[:, 2]
        hits.append(
            np.flatnonzero(
                (side <= r)
                & (a <= b)
                & (np.maximum(za, zb) >= low)
                & (np.minimum(za, zb) <= high)
            )
        )
    return hits


def scenario(rays, xy, radius, base, top):
    hits = lake(rays[69960:], xy, radius, base, top)
    i, *_ = peak.contacts(rays[:69960], xy, base, top, radius)
    protected = np.array(list(map(len, hits))) > 0
    summit = np.bincount(i, minlength=len(xy)) > 0
    counts = {
        "lake": int(protected.sum()),
        "summit": int(summit.sum()),
        "both": int((protected & summit).sum()),
        "neither": int((~protected & ~summit).sum()),
    }
    return hits, counts


def inspect():
    ROOT.mkdir(parents=True, exist_ok=True)
    _require(
        sha(src.SOURCE / "sight.bin") == peak.SIGHT_PIN, "Changed visibility sweep"
    )
    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)
    rows, xy, states, floor, edge, timed = replay()
    z = src.art_control.ORIGIN[2]
    hits, counts = scenario(rays, xy, rows["radius"], rows["low"] + z, rows["high"] + z)
    _require(
        np.array_equal(states == 12, np.array(list(map(len, hits))) > 0),
        "Lake hold replay drift",
    )
    registry = src.ROOT / "habitat"
    review = json.loads((registry / "review.json").read_bytes())
    _require(review["plants"]["files"][0]["sha256"] == TRIAL, "Wrong habitat trial")
    positions = np.fromfile(registry / "declared.bin", "<f8").reshape(-1, 5)
    survivors = states == 11
    dist, loc = cKDTree(positions[:, :2]).query(xy[survivors])
    expected = np.c_[
        xy, rows["pivot"] + z, rows["radius"], rows["high"] - rows["pivot"]
    ]
    _require(
        len(dist) == 34 and np.max(abs(positions[loc] - expected[survivors])) < 0.0001,
        "Restored hedge differs from issued controls",
    )
    axis = np.load(src.SOURCE / "axis.npy")
    near = cKDTree(axis[:, 3:5]).query(rays[69960:, 0, :2])[1]
    lost = np.unique(np.concatenate(hits))
    eyes = [
        {
            "timed_m_approx": float(axis[root, 2]),
            "rays": int((near[lost] == root).sum()),
            "roots": sum(int(np.any(near[item] == root)) for item in hits),
        }
        for root in np.unique(near[lost])
    ]
    with (ROOT / "held.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out)
        writer.writerow(
            (
                "timed_m",
                "edge_m",
                "east",
                "north",
                "radius",
                "upper",
                "lake_hits",
                "lake_ids",
            )
        )
        for i, row in enumerate(rows):
            writer.writerow(
                (
                    timed[i],
                    edge[i],
                    *xy[i],
                    row["radius"],
                    row["high"] + z,
                    len(hits[i]),
                    " ".join(map(str, hits[i])),
                )
            )
    widths = []
    for height, radius in (
        (1.5, 0.8),
        (1, 0.65),
        (0.75, 0.5),
        (0.5, 0.4),
        (0.35, 0.32),
        (0.18, 0.23),
    ):
        _, values = scenario(
            rays, xy, np.full(len(xy), radius), floor + z - 0.18, floor + z + height
        )
        widths.append({"height_m": height, "radius_m": radius, **values})
    result = {
        "control": TICKET,
        "candidates": len(rows),
        "summary": counts,
        "lake_eyes": eyes,
        "trials": widths,
        "warning": "Hypothetical cylinder dimensions. All original holds remain.",
    }
    (ROOT / "review.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    return result


def bank(folder):
    """Test the open diagonal bank seen from timed 11,310 looking left.

    Distances here are from the centreline. Test heights above the packed
    ground at the pivot, with a fixed bottom 18 cm below it.
    """
    from integrations import growth_audit_evidence as evidence

    ROOT.mkdir(exist_ok=True, parents=True)
    summary = json.loads((src.ROOT / f"{folder.name}.json").read_bytes())
    _require(sha(folder / "coverage.bin") == summary["coverage"], "Changed masks")
    _require(sha(src.SOURCE / "sight.bin") == peak.SIGHT_PIN, "Changed views")
    axis = np.load(src.SOURCE / "axis.npy")
    samples = np.fromfile(src.SOURCE / "samples.bin", "<f4").reshape(*evidence.SHAPE, 2)
    distance = np.linalg.norm(samples[:, 0] - axis[:, None, 3:5], axis=2)
    i, k = np.nonzero(
        ((axis[:, 2] >= 11325) & (axis[:, 2] < 11355))[:, None]
        & (distance >= 8)
        & (distance < 13)
    )
    key = (i, np.zeros_like(i), k)
    xy = samples[key].astype(float)
    soil = evidence.mapped(src.SOURCE / "surface.bin", evidence.SURFACE)[key]
    terrain = soil["z"].astype(float)
    signals = np.load(src.SOURCE / "evidence.npy", mmap_mode="r")[key]
    reach = evidence.mapped(folder / "coverage.bin", evidence.COVER)[key]
    cv = np.load(src.SOURCE / "civil.npy", mmap_mode="r")[key]
    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)
    front = np.logical_or.reduce(
        [peak.crossing(part)["first"] > 0 for part in ("road", "ground", "vista")]
    )
    review = signals["reason"] == 0
    empty = review & (reach["flags"] & 2 == 0)
    results = {
        "case": folder.name,
        "samples": len(xy),
        "review": int(review.sum()),
        "review_no_mask": int(empty.sum()),
        "trials": [],
    }
    with (ROOT / (folder.name + "-bank.csv")).open(
        "w", encoding="utf8", newline=""
    ) as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "guide",
                "timed",
                "distance_centre",
                "east",
                "north",
                "ground",
                "radius",
                "height",
                "initial",
                "mask",
                "civil_hold",
                "lake_hold",
                "summit_hold",
                "no_front",
            )
        )
        for height, radius in (
            (0.5, 0.4),
            (0.25, 0.4),
            (0.5, 0.25),
            (0.25, 0.25),
            (0.18, 0.20),
            (0.10, 0.15),
        ):
            widths = np.full(len(xy), radius)
            a, b, _, _ = peak.contacts(
                rays[:69960], xy, terrain - 0.18, terrain + height, widths
            )
            hits = lake(rays[69960:], xy, widths, terrain - 0.18, terrain + height)
            wet = np.array(list(map(len, hits))) > 0
            fuji = np.bincount(a, minlength=len(xy)) > 0
            open_sky = np.bincount(a[~front[b]], minlength=len(xy)) > 0
            civil = (cv["hard_m"] <= radius + (0.08 if height > 0.18 else 0.025)) | (
                (cv["soft_m"] <= radius + 0.1) & (height > 0.18)
            )
            strict = ~(civil | wet | fuji)
            alternative = ~(civil | wet | open_sky)
            results["trials"].append(
                {
                    "height": height,
                    "radius": radius,
                    "civil": int(civil.sum()),
                    "water": int(wet.sum()),
                    "fuji": int(fuji.sum()),
                    "no_front": int(open_sky.sum()),
                    "strict": int((review & strict).sum()),
                    "screened": int((review & alternative).sum()),
                    "empty_strict": int((empty & strict).sum()),
                    "empty_screened": int((empty & alternative).sum()),
                }
            )
            for n, point in enumerate(xy):
                w.writerow(
                    (
                        *axis[i[n], [0, 2]],
                        distance[i[n], k[n]],
                        *point,
                        terrain[n],
                        radius,
                        height,
                        evidence.REASONS[signals[n]["reason"]],
                        int(reach[n]["flags"] & 2 != 0),
                        int(civil[n]),
                        int(wet[n]),
                        int(fuji[n]),
                        int(open_sky[n]),
                    )
                )
    (ROOT / (folder.name + "-bank.json")).write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )
    return results


if __name__ == "__main__":
    import argparse

    from integrations.growth_audit import name

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank")
    arguments = parser.parse_args()
    print(bank(name(arguments.bank)) if arguments.bank else inspect())
