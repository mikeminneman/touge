"""Compare local studio passes, retaining hidden-vegetation controls and camera identities."""

from __future__ import annotations

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from .masks import COLORS, LABELS, MODELS, PRIVATE, ROOT, Parser, digest, require

PROJECT = ROOT / "site/generated/projects/skyline"
WEB = PROJECT / "brush/fieldmatch"
CONTROL = {
    "Minami": "50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354",
    "Nagao": "2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7",
}
FRAME = "a4d5ebe7fbf8424ccc68"
VIEWS = ("timed_m", "position_cm", "pitch", "yaw", "fov", "offset_m", "height", "turn")


def read(p):
    return json.loads(p.read_bytes())


def write(p, value):
    p.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        encoding="utf-8",
    )


def safe(key):
    require(
        isinstance(key, str) and re.fullmatch("[a-z][a-z0-9-]{0,36}", key),
        "Bad study name",
    )
    return key


def picture(file):
    with Image.open(file) as im:
        return np.array(im.convert("RGB"))


def delta(a, b):
    require(
        a.ndim == 3 and a.shape == b.shape and a.shape[-1] == 3, "Image size mismatch"
    )
    return np.max(np.abs(a.astype("i2") - b.astype("i2")), axis=2)


def footprint(on, off):
    return delta(on, off) > 12


def vegetation(m):
    return (m >= 1) & (m <= 3)


def scores(a, b, valid):
    """All counts refer to the same valid pixel population. Empty unions have no IoU."""
    require(
        a.shape == b.shape == valid.shape
        and all(x.dtype == bool for x in (a, b, valid)),
        "Wrong mask shape or type",
    )
    both = int((a & b & valid).sum())
    first = int((a & ~b & valid).sum())
    second = int((~a & b & valid).sum())
    union = first + second + both
    return {
        "valid": int(valid.sum()),
        "both": both,
        "onlyFirst": first,
        "onlySecond": second,
        "iou": round(both / union, 5) if union else None,
    }


def file_entry(out, stem, array, rgb=False):
    fn = stem + (".jpg" if rgb else ".png")
    f = out / fn
    im = Image.fromarray(array if rgb else array.astype("uint8"))
    im.save(f, quality=92, subsampling=0) if rgb else im.save(f)
    return {"file": fn, "sha": digest(f)}


def models():
    return {k: Parser(k) for k in MODELS}


def parse(out, stem, rgb, engines, truth=None):
    result = {}
    for key, engine in engines.items():
        m = engine.infer(rgb)
        data = file_entry(out, stem + "-" + key, m)
        data["pixels"] = np.bincount(m.ravel(), minlength=len(LABELS)).tolist()
        if truth is not None:
            data["score"] = scores(truth, vegetation(m), np.ones_like(truth))
        result[key] = data
    return result


def register(site, heights=False):
    brush = PRIVATE.parent
    if heights:
        require(site == "Minami", "No Nagao height control")
        folder = brush / "minami-height/studio"
        page = PROJECT / "brush/minami-height"
    else:
        folder = brush / "sward/v1" / site / "studio"
        page = PROJECT / "brush/groundcover" / site
    meta = read(page / "index.json")
    require(
        meta["control"] == CONTROL[site] and meta["engine"] == "5.6.1",
        "Control changed",
    )
    receipt = read(folder / "Study/report.json")
    require(
        meta["control"] == receipt["control"]
        and set(meta["cameras"]) == set(receipt["cameras"]),
        "Missing control camera",
    )
    for key, cam in meta["cameras"].items():
        require(all(cam[k] == receipt["cameras"][key][k] for k in VIEWS), "Pose drift")
    return folder / "Saved", meta["cameras"]


def pair(reg, key):
    saved, cameras = reg
    cam = cameras[safe(key)]
    images = []
    for side in ("before", "after"):
        link = saved / side / (key + ".png")
        require(digest(link) == cam["images"][side], "Unregistered UE pass")
        rgb = picture(link)
        bare = picture(link.with_name(key + "-bare.png"))
        require(
            rgb.shape == (1080, 1920, 3) and rgb.std() > 10, "Unexpected capture size"
        )
        mask = footprint(rgb, bare)
        require(int(mask.sum()) == cam["diff"][side], "Hidden-control drift")
        images.append((rgb, bare, mask))
    require(not (delta(images[0][1], images[1][1]) > 3).any(), "Background changed")
    return {k: cam[k] for k in VIEWS}, images


def study(site, key, reg, other, out, engines):
    pose, frames = pair(reg, key)
    options = {
        "original": frames[0],
        "height" if site == "Minami" else "cover": frames[1],
    }
    if other and key in other[1]:
        cmp, extra = pair(other, key)
        require(
            cmp == pose
            and np.array_equal(frames[0][0], extra[0][0])
            and np.array_equal(frames[0][1], extra[0][1]),
            "Two pilots disagree",
        )
        options["cover"] = extra[1]
    stem = site.lower() + "-" + key
    case = {"id": stem, "site": site, "camera": key, "pose": pose, "variants": {}}
    for name, (rgb, bare, mask) in options.items():
        prefix = stem + "-" + name
        case["variants"][name] = {
            "image": file_entry(out, prefix, rgb, True),
            "mask": file_entry(out, prefix + "-mask", mask),
            "count": int(mask.sum()),
            "score": scores(frames[0][2], mask, np.ones_like(mask)),
        }
    case["models"] = parse(out, stem, frames[0][0], engines, frames[0][2])
    return case


def photos(out, engines):
    entries = []
    for i, meta in enumerate(read(ROOT / "routes/hakone.references.json")["photos"]):
        raw = ROOT / "site/generated/references" / meta["file"]
        require(
            raw.parent == (ROOT / "site/generated/references")
            and digest(raw) == meta["sha256"],
            "Reference identity drift",
        )
        stem = "photo-" + str(i)
        with Image.open(raw) as original:
            im = original.convert("RGB")
            im.thumbnail((1600, 1080))
            rgb = np.array(im)
        entries.append(
            {
                "id": stem,
                "credit": {
                    k: meta[k]
                    for k in (
                        "title",
                        "creator",
                        "license",
                        "terms",
                        "source",
                        "sha256",
                    )
                },
                "image": file_entry(out, stem, rgb, True),
                "models": parse(out, stem, rgb, engines),
            }
        )
    return entries


def build(out):
    engines = models()
    cases = []
    full = register("Minami")
    for site, reg, other in [
        ("Minami", register("Minami", True), full),
        ("Nagao", register("Nagao"), None),
    ]:
        for key in reg[1]:
            case = study(site, key, reg, other, out, engines)
            cases.append(case)
            print(
                case["id"],
                [o["score"]["iou"] for o in case["models"].values()],
                flush=True,
            )
    require(len(cases) == 20, "Expected 20 original cameras")
    write(
        out / "index.json",
        {
            "schema": 1,
            "frame": FRAME,
            "models": MODELS,
            "colors": COLORS,
            "labels": LABELS,
            "cases": cases,
            "photos": photos(out, engines),
        },
    )


def publish(name, fn):
    dest = WEB / safe(name)
    require(
        not dest.exists() and dest.resolve() == dest, "Choose an unused output name"
    )
    WEB.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=PRIVATE) as td:
        out = Path(td) / "export"
        out.mkdir()
        fn(out)
        require((out / "index.json").is_file(), "Incomplete study")
        out.rename(dest)


if __name__ == "__main__":
    import sys

    publish(sys.argv[1], build)
