"""Verify a fresh Skyline build with buildings, shaded rock and Deep Blue."""

import argparse
import hashlib
import json
from pathlib import Path

from integrations import toll_environment as env
from integrations import toll_grass as base
from integrations import visual_cost
from scripts import building_trial as civil
from scripts import toll_trial as gates
from touge.acr import _require
from touge.project import sha

TRIAL = "scenery-trial.json"
APPROVED = "scenery-approved.json"
BUILDING = (
    base.grass.WORK
    / "acr/checks/897afa2d9b5f44bbb8fc33d3701e77ce/building-approved.json"
)
PIN = "e2a5f0155401c217d423314abc7f5482d98c74046dd0a112dd34b8f916393796"
WATER = civil.STAGE_ROOT + "Tex/T_strip_touge_lake.uasset"
ROCK = {
    civil.STAGE_ROOT + "Mat/MI_" + name + ".uasset"
    for name in ("native_rock_0", "edge_tarmac_alsace_dark_rock_0")
}


def prepare(control, job, work):
    civil.prepare(control, job, work)
    info = json.loads((job / civil.TRIAL).read_bytes())
    files = env.prepare(job, work)
    civil._write(job / TRIAL, {**info, "environment_inputs": files})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", nargs=3, type=Path)
    mode.add_argument("--verify", type=Path)
    args = p.parse_args()
    if args.prepare:
        prepare(*(x.absolute() for x in args.prepare))
    else:
        path = args.verify.absolute()
        proof = verify(path)
        target = path.parent / APPROVED
        civil._write(target, proof)
        print(target, sha(target))


def _stream(raw, offset, faces):
    import struct

    import numpy as np

    begin = offset + 7
    count = struct.unpack_from("<I", raw, offset + 3)[0]
    end = begin + 98 * count
    last = end + 54 + 12 * faces
    _require(
        count > 0
        and last <= len(raw)
        and raw[offset : begin - 4] == bytes.fromhex("800b08")
        and struct.unpack_from("<I", raw, end) == (3 * faces,)
        and raw[last - 2 : last] == bytes([1, 1]),
        "Different terrain topology",
    )
    header = np.ndarray((count,), dtype="V3", buffer=raw, offset=begin, strides=(98,))
    xyz = np.ndarray(
        (count, 3), dtype="<f8", buffer=raw, offset=begin + 3, strides=(98, 8)
    )
    triangles = np.frombuffer(raw, "<u4", count=3 * faces, offset=end + 4).reshape(
        -1, 3
    )
    _require(
        np.all(header == np.void(bytes.fromhex("8011e0")))
        and np.isfinite(xyz).all()
        and np.max(triangles) < count,
        "Unexpected ground record layout",
    )
    return xyz, triangles, last


def _terrain(before, after, prior):
    """Check corresponding corners instead of assuming identical UV splits."""
    import numpy as np

    _require(
        len(before) == prior["mesh_bytes"]
        and hashlib.sha256(before).hexdigest() == prior["mesh_sha256"],
        "Incorrect buildings precursor",
    )
    start = next_start = 0
    moved = {}
    high = 0
    for pos, faces in ((340, 978463), (151514847, 31800)):
        newpos = next_start + pos - start
        _require(
            before[start:pos] == after[next_start:newpos],
            "Unrelated visual section changed",
        )
        x, i, start = _stream(before, pos, faces)
        y, j, next_start = _stream(after, newpos, faces)
        for at in range(0, faces, 50000):
            a = x[i[at : at + 50000]]
            b = y[j[at : at + 50000]]
            shift = np.linalg.norm(b - a, axis=2)
            high = max(high, float(shift.max()))
            _require(high <= 25.1, "Excess bank movement")
            changed = np.any(shift > 0, axis=1)
            u = a[changed]
            v = b[changed]

            def normal(arr):
                return np.cross(arr[:, 1] - arr[:, 0], arr[:, 2] - arr[:, 0])

            _require(
                np.all((normal(u) * normal(v)).sum(axis=1) >= 0),
                "Reversed cutbank face",
            )
            for p, q in zip(a[shift > 0], b[shift > 0], strict=True):
                key = tuple(p)
                _require(
                    moved.setdefault(key, tuple(q)) == tuple(q), "Bank split apart"
                )
    _require(
        after[next_start:] == before[start:] and moved,
        "Missing edge treatment or changed paving, station or verge",
    )
    delta = next_start - start
    offset = prior["station_offset"] + delta
    _require(
        hashlib.sha256(after[offset : offset + prior["station_bytes"]]).hexdigest()
        == prior["station_sha256"],
        "Station changed",
    )
    return {
        **prior,
        "mesh_sha256": hashlib.sha256(after).hexdigest(),
        "mesh_bytes": len(after),
        "station_offset": offset,
        "bank_vertices": len(moved),
        "max_cm": high,
        "uv_delta": delta,
    }


def _check_packages(a, b, tile, prior):
    original, index = a
    data, final = b
    _require(
        index.paths == final.paths
        and len(index.paths) == 240
        and set(index.ranges) == set(final.ranges)
        and len(index.ranges) == 241,
        "Incorrect environment inventory",
    )
    chain, texture = visual_cost._chain(tile)
    _require(
        texture["sha256"] == env.visual_lake.TEXTURE_SHA256 and texture["mips"] == 9,
        "Unknown water",
    )
    allowed = ROCK | {WATER, base.pilot.CELL}
    changed = set()
    for path, key in index.paths.items():
        i, n = index.ranges[key]
        j, m = final.ranges[key]
        if path in allowed:
            _require(index.tags[key] != final.tags[key], "Missing surface change")
            if path == WATER:
                _require(
                    n == m and data[j : j + m].count(chain) == 1,
                    "Missing Deep Blue mips",
                )
            changed.add(path)
        else:
            _require(
                n == m and index.tags[key] == final.tags[key], "Changed inherited chunk"
            )
            base.chunks._identical(original, data, i, j, n)
    _require(changed == allowed, "Unexpected stock material selection")
    start, end, old, imports, names = base._cell(original, index, 1866)
    begin, last, new, bindings, table = base._cell(data, final, 1866)
    _require(
        all(
            new[i] == (offset + 98 * (i > 882), size + 98 * (i == 882), meta)
            for i, (offset, size, meta) in enumerate(old)
        )
        and imports == bindings
        and names == table
        and last - begin == end - start + 98,
        "Unexpected export metadata",
    )
    pos, n, _ = old[882]
    base.chunks._identical(original, data, start, begin, pos)
    base.chunks._identical(
        original, data, start + pos + n, begin + pos + n + 98, end - start - pos - n
    )
    return _terrain(
        original[start + pos : start + pos + n],
        data[begin + pos : begin + pos + n + 98],
        prior,
    )


def _inputs(meta, job, work, old, src, parent):
    _require(
        meta["stage"] == str(job / "ir" / gates.STAGE)
        and work.resolve() == work
        and job.resolve() == job
        and work.parent == src.parent
        and job.parent == old.parent
        and work != src
        and job != old,
        "Invalid scenery registration",
    )
    precursor = Path(parent["work"])
    for key in ("control", "sha256", "source_sha256", "neighbours", "renderer"):
        _require(meta[key] == parent[key], "Changed building inputs")
    _require(
        gates._tree(job / "ir") == gates._tree(Path(parent["stage"]).parents[0])
        and gates._tree(job / "render", exclude={Path(env.TILE.name)})
        == gates._tree(old / "render")
        and all(sha(old / n) == sha(job / n) for n in gates.PLANS)
        and sha(src / "touge-markers.json") == sha(work / "touge-markers.json"),
        "Changed stage inputs",
    )
    renderer = gates.SOURCE.parts[0]
    skip = {name.relative_to(renderer) for name in (env.BORDERS, env.STRIPS)}
    _require(
        gates._tree(work / renderer, ("bin", "obj"), skip)
        == gates._tree(precursor / renderer, ("bin", "obj"), skip),
        "Unreviewed source change",
    )
    actual = {
        str(p): sha(p)
        for p in (
            job / gates.SPEC,
            job / env.TILE,
            work / env.BORDERS,
            work / env.STRIPS,
        )
    }
    _require(actual == meta["environment_inputs"], "Unregistered environment inputs")


def verify(path):
    _require(
        path.name == TRIAL and sha(BUILDING) == PIN, "Unregistered building comparison"
    )
    parent = json.loads(BUILDING.read_bytes())
    predecessor = Path(parent["work"])
    job = path.parent
    meta = json.loads(path.read_bytes())
    work = Path(meta["work"])
    old, src = gates._parent(Path(meta["control"]))
    _inputs(meta, job, work, old, src, parent)
    root = work / "acr/additive"
    prev = predecessor / "acr/additive"
    _require(
        sha(prev / gates.REPORT) == parent["report_sha256"]
        and (root / "check/verify.txt")
        .read_text(encoding="utf8")
        .rstrip()
        .endswith("\nALL PASS")
        and json.loads((job / "fit.json").read_bytes())["stages"][0]["status"] == "ok",
        "Incomplete comparison",
    )
    base.grass.pinned(prev / "dist", parent["files"])
    before, old_digest = gates._report(predecessor)
    after, digest = gates._report(work)
    x = before["cell"].pop("visuals")
    y = after["cell"].pop("visuals")
    _require(
        old_digest == parent["report_digest"]
        and before == after
        and x["objects"]
        == {k: v for k, v in y["objects"].items() if k != env.visual_lake.LAYER}
        and x["sections"] == y["sections"]
        and x["road"] == y["road"]
        and x["triangles_total"] == y["triangles_total"],
        "Gameplay, objects or road changed",
    )
    env.verify(job, work, y)
    restored = env.restore_view(job, work, y)
    _require(restored == x, "Unexpected changes to the environment report")
    dist = root / "dist"
    _require(
        {p.name for p in dist.iterdir()} == base.TOLL.keys()
        and base.chunks.registry(prev / "dist", dist)["chunks"] == 11,
        "Registry changed",
    )
    files = {name: sha(dist / name) for name in sorted(base.TOLL)}
    base.grass.pinned(root / "check" / base.pilot.PAKS, files)
    with base._read(prev / "dist") as a, base._read(dist) as b:
        mesh = _check_packages(a, b, job / env.TILE, parent["mesh"])
    return {
        **meta,
        "files": files,
        "report_sha256": sha(root / gates.REPORT),
        "report_digest": digest,
        "environment": {
            "triangles_total": y["triangles_total"],
            "terrain": y["terrain"],
        },
        "mesh": mesh,
        "texture": parent["texture"],
        "unchanged_chunks": 236,
        "game_tested": False,
    }


if __name__ == "__main__":
    main()
