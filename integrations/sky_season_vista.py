"""Optional colour confidence on historical broadleaf stands of the V9 vista.

The elevation and open-cover masks stay intact. This page has only one channel,
in EN metres relative to the V9 survey. Row zero is south and column zero west.
All outputs stay private in the season study until the caller registers them.
"""

import json
import zlib
from io import BytesIO
from pathlib import Path

import numpy as np
import shapely as sh
from pyproj import Transformer
from scipy import ndimage as nd
from shapely.geometry import shape

from integrations.growth_hills_field import BROAD
from integrations.sky_season import OUTPUT, PARENT, SOURCE, digest, pinned
from scripts.ground_survey import require

PAGES = {
    "lab-relief-edge": "f07e00ced94dd49b2b1e7c1e0fb35a84221e5754c7b44170297c64e47b8c659a",
    "lab-stand": "17b8ead8536cc698e6401f92b3cb1b90313256337f31efb329e58d5cac87eec0",
    "lab-second": "9d9860ffdca6ee4ad0644f90407e579d623b04ba766c70d31dff8a1ff6642842",
}
RAW = Path(".work/brush-survey/data/raw/vegetation/2024-5-f13b787533eb.geojson")
MOE = "f7a5909029679eefccc2393f30f6130016112545e6beef7b218f9ca6c49b6750"
OBSERVATIONS = "0ac95937f792558240fc7412d2ce01e03e24c8cca52779f8a426cb17443ffd76"
ORIGIN = np.array([-320, -6720])
STEP = 4
SIZE = (620, 1800)
RAW_MASK = "deab4116bc6fab4468a97455dcb0bf45f475034f3151a704ad5a1b64feb08784"
MANIFEST = "lab-autumn-vista.json"


def read_mask(doc):
    record = doc["packet"]
    key = record["file"][:-4]
    data = pinned(SOURCE / (key + ".bin"), key)
    require(len(data) == record["bytes"], "Incomplete source page")
    return np.frombuffer(zlib.decompress(data), "u1").reshape(*doc["size"][::-1], 2)


def history():
    """Use existing complete polygons, subtracting all competing classifications."""
    src = json.loads(pinned(RAW, MOE))
    require(
        len(src["features"]) == 281 and not src.get("exceededTransferLimit"),
        "Historical envelope incomplete",
    )
    project = Transformer.from_crs(4326, 6676, always_xy=True)
    areas = [[], []]
    for row in src["features"]:
        code = int(row["properties"]["凡例コード"])
        area = sh.make_valid(
            sh.transform(shape(row["geometry"]), project.transform, interleaved=False)
        )
        areas[int(code in BROAD)].append(area)
    require(len(areas[1]) == 83, "Different broadleaf classes")
    return sh.difference(sh.union_all(areas[1]), sh.union_all(areas[0]))


def confidence(doc, page, fields, origin, area):
    """Reject roads, sparse returns, open ground and uncertain community edges."""
    cell = doc["cell"]
    require(
        cell in (4, 20)
        and page.ndim == 3
        and page.shape[2] == 2
        and page.dtype == np.uint8,
        "Unexpected forest page",
    )
    weight = page[:, :, 0]
    if cell == 4:
        # Preserve one more complete interpolation footprint inside measured cover.
        valid = (weight >= 128) & (
            nd.minimum_filter(weight, size=3, mode="constant") > 0
        )
    else:
        valid = (weight >= 90) & (page[:, :, 1] <= 0.45 * weight)
        valid &= (fields["ground"] >= 8) & (fields["high"] >= 0.56 * fields["ground"])
        valid &= (fields["road"] >= 130) & ~fields["blocked"] & fields["valid"]
    y, x = np.nonzero(valid)
    pos = np.column_stack((x, y)) * cell + doc["origin"] + cell * 0.5 + origin
    domain = sh.buffer(area, -(5.0 + cell * np.sqrt(2.0)))
    sh.prepare(domain)
    eligible = np.zeros_like(valid)
    eligible[y, x] = sh.contains_xy(domain, *pos.T)
    return np.where(eligible, weight, 0).astype("u1")


def overlay(out, field, origin, cell):
    """Combine support by maximum. Keep the entire bilinear footprint inside."""
    require(
        cell in (4, 20) and not np.any((origin - ORIGIN) % STEP),
        "Unexpected season page registration",
    )
    ny, nx = np.nonzero(field)
    if cell == 20:
        require(
            not np.any(field[[0, -1]]) and not np.any(field[:, [0, -1]]),
            "Coarse edge has no valid neighbours",
        )
        # Five 4 m samples along each edge of a 20 m parent. Near any edge,
        # admit an output sample only if all neighbours it can touch qualify.
        a, b = np.indices((5, 5))
        yy = (ny[:, None] * 5 + a.ravel()).ravel()
        xx = (nx[:, None] * 5 + b.ravel()).ravel()
        fine = np.stack([yy, xx])
        low, high = (fine - 1) // 5, (fine + 1) // 5
        keep = np.logical_and.reduce(
            [field[y, x] > 0 for y in (low[0], high[0]) for x in (low[1], high[1])]
        )
        val = nd.map_coordinates(field, fine * 0.2 - 0.4, order=1)[keep]
        ny, nx = yy[keep], xx[keep]
    else:
        val = field[ny, nx]
    x, y = (origin - ORIGIN) // STEP
    yi, xi = y + ny, x + nx
    require(
        np.all((yi > 0) & (yi < out.shape[0] - 1))
        and np.all((xi > 0) & (xi < out.shape[1] - 1)),
        "Crop outside registration",
    )
    out[yi, xi] = np.maximum(out[yi, xi], val)
    return len(yi)


def finish(out, origin, area):
    """Fade from within. The full bilinear square must clear other classes."""
    margin = nd.distance_transform_edt(out > 0)
    t = np.clip((margin - 0.5) / 2.35, 0.0, 1.0)
    page = np.rint(out * (0.16 + 0.84 * t * t * (3.0 - 2.0 * t))).astype("u1")
    y, x = np.nonzero(page)
    samples = np.column_stack([x, y]) * STEP + ORIGIN + STEP / 2 + origin
    envelope = sh.buffer(area, -5.0)
    sh.prepare(envelope)
    require(
        np.all(
            sh.contains_properly(
                envelope, sh.box(*(samples - STEP).T, *(samples + STEP).T)
            )
        ),
        "Historical spill from filtered season cell",
    )
    return page


def build():
    meta = json.loads(pinned(SOURCE / "index.json", PARENT))
    data = pinned(OUTPUT.parent / "relief" / "sources.npz", OBSERVATIONS)
    with np.load(BytesIO(data)) as archive:
        fields = dict(archive)
    offset = np.array(meta["origin"][:2])
    area = history()
    out = np.zeros(SIZE[::-1], dtype="u1")
    counts = {}
    for name, sha in PAGES.items():
        doc = json.loads(pinned(SOURCE / (name + ".json"), sha))
        require(
            doc["mesh"] == meta["mesh"] and doc["frame"] == meta["frame"],
            "Changed frame",
        )
        field = confidence(doc, read_mask(doc), fields, offset, area)
        n = overlay(out, field, np.array(doc["origin"]), doc["cell"])
        counts[name] = {"sources": int(np.count_nonzero(field)), "samples": n}
    page = finish(out, offset, area)
    require(digest(page.tobytes()) == RAW_MASK, "Unexpected autumn coverage")
    packet = zlib.compress(page.tobytes(), level=9)
    credit = json.loads(
        pinned(SOURCE / "lab-relief-edge.json", PAGES["lab-relief-edge"])
    )
    return {
        "schema": 1,
        "control": meta["id"],
        "parent": PARENT,
        "mesh": meta["mesh"],
        "frame": meta["frame"],
        "vista": meta["textures"]["38"]["file"],
        "origin": ORIGIN.tolist(),
        "cell": STEP,
        "size": SIZE,
        "credit": [credit["credit"], credit["extension"]["credit"]],
        "moe": MOE,
        "classes": sorted(BROAD),
        "sources": OBSERVATIONS,
        "parents": PAGES,
        "counts": counts,
        "nonzero": int(np.count_nonzero(page)),
        "raw": RAW_MASK,
        "packet": {
            "file": digest(packet) + ".bin",
            "size": page.nbytes,
            "bytes": len(packet),
            "compressed": True,
        },
    }, packet


def main():
    info, packet = build()
    manifest = (json.dumps(info, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, data in ((info["packet"]["file"], packet), (MANIFEST, manifest)):
        path = OUTPUT / name
        if path.exists():
            require(path.read_bytes() == data, "Changed autumn registration")
        else:
            path.write_bytes(data)
    print(digest(manifest), info["packet"], info["counts"])


if __name__ == "__main__":
    main()
