"""Alternate fixed-root canopy and cut-face cards for the private V9 viewer.

The original Touge artwork supplies the soil attachments, three-dimensional
limits and the two pairs of masked sprays. Local model coordinates are in UE
east, south, up. Internal lengths are metres. Exported positions are cm.
"""

import hashlib
import json
from math import atan2, cos, sin
from pathlib import Path
from random import Random

import numpy as np
from scipy.spatial import ConvexHull

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work/skyline"
LAB = WORK / "lab/bamboo"
KIT = LAB / "kit"
EDGE = LAB / "edge"
BASE = WORK / "growth/hedge-kit"
BASE_SHA = "359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"
V9 = WORK / "growth-view/v9"
V9_SHA = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
PLANTS = ("Bamboo", "Coppice")
STRIPS = (24, 14, 8)
ROWS = (4, 3, 2)
FAR = {"Bamboo": (1, 3, 5, 7), "Coppice": (0, 2, 4, 6)}
# Fractions of maximum plant height. Leaders and cut spurs are interleaved
# around the original root fan. The first eight also carry the distant shape.
HEIGHTS = {
    "Bamboo": (
        1.0,
        0.905,
        0.948,
        0.835,
        0.924,
        0.984,
        0.53,
        0.895,
        0.847,
        0.963,
        0.435,
        0.89,
        0.772,
        0.455,
        0.665,
        0.74,
        0.59,
        0.88,
        0.385,
        0.565,
        0.465,
        0.69,
        0.32,
        0.51,
    ),
    "Coppice": (
        1.0,
        0.79,
        0.875,
        0.954,
        0.83,
        0.636,
        0.932,
        0.475,
        0.912,
        0.66,
        0.446,
        0.791,
        0.87,
        0.53,
        0.58,
        0.69,
        0.327,
        0.63,
        0.475,
        0.57,
        0.35,
        0.83,
        0.583,
        0.445,
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(path, pin):
    data = path.read_bytes()
    if sha(data) != pin:
        raise ValueError(f"Changed input {path.name}")
    return data


def source():
    manifest = json.loads(checked(BASE / "hashes.json", BASE_SHA))
    return {name: checked(BASE / name, pin) for name, pin in manifest.items()}


def arrays(mesh):
    return (
        np.asarray(mesh["pos"], float) * 0.01,
        np.asarray(mesh["uv"], float),
        np.asarray(mesh["indices"]).reshape(-1, 3),
    )


def baseline(files, plant):
    return [json.loads(files[f"{plant}/grass-{lod}.json"]) for lod in range(3)]


def hull(lods):
    return ConvexHull(np.vstack([arrays(m)[0] for m in lods])).equations


def inside(planes, angle, z, reach):
    """A ring point inside every original supporting plane at this height."""
    axis = np.array([cos(angle), sin(angle)])
    slope = planes[:, :2] @ axis
    ok = slope > 1e-10
    limit = np.min(-(planes[ok, 2] * z + planes[ok, 3]) / slope[ok])
    if limit <= 0 or reach <= 0 or reach >= 1:
        raise ValueError("Ring must be within the original canopy")
    return np.r_[axis * (limit * reach), z]


def ribbons(plant, number, feet, leader, planes):
    """One continuous, soil-attached ribbon. Keep the same events across LODs."""
    bamboo = plant == "Bamboo"
    rng = Random(7493 + 31 * number + PLANTS.index(plant))
    r = rng.uniform
    height = HEIGHTS[plant][number]
    h = height * leader[0, 2]
    heel = feet.mean(0)
    angle = atan2(heel[1], heel[0])
    cut = height < (0.76 if bamboo else 0.59)
    # Some short outer branches present the darker, stem-rich middle section
    # of a cut spray. Keep whole leaf tips on the companions between them.
    stubble = cut and number % 3 != 0
    tile = 2 * PLANTS.index(plant) + (number + number // 3 + number // 7) % 2
    sign = 1 if number % 3 else -1
    # The shoulder fans nearly to the old hull low down. Higher stems run
    # more vertically. The varying elbow depth avoids a radial skirt seam.
    knee = r(0.145, 0.295)
    elbow = h * r(0.52, 0.72)
    elbow = max(elbow, knee + 0.1)
    lean = r(-0.245, 0.21)
    roll = r(-0.095, 0.095)
    if number == 0:
        # The two high tips in row zero are a stable landmark in every LOD.
        roll = 0
    az = r(-0.14, 0.14)
    bow = r(0.64, 0.9) if cut else r(0.79, 1.08)
    reach = r(0.90, 0.991)
    tip = r(0.855, 0.983) if number % 4 else r(0.50, 0.78)
    tilt = r(0.04, 0.115)
    rings = []
    for j, (z, turn, half, extent) in enumerate(
        [
            (knee, az * 0.45, bow * 0.92, reach),
            (elbow, az + lean * 0.4, bow, reach),
            (h, az + lean, bow * r(0.79, 1.04), tip),
        ]
    ):
        pair = []
        for side in (-1, 1):
            elevation = z * (1 + side * roll * (0.45 if j == 0 else 1))
            if j == 2:
                elevation = min(h, elevation)
            pair.append(
                inside(
                    planes,
                    angle + turn + side * half,
                    elevation,
                    extent * (1 - tilt * (side + 1) * 0.5),
                )
                if number or j != 2
                else leader[(side + 1) // 2]
            )
        rings.append(np.array(pair))
    # Limit the amount of bright leaf material wrapped through the cut.
    # V is top-down. U is slightly inset where a spray already tapers.
    bottom = r(0.91, 0.986)
    crown = r(0.47, 0.61) if stubble else r(0.009, 0.046)
    v = [
        bottom,
        bottom - (bottom - crown) * r(0.23, 0.33),
        bottom - (bottom - crown) * r(0.48, 0.61),
        crown,
    ]
    span = [0.32, r(0.347, 0.427), r(0.409, 0.49), 0.488 if not stubble else 0.37]
    coords = [
        [(tile % 2 + 0.5 + side * sign * span[j]) * 0.5, (tile // 2 + v[j]) * 0.5]
        for j in range(4)
        for side in (-1, 1)
    ]
    return np.stack([feet, *rings]), np.array(coords).reshape(4, 2, 2)


def broaden(plant, strips, planes):
    """Drop a shoulder below the crown without moving a soil attachment.

    Horizontal reach is borrowed from a supported cross-section higher in
    the original volume. The guard checks each tilted envelope separately.
    """
    wide = []
    for i, (pos, uv) in enumerate(strips):
        xyz = pos.copy()
        tex = uv.copy()
        rng = Random(9137 + i + 100 * PLANTS.index(plant))
        cut = HEIGHTS[plant][i] < (0.76 if plant == "Bamboo" else 0.59)
        foot = pos[0].mean(0)
        az = atan2(foot[1], foot[0])
        zbase = rng.uniform(0.145, 0.30)
        angle = rng.uniform(0.49, 0.84) if cut else rng.uniform(0.69, 0.936)
        spread = rng.uniform(0.87, 0.99) if cut else rng.uniform(0.72, 0.98)
        for j, sign in enumerate((-1, 1)):
            launch = az + sign * angle
            leg = inside(planes, launch, 0.96, spread)
            length = np.linalg.norm(leg[:2])
            leg[:2] *= min(1, rng.uniform(0.605, 0.724) / length)
            leg[2] = max(0.095, zbase + sign * rng.uniform(-0.035, 0.035))
            xyz[1, j] = leg
            bow = pos[2, j]
            rise = max(0.46, bow[2])
            mid = inside(
                planes,
                launch + sign * rng.uniform(-0.12, 0.14),
                max(0.97, rise),
                rng.uniform(0.92, 0.993),
            )
            mid[:2] *= min(1, 0.785 / np.linalg.norm(mid[:2]))
            mid[2] = min(rise, pos[3, j, 2] - 0.06)
            xyz[2, j] = mid
            if i:
                # Preserve leaf mass into middle and far views. Offset the
                # boughs instead of tapering all of them to a ball.
                h = pos[3, j, 2]
                if i in (5, 6, 7):
                    h = max(h, 1.40 if plant == "Bamboo" else 1.34)
                direction = atan2(pos[3, j, 1], pos[3, j, 0])
                xyz[3, j] = inside(
                    planes, direction, max(0.92, h), rng.uniform(0.925, 0.995)
                )
                xyz[3, j, 2] = h
                xyz[2, j, :2] = 0.7 * xyz[2, j, :2] + 0.3 * xyz[3, j, :2]
        if i == 0:
            # A single upright leader, never a page twisting across itself.
            xyz[2, :, :2] = 0.72 * xyz[3, :, :2] + 0.28 * xyz[1, :, :2]
        for point in xyz.reshape(-1, 3)[2:]:
            # Keep every projection in the waist section. Every crossing
            # edge is then inside that section by convex interpolation.
            slope = planes[:, :2] @ point[:2]
            ok = slope > 1.0e-9
            ratio = min(
                np.min(-(planes[ok, 2] * z + planes[ok, 3]) / slope[ok])
                for z in (0.97, max(0.97, point[2]))
            )
            if ratio < 1:
                point[:2] *= ratio * 0.9999
        wide.append((xyz, tex))
    return wide


def break_edge(plant, wide, planes):
    """A recessed stem mass, with a few off-axis shoots across the cut line."""
    shoots = {10, 13, 15, 18, 20, 22} if plant == "Bamboo" else {10, 13, 16, 18, 20, 22}
    result = []
    for i, (p, t) in enumerate(wide):
        xyz = p.copy()
        uv = t.copy()
        rng = Random(7219 + 27 * i + PLANTS.index(plant))
        foot = p[0].mean(0)
        az = atan2(foot[1], foot[0])
        phase = az + (0.48 if plant == "Bamboo" else 1.0)
        # Lopsided sections instead of a circular flare around the root.
        bulge = 0.835 + 0.115 * cos(2 * phase) + 0.070 * sin(3 * phase)
        for j, sign in enumerate((-1, 1)):
            xyz[1, j, :2] *= min(1, bulge + rng.uniform(-0.12, 0.06))
            xyz[1, j, 2] = min(p[2, j, 2] - 0.09, p[1, j, 2] * rng.uniform(0.86, 1.43))
            xyz[2, j, :2] *= min(1, 0.11 + bulge + 0.09 * sign * sin(phase))
            uv[1, j, 0] = (
                np.floor(t[1, j, 0] * 2) + 0.5 + sign * (-1 if not i % 3 else 1) * 0.487
            ) * 0.5
        if i in shoots:
            # Short, complete sprays interrupt the angular trimmed faces.
            # Their leaf tips must be visible at the outside edge, not cut
            # away by a cropped UV at a card boundary.
            tile = np.floor(uv[0] * 2)
            heights = (
                rng.uniform(0.102, 0.18),
                rng.uniform(0.265, 0.37),
                rng.uniform(0.49, 0.83),
            )
            tilt = rng.uniform(-0.16, 0.16)
            for k, (z, width, reach) in enumerate(
                zip(heights, (0.44, 0.54, 0.415), (0.925, 0.994, 0.955), strict=True), 1
            ):
                for j, sign in enumerate((-1, 1)):
                    direction = az + sign * width + tilt * k
                    tip = inside(planes, direction, 0.97, reach)
                    tip[:2] *= min(1, 0.775 / np.linalg.norm(tip[:2]))
                    tip[2] = z * (1 + sign * tilt)
                    xyz[k, j] = tip
                    uv[k, j] = 0.5 * (
                        tile[j] + [0.012 + 0.976 * j, (0.754, 0.39, 0.011)[k - 1]]
                    )
            uv[0, :, 0] = (tile[:, 0] + [0.15, 0.85]) * 0.5
        result.append((xyz, uv))
    return result


def models(plant, original, *, strict=False, edge=False):
    if plant not in PLANTS or len(original) != 3 or (strict and edge):
        raise ValueError("Need a registered hedge with three levels")
    planes = hull(original)
    near = arrays(original[0])[0].reshape(24, 4, 2, 3)
    strips = [ribbons(plant, i, r[0], near[0, -1], planes) for i, r in enumerate(near)]
    if not strict:
        strips = broaden(plant, strips, planes)
        if edge:
            strips = break_edge(plant, strips, planes)
    result = []
    for lod, (count, rows) in enumerate(zip(STRIPS, ROWS, strict=True)):
        choice = ([0, 1, 2, 3], [0, 1, 3], [0, 3])[lod]
        distant = lod == 2 and not strict
        active = range(count)
        if distant:
            # Four bent strips retain the lower silhouette at sixteen
            # triangles. All eight buried vertices are exact V9 contacts.
            active = FAR[plant]
            rows = 3
            choice = [0, 1, 3]
        pos, uv, indices = [], [], []
        for i in active:
            xyz, tex = strips[i]
            if distant:
                tex = tex.copy()
                center = (np.floor(tex[:, :, 0] * 2) + 0.5) * 0.5
                tex[:, :, 0] = center + 0.785 * (tex[:, :, 0] - center)
            base = len(pos)
            pos.extend(xyz[choice].reshape(-1, 3))
            uv.extend(tex[choice].reshape(-1, 2))
            for k in range(base, base + 2 * (rows - 1), 2):
                indices.extend((k, k + 2, k + 1, k + 1, k + 2, k + 3))
        result.append(
            {
                "pos": np.round(np.array(pos) * 100, 5).tolist(),
                "uv": np.round(uv, 8).tolist(),
                "indices": indices,
            }
        )
    validate(plant, original, result, strict=strict)
    return result


def validate(plant, original, trial, *, strict=False):
    """Freeze soil positions, respect the near envelope and LOD budgets."""
    planes = hull(original)
    support = ConvexHull(np.vstack([arrays(m)[0][:, :2] for m in original])).equations
    for lod, (old, new) in enumerate(zip(original, trial, strict=True)):
        p, uv, ids = arrays(new)
        ref, _, topology = arrays(old)
        count, rows = STRIPS[lod], ROWS[lod]
        if lod == 2 and not strict:
            count, rows = 4, 3
            ref = ref.reshape(8, 2, 2, 3)[list(FAR[plant])].reshape(-1, 3)
            topology = arrays(original[1])[2][:16]
        if (
            p.shape != (count * rows * 2, 3)
            or uv.shape != (len(p), 2)
            or not np.isfinite(p).all()
            or not np.isfinite(uv).all()
            or not np.array_equal(ids, topology)
        ):
            raise ValueError("Invalid strip topology")
        if not np.array_equal(p[p[:, 2] < 0], ref[ref[:, 2] < 0]):
            raise ValueError("Changed buried attachments")
        upper = p if strict else p[(p[:, 2] >= 0.97) | (p[:, 2] < 0)]
        if np.max(upper @ planes[:, :3].T + planes[:, 3]) > 1.0e-7:
            raise ValueError("Exceeded original convex envelope")
        if (
            not strict
            and np.max(p[:, :2] @ planes[:, :2].T + 0.97 * planes[:, 2] + planes[:, 3])
            > 1.0e-7
        ):
            raise ValueError("Escaped waist section")
        if np.max(p[:, :2] @ support[:, :2].T + support[:, 2]) > 1.0e-7:
            raise ValueError("Exceeded horizontal envelope")
        tile = np.floor(uv * 2)
        if (
            np.any(tile[:, 1] != PLANTS.index(plant))
            or np.any((tile[:, 0] < 0) | (tile[:, 0] > 1))
            or np.any(np.ptp(tile[ids], axis=1) > 0)
            or np.any(abs(uv * 2 - tile - 0.5) > 0.493)
        ):
            raise ValueError("Escaped botanical tile")
        a, b, c = p[ids].transpose(1, 0, 2)
        if np.min(np.linalg.norm(np.cross(b - a, c - a), axis=1)) < 0.001:
            raise ValueError("Degenerate branch")
        if np.any(np.diff(p[:, 2].reshape(count, rows, 2), axis=1) <= 0):
            raise ValueError("Inverted row")


def prepare(*, strict=False, edge=False):
    """Construct a separate standard viewer kit. Never write through to V9."""
    files = source()
    for plant in PLANTS:
        for lod, mesh in enumerate(
            models(plant, baseline(files, plant), strict=strict, edge=edge)
        ):
            files[f"{plant}/grass-{lod}.json"] = json.dumps(
                mesh, separators=(",", ":")
            ).encode()
    pins = {name: sha(data) for name, data in files.items()}
    manifest = (json.dumps(pins, sort_keys=True, indent=2) + "\n").encode()
    for name, data in {**files, "hashes.json": manifest}.items():
        f = (EDGE / "kit" if edge else LAB / "first/kit" if strict else KIT) / name
        f.parent.mkdir(exist_ok=True, parents=True)
        if not f.exists() or f.read_bytes() != data:
            f.write_bytes(data)
    return sha(manifest)


if __name__ == "__main__":
    print(prepare())
