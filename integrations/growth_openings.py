"""Compare tall, clipped and low cover where sightline budgets are tight.

Do not treat a landscape-occluded summit as an open vista. Separate every
such exception for review. Keep all water rays, including the two lookouts.
The strict layer is the only one suitable for the default preview.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_summit as peak
from integrations import growth_banks as banks
from integrations import growth_blend as blend
from integrations import growth_field as field
from integrations import growth_habitat as habitat
from integrations import growth_hills_views as views
from integrations import growth_mix as mix
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

V5 = "cb00bb6b2bd5e0e96e00c800b3037e1aa23fdd209b046769dd8cf438ed3c7b50"
OUT = HOME / "openings"
SCENE = "fb47c481f655090f3c351bc16a3014619d512cac2086d4516f97a84b073c8928"


def registered_rays():
    a = peak.src.SOURCE / "sight.bin"
    b = peak.ROOT / "scene.bin"
    require(
        sha(a) == peak.SIGHT_PIN and sha(b) == SCENE, "Changed rendered sightline proof"
    )
    rays = np.fromfile(a, "<f8").reshape(100609, 2, 3)
    blockers = np.fromfile(b, "<i4").reshape(69960, 4)
    # Only real terrain faces count. Disregard old foliage, boxes and civil objects.
    return rays[:69960], rays[69960:], np.any(blockers[:, 1:3] > 0, axis=1)


def classify(z, xy, rows, sky, water, screened):
    """0 full clearance, 1 terrain already screens summit, 2 open summit, 3 lake."""
    status = np.zeros(len(rows), np.uint8)
    if not len(rows):
        return status
    low = rows["low"] + z
    high = rows["high"] + z
    rad = rows["radius"]
    ii, jj, _, _ = peak.contacts(sky, xy, low, high, rad)
    status[ii] = 1
    status[ii[~screened[jj]]] = 2
    water_hit, _ = views.cylinders(water, xy, low - 0.2501, high + 0.2501, rad + 0.2501)
    status[water_hit] = 3
    return status


def spacing(data, ids, known):
    """Avoid an existing centre even when the surrounding leaves overlap."""
    p = data["xy"][ids]
    ok = np.ones(len(ids), bool)
    for keys, radius in [
        (("banks", "reinforce"), 0.76),
        (("groves", "companions"), 0.57),
        (tuple(known), 0.155),
    ]:
        roots = np.vstack([known[k] for k in keys])
        ok &= cKDTree(roots).query(p)[0] > radius
    return ok


def size_class(args, idx, cut):
    ids, labels, width, height, angle = (a[idx] for a in args)
    if cut:
        # A low counterpart beneath the taller shoots. Each compact shape is
        # refitted against the actual slope with unchanged offsets and reserves.
        height = np.minimum(height, 0.97 + 0.112 * np.sin(angle))
        width = np.minimum(width, 0.72 + 0.09 * np.cos(angle))
    return ids, labels, width, height, angle


def choose(xy, rows, status, prior):
    ok = status < 2
    if len(prior):
        ok &= cKDTree(prior).query(xy)[0] > 0.665
    ids = np.flatnonzero(ok)
    priority = rows["high"] - rows["pivot"] + 0.23 * (status == 0)
    pick = banks.select(xy[ids], rows["radius"][ids], priority[ids], spacing=0.368)
    return ids[pick]


def replay_lake(rows, data):
    stamp = {"frame": field.control.FRAME, "archive": 43, "preview": field.PREVIEW}
    return field.gf.lake(
        data["xy"][rows["site"]], rows["radius"], rows["low"], rows["high"], stamp
    )


def generate(output=OUT):
    require(output.resolve().is_relative_to(HOME.resolve()), "Private study only")
    output.mkdir(parents=True, exist_ok=False)
    doc = blend.registered(HOME / "v5/ticket.json", V5)
    refs = {x["name"]: mix.positions(Path(x["file"])) for x in doc["layers"]}
    rays = registered_rays()
    data = habitat.lattices()
    measured = banks.observations(data["xy"], banks.hills.g.ROOT / "strata")
    # Already clear of Detailed controls in candidates(). Apply extra V5
    # checks after the original screen so the V4 spacing is never relaxed.
    args = habitat.candidates(data, measured, refs)
    ids = args[0]
    pending = spacing(data, ids, refs)
    report = {
        "reference": V5,
        "scene": SCENE,
        "sight": peak.SIGHT_PIN,
        "eligible": int(pending.sum()),
    }
    chosen = []
    record = []
    for mode in ("tall", "cut"):
        idx = np.flatnonzero(pending)
        bundle = size_class(args, idx, mode == "cut")
        rows, good = banks.fit_banks(data, data, *bundle, output / "sampler")
        xy = data["xy"][rows["site"]]
        status = classify(field.control.ORIGIN[2], xy, rows, *rays)
        prev = data["xy"][chosen[0]["site"]] if chosen else []
        select = choose(xy, rows, status, prev)
        chosen.append(rows[select])
        record.append(status[select])
        pending[idx[good][status < 2]] = False
        report[mode] = {
            "attempted": len(idx),
            "fitted": len(rows),
            "selected": len(select),
            "status": np.bincount(status, minlength=4).tolist(),
        }
        print(mode, report[mode], flush=True)
    allrows = np.concatenate(chosen)
    status = np.concatenate(record)
    require(
        len(np.unique(allrows["site"])) == len(status), "Clipped and tall root conflict"
    )
    clear = replay_lake(allrows, data)
    report["lake_recheck_held"] = int((~clear).sum())
    allrows = allrows[clear]
    status = status[clear]
    with np.load(field.gf.FOLDER / "mesh.npz") as mesh:
        eyes = mesh["centerline"] + [0, 0, 1.32]
    target = np.array(field.FUJI) - field.control.ORIGIN
    xy = data["xy"][allrows["site"]]
    legacy = field.brush.summit_clear(
        eyes, target, xy, allrows["low"], allrows["high"], allrows["radius"]
    )
    require(np.array_equal(legacy, status == 0), "Summit screen mismatch")
    for key, test in (("shortbank", status == 0), ("thickets", status == 1)):
        report[key] = habitat.write(output, key, allrows[test], data)
    np.savez_compressed(
        output / "geometry.npz",
        xy=xy,
        status=status,
        rows=allrows,
        timed=data["timed"][allrows["site"]],
        left=data["left"][allrows["site"]],
    )
    report["caution"] = (
        "Thickets are optional only. All affect historical padded summit checks where a terrain triangle already crosses the sampled centre ray."
    )
    mix.put(output / "report.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    generate(**vars(parser.parse_args()))
