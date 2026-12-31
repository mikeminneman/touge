"""Guard the separate curved leaf atlas option without editing V4 or the base."""

import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import sky_canopy as art
from integrations import sky_canopy_guard as guard
from integrations import sky_canopy_proof as proof
from integrations.growth_sites import require

FOLDER = art.HOME / "fine-screened"
MODULE = Path("site/sky-canopy-fine.mjs")
FINE = "d1f503e7a4b823d7c4dd383be086882ac44f755b686d9c985271d2bf6272d82e"
GEOMETRY = "e40c79171dd883cfde7fd2d1ec9f8acf1654ace550d9101ac6f73ad1d40b90c5"
LEAVES = "feb9bed2d0be172e64499e640dfe2d571d02166e5ed0da9e0204e7672315065a"
LEDGER = "f04ce204ceb7f941166c3b74e216ad29103bacd13d3ae3f1759b789de451fd51"
PREVIEW = r"""
import{canopyLeafPixels,canopyFine}from "./site/sky-canopy-fine.mjs";
const pack=Array.from({length:6},(_,i)=>canopyFine(17+i));
process.stdout.write(JSON.stringify(pack)+"\n");
process.stdout.write(Buffer.from(canopyLeafPixels()));
"""


def kit(base):
    require(
        base.shape == (1536, 1536, 4) and base.dtype == np.uint8,
        "Expected straight RGBA",
    )
    art.kit.checked(MODULE, FINE)
    art.kit.checked(Path("site/sky-canopy.mjs"), GEOMETRY)
    raw = art.node(PREVIEW)
    header, tex = raw.split(b"\n", 1)
    require(art.kit.sha(tex) == LEAVES, "Changed branchlet pixels")
    fine = json.loads(header)
    atlas = base.copy()
    atlas[:1152, :1152] = np.frombuffer(tex, "u1").reshape(1152, 1152, 4)
    meshes = art.meshes()
    for i, (pair, m) in enumerate(zip(meshes, fine, strict=True)):
        art.validate(i + 17, pair[0], m)
        pair[1] = m
    return meshes, atlas


def refine(data, meshes):
    doc, _, rows = data[:3]
    old = art.readback(data)
    flags, pairs = guard.broad(rows, doc["origin"])
    flags, touch = guard.refine(flags, pairs, meshes, rows, doc["origin"])
    holds = np.any(list(flags.values()), axis=0)
    print("added holds", np.flatnonzero(holds & ~old), "focus", touch[462], flush=True)
    mixed = art.readback(data, holds & ~old)
    require(mixed.sum() == 951 and not mixed[462], "Changed mixed selection")
    require(np.all(flags["summit"][mixed & ~old]), "Unexpected reason for new holds")
    return mixed, {k: int(v.sum()) for k, v in flags.items()}


def sampler(base, trial):
    """Approximate mip choice by the face's projected UV gradients.

    The CPU proxy chooses the nearest mip and texel. No browser anisotropy,
    alpha-to-coverage, filtering across levels, sun light or atmosphere.
    """
    mips = []
    sizes = [1536 >> i for i in range(10)] + [1]
    offsets = np.cumsum([0] + [s * s for s in sizes]).tolist()
    for image in (base, trial):
        scaled = Image.fromarray(image).convert("RGBa")
        for width in sizes:
            if width != 1536:
                scaled = scaled.resize((width, width), Image.Resampling.BOX)
            mips.append(np.asarray(scaled.convert("RGBA")).reshape(-1, 4))
    pixels = np.concatenate(mips)
    js = proof.renderer()
    js = js.replace("pos+1536*1536", f"pos+{len(pixels)}")
    js = js.replace(
        "function triangle",
        f"const sizes={json.dumps(sizes)},offsets={json.dumps(offsets)};\nfunction triangle",
    )
    js = js.replace(
        "if(l>r||t>s)return;",
        """
if(l>r||t>s)return;
let width=0,off=0;
if(slot>=100){
 const u1=b[3]-a[3],v1=b[4]-a[4],u2=c[3]-a[3],v2=c[4]-a[4];
 const dx=Math.hypot(u1*y2-u2*y1,v1*y2-v2*y1);
 const dy=Math.hypot(u2*x1-u1*x2,v2*x1-v1*x2);
 const lod=Math.min(10,Math.max(0,Math.round(Math.log2(1536*Math.max(dx,dy)/Math.abs(area)))));
 width=sizes[lod];off=offsets[lod]+(slot>=100000?offsets[11]:0);
}
let lookup=0;
""",
    ).replace("Math.floor(1536*z", "Math.floor(width*z")
    js = js.replace(
        "if(mask[ty*1536+tx]<86)continue;",
        "lookup=off+width*ty+tx;if(mask[lookup]<86)continue;",
    )
    js = js.replace("q*c[n]);", "q*c[n]);out[k+6]=lookup;")
    require("out[k+6]=lookup" in js and "width*ty" in js, "Changed CPU sampler")
    return js, pixels[:, 3].tobytes(), pixels


def receipt(folder, packets, keep, flags, models, rows):
    from integrations import sky_canopy_bins as bins

    ledger = guard.manifest(packets, keep)
    raw = (json.dumps(ledger, separators=(",", ":")) + "\n").encode()
    require(art.kit.sha(raw) == LEDGER, "Unexpected Fine substitution")
    previous = json.loads(art.kit.checked(art.HOME / "rows.json", art.LEDGER))
    held = {(file, i) for file, _, ids in previous for i in ids}
    current = {(file, i) for file, _, ids in ledger for i in ids}
    require(held < current and len(current - held) == 2, "Lost original hold")
    with (art.HOME / "holds.csv").open(newline="", encoding="utf8") as reader:
        reasons = {
            (row["packet"], int(row["row"])): row["reasons"]
            for row in csv.DictReader(reader)
        }
    require(reasons.keys() == held, "Missing legacy hold reason")
    (folder / "rows.json").write_bytes(raw)
    with (folder / "holds.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["packet", "row", "retained_because"])
        for key in sorted(current):
            writer.writerow(
                [*key, "v4-" + reasons[key] if key in held else "fine-summit"]
            )
    report = {
        "control": art.kit.V9_SHA,
        "variants": [GEOMETRY, FINE],
        "pixels": LEAVES,
        "v4": art.LEDGER,
        "fine": LEDGER,
        "kept": len(current),
        "added": sorted(current - held),
        "flags": flags,
        "forms": [art.validate(s, *m) for s, m in zip(art.SHAPES, models, strict=True)],
        "bins": bins.audit(ledger),
        "drive": guard.road_replay(rows, keep),
    }
    (folder / "screen.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    return report


def draw(views, folder=FOLDER):
    folder.mkdir(parents=True, exist_ok=True)
    data = proof.assets()
    models, atlas = kit(data[4])
    keep, flags = refine(data, models)
    print(receipt(folder, data[1], keep, flags, models, data[2]))
    models = [[art.arrays(m) for m in pair] for pair in models]
    masks = sampler(data[4], atlas)
    Image.fromarray(atlas).save(folder / "atlas.png")
    results = {}
    for view in views:
        pictures, stats = proof.compare(data, models, keep, view, masks)
        board = Image.new("RGB", (2008, 605), (28, 32, 35))
        from PIL import ImageDraw

        pen = ImageDraw.Draw(board)
        for j, image in enumerate(pictures):
            option = "Curved shoots" if j else "Control"
            board.paste(image, (1006 * j, 41))
            pen.text(
                (16 + 1006 * j, 7),
                f"{option}   /   Camera {view}    /    Estimated mip and terrain depth",
                font_size=19,
            )
        board.save(folder / f"{view}.png")
        results[view] = stats
        print(view, stats, flush=True)
    (folder / "summary.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )
    return results


if __name__ == "__main__":
    draw(range(18))
