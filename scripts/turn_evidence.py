"""Recount the Kojiri markings from local flight and vehicle surveys."""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
import shapely as sh

from integrations import apron, slip_road
from scripts.extract_mms import records
from touge import project, survey
from touge.acr import _require

STEP = 0.04
LOW = np.array([-28.0, -12.0])
HIGH = np.array([20.0, 50.0])
WIDTH, HEIGHT = np.rint((HIGH - LOW) / STEP).astype(int)
FLIGHTS = (143, 144, 145)


def _archives(group, pins):
    for tile, digest in pins.items():
        _require(re.fullmatch(r"08MF80[34][89]", tile), "Unexpected Kojiri tile")
        path = apron.ROOT / "data/raw/2019" / group / "08/MF/80" / (tile + ".zip")
        _require(project.sha(path) == digest, "Unregistered survey archive")
        yield path


def _bounds(at, axes):
    corner = (
        np.array([[u, v] for u in (LOW[0], HIGH[0]) for v in (LOW[1], HIGH[1])]) @ axes
        + at
    )
    return np.array([corner.min(0), corner.max(0)])


def _mobile(pins, at, axes):
    bounds = _bounds(at, axes)
    for archive in _archives("MMS/Ground", pins):
        for head, row in records(archive, archive.stat().st_size, False):
            box = (bounds - head.offsets[:2]) / head.scales[:2]
            selected = (
                (row["X"] >= box[0, 0])
                & (row["X"] <= box[1, 0])
                & (row["Y"] >= box[0, 1])
                & (row["Y"] <= box[1, 1])
            )
            if not selected.any():
                continue
            points = row[selected]
            xyz = (
                np.column_stack([points[k] for k in "XYZ"]) * head.scales + head.offsets
            )
            uv = (xyz[:, :2] - at) @ axes.T
            mask = (
                ((uv > LOW) & (uv < HIGH)).all(1)
                & (xyz[:, 2] > 840)
                & (xyz[:, 2] < 870)
            )
            if mask.any():
                yield np.column_stack(
                    [
                        uv[mask],
                        xyz[mask, 2],
                        *[points[k][mask] for k in ("red", "green", "blue")],
                    ]
                ).astype("<f4")


def _cells(batches, directory, *, low=LOW, width=WIDTH, height=HEIGHT):
    """Use a bounded-memory two-pass crop. Each flight tile shares the same cell lows."""
    n = width * height
    mins = np.full(n, np.inf)
    with TemporaryDirectory(dir=directory) as tmp:
        chunks = []
        for i, rows in enumerate(batches):
            col, line = np.floor((rows[:, :2] - low) / STEP).astype(int).T
            ok = (col >= 0) & (line >= 0) & (col < width) & (line < height)
            index = line[ok] * width + col[ok]
            np.minimum.at(mins, index, rows[ok, 2])
            chunk = Path(tmp) / f"{i}.npz"
            np.savez(chunk, index=index, values=rows[ok, 2:])
            chunks.append(chunk)
        count = np.zeros(n, np.int64)
        total = np.zeros((n, 3))
        for chunk in chunks:
            with np.load(chunk, allow_pickle=False) as data:
                idx, values = data["index"], data["values"]
            keep = values[:, 0] - mins[idx] < 0.045
            np.add.at(count, idx[keep], 1)
            np.add.at(total, idx[keep], values[keep, 1:])
    score = (total.min(1) / np.maximum(1, count) / 65280).astype("f4")
    return count.reshape(height, width), score.reshape(height, width)


def _airborne(pins, at, axes):
    bounds = _bounds(at, axes)
    result = []
    for path in _archives("LP/Ground", pins):
        with (
            zipfile.ZipFile(path) as z,
            z.open(path.stem + ".las") as stream,
            laspy.open(stream) as las,
        ):
            for row in las.chunk_iterator(350000):
                xy = np.column_stack((row.x, row.y))
                ids = np.flatnonzero(
                    ((xy > bounds[0]) & (xy < bounds[1])).all(1)
                    & (np.asarray(row.classification) == 2)
                )
                if not len(ids):
                    continue
                uv = (xy[ids] - at) @ axes.T
                keep = ((uv > LOW) & (uv < HIGH)).all(1)
                result.append(
                    np.column_stack(
                        (
                            uv[keep],
                            row.intensity[ids[keep]],
                            row.point_source_id[ids[keep]],
                        )
                    )
                )
    _require(result, "No airborne ground readings")
    return np.vstack(result)


def _recount(row, polygon, xy, score, hits):
    inside = sh.contains_xy(polygon, *xy.T)
    mask = sh.contains_xy(polygon, *hits[:, :2].T)
    bright = mask & (hits[:, 2] > 1300)
    by_flight = [int((bright & (hits[:, 3] == f)).sum()) for f in FLIGHTS]
    _require(
        row["mobile_cells"] == [int(inside.sum()), int((score[inside] > 0.62).sum())]
        and row["lp_ground"] == mask.sum()
        and row["lp_bright"] == bright.sum()
        and row["flights_bright"] == by_flight,
        f"Survey counts changed for {row['id']}",
    )
    # The preview slider uses the same whole percentages as the raster.
    # Preserve the original strict full-precision 62% test above.
    levels = np.clip(np.floor(score[inside] * 100), 0, 100).astype(int)
    return np.bincount(levels, minlength=101).tolist()


def _centres(i, j):
    return LOW + STEP * (np.column_stack([j, i]) + 0.5)


def _export(out, cfg, count, score, hits, ortho):
    valid = np.nonzero(count >= 3)
    xy = _centres(*valid)
    marks = []
    for row in cfg["mark"]:
        paths = row["outline_uv"][0]
        histogram = _recount(
            row, sh.Polygon(paths[0], paths[1:]), xy, score[valid], hits
        )
        marks.append({**row, "levels": histogram})
    # Keep 4 cm survey cells around this arm only. One byte per field.
    # Low channel captures the response of light neutral surfaces.
    region = np.s_[300:1450, 350:800]
    values = np.stack(
        [
            np.minimum(count[region], 3),
            np.clip(np.floor(score[region] * 100), 0, 100),
            ortho[region].min(2),
        ],
        axis=2,
    )
    raw = values.astype("u1").tobytes()
    subset = hits[
        (hits[:, 0] >= -14) & (hits[:, 0] < 4) & (hits[:, 1] >= 0) & (hits[:, 1] < 46)
    ]
    meta = {
        "schema": 2,
        "stage": cfg["stage"],
        "frame": cfg["frame"],
        "station": cfg["station_m"],
        "source": cfg["credit"],
        "register": cfg["settings_sha256"],
        "marks": marks,
        "resolution": STEP,
        "origin": [-14, 0],
        "width": values.shape[1],
        "height": values.shape[0],
        "digest": hashlib.sha256(raw).hexdigest(),
        "hits": np.column_stack((np.rint(subset[:, :2] * 1000), subset[:, 2:]))
        .astype(int)
        .tolist(),
    }
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as folder:
        base = Path(folder)
        (base / "fields.bin").write_bytes(raw)
        (base / "index.json").write_text(
            json.dumps(
                meta, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ),
            encoding="utf8",
        )
        for name in ("fields.bin", "index.json"):
            (base / name).replace(out / name)
    return meta["digest"], len(subset)


def main():
    from integrations import turn_paint

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", type=Path)
    args = cli.parse_args()
    folder = Path("data/processed/skyline")
    stage = json.loads((args.stage / "stage.json").read_bytes())
    cfg, _ = turn_paint._registered(args.stage, folder)
    slip, _, _, origin, offset, basis, *_ = slip_road._registered(stage, folder)
    at = offset * [1, -1] + origin
    axes = basis * [1, -1]
    count, score = _cells(_mobile(slip["mms"], at, axes), folder / "junctions")
    section = slip["section"][-1]
    hits = _airborne(section["lp"], at, axes)
    i, j = np.indices(count.shape)
    coords = (_centres(i.ravel(), j.ravel()) @ axes + at).reshape(*count.shape, 2)
    ortho = survey.orthophoto(list(_archives("LP/Ortho", section["ortho"])), coords)
    print(
        *_export(
            Path("site/generated/projects/skyline/turn"), cfg, count, score, hits, ortho
        )
    )


if __name__ == "__main__":
    main()
