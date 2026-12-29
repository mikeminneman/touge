"""Prepare or verify the isolated Skyline station comparison. No installer."""

import argparse
import hashlib
import json
import mmap
import shutil
from pathlib import Path

from integrations import grove_chunks as chunks
from integrations import toll_build as toll
from integrations import visual_cost
from scripts.compare_stages import _gutter_totals, _physics
from touge.acr import _require
from touge.project import sha

STAGE = "TougeSkylinePilot"
PACKAGE = "zz_touge_s_tougeskylinepilot_P"
SPEC = Path("spec/tougeskylinepilot.json")
SOURCE = Path("touge-vista-src/tools/acr-ref/Visuals.cs")
REPORT = "stage-tougeskylinepilot.report.json"
PARENT = "0aa02b967280d026cba452c8f44a959f884f6ac1025780f3cf627dc4da45832f"
STATIONS = "6c67c2c8885cdde13f335f4a354b2c0a99111e90145c38b5588fb0085b978201"
RENDERER = "41d12de5c263cce8d2da590884fa11a13b13fde9d267e745b1d82f5288cd4b42"
CELL = b"22VG0QIP9ATUQI633K86KWPFP.umap"
HEADER = bytes.fromhex("d0a35106100cd0dd00000006")
PLANS = ("plant-plan.json", "minami-stand.json")
SIDECARS = {
    Path(STAGE, "render", name)
    for name in (toll.paving.MANIFEST, toll.wing.MANIFEST, *toll.stations.FILES)
}


def _files(root, omit=()):
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not set(rel.parts).intersection(omit):
            _require(p.resolve() == p, f"Unexpected link in {root.name}")
            if p.is_file():
                yield rel


def _tree(root, omit=(), exclude=()):
    digest = hashlib.sha256()
    for rel in _files(root, omit):
        if rel not in exclude:
            digest.update(
                rel.as_posix().encode() + b"\0" + bytes.fromhex(sha(root / rel))
            )
    return digest.hexdigest()


def _parent(control):
    _require(
        control.resolve() == control and sha(control) == PARENT, "Expected Build 43"
    )
    record = json.loads(control.read_bytes())
    old = control.parent
    src = Path(record["report"]).parents[2]
    _require(
        Path(record["prepared"]) == old / "ir" / STAGE
        and Path(record["source"]) == src / "acr/additive/dist"
        and sha(old / SPEC)
        == "aeba5528aeb03151136fb6286b65b8debf01935603d457e26126421ab94f9b97"
        and sha(Path(record["report"]))
        == "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9"
        and _tree(src / SOURCE.parts[0], ("bin", "obj"))
        == "3180dcf271e2a0b806c599e581d40f35afc7b95d6478f7d40eb10f800ad563b2"
        and sha(src / "touge-markers.json")
        == "0ca86aac77fec1d63d0adfb7db82dfdd7e6644a09c1bee87dcb891d7260fb4b5"
        and _tree(old / "ir")
        == "24630e723f2cc2ea6767d1cf57828fb77a94bf65537d4ed0945fd16bb7adebe6"
        and _tree(old / "render")
        == "74141cb8793361366eef80aba5066e8ba4f7e5fff448fc4d1162b917037fc14e",
        "Stale Build 43 stage or renderer",
    )
    return old, src


def _relocate(old, job):
    raw = (old / SPEC).read_bytes()
    _require(raw.count(old.name.encode()) == 3, "Unexpected paths in stage spec")
    data = raw.replace(old.name.encode(), job.name.encode())
    spec = json.loads(data)
    stage = job / "ir" / STAGE
    _require(
        Path(spec["IrDir"]) == stage
        and all(
            Path(p).is_relative_to(stage) and Path(p).is_file()
            for p in (spec["Location"]["TilePng"], spec["Menu"]["ArtPng"])
        ),
        "Expected relocated menu and stage",
    )
    return data


def prepare(control, job, work):
    old, src = _parent(control)
    _require(
        job.parent == old.parent
        and work.parent == src.parent
        and all(not d.exists() and d.resolve() == d for d in (job, work)),
        "Use two new private sibling directories",
    )
    job.mkdir()
    work.mkdir()
    stage = job / "ir" / STAGE
    for name in ("ir", "render"):
        shutil.copytree(old / name, job / name)
    for name in PLANS:
        shutil.copyfile(old / name, job / name)
    (job / SPEC).parent.mkdir()
    (job / SPEC).write_bytes(_relocate(old, job))
    renderer = SOURCE.parts[0]
    for rel in _files(src / renderer, ("bin", "obj")):
        dst = work / renderer / rel
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src / renderer / rel, dst)
    shutil.copyfile(src / "touge-markers.json", work / "touge-markers.json")
    info = toll.prepare(stage, Path("site/generated/projects/skyline"))
    _require(info["sha256"] == STATIONS, "Unexpected station registration")
    code = toll.adapt((src / SOURCE).read_text(encoding="utf8"), stage, STATIONS)
    _require(hashlib.sha256(code.encode()).hexdigest() == RENDERER, "Renderer mismatch")
    (work / SOURCE).write_text(code, encoding="utf8")
    meta = {
        "control": str(control),
        "stage": str(stage),
        "work": str(work),
        "sha256": STATIONS,
        "source_sha256": RENDERER,
    }
    (job / "toll-trial.json").write_text(json.dumps(meta, indent=2), encoding="utf8")


def _compare_inputs(job, work, old, src, *, additional=(), transform=None):
    stage = job / "ir" / STAGE
    _require(
        _tree(job / "ir", exclude=SIDECARS.union(additional)) == _tree(old / "ir")
        and _tree(job / "render") == _tree(old / "render")
        and all(sha(old / name) == sha(job / name) for name in PLANS)
        and (job / SPEC).read_bytes() == _relocate(old, job)
        and sha(src / "touge-markers.json") == sha(work / "touge-markers.json"),
        "Unexpected change to the registered inputs",
    )
    rel = SOURCE.relative_to(SOURCE.parts[0])

    def sources(root):
        return _tree(root / SOURCE.parts[0], ("bin", "obj"), {rel})

    code = toll.adapt((src / SOURCE).read_text(encoding="utf8"), stage, STATIONS)
    _require(
        hashlib.sha256(code.encode()).hexdigest() == RENDERER,
        "Unexpected paired renderer",
    )
    if transform is not None:
        code = transform(code)
    _require(
        sources(work) == sources(src)
        and code == (work / SOURCE).read_text(encoding="utf8"),
        "Unreviewed renderer change",
    )


def _report(root):
    raw = json.loads((root / "acr/additive" / REPORT).read_bytes())
    # Four path-bearing fields are local to the work directory.
    normalized = json.dumps(raw, sort_keys=True, separators=(",", ":")).replace(
        json.dumps(str(root))[1:-1], "<work>"
    )
    return json.loads(normalized), hashlib.sha256(normalized.encode()).hexdigest()


def _totals(before, after):
    a, b, c, d = _gutter_totals(before)
    x, y, z, final = _gutter_totals(after)
    _require(
        (x - a, y - b, z - c) == (2683, -12288, -4620)
        and x - a == y - b + 14121 + 850
        and final - d == x - a + z - c + 20228
        and final == 2971645
        and final <= 3_000_000,
        "Unexpected terrain, verge or total triangle count",
    )
    return {
        "apron": 14971,
        "ground": y - b,
        "verge": z - c,
        "objects": 20228,
        "total": final,
    }


def _reports(old, src, job, work):
    a, _ = _report(src)
    b, digest = _report(work)
    stage = job / "ir" / STAGE
    _require(
        b["checks"] == {"done": True, "failures": 0, "fail": []}
        and (work / "acr/additive/check/verify.txt")
        .read_text(encoding="utf8")
        .rstrip()
        .endswith("\nALL PASS")
        and json.loads((job / "fit.json").read_bytes())["stages"][0]["status"] == "ok",
        "Native checks incomplete",
    )
    data = json.loads((stage / "stage.json").read_bytes())
    proof = _physics(stage, data, b)
    _require(proof == _physics(old / "ir" / STAGE, data, a), "Changed physics")
    x = a["cell"].pop("visuals")
    y = b["cell"].pop("visuals")
    _require(a == b, "Unexpected non-visual report change")
    toll.verify(y, stage, STATIONS)
    totals = _totals(x, y)
    restored = toll.stations.restore_view(y, toll.read(stage, STATIONS))
    # Only the recut terrain, verge, UV totals and the verified layers can differ.
    for name in (
        "terrain",
        "native_ground",
        "road_edges",
        "triangles_total",
        "export_bytes",
    ):
        del restored[name], x[name]
    for view in (x, restored):
        del view["uv_wrap"]["vertices"]
    del restored[toll.paving.LAYER], restored[toll.wing.LAYER]
    _require(restored == x, "Unexpected changes to paint, deck or unrelated visuals")
    _require(
        digest == "9eb67edb7098bc26d1e5f5a46d29babb1cc7abe0a3e2eaa4ea350e6abe8e0df9",
        "Different registered native section report",
    )
    return {
        "triangles": totals,
        "physics": proof,
        "sections": len(y["sections"]),
        "report": digest,
    }


def _assets(names):
    prefix = (b"../../../", b"acr", b"Content", b"Touge", b"Stages", STAGE.encode())
    return {
        (*prefix, folder, (kind + "_strip_touge_" + name + ".uasset").encode())
        for folder, kind in ((b"Mat", "MI"), (b"Tex", "T"))
        for name in names
    }


def _inventory(a, b):
    removed = _assets({"plaza_" + name for name in ("mist", "roof", "sand", "glazing")})
    added = _assets({"toll_stations"})
    common = a.paths.keys() & b.paths.keys()
    _require(
        a.paths.keys() - common == removed
        and b.paths.keys() - common == added
        and all(a.paths[p] == b.paths[p] for p in common)
        and all(
            set(idx.ranges) - set(idx.paths.values()) == {HEADER}
            and len(idx.ranges) == len(idx.paths) + 1
            for idx in (a, b)
        )
        and not {a.paths[p] for p in removed}.intersection(b.ranges),
        "Unexpected package inventory",
    )
    return common


def _payload(control, trial, before, after, chain):
    a = chunks.index(control, len(before))
    b = chunks.index(trial, len(after))
    common = _inventory(a, b)
    _require(
        len(a.ranges) == 247 and len(b.ranges) == 241, "Incorrect stage chunk count"
    )
    unchanged = 0
    for p in common:
        key = a.paths[p]
        i, n = a.ranges[key]
        j, m = b.ranges[key]
        if p[-1] == CELL:
            _require(
                (n, m) == (373329036, 377241413) and a.tags[key] != b.tags[key],
                "Unexpected gameplay cell",
            )
        else:
            _require(
                n == m and a.tags[key] == b.tags[key],
                "Changed independent stage package",
            )
            chunks._identical(before, after, i, j, n)
            unchanged += 1
    tex = next(p for p in _assets({"toll_stations"}) if p[-2] == b"Tex")
    j, m = b.ranges[b.paths[tex]]
    pos = after.find(chain)
    _require(
        unchanged == 237
        and j <= pos
        and pos + len(chain) <= j + m
        and after.find(chain, pos + 1) == before.find(chain) == -1,
        "Station atlas missing, stale or duplicated",
    )
    return unchanged


def _packages(src, work, stage):
    old, new = (p / "acr/additive/dist" for p in (src, work))
    a, b = (chunks.containers(p, PACKAGE) for p in (old, new))
    _require(
        set(b["bytes"]) == {p.name for p in new.iterdir()}
        and a["pak_sha256"] == b["pak_sha256"]
        and chunks.registry(old, new)["chunks"] == 11,
        "Expected only six files and unchanged registry contents",
    )
    chain, texture = visual_cost._chain(stage / "render" / toll.stations.TILE)
    _require(
        texture["mips"] == 12 and texture["sha256"] == toll.stations.TEXTURE_PIN,
        "Not the registered station atlas",
    )
    control, trial = (p / (PACKAGE + ".ucas") for p in (old, new))
    _require(
        sha(control)
        == "390c80d6c2e32c863630b4c795019584b85fc65a3e857a432981b12b28de61a4",
        "Stale stage control",
    )
    with (
        control.open("rb") as f,
        trial.open("rb") as g,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as x,
        mmap.mmap(g.fileno(), 0, access=mmap.ACCESS_READ) as y,
    ):
        identical = _payload(
            control.with_suffix(".utoc"), trial.with_suffix(".utoc"), x, y, chain
        )
    size = sum(b["bytes"].values())
    return {
        "package_bytes": size,
        "delta_bytes": size - sum(a["bytes"].values()),
        "unchanged_chunks": identical,
        "texture": texture,
        "files": {name: sha(new / name) for name in sorted(b["bytes"])},
    }


def verify(path):
    job = path.parent
    meta = json.loads(path.read_bytes())
    old, src = _parent(Path(meta["control"]))
    work = Path(meta["work"])
    stage = job / "ir" / STAGE
    _require(
        path.name == "toll-trial.json"
        and job.parent == old.parent
        and work.parent == src.parent
        and job != old
        and work != src
        and work.resolve() == work
        and job.resolve() == job
        and meta["stage"] == str(stage)
        and meta["sha256"] == STATIONS
        and meta["source_sha256"] == RENDERER,
        "Unregistered comparison",
    )
    _compare_inputs(job, work, old, src)
    result = _reports(old, src, job, work)
    return {**result, **_packages(src, work, stage)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--prepare", nargs=3, type=Path, metavar=("CONTROL", "JOB", "WORK")
    )
    mode.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(*(p.absolute() for p in args.prepare))
    else:
        print(json.dumps(verify(args.verify.absolute()), indent=2))


if __name__ == "__main__":
    main()
