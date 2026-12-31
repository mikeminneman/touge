"""A registered surface-only mask beside the two original verge swatches.

Positions are local east/north metres. 0.5 m texels are centred on the
V9 surface atlas. Neither the geometry nor the placement plans are changed.
"""

import argparse
import hashlib
import json
import re
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_limits as limits
from integrations import sky_litter_art as art
from integrations import sky_verge_route as route
from integrations import sky_verge_survey as source
from touge.project import sha

ROOT = Path(".work/skyline/lab/litter")
PAGE = 256
COUNT = 191
COLS = 14
SIDE = 2048
ROWS = 1264
RADIUS = 0.71
MAX_DISTANCE = 25.0
VERGE = "ef88612b2cea45b8ca950b1b851880969d5fb27e87e123d19e24e05543a3ba51"
FIELD = source.FILES["surface.json"]
INDEX = source.FILES["index.json"]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def support(xy, civil):
    # A support radius of 0.71 m protects the full bilinear kernel
    # (sqrt(2)*0.5 m). The established non-flat clearance class additionally
    # enforces 0.65 m of mowing space and soft holds even for surface colour.
    keep = civil.allowed(xy, RADIUS, 0.19)
    for bounds in route.RESERVES:
        lo = np.asarray(bounds[:2])
        hi = np.asarray(bounds[2:])
        distance = np.linalg.norm(np.maximum(0, np.maximum(xy - hi, lo - xy)), axis=1)
        keep &= distance > RADIUS
    return keep


def pack(mask):
    """Each 256 x 256 field page occupies four R8 texture rows."""
    require(
        mask.shape == (COUNT, PAGE, PAGE) and mask.dtype == bool, "Wrong page layout"
    )
    out = np.zeros((SIDE - ROWS, SIDE), "u1")
    out[: len(mask) * 4] = np.packbits(mask, axis=2, bitorder="little").reshape(
        -1, SIDE
    )
    return out


def unpack(buf):
    require(
        buf.shape == (SIDE - ROWS, SIDE) and buf.dtype == np.uint8,
        "Wrong mask dimensions",
    )
    require(not buf[COUNT * 4 :].any(), "Unknown mask pages")
    return (
        np.unpackbits(buf[: COUNT * 4], axis=1, bitorder="little")
        .reshape(COUNT, PAGE, PAGE)
        .astype(bool)
    )


def checked_source():
    idx, field, pads = source.registered()
    for file in ("index.json", "surface.json", "hardstanding.json"):
        require(
            sha(source.gv.SITE / file) == source.FILES[file], "Changed live V9 register"
        )
    require(
        field["n"] == PAGE
        and field["cell"] == 128
        and len(field["cells"]) == COUNT
        and len({tuple(c["xy"]) for c in field["cells"]}) == COUNT,
        "Changed field lattice",
    )
    return idx, field, pads


def screen(folder):
    idx, field, pads = checked_source()
    folder.mkdir(parents=True, exist_ok=False)
    route.verify_bounds(route.verge.holds(), pads)
    civil = limits.load()
    drive = np.frombuffer(source.packet(idx["drive"]), "<f8").reshape(-1, 6)
    tree = cKDTree(drive[:, 1:3])
    bank = np.zeros((COUNT, PAGE, PAGE), bool)
    total = 0
    km = np.zeros(16, int)
    for i, cell in enumerate(field["cells"]):
        rgb = np.frombuffer(source.packet(cell), "u1").reshape(PAGE, PAGE, 3)
        y, x = np.nonzero(rgb[:, :, 0] > 8)
        xy = np.asarray(cell["xy"]) * 128 + (np.column_stack([x, y]) + 0.5) * 0.5
        dist, key = tree.query(xy, distance_upper_bound=MAX_DISTANCE)
        samples = np.flatnonzero(np.isfinite(dist))
        total += len(samples)
        if len(samples):
            use = samples[support(xy[samples], civil)]
            bank[i, y[use], x[use]] = True
            km += np.histogram(drive[key[use], 4], bins=np.arange(-1000, 16000, 1000))[
                0
            ]
        if i % 32 == 31:
            print("Pages", i + 1, "of", COUNT, "eligible", int(bank.sum()), flush=True)
    bitmap = pack(bank)
    require(np.array_equal(unpack(bitmap), bank), "Bit packing changed field")
    require(bank.sum() > 0 and km.sum() == bank.sum(), "Incomplete support")
    bitmap.tofile(folder / "support.bin")
    proof = {
        "surface": FIELD,
        "index": INDEX,
        "civil": limits.MANIFEST,
        "reserves": route.RESERVES,
        "sample_radius_m": RADIUS,
        "mow_m": limits.MOW_M,
        "distance_m": MAX_DISTANCE,
        "examined": total,
        "eligible": int(bank.sum()),
        "bins_from_minus_1_km": km.tolist(),
        "support": sha(folder / "support.bin"),
    }
    (folder / "screen.json").write_bytes((json.dumps(proof, indent=2) + "\n").encode())
    print(proof)


PROOF = "85180e2c4fad90f34480ea1667a5921f44a42e1fdb74e0a1894b8d31f61c7018"
WALLS = {
    "plinth": "1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e",
    "stone": "f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5",
}


def trial_shapes(idx, name):
    path = source.gv.SITE / f"lab-{name}.json"
    require(sha(path) == WALLS[name], "Wrong wall study")
    doc = json.loads(path.read_bytes())
    require(
        doc["control"] == idx["id"]
        and doc["mesh"] == idx["mesh"]
        and doc["frame"] == idx["frame"],
        "Wrong wall frame",
    )
    parts = []
    for study in doc["cells"]:
        child = study["cell"]
        parent = next(cell for cell in idx["terrain"] if cell["id"] == child["id"])
        require(parent["file"] == study["original"] + ".bin", "Mismatched wall parent")
        for _, vertices, faces in source.triangles(
            {"terrain": [child]}, (-20000, -20000, 20000, 20000), set(study["slots"])
        ):
            parts.append(vertices["xyz"][faces, :2].astype(float))
    # A vertical face can collapse to a line or a single point in plan.
    return sh.convex_hull(sh.multipoints(np.concatenate(parts)))


def protect_walls(cells, bank, shapes):
    """Additional trial-only plinth and toe footprints. Original holds persist."""
    out = bank.copy()
    obstacles = sh.STRtree(shapes)
    bounds = sh.total_bounds(shapes)
    nearest = np.inf
    for i, cell in enumerate(cells):
        origin = np.array(cell["xy"]) * 128
        if ((origin > bounds[2:] + 2.0) | (origin + 128 < bounds[:2] - 2.0)).any():
            continue
        y, x = np.nonzero(out[i])
        p = sh.points(origin + 0.5 * (np.column_stack([x, y]) + 0.5))
        hits = np.unique(obstacles.query(p, predicate="dwithin", distance=0.81)[0])
        out[i, y[hits], x[hits]] = False
        keep = p[out[i, y, x]]
        if len(keep):
            _, d = obstacles.query_nearest(
                keep, return_distance=True, all_matches=False, max_distance=2.0
            )
            nearest = min(nearest, float(d.min(initial=2.0)))
    require(nearest > 0.81 and not np.any(out & ~bank), "Changed wall hold")
    return out, min(2.0, nearest)


def atlas(safe, planes):
    target = np.zeros((SIDE, SIDE), np.uint8)
    target[ROWS:] = pack(safe)
    art.place(target, planes)
    require(not target[:ROWS, :540].any(), "Reserved verge overwritten")
    require(np.array_equal(unpack(target[ROWS:]), safe), "Support plane overwritten")
    return target


def generate(folder):
    idx, field, _ = checked_source()
    require(sha(folder / "support.bin") == PROOF, "Wrong complete-route screen")
    bank = unpack(np.fromfile(folder / "support.bin", "u1").reshape(-1, SIDE))
    review = {}
    for name in WALLS:
        shapes = trial_shapes(idx, name)
        count = int(bank.sum())
        bank, nearest = protect_walls(field["cells"], bank, shapes)
        review[name] = {
            "triangles": len(shapes),
            "removed": count - int(bank.sum()),
            "minimum_centre_m_to_2": round(nearest, 6),
        }
    planes = []
    for key in ("forest", "straw"):
        a, b, counts = art.relief(key == "straw")
        planes.append((a, b))
        review[key] = {
            **counts,
            "luminance": round(float(a.mean()), 4),
            "tint": round(float(b.mean()), 4),
        }
    raw = atlas(bank, planes)
    data = zlib.compress(raw.tobytes(), 9)
    path = folder / (hashlib.sha256(data).hexdigest() + ".bin")
    doc = {
        "schema": 1,
        "id": idx["id"],
        "frame": idx["frame"],
        "mesh": idx["mesh"],
        "surface": FIELD,
        "civil": limits.MANIFEST,
        "verge": VERGE,
        "screen": PROOF,
        "walls": WALLS,
        "layout": [SIDE, ROWS, PAGE, COUNT, COLS],
        "eligible": int(bank.sum()),
        "mask": {
            "file": path.name,
            "size": raw.size,
            "bytes": len(data),
            "compressed": True,
        },
    }
    require(not (folder / "lab-litter.json").exists(), "Existing trial")
    with path.open("xb") as out:
        out.write(data)
    (folder / "lab-litter.json").write_bytes(
        (json.dumps(doc, separators=(",", ":")) + "\n").encode()
    )
    review["manifest"] = sha(folder / "lab-litter.json")
    review["payload"] = sha(path)
    (folder / "receipt.json").write_bytes(
        (json.dumps(review, indent=2) + "\n").encode()
    )
    print(doc, review)


def study(label):
    require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Invalid study label")
    return ROOT / label


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    args = parser.parse_args()
    folder = study(args.label)
    screen(folder)
    generate(folder)
