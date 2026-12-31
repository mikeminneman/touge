"""Add short ground cover to supported thin bands in a previous audit.

The input review only picks coarse areas to revisit. A separate randomised
metre grid, direct ground returns and independent, full-envelope tests decide
the roots. This pass uses the same contact and clearances as the base field.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_blend as blend
from integrations import growth_field as field
from integrations import growth_mix as mix
from integrations import growth_openings as oc
from integrations import growth_sites as sites
from integrations import growth_surface_tone as colour
from integrations import growth_weave as weave
from integrations.growth_sites import require
from integrations.growth_surface import HOME, open_surface
from touge import art_boundary
from touge.project import sha

OUT = HOME / "inset"
REPORT = HOME.parent / "growth-audit/v6-paired/intervals.csv"
SOURCE = "53187ce640b5a5182403bfa50753e359093858cd16b5285cf3f2ee9ebeb16415"
ALT = "b3a40a11eb254d409ca86746021e25e8bbcc8b9444ab53fef303b0daec80a72c"


def needs_growth(record):
    samples = int(record["samples"])
    signal = int(record["signal_low"]) + int(record["signal_mid"])
    if int(record["offset_min_m"]) >= 16 or signal < 4 or samples < 1:
        return False
    exposed = int(record["reference_seen_exposed"])
    thin = int(record["reference_seen_no_measured_low"])
    return exposed >= 4 or (thin > 0.33 * samples and exposed >= 1)


def windows():
    require(sha(REPORT) == SOURCE, "Unexpected driver reference")
    with REPORT.open(encoding="utf8") as stream:
        records = [r for r in csv.DictReader(stream) if needs_growth(r)]
    return [
        (
            float(r["from_guide_m"]),
            float(r["to_guide_m"]),
            r["side"] == "left",
            int(r["offset_min_m"]),
            int(r["offset_max_m"]),
        )
        for r in records
    ]


def guide_band(points, areas):
    """Select full neighbours before jittering. Preserve cross-block continuity."""
    guide = points["guide"]
    left = points["left"]
    d = points["pavement_m"]
    order = np.argsort(guide)
    s = guide[order]
    hit = np.zeros(len(d), bool)
    for a, b, side, lo, hi in areas:
        idx = order[np.searchsorted(s, a - 3) : np.searchsorted(s, b + 3)]
        hit[idx] |= (left[idx] == side) & (d[idx] > lo - 0.9) & (d[idx] < hi + 0.9)
    return hit


def parents():
    layers = blend.registered(HOME / "v6/ticket.json", colour.TICKET)["layers"]
    alt = HOME / "v6/optional.jsonl"
    require(sha(alt) == ALT, "Unknown optional register")
    p = {k["name"]: mix.positions(Path(k["file"])) for k in layers}
    p["optional"] = mix.positions(alt)
    return p


def probes():
    path = weave.OUT / "bank.npz"
    require(sha(path) == weave.BANK, "Changed ground study")
    with np.load(path) as bank:
        data = dict(bank)
    centres = data["xy"] + field.control.ORIGIN[:2]
    areas = windows()
    selected = guide_band(data, areas)
    # Also soften the hard contact at the bases of the main edge clumps.
    close = (data["pavement_m"] < 1.52) & (data["hard_m"] > 0.29)
    supported = data["obs"][:, 1:3].max(1) >= 2
    take = (
        (selected | close)
        & supported
        & ~np.isin(data["habitat"], ["managed", "unknown"])
    )
    print(
        "Inspection windows", len(areas), "survey metres", int(take.sum()), flush=True
    )
    base = np.floor(centres[take])
    offsets = np.indices((3, 3)).reshape(2, -1).T
    en = (3 * base[:, None] + offsets).reshape(-1, 2)
    phase = banks.hills.noise
    en = (en + 0.16 + 0.68 * np.c_[phase(en, 91), phase(en, 824)]) / 3
    return np.round(en - field.control.ORIGIN[:2], 5)


def gaps(xy, old):
    nearest = cKDTree(np.vstack(list(old.values()))).query(xy)[0]
    p = xy[nearest > 0.20]
    for keyset, r in (
        (("groves", "companions"), 0.45),
        (("floor", "verge", "skirt", "carpet", "mown", "lawn", "turf"), 0.385),
    ):
        p = p[cKDTree(np.vstack([old[k] for k in keyset])).query(p)[0] > r]
    return p


def survey(query, xy):
    grid, obs = sites.read_evidence()
    surface = query(xy, full=True)
    residual, signal = sites.observations(
        xy + field.control.ORIGIN[:2],
        surface[:, 0] + field.control.ORIGIN[2],
        grid,
        obs,
    )
    valid = (
        np.isfinite(surface).all(1)
        & (surface[:, 3] <= 2)
        & (np.linalg.norm(surface[:, 1:3], axis=1) < 1.06)
    )
    valid &= (
        (abs(residual) < 0.265) & (signal[:, 0] >= 4) & (signal[:, 1:3].max(1) >= 2)
    )
    xy = xy[valid]
    t = surface[valid]
    civil = weave.gl.load().query(xy)
    route = field.control.path()
    station = art_boundary.station(np.column_stack((xy, t[:, 0])), route)
    ref = field.control.WEB / "timing.json"
    require(
        sha(ref) == sites.TIMING and sha(field.gf.ZONES) == sites.brush_survey.MOE,
        "Wrong registration",
    )
    timed = np.interp(
        station.guide, *np.array(json.loads(ref.read_bytes())["samples"]).T
    )
    names = sites.brush_survey.labels(
        json.loads(field.gf.ZONES.read_bytes()), xy + field.control.ORIGIN[:2]
    )
    habitat = field.palette.habitat_groups(names)
    d = {
        "xy": xy,
        "habitat": habitat,
        "terrain": t,
        "obs": signal[valid],
        "residual": residual[valid],
        "guide": station.guide,
        "timed": timed,
        "left": station.left > 0,
        "hard_m": civil.hard_m,
        "soft_m": civil.soft_m,
        "pavement_m": civil.pavement_m,
    }
    allowed = field.eligible(d, civil.hard_m)[0] == 0
    allowed &= ~np.isin(habitat, ["managed", "unknown"]) & (station.distance < 30)
    allowed &= (civil.pavement_m > 0.34) & (civil.pavement_m < 17.5)
    return {key: value[allowed] for key, value in d.items()}


def tuft(data, idx, step):
    kind, _, _, yaw = weave.shape(data, idx, 1)
    xy = data["xy"][idx]
    noise = banks.hills.noise(xy * 9, 721)
    blade = 0.37 + 0.34 * noise
    yard = data["pavement_m"][idx]
    broad = (yard > 1.8) & (data["soft_m"][idx] > 0.59)
    leaf = (
        broad
        & (kind != "Straw")
        & (data["obs"][idx, 2] > 3)
        & (noise > 0.56)
        & (step == 0)
    )
    scale = np.where(leaf, 0.42 + 0.1 * noise, blade)
    width = np.where(leaf, 0.29, 0.31) + 0.13 * noise
    return (
        np.where(leaf, "Leaf", kind),
        width * (0.64 if step else 1.0),
        scale * (0.62 if step else 1.0),
        yaw + 0.91,
    )


def generate(output=OUT):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Private review directory only"
    )
    output.mkdir(exist_ok=False, parents=True)
    xy = gaps(probes(), parents())
    print("Between roots", len(xy), flush=True)
    kit = weave.models()
    with open_surface(directory=output / "sampler") as query:
        data = survey(query, xy)
        ids = np.arange(len(data["xy"]))
        print("Direct support", len(ids), flush=True)
        rows = np.concatenate(
            [
                weave.fit_group(query, kit, data, ids[i : i + 10000], distribution=tuft)
                for i in range(0, len(ids), 10000)
            ]
        )
    status = oc.classify(
        field.control.ORIGIN[2], data["xy"][rows["site"]], rows, *oc.registered_rays()
    )
    valid = np.flatnonzero(status < 2)
    p = data["xy"][rows["site"][valid]]
    rank = banks.hills.noise(p * 16, 338) + (status[valid] == 0)
    select = banks.select(
        p, np.maximum(rows["radius"][valid], 0.24), rank, spacing=0.62
    )
    index = valid[select]
    ready = rows[index]
    clear = oc.replay_lake(ready, data)
    ready = ready[clear]
    classes = status[index][clear]
    report = {
        "parent": colour.TICKET,
        "optional": ALT,
        "audit": SOURCE,
        "survey": len(ids),
        "classes": np.bincount(status, minlength=4).tolist(),
        "lake_recheck_held": int((~clear).sum()),
    }
    for key, take in (("inset", classes == 0), ("inset-held", classes == 1)):
        file = weave.save(key, data, ready[take], output)
        idx = ready["site"][take]
        bank = (
            (data["timed"][idx] >= 11325)
            & (data["timed"][idx] < 11355)
            & data["left"][idx]
        )
        report[key] = {"count": len(idx), "bend": int(bank.sum()), "sha256": sha(file)}
    mix.put(output / "report.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    generate(**vars(parser.parse_args()))
