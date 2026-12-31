"""Verify the final Stage IR rows and decoded preview independently of fitting."""

import json
import shutil

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_civil as civil
from integrations import growth_audit_plants as plants
from integrations import growth_audit_sight as sight
from integrations import sector_c as option
from integrations import sector_c_camera as camera
from integrations import sector_c_sites as sample
from scripts import growth_view
from touge.acr import _require
from touge.project import sha

src = sample.src
motion = sample.motion
UP = sample.ORIGIN[2]


def new_spacing(xy, radius):
    """Check near-coincident stems and summed envelope distances separately."""
    pairs = cKDTree(xy).query_pairs(4.0, output_type="ndarray")
    _require(np.all((radius > 0) & (radius < 1.55)), "Unexpected crown sizes")
    i, j = pairs.T
    distance = np.linalg.norm(xy[i] - xy[j], axis=1)
    gap = distance - 0.60 * (radius[i] + radius[j])
    _require(np.all((distance >= 0.33) & (gap >= -1e-6)), "Overlapping new growth")
    return {
        "new_root_m": float(distance.min(initial=4)),
        "spacing_spare_m": float(gap.min(initial=1)),
    }


def boundary(records, peer):
    """A pair can straddle a sharp bend without sharing the same station."""

    def coords(rows):
        return np.array([[r[2], -r[4], r[12]] for r in rows], float)

    records = coords(records)
    other = coords([json.loads(line) for line in peer.read_bytes().splitlines()])
    _require(
        np.all(records[:, 2] < 2) and np.all(other[:, 2] < 8),
        "Unexpected reach for seam",
    )
    pairs = cKDTree(records[:, :2]).sparse_distance_matrix(
        cKDTree(other[:, :2]), 6, output_type="ndarray"
    )
    reach = 0.5 * (records[pairs["i"], 2] + other[pairs["j"], 2]) + 0.0125
    spare = pairs["v"] - np.maximum(0.33, reach)
    _require(np.all(spare >= 0), "Seam conflicts with " + str(peer))
    return {
        "sha256": sha(peer),
        "pairs_6m": len(spare),
        "minimum_pivot_m": float(pairs["v"].min()) if len(pairs) else None,
        "minimum_spare_m": float(spare.min()) if len(spare) else None,
    }


def packets(records):
    return np.frombuffer(
        b"".join(growth_view.encode_patch(r) for r in records), motion.INSTANCE
    )


def sizes(packed, bounds):
    """Verify the quantised packet even with alternative cards and full wind."""
    meta = json.loads((motion.WEB / "index.json").read_bytes())
    kit = json.loads(motion.packet(motion.WEB, meta["lod"])) + [None] * 16
    for family in ("hedges", "mats"):
        kit += json.loads(motion.packet(motion.WEB, meta[family]["lod"]))
    result = {"standard": motion.check_sizes(packed, bounds, kit, UP)}
    at = np.isin(packed["model"], [24, 25])
    for key, pin in option.VARIANTS.items():
        packet = json.loads((motion.WEB / f"lab-{key}.json").read_bytes())["lod"]
        _require(packet["file"] == pin, "Alternate geometry changed")
        pair = json.loads(motion.packet(motion.WEB, packet))
        models = dict(zip((24, 25), pair, strict=True))
        result[key] = motion.check_sizes(packed[at], bounds[at], models, UP)
    return result


def contact(probe, frames, packed, clouds):
    """Check raw and decoded feet directly. The two paths use different axes."""
    count = 0
    minimum = np.inf
    maximum = 0
    for k, cloud in clouds.items():
        ids = np.flatnonzero(packed["model"] == option.WEB_IDS[k])
        feet = cloud[cloud[:, 2] < 0]
        _require(len(feet) > 0, "Missing roots")
        for i in range(0, len(ids), 512):
            group = ids[i : i + 512]
            a = frames[group]
            b = packed[group]
            corners = feet @ a[:, 3:].reshape(-1, 3, 3)
            exact = corners + (a[:, None, :3] - [0, 0, UP])
            encoded = motion.oriented(b, feet)[1] + b["xyz"][:, None, :]
            for pts in (exact, encoded):
                p = pts.reshape(-1, 3)
                burial = probe(p[:, :2]) - p[:, 2]
                _require(
                    np.all((burial >= 0.009) & (burial < (0.321 if k < 2 else 0.151))),
                    "Floating or deeply buried foot",
                )
                count += len(p)
                minimum = min(minimum, burial.min())
                maximum = max(maximum, burial.max())
    return {
        "foot_queries": count,
        "embed_min_m": float(minimum),
        "embed_max_m": float(maximum),
    }


def registered_sites(data, signals, rows, frame, records):
    idx = rows["site"]
    xy = frame[:, :2]
    labels = np.asarray([r[1] for r in records])
    _require(
        len(np.unique(idx)) == len(idx) == len(records)
        and len({r[0] for r in records}) == len(records)
        and all(r[0].startswith("sector-c-") for r in records)
        and np.array_equal(xy, data["xy"][idx])
        and np.array_equal(labels, np.asarray(option.TEMPLATES)[rows["type"]]),
        "Unknown, misplaced or repeated record",
    )
    trial = src.SOURCE / "trial.npy"
    _require(sha(trial) == camera.TRIAL, "Reference holds changed")
    allowed = np.load(trial, mmap_mode="r").ravel()[data["address"][idx]]
    _require(
        np.all(allowed == civil.TRIAL.index("candidate")),
        "Original pilot hold at source address",
    )
    tall = rows["type"] < 2
    observed = np.where(tall, signals["understory_m"][idx], signals["low_m"][idx])
    maximum = rows["high"] - data["terrain"][idx, 0]
    _require(
        np.all(observed >= maximum)
        and np.all(signals["soil"][idx] >= 3)
        and np.all(np.abs(signals["bias"][idx]) < 0.10)
        and np.all(signals["rms"][idx] < 0.15)
        and np.all(np.abs(data["residual"][idx]) <= 0.25),
        "Insufficient LP evidence",
    )
    clock = data["timed"][idx]
    _require(np.all(sample.inside(sample.AREA, clock)), "Out of sector")
    return {
        "first_timed_m": float(clock.min()),
        "last_timed_m": float(clock.max()),
        "survey_cells": len(np.unique(np.floor(xy + sample.ORIGIN[:2]), axis=0)),
        "least_soil_hits": int(signals["soil"][idx].min()),
        "closest_to_observed_ceiling_m": float(np.min(observed - maximum)),
        "max_soil_error_m": float(abs(data["residual"][idx]).max()),
        "left": int(data["left"][idx].sum()),
        "paved_0_1_4_8_16_32": np.histogram(
            data["paved"][idx], bins=[0, 1, 4, 8, 16, 32]
        )[0].tolist(),
    }


def terrain(work, frames, packed, clouds):
    with sample.growth_surface.open_surface(
        meshes=sample.display(), directory=work / "tin"
    ) as query:
        checks = contact(query, frames, packed, clouds)
        ground = query(frames[:, :2], full=True)
        _require(np.all(np.isin(ground[:, 3], [1, 2, 3])), "Missing soil or rock")
    with sample.growth_surface.open_surface(
        meshes=sample.physical(), directory=work / "collision"
    ) as query:
        delta = np.abs(query(frames[:, :2]) - ground[:, 0])
        _require(np.all(delta <= 0.15), "Physical ground offset")
    checks["worst_physical_delta_m"] = float(delta.max())
    checks["max_bank_deg"] = float(
        np.degrees(np.arctan(np.linalg.norm(ground[:, 1:3], axis=1))).max()
    )
    return checks


def locations(bounds, height, data, rows):
    xy = bounds[:, :2]
    r = bounds[:, 4]
    anchors = rows["site"]
    q = sample.growth_limits.load().query(xy)
    keep = q.allowed(r, height)
    keep &= option.FIELD.brush.guard(
        data["guide"][anchors], data["timed"][anchors], r, data["left"][anchors], []
    )
    _require(
        keep.all()
        and np.all(q.hard_m > r + 0.10)
        and np.all(q.soft_m > r + 0.12)
        and np.all(q.pavement_m > r + 1.12),
        "New civil or protection hold",
    )
    old = sample.footprints((xy.min(0), xy.max(0)))
    spare, nearest = sample.free_radius(xy, old)
    _require(np.all(spare >= r), "Older root overlap")
    return {
        **new_spacing(xy, r),
        "nearest_old_root_m": float(nearest.min()),
        "earlier_radius_spare_m": float((spare - r).min()),
        "min_hard_m": float((q.hard_m - r).min()),
        "min_soft_m": float((q.soft_m - r).min()),
        "min_paved_m": float((q.pavement_m - r).min()),
    }


def screens(work, bounds):
    _require(
        sha(src.SOURCE / "sight.bin") == option.summit.SIGHT_PIN, "Sightlines changed"
    )
    work.mkdir(parents=True, exist_ok=True)
    bounds.astype("<f8").tofile(work / "bounds.bin")
    (work / "Census.csproj").write_text(camera.road.PROJECT, encoding="utf8")
    (work / "Census.cs").write_text(camera.probe.CORE + sight.SIGHT, encoding="utf8")
    camera.run(
        work,
        "build",
        "Census.csproj",
        "-c",
        "Release",
        "-o",
        "out",
        "-m:1",
        "-p:UseSharedCompilation=false",
        "--nologo",
    )
    camera.run(work, "out/Census.dll", src.SOURCE.resolve(), work.resolve(), "sight")
    result = sight.inspect(work)
    result["diameter"] = sight.diameter(work)
    _require(
        not any(v["overlaps"] for v in result.values()), "Protected ray obstruction"
    )
    rays, total = motion.endpoints(motion.LAB / "probe", motion.PROFILE, False)
    conflicts = motion.broad_phase(rays, bounds)
    _require(len(conflicts) == 0, "Road target obstruction")
    result["road"] = {
        "planned": total,
        "clear": len(rays),
        "volume_hits": len(conflicts),
    }
    return result


def verify(folder, peers=()):
    work = folder / "verified"
    receipt = json.loads((folder / "receipt.json").read_bytes())
    _require(
        sha(folder / "plants.jsonl") == receipt["plant_sha256"]
        and sha(folder / "fit.npz") == receipt["fit_sha256"],
        "Edited placement study",
    )
    d, v = option.source()
    rows = np.load(folder / "fit.npz")["rows"]
    records = [
        json.loads(r) for r in (folder / "plants.jsonl").read_bytes().splitlines()
    ]
    packed = packets(records)
    frame = src.transforms([r[2:12] for r in records])
    source = registered_sites(d, v, rows, frame, records)
    models, _ = option.clouds()
    names = np.asarray([r[1] for r in records])
    tagged = {option.TEMPLATES[k]: value for k, value in models.items()}
    union = plants.fitted(frame, names, tagged)
    height = np.asarray([r[13] for r in records])
    envelope = np.c_[
        frame[:, :2], rows["low"] + UP, frame[:, 2] + height, [r[12] for r in records]
    ]
    _require(
        np.all(union[:, 2] >= envelope[:, 2] + 0.006)
        and np.all(union[:, 3:] <= envelope[:, 3:] - 0.006),
        "Unbounded alternate shape",
    )
    proof = {
        "plant_sha256": receipt["plant_sha256"],
        "count": len(records),
        "survey": source,
        "wind_corners": sizes(packed, envelope),
        "positions": locations(envelope, height, d, rows),
        "seams": {peer.as_posix(): boundary(records, peer) for peer in peers},
    }
    print(proof, flush=True)
    proof["sight"] = screens(work / "volume", envelope)
    proof["ground"] = terrain(work, frame, packed, models)
    (folder / "verification.json").write_text(
        json.dumps(proof, indent=2) + "\n", encoding="utf8"
    )
    print(proof["ground"], proof["sight"], flush=True)
    return proof


def issue(folder, output):
    """Publish only the exact screened revision to the local section handoff."""
    pin = sha(folder / "plants.jsonl")
    _require(
        pin == "255751bfc252c006f841fc1cf004132d3ffcadb536a55a15fa1ece0db7667740",
        "Register a fresh review before replacing this section",
    )
    data = {}
    for file in ("receipt.json", "verification.json", "camera.json"):
        obj = json.loads((folder / file).read_bytes())
        _require(obj["plant_sha256"] == pin, "Stale check for " + file)
        data[file] = obj
    _require(
        data["receipt.json"]["fit_sha256"] == sha(folder / "fit.npz")
        and data["verification.json"]["count"]
        == data["receipt.json"]["checks"]["accepted"]
        and data["camera.json"]["measurements"]["roots"]
        == data["verification.json"]["count"],
        "Different candidate populations",
    )
    for base in camera.BASE:
        _require(
            data["camera.json"][base]["new_pavement_pixels"] == 0,
            "New shoulder occlusion requires review",
        )
    output.mkdir(exist_ok=True, parents=True)
    for file in (
        "receipt.json",
        "verification.json",
        "camera.json",
        "fit.npz",
        "plants.jsonl",
    ):
        existing = output / file
        if existing.exists():
            if file == "verification.json":
                # Peers can be issued after the initial handoff. Keep that first
                # snapshot and record today's crossings in the revision folder.
                original = json.loads(existing.read_bytes())
                current = dict(data[file])
                original.pop("seams")
                current.pop("seams")
                _require(original == current, "Previous local measurements differ")
            else:
                _require(
                    sha(existing) == sha(folder / file),
                    "Previous section handoff differs",
                )
        else:
            shutil.copyfile(folder / file, existing)
        print(file, sha(existing))


if __name__ == "__main__":
    candidate = sample.HOME / "revision"
    peers = [sample.HOME.parent / name / "plants.jsonl" for name in ("b", "d")]
    verify(candidate, [p for p in peers if p.is_file()])
    camera.replay(candidate)
    issue(candidate, sample.HOME)
