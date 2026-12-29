"""Reviewed Hakone centre gaps, measured on the combined forward guide."""

import argparse
import json
from pathlib import Path

import numpy as np
from shapely.geometry import LineString

from integrations import dash_evidence, south_dashes
from touge import survey
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "routes/skyline.civil-dashes.json"
REVIEW = "c19ec2834f99924eacf6f653a6d05bc4590ccc65402476ac07fef29328d61d4d"


def _checked(data):
    rows = data["windows"]
    limits = [r["limits_m"] for r in rows]
    _require(
        south_dashes._sequences(limits) == 1 and south_dashes._digest(data) == REVIEW,
        "Changed Hakone dash register or station frame",
    )
    for row in rows:
        dash_evidence.validate(row["evidence"])
    return [(max(w[::2]), min(w[1::2])) for w in limits]


def extra_gaps() -> list[tuple[float, float]]:
    """The common photo and LP interiors. Only snap inward to complete rows."""
    return _checked(json.loads(REGISTER.read_bytes()))


def _candidates(profile):
    """Find complete transitions. A held return never defines an endpoint."""

    def runs(mask):
        return np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)

    laser = runs(profile["ratio"] <= 1.30)
    for i, j in runs(profile["photo"] < 19):
        if not 20 <= j - i <= 27:
            continue
        # On the 20 cm grid the two transitions may differ by at most 3 ticks.
        for k, end in laser[np.abs(laser - [i, j]).max(axis=1) <= 3]:
            if k < 1 or end == len(profile["ratio"]):
                continue
            w = np.round(profile["lo"] + np.array([i, j, k, end]) * 0.2, 1).tolist()
            try:
                dash_evidence.measure(profile, w)
            except ValueError:
                continue
            yield w


def _groups(limits):
    """Do not bridge a missed gap, even if later gaps resume the same cadence."""
    groups = []
    for w in sorted(limits):
        if not groups or not 8.75 <= w[0] - groups[-1][-1][0] <= 11.25:
            groups.append([])
        groups[-1].append(w)
    return [g for g in groups if len(g) >= 3]


def screen(folder, origin, register):
    """Reproduce the northern search. The approved register remains read-only."""
    with np.load(folder / "road.npz") as r:
        s, xy = r["s"], r["xy"]
    hits = []
    for project, frame, lo, hi in (
        ("nagao", "b2440c76e83af7a392cc", 430, 515),
        ("koji", register["source_frame"], 940, 4850),
    ):
        for start in range(lo, hi, 450):
            # Overlap for filtering and bright neighbours, assign by photo start.
            stop = min(start + 450, hi)
            a, b = start - 12, stop + 12
            route = LineString(xy[(s >= a - 1) & (s <= b + 1)])
            config = {
                "frame": register["frame"],
                "source_project": project,
                "source_frame": frame,
                "range_m": [a, b],
                "ortho": list(survey.tiles(route.buffer(2))),
            }
            _, profile = dash_evidence.profiles(folder, config, origin)
            hits.extend(
                w
                for w in _candidates(profile)
                if start <= w[0] < stop and lo <= min(w) and max(w) <= hi
            )
    _require(
        _groups(hits) == [[w["limits_m"] for w in register["windows"]]],
        "New or missing Hakone dash sequence, review before transfer",
    )
    return len(hits)


def replay(folder, *, full=False):
    """Recheck the saved contrasts, flags and positions against the local survey."""
    data = json.loads(REGISTER.read_bytes())
    gaps = _checked(data)
    with np.load(folder / "mesh.npz") as mesh:
        origin = mesh["origin"][:2]
    road, profile = dash_evidence.profiles(folder, data, origin)
    for row in data["windows"]:
        w = row["limits_m"]
        row["evidence"] = dash_evidence.measure(profile, w)
        trace = (road["s"] >= min(w)) & (road["s"] <= max(w))
        row["flagged_samples"] = int(road["flags"][trace].sum())
    _checked(data)
    result = {"inner_guide_m": gaps}
    if full:
        result["qualified_before_grouping"] = screen(folder, origin, data)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--survey", type=Path, default=ROOT / "data/processed/skyline")
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.survey, full=args.screen), indent=2))
