"""Private V9 Edge Bamboo test. Select removable sprays inside existing crowns.

Generate a hash-pinned row ledger without changing the plants or packets.
"""

import json
import math

import numpy as np

from integrations import sky_horizon as terrain
from integrations import sky_sprays as sprays
from integrations import sky_sprays_road as road
from integrations.growth_bend_review import eye
from integrations.growth_sites import require

ridge = sprays.ridge
kit = sprays.kit
HOME = kit.WORK / "lab/branchcut"
SHA256 = "e90d2068ee9832c2a52cdb76c5835232a58a22eafed45f6e58bac1948b05e6ba"
SIDE = (9300, 9400, -8, -5)
MODEL = 24
FREE = (2, 4, 6, 8, 9, 11, 12)
# Extra near-only cards aligned with the same outward sector.
PAIRS = {14: 9, 16: 11, 17: 4, 19: 6, 21: 8, 23: 2}
FAR = (1, 3, 5, 7)
PAD = 0.12


def mesh_check(levels):
    """Every discarded card must be a disconnected indexed strip."""
    points = []
    for spec, (count, stride) in zip(levels, [(24, 8), (14, 6), (4, 6)], strict=True):
        vertex = np.asarray(spec["pos"])
        tri = np.asarray(spec["indices"]).reshape(-1, 3)
        expected = []
        for start in range(0, count * stride, stride):
            for i in range(start, start + stride - 2, 2):
                expected.extend(((i, i + 2, i + 1), (i + 1, i + 2, i + 3)))
        require(
            vertex.shape == (count * stride, 3) and np.array_equal(tri, expected),
            "Changed card topology",
        )
        points.append(vertex.reshape(count, stride, 3))
    near, mid, far = points
    require(
        np.array_equal(near[:14, :2], mid[:, :2])
        and np.array_equal(near[:14, -2:], mid[:, -2:])
        and np.array_equal(near[list(FAR), :2], far[:, :2]),
        "Unpaired card endpoints",
    )
    tips = near[:, -2:, :2].mean(axis=1)
    heading = tips / np.maximum(1e-12, np.linalg.norm(tips, axis=1)[:, None])
    require(
        all(
            heading[a] @ heading[b] > math.cos(math.radians(30))
            for a, b in PAIRS.items()
        ),
        "Misaligned near sprays",
    )
    return tips


def selection(tips, seed):
    """A shallow one-sided opening follows a plant's original phase."""
    angle = int(seed) * math.tau / 2**32
    axis = np.array([math.cos(angle), math.sin(angle)])
    affinity = tips @ axis / np.maximum(1e-12, np.linalg.norm(tips, axis=1))
    return tuple(sorted(sorted(FREE, key=lambda j: -affinity[j])[:3]))


def bits_for(cards):
    require(
        len(set(cards)) == len(cards) == 3 and set(cards) <= set(FREE),
        "Invalid card choice",
    )
    return sum(1 << i for i in cards)


def covers(eye_xyz, cylinder, vertices, edges):
    """Check a connected terrain silhouette above and beyond a padded root.

    Project on horizontal bearing slopes relative to the centre ray. A terrain
    edge qualifies only when both endpoints independently clear the entire
    cylinder. These are linear half spaces, so the full edge clears as well.
    """
    delta = cylinder[:2] - eye_xyz[:2]
    reach = np.linalg.norm(delta)
    r = cylinder[3] + PAD
    if reach <= r:
        return False
    top = cylinder[2] + cylinder[4] - eye_xyz[2] + PAD
    angle = r / math.sqrt(reach**2 - r**2)
    rise = top / (reach - r if top >= 0 else reach + r)
    direction = delta / reach
    a = vertices - eye_xyz
    forward = a[:, :2] @ direction
    keep = (forward > reach + r) & (a[:, 2] > rise * forward)
    usable = edges[keep[edges].all(axis=1)]
    if not usable.size:
        return False
    across = a[:, :2] @ [-direction[1], direction[0]]
    ratios = across[usable] / forward[usable]
    left, right = ratios.min(axis=1), ratios.max(axis=1)
    near = (left < angle) & (right > -angle)
    order = np.argsort(left[near])
    lo, hi = left[near][order], right[near][order]
    return bool(
        len(lo)
        and lo[0] <= -angle
        and hi.max() >= angle
        and np.all(lo[1:] <= np.maximum.accumulate(hi[:-1]))
    )


def surfaces(meta, centre):
    links, points = [], []
    offset = 0
    for tile in meta["terrain"]:
        lo, hi = np.reshape(tile["box"], (2, 3))
        if (
            tile["id"] == "sky"
            or np.linalg.norm(centre - np.clip(centre, lo[:2], hi[:2])) > 150
        ):
            continue
        for row, xyz, tri, _ in terrain.parts(tile, ridge.guard.packet(tile)):
            if row[0] not in (1, 5, 12, 13, 14):
                continue
            ids = tri[np.linalg.norm(xyz[tri, :2].mean(1) - centre, axis=1) < 145]
            if not len(ids):
                continue
            edges = np.vstack([ids[:, [0, 1]], ids[:, [1, 2]], ids[:, [2, 0]]])
            links.append(np.unique(np.sort(edges, axis=1), axis=0) + offset)
            points.append(xyz.astype(float))
            offset += len(xyz)
    require(points, "Missing backing terrain")
    return np.vstack(points), np.vstack(links)


def protect_sky(row, points, links, eyes):
    cylinder = np.r_[row["xyz"], row["radius"], row["height"]].astype(float)
    nearby = np.linalg.norm(points[:, :2] - cylinder[:2], axis=1) < 85
    ids, inverse = np.unique(
        links[nearby[links].all(axis=1)].ravel(), return_inverse=True
    )
    vertices = points[ids]
    edges = inverse.reshape(-1, 2)
    radius = (
        1.47 * max(row["scale"].astype(float)) / (math.tan(math.radians(21)) * 0.043)
    )
    distance = np.linalg.norm(eyes - cylinder[:3], axis=1)
    order = np.argsort(distance)
    active = order[distance[order] <= radius + 0.15]
    require(len(active), "Uncovered root")
    if any(not covers(eyes[i], cylinder, vertices, edges) for i in active):
        return 0
    return len(active)


def generate():
    meta = json.loads(kit.checked(kit.V9 / "index.json", kit.V9_SHA))
    roots, names, held, drive, up, baseline = sprays.prior.registration()
    t, lat, cluster, _, active = sprays.geometry(roots, names, held, drive)
    raised = json.loads(kit.checked(sprays.HOME / "raised.json", sprays.RAISED))
    reserve = ridge.resolve(raised["packets"], names, ~active)
    selected = json.loads(kit.checked(sprays.HOME / "select.json", road.RANGES))
    extra = ridge.resolve(sprays.expand(selected["rows"]), names, held | baseline)
    pins = sprays.frozen(names)
    require(
        held.sum() == 829
        and reserve.sum() == 2237
        and pins.sum() == 181
        and baseline.sum() == 6865
        and extra.sum() == 7827,
        "Changed Sprays population",
    )
    a, b, l, r = SIDE
    allowed = active & cluster & ~(held | reserve | extra | baseline | pins)
    window = (a <= t) & (t < b) & (l <= lat) & (lat <= r)
    eligible = np.flatnonzero(allowed & window & (roots["model"] == MODEL))
    require(
        len(eligible) == 17 and np.all((roots["flags"][eligible] & 3) == 1),
        "Changed Bamboo eligibility or stratum",
    )
    tips = mesh_check(ridge.read_edge()["Bamboo"])
    centre = eye(drive, np.array([(a + b) / 2]), 0, 1.4)[0, :2]
    points, links = surfaces(meta, centre)
    sample = np.r_[np.arange(0.0, meta["length"], 0.5), meta["length"]]
    eyes = np.vstack([eye(drive, sample, y, 1.4) for y in (-1.45, 0.0, 1.45)]) - [
        0,
        0,
        up,
    ]
    rows = []
    for i in eligible:
        name, j, kind = names[i]
        require(kind == "proposal", "Unregistered layer")
        tests = protect_sky(roots[i], points, links, eyes)
        if tests:
            selection_bits = bits_for(selection(tips, roots[i]["seed"]))
            rows.append(
                [
                    name,
                    int(j),
                    selection_bits,
                    tests,
                    round(float(t[i]), 3),
                    round(float(lat[i]), 3),
                ]
            )
    require(len(rows) == 3, "Different skyline clearance")
    return {
        "version": 1,
        "frame": meta["frame"],
        "index": kit.V9_SHA,
        "edge": ridge.EDGE,
        "sprays": road.RANGES,
        "raised": sprays.RAISED,
        "holds": ridge.HOLDS,
        "window": list(SIDE),
        "eligible": len(eligible),
        "rows": sorted(rows),
    }


def main():
    raw = ridge.encode(generate())
    require(kit.sha(raw) == SHA256, "Different branch selection")
    sprays.save(HOME / "lab-branchcut.json", raw)
    print(kit.sha(raw), len(raw))
    print(json.loads(raw)["rows"])


if __name__ == "__main__":
    main()
