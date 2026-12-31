"""Check retained forks, stem and contact. Rerun both switch and route tests."""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull

from integrations import sky_canopy as art
from integrations import sky_canopy_bridge as bridge
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_proof as proof
from integrations import sky_canopy_transition as handoff
from integrations.growth_sites import require

HOME = art.HOME / "taper"
SCRIPT = Path("site/sky-canopy-taper.mjs")
PIN = "1c2a48550e15dcf7bc848d50f7ebef08e5876621092964a633381db6f1320e34"
IMPORT = 'import {canopyTaper} from "./site/sky-canopy-taper.mjs";\n'
TEST = IMPORT + bridge.CHECK.replace(
    "trial=assemble(s,chosen[s-17])", "trial=old"
).replace("j===1||j===3?", "j===1?").replace(
    "canopyFine(s),old", "canopyTaper(s),old"
).replace("range of [65,172]", "range of [65]")


def check(s, ref, variant):
    stats = art.validate(s, ref, variant)
    v, faces = art.arrays(ref)
    u, trial = art.arrays(variant)
    bark = v[:, 4] >= 0.75
    require(
        np.array_equal(faces, trial) and np.array_equal(v[bark], u[bark]),
        "Changed bark or topology",
    )
    eq = ConvexHull(v[:, :3]).equations
    delta = np.max(u[:, :3] @ eq[:, :3].T + eq[:, 3])
    require(delta < 1e-7, "Outside original crown hull")
    stats["max_escape"] = float(delta)
    return stats


def kit():
    art.kit.checked(SCRIPT, PIN)
    variants = json.loads(
        art.node(
            IMPORT + "console.log(JSON.stringify([17,18,19,20,21,22].map(canopyTaper)))"
        )
    )
    pairs = [[ref, t] for (ref, _), t in zip(art.meshes(), variants, strict=True)]
    report = [check(s, *pair) for s, pair in zip(art.SHAPES, pairs, strict=True)]
    return pairs, report


def run():
    HOME.mkdir(parents=True, exist_ok=True)
    data = proof.assets()
    _, atlas = fine.kit(data[4])
    pairs, forms = kit()
    ledger = json.loads(art.kit.checked(fine.FOLDER / "rows.json", fine.LEDGER))
    held = {(name, i) for name, n, ids in ledger for i in ids}
    keep = art.readback(
        data,
        np.array([(p["file"], i) in held for _, p in data[1] for i in range(p["n"])]),
    )
    require(keep.sum() == 951, "Expected Fine registrations")
    report = {
        "sha": PIN,
        "forms": forms,
        "ledger": fine.LEDGER,
        "switch": {},
        "cameras": {},
    }
    render = bridge.studio()
    for width in (1002, 2150):
        samples = [json.loads(line)[1:] for line in render(TEST, width).splitlines()]
        require(len(samples) == 144, "Missed branch angle")
        stats = handoff.metrics(samples)
        print(width, stats, flush=True)
        report["switch"][width] = {"summary": stats, "samples": samples}
    models = [[art.arrays(m) for m in pair] for pair in pairs]
    masks = fine.sampler(data[4], atlas)
    for view in (6, 0, 16, 4, 7, 9, 10, 15):
        images, stats = proof.compare(data, models, keep, view, masks)
        report["cameras"][view] = stats
        require(stats[0]["triangles"] == stats[1]["triangles"], "Added triangles")
        pair = Image.new("RGB", (2008, 605), (28, 32, 35))
        for j, frame in enumerate(images):
            pair.paste(frame, (1006 * j, 41))
            ImageDraw.Draw(pair).text(
                (1006 * j + 16, 7),
                f"{'Taper' if j else 'Control'}   /   {view}   /   CPU estimated mips",
                font_size=19,
            )
        pair.save(HOME / f"{view}.png")
    (HOME / "proof.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    run()
