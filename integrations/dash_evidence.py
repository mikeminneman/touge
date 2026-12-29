"""Revisit a pre-reviewed sequence of centre dashes against two survey channels."""

import re

import numpy as np
import scipy.ndimage as ndi

from touge import road, survey, width
from touge.acr import _require


def ortho_path(survey_dir, tile):
    """Resolve beside data/processed even when run from the private builder."""
    _require(re.fullmatch("[0-9A-Z]{8}", tile), "Invalid dash orthophoto sheet")
    raw = survey_dir.resolve().parents[1] / "raw" / "2019" / "LP" / "Ortho"
    return raw / tile[:2] / tile[2:4] / tile[4:6] / (tile + ".zip")


def profiles(survey_dir, config, origin):
    """Measure orthophoto and low-return LP contrast along the registered road."""
    with np.load(survey_dir / "road.npz") as src:
        r = {
            k: src[k]
            for k in ("xy", "arc", "s", "z", "bank", "crown", "single_lane", "flags")
        }
    section = config["source_project"]
    _require(re.fullmatch("[a-zA-Z0-9_-]+", section), "Invalid dash survey")
    src = survey_dir.parent / section
    with np.load(src / "road.npz") as part, np.load(survey_dir / "mesh.npz") as mesh:
        _require(
            width.frame_id(part) == config["source_frame"]
            and width.frame_id(r) == config["frame"]
            and np.array_equal(origin, mesh["origin"][:2]),
            "Stale dash survey",
        )
    lo, hi = config["range_m"]
    _require(
        0 <= lo < hi < r["s"][-1]
        and hi - lo < 500
        and not any(lo < b and hi > a for a, b in r["single_lane"]),
        "Unsupported dash range or single-lane channel",
    )
    station = np.arange(round(lo * 5), round(hi * 5)) * 0.2

    def at(values):
        return np.stack([np.interp(station, r["s"], v) for v in values.T], 1)

    xy, normal = at(r["xy"]), at(road.frame(r["xy"])[1])
    lateral = np.arange(-14, 15) * 0.1
    photos = [ortho_path(survey_dir, tile) for tile in config["ortho"]]
    pixels = survey.orthophoto(
        photos, xy[:, None] + normal[:, None] * lateral[None, :, None]
    ).astype(float)
    _require((pixels.max(2) > 0).all(), "Incomplete dash orthophoto")
    peak = pixels[:, abs(lateral) <= 0.65].mean(2).max(1)
    local = np.median(pixels[:, abs(lateral) > 0.78], axis=1).mean(1)
    photo = ndi.gaussian_filter1d(peak - local, 1)

    with np.load(src / "cloud.npz") as cloud:
        p = cloud["p"]
        nearby = (
            (cloud["cls"] == 2)
            & (p[:, 0] >= xy[:, 0].min() - 5)
            & (p[:, 0] <= xy[:, 0].max() + 5)
        )
        nearby &= (p[:, 1] >= xy[:, 1].min() - 5) & (p[:, 1] <= xy[:, 1].max() + 5)
        intensity = cloud["intensity"][nearby].astype(float)
        p = p[nearby]
    i, ds, offset = road.project(r["xy"], p)
    height = (
        r["z"][i]
        + np.gradient(r["z"], r["arc"])[i] * ds
        + r["bank"][i] * offset
        + r["crown"][i] * offset**2
    )
    s = r["s"][i] + ds
    row = np.rint(s * 5).astype(int) - round(lo * 5)
    eligible = (
        (row >= 0)
        & (row < len(station))
        & (abs(ds) <= 0.37)
        & (abs(height - p[:, 2]) < 0.13)
    )
    test = road.holdout(p)
    core = abs(offset) <= 0.23

    def channel(band):
        use = eligible & band & ~test
        n = np.bincount(row[use], minlength=len(station)).astype(float)
        total = np.bincount(row[use], weights=intensity[use], minlength=len(station))
        return ndi.gaussian_filter1d(total, 1.5) / np.maximum(
            0.01, ndi.gaussian_filter1d(n, 1.5)
        ), ndi.convolve1d(n, np.ones(7))

    side, n_side = channel((abs(offset) > 0.78) & (abs(offset) < 1.42))
    centre, n_centre = channel(core)
    held = eligible & test & core
    return r, {
        "lo": lo,
        "photo": photo,
        "ratio": centre / np.maximum(1, side),
        "observed": (n_centre >= 3) & (n_side >= 10) & (side > 0),
        "held_s": s[held],
        "held_ratio": intensity[held] / np.maximum(1, side[row[held]]),
    }


def measure(profile, limits):
    """Require both bright neighbours, supported asphalt and repeat LP evidence."""
    a, b, x, y = limits
    _require(
        3.8 <= b - a <= 5.5
        and max(abs(a - x), abs(b - y)) <= 0.61
        and min(b, y) - max(a, x) >= 4,
        "Uncertain dash endpoints",
    )
    ticks = np.rint((np.array(limits) - profile["lo"]) * 5).astype(int)
    i, j, k, l = ticks
    photo = profile["photo"]
    ratio = profile["ratio"]
    _require(
        i >= 22
        and np.allclose(profile["lo"] + ticks * 0.2, limits, atol=0.00001, rtol=0)
        and j + 22 < len(photo)
        and profile["observed"][i - 20 : j + 20].all()
        and min(photo[i - 1], photo[j]) >= 19
        and photo[i:j].max() < 19
        and min(ratio[k - 1], ratio[l]) > 1.30
        and ratio[k:l].max() <= 1.30,
        "Missing ground or changed dash contrast",
    )

    def section(start, end):
        s = profile["held_s"]
        use = (s >= (profile["lo"] + start * 0.2)) & (s < (profile["lo"] + end * 0.2))
        _require(use.sum() >= 4, "Insufficient held dash returns")
        return {
            "photo": float(np.median(photo[start:end])),
            "intensity": float(np.median(ratio[start:end])),
            "held": float(np.median(profile["held_ratio"][use])),
            "held_points": int(use.sum()),
        }

    first, gap, last = (
        section(i - 22, i - 3),
        section(i + 3, j - 3),
        section(j + 3, j + 22),
    )
    result = {"before": first, "gap": gap, "after": last}
    validate(result)
    return result


def validate(evidence):
    first, gap, last = (evidence[k] for k in ("before", "gap", "after"))
    _require(
        min(m["held_points"] for m in (first, gap, last)) >= 4
        and all(
            m["photo"] >= 24 and m["intensity"] >= 1.35 and m["held"] >= 1.25
            for m in (first, last)
        )
        and gap["photo"] <= 13
        and 0.75 <= gap["intensity"] <= 1.2
        and 0.75 <= gap["held"] <= 1.22,
        "Unsupported dash or conflicting held intensity",
    )
