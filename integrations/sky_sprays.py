"""Select an additional set of V7 shrubs for the original Ridge mesh pair.

Every file key and root index refers to its immutable input packet. No roots,
transforms, geometry or materials are authored here. Rebuild the signed file
with this script and check it independently with sky_sprays_road.
"""

import argparse
import json
import subprocess
import zlib

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_bamboo_ridge as ridge
from integrations import sky_bamboo_ridge_road as prior
from integrations import sky_wind_pins as wind
from integrations.growth_bend_review import eye
from integrations.growth_sites import require
from touge.project import sha

kit = ridge.kit
HOME = kit.WORK / "lab/sprays"
WIND = "45d880369cc83ae3346fc0b205a6defa6a736cefcb4ccf7cc97f6f053e1845da"
CENTRES = (2000, 4700, 7550, 10400, 11940)
RAISED = "c56d7a5bd302099443c8379ce6cc3eadd188064992dbb08d77f19fd8565feb25"


def frozen(names):
    """Retain the original wind holds even if their static silhouette fits."""
    path = kit.ROOT / "site/sky-wind-pins.mjs"
    kit.checked(path, WIND)
    src = """
import {windPins} from "./site/sky-wind-pins.mjs";
console.log(JSON.stringify(Array.from(windPins,([f,ids])=>[f,Array.from(ids)])));
"""
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", src], cwd=kit.ROOT
    )
    held = {(f, k) for f, ids in json.loads(raw) for k in ids}
    return np.array([(f, k) in held for f, k, _ in names])


def repeated(xy, h, model, main):
    """Require two comparable, same-model neighbours within a 2.65 m disc."""
    require(
        len(xy) == len(h) == len(model) == len(main) and np.all(h > 0),
        "Invalid shrub row",
    )
    a, b = cKDTree(xy).query_pairs(2.65, output_type="ndarray").T
    inside = (
        main[a]
        & main[b]
        & (model[a] == model[b])
        & (np.minimum(h[a], h[b]) >= 0.75 * np.maximum(h[a], h[b]))
    )
    return np.bincount(np.r_[a[inside], b[inside]], minlength=len(h)) >= 2


def zones(t):
    """Leave the Nagao, central Ridge and southern bench registrations alone."""
    return ((t >= 700) & (t < 4000)) | ((t >= 7000) & (t < 13050))


def geometry(roots, names, held, drive):
    xy = roots["xyz"][:, :2].astype(float)
    t = ridge.timed(drive, xy)
    centre = eye(drive, t, 0, 0)[:, :2]
    right = eye(drive, t, 1, 0)[:, :2] - centre
    lateral = ((xy - centre) * right).sum(1)
    main = np.array([name[2] == "proposal" for name in names])
    cluster = repeated(xy, roots["height"].astype(float), roots["model"], main)
    reach = main & zones(t) & (np.linalg.norm(xy - centre, axis=1) <= 16)
    return t, lateral, cluster, reach, reach & ~held


def envelopes(roots, t, active, drive, origin):
    """Translate only the timing labels into the unchanged 3850–7150 guard.

    Each included point is at least 200 m from a window endpoint. Sweep
    both directions, including rays from eyes outside the study region.
    """
    raised = np.zeros(len(roots), bool)
    done = raised.copy()
    for centre in CENTRES:
        ids = np.flatnonzero(active & ~done & (np.abs(t - centre) <= 1450))
        if not len(ids):
            continue
        shifted = drive.copy()
        shifted[:, 4] += 5500 - centre
        require(shifted[0, 4] < 3850 and shifted[-1, 4] > 7150, "Short swept path")
        raised[ids] = ridge.raised(shifted, roots[ids], origin)
        done[ids] = True
        print("Two directions", centre, len(ids), int(raised[ids].sum()), flush=True)
    require(np.array_equal(done, active), "Unseen road interval")
    return raised


def reserve(roots, names, t, active, drive, origin, cached):
    path = HOME / "raised.json"
    if cached:
        info = json.loads(kit.checked(path, RAISED))
        result = ridge.resolve(info["packets"], names, ~active)
    else:
        result = envelopes(roots, t, active, drive, origin)
    data = ridge.encode(
        {
            "source": kit.V9_SHA,
            "guard": ridge.HOLDS,
            "packets": ridge.packets(names, result),
        }
    )
    require(RAISED == kit.sha(data), "Different sight reserve")
    save(path, data)
    print("Raised", kit.sha(data), int(result.sum()), flush=True)
    return result


def groups(t, lateral, models, seeds):
    """Vary in small groups. Offset neighbouring bands and split some groups."""
    band = np.floor(np.abs(lateral) / 4).astype(np.int64)
    patch = np.floor((t + 1.37 * band) / 3.8).astype(np.int64)
    key = (
        patch * 73856093
        + band * 19349663
        + (lateral < 0) * 83492791
        + models.astype(np.int64) * 23981
    )
    # Integer mixing keeps each cluster stable under packet reordering.
    mixed = (key ^ (key >> 13)) * 2654435761
    choose = ((mixed ^ (mixed >> 16)) % 10) < 6
    return np.where(seeds % 7 == 0, ~choose, choose)


def compress(names, selected):
    """Zero-based start, count pairs. Adjacent runs must be coalesced."""
    result = {}
    for filename, ids in ridge.packets(names, selected).items():
        ranges = []
        for i in ids:
            if ranges and ranges[-2] + ranges[-1] == i:
                ranges[-1] += 1
            else:
                ranges.extend((i, 1))
        result[filename] = ranges
    return result


def expand(table):
    result = {}
    for filename, values in table.items():
        require(
            isinstance(values, list) and len(values) > 0 and len(values) % 2 == 0,
            "Incomplete runs",
        )
        rows = []
        for start, n in zip(values[::2], values[1::2], strict=True):
            require(
                type(start) is int
                and type(n) is int
                and start >= 0
                and n > 0
                and start + n <= 1_000_000
                and (not rows or start > rows[-1] + 1),
                "Invalid or unmerged run",
            )
            rows.extend(range(start, start + n))
        result[filename] = rows
    return result


def save(path, raw):
    if path.exists():
        require(path.read_bytes() == raw, "Keep earlier Sprays receipt " + path.name)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(raw)


def count(selected, roots):
    return [int(np.sum(selected & (roots["model"] == kind))) for kind in (24, 25)]


def wind_screen(roots, mask, models, up):
    """Check every LOD inside each registered measured volume at all wind phases."""
    label, declared, protected = wind.PROFILE["layers"]["proposal"]
    home = wind.src.ROOT / label
    require(
        sha(home / "declared.bin") == declared
        and sha(home / "bounds.bin") == protected,
        "Changed original volumes",
    )
    raw = np.memmap(home / "declared.bin", mode="r", dtype="<f8").reshape(-1, 5)
    measured = np.memmap(home / "bounds.bin", mode="r", dtype="<f8").reshape(-1, 5)
    ids = np.flatnonzero(mask)
    check = roots[ids].view(wind.INSTANCE)
    dist, idx = cKDTree(raw[:, :3]).query(check["xyz"].astype(float) + [0, 0, up])
    require(
        dist.max() < 0.001 and len(np.unique(idx)) == len(idx),
        "Ambiguous declared rows",
    )
    bounds = wind.register(check, raw[idx], measured[idx], up)
    shapes = {i: models[name] for i, name in enumerate(kit.PLANTS, 24)}
    vertices = wind.check_sizes(check, bounds, shapes, up)
    rays, total = wind.endpoints(wind.LAB / "probe", wind.PROFILE, False)
    hits = wind.broad_phase(rays, bounds)
    unsafe = wind.hold(check, shapes, rays, hits, up)
    safe = mask.copy()
    safe[ids[unsafe]] = False
    return safe, {
        "checked_rows": len(ids),
        "corners": vertices,
        "road_targets": total,
        "open_rays": len(rays),
        "pairs": len(hits),
        "retained_edge": int(unsafe.sum()),
    }


def stable_digest(table):
    """Independent of the order in which a browser receives packet members."""
    return kit.sha(
        json.dumps(table, separators=(",", ":"), sort_keys=True).encode("ascii")
    )


def publish_data(data, chosen):
    roots, names, held, _, _, baseline = data
    parent = ridge.packets(names, baseline)
    original = ridge.packets(names, held)
    intervals = compress(names, chosen)
    require(
        np.array_equal(
            ridge.resolve(expand(intervals), names, held | baseline), chosen
        ),
        "Unstable packet runs",
    )
    doc = {
        "version": 1,
        "registration": kit.V9_SHA,
        "kit": prior.KIT,
        "ridge": stable_digest(parent),
        "held": stable_digest(original),
        "classes": count(chosen, roots),
        "rows": intervals,
    }
    raw = ridge.encode(doc)
    packed = zlib.compress(raw, 9)
    packet = {
        "file": kit.sha(packed) + ".bin",
        "bytes": len(packed),
        "size": len(raw),
        "compressed": True,
    }
    return packed, packet, doc


def build(cached=False):
    data = prior.registration()
    roots, _names, _held, _, origin, baseline = data
    selected, report = choose(data, cached)
    models = ridge.variant()
    selected, wind_test = wind_screen(roots, selected, models, origin)
    print("Moving", wind_test, flush=True)
    bounds = ridge.check(roots, selected, models)
    print("Volumes", bounds, flush=True)
    packed, packet, doc = publish_data(data, selected)
    info = {
        "selection": report,
        "final": count(selected, roots),
        "moving": wind_test,
        "volumes": bounds,
        "packet": packet,
        "base": doc["ridge"],
        "holds": doc["held"],
        "union": int((selected | baseline).sum()),
        "runs": sum(len(v) // 2 for v in doc["rows"].values()),
    }
    save(HOME / packet["file"], packed)
    save(HOME / "select.json", ridge.encode(doc))
    save(HOME / "receipt.json", ridge.encode(info))
    print("Prepared", packet, info["union"], info["runs"], flush=True)
    return info


def choose(data, cached=False):
    roots, names, held, drive, origin, baseline = data
    fixed = frozen(names)
    t, lat, cluster, reach, active = geometry(roots, names, held, drive)
    require(not np.any(active & baseline), "Central selection overlap")
    raised = reserve(roots, names, t, active, drive, origin, cached)
    eligible = active & ~raised & cluster & ~fixed
    selected = eligible & groups(t, lat, roots["model"], roots["seed"])
    report = {
        "zones": int(reach.sum()),
        "old_holds": int((reach & held).sum()),
        "raised": int(raised.sum()),
        "wind_holds": int((active & fixed).sum()),
        "eligible": count(eligible, roots),
        "selected": count(selected, roots),
        "packets": len({f for i, (f, _, _) in enumerate(names) if selected[i]}),
        "bins_50": len(set(np.floor(t[selected] / 50))),
        "left_25": {
            str(m): {
                label: count(mask & (t >= m) & (t < m + 25) & (lat < 0), roots)
                for label, mask in (
                    ("eligible", eligible),
                    ("selected", selected),
                    ("raised", raised),
                )
            }
            for m in (1500, 2700, 9350, 10200, 11150, 12300)
        },
    }
    return selected, report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--cached", action="store_true", help="Use the pinned prior two-way road sweep"
    )
    args = cli.parse_args()
    build(args.cached)


if __name__ == "__main__":
    main()
