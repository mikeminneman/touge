"""Keep original V9 artwork where a hedge envelope reaches a driving sightline.

Positions are local east, north in metres. The first pass conservatively
ignores height. Edge then clips 3D volumes at absolute survey heights.
"""

import csv
import json
import zlib

import numpy as np
from scipy.spatial import ConvexHull, cKDTree
from scipy.spatial.transform import Rotation

from integrations import sky_bamboo as art
from integrations.sky_bamboo_road import AUDIT, PINS, ROAD

PACKETS = art.ROOT / "site/generated/projects/skyline/growth"
DTYPE = np.dtype(
    [
        ("xyz", "<3f4"),
        ("q", "<4i2"),
        ("scale", "<3f2"),
        ("radius", "<f2"),
        ("height", "<f2"),
        ("model", "u1"),
        ("flags", "u1"),
        ("seed", "<u4"),
    ]
)
MARGIN = 0.04


def packet(record):
    key = record["file"]
    if (
        len(key) != 68
        or not key.endswith(".bin")
        or any(c not in "0123456789abcdef" for c in key[:-4])
    ):
        raise ValueError("Bad V9 packet")
    data = art.checked(PACKETS / key, key[:-4])
    if record["compressed"]:
        data = zlib.decompress(data)
    if len(data) != record["size"]:
        raise ValueError("Wrong packet size")
    return data


def read():
    meta = json.loads(art.checked(art.V9 / "index.json", art.V9_SHA))
    if meta["hedges"]["sha256"] != art.BASE_SHA:
        raise ValueError("Original kit binding changed")
    roots = []
    names = []
    for family in ("proposal", "habitat"):
        for rec in meta[family]["cells"]:
            if rec["trees"]:
                continue
            rows = np.frombuffer(packet(rec), DTYPE)
            if len(rows) != rec["n"]:
                raise ValueError("Unexpected plant count")
            use = np.flatnonzero(np.isin(rows["model"], [24, 25]))
            if len(use):
                roots.append(rows[use])
                names.extend((rec["file"], int(i), family) for i in use)
    plants = np.concatenate(roots)
    if len({name[:2] for name in names}) != 52359 or len(plants) != 52359:
        raise ValueError("Wrong V9 population")
    return plants, names


def transforms(plants):
    rot = Rotation.from_quat(plants["q"].astype(float)).as_matrix()
    return rot * np.array([1, -1, 1])[None, :, None] * plants["scale"][:, None, :]


def contact_map(plants):
    """Cross-identify every packed root with the full precision V9 audit."""
    frames = []
    for name in ("cards", "supplement"):
        pin = PINS[f"road-visibility/v9/{name}.bin"]
        data = np.frombuffer(art.checked(ROAD / (name + ".bin"), pin), "<f4").reshape(
            -1, 13
        )
        frames.append(data[np.isin(data[:, 0], [8, 9])])
    records = np.vstack(frames)
    d, idx = cKDTree(plants["xyz"][:, :2]).query(records[:, 1:3])
    if (
        len(idx) != len(plants)
        or np.max(d) > 0.001
        or len(np.unique(idx)) != len(idx)
        or not np.array_equal(records[:, 0] + 16, plants["model"][idx])
    ):
        raise ValueError("V9 packet / audit position mismatch")
    order = np.argsort(idx)
    origin = json.loads(art.checked(art.V9 / "index.json", art.V9_SHA))["origin"][2]
    if (
        np.max(abs(records[order, 3] - (plants["xyz"][:, 2].astype(float) + origin)))
        > 0.001
    ):
        raise ValueError("V9 vertical datum or pivot mismatch")
    audit = records[order, 4:].reshape(-1, 3, 3).transpose(0, 2, 1)
    if np.max(np.abs(audit - transforms(plants))) > 0.002:
        raise ValueError("V9 frame mismatch")
    return idx, audit


def bounds(plants, audit, *, edge=False):
    """Compare registered half-precision extents with both transformed meshes."""
    files = art.source()
    screen = transforms(plants)
    radius = plants["radius"].astype(float)
    report = {}
    for number, plant in enumerate(art.PLANTS, 24):
        ii = np.flatnonzero(plants["model"] == number)
        old = art.baseline(files, plant)
        new = art.models(plant, old, edge=edge)
        trial = np.vstack([art.arrays(row)[0] for row in new])
        original = np.vstack([art.arrays(row)[0] for row in old])
        radius_gap = height_gap = old_radius_gap = top_gap = bottom_gap = 10.0
        for i in range(0, len(ii), 256):
            ids = ii[i : i + 256]
            for basis in [audit, screen]:
                xyz = trial @ basis[ids].transpose(0, 2, 1)
                xyz0 = original @ basis[ids].transpose(0, 2, 1)
                if min(xyz0[:, :, 2].min(), xyz[:, :, 2].min()) < -0.45:
                    raise ValueError("Hedge below the guard depth")
                r = np.linalg.norm(xyz[:, :, :2], axis=2).max(1)
                h = xyz[:, :, 2].max(1)
                radius_gap = min(radius_gap, float((plants["radius"][ids] - r).min()))
                height_gap = min(height_gap, float((plants["height"][ids] - h).min()))
                old_radius_gap = min(
                    old_radius_gap,
                    float((np.linalg.norm(xyz0[:, :, :2], axis=2).max(1) - r).min()),
                )
                top_gap = min(top_gap, float((xyz0[:, :, 2].max(1) - h).min()))
                bottom_gap = min(
                    bottom_gap,
                    float((xyz[:, :, 2].min(1) - xyz0[:, :, 2].min(1)).min()),
                )
        if (
            min(radius_gap, height_gap) < 0
            or min(old_radius_gap, top_gap, bottom_gap) < -1e-6
        ):
            raise ValueError("Trial exceeds protected radius or height")
        report[plant] = {
            "count": len(ii),
            "minimum_radius_margin_m": radius_gap,
            "minimum_height_margin_m": height_gap,
            "radial_reduction_min_m": old_radius_gap,
            "top_reduction_min_m": top_gap,
            "base_reduction_min_m": bottom_gap,
        }
    return radius, report


def corridor(axis, xy, radii):
    """Sweep a 2D hull from each neutral eye over complete left/right targets.

    Treat the larger driver offset as an extra start point on both sides.
    Include the bracketing endpoints of all samples through 40 timed metres.
    Expanding each halfspace by a radius is conservative at corners.
    """
    tree = cKDTree(xy)
    station = np.full(len(xy), -1, int)
    margin = np.full(len(xy), np.inf)
    times = axis[:, 2]
    for n in range(0, len(axis) - 1, 5):
        end = min(
            len(axis), int(np.searchsorted(times, times[n] + 40, side="right")) + 1
        )
        center = axis[n, 3:5]
        edge = axis[n:end, 6:10].reshape(-1, 2)
        envelope = np.vstack([edge, axis[n:end, 3:5]])
        extent = np.linalg.norm(envelope - center, axis=1).max()
        ids = np.array(
            tree.query_ball_point(center, extent + radii.max() + MARGIN), int
        )
        if not len(ids):
            continue
        p = ConvexHull(envelope).equations
        gap = (xy[ids] @ p[:, :2].T + p[:, 2]).max(1) - radii[ids]
        update = (gap <= MARGIN) & (gap < margin[ids])
        station[ids[update]] = n
        margin[ids[update]] = gap[update]
    return station, margin


def clip_sections(axis, n):
    """Local 3D frusta for the full carriageway through 40 timed metres.

    Follow the piecewise linear V9 axis through each actual vertex. The
    road audit accepts a pavement hit only within 1 m of the axis height.
    Split at 5 m intervals to avoid adding a chord across an inside bend.
    """
    time = axis[:, 2]
    last = min(time[-1], time[n] + 40)
    first = time[n]
    eye = axis[n, 3:6] + [0.0, 0.0, 1.33]
    while first < last:
        end = min(first + 5, last)
        start = np.searchsorted(time, first, side="right")
        stop = np.searchsorted(time, end)
        caps = np.stack(
            [np.interp([first, end], time, col) for col in axis[:, 3:].T], axis=1
        )
        section = np.vstack((caps, axis[start:stop, 3:]))
        edges = np.vstack(
            [
                np.c_[section[:, j : j + 2], section[:, 2] + dz]
                for j in (0, 3, 5)
                for dz in (-1.01, 1.01)
            ]
        )
        yield ConvexHull(np.vstack([eye, edges])).equations
        first = end


def refine(axis, plants, station, margin):
    """Separate near-road volumes from the empty space across bends."""
    from integrations.growth_bend_review import rays
    from integrations.growth_hills_views import cylinders

    index = json.loads(art.checked(art.V9 / "index.json", art.V9_SHA))
    path = np.frombuffer(packet(index["drive"]), "<f8").reshape(-1, 6)
    pos = plants["xyz"].astype(float)
    pos[:, 2] += index["origin"][2]
    xy = pos[:, :2]
    # Include every old foot. The downward reach is below 45 cm in the
    # checked population. The extra 4.5 cm matches the bend replay.
    low = pos[:, 2] - 0.495
    high = pos[:, 2] + plants["height"].astype(float) + 0.045
    radius = plants["radius"].astype(float) + 0.045
    elevated, _ = cylinders(rays(path), xy, low, high, radius)
    pooled = np.flatnonzero(station >= 0)
    tree = cKDTree(xy[pooled])
    result = np.full(len(xy), -1, int)
    distances = np.full(len(xy), np.inf)
    reason = np.full(len(xy), "raised_driver_approaches", dtype="U40")
    for n in range(0, len(axis) - 1, 5):
        center = axis[n, 3:5]
        end = min(
            len(axis),
            int(np.searchsorted(axis[:, 2], axis[n, 2] + 40, side="right")) + 1,
        )
        box = axis[n:end, 6:10].reshape(-1, 2)
        extent = np.linalg.norm(box - center, axis=1).max()
        ids = pooled[tree.query_ball_point(center, extent + radius.max())]
        ids = ids[result[ids] < 0]
        if not len(ids):
            continue
        for planes in clip_sections(axis, n):
            norm = np.linalg.norm(planes[:, :2], axis=1)
            distance = (
                xy[ids] @ planes[:, :2].T + planes[:, 3] - radius[ids, None] * norm
            )
            distance += np.minimum(
                low[ids, None] * planes[:, 2], high[ids, None] * planes[:, 2]
            )
            gap = distance.max(1)
            hits = ids[gap <= 1e-5]
            result[hits] = n
            distances[hits] = gap[gap <= 1e-5]
            reason[hits] = "neutral_road_section_40m"
    # Keep a separate reason for any extra raised corridor beyond the
    # neutral sweep. An eye from the 2D pass is context for this subset.
    extra = elevated & (result < 0)
    result[extra] = np.maximum(0, station[extra])
    distances[extra] = margin[extra]
    return result, distances, reason


def generate(*, edge=False):
    directory = art.EDGE if edge else art.LAB
    plants, names = read()
    idx, audit = contact_map(plants)
    radii, stats = bounds(plants, audit, edge=edge)
    axis = (
        np.frombuffer(
            art.checked(AUDIT / "source/axis.bin", PINS["source/axis.bin"]), "<f4"
        )
        .reshape(-1, 10)
        .astype(float)
    )
    station, margin = corridor(axis, plants["xyz"][:, :2].astype(float), radii)
    reasons = np.full(len(plants), "pavement_sight_envelope_40m")
    if edge:
        station, margin, reasons = refine(axis, plants, station, margin)
    digest = art.prepare(edge=edge)
    packets = {}
    with (directory / "holds.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            (
                "file",
                "row",
                "family",
                "binding",
                "timed_eye_m",
                "station",
                "radius_m",
                "halfspace_margin_m",
                "reason",
            )
        )
        for i in sorted(np.flatnonzero(station >= 0), key=names.__getitem__):
            file, row, family = names[i]
            packets.setdefault(file, []).append(row)
            writer.writerow(
                (
                    file,
                    row,
                    family,
                    int(plants["model"][i]),
                    round(axis[station[i], 2], 4),
                    station[i],
                    round(radii[i], 5),
                    round(margin[i], 5),
                    reasons[i],
                )
            )
    payload = {"v9_sha256": art.V9_SHA, "kit_sha256": digest, "packets": packets}
    data = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    (directory / "holds.json").write_bytes(data)
    np.save(directory / "retained.npy", station[idx] >= 0, allow_pickle=False)
    stats["kit_sha256"] = digest
    stats["holds_sha256"] = art.sha(data)
    stats["packets"] = len(packets)
    stats["held"] = int((station >= 0).sum())
    stats["changed"] = int((station < 0).sum())
    for kind in ["proposal", "habitat"]:
        pick = np.array([row[2] == kind for row in names])
        stats[kind] = [int(pick.sum()), int((pick & (station >= 0)).sum())]
    print(stats)
    (directory / "guard.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf8"
    )
    return station


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge", action="store_true")
    generate(edge=parser.parse_args().edge)
