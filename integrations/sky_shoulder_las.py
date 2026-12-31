"""One sequential reader for the FY19 shoulder recheck. Private local cache only."""

import hashlib
import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
from scipy.ndimage import maximum_filter

from integrations import growth_hills_data as sheets
from integrations import sky_shoulder as base
from scripts import art_hills
from touge.acr import _require
from touge.project import sha

HOME = base.HOME.with_name("shoulder2")
RAW = Path("data/raw/2019/LP/Ground/08")
SIZE = np.array([400, 300])


def window(xy, lower):
    """One metre halo on every side, with the same owner at exact boundaries."""
    cell = np.floor(xy).astype(np.int64) - lower
    valid = ((cell >= -1) & (cell <= SIZE)).all(axis=1)
    footprint = np.zeros(tuple(SIZE + 2), bool)
    footprint[tuple((cell[valid] + 1).T)] = True
    return maximum_filter(footprint, size=3, mode="constant")[1:-1, 1:-1]


def tiles(xy):
    pins = sheets.ar.pinned(sheets.av.HOME / "sheets.json", sheets.av.SHEETS)
    _require(sha(base.survey.CROP) == base.survey.SHEETS, "Changed inventory")
    inventory = json.loads(base.survey.CROP.read_bytes())
    coverage = np.zeros(len(xy), bool)
    rows = {}
    for code in sorted(inventory):
        lower = art_hills.origin(code)
        bounds = inventory[code]
        _require(
            (np.array(bounds["min"][:2]) >= lower - 0.051).all()
            and (np.array(bounds["max"][:2]) <= lower + SIZE + 0.051).all(),
            "Unexpected source bounds",
        )
        mask = window(xy, lower)
        if not mask.any():
            continue
        _require(code in pins, "Unregistered LAS")
        coverage |= ((xy >= lower) & (xy < lower + SIZE)).all(axis=1)
        rows[code] = (pins[code], lower, mask)
    _require(coverage.all(), "Missing route sheet")
    # A centre on the last metre of a sheet must also have its neighbour.
    for dx in (-0.85, 0.85):
        for dy in (-0.85, 0.85):
            ij = np.floor((xy + [dx, dy]) / [400, -300]).astype(int)
            need = {base.src.survey.sheet(i, j) for i, j in np.unique(ij, axis=0)}
            _require(need <= rows.keys(), "Incomplete LAS halo")
    return rows


def crop(code, pin, lower, mask):
    path = RAW / code[2:4] / code[4:6] / (code + ".zip")
    _require(sha(path) == pin["raw"], "LAS digest " + code)
    rows = []
    total = 0
    outside = 0
    with (
        zipfile.ZipFile(path) as archive,
        archive.open(code + ".las") as stream,
        laspy.open(stream) as reader,
    ):
        h = reader.header
        _require((h.scales == 0.001).all(), "Unexpected LAS resolution")
        offset = np.rint(h.offsets * 1000).astype(np.int64)
        _require(np.allclose(h.offsets, offset / 1000, rtol=0, atol=1e-8), "LAS origin")
        for q in reader.chunk_iterator(230000):
            total += len(q)
            keep = np.asarray(q.classification) == 2
            x = q.X[keep].astype(np.int64) + offset[0]
            y = q.Y[keep].astype(np.int64) + offset[1]
            i, j = x // 1000 - lower[0], y // 1000 - lower[1]
            # Five sheets have survey overlap up to 50 mm. Follow the existing
            # half-open sheet convention instead of counting border returns twice.
            owned = art_hills.owned(i, j)
            outside += int((~owned).sum())
            m = owned & mask[i.clip(0, 399), j.clip(0, 299)]
            if m.any():
                z = q.Z[keep][m].astype(np.int64) + offset[2]
                rows.append(np.column_stack((x[m], y[m], z)).astype("<i4"))
    _require(total == pin["returns"], "LAS point count")
    return (np.vstack(rows) if rows else np.empty((0, 3), "<i4")), outside


def stream():
    d = base.data()
    xy = d["xyz"][:, :2].astype(float) + base.src.ac.ORIGIN[:2]
    selected = tiles(xy)
    folder = HOME / "class2"
    folder.mkdir(parents=True, exist_ok=True)
    receipts = {}
    audit = hashlib.sha256()
    for n, (code, (pin, lower, mask)) in enumerate(selected.items(), 1):
        p = folder / (code + ".npy")
        a, outside = crop(code, pin, lower, mask)
        if p.exists():
            _require(np.array_equal(a, np.load(p)), "Changed class-2 crop")
        else:
            with p.open("xb") as dest:
                np.save(dest, a)
        receipts[code] = {
            "source": pin["raw"],
            "cache": sha(p),
            "points": len(a),
            "excluded": outside,
        }
        audit.update(a.tobytes())
        print(n, len(selected), code, len(a), flush=True)
    manifest = base.encode(
        {
            "parent": base.SUPPORT,
            "registry": sheets.av.SHEETS,
            "xyz_mm": audit.hexdigest(),
            "sheets": receipts,
        }
    )
    file = HOME / "las.json"
    if not file.exists():
        with file.open("xb") as dest:
            dest.write(manifest)
    _require(manifest == file.read_bytes(), "Changed LAS register")
    print("LAS register", sha(file), flush=True)


if __name__ == "__main__":
    stream()
