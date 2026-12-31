"""Check supplementary grass against a signed, isolated lower bench trial.

Read the separate control and proposal packets in east, north, up metres.
Only the road probe uses absolute survey Z. No geometry or viewer writes.
"""

import hashlib
import json
import subprocess

import numpy as np
import shapely as sh

from integrations import sky_roll, sky_tufts
from integrations.sky_tufts import wind
from scripts.growth_view import VERTEX
from touge.acr import _require
from touge.project import sha

BASE = sky_tufts.LAB.parent / "civil-edge/bench"
INDEX = "f03a9e764509a36225396e6a824a6e04ebb1a3606bccf273850ddd586b5d76ce"
ROWS = [7290, 7335, *range(9391, 9414), *range(9473, 9478)]


def attributes(meta, record, raw, doc):
    _require(
        doc["frame"] == meta["frame"]
        and doc["mesh"] == meta["mesh"]
        and doc["control"] == meta["id"]
        and doc["version"] == 1
        and doc["file"] == record["file"]
        and doc["cell"] == record["xy"] == [25, -66]
        and doc["count"] == record["n"] == 10505
        and doc["stride"] == 36
        and doc["layer"] == "proposal",
        "Wrong bench registration",
    )
    _require(
        [p["row"] for p in doc["rows"]] == ROWS
        and hashlib.sha256(raw).hexdigest() == doc["raw_sha256"],
        "Wrong bench rows",
    )
    before = np.frombuffer(raw, wind.INSTANCE)
    after = before.copy()
    for r in doc["rows"]:
        i = r["row"]
        old = before[i]
        _require(
            old["xyz"].astype(float).tolist() == [r["x"], r["y"], r["old"]]
            and old["seed"] == r["seed"]
            and old["model"] == r["model"]
            and 0 < r["old"] - r["z"] <= 0.50
            and r["model"] in (26, 28),
            "Changed bench transform",
        )
        after["xyz"][i, 2] = r["z"]
    _require(
        hashlib.sha256(after.tobytes()).hexdigest() == doc["patched_sha256"],
        "Unknown bench differences",
    )
    return before[ROWS], after[ROWS]


def ground(folder, cell):
    data = wind.packet(folder, cell)
    faces = []
    at = 0
    for slot, n, k, *_ in cell["parts"]:
        p = np.frombuffer(data, VERTEX, n, at)
        ix = np.frombuffer(data, "<u4", k, at + p.nbytes).reshape(-1, 3)
        _require((p["slot"] == slot).all() and ix.max() < n, "Wrong bench slot")
        at += p.nbytes + ix.nbytes
        if slot in (1, 12):
            faces.append(p["xyz"][ix])
    _require(at == len(data), "Extra bytes in bench")
    return np.concatenate(faces).astype(float)


def sampler(tri):
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    use = np.abs(normal[:, 2]) > 1e-12
    tri, normal = tri[use], normal[use]
    tree = sh.STRtree(sh.polygons(tri[:, :, :2]))

    def sample(xy):
        xy = np.asarray(xy, float).reshape(-1, 2)
        i, j = tree.query(sh.points(xy), predicate="intersects")
        p = tri[j, 0]
        z = p[:, 2] - ((xy[i] - p[:, :2]) * normal[j, :2]).sum(1) / normal[j, 2]
        top = np.full(len(xy), -np.inf)
        base = np.full(len(xy), np.inf)
        np.maximum.at(top, i, z)
        np.minimum.at(base, i, z)
        _require(
            np.isfinite(top).all() and np.max(top - base) < 0.0001,
            "Unsupported or ambiguous bench",
        )
        return top

    return sample


def contacts(query, points, rows, ids):
    xyz = wind.oriented(rows, points)[1] + rows["xyz"][:, None, :]
    offset = xyz[:, :, 2] - query(xyz[:, :, :2].reshape(-1, 2)).reshape(xyz.shape[:2])
    feet = offset[:, points[:, 2] < 0]
    tips = offset[:, points[:, 2] >= 0]
    bad = feet.max(1) > -0.001
    return {
        "below_m": round(float(-feet.max()), 6),
        "bases": int(feet.size),
        "base_flags": ids[bad].tolist(),
        "above_m": round(float(tips.max(1).min()), 6),
        "no_tip": ids[tips.max(1) <= 0].tolist(),
        "worst_row": int(ids[feet.max(1).argmax()]),
    }


def neighbours(control, trial, rows):
    """Extra unshifted roots reaching changed parent triangles in this packet."""
    saved = {p.tobytes() for p in trial}
    missing = np.stack([p for p in control if p.tobytes() not in saved])
    _require(len(missing) == 331, "Unknown bench change")
    area = sh.union_all(sh.polygons(missing[:, :, :2]))
    distance = sh.distance(sh.points(rows["xyz"][:, :2]), area)
    ids = np.flatnonzero(
        np.isin(rows["model"], sky_tufts.ELIGIBLE)
        & (distance <= rows["size"][:, 3].astype(float) + 0.075)
    )
    _require(
        len(ids) == 44
        and set(ROWS) <= set(ids)
        and set(rows["model"][ids]) == {26, 28},
        "Changed nearby grass",
    )
    return np.setdiff1d(ids, ROWS)


def assets(meta, record):
    lod = (
        json.loads(wind.packet(wind.WEB, meta["lod"]))
        + [None] * 18
        + json.loads(wind.packet(wind.WEB, meta["mats"]["lod"]))
    )
    kit = {m: lod[m][0] for m in sky_tufts.ELIGIBLE}

    def read(mode):
        result = json.loads(
            subprocess.check_output(
                ["node", "--input-type=module", "-e", sky_tufts.LOADER, "--", mode],
                input=json.dumps(kit).encode(),
            )
        )
        _require(
            set(result["held"].get(record["file"], [])).isdisjoint(ROWS)
            and all(m not in (26, 28) for m, _ in result["extra"]),
            "Frozen bench roots",
        )
        return result

    fine = read("fine")
    mixed = read("mixed")
    roll = sky_roll.rolled(fine["kit"])
    for model in (26, 28):
        key = str(model)
        hull = wind.shape(kit[model])[0]
        variants = {}
        if model == 26:
            variants["blades"] = sky_tufts.fan(fine["old"])
        for name, raw in (("broad", mixed), ("fine", fine)):
            pts, faces = sky_tufts.fan(raw["kit"][key])
            sky_tufts.validate(hull, pts, faces)
            variants[name] = (pts, faces)
        rest, full, faces = sky_roll.paired(roll[key], fine["kit"][key])
        sky_tufts.validate(hull, full, faces)
        variants["rolled"] = (full, faces)
        yield model, variants, rest


def main():
    _require(
        sha(BASE / "index.json") == INDEX
        and sha(wind.WEB / "index.json") == wind.PROFILE["index"],
        "Unregistered trial",
    )
    bench = json.loads((BASE / "index.json").read_bytes())
    meta = json.loads((wind.WEB / "index.json").read_bytes())
    _require(
        sha(BASE / "roots.json") == bench["roots_sha256"]
        and sha(BASE / "survey.json") == bench["survey_sha256"],
        "Changed trial registration",
    )
    doc = json.loads((BASE / "roots.json").read_bytes())
    record = next(c for c in meta["proposal"]["cells"] if c["file"] == doc["file"])
    raw = wind.packet(wind.WEB, record)
    before, after = attributes(meta, record, raw, doc)
    original = np.frombuffer(raw, wind.INSTANCE)
    (patch,) = bench["cells"]
    control = next(c for c in meta["terrain"] if c["id"] == patch["key"])
    _require(control["file"][:64] == patch["original"], "Wrong bench parent")
    source = ground(wind.WEB, control)
    trial = ground(BASE, patch["cell"])
    adjacent = neighbours(source, trial, original)
    old = sampler(source)
    new = sampler(trial)
    report = {"study": INDEX, "roots": bench["roots_sha256"], "variants": {}}
    eyes, count = wind.endpoints(wind.LAB / "probe", wind.PROFILE, False)
    report.update(open_lines=len(eyes), total_lines=count)
    up = meta["origin"][2]
    for model, variants, rest in assets(meta, record):
        chosen = after["model"] == model
        others = adjacent[original["model"][adjacent] == model]
        rows = after[chosen]
        ids = np.asarray(ROWS)[chosen]
        # Use the union of the original and moved boxes, including wind
        # and all joint positions. No line is removed for camera distance.
        centre = rows["xyz"].astype(float)
        size = rows["size"].astype(float)
        extent = size[:, 3] + 0.08
        bounds = np.column_stack(
            (
                centre[:, :2],
                centre[:, 2] + up - 0.30,
                before["xyz"][chosen, 2].astype(float) + up + size[:, 4] + 0.30,
                extent,
            )
        )
        hits = wind.broad_phase(eyes, bounds)
        for name, (points, faces) in variants.items():
            world = wind.oriented(rows, points)[1]
            _require(
                np.all(np.linalg.norm(world[:, :, :2], axis=2).max(1) + 0.050 < extent)
                and world[:, :, 2].min() > -0.20
                and np.all(world[:, :, 2].max(1) < size[:, 4] + 0.20),
                "Broad phase too narrow",
            )
            key = f"{model}-{name}"
            info = report["variants"][key] = {
                "n": len(ids),
                "triangles": len(faces) * len(ids),
                "before": contacts(old, points, before[chosen], ids),
                "unmoved": contacts(new, points, before[chosen], ids),
                "after": contacts(new, points, rows, ids),
                "neighbours": others.tolist(),
                "nearby": contacts(new, points, original[others], others),
                "road_candidate_pairs": len(hits),
            }
            if name == "rolled":
                info["handoff"] = contacts(new, rest, rows, ids)
            for group in ("after", "nearby", "handoff"):
                if group in info:
                    _require(
                        not info[group]["base_flags"] and not info[group]["no_tip"],
                        f"Exposed base or buried tuft in {key} {group}",
                    )
            if len(hits):
                line, i = hits.T
                xyz = points if name != "rolled" else np.vstack((points, rest))
                span = (
                    faces
                    if name != "rolled"
                    else np.column_stack((faces, faces + len(points)))
                )
                for j in range(0, len(hits), 32):
                    idx = i[j : j + 32]
                    eye, end = eyes[line[j : j + 32]].transpose(1, 0, 2)
                    local, world, s = wind.oriented(rows[idx], xyz)
                    if name == "blades":
                        sweep = wind.displacement(
                            model, np.zeros((len(points), 2)), local, world, s
                        )
                    else:
                        sweep = (
                            sky_tufts.LIMIT
                            * s[:, :3].min(1)[:, None]
                            * (xyz[:, 2] >= 0)
                        )
                    possible = wind.possible(
                        world + (centre[idx] + [0, 0, up] - eye)[:, None],
                        span,
                        end - eye,
                        sweep,
                    )
                    _require(not possible.any(), "Open control road ray at bench")
            print(key, info["after"], "road candidates", len(hits), flush=True)
    target = sky_tufts.LAB / "bench.json"
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
