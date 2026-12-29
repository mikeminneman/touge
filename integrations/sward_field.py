"""Join the two reviewed sward studies and the screened Nagao approach.

Run python -m integrations.sward_field to build the field, or add --check-roots
for a read-only replay of the issued field against each LOD's buried endpoints.
This writes no game files and never changes the authoring inputs or B43 meshes.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import grass_field as gf
from integrations import nagao_native, nagao_slopes, sward
from integrations import susuki_height as height
from touge.acr import _require
from touge.project import sha

ROOT = sward.ROOT / "v1"
OUTPUT = Path(".work/skyline/sward-toll")
ASSETS = "bc0d71433bd51ab9b7b4e2fcdf97cb4b998d58294bca5afd28db59a4d3a5eb9e"
PINS = {
    "Nagao": "cebda106bdd80452d27a1e95b0ff6e3d972735d89a43d94cbfc2de0b65cce140",
    "Minami": "02cd8d94ce39f43225ed61ea4896689decc470cf6791f03adacf168697874d2c",
    "Approach": "001cc76835243789c034eabbca00f899f73f1b78497864c0619b4b39c3638a74",
}
TYPES = (*height.SHAPES, "Cover")


def pinned(path, pin):
    _require(sha(path) == pin, f"Changed sward input {path.name}")
    return gf.vc._read(path)


def load_models():
    root = ROOT / "assets"
    assets = pinned(root / "hashes.json", ASSETS)
    _require(
        all(sha(root / name) == pin for name, pin in assets.items()),
        "Changed sward assets",
    )
    models = {
        k: [gf.vc._read(root / k / f"grass-{i}.json") for i in range(3)] for k in TYPES
    }
    png = ROOT / "Nagao/studio/Study/long_color.png"
    _require(
        sha(png) == "dd282bfa943ee678778fd33e1a3d0bda55a2b10a58d952f60fdfbb7147562ab6",
        "Changed height atlas",
    )
    tops = {k: height.heights(models[k][0], png) for k in height.SHAPES}
    return models, tops


def row(item):
    """Read Stage IR east, survey height, south into field convention."""
    tr = item["transform"]
    x, h, south = tr["position"]
    a, c, b, w = tr["rotation"]
    sx, sz, sy = tr["scale"]
    values = [x, -south, h, -a, -b, -c, w, sx, sy, sz]
    _require(
        item["kind"] == "basic"
        and item["tag"] is None
        and tr["matrix"] is None
        and np.isfinite(values).all()
        and min(sx, sy, sz) > 0
        and abs(np.linalg.norm(values[3:7]) - 1) < 1e-6,
        "Invalid grass transform",
    )
    return values


def pilot(name, study, reference):
    _require(
        study["site"] == name
        and set(study["groups"]) == set(TYPES)
        and all(study[k] == reference[k] for k in ("origin", "frame"))
        and study["collision"] is False
        and study["template_root"] == "/Game/TougeBrush/Sward"
        and study["cull_cm"] == [10000, 15000],
        "Unregistered study",
    )
    control = {r["id"]: r for r in reference["instances"]}
    items = []
    labels = []
    for k, rows in study["groups"].items():
        for item in rows:
            _require(item["template"] == "touge_susuki_" + k.lower(), "Wrong variant")
            if k == "Cover":
                x, y = row(item)[:2]
                _require(
                    item["id"] == "sward_" + gf.native.digest([name, x, y])[:16],
                    "Changed cover ID",
                )
            else:
                _require(
                    item["id"] in control
                    and control.pop(item["id"])["transform"] == item["transform"],
                    "Missing or moved pilot root",
                )
            labels.append(k)
            items.append(item)
    _require(not control, "Lost pilot roots")
    return items, np.array([row(r) for r in items]), np.asarray(labels)


def spacing(extension, existing):
    """Replay the same variable-width exclusion for every cross-band pair."""

    def widths(rows):
        upright = Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, 2, 2]
        return rows[:, 7:9].min(1) * upright

    x, y = widths(extension), widths(existing)
    a, b = cKDTree(extension[:, :2]), cKDTree(existing[:, :2])
    # Any pair farther away than this cannot minimise the exclusion margin.
    nearest = float(b.query(extension[:, :2])[0].min())
    pairs = a.sparse_distance_matrix(
        b, nearest + 0.55 * (x.max() + y.max()), output_type="coo_matrix"
    )
    margin = float((pairs.data - 0.55 * (x[pairs.row] + y[pairs.col])).min())
    _require(margin >= 0, "Cross-band root spacing conflict")
    return {"nearest_m": nearest, "margin_m": margin}


def distances(path, grid, xy):
    t = gf.sites._station(path, xy)
    i = np.searchsorted(path[:, 0], t).clip(0, len(path) - 1)
    left, right = grid[i, -1, :2], grid[i, 0, :2]
    normal = left - right
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    side = np.sum((xy - (left + right) * 0.5) * normal, axis=1) > 0
    return t, np.sum(np.where(side[:, None], xy - left, right - xy) * normal, axis=1)


def compose():
    extension = pinned(nagao_slopes.TRIAL, PINS["Approach"])
    records, patches, labels = [], [], []
    reports = {}
    for name, original in (
        ("Nagao", nagao_slopes.ORIGINAL),
        ("Minami", height.studio.STUDY / "field.json"),
    ):
        study = pinned(ROOT / name / "studio/Study/native.json", PINS[name])
        ref = pinned(original, study["control"])
        _require(
            all(extension[k] == ref[k] for k in nagao_native.PARENT_KEYS),
            "Different study base",
        )
        items, rows, types = pilot(name, study, ref)
        records.extend(items)
        patches.append(rows)
        labels.append(types)
        reports[name] = dict(Counter(types.tolist()))
    extra = np.asarray(extension["patches"])
    _require(
        extension["timed_m"] == [200, 650]
        and len(extra) == 5804
        and [row(r) for r in extension["instances"]] == extra.tolist(),
        "Changed approach register",
    )
    joins = {
        kind: spacing(extra, patches[0][mask])
        for kind, mask in (
            ("cover", labels[0] == "Cover"),
            ("pilot", labels[0] != "Cover"),
        )
    }
    print("Spacing", joins, flush=True)
    models, tops = load_models()
    stamp = {k: extension[k] for k in ("archive", "frame", "preview")}
    config = gf.vc._read(height.JOB)
    _require(
        sha(gf.PREVIEW / "index.json") == stamp["preview"]
        and sha(Path(config["plant_plan"])) == config["plant_sha256"],
        "Changed display or plant control",
    )
    prepared, index, info = gf.survey.inputs(height.JOB, gf.FOLDER, gf.PREVIEW)
    stage, _, _, features, path, axis, origin, grid, terrain = info
    _require(
        index["frame"] == stamp["frame"]
        and index["origin"] == extension["origin"]
        and stage["validation"]["native_cover"]["plan_sha256"]
        == extension["base_plan_sha256"],
        "Wrong survey origin",
    )
    parent = gf.brush.registered_parent(
        gf.vc._read(Path(config["plant_plan"])), stage, index
    )
    eyes = path[:, 1:4] + [0, 0, 1.32]
    targets = np.asarray(parent["targets"]) - origin
    t, d = distances(path, grid, extra[:, :2])
    _require(
        t.min() >= 200
        and t.max() <= 650
        and (d > 20).sum() == extension["stats"]["beyond_20_m"],
        "Outside approach window",
    )
    tilt = Rotation.from_quat(extra[:, 3:7]).as_matrix()[:, 2, 2]
    scale = extra[:, 9] / tilt
    kinds = height.distribute(extra[:, :2], d, scale, tops)
    held = height.screen(extra, origin, kinds, models, eyes, targets, stamp)
    _require(
        np.all(kinds[d <= 4] == "Cut")
        and np.isin(kinds[d < 5.4], ["Cut", "Fringe"]).all(),
        "Raised flowering grass on the shoulder",
    )
    print("Approach", Counter(kinds), held, flush=True)
    for item, k in zip(extension["instances"], kinds, strict=True):
        records.append(dict(item, template="touge_susuki_" + k.lower()))
    patches.append(extra)
    labels.append(kinds)
    reports["Approach"] = dict(Counter(kinds.tolist()))
    rows = np.vstack(patches)
    types = np.concatenate(labels)
    _require(
        len({r["id"] for r in records}) == len(rows) == 21782
        and not {r["id"] for r in records}.intersection(
            r["id"] for r in stage["objects"]["instances"]
        ),
        "Unexpected or duplicate population",
    )
    height.screen(rows, origin, types, models, eyes, targets, stamp, strict=True)
    proof = verify_terrain(
        rows, types, prepared, stage, features, axis, origin, grid, terrain
    )
    return {"instances": records}, {
        "groups": reports,
        "held_as_cut": held,
        "joins": joins,
        "origin": origin.tolist(),
        "frame": stamp["frame"],
        "pins": PINS,
        "assets": ASSETS,
        "summit_eyes": len(eyes),
        "approach_limits": [float(t.min()), float(t.max())],
        **proof,
    }


def verify_terrain(rows, types, prepared, stage, features, axis, origin, grid, terrain):
    _, lines, *_ = gf.vc._cables(
        stage, gf.vc._read(prepared / "roadside-review.json"), features, origin, axis
    )
    up = Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, :, 2]
    slope = np.c_[-up[:, 0], up[:, 1]] / up[:, 2:3]
    local = rows.copy()
    local[:, 2] -= origin[2]
    radius, _, _ = gf.envelope(local[:, 2], slope, rows[:, 7:])
    kind = np.zeros(len(rows), int)
    clear, pave, cable = gf.vc._clearance(
        grid, lines, features, origin, rows[:, :2], radius, kind, kind.astype(bool)
    )
    _require(
        clear.all() and pave.min() > 0.78 and cable.min() > 0.36,
        "Lost shoulder, drain or cable clearance",
    )
    ground, _ = gf.sites._surface(*terrain, local[:, :2])
    burial = ground - local[:, 2]
    _require(
        np.isfinite(burial).all() and burial.min() > -0.001 and burial.max() < 0.071,
        f"Root registration failed {np.nanmin(burial)} {np.nanmax(burial)}",
    )
    embed = sward.ground(local[types == "Cover"], terrain)
    _require(
        np.isfinite(embed).all() and embed.min() > 0.005 and embed.max() < 0.141,
        "Lost cover contact",
    )
    return {
        "pavement_m": float(pave.min()),
        "cable_m": float(cable.min()),
        "pivot_depth_m": [float(burial.min()), float(burial.max())],
        "cover_depth_m": [float(embed.min()), float(embed.max())],
        "cover_ends": int(embed.size),
    }


def contact(rows, terrain, roots):
    """Test each distinct stem end in east, north, local height in metres."""
    rot = Rotation.from_quat(rows[:, 3:7]).as_matrix()
    offsets = (rows[:, None, 7:] * roots) @ rot.transpose(0, 2, 1)
    ends = rows[:, None, :2] + offsets[:, :, :2] * [1, -1]
    z, _ = gf.sites._surface(*terrain, ends.reshape(-1, 2))
    depth = z.reshape(len(rows), -1) - offsets[:, :, 2] - rows[:, 2, None]
    _require(np.isfinite(depth).all() and depth.min() > 0, "Floating or unseen root")
    return depth


def check_roots():
    """Independent check from the actual Stage IR transforms and native LODs."""
    proof = gf.vc._read(OUTPUT / "field-proof.json")
    records = pinned(OUTPUT / "field.json", proof["field_sha256"])["instances"]
    models, _ = load_models()
    index = pinned(gf.PREVIEW / "index.json", height.studio.PREVIEW)
    _require(
        proof["origin"] == index["origin"]
        and proof["frame"] == index["frame"]
        and proof["pins"] == PINS
        and proof["assets"] == ASSETS,
        "Wrong root register",
    )
    v, f = gf.sites._mesh(gf.PREVIEW, index, "ground")
    results = {}
    for name, lods in models.items():
        points = np.vstack([level["pos"] for level in lods]) / 100
        roots = np.unique(points[points[:, 2] < 0], axis=0)
        rows = np.array(
            [row(r) for r in records if r["template"] == "touge_susuki_" + name.lower()]
        )
        rows[:, 2] -= index["origin"][2]
        depths = []
        for chunk in np.array_split(rows, max(1, (len(rows) + 899) // 900)):
            lo, hi = chunk[:, :2].min(0) - 3, chunk[:, :2].max(0) + 3
            faces = f[(v[f, :2].max(1) >= lo).all(1) & (v[f, :2].min(1) <= hi).all(1)]
            depths.append(contact(chunk, (v, faces), roots))
        z = np.vstack(depths)
        results[name] = {
            "endpoints": z.size,
            "depth_m": [float(z.min()), float(z.max())],
        }
    _require(
        sum(entry["endpoints"] for entry in results.values()) == 2_043_248,
        "Lost or added endpoints",
    )
    return results


def write():
    field, receipt = compose()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    dest = OUTPUT / "field.json"
    raw = (json.dumps(field, separators=(",", ":"), allow_nan=False) + "\n").encode()
    if dest.exists():
        _require(dest.read_bytes() == raw, "Existing field differs")
    else:
        with dest.open("xb") as out:
            out.write(raw)
    receipt["field_sha256"] = sha(dest)
    (OUTPUT / "field-proof.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf8"
    )
    print(receipt)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check-roots", action="store_true")
    if args.parse_args().check_roots:
        print(json.dumps(check_roots(), indent=2))
    else:
        write()
