"""Compare broad predictions on credited Minami stills without assuming a matched camera."""

import shutil

import numpy as np
from PIL import Image, ImageDraw

from .clip import broad
from .panel_check import check
from .studio import (
    COLORS,
    FRAME,
    LABELS,
    MODELS,
    ROOT,
    digest,
    file_entry,
    models,
    parse,
    picture,
    publish,
    require,
    write,
)

RAW = ROOT / "data/raw/vegetation-video/minami-ride"
SOURCE = "https://www.youtube.com/watch?v=CvvTgq8tEio"
HASHES = {
    "3640": "438c7d6a19aeb15bbbaa19735af043e2c1abe0be6dd368c7bc28f4e329579862",
    "3644": "c29fabd2c5076955f42e03ca13ddb5fecc0857c255410ba87879fb0403b8ef25",
    "3645": "08f213aa964cd81fb2dc504edd9da1432f77a86af2a4f3d081ae3e3753c91da4",
    "3649": "91b0db294245ea89d93f6ff9367def9151c5945517d177f5653f7bc9b3464ad9",
    "3654": "f4875877e4439305a56ecb939a5133ecb6adf0faeb2458be06dbce5c6791738e",
}
# Inspection patches drawn on the visible 640 x 360 contact sheet before looking at predictions.
# All polygons describe appearance, not species, height, treatment date or measured geometry.
PATCHES = {
    "3640": (
        "Approach",
        [
            (
                "Left leafy bank",
                [(12, 190), (130, 207), (182, 237), (168, 282), (95, 344), (9, 347)],
            ),
            ("Short green edge", [(115, 351), (186, 298), (205, 290), (164, 347)]),
            (
                "Right shrubs",
                [(414, 229), (590, 220), (627, 272), (616, 301), (419, 263)],
            ),
            ("Asphalt", [(352, 292), (409, 294), (480, 342), (385, 340)]),
        ],
    ),
    "3644": (
        "Cut face",
        [
            (
                "Left leafy bank",
                [(8, 160), (120, 183), (184, 206), (140, 232), (105, 309), (10, 344)],
            ),
            (
                "Brown vertical face",
                [(131, 279), (183, 230), (204, 221), (187, 281), (134, 327)],
            ),
            ("Straw mat", [(183, 330), (220, 245), (288, 247), (247, 291), (205, 330)]),
            (
                "Short green edge",
                [(201, 349), (240, 302), (279, 271), (233, 326), (217, 348)],
            ),
            ("Asphalt", [(449, 294), (495, 292), (546, 334), (481, 339)]),
        ],
    ),
    "3645": (
        "Inside bend",
        [
            (
                "Straw mat",
                [(16, 339), (145, 249), (211, 254), (296, 271), (249, 339), (99, 349)],
            ),
            ("Brown vertical face", [(7, 226), (84, 220), (76, 279), (11, 306)]),
            ("Short green edge", [(272, 344), (325, 275), (337, 291), (291, 351)]),
            ("Asphalt", [(480, 282), (522, 298), (549, 341), (497, 321)]),
        ],
    ),
    "3649": (
        "Outside rail",
        [
            ("Far field", [(226, 227), (278, 231), (346, 248), (323, 256), (207, 235)]),
            ("Strip below rail", [(379, 307), (478, 327), (493, 345), (420, 328)]),
            ("Asphalt", [(120, 293), (218, 302), (272, 337), (179, 330)]),
        ],
    ),
    "3654": (
        "Reversal",
        [
            (
                "Left leafy bank",
                [(4, 116), (62, 148), (139, 180), (118, 206), (8, 250)],
            ),
            ("Short green edge", [(12, 277), (136, 213), (93, 251), (10, 306)]),
            (
                "Right shrubs",
                [(354, 190), (501, 191), (512, 268), (424, 244), (355, 214)],
            ),
            ("Asphalt", [(201, 232), (233, 251), (293, 340), (127, 334)]),
        ],
    ),
}


def patch_mask(points):
    a = np.array(points)
    require(
        a.ndim == 2
        and a.shape[1] == 2
        and len(a) >= 3
        and ((a >= 0) & (a < [640, 360])).all(),
        "Review polygon outside still",
    )
    mask = Image.new("L", (1920, 1080), 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in (a * 3).tolist()], fill=1)
    return np.asarray(mask) > 0


def statistics(roi, first, second):
    require(
        roi.shape == first.shape == second.shape and roi.dtype == bool and roi.any(),
        "Invalid study area",
    )
    a, b = first[roi], second[roi]
    valid, plants = broad(a, b)
    return {
        "n": len(a),
        "plants": int(plants.sum()),
        "other": int(valid.sum() - plants.sum()),
        "uncertain": int((~valid).sum()),
        "classes": [np.bincount(v, minlength=len(LABELS)).tolist() for v in (a, b)],
    }


def build(out):
    residuals = check()
    engines = models()
    entries = []
    for stamp, sha in HASHES.items():
        raw = RAW / (stamp + ".jpg")
        require(
            raw.is_file() and raw.resolve() == raw and digest(raw) == sha,
            "Unexpected or missing source " + stamp,
        )
        rgb = picture(raw)
        require(rgb.shape == (1080, 1920, 3), "Expected the registered 1080p player")
        # Leave the visible camera credit intact on the original. Exclude it from inference and scoring.
        stem = "minami-" + stamp
        name = stem + ".jpg"
        shutil.copyfile(raw, out / name)
        keep = np.ones((1080, 1920), bool)
        keep[967:, 1664:] = False
        rgb[~keep] = 0
        pred = parse(out, stem, rgb, engines)
        masks = []
        for key in ("b0", "b1"):
            with Image.open(out / pred[key]["file"]) as im:
                masks.append(np.array(im))
        good, plants = broad(*masks)
        agreed = np.where(good & keep, np.where(plants, 1, 2), 0)
        regions = []
        title, areas = PATCHES[stamp]
        for label, points in areas:
            roi = patch_mask(points)
            require(not (roi & ~keep).any(), "Patch covers excluded credit")
            regions.append(
                {"label": label, "points": points, **statistics(roi, *masks)}
            )
        seconds = int(stamp[:2]) * 60 + int(stamp[2:])
        entries.append(
            {
                "id": stem,
                "time": stamp[:2] + ":" + stamp[2:],
                "title": title,
                "seconds": seconds,
                "registered": False,
                "panels": residuals.get(stamp),
                "image": {"file": name, "sha": sha},
                "models": pred,
                "agreement": file_entry(out, stem + "-votes", agreed),
                "areas": regions,
                "summary": statistics(keep, *masks),
            }
        )
    write(
        out / "index.json",
        {
            "schema": 1,
            "frame": FRAME,
            "kind": "stills",
            "cases": entries,
            "models": MODELS,
            "labels": LABELS,
            "colors": COLORS,
            "credit": {
                "source": SOURCE,
                "creator": "Japan Riding, Food and Sightseeing",
                "title": "Hakone - Ashinoko Skyline Ride",
                "license": "CC BY",
                "terms": "https://creativecommons.org/licenses/by/4.0/",
                "date": "2026-12-29",
            },
        },
    )


if __name__ == "__main__":
    import sys

    publish(sys.argv[1], build)
