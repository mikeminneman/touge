"""Short-range render benchmark for a lighter set of common mid and far cards."""

import json

import numpy as np
from PIL import Image, ImageDraw

from integrations import sky_canopy as art
from integrations import sky_canopy_bridge as bridge
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_proof as proof
from integrations import sky_canopy_range as check
from integrations import sky_canopy_span as span
from integrations.growth_sites import require

HOME = art.HOME / "trim"


def run():
    HOME.mkdir(parents=True, exist_ok=True)
    render = bridge.studio()
    order = json.loads(render(span.FIT, 1048, config=0.74))
    choices = [
        {"size": 0.74, "which": ids[: 19 + (14 if i in (2, 3) else 12)]}
        for i, ids in enumerate(order)
    ]
    chain = check.models(choices)
    data = proof.assets()
    near, atlas = fine.kit(data[4])
    stats = [
        [check.check(17 + i, j + 1, *pair, near[i][1]) for j, pair in enumerate(lods)]
        for i, lods in enumerate(chain)
    ]
    report = {"forms": stats, "choices": choices, "widths": {}, "cameras": {}}
    for width in [1002, 2150]:
        notes = span.check(render, choices, width)
        report["widths"][width] = notes
        for reach, d in notes.items():
            print(width, reach, d["summary"], flush=True)
    ledger = json.loads(art.kit.checked(fine.FOLDER / "rows.json", fine.LEDGER))
    held = {(name, i) for name, n, ids in ledger for i in ids}
    keep = np.array([(p["file"], i) in held for _, p in data[1] for i in range(p["n"])])
    require(keep.sum() == 951, "Changed exceptions")
    report["checks"] = check.test_screens(data, chain, keep)
    require(
        not any(item["additional"] for item in report["checks"]),
        "New exception required",
    )
    # No registered tree expires within 300 m. This proof includes a capped
    # sample of LOD2. It deliberately excludes horizon, light and wind.
    ranges = np.array(data[0]["proposal"]["ranges"])
    n = sum(p["n"] for layer, p in data[1] if layer == "parent")
    require(np.all(ranges[data[2]["flags"][n:] >> 2, 1] > 300), "Shorter tree range")
    models = [[art.arrays(m) for m in pair] for pair in near]
    distant = [[[art.arrays(m) for m in pair] for pair in lods] for lods in chain]
    masks = fine.sampler(data[4], atlas)
    for view in [6, 0, 16, 4, 10, 15]:
        images, stats = proof.compare(data, models, keep, view, masks, distant)
        report["cameras"][view] = stats
        pair = Image.new("RGB", (2008, 605), (28, 32, 35))
        for j, frame in enumerate(images):
            pair.paste(frame, (1006 * j, 41))
            ImageDraw.Draw(pair).text(
                (1006 * j + 16, 7),
                f"{'Trim' if j else 'Control'}   /   {view}   /   CPU estimated mips through 300 m",
                font_size=19,
            )
        pair.save(HOME / f"{view}.png")
        print(view, stats, flush=True)
    (HOME / "proof.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    run()
