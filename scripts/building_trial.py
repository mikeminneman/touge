"""Layer the five neighbouring buildings on the verified gate trial, offline."""

import argparse
import hashlib
import json
from pathlib import Path

from integrations import toll_grass as base
from integrations import visual_cost
from scripts import toll_trial as gates
from touge.acr import _require
from touge.project import sha

TRIAL = "building-trial.json"
APPROVED = "building-approved.json"
LAYER = "touge_neighbours"
SLOTS = ("clay", "siding", "slate")
STAGE_ROOT = "../../../acr/Content/Touge/Stages/TougeSkylinePilot/"
TEX = {STAGE_ROOT + "Tex/T_strip_touge_landmark_" + s + ".uasset": s for s in SLOTS}
REVIEW = "9eb67edb7098bc26d1e5f5a46d29babb1cc7abe0a3e2eaa4ea350e6abe8e0df9"


def _write(path, document):
    with path.open("x", encoding="utf8") as f:
        json.dump(document, f, indent=2, allow_nan=False)
        f.write("\n")


def prepare(control, job, work):
    from integrations import toll_neighbours_native as art

    gates.prepare(control, job, work)
    stage = job / "ir" / gates.STAGE
    receipt = art.prepare(stage, Path("site/generated/projects/skyline").absolute())
    info = art.read(stage, receipt["sha256"])
    _require(
        info == receipt and info["delta"] == 14134 and not info["collision_changed"],
        "Different civil inputs",
    )
    src = work / gates.SOURCE
    code = art.adapt(src.read_text(encoding="utf8"), info)
    art.verify_source(code, info)
    src.write_text(code, encoding="utf8")
    meta = json.loads((job / "toll-trial.json").read_bytes())
    _write(
        job / TRIAL,
        {
            **meta,
            "neighbours": info["sha256"],
            "renderer": hashlib.sha256(code.encode()).hexdigest(),
        },
    )


def _report(a, b, stage, info):
    from integrations import toll_neighbours_native as art

    x = a["cell"].pop("visuals")
    y = b["cell"].pop("visuals")
    _require(
        a == b and b["checks"] == {"done": True, "failures": 0, "fail": []},
        "Changed nonvisual report",
    )
    _require(
        y["sections"] == x["sections"]
        and y["materials"] == x["materials"]
        and len(y["sections"]) == 39
        and y["triangles_total"] == 2985779
        and y["objects"]["triangles"] == 232291
        and y["objects"]["by_reference"] == x["objects"]["by_reference"],
        "Changed sections or vegetation",
    )
    art.verify(y, info)
    restored = art.restore_view(y, info)
    gates.toll.verify(restored, stage, gates.STATIONS)
    for view in (x, restored):
        for key in ("export_bytes", "triangles_total"):
            del view[key]
        del view["uv_wrap"]["vertices"]
    _require(x == restored, "Other visual report changes")
    return y["export_bytes"]


def _base_exports(old, new):
    # Only the procedural visual mesh export may grow.
    _require(len(old) == len(new) == 1866, "Unexpected parent export count")
    pos, size, _ = old[882]
    extra = new[882][1] - size
    _require(
        (pos, size) == (41155811, 334763400) and 0 < extra < 8_000_000,
        "Invalid visual mesh growth",
    )
    for i, (offset, n, meta) in enumerate(old):
        _require(
            new[i] == (offset + extra * (i > 882), n + extra * (i == 882), meta),
            "Unexpected non-visual export",
        )
    return pos, size, size + extra


def _mesh(original, index, data, final):
    from integrations import neighbour_mesh_check

    start, end, old, imports, names = base._cell(original, index, 1866)
    begin, last, new, bindings, table = base._cell(data, final, 1866)
    _require(names == table and imports == bindings, "Changed game references")
    pos, n, m = _base_exports(old, new)
    base.chunks._identical(original, data, start, begin, pos)
    tail = end - start - pos - n
    _require(tail == last - begin - pos - m, "Truncated export data")
    base.chunks._identical(original, data, start + pos + n, begin + pos + m, tail)
    before = original[start + pos : start + pos + n]
    after = data[begin + pos : begin + pos + m]
    _require(
        hashlib.sha256(before).hexdigest() == base.TOLL_MESH, "Wrong original mesh"
    )
    result = neighbour_mesh_check.verify(before, after)
    _require(
        result["station_triangles"] == 23260
        and result["mesh_bytes"] == m
        and result["mesh_sha256"] == hashlib.sha256(after).hexdigest(),
        "Unrecognised station section",
    )
    return result


def _packages(original, index, data, final, chain):
    _require(
        len(index.paths) == 240
        and index.paths == final.paths
        and set(TEX) < index.paths.keys()
        and set(index.ranges) == set(final.ranges)
        and len(final.ranges) == 241,
        "Unexpected package inventory",
    )
    unchanged = 0
    for path, key in index.paths.items():
        i, n = index.ranges[key]
        j, m = final.ranges[key]
        if path in TEX:
            _require(
                n < m
                and index.tags[key] != final.tags[key]
                and data[j : j + m].count(chain) == 1,
                "Missing landmark mips",
            )
        elif path != base.pilot.CELL:
            _require(
                n == m and index.tags[key] == final.tags[key], "Other package change"
            )
            base.chunks._identical(original, data, i, j, n)
            unchanged += 1
    _require(
        unchanged == 236, "Change outside the three landmark slots and gameplay cell"
    )
    return unchanged


def verify(path):
    from integrations import toll_neighbours_native as art

    meta = json.loads(path.read_bytes())
    job = path.parent
    work = Path(meta["work"])
    old, src = gates._parent(Path(meta["control"]))
    stage = job / "ir" / gates.STAGE
    parent = base._inputs()
    root = work / "acr/additive"
    _require(
        path.name == TRIAL
        and job.resolve() == job
        and job.parent == old.parent
        and job != old
        and work.resolve() == work
        and work.parent == src.parent
        and work != src
        and root != parent
        and meta["stage"] == str(stage)
        and meta["sha256"] == gates.STATIONS
        and meta["source_sha256"] == gates.RENDERER,
        "Unregistered trial",
    )
    info = art.read(stage, meta["neighbours"])
    code = (work / gates.SOURCE).read_text(encoding="utf8")
    art.verify_source(code, info)
    _require(
        hashlib.sha256(code.encode()).hexdigest() == meta["renderer"],
        "Unregistered renderer",
    )
    gates._compare_inputs(
        job,
        work,
        old,
        src,
        additional={Path(gates.STAGE, "render", f) for f in art.FILES},
        transform=lambda text: art.adapt(text, info),
    )
    _require(
        (root / "check/verify.txt")
        .read_text(encoding="utf8")
        .rstrip()
        .endswith("\nALL PASS")
        and json.loads((job / "fit.json").read_bytes())["stages"][0]["status"] == "ok",
        "Missing mounted or fit verification",
    )
    a, prior = gates._report(parent.parents[1])
    b, digest = gates._report(work)
    _require(prior == REVIEW, "Unexpected toll station control")
    visual_bytes = _report(a, b, stage, info)
    tile = stage / "render" / art.TILES[0]
    chain, texture = visual_cost._chain(tile)
    _require(
        texture["mips"] == 11
        and texture["sha256"] == info["texture_sha256"]
        and all(sha(stage / "render" / p) == texture["sha256"] for p in art.TILES),
        "Different landmark atlas",
    )
    dist = root / "dist"
    names = set(base.TOLL)
    _require(
        {p.name for p in dist.iterdir()} == names
        and base.chunks.registry(parent / "dist", dist)["chunks"] == 11,
        "Registry or inventory drift",
    )
    files = {name: sha(dist / name) for name in sorted(names)}
    base.grass.pinned(root / "check" / base.pilot.PAKS, files)
    with base._read(parent / "dist") as before, base._read(dist) as after:
        unchanged = _packages(*before, *after, chain)
        mesh = _mesh(*before, *after)
    _require(visual_bytes == f"1721 -> {mesh['mesh_bytes']}", "Inconsistent mesh size")
    return {
        **meta,
        "files": files,
        "report_sha256": sha(root / gates.REPORT),
        "report_digest": digest,
        "mesh": mesh,
        "texture": texture,
        "unchanged_chunks": unchanged,
        "game_tested": False,
    }


if __name__ == "__main__":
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
        _write(target, proof)
        print(target, sha(target))
