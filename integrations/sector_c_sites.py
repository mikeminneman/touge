"""Survey visible shoulder gaps against the signed plants, air returns and terrain.

All calculations use local east and north in metres, up relative to the
Skyline frame. Survey elevations become absolute only at the exchange boundary.
No terrain, registered root, hold or motion mask is changed.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import (
    art_control,
    brush_survey,
    grass_field,
    growth_atlas,
    growth_limits,
    growth_species,
    growth_surface,
)
from integrations import growth_audit_evidence as ev
from integrations import growth_audit_source as src
from integrations import growth_banks as banks
from integrations import growth_sites as sites
from integrations import sector_c_review as review
from integrations import sky_wind_pins as motion
from touge import art_boundary, terrain_ir
from touge.acr import _require
from touge.project import sha

HOME = review.HOME
AREA = (review.START, review.STOP)
ORIGIN = np.asarray(art_control.ORIGIN)
DIGEST = {
    "source/axis.npy": growth_atlas.AXIS,
    "source/samples.bin": "8868bb6c64084aaa52b87984144c0f5002517668bcb046153d4662b7a8c23892",
    "source/evidence.npy": "c5fe581e7c3ba4f2ffdc70e6368dede550ec03d909c29bb57e3631c34c2a2a6a",
    "source/surface.bin": "e6a723cd71b2a1ccd9752287cca764ad39dbcf4d613280eecfa204eb5562c141",
    "source/mesh.bin": "86465880eb623bcefd44b872fc632fa7d806fb0f39aadce816663161388291b1",
    "source/civil.npy": "d21d25ebf62c2c3ebbf0bdef638b26947788b47c17a566c3628f48eb6a748169",
    "v7/view.bin": "7779e711322420797553a7842fc651e8e9dcfc2b8314cf18bcbc74fbde29a5b0",
    "v9-paired/view.bin": "84fbb7ebf22a9973d10670f31c144535328feae38296813436cfe6a9612ab85f",
    "v9-paired/coverage.bin": "b9cfa9e44d2f5a9d5d257ce30b87f73b63a8189ed06b48fe315368a771852e8b",
}


def footprints(bounds):
    """Load all original, strict and optional roots near the candidate area."""
    web = motion.WEB
    _require(sha(web / "index.json") == motion.PROFILE["index"], "Unexpected release")
    meta = json.loads((web / "index.json").read_bytes())
    lo, hi = bounds
    plants = []
    for key in ("parent", "proposal", "habitat"):
        for cell in meta[key]["cells"]:
            c = np.asarray(cell["xy"]) * 128
            if np.any(c > hi + 50) or np.any(c + 128 < lo - 50):
                continue
            p = np.frombuffer(motion.packet(web, cell), motion.INSTANCE)
            _require(
                len(p) == cell["n"] and np.all(p["size"][:, 3] < 12),
                "Invalid footprint",
            )
            plants.append(
                np.c_[p["xyz"][:, :2], p["size"][:, 3], p["kind"] & 3, p["model"]]
            )
    result = np.vstack(plants).astype(float)
    # Budget for binary16 envelope quantisation and float32 world positions.
    result[:, 2] += np.maximum(0.004, 0.001 * result[:, 2])
    return result


def free_radius(xy, plants):
    """Guarantee 33 cm between pivots and half the summed radii for low plants.

    Mature crowns may shelter the understory. Reserve trunk space instead.
    Every neighbour matters, including taller shapes behind a smaller one.
    """
    gap = np.full(len(xy), 2.8)
    tree = plants[:, 3] == 2
    dist = np.full(len(xy), np.inf)
    if tree.any():
        d = cKDTree(plants[tree, :2]).query(xy)[0]
        gap[d < 0.68] = 0
        gap = np.minimum(gap, 1.8 * d - 0.50)
        dist = np.minimum(dist, d)
    low = plants[~tree]
    if len(low):
        index = cKDTree(low[:, :2])
        dist = np.minimum(dist, index.query(xy)[0])
        gap[dist < 0.33] = 0
        reach = (2.8 + low[:, 2].max()) * 0.5 + 0.025
        for start in range(0, len(xy), 4096):
            group = cKDTree(xy[start : start + 4096])
            pairs = group.sparse_distance_matrix(index, reach, output_type="ndarray")
            np.minimum.at(
                gap, start + pairs["i"], 2 * pairs["v"] - low[pairs["j"], 2] - 0.025
            )
    return gap, dist


def display():
    """Read the packed Detailed surface from the prior offline survey."""
    path = src.SOURCE / "mesh.bin"
    _require(sha(path) == DIGEST["source/mesh.bin"], "Unregistered terrain")
    names = {1: "mixed", 12: "grass", 13: "dirt", 5: "rock", 14: "rock_verge"}
    meshes = {}
    with path.open("rb") as f:
        for _ in range(struct.unpack("<i", f.read(4))[0]):
            slot, n, m = struct.unpack("<iii", f.read(12))
            if slot not in names:
                f.seek(12 * (n + m), 1)
                continue
            v = np.fromfile(f, "<f4", 3 * n).reshape(-1, 3).astype(float)
            v[:, 2] -= ORIGIN[2]
            faces = np.fromfile(f, "<i4", 3 * m).reshape(-1, 3)
            meshes[names[slot]] = v, faces
    _require(set(meshes) == set(growth_surface.GROUND), "Missing terrain group")
    return meshes


def physical():
    """Use the independent collision mesh in the same origin as the visual query."""
    ref = src.checked(src.ARCHIVE / "index.json", src.event_ground.PREVIEW)
    registration = src.checked(*art_control.RECORDS[art_control.RELEASE][:2])
    stage = Path(registration["stage"])
    _require(
        sha(stage / "collision.glb") == ref["hashes"]["collision.glb"]
        and sha(stage / "stage.json") == ref["hashes"]["stage.json"],
        "Wrong collision registration",
    )
    _, doc, payload = terrain_ir._read(stage)
    ground, faces = terrain_ir._arrays(doc, payload, 1, terrain_ir.GRASS)
    return {"mixed": (collision_positions(ground), faces)}


def collision_positions(ground):
    """Stage IR E, absolute LAS height, south to local ENU in metres."""
    return ground[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, ORIGIN[2]]


def select(d, mask):
    return {k: a[mask] for k, a in d.items()}


def review_samples(area):
    for name, hash_value in DIGEST.items():
        _require(sha(src.ROOT / name) == hash_value, "Survey input changed " + name)
    axis = np.load(src.SOURCE / "axis.npy")
    ids = np.flatnonzero((axis[:, 2] >= area[0] - 2) & (axis[:, 2] < area[1] + 2))
    idx = (ids[:, None] * 128 + np.arange(128)).ravel()
    a = np.load(src.SOURCE / "evidence.npy", mmap_mode="r").ravel()[idx]
    civil = np.load(src.SOURCE / "civil.npy", mmap_mode="r").ravel()[idx]
    xy = (
        np.memmap(src.SOURCE / "samples.bin", "<f4", mode="r")
        .reshape(-1, 2)[idx]
        .astype(float)
    )
    strict = ev.mapped(src.ROOT / "v7/view.bin", ev.VIEW).ravel()[idx]
    opt = ev.mapped(src.ROOT / "v9-paired/view.bin", ev.VIEW).ravel()[idx]
    cov = ev.mapped(src.ROOT / "v9-paired/coverage.bin", ev.COVER).ravel()[idx]
    ground = ev.mapped(src.SOURCE / "surface.bin", ev.SURFACE).ravel()[idx]
    screen = (a["reason"] == 0) & (a["protection"] == 0) & (a["signals"] & 12 > 0)
    screen &= (
        (civil["hard_m"] > 0.50) & (civil["soft_m"] > 0.47) & (ground["grade"] < 1.16)
    )
    screen &= (strict["seen"] > 0) & (opt["seen"] > 0)
    exposed = opt["plant"] == 0
    unmasked = (cov["flags"] & 2) == 0
    clear = (cov["flags"] & 5) == 0
    # Near and middle holes include openings between existing alpha silhouettes.
    # Preserve the optional layer and reject even its hidden, overlapping roots.
    screen &= clear | unmasked | exposed
    return select(
        {
            "address": idx,
            "xy": xy,
            "left": idx % 128 < 64,
            "guide": axis[idx // 128, 0],
            "watched": strict["seen"],
            "unmasked": unmasked,
            "exposed": exposed,
            "clear": clear,
            "offset": 0.25 + 0.5 * (idx % 64),
        },
        screen,
    )


def inside(area, timed):
    """One station can belong to only one of two adjacent sectors."""
    return (timed >= area[0]) & (timed < area[1])


def relocate(d, area):
    """One bounded perturbation anchored in EN metres. Reproject all proposals."""
    xy = d["xy"]
    a = (xy + ORIGIN[:2]) * 11
    delta = np.column_stack([banks.hills.noise(a, k) - 0.5 for k in (911, 476)])
    xy = np.round(xy + 0.38 * delta, 5)
    s = art_boundary.station(np.c_[xy, np.zeros(len(xy))], art_control.path())
    path = art_control.WEB / "timing.json"
    _require(sha(path) == sites.TIMING, "Changed survey clock")
    samples = np.array(json.loads(path.read_bytes())["samples"])
    timed = np.interp(s.guide, *samples.T)
    keep = inside(area, timed) & ((s.left > 0) == d["left"])
    keep &= (np.abs(s.guide - d["guide"]) <= 5) & (s.distance >= 5.2)
    keep &= banks.field.brush.guard(s.guide, timed, np.zeros(len(timed)), d["left"], [])
    return select(dict(d, xy=xy, timed=timed, guide=s.guide, distance=s.distance), keep)


def observe(d):
    pos = d["xy"] + ORIGIN[:2]
    z = d["terrain"][:, 0] + ORIGIN[2]
    grid, field = sites.read_evidence()
    residual, obs = sites.observations(pos, z, grid, field)
    direct = field[grid.index(pos)]
    height = banks.observations(d["xy"], banks.hills.g.ROOT / "strata")
    _require(sha(grass_field.ZONES) == brush_survey.MOE, "Changed vegetation map")
    labels = brush_survey.labels(json.loads(grass_field.ZONES.read_bytes()), pos)
    habitat = growth_species.habitat_groups(labels)
    grade = np.linalg.norm(d["terrain"][:, 1:3], axis=1)
    keep = (
        np.isfinite(residual)
        & (abs(residual) <= 0.25)
        & (direct["rms"] < 0.19)
        & (obs[:, 0] >= 5)
    )
    keep &= np.isin(habitat, ["wood", "mixed", "bamboo", "scrub", "grass"])
    keep &= (grade < 1.13) & ((direct["low"] >= 3) | (direct["middle"] >= 3))
    values = dict(
        d,
        residual=residual,
        grade=grade,
        obs=obs,
        observed=height,
        low=direct["low"],
        middle=direct["middle"],
        upper=direct["upper"],
        habitat=habitat,
    )
    return select(values, keep)


def candidates(out=HOME, area=AREA):
    d = review_samples(area)
    counts = {"survey_gap": len(d["xy"])}
    d = relocate(d, area)
    xy = d["xy"]
    population = footprints((xy.min(0), xy.max(0)))
    gap, distance = free_radius(xy, population)
    d = select(dict(d, space=gap, nearest=distance), gap > 0.32)
    counts["room"] = len(d["xy"])
    q = growth_limits.load().query(d["xy"])
    d = select(
        dict(d, hard=q.hard_m, soft=q.soft_m, paved=q.pavement_m),
        (q.hard_m > 0.46) & (q.soft_m > 0.45) & (q.pavement_m >= 1.80),
    )
    counts["civil"] = len(d["xy"])
    with growth_surface.open_surface(
        meshes=display(), directory=out / "visual"
    ) as query:
        terrain = query(d["xy"], full=True)
    d = select(
        dict(d, terrain=terrain), np.isfinite(terrain).all(1) & (terrain[:, 3] <= 3)
    )
    d = observe(d)
    counts["survey_supported"] = len(d["xy"])
    with growth_surface.open_surface(
        meshes=physical(), directory=out / "physical"
    ) as query:
        z = query(d["xy"])
    delta = z - d["terrain"][:, 0]
    d = select(dict(d, collision=delta), np.isfinite(delta) & (abs(delta) <= 0.15))
    counts["physical"] = len(d["xy"])
    return d, counts


def main():
    HOME.mkdir(parents=True, exist_ok=True)
    d, counts = candidates()
    _require(counts["physical"] > 0, "No verified contact")
    file = HOME / "prospects.npz"
    np.savez_compressed(file, **d)
    result = {
        "counts": counts,
        "inputs": DIGEST,
        "preview": motion.PROFILE["index"],
        "civil": growth_limits.MANIFEST,
        "evidence": sites.EVIDENCE,
        "vegetation": brush_survey.MOE,
        "height": banks.hills.STRATA,
        "sha256": sha(file),
    }
    (HOME / "prospects.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print(counts, sha(file))


if __name__ == "__main__":
    main()
