"""Additive V9 Section A preview. Only private outputs below lab/sectors/a."""

import argparse
import json
from collections import Counter

import numpy as np

from integrations import growth_banks as banks
from integrations import growth_limits as gl
from integrations import growth_limits_turf as turf
from integrations import sector_a_check as check
from integrations import sector_a_evidence as source
from integrations import sector_a_fit as fit
from integrations import sector_a_review as review
from integrations import sector_a_survey as survey
from integrations import sector_a_views as views
from touge.acr import _require
from touge.project import sha


def pins(u):
    return {
        "frame": gl.FRAME,
        "source": survey.src.FILES,
        "sites": survey.field.SITE_PIN,
        "earlier_grid": source.sites.EVIDENCE,
        "sweep": review.PROOF,
        "cache": survey.PIN,
        "lp_sample": fit.PIN,
        "lp_sources": source.lawn.hills.av.SHEETS,
        "lp_tiles": u["codes"].tolist(),
        "ortho": {str(k): source.IMAGES[k] for k in u["sheets"]},
        "civil": gl.MANIFEST,
        "clearances": survey.tone.CLEARANCES,
        "mat": turf.KIT_PIN,
        "hedge": banks.KIT_PIN,
        "optional": check.OPTION_SHA,
        "axis": views.AXIS_PIN,
        "rays": turf.RAYS_PIN,
        "mesh": survey.field.MESH,
        "hollow": views.start.PINS[views.start.BENCH],
        "timing": views.start.PINS[views.start.TIMING],
    }


def report(d, u, rows, items, kit):
    i = rows["site"]
    t = d["timed"][i]
    by_side = []
    for m, side in survey.BINS:
        ids = survey.owner(t, d["left"][i], m, side)
        if ids.any():
            by_side.append(
                {
                    "m": m,
                    "side": side,
                    "n": int(ids.sum()),
                    "forms": dict(Counter(rows["role"][ids])),
                }
            )
    _require(sum(a["n"] for a in by_side) == len(rows), "Placement outside Section A")
    counts = dict(Counter(item[1] for item in items))
    cost = sum(n * np.array(kit[2][k]) for k, n in counts.items())
    return {
        "templates": counts,
        "instances": len(items),
        "by_shoulder": by_side,
        "stages_m": [t.min(), t.max()],
        "las_height_m": [min(x[3] for x in items), max(x[3] for x in items)],
        "triangles_all_visible": cost.tolist(),
        "packed_bytes": 36 * len(items),
        "registration": pins(u),
    }


def generate(folder):
    _require(
        folder.resolve().is_relative_to(survey.HOME.resolve()),
        "Only isolated Section A output",
    )
    path = folder / "plants.jsonl"
    receipt = folder / "receipt.json"
    _require(not path.exists() and not receipt.exists(), "Preserve reviewed output")
    folder.mkdir(exist_ok=True, parents=True)
    d, u, prior = fit.read()
    model = gl.load()
    kit = check.geometry()
    with turf.growth_surface.open_surface(directory=folder / "sampler") as query:
        _require(
            np.allclose(query(d["xy"], full=True), d["terrain"], atol=1e-6, rtol=0),
            "Changed base TIN",
        )
        high = fit.canopy(d, query, banks.models())
        low = fit.ground(d, query, *turf.geometry())
        all_rows = np.concatenate([high, low])
        print("Fitted tall and low", len(high), len(low), flush=True)
        valid = np.concatenate(
            [
                check.review(query, fit.records(d, group), kit)[0]
                for group in (high, low)
                if len(group)
            ]
        )
        allowed, counts, _ = views.visible(d, all_rows[valid], model)
        rows = fit.reduce_rows(d, allowed)
        print("Visible and thinned", len(allowed), len(rows), flush=True)
        data = b"".join(
            (json.dumps(x, separators=(",", ":"), allow_nan=False) + "\n").encode()
            for x in fit.records(d, rows)
        )
        items = [json.loads(line) for line in data.splitlines()]
        checks = check.confirm(d, u, prior, rows, items, query, kit)
        verified, final, margins = views.visible(d, rows, model)
        _require(len(verified) == len(rows), "Visibility replay failed")
    proof = report(d, u, rows, items, kit)
    proof.update(
        label="sector-a",
        bounds_timed_m=[0, survey.END],
        private_preview=True,
        notes=[
            "V9 and all prior placements retained. No package, collision, terrain, override or in-game change.",
            "Keep the Nagao hollow, left guide hold and turnout reserves. The existing warnings remain open.",
            "FY2019 return heights support a stand. Individual clumps, species choice and colour are procedural.",
            "Original static meshes only. Recheck any wind displacement, new models or changed bounds.",
        ],
        input_sites=len(d["xy"]),
        coarse_unallocated=int((u["cache"]["owner"] == 0).sum()),
        tall_screen=int(d["tall"].sum()),
        short_screen=int(d["short"].sum()),
        fitted_tall=len(high),
        fitted_low=len(low),
        failed_contact_or_packet=int((~valid).sum()),
        station_segments=len(views.screens()[1]),
        fuji_and_lake=turf.BATCHES,
        guide_stations_per_hull=views.road()[1] + 1,
        screening=counts,
        replay=final,
        clearance_m=margins,
        geometry=checks,
    )
    # Validate the entire record before either file can be consumed.
    json.dumps(proof, allow_nan=False)
    with path.open("xb") as out:
        out.write(data)
    proof["sha256"] = sha(path)
    with receipt.open("x", encoding="utf8", newline="\n") as out:
        json.dump(proof, out, indent=2, allow_nan=False)
        out.write("\n")
    print(proof["templates"], proof["sha256"], sha(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="")
    name = parser.parse_args().name
    _require(
        not name or name.isascii() and name.replace("-", "").isalnum(),
        "Invalid comparison name",
    )
    generate(survey.HOME / name)
