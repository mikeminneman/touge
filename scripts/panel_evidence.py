"""Reproduce Touge's registered red panel measurements for the local dashboard."""

import argparse
import json
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from touge import road, width
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import vermilion
finally:
    sys.path.pop(0)

SURVEY = ROOT / "data/processed/skyline"
REGISTER = ROOT / "routes/skyline.vermilion.toml"
OUTPUT = ROOT / "site/generated/projects/skyline/panels"


def flag_rows(folder, fit, run):
    """Join every half-metre flag to its original named reasons, without interpolation."""
    part = folder.parent / run["project"]
    book = json.loads((part / "demo/width.json").read_bytes())
    a, b = run["review_m"]
    stations = np.arange(a, b + 0.25, 0.5)
    main = np.flatnonzero((fit["s"] >= a) & (fit["s"] <= b))
    with np.load(part / "road.npz") as src:
        ids = np.flatnonzero((src["s"] >= a) & (src["s"] <= b))
        _require(
            book["project"] == run["project"]
            and book["frame"] == run["frame"] == width.frame_id(src)
            and len(book["rows"]) == len(src["s"])
            and np.array_equal(src["s"][ids], stations)
            and np.array_equal(fit["s"][main], stations)
            and all(
                np.array_equal(fit[k][main], src[k][ids])
                for k in ("xy", "z", "bank", "crown", "flags")
            ),
            "Stale road review for panel run",
        )
        arc = src["arc"][ids]
    rows = []
    for ix, j, s in zip(ids, main, arc, strict=True):
        row = book["rows"][ix]
        tags = row["flags"]
        _require(
            abs(row["s"] - s) <= 0.000051
            and abs(row["z"] - fit["z"][j]) <= 0.0000051
            and isinstance(tags, list)
            and all(isinstance(f, str) and f.strip() for f in tags)
            and bool(tags) == bool(fit["flags"][j]),
            "Unregistered panel warning",
        )
        rows.append(tags)
    return rows


def context(fit, run, data, seed, record):
    """Express the measured samples in a common local tangent plane.

    Coordinates in the display arrays are integer mm, left then forward.
    The aerial grid remains sampled along the survey, so project both ends
    of each row. Preserve twice the red excess to avoid losing half levels.
    """
    axis = vermilion._axis(fit, seed)
    _require(
        vermilion._evidence(axis, data, seed, run) == record, "Changed panel context"
    )
    c, t, n = axis
    (shift, lean), _ = vermilion._fit(axis, data, seed)
    x, u, intensity, _, held = vermilion._local(data, axis, seed)
    lo, hi = run["lateral_m"]
    q = u - shift - lean * (x - 1.4)
    lane = (x >= lo) & (x <= hi) & ~held
    before = lane & (q >= -1.3) & (q < -0.8)
    after = lane & (q > 0.8) & (q <= 1.3)
    lp_base = max(intensity[before].mean(), intensity[after].mean())
    points = np.c_[
        np.rint(x * 1000), np.rint((u - shift) * 1000), intensity, held
    ].astype(int)
    a, b = run["guide_m"]
    station = np.arange(a * 5, b * 5) / 5
    use = abs(station - record["photo_m"]) <= 2.6
    s = station[use]
    delta = s - record["photo_m"]
    peak = np.flatnonzero(delta == 0)
    _require(len(peak) == 1 and 7 <= peak[0] < len(s) - 7, "Unregistered aerial peak")
    r, g, blue = data["rgb"][use].astype(int).transpose(2, 0, 1)
    excess = 2 * r - g - blue
    offsets = np.arange(-31, 32) * 0.1
    photo_lane = (offsets >= lo) & (offsets <= hi)
    score = excess[:, photo_lane].mean(1) / 2
    red_base = max(
        score[(delta >= -1.31) & (delta < -0.75)].mean(),
        score[(delta > 0.75) & (delta <= 1.31)].mean(),
    )

    def at(values):
        return np.stack([np.interp(s, fit["s"], v) for v in values.T], 1)

    base = at(fit["xy"]) - c - t * shift
    side = at(road.frame(fit["xy"])[1])
    ends = base[:, None] + side[:, None] * offsets[None, [0, -1], None]
    mm = np.rint(1000 * (ends @ np.stack((n, t), axis=1))).astype(int)
    _require(
        lp_base > 0 and np.isfinite(red_base) and np.all(mm[:, 1, 0] > mm[:, 0, 0]),
        "Invalid panel source orientation or background",
    )
    return {
        "points": points.tolist(),
        "lp_base": round(float(lp_base), 5),
        "red_base": round(float(red_base), 5),
        "peak": int(peak[0]),
        "photo": [
            [*pair.ravel().tolist(), values.tolist()]
            for pair, values in zip(mm, excess, strict=True)
        ],
    }


def generate(folder=SURVEY, register=REGISTER):
    """Rerun the production survey and require its exact evidence digest."""
    cfg = tomllib.loads(register.read_text(encoding="utf8"))
    _require(
        cfg["stage"] == "skyline" and cfg["credit"].strip(),
        "Expected credited Skyline survey",
    )
    with np.load(folder / "mesh.npz") as mesh:
        origin = mesh["origin"][:2]
    proof = vermilion._survey(folder, cfg, origin)
    _require(
        vermilion._digest(proof) == cfg["evidence_sha256"]
        and len(proof["panels"]) == sum(r["count"] for r in cfg["run"]),
        "Changed panel evidence",
    )
    with np.load(folder / "road.npz") as f:
        fit = {k: f[k] for k in ("s", "arc", "xy", "z", "bank", "crown", "flags")}
    _require(width.frame_id(fit) == cfg["frame"], "Wrong panel survey frame")
    runs = []
    start = 0
    for run in cfg["run"]:
        flags = flag_rows(folder, fit, run)
        data = vermilion._observations(folder, fit, run)
        seeds = vermilion._centres(data, run)
        panels = proof["panels"][start : start + run["count"]]
        # Keep the detector records intact. Context supports inspection only.
        records = [
            {**row, "context": context(fit, run, data, seed, row)}
            for row, seed in zip(panels, seeds, strict=True)
        ]
        runs.append(
            {k: run[k] for k in ("project", "frame", "review_m", "lateral_m", "ortho")}
            | {"flags": flags, "panels": records}
        )
        start += len(records)
    _require(
        sum(len(r["flags"]) for r in runs) == proof["samples"]
        and sum(bool(tags) for r in runs for tags in r["flags"])
        == proof["flagged_samples"],
        "Lost survey flags in panel review",
    )
    return {
        "schema": 1,
        "project": cfg["stage"],
        "frame": cfg["frame"],
        "evidence_sha256": cfg["evidence_sha256"],
        "binary_sha256": cfg["binary_sha256"],
        "credit": cfg["credit"],
        "warning": vermilion.WARNING,
        "samples": proof["samples"],
        "flagged_samples": proof["flagged_samples"],
        "route_flags_sha256": proof["route_flags_sha256"],
        "runs": runs,
    }


def write(doc, output):
    content = json.dumps(
        doc, allow_nan=False, ensure_ascii=False, separators=(",", ":")
    ).encode("utf8")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp) / "index.json"
        path.write_bytes(content)
        path.replace(output / "index.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--survey", type=Path, default=SURVEY, help="Linked processed survey folder"
    )
    p.add_argument(
        "--register", type=Path, default=REGISTER, help="Reviewed vermilion TOML"
    )
    p.add_argument(
        "--output", type=Path, default=OUTPUT, help="Local generated panels directory"
    )
    args = p.parse_args()
    doc = generate(args.survey, args.register)
    write(doc, args.output)
    count = sum(len(r["panels"]) for r in doc["runs"])
    print(
        f"{count} panels, {doc['flagged_samples']}/{doc['samples']} flagged road rows retained"
    )


if __name__ == "__main__":
    main()
