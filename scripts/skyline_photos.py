"""Straighten FY2019 Ortho around the projected guide, including mesh gaps."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from touge import road, survey

PIXEL_M = 0.2
HALF_M = 18
TILE_PX = 1024
NORMAL_SIGMA_M = 8
DEST = Path("site/generated/skyline-photos")


def frame(line):
    """Keep every projected guide centre. Average only the viewing direction."""
    count = round(line.length / PIXEL_M)
    step = line.length / count
    xy = survey.stations(line, (np.arange(count) + 0.5) * step)
    _, normal = road.frame(road.smooth(xy, NORMAL_SIGMA_M / step))
    # Endpoints of each transverse line must advance along both neighbouring
    # tangents. This catches a fold anywhere across the ruled strip.
    tangent = normal[:, ::-1] * [1, -1]
    for side in (-HALF_M, HALF_M):
        advance = np.diff(xy + side * normal, axis=0)
        for direction in (tangent[1:], tangent[:-1]):
            if np.any((advance * direction).sum(axis=1) <= 0):
                raise ValueError("Ortho strip folds at a tight bend. Reduce its span.")
    return xy, normal


def strip(line):
    xy, normal = frame(line)
    # Increasing stations point right. The driver's left is at the top.
    offsets = HALF_M - PIXEL_M * (np.arange(round(2 * HALF_M / PIXEL_M)) + 0.5)
    rgb = np.empty((len(xy), len(offsets), 3), dtype=np.uint8)
    assigned = np.zeros(rgb.shape[:2], dtype=bool)
    sources = []
    for code, box in survey.tiles(line.buffer(35)).items():
        path = survey.fetch(code, "Ortho")
        x0, y0, x1, y1 = box.bounds
        columns = np.flatnonzero(
            (
                (xy >= [x0 - HALF_M, y0 - HALF_M]) & (xy <= [x1 + HALF_M, y1 + HALF_M])
            ).all(1)
        )
        points = xy[columns, None] + normal[columns, None] * offsets[None, :, None]
        x, y = points.transpose(2, 0, 1)
        col, row = np.nonzero((x >= x0) & (x < x1) & (y > y0) & (y <= y1))
        sources.append({"sheet": code, "pixels": len(col)})
        if not len(col):
            continue
        dest = columns[col], row
        if assigned[dest].any():
            raise ValueError("Overlapping Ortho sheet assignments")
        rgb[dest] = survey.orthophoto([path], points[col, row])
        assigned[dest] = True
    if not assigned.all():
        raise ValueError("Ortho sheets do not cover every strip pixel")
    return rgb, sources


def export(guide, output):
    line = survey.route(guide)
    feature = json.loads(guide.read_bytes())
    rgb, sources = strip(line)
    output.mkdir(parents=True, exist_ok=True)
    for index, col in enumerate(range(0, len(rgb), TILE_PX)):
        image = Image.fromarray(rgb[col : col + TILE_PX].transpose(1, 0, 2))
        image.save(output / f"{index}.webp", lossless=True, method=2)
    black = int((~rgb.any(axis=2)).sum())
    metadata = {
        "version": 1,
        "coordinates": feature.get("geometry", feature)["coordinates"],
        "guide_m": line.length,
        "width_px": len(rgb),
        "height_px": rgb.shape[1],
        "span_m": 2 * HALF_M,
        "tile_px": TILE_PX,
        "black_pixels": black,
        "method": (
            "FY2019 LP Ortho. Nearest source pixel at each guide station in EPSG:6676. "
            f"Viewing normals use a {NORMAL_SIGMA_M} m Gaussian. Left side at top. "
            "Straightening distorts the outside and inside of bends."
        ),
        "sources": sources,
        "credit": (
            "出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）via AIGID, CC BY 4.0 "
            "https://creativecommons.org/licenses/by/4.0/ · Guide © OpenStreetMap contributors "
            "https://www.openstreetmap.org/copyright"
        ),
    }
    survey.write_json(output / "index.json", metadata)
    print(
        f"{line.length:.2f} m, {len(sources)} sheets in corridor, "
        f"{sum(s['pixels'] > 0 for s in sources)} sampled, "
        f"{len(rgb)} × {rgb.shape[1]} pixels, {black} black pixels"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guide", type=Path, default=Path("routes/skylines.geojson"))
    export(parser.parse_args().guide, DEST)
