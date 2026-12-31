"""Coverage accounting. Every metric uses the same points before and after."""

import csv
import itertools
import json
from pathlib import Path

import numpy as np

from integrations import growth_audit_civil as civil
from integrations import growth_audit_source as src
from integrations import growth_audit_stock as stock
from integrations.growth_audit_evidence import (
    COVER,
    REASONS,
    SHAPE,
    SURFACE,
    VIEW,
    mapped,
)
from touge.acr import _require
from touge.project import sha

BANDS = (0, 1, 4, 8, 16, 32)
SIDES = ("left", "right")
DISTANCES = (("near", 1), ("middle", 2), ("far", 4))
FILES = (
    "axis.npy",
    "axis.bin",
    "samples.bin",
    "mesh.bin",
    "surface.bin",
    "evidence.npy",
    "cards.bin",
    "alpha.bin",
    "radii.bin",
    "trees.bin",
    "cover.bin",
    "original.bin",
    "sight.bin",
    "civil.npy",
    "civil.json",
    "trial.npy",
)
FILES += ("stock.bin", "outer.bin", "outer-surface.bin")


def runs(bits, weights):
    """Half-open guide intervals, with the true length of the last station."""
    weights = np.asarray(weights, dtype=float)
    _require(
        len(bits) == len(weights) and np.all(weights > 0), "Invalid station lengths"
    )
    ids = np.flatnonzero(np.diff(np.r_[False, np.asarray(bits, dtype=bool), False]))
    x = np.r_[0, np.cumsum(weights)]
    return [(float(x[a]), float(x[b])) for a, b in ids.reshape(-1, 2)]


def tally(signal):
    """Reduce offset samples only. Keep every 1 m station and both sides."""
    return np.add.reduceat(
        np.asarray(signal, dtype=np.int16),
        np.array(BANDS[:-1]) * 2,
        axis=2,
        dtype=np.int16,
    )


def longest(a):
    return max(a, key=lambda r: r[1] - r[0], default=(0.0, 0.0))


def markers(surface, source, coverage, projection, trial, limits):
    """Conservative reach, masked geometry and drive visibility are distinct."""
    reach = coverage["flags"] & 1 != 0
    actual = coverage["flags"] & 2 != 0
    brush = coverage["flags"] & 4 != 0
    canopy = coverage["flags"] & 8 != 0
    trunk = coverage["flags"] & 16 != 0
    card = coverage["flags"] & 32 != 0
    review = source["reason"] == 0
    seen = projection["seen"] != 0
    exp = projection["exposed"] != 0
    clear = ~(reach | brush)
    candidate = trial == civil.TRIAL.index("candidate")
    _require(
        not (actual & ~card).any() and not (card & ~reach).any(), "Impossible footprint"
    )
    _require(
        np.array_equal(projection["seen"], projection["exposed"] | projection["plant"]),
        "Dropped visible sample",
    )
    result = {}

    def add(k, b):
        result[k] = tally(b)

    add("samples", np.ones_like(reach))
    add("masked", actual)
    add("hedge_radius", coverage["flags"] & 64 != 0)
    add("hedge_mask", coverage["flags"] & 128 != 0)
    add("mat_radius", coverage["flags"] & 2048 != 0)
    add("mat_mask", coverage["flags"] & 4096 != 0)
    add("susuki_mask", coverage["flags"] & 256 != 0)
    add("cards", card)
    add("grass_radius", reach)
    add("brush_radius", brush)
    add("canopy", canopy)
    add("trunk", trunk)
    add("without_low_envelope", clear)
    add("without_low_or_canopy", clear & ~canopy)
    add("under_canopy_only", clear & canopy)
    add("without_mask", ~actual)
    add("review_no_low", review & clear)
    add("review_no_mask", review & ~actual)
    add("review_seen", review & seen)
    add("review_seen_no_low", review & clear & seen)
    add("reference", candidate)
    add("reference_no_low", candidate & clear)
    add("reference_seen", candidate & seen)
    add("reference_seen_no_low", candidate & seen & clear)
    add("reference_seen_no_mask", candidate & seen & ~actual)
    add("reference_seen_exposed", candidate & seen & (projection["plant"] == 0))
    add("short_only", limits["kind"] == 1)
    add("civil_hold", limits["kind"] == 2)
    add("held_sight", trial == 4)
    add("seen", seen)
    add("seen_no_low", clear & seen)
    add("passed_blade", projection["plant"] != 0)
    add("exposed", exp)
    add("exposed_no_low", exp & clear)
    add("potentially_dense", coverage["grass_count"] >= 4)
    add("upper_grass", coverage["top"] >= 1.0)
    add("lower_grass", actual & (coverage["top"] < 0.35))
    add("no_plane", surface["slot"] == 0)
    add("no_survey", source["signals"] & 1 == 0)
    add("unknown_habitat", np.isin(source["habitat"], [0, 4]))
    add("drain_buffer", surface["flags"] & 4 != 0)
    add("cable_buffer", surface["flags"] & 8 != 0)
    add("held_event", source["protection"] & 1 != 0)
    add("measured_low", actual | (coverage["flags"] & 512 != 0))
    add("measured_canopy", coverage["flags"] & 1024 != 0)
    add(
        "reference_seen_no_measured_low",
        candidate & seen & ~actual & (coverage["flags"] & 512 == 0),
    )
    add("measured_bare", ~actual & (coverage["flags"] & 1536 == 0))
    add("held_hollow", source["protection"] & 2 != 0)
    add("held_cut", source["protection"] & 4 != 0)
    add("folded", source["protection"] & 8 != 0)
    for key, bit in (("signal_low", 4), ("signal_mid", 8), ("signal_high", 16)):
        eligible = review & (source["signals"] & bit != 0)
        add(key, eligible)
        add(key + "_gap", eligible & (clear if bit != 16 else ~canopy))
    for name, bit in DISTANCES:
        add(name + "_seen", projection["seen"] & bit != 0)
        add(name + "_blade", projection["plant"] & bit != 0)
        add(name + "_exposed", projection["exposed"] & bit != 0)
    for i, reason in enumerate(REASONS):
        add(reason, source["reason"] == i)
    _require(
        np.array_equal(sum(result[r] for r in REASONS), result["samples"])
        and np.array_equal(
            result["samples"], result["masked"] + result["without_mask"]
        ),
        "Samples dropped from accounting",
    )
    return result


def _groups(totals, axis):
    result = {}
    for i, side in enumerate(SIDES):
        result[side] = {}
        for j, (lo, hi) in enumerate(itertools.pairwise(BANDS)):
            band = f"{lo}-{hi}"
            report = {k: int(v[:, i, j].sum()) for k, v in totals.items()}
            full = totals["samples"][:, i, j]
            for label, condition in (
                ("no_low", totals["without_low_envelope"][:, i, j] == full),
                ("no_mask", totals["without_mask"][:, i, j] == full),
                (
                    "reference_no_low",
                    (totals["reference_seen"][:, i, j] > 0)
                    & (
                        totals["reference_seen_no_low"][:, i, j]
                        == totals["reference_seen"][:, i, j]
                    ),
                ),
                (
                    "reference_sparse",
                    (totals["reference_seen"][:, i, j] > 0)
                    & (
                        totals["reference_seen_no_low"][:, i, j] * 4
                        >= totals["reference_seen"][:, i, j] * 3
                    ),
                ),
                (
                    "seen_no_low",
                    (totals["review_seen_no_low"][:, i, j] > 0)
                    & (
                        totals["review_seen_no_low"][:, i, j]
                        == totals["review_seen"][:, i, j]
                    ),
                ),
            ):
                gaps = runs(condition, axis[:, 1])
                a, b = longest(gaps)
                report[label + "_runs"] = {
                    "count": len(gaps),
                    "metres": round(sum(y - x for x, y in gaps), 3),
                    "longest_m": round(b - a, 3),
                    "guide": [round(a, 3), round(b, 3)],
                }
            result[side][band] = report
    return result


def _intervals(folder, axis, totals):
    block = {
        k: np.add.reduceat(v, np.arange(0, len(v), 10), axis=0, dtype=np.int32)
        for k, v in totals.items()
    }
    times = np.interp(np.arange(0, len(axis), 10), axis[:, 0], axis[:, 2])
    path = folder / "intervals.csv"
    with path.open("w", newline="", encoding="utf8") as fd:
        w = csv.writer(fd)
        w.writerow(
            [
                "from_guide_m",
                "to_guide_m",
                "start_timed_m_approx",
                "side",
                "offset_min_m",
                "offset_max_m",
                *block,
            ]
        )
        stop = axis[:, 1].sum()
        for s, t in enumerate(times):
            for col, side in enumerate(SIDES):
                for i, (a, b) in enumerate(itertools.pairwise(BANDS)):
                    w.writerow(
                        [
                            10 * s,
                            round(min(stop, 10 * s + 10), 3),
                            round(t, 2),
                            side,
                            a,
                            b,
                            *(v[s, col, i] for v in block.values()),
                        ]
                    )
    with (folder / "station-gaps.csv").open("w", newline="", encoding="utf8") as fd:
        w = csv.writer(fd)
        w.writerow(
            [
                "side",
                "offset_min_m",
                "offset_max_m",
                "reason",
                "from_guide_m",
                "to_guide_m",
                "length_m",
            ]
        )
        for col, side in enumerate(SIDES):
            for i, (a, b) in enumerate(itertools.pairwise(BANDS)):
                for reason in (
                    "without_low_envelope",
                    "without_mask",
                    "review_no_low",
                    "reference_seen_no_low",
                    "reference_seen_exposed",
                ):
                    target = (
                        "review"
                        if reason == "review_no_low"
                        else "reference_seen"
                        if reason.startswith("reference_")
                        else "samples"
                    )
                    keep = (totals[reason][:, col, i] > 0) & (
                        totals[reason][:, col, i] == totals[target][:, col, i]
                    )
                    for x, y in runs(keep, axis[:, 1]):
                        w.writerow(
                            [
                                side,
                                a,
                                b,
                                reason,
                                round(x, 3),
                                round(y, 3),
                                round(y - x, 3),
                            ]
                        )
    return sha(path)


def summarize(folder: Path, **audit):
    source = src.SOURCE
    axis = np.load(source / "axis.npy")
    ground = mapped(source / "surface.bin", SURFACE)
    obs = np.load(source / "evidence.npy", mmap_mode="r")
    coverage = mapped(folder / "coverage.bin", COVER)
    eye = mapped(folder / "view.bin", VIEW)
    trial = np.load(source / "trial.npy", mmap_mode="r")
    limits = np.load(source / "civil.npy", mmap_mode="r")
    totals = markers(ground, obs, coverage, eye, trial, limits)
    summary = {k: int(v.sum()) for k, v in totals.items()}
    expected = int(np.prod(SHAPE))
    _require(summary["samples"] == expected, "Changing denominator")
    driver = np.loadtxt(folder / "drive.csv", delimiter=",", skiprows=1)
    _require(
        len(driver) == len(axis[::5])
        and np.max(abs(driver[:, 0] - axis[::5, 0])) < 0.001,
        "Missing drive station",
    )
    all_files = {key: sha(source / key) for key in FILES}
    drive = {
        "poses": len(driver),
        "frames_with_grass": int((driver[:, 3] > 0).sum()),
        "peak_mask_pixels": int(np.max(driver[:, 3])),
        "projected_mask_pixels": int(np.sum(driver[:, 3])),
        "pixels_in_front_of_road": int(np.sum(driver[:, 5])),
        "road_overlay_max_pixels": int(np.max(driver[:, 5])),
        "max_overlay_guide_m": float(driver[np.argmax(driver[:, 5]), 0]),
    }
    report = {
        "schema": 2,
        "grid": all_files,
        "intervals": _intervals(folder, axis, totals),
        "audit": audit,
        "verge": verge(folder, axis, coverage, eye, trial, limits),
        "outer": stock.report(folder),
        "issues": issues(axis, coverage, eye, trial, obs),
        "supported_issues": issues(axis, coverage, eye, trial, obs, measured=True),
        "guide_m": round(float(axis[:, 1].sum()), 6),
        "counts": summary,
        "bands": _groups(totals, axis),
        "drive": drive,
        "control": src.MESH,
        "label": folder.name,
        "coverage": sha(folder / "coverage.bin"),
        "view": sha(folder / "view.bin"),
        "caution": "Survey transect sample counts are not square metres. Camera tests omit game lighting, stock foliage silhouettes and LOD bias. Brush and canopy are envelopes, never opaque leaf coverage.",
    }
    if folder.name != "before":
        prior = json.loads((src.ROOT / "before.json").read_bytes())
        _require(
            prior["grid"] == all_files and prior["control"] == src.MESH,
            "Mismatched base registration",
        )
        other = mapped(src.ROOT / "before/coverage.bin", COVER)
        old_view = mapped(src.ROOT / "before/view.bin", VIEW)
        _require(
            np.array_equal(old_view["seen"], eye["seen"])
            and not ((other["flags"] & ~coverage["flags"]) != 0).any()
            and not ((old_view["plant"] & ~eye["plant"]) != 0).any()
            and np.all(coverage["grass_count"] >= other["grass_count"]),
            "Lost prior footprint or drive ray",
        )
        report["delta"] = {k: v - prior["counts"][k] for k, v in summary.items()}
    (src.ROOT / f"{folder.name}.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return report


def verge(folder, axis, coverage, eye, trial, limits):
    """Retain half-metre verge strips. A small isolated tuft cannot hide a long sparse run."""
    names = civil.labels()
    out = {}
    with (folder / "verge.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            (
                "guide_m",
                "timed_m",
                "side",
                "offset_m",
                "civil",
                "hard",
                "hard_m",
                "soft",
                "soft_m",
                "reference",
                "seen",
                "card_reach_count",
                "stock_low_or_brush",
                "canopy",
                "masked",
                "blade_seen",
                "exposed",
            )
        )
        for i, side in enumerate(SIDES):
            out[side] = {}
            for c in range(8):
                k = np.s_[:, i, c]
                v = coverage[k]
                a = eye[k]
                q = limits[k]
                flags = v["flags"]
                clear = flags & 5 == 0
                emit = flags & 2 != 0
                seen = a["seen"] != 0
                trial_keys = trial[k]
                eligible = (trial_keys == civil.TRIAL.index("candidate")) & seen
                gaps = runs(eligible & clear, axis[:, 1])
                first = sorted(gaps, key=lambda pair: pair[0] - pair[1])[:5]
                d = 0.25 + 0.5 * c
                out[side][str(d)] = {
                    "samples": len(flags),
                    "covered": int((~clear).sum()),
                    "masked": int(emit.sum()),
                    "civil": dict(
                        zip(
                            civil.CODES,
                            np.bincount(q["kind"], minlength=3).tolist(),
                            strict=True,
                        )
                    ),
                    "reference": dict(
                        zip(
                            civil.TRIAL,
                            np.bincount(trial_keys, minlength=6).tolist(),
                            strict=True,
                        )
                    ),
                    "reference_seen": int(eligible.sum()),
                    "reference_seen_no_low": int((eligible & clear).sum()),
                    "longest_guide_m": [[round(l, 3), round(h, 3)] for l, h in first],
                }
                for j in range(len(flags)):
                    writer.writerow(
                        (
                            round(axis[j, 0], 3),
                            round(axis[j, 2], 3),
                            side,
                            d,
                            civil.CODES[q[j]["kind"]],
                            names[q[j]["hard"]],
                            q[j]["hard_m"],
                            names[q[j]["soft"]],
                            q[j]["soft_m"],
                            civil.TRIAL[trial_keys[j]],
                            int(seen[j]),
                            v[j]["grass_count"],
                            int(flags[j] & 4 != 0),
                            int(flags[j] & 8 != 0),
                            int(emit[j]),
                            int(a[j]["plant"] != 0),
                            int(a[j]["exposed"] != 0),
                        )
                    )
    return out


def issues(axis, coverage, eye, trial, obs, *, measured=False):
    """Find exposed registered windows for review, without imputing missing samples."""
    result = {}
    for a, b in ((0, 2), (2, 8), (8, 16), (16, 32)):
        group = result[f"{a}-{b}"] = []
        for i, label in enumerate(SIDES):
            k = np.s_[:, i, 2 * a : 2 * b]
            flags = coverage["flags"][k]
            seen = eye["seen"][k] != 0
            eligible = seen & (trial[k] == 5)
            empty = (
                eligible
                & (flags & 5 == 0)
                & (flags & 512 == 0)
                & (eye["plant"][k] == 0)
            )
            evidence = empty & (obs["signals"][k] & 12 != 0)

            def rolling(mask):
                cumulative = np.r_[0, np.cumsum(mask.sum(1))]
                return cumulative[25:] - cumulative[:-25]

            gaps, supported, totals = map(rolling, (empty, evidence, eligible))
            primary, secondary = (supported, gaps) if measured else (gaps, supported)
            turn = np.flatnonzero(
                (axis[: len(gaps), 2] >= 0)
                & (axis[24:, 2] <= 13596.883)
                & (primary > 0)
            )
            local = []
            for n in turn[np.lexsort((turn, -secondary[turn], -primary[turn]))]:
                if any(abs(n - c) < 25 for c in local):
                    continue
                local.append(n)
                z = int(n)
                timed = max(0.0, round(float(axis[z, 2] - 8), 2))
                yaw = (-1 if i == 0 else 1) * (16 if b <= 8 else 32)
                group.append(
                    {
                        "guide": [z, z + 25],
                        "side": label,
                        "gap_samples": int(gaps[n]),
                        "gap_with_low_or_mid_returns": int(supported[n]),
                        "reference_seen": int(totals[n]),
                        "all_samples": 25 * 2 * (b - a),
                        "timed_m": round(float(axis[z + 12, 2]), 2),
                        "suggested_view": f"growth.html?m={timed}&yaw={yaw}&pitch=-7&mode=split&trees=1",
                    }
                )
                if len(local) == 5:
                    break
        order = ("gap_with_low_or_mid_returns", "gap_samples")
        if not measured:
            order = order[::-1]
        group.sort(key=lambda row: (-row[order[0]], -row[order[1]]))
    return result
