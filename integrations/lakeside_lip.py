"""Private B43 candidate roots for the isolated Ashi crest comparison."""

import json
import zipfile

import laspy
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from integrations.lakeside_study import (
    ARCHIVE,
    HISTORY,
    RIDE,
    ROOT,
    SHEET,
    SOURCE,
    WEB,
    checked,
    ease,
    require,
)

LOW = np.array([45687, -89689])
HIGH = np.array([45700, -89667])
OUT = ROOT / ".work/skyline/art/ashihill"
FOOT = np.array([45656, -89700])
SIDE = 64
RES = 256


def survey(lower=LOW - 3, upper=HIGH + 3):
    parts = []
    with (
        zipfile.ZipFile(checked(SHEET, SOURCE)) as z,
        z.open(SHEET.stem + ".las") as raw,
        laspy.open(raw) as src,
    ):
        lo, hi = (
            np.array([lower, upper]) - src.header.offsets[:2]
        ) / src.header.scales[:2]
        for cloud in src.chunk_iterator(400000):
            use = (
                (cloud.X >= lo[0])
                & (cloud.X < hi[0])
                & (cloud.Y >= lo[1])
                & (cloud.Y < hi[1])
            )
            if np.any(use):
                p = cloud[use]
                parts.append(np.c_[p.x, p.y, p.z, p.classification, p.point_source_id])
    return np.vstack(parts)


def contact(q, tris):
    """Locate a root on a single unambiguous ENU display surface."""
    a = tris[:, 0]
    delta = tris[:, 1:] - a[:, None]
    uv = delta[:, :, :2]
    good = abs(np.linalg.det(uv)) > 1e-9
    weights = np.einsum("ij,ijk->ik", q - a[good, :2], np.linalg.inv(uv[good]))
    inside = (weights.min(1) >= -1e-9) & (weights.sum(1) <= 1 + 1e-9)
    z = (a[good, 2] + (weights * delta[good, :, 2]).sum(1))[inside]
    return float(z[0]) if len(z) and np.ptp(z) < 0.001 else None


def candidates(raw, stage, triangles, path):
    origin = np.array(stage["origin"])
    soil = raw[raw[:, 3] == 2, :3]
    other = raw[raw[:, 3] == 1]
    tree = cKDTree(soil[:, :2])
    distance, idx = tree.query(other[:, :2])
    h = other[:, 2] - soil[idx, 2]
    low = (distance < 0.25) & (h >= 0.32) & (h <= 1.85)
    plants = other[low]
    fields = cKDTree(plants[:, :2])
    trunks = cKDTree(np.array(stage["trees"])[:, :2] + origin[:2])
    brush = cKDTree(np.array(stage["cover"])[:, :2] + origin[:2])
    axis = cKDTree(path[:, 1:3] + origin[:2])
    result = []
    for cell in np.ndindex(tuple(HIGH - LOW)):
        xy = LOW + cell + 0.5
        ids = fields.query_ball_point(xy, 0.90)
        counts = np.unique(plants[ids, 4], return_counts=True)[1]
        if (
            (counts >= 3).sum() < 2
            or axis.query(xy)[0] < 35
            or trunks.query(xy)[0] < 1.75
            or brush.query(xy)[0] < 2.1
        ):
            continue
        z = contact(xy, triangles)
        d, k = tree.query(xy)
        if z is None or d > 0.35 or abs(z - soil[k, 2]) > 0.16:
            continue
        height = float(min(1.28, np.percentile(h[low][ids], 65)))
        width = min(0.93, 0.32 + 0.47 * height)
        result.append(
            {
                "root": np.round(np.r_[xy, z] - origin, 5).tolist(),
                "returns": len(ids),
                "height": round(height, 3),
                "radius": round(width, 3),
                "soil_error": round(abs(z - soil[k, 2]), 4),
            }
        )
    return sorted(result, key=lambda r: -r["returns"])


def shade(raw, axis):
    """Browser-only dappled shade on measured woodland ground. Origin is southwest."""
    soil = raw[raw[:, 3] == 2, :3]
    air = raw[raw[:, 3] == 1]
    distance, idx = cKDTree(soil[:, :2]).query(air[:, :2])
    h = air[:, 2] - soil[idx, 2]
    good = (distance < 0.45) & (h >= 4) & (h < 45)
    cell = tuple(np.floor(air[good, :2] - FOOT).astype(int).T)
    top = np.zeros((SIDE, SIDE))
    count = np.zeros_like(top)
    np.maximum.at(top, cell, h[good])
    np.add.at(count, cell, 1)
    # Lower the strength in sparse returns and across open gaps.
    density = ndi.gaussian_filter((count >= 3).astype(float), 1.05)
    north, east = (np.indices((RES, RES)) + 0.5) * (SIDE / RES)
    en = np.stack([east, north], axis=-1)
    edge = np.minimum(en, SIDE - en).min(2)
    clearance = cKDTree(axis).query(en + FOOT)[0]
    rng = np.random.default_rng(940)

    def field(size):
        return ndi.zoom(rng.normal(size=(size, size)), RES / size, order=3)

    def sample(a):
        return ndi.map_coordinates(a, [east - 0.5, north - 0.5], order=1)

    canopy = sample(ndi.gaussian_filter(top, 0.65))
    gain = (
        ease((edge - 1) / 9)
        * ease((clearance - 22) / 11)
        * ease((sample(density) - 0.29) / 0.56)
    )
    light = 0.59 + 0.19 * field(19) + 0.18 * field(63) + 0.115 * field(178)
    cover = gain * ease((canopy - 2) / 7) * np.clip(light, 0, 0.84)
    return np.rint(255 * cover).astype(np.uint8)


def run():
    stage = json.loads(checked(HISTORY / "index.json", ARCHIVE).read_bytes())
    ride = json.loads(checked(WEB / "ride/index.json", RIDE).read_bytes())
    (ground,) = [x for x in stage["meshes"] if x["name"] == "ground"]
    f = checked(HISTORY / ground["file"], ground["sha256"])
    n = ground["vertices"]
    points = np.fromfile(f, "<f4", count=n * 8).reshape(n, 8)[:, :3] + stage["origin"]
    faces = np.fromfile(f, "<u4", offset=n * 32).reshape(-1, 3)
    within = ((points[:, :2] >= LOW - 10) & (points[:, :2] <= HIGH + 10)).all(1)
    tris = points[faces[within[faces].any(1)]]
    rows = candidates(survey(), stage, tris, np.array(ride["path"]))
    require(rows, "No qualified points")
    OUT.mkdir(parents=True, exist_ok=True)
    file = OUT / "roots.json"
    file.write_text(
        json.dumps({"stage": ARCHIVE, "source": SOURCE, "rows": rows}, indent=2) + "\n",
        encoding="utf8",
    )
    print(len(rows), "held for sightline review", file)
    data = shade(
        survey(FOOT, FOOT + SIDE), np.array(ride["path"])[:, 1:3] + stage["origin"][:2]
    )
    (WEB / "lakeside").mkdir(parents=True, exist_ok=True)
    (WEB / "lakeside/crest.bin").write_bytes(data.tobytes())


if __name__ == "__main__":
    run()
