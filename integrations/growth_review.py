"""Issue an immutable preview ticket and a separately labelled sightline study.

Hedge and low layers were fitted before the targeted civil lawns. Preserve
the verified lawn group and thin *only* later proposals within 24 cm.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_blend as blend
from integrations import growth_floor as floor
from integrations import growth_mix as mix
from integrations import growth_openings as openings
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

OUT = HOME / "v6"
LAWN = HOME.parent / "growth-limits/lawn"
LAWNS = {
    "lawn": "3b65218e1a6fa515a63b5093f7e19309f8a386bd7f4fbf2e6804d7d0c0861a6c",
    "lawn-nagao": "0bf2deed22f7a60f18d93b944678ca7981cb7ab76be32a70e3a8785d9a2abc00",
}
HEIGHTS = floor.SOURCES
LOW = {
    "floor": "8ceed6f69e8d0796cb4a26ae49943eeb5edd0f047f44ee60de76d104c4decef3",
    "shelter": "4ae3ec6d1d52fa0f777cb21c60fe60416397ba606f64b2aaacd9256637a2d20c",
}
SIDE = ("thickets", "shelter")


def verified(folder, key, pin):
    source = folder / f"{key}.jsonl"
    require(sha(source) == pin, "Unregistered contribution " + key)
    return source


def compose(output=OUT):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Private local review only"
    )
    doc = blend.registered(HOME / "v5/ticket.json", openings.V5)
    output.mkdir(parents=True, exist_ok=False)
    records = {}
    grass = {"mat": [70, 105]}
    places = []
    for key, pin in LAWNS.items():
        file = verified(LAWN, key, pin)
        doc["layers"].append(mix.layer(key, file, grass))
        xy = mix.positions(file)
        places.append(xy)
        records[key] = {"count": len(xy), "input": pin}
    reserve = cKDTree(np.vstack(places))
    materials = [(openings.OUT, HEIGHTS), (floor.OUT, LOW)]
    study = output / "optional.jsonl"
    with study.open("xb") as opt:
        for folder, pins in materials:
            for key, pin in pins.items():
                source = verified(folder, key, pin)
                keep = reserve.query(mix.positions(source))[0] > 0.24
                file = output / f"{key}.jsonl"
                count = mix.subset(source, file, keep)
                require(count > 0 and sha(source) == pin, "Lost an input layer")
                records[key] = {
                    "count": count,
                    "omitted": len(keep) - count,
                    "input": pin,
                    "sha256": sha(file),
                }
                if key in SIDE:
                    opt.write(file.read_bytes())
                else:
                    cull = {"hedge": [140, 205]} if key == "shortbank" else grass
                    doc["layers"].append(mix.layer(key, file, cull))
    ticket = output / "ticket.json"
    require(
        not set(SIDE).intersection(layer["name"] for layer in doc["layers"]),
        "Screened study reached strict ticket",
    )
    mix.put(ticket, doc)
    blend.registered(ticket, sha(ticket))
    record = {
        "reference": openings.V5,
        "layers": records,
        "ticket_sha256": sha(ticket),
        "study_sha256": sha(study),
        "study_rows": sum(records[k]["count"] for k in SIDE),
        "warnings": {"original_start": 748, "companions": 212, "lawn_nagao": 3216},
        "study_note": "Every optional row fails the legacy Fuji guard and is subject to a separate front-face check.",
    }
    mix.put(output / "review.json", record)
    print(record, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    compose(**vars(parser.parse_args()))
