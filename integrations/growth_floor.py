"""Close supported gaps below the taller understory, including mown meadows.

No camera masks are used. Shape and density respond to local support, slope,
earlier low plant locations, distance from paving and existing tall growth.
No groundcover is inferred on asphalt, protected sites or unsupported soil.
"""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_blend as blend
from integrations import growth_field as field
from integrations import growth_habitat as habitat
from integrations import growth_mix as mix
from integrations import growth_openings as oc
from integrations import growth_weave as weave
from integrations.growth_sites import require
from integrations.growth_surface import HOME, open_surface
from touge.project import sha

OUT = HOME / "floor"
SOURCES = {
    "shortbank": "9dcf54de33dd19e78d0644fdcd38f793993d21654bf6035db41bc6ab3917d538",
    "thickets": "973f3809d0698a9006ac245be628ae293f81acb0a511fab2fee5d1898d257789",
}


def references():
    doc = blend.registered(HOME / "v5/ticket.json", oc.V5)
    refs = {
        layer["name"]: mix.positions(Path(layer["file"])) for layer in doc["layers"]
    }
    for layer, pin in SOURCES.items():
        path = oc.OUT / (layer + ".jsonl")
        require(sha(path) == pin, "Changed hedge trial")
        refs[layer] = mix.positions(path)
    return refs


def residual_sites(data, refs):
    xy = data["xy"]
    d = data["pavement_m"]
    s, grade, _, direct = field.eligible(data, data["hard_m"])
    valid = (
        (s == 0)
        & direct
        & (d > 0.58)
        & (d <= 17.5)
        & (data["terrain"][:, 3] <= 2)
        & (grade < 1.26)
    )
    support = data["obs"]
    valid &= (support[:, 0] >= 4) & (
        (support[:, 1:].max(1) >= 2)
        | np.isin(data["habitat"], ["wood", "grass", "bamboo", "scrub"])
    )
    ids = np.flatnonzero(valid)
    p = xy[ids]
    # Tall fan centres accept a low companion. Avoid expending the same
    # geometry in a spot where short, broad groundcover was already fitted.
    mat = ("carpet", "mown", "skirt", "verge", "turf", "lip", "under")
    low = ("near", "middle", "start")
    trees = ("groves", "companions")
    woody = ("banks", "reinforce", "shortbank", "thickets")

    def distance(layers):
        return cKDTree(np.vstack([refs[k] for k in layers])).query(p)[0]

    patch = (
        0.5
        + 0.28 * np.sin(p[:, 0] * 0.65 + p[:, 1] * 0.68)
        + 0.22 * np.cos(p[:, 0] * 0.84 - p[:, 1] * 0.71)
    )
    mask = distance(mat) > (0.36 + 0.27 * patch + 0.018 * d[ids])
    mask &= distance(low) > (0.205 + 0.013 * d[ids])
    mask &= distance(trees) > 0.45
    mask &= distance(woody) > 0.185
    return ids[mask]


def distribution(data, ids, step):
    """Lower, spreading cut forms fill between the previous upright sprays."""
    d = data["pavement_m"][ids]
    xy = data["xy"][ids]
    g = np.linalg.norm(data["terrain"][ids, 1:3], axis=1)
    raw, _, _, yaw = weave.shape(data, ids, 1)
    dry = raw == "Straw"
    phase = banks.hills.noise(xy * 15, 25)
    patch = (
        0.5
        + 0.28 * np.sin(0.67 * xy[:, 0] + 0.71 * xy[:, 1])
        + 0.22 * np.cos(0.43 * xy[:, 0] - 0.36 * xy[:, 1])
    )
    shorn = (d < 1.2) | (data["soft_m"][ids] < 0.86)
    # A continuous base of blade tips, with a few warm dead stems under
    # living cover. Very short plants stay underneath narrow view openings.
    width = 1.14 + 0.46 * phase + 0.22 * patch
    width = np.minimum(width, np.maximum(0.13, (data["hard_m"][ids] - 0.10) / 0.76))
    height = 0.53 + 0.43 * patch + 0.14 * phase
    width = np.where(
        shorn, np.minimum(width, 0.125 * np.hypot(1.0, g) / np.maximum(0.09, g)), width
    )
    height = np.where(shorn, 0.42 + 0.15 * phase, height)
    return (
        np.where(dry, "Straw", "Skirt"),
        width * (0.63 if step else 1.0),
        height * (0.83 if step else 1.0),
        yaw + 0.73,
    )


def choose(rows, data, status):
    valid = np.flatnonzero(status < 2)
    idx = rows["site"][valid]
    p = data["xy"][idx]
    d = data["pavement_m"][idx]
    # A higher priority for uncontroversial positions prevents a scenic
    # exception from consuming all of the nearby strict viewing budget.
    jitter = banks.hills.noise(p * 15, 39)
    reach = 0.31 + 0.11 * jitter + 0.017 * d
    priority = (status[valid] == 0) * 1.5 + jitter + 0.13 * rows["radius"][valid]
    pick = banks.select(p, reach, priority, spacing=0.55)
    return valid[pick]


def generate(output=OUT):
    require(output.resolve().is_relative_to(HOME.resolve()), "Private study path only")
    output.mkdir(parents=True, exist_ok=False)
    refs = references()
    data = habitat.lattices()
    candidates = residual_sites(data, refs)
    print("Gaps with supporting evidence", len(candidates), flush=True)
    kit = weave.models()
    with open_surface(directory=output / "sampler") as query:
        rows = np.concatenate(
            [
                weave.fit_group(
                    query,
                    kit,
                    data,
                    candidates[i : i + 10000],
                    distribution=distribution,
                )
                for i in range(0, len(candidates), 10000)
            ]
        )
    print("Contact and civil", len(rows), flush=True)
    rays = oc.registered_rays()
    # The same water and skyline tests as the tall understory. Batching
    # limits the size of the angular join when an entire stand lines up.
    xy = data["xy"][rows["site"]]
    status = oc.classify(field.control.ORIGIN[2], xy, rows, *rays)
    chosen = choose(rows, data, status)
    ready = rows[chosen]
    print("Status", np.bincount(status), "spaced", len(ready), flush=True)
    clear = oc.replay_lake(ready, data)
    ready = ready[clear]
    status2 = status[chosen][clear]
    eyes = rays[0][:, 0] - [0, 0, field.control.ORIGIN[2]]
    target = np.array(field.FUJI) - field.control.ORIGIN
    legacy = field.brush.summit_clear(
        eyes,
        target,
        data["xy"][ready["site"]],
        ready["low"],
        ready["high"],
        ready["radius"],
    )
    require(np.array_equal(legacy, status2 == 0), "Summit projection mismatch")
    result = {
        "base": oc.V5,
        "parents": SOURCES,
        "eligible": len(candidates),
        "fitted": len(rows),
        "classes": np.bincount(status, minlength=4).tolist(),
        "water_recheck_held": int((~clear).sum()),
    }
    for key, sel in (("floor", legacy), ("shelter", ~legacy)):
        path = weave.save(key, data, ready[sel], output)
        ids = ready["site"][sel]
        bend = (
            data["left"][ids]
            & (data["timed"][ids] >= 11250)
            & (data["timed"][ids] < 11275)
        )
        result[key] = {
            "sha256": sha(path),
            "rows": len(ids),
            "bend_left": int(bend.sum()),
        }
    mix.put(output / "report.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    generate(**vars(parser.parse_args()))
