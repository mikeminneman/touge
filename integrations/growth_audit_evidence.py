"""Freeze denominator, geometric holds and airborne evidence independent of planting.

All records remain present in the primary count. The separate low, middle and
upper LP bands measure objects including non-plants. They cannot label species.
"""

from pathlib import Path

import numpy as np
import shapely as sh

from integrations import art_control, art_review, brush_survey, verge_sites
from integrations import growth_audit_source as src
from integrations import verge_corridor as corridor
from scripts import ground_survey as survey
from touge import ground_art, scenery
from touge.acr import _require
from touge.project import sha

EVIDENCE = "a7122e4ab7ba699456971e2cdb86a7df20cdeac5a664e8dab5a6fa85344973bc"
ZONES = Path(".work/brush-survey/data/processed/skylines/vegetation.geojson")
SURFACE = np.dtype(
    [
        ("z", "<f4"),
        ("lowest", "<f4"),
        ("grade", "<f4"),
        ("slot", "<i4"),
        ("flags", "<i4"),
    ]
)
COVER = np.dtype(
    [
        ("flags", "<i4"),
        ("grass_count", "<i4"),
        ("top", "<f4"),
        ("brush", "<f4"),
        ("tree", "<f4"),
    ]
)
VIEW = np.dtype([("seen", "<i4"), ("plant", "<i4"), ("exposed", "<i4")])
CLASSES = ("unresolved", "grass", "brush", "forest", "other")
REASONS = (
    "review",
    "road",
    "paving",
    "drain",
    "fixed",
    "cable",
    "event",
    "hollow",
    "cut_hold",
    "rock",
    "water",
    "ground_unknown",
    "ground_overlap",
    "survey_unknown",
    "height_conflict",
    "habitat_unknown",
    "habitat_other",
    "cross_section_overlap",
)
SHAPE = (14007, 2, 64)


def mapped(file, dtype):
    _require(
        file.stat().st_size == int(np.prod(SHAPE)) * dtype.itemsize,
        "Incorrect cell count",
    )
    return np.memmap(file, dtype, mode="r", shape=SHAPE)


def habitat():
    source = src.checked(ZONES, brush_survey.MOE)
    plants = source["features"]
    values = []
    for f in plants:
        label = f["properties"]["legend"]
        values.append(
            1
            if label in corridor.GRASS
            else 2
            if label in verge_sites.LOW_COVER
            else 3
            if label in corridor.WOOD
            else 4
        )
    polygons = [scenery._project(sh.geometry.shape(f["geometry"])) for f in plants]
    return sh.STRtree(polygons), np.array(values, dtype=np.uint8)


def decide(
    slot,
    flags,
    grade,
    overlap,
    off,
    hollow,
    cut,
    event,
    surveyed,
    aligned,
    habitat,
    aliased,
):
    """One prioritised reason plus raw independent layers in the cache."""
    out = np.zeros(len(slot), np.uint8)

    def mark(mask, reason):
        out[(out == 0) & mask] = REASONS.index(reason)

    mark((flags & 1 != 0) | (off <= 0.78), "road")
    mark(flags & 2 != 0, "paving")
    mark(flags & 4 != 0, "drain")
    mark(flags & 16 != 0, "fixed")
    mark(flags & 8 != 0, "cable")
    mark(event, "event")
    mark(hollow, "hollow")
    mark(cut, "cut_hold")
    mark((slot == 5) | (slot == 14) | (grade >= np.tan(np.deg2rad(55))), "rock")
    mark(flags & 64 != 0, "water")
    mark(slot == 0, "ground_unknown")
    mark(overlap, "ground_overlap")
    mark(aliased, "cross_section_overlap")
    mark(~surveyed, "survey_unknown")
    mark(~aligned, "height_conflict")
    mark(habitat == 0, "habitat_unknown")
    mark(habitat == 4, "habitat_other")
    return out


def classify():
    axis = np.load(src.SOURCE / "axis.npy")
    _, _, road, _, _, holds = art_review.bind()
    tree, classes = habitat()
    safety = sh.STRtree([s for shapes, _ in holds.values() for s in shapes])
    _require(all(margin == 2 for _, margin in holds.values()), "New reserved footprint")
    grid, data, receipt = survey.reopen(
        Path("data/processed"), "skyline", survey.folder("skyline")
    )
    _require(receipt["cache_sha256"] == EVIDENCE, "Changed survey grid")
    ground = mapped(src.SOURCE / "surface.bin", SURFACE).ravel()
    coords = np.fromfile(src.SOURCE / "samples.bin", "<f4").reshape(-1, 2)
    origin = np.array(art_control.ORIGIN)
    n = len(coords)
    result = np.zeros(
        n,
        dtype=[(name, "u1") for name in ["reason", "habitat", "signals", "protection"]],
    )
    for i in range(0, n, 65536):
        sl = slice(i, min(i + 65536, n))
        xy = coords[sl].astype(float)
        absolute = xy + origin[:2]
        sample = np.arange(sl.start, sl.stop)
        row = sample // 128
        guide = axis[row, 0]
        timed = axis[row, 2]
        offset = 0.25 + 0.5 * (sample % 64)
        left = sample % 128 < 64
        # On an inside bend an edge normal can cross another section. Keep the
        # address and mark uncertainty instead of moving it to the nearer bend.
        _, match, side, d = ground_art.project(road, absolute)
        aliased = (
            (abs(match - guide) > 8) | ((side > 0) != left) | (abs(d - offset) > 3)
        )
        obs = ground_art.sample(grid, data, absolute)
        delta = absolute - np.floor(absolute) - 0.5
        height = obs["height"] + delta[:, 0] * obs["u"] + delta[:, 1] * obs["v"]
        g = ground[sl]
        surveyed = obs["ok"]
        aligned = surveyed & (abs(height - g["z"]) <= 0.45) & (obs["rms"] < 0.2)
        low, mid, high = (obs[k] >= 3 for k in ("low", "middle", "upper"))
        habitat_code = np.zeros(len(g), np.uint8)
        a, b = tree.query(sh.points(absolute), predicate="within")
        habitat_code[a] = classes[b]
        habitat_code[np.bincount(a, minlength=len(g)) != 1] = 0
        event = np.zeros(len(g), bool)
        event[safety.query(sh.points(xy), predicate="dwithin", distance=2)[0]] = True
        hollow = (timed >= -15) & (timed <= 55)
        cut = left & np.logical_or.reduce(
            [
                (guide >= a - 3) & (guide <= b + 3)
                for a, b in ((1194, 1250), (6653, 6682), (6853, 6890))
            ]
        )
        overlap = g["z"] - g["lowest"] > 0.03
        result["reason"][sl] = decide(
            g["slot"],
            g["flags"],
            g["grade"],
            overlap,
            offset,
            hollow,
            cut,
            event,
            surveyed,
            aligned,
            habitat_code,
            aliased,
        )
        result["habitat"][sl] = habitat_code
        result["signals"][sl] = (
            surveyed | (aligned << 1) | (low << 2) | (mid << 3) | (high << 4)
        )
        result["protection"][sl] = event | (hollow << 1) | (cut << 2) | (aliased << 3)
    file = src.SOURCE / "evidence.npy"
    np.save(file, result.reshape(SHAPE))
    print(
        "reasons",
        dict(
            zip(
                REASONS,
                np.bincount(result["reason"], minlength=len(REASONS)).tolist(),
                strict=True,
            )
        ),
    )
    print("evidence", sha(file), flush=True)
