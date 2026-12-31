"""Independent measured-reach replay against registered civil clearances.

The road survey remains unchanged. A reference-sized obstacle test supplies
context for empty spots and cannot reclassify them as covered.
"""

import csv
import json
from collections import Counter

import numpy as np

from integrations import growth_audit_source as src
from integrations import growth_limits as limits
from integrations.growth_audit_evidence import SHAPE
from touge.acr import _require

HEIGHT = 0.18
REF_RADIUS = 0.20
TALL_RADIUS = 0.40
CODES = ("open", "short", "hold")
FIELD = [
    ("kind", "u1"),
    ("hard", "u1"),
    ("soft", "u1"),
    ("hard_m", "<f4"),
    ("soft_m", "<f4"),
]


def evaluate(q):
    """Reference footprint of small cut grass, taller field and neither."""
    flat = q.allowed(REF_RADIUS, HEIGHT)
    tall = q.allowed(TALL_RADIUS, 0.8)
    _require(not (tall & ~flat).any(), "Inconsistent civil categories")
    return np.where(tall, 0, np.where(flat, 1, 2))


def prepare():
    index = limits.load()
    n = int(np.prod(SHAPE))
    xy = np.fromfile(src.SOURCE / "samples.bin", "<f4").reshape(n, 2)
    flags = np.zeros(n, dtype=FIELD)
    names = [""]
    for a in range(0, n, 50000):
        k = slice(a, a + 50000)
        q = index.query(xy[k])
        flags["kind"][k] = evaluate(q)
        for key, reason, d in (
            ("hard", q.hard_reason, q.hard_m),
            ("soft", q.soft_reason, q.soft_m),
        ):
            flags[key + "_m"][k] = d
            labels, inv = np.unique(reason, return_inverse=True)
            names.extend(str(x) for x in labels if x not in names)
            flags[key][k] = np.array([names.index(v) for v in labels])[inv]
        if a % 500000 == 0:
            print("civil", a, n, flush=True)
    np.save(src.SOURCE / "civil.npy", flags.reshape(SHAPE))
    record = {"registration": limits.VERSION, "names": names, "states": CODES}
    (src.SOURCE / "civil.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf8"
    )


def labels():
    record = json.loads((src.SOURCE / "civil.json").read_bytes())
    _require(
        record["registration"] == limits.VERSION and tuple(record["states"]) == CODES,
        "Changed civil registration",
    )
    return record["names"]


def profiles(files, total):
    """Only the signed layer named turf may use the optional lawn openings."""
    turf = np.zeros(total, bool)
    if files is not None:
        start = 0
        for row in files:
            stop = start + row["count"]
            _require(start <= stop <= total, "Wrong number of input instances")
            turf[start:stop] = row["layer"] == "turf"
            start = stop
        _require(start == total, "Missing instance group")
    return turf


def replay(folder, files=None):
    """Recheck claimed sizes and the separately measured geometry by plant ID."""
    index = limits.load()
    proposed = np.fromfile(folder / "declared.bin", "<f8").reshape(-1, 5)
    mesh = np.fromfile(folder / "bounds.bin", "<f8").reshape(-1, 5)
    _require(
        len(mesh) == len(proposed) > 0 and np.array_equal(proposed[:, :2], mesh[:, :2]),
        "Mismatched additive IDs",
    )
    denied = Counter()
    over = 0
    total = len(mesh)
    turf = profiles(files, total)
    alternate = None
    released = 0
    if turf.any():
        from integrations import growth_limits_selective as selected

        alternate = selected.load()
    failed = np.zeros(total, bool)
    predicted = np.zeros(total, bool)
    with (folder / "civil.csv").open("w", encoding="utf8", newline="") as fp:
        output = csv.writer(fp)
        output.writerow(
            (
                "index",
                "declared_failure",
                "measured_failure",
                "pivot_above_m",
                "radius_m",
                "hard_m",
                "hard_feature",
                "soft_m",
                "soft_feature",
            )
        )
        for i in range(0, total, 25000):
            k = slice(i, i + 25000)
            ent = mesh[k]
            root = proposed[k]
            height = ent[:, 3] - root[:, 2]
            _require(np.all(height >= 0), "Asset has no upper geometry")
            # A pass at the maximum of both radii and both heights proves both
            # envelopes clear. Resolve only potential conflicts by distance.
            radius = np.maximum(root[:, 3], ent[:, 4])
            tall = np.maximum(root[:, 4], height)
            possible = ~index.allowed(ent[:, :2], radius, tall)
            if not possible.any():
                continue
            q = index.query(ent[:, :2])
            x = ~q.allowed(root[:, 3], root[:, 4])
            y = ~q.allowed(ent[:, 4], height)
            active = turf[k]
            if active.any():
                lawn = alternate.query(ent[active, :2])
                basic = int(np.sum(active & (x | y)))
                x[active] = ~lawn.allowed(root[active, 3], root[active, 4])
                y[active] = ~lawn.allowed(ent[active, 4], height[active])
                released += basic - int(np.sum(active & (x | y)))
                for key in ("hard_m", "hard_reason", "soft_m", "soft_reason"):
                    getattr(q, key)[active] = getattr(lawn, key)
            predicted[k] = x
            failed[k] = y
            idx = np.flatnonzero(x | y)
            over += len(idx)
            for j in idx:
                output.writerow(
                    (
                        i + j,
                        int(predicted[i + j]),
                        int(failed[i + j]),
                        height[j],
                        ent[j, 4],
                        q.hard_m[j],
                        q.hard_reason[j],
                        q.soft_m[j],
                        q.soft_reason[j],
                    )
                )
                if failed[i + j]:
                    hard = ent[j, 4] + (0.025 if height[j] <= 0.18 else 0.08)
                    denied[
                        str(
                            q.hard_reason[j]
                            if q.hard_m[j] <= hard
                            else q.soft_reason[j]
                        )
                    ] += 1
    return {
        "registration": limits.VERSION,
        "roots": total,
        "failed": int(failed.sum()),
        "selective_registration": selected.VERSION if alternate else None,
        "turf_roots": int(turf.sum()),
        "selective_only": released,
        "declared_failed": int(predicted.sum()),
        "failed_either": over,
        "features": dict(denied),
    }


# Fixed ancillary layer. Every station remains in the main counts.
TRIAL = ("no_ground", "unknown", "held", "civil", "sightline", "candidate")


def potential(terrain, observed, clearance):
    """Predict where a small tuft warrants a contact check.

    Include the narrow verge but keep the civil exclusion on the edge.
    Reject missing survey, unregistered vegetation, foldbacks and steep cuts.
    """
    ground = (terrain["slot"] != 0) & (terrain["z"] - terrain["lowest"] <= 0.03)
    known = (observed["signals"] & 2 != 0) & np.isin(observed["habitat"], [1, 2, 3])
    hold = (
        (observed["protection"] != 0)
        | np.isin(terrain["slot"], [5, 14])
        | (terrain["grade"] >= np.tan(np.deg2rad(55)))
    )
    return np.select(
        [~ground, ~known, hold, clearance["kind"] == 2], [0, 1, 2, 3], default=5
    ).astype("u1")


def possible():
    """Test a 20 cm radius trial at supported points against protected rays."""
    from integrations import growth_audit_probe as probe
    from integrations.growth_audit_evidence import SURFACE, mapped

    folder = src.ROOT / "trial"
    folder.mkdir(exist_ok=True)
    terrain = mapped(src.SOURCE / "surface.bin", SURFACE).ravel()
    observed = np.load(src.SOURCE / "evidence.npy", mmap_mode="r").ravel()
    clearance = np.load(src.SOURCE / "civil.npy", mmap_mode="r").ravel()
    trial = potential(terrain, observed, clearance)
    ids = np.flatnonzero(trial == 5)
    xy = np.memmap(src.SOURCE / "samples.bin", "<f4", mode="r", shape=(len(trial), 2))
    with (folder / "bounds.bin").open("wb") as sink:
        for a in range(0, len(ids), 50000):
            ix = ids[a : a + 50000]
            z = terrain["z"][ix].astype(float)
            np.c_[xy[ix], z - 0.12, z + HEIGHT, np.full(len(ix), REF_RADIUS)].astype(
                "<f8"
            ).tofile(sink)
    probe.run(folder, "sight")
    with (folder / "obstructions.csv").open(encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            trial[ids[int(row["index"])]] = 4
    np.save(src.SOURCE / "trial.npy", trial.reshape(SHAPE))
    print(
        "reference tuft",
        dict(
            zip(TRIAL, np.bincount(trial, minlength=len(TRIAL)).tolist(), strict=True)
        ),
        flush=True,
    )
