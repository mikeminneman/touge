"""Private foliage-only expansion for the registered Skyline Detailed stage.

Input columns are stable ID, template, E, absolute up, S, quaternion xyzw,
scale x/y/z, optionally radius (m), height (m), layer and role. All poses are
in Stage IR, not UE coordinates. No mesh or material is imported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
import time
from pathlib import Path

from integrations import detail_native as detail
from integrations import grass_native as grass
from integrations import nagao_native as pilot
from integrations import sward_native as sward
from integrations import toll_grass as booth
from touge.acr import _require

ROOT = grass.WORK / "skyline/foliage-native"
PARENT = detail.ROOT / "detailed"
SOURCE = grass.ROOT / "integrations/FoliageNative"
PIN = "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
LEGACY = "30d3c2e7a134936f9899e0efed5778bba27d7647ce98201dd925e3b9d714511b"
COUNT = 1892
OWNER = 1753
CELL = Path(grass.RELATIVE)
EXISTING = 43
NATIVE = {
    "GrassTall_01": "GroundCover/Greece/GrassTall",
    "HighGrass_01": "GroundCover/Greece/HighGrass",
    "Willow_01": "GroundCover/Willow",
    **{
        f"{key}{n:02}": f"Trees/{key}"
        for key, numbers in (
            ("Blackmaple", (1, 2, 3, 6)),
            ("Blackpine", (3, 6)),
            ("Silverbirch", (1, 3, 4, 11, 12, 13, 14)),
        )
        for n in numbers
    },
}
MODELS = {
    **{
        "acrmg_decor_" + name.lower(): f"/Game/Foliage/{path}/SM_{name}"
        for name, path in NATIVE.items()
    },
    **sward.MESH,
}


def _fresh(root, label):
    _require(
        re.fullmatch("[a-z0-9][a-z0-9-]{0,48}", label),
        "Expected new private trial label",
    )
    path = root / label
    _require(
        path.resolve() == path
        and path.is_relative_to(grass.WORK.resolve())
        and not os.path.lexists(path),
        "Existing or unsafe foliage trial",
    )
    path.mkdir(parents=True)
    return path


def _json(path, obj):
    with path.open("x", encoding="utf8") as out:
        json.dump(obj, out, separators=(",", ":"), allow_nan=False)


def _tool_key():
    h = hashlib.sha256()
    for p in sorted(
        [
            *(SOURCE.glob("*.cs")),
            sward.LAB / "BambooLab.csproj",
            *sward.READER.glob("*.cs"),
        ]
    ):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


class Trial(sward.Trial):
    def compile(self):
        key = _tool_key()
        work = ROOT / "tools" / key[:16]
        self.binary = work / "bin/FoliageNative.dll"
        if (work / "build.json").is_file():
            pins = json.loads((work / "build.json").read_bytes())
            _require(pins["source"] == key, "Tool source changed")
            grass.pinned(work, pins["files"])
            return
        work = _fresh(ROOT / "tools", key[:16])
        src = work / "source"
        src.mkdir()
        project = src / "FoliageNative.csproj"
        config = (sward.LAB / "BambooLab.csproj").read_text(encoding="utf8")
        _require(config.count("AcrRef.BambooLab") == 1, "Unexpected tool entry")
        project.write_text(
            config.replace("AcrRef.BambooLab", "AcrRef.FoliageNative"), encoding="utf8"
        )
        for f in SOURCE.glob("*.cs"):
            shutil.copyfile(f, src / f.name)
        feed = work / "offline"
        feed.mkdir()
        self.run(
            sward.DOTNET,
            "build",
            project,
            "-c",
            "Release",
            f"-p:Reader={sward.READER}",
            "-o",
            work / "bin",
            "--source",
            feed,
            "-p:UseSharedCompilation=false",
            "-p:NuGetAudit=false",
            "-v:q",
        )
        shutil.copyfile(pilot.LAB / "bin" / sward.CMP, work / "bin" / sward.CMP)
        grass.pinned(work, {"bin/" + sward.CMP: pilot.TOOL_PINS["bin/" + sward.CMP]})
        _require(
            _tool_key() == key and self.binary.is_file(), "Changed during compilation"
        )
        _json(
            work / "build.json",
            {
                "source": key,
                "files": {
                    "bin/" + f.name: grass.digest(f)
                    for f in (work / "bin").iterdir()
                    if f.is_file()
                },
            },
        )

    def invoke(self, view, *args):
        self.env["ACR_GAME_DIR"] = str(view)
        self.run(sward.DOTNET, self.binary, *args)

    def inventory(self):
        _json(self.dest / "models.json", MODELS)
        self.invoke(
            PARENT / "view",
            "inspect",
            self.dest / "models.json",
            self.dest / "bounds.json",
        )
        return json.loads((self.dest / "bounds.json").read_bytes())


def compact(source, dest):
    """Temporarily hold out the large visual body while editing the actor.
    The unchanged visual bytes stream back from the signed archive at packing time.
    """
    grass.pinned(source.parent, {source.name: LEGACY})
    header = bytearray(source.read_bytes())
    length, custom, name = struct.unpack_from("<IIi", header, 44)
    n, table = struct.unpack_from("<ii", header, 56 + name + 28)
    _require(
        length == len(header)
        and custom == 0
        and name == 93
        and n == COUNT
        and table == 27386,
        "Wrong legacy layout",
    )
    pos = table + 96 * detail.MESH + 28
    size, offset = struct.unpack_from("<QQ", header, pos)
    _require(
        (size, offset - length) == (338010178, 41155811), "Unexpected visual range"
    )
    delta = size - 4
    struct.pack_into("<Q", header, pos, 4)
    for i in range(detail.MESH + 1, n):
        at = table + 96 * i + 36
        old = struct.unpack_from("<Q", header, at)[0]
        _require(old >= offset + size, "Overlapping legacy body")
        struct.pack_into("<Q", header, at, old - delta)
    end = struct.unpack_from("<Q", header, 293)[0]
    _require(
        end - length + 4 == source.with_suffix(".uexp").stat().st_size,
        "Wrong bulk offset",
    )
    struct.pack_into("<Q", header, 293, end - delta)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(header)
    with (
        source.with_suffix(".uexp").open("rb") as f,
        dest.with_suffix(".uexp").open("xb") as out,
    ):
        _stream(f, out, offset - length + 4)
        f.seek(offset - length + size)
        shutil.copyfileobj(f, out, 1 << 20)


def _stream(src, out, n):
    while n:
        block = src.read(min(n, 1 << 20))
        _require(block, "Incomplete export")
        out.write(block)
        n -= len(block)


def _layers(inputs, models=MODELS):
    """Validate the independent, digest-pinned source selection, not implicit prefixes."""
    fields = []
    seen = set()
    for item in inputs:
        name = item["name"]
        _require(
            re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}", name) and name not in seen,
            "Repeated or unsafe layer name",
        )
        seen.add(name)
        path = Path(item["file"]).resolve()
        _require(
            path.is_relative_to(grass.WORK.resolve())
            and path.suffix == ".jsonl"
            and path.is_file()
            and grass.digest(path) == item["sha256"],
            "Wrong private layer digest",
        )
        metres = item.get("tile_m", 384)
        _require(type(metres) is int and 32 <= metres <= 2048, "Invalid tile size")
        culls = {
            "sward": [100, 150],
            "ground": [110, 155],
            "shrub": [160, 240],
            "tree": [500, 700],
        }
        if "touge_hedge_bamboo" in models:
            culls["hedge"] = [140, 205]
        user = item.get("cull_m", {})
        _require(set(user) <= set(culls) | set(models), "Unexpected culling group")
        culls.update(user)
        values = {}
        for key in models:
            category = (
                "hedge"
                if key.startswith("touge_hedge_")
                else "sward"
                if key.startswith("touge_")
                else "shrub"
                if key.endswith("willow_01")
                else "ground"
                if "grass" in key
                else "tree"
            )
            limits = culls.get(key, culls[category])
            _require(
                isinstance(limits, list)
                and len(limits) == 2
                and all(type(v) in (float, int) and math.isfinite(v) for v in limits)
                and 0 <= limits[0] < limits[1] <= 20000
                and round(100 * limits[0]) < round(100 * limits[1]),
                "Invalid vegetation cull",
            )
            values[key] = [round(100 * v) for v in limits]
        fields.append(
            {"name": name, "path": str(path), "metres": metres, "cull_cm": values}
        )
    _require(fields, "No foliage layers selected")
    return fields


def _prior():
    record = detail._digest_json(PARENT / "summary.json", PIN)
    _require(
        record["mesh_sha256"] == MESH
        and record["collision_sha256"] == booth.COLLISION
        and record["event_instances"] == 31,
        "Incorrect Detailed stage",
    )
    grass.pinned(PARENT / "dist", record["files"])
    grass.pinned(PARENT / "view" / pilot.PAKS, record["files"])
    grass.pinned(
        PARENT / "back",
        {
            str(CELL): LEGACY,
            str(CELL.with_suffix(".uexp")): record["legacy_exports"][CELL.stem],
        },
    )
    return record


def _reference():
    meta = detail._digest_json(
        booth.TICKET, "6cdd76af64ff60691faecd6289e8184e0fce6f22ac73dee704f7b1dcd2b85bd9"
    )
    report = detail._digest_json(
        Path(meta["work"]) / "acr/additive" / booth.MANIFEST, booth.TOLL_REPORT
    )
    giants = report["cell"]["visuals"]["objects"]["by_reference"]["component_list"]
    receipt = detail._digest_json(sward.ROOT / "first/summary.json", sward.FIRST_SHA)
    field = detail._digest_json(sward.ROOT / "first" / sward.REPORT, receipt["proof"])
    events = detail._digest_json(
        detail.PARENT / "components.json", detail._registered()["proof"]
    )
    components = giants + field["component_list"] + events["component_list"]
    ids = [uid for item in components for uid in item["ids"]]
    _require(
        len(components) == EXISTING
        and len(set(ids)) == len(ids) == 26634 + 31
        and {
            c["templates"][0]: c["mesh"]
            for c in components[:25]
            if c["templates"] != ["gate"]
        }
        == MODELS,
        "Prior placements or template bindings changed",
    )
    return ids, {
        k: v for k, v in report["placement"].items() if type(v) in (float, int)
    }


def _owner(old, new, extra):
    prior = [*range(1794, 1811), *range(1867, COUNT + 1)]
    _require(
        len(old) == 285
        and len(prior) == EXISTING
        and struct.unpack_from("<44i", old, 45) == (43, *prior)
        and new
        == old[:45]
        + struct.pack(
            f"<{44 + extra}i", 43 + extra, *prior, *range(COUNT + 1, COUNT + 1 + extra)
        )
        + old[45 + 44 * 4 :],
        "Changed components or actor",
    )


def _splice(data, parent, temp, candidate, extra, output):
    """Restore 882 verbatim. The upstream writer and retoc already produced
    the complete name table, dependency order and new HISM exports."""
    source, _, old, _, _ = booth._cell(data, parent, COUNT)
    begin, end, rows, _, _ = booth._cell(temp, candidate, COUNT + extra)
    i, n, _ = old[detail.MESH]
    at, m, _ = rows[detail.MESH]
    _require(
        (at, m) == (i, 4)
        and temp[begin + at : begin + at + m] == data[source + i : source + i + m],
        "Unexpected withheld body",
    )
    first, _ = candidate.ranges[candidate.paths[pilot.CELL]]
    header = detail._resize(temp[first:begin], COUNT + extra, detail.MESH, n)
    with output.open("xb") as target:
        target.write(header)
        detail._copy(target, temp, begin, begin + at)
        detail._copy(target, data, source + i, source + i + n)
        detail._copy(target, temp, begin + at + m, end)


def _raw(dest, extra, option=None):
    raw = dest / "raw"
    folder = raw / "chunks"
    folder.mkdir(parents=True)
    manifest = PARENT / "raw/manifest.json"
    with (
        booth._read(PARENT / "dist") as (a, old),
        booth._read(dest / "scratch") as (b, new),
    ):
        Index = json.loads(manifest.read_bytes())
        _require(
            Index["chunk_paths"] == {v.hex(): k for k, v in old.paths.items()}
            and len(old.ranges) == 253
            and old.paths[pilot.CELL] == new.paths[pilot.CELL],
            "Wrong Detailed archive",
        )
        omitted = set()
        if option is None:
            shutil.copyfile(manifest, raw / "manifest.json")
        else:
            omitted = option.extend(Index, raw, a, old, b, new)
        cell = old.paths[pilot.CELL]
        for key, (offset, n) in old.ranges.items():
            target = folder / key.hex()
            if key in omitted:
                continue
            if key == cell:
                _splice(a, old, b, new, extra, target)
            else:
                with target.open("xb") as out:
                    detail._copy(out, a, offset, offset + n)
    return raw


def _head(data, index):
    start, _ = index.ranges[index.paths[pilot.CELL]]
    h = struct.unpack_from("<15I", data, start)
    return data[start : start + h[1]], h


def _deps(header, h, i):
    row = struct.unpack_from("<5i", header, h[10] + i * 20)
    count = sum(row[1:])
    _require(
        min(row[1:]) >= 0
        and (count == 0 or 0 <= row[0] and h[11] + 4 * (row[0] + count) <= h[12]),
        "Bad export dependencies",
    )
    return row[1:], struct.unpack_from(f"<{count}i", header, h[11] + 4 * row[0])


def _check_deps(old, updated, n, added, option=None):
    a, ha = old
    b, hb = updated
    if option is None:
        _require(
            a[60 : ha[8]] == b[60 : hb[8]] and a[ha[12] :] == b[hb[12] :],
            "Changed imports, names or packages",
        )
    else:
        option.check_bindings(a, ha, b, hb)
    for i in range(COUNT):
        counts, entries = _deps(a, ha, i)
        if i == OWNER:
            _require(counts == (1, 0, 52, 0), "Unexpected prior owner dependencies")
            counts = (1, 0, 52 + n, 0)
            entries += tuple(range(COUNT + 1, COUNT + 1 + n))
        _require(
            _deps(b, hb, i) == (counts, entries),
            "Changed original creation dependencies",
        )
    schedule = list(struct.iter_unpack("<II", b[hb[9] : hb[10]]))
    order = {entry: i for i, entry in enumerate(schedule)}
    _require(
        len(order) == len(schedule) == 2 * (COUNT + n)
        and all(order[i, 0] < order[i, 1] for i in range(COUNT + n)),
        "Invalid creation schedule",
    )
    for i, ref in enumerate(added, COUNT):
        _require(
            _deps(b, hb, i) == ((1, 0, 2, 0), (OWNER + 1, -ref, 893))
            and order[OWNER, 0] < order[i, 0] < order[OWNER, 1]
            and order[892, 0] < order[i, 1],
            "Wrong mesh or actor dependency",
        )


def _check_archive(dest, record, option=None):
    blocks = record["component_list"]
    n = len(blocks)
    _require(n == record["components"] > 0, "No components written")
    with (
        booth._read(PARENT / "dist") as (a, old),
        booth._read(dest / "dist") as (b, new),
    ):
        models = MODELS
        changed = set()
        if option is None:
            _require(
                old.paths == new.paths
                and old.ranges.keys() == new.ranges.keys()
                and len(old.ranges) == 253,
                "Unexpected package inventory",
            )
        else:
            changed = option.verify_inventory(old, b, new)
            models = option.models
        cell = old.paths[pilot.CELL]
        for key, (i, size) in old.ranges.items():
            if key != cell and key not in changed:
                j, after = new.ranges[key]
                _require(
                    old.tags[key] == new.tags[key] and size == after,
                    "Changed non-cell content",
                )
                booth.chunks._identical(a, b, i, j, size)
        start, end, prior, refs, names = booth._cell(a, old, COUNT)
        base, stop, rows, bound, new_names = booth._cell(b, new, COUNT + n)
        if option is not None:
            prior = option.adjust_indices(prior, _head(a, old), _head(b, new))
        _require(
            refs == bound[: len(refs)]
            and names == new_names[: len(names)]
            and stop - base < 2**31,
            "Changed bindings or oversized native stage cell",
        )
        for i, (p, length, tag) in enumerate(prior):
            _require(
                rows[i]
                == (p + 4 * n * (i > OWNER), length + 4 * n * (i == OWNER), tag),
                "Changed pre-existing export",
            )
        at, length, _ = prior[OWNER]
        booth.chunks._identical(a, b, start, base, at)
        _owner(
            a[start + at : start + at + length],
            b[base + at : base + at + length + n * 4],
            n,
        )
        booth.chunks._identical(
            a,
            b,
            start + at + length,
            base + at + length + n * 4,
            end - start - at - length - 4,
        )
        p, length, _ = rows[detail.MESH]
        _require(
            hashlib.sha256(memoryview(b)[base + p : base + p + length]).hexdigest()
            == MESH,
            "Changed Detailed visual geometry",
        )
        appended = []
        cursor = end - start - 4 + n * 4
        used = set()
        for entry, (p, size, meta) in zip(blocks, rows[COUNT:], strict=True):
            text, number = struct.unpack_from("<II", meta)
            name = f"{new_names[text]}_{number - 1}"
            _require(
                p == cursor
                and number > 0
                and entry["export"] == name
                and name not in used
                and new_names[text] == "AcrMgHISM_" + entry["mesh"].rsplit("/", 1)[-1]
                and size == entry["bytes"]
                and meta[8:] == prior[1793][2][8:]
                and entry["class"] == "HierarchicalInstancedStaticMeshComponent"
                and entry["material"] is None
                and models[entry["templates"][0]] == entry["mesh"],
                "Unexpected new component export",
            )
            used.add(name)
            marker = struct.pack("<ii", 128, entry["instances"])
            i = base + p + size - 128 * entry["instances"] - 64 * entry["clusters"] - 28
            _require(
                i >= base + p + 37 and b[i : i + 8] == marker, "Missing transform array"
            )
            mesh = -struct.unpack_from("<i", b, i - 37)[0]
            _require(
                0 < mesh <= len(bound)
                and isinstance(bound[mesh - 1], tuple)
                and bound[mesh - 1][0] == entry["mesh"],
                "Unresolved plant mesh",
            )
            appended.append(mesh)
            cursor += size
        _require(
            base + cursor + 4 == stop and b[stop - 4 : stop] == a[end - 4 : end],
            "Wrong native footer",
        )
        _check_deps(_head(a, old), _head(b, new), n, appended, option)
        return stop - base


def _package(trial, record, option=None):
    dest = trial.dest
    scratch = dest / "scratch"
    scratch.mkdir()
    trial.run(
        sward.RETOC,
        "to-zen",
        "--version",
        "UE5_6",
        dest / "legacy",
        scratch / pilot.TOC,
    )
    raw = _raw(dest, record["components"], option)
    final = dest / "dist"
    final.mkdir()
    trial.run(sward.RETOC, "pack-raw", raw, final / pilot.TOC)
    for filename in pilot.STATIC:
        shutil.copyfile(PARENT / "dist" / filename, final / filename)
    grass.pinned(final, pilot.STATIC)
    _require(
        {p.name for p in final.iterdir()} == booth.PAIRED.keys()
        and all(
            p.is_file() and p.stat().st_nlink == 1 and p.resolve() == p
            for p in final.iterdir()
        ),
        "Unexpected deployment inventory",
    )
    trial.run(sward.RETOC, "verify", final / pilot.TOC)
    trial.run(sward.RETOC, "verify", final / (grass.REGISTRY + ".utoc"))
    return _check_archive(dest, record, option)


def _mount(trial):
    dest = trial.dest
    view = dest / "view" / pilot.PAKS
    view.mkdir(parents=True)
    for p in (PARENT / "view" / pilot.PAKS).iterdir():
        if p.name.startswith(("global.", "pakchunk")) and p.suffix in {
            ".pak",
            ".ucas",
            ".utoc",
        }:
            os.link(p, view / p.name)
    final = dest / "dist"
    hashes = {}
    for name in booth.PAIRED:
        shutil.copyfile(final / name, view / name)
        hashes[name] = grass.digest(final / name)
    grass.pinned(view, hashes)
    trial.invoke(dest / "view", "check", grass.RELATIVE, dest)
    return hashes


def _compare_poses(expected, actual, placement):
    """Compare the mounted UE transform to the independent double-precision
    Stage frame. FTransforms from the reader store single-precision cm."""
    import numpy as np
    from scipy.spatial.transform import Rotation

    theta = math.radians(placement["theta_deg"])
    c, s = math.cos(theta), math.sin(theta)
    basis = np.array([[c, 0, s], [-s, 0, c], [0, 1, 0]])
    origin = np.array([placement["cx"], 0, placement["cz"]])
    offsets = np.array([placement["tx"], placement["tz"], placement["dy"]])
    worst = np.zeros(3)
    _require(
        actual.shape == expected.shape and actual.shape[1] == 10 and len(actual) > 0,
        "Wrong pose array length",
    )
    for start in range(0, len(expected), 16384):
        rows = expected[start : start + 16384]
        data = actual[start : start + 16384].astype("float64")
        _require(
            np.isfinite(data).all()
            and np.isfinite(rows).all()
            and (rows[:, 7:] > 0).all()
            and np.max(abs(np.linalg.norm(rows[:, 3:7], axis=1) - 1)) < 1e-4
            and np.max(abs(np.linalg.norm(data[:, 6:], axis=1) - 1)) < 0.003,
            "Non-finite or invalid plant pose",
        )
        world = (rows[:, :3] - origin) @ basis.T + offsets
        mat = basis @ Rotation.from_quat(rows[:, 3:7]).as_matrix()[:, :, [0, 2, 1]]
        live = Rotation.from_quat(data[:, 6:]).as_matrix()
        worst = np.maximum(
            worst,
            [
                np.linalg.norm(world - data[:, :3] * 0.01, axis=1).max() * 1000,
                np.max(abs(mat - live)),
                np.max(abs(data[:, 3:6] / rows[:, [7, 9, 8]] - 1)),
            ],
        )
    _require((worst <= [1.0, 1e-5, 1e-5]).all(), f"Mounted plant drift {worst}")
    return dict(
        zip(("position_mm", "basis_max", "scale_relative"), worst.tolist(), strict=True)
    )


def _poses(dest, job, record):
    """Use the source IDs for the cluster permutation, then independently
    check every root against mounted data and every bounding square."""
    import numpy as np

    count = record["instances"]
    groups = record["component_list"]
    fields = {k["name"]: k for k in job["layers"]}
    indices = {}
    membership = np.empty(count, dtype=np.int32)
    expected = np.empty((count, 10), dtype=np.float64)
    offset = 0
    totals = {name: {} for name in fields}
    for i, item in enumerate(groups):
        (key,) = item["templates"]
        layer = item["layer"]
        field = fields[layer]
        n = item["instances"]
        _require(
            0 < n == len(item["ids"]) <= 8192
            and item["metres"] == field["metres"]
            and item["cull_cm"] == field["cull_cm"][key],
            "Wrong component settings",
        )
        membership[offset : offset + n] = i
        indices.update((uid, k) for k, uid in enumerate(item["ids"], offset))
        offset += n
        group = totals[layer]
        group[key] = group.get(key, 0) + n
    _require(
        offset == len(indices) == count
        and record["clusters"] == sum(g["clusters"] for g in groups)
        and record["bytes"] == sum(g["bytes"] for g in groups),
        "Duplicate or missing placements",
    )
    for name, field in fields.items():
        metres = field["metres"]
        with Path(field["path"]).open("rb") as source:
            for line in source:
                row = json.loads(line)
                idx = indices.pop(row[0], None)
                _require(idx is not None, "Missing or repeated source ID")
                item = groups[membership[idx]]
                _require(
                    item["layer"] == name
                    and item["templates"] == [row[1]]
                    and item["square"] == [math.floor(row[k] / metres) for k in (2, 4)],
                    "Wrong layer, model or cluster square",
                )
                expected[idx] = row[2:12]
    _require(not indices, "Unrequested plant IDs")
    live = np.memmap(dest / "mounted.bin", dtype="<f4", mode="r").reshape(-1, 10)
    return totals, _compare_poses(expected, live, job["placement"])


def build(label, ticket, ticket_sha):
    """Issue an offline build only after all private archive and pose checks."""
    begin = time.perf_counter()
    last = begin
    elapsed = {}

    def mark(name):
        nonlocal last
        now = time.perf_counter()
        elapsed[name] = round(now - last, 3)
        last = now
        print(f"{name}  {elapsed[name]:.3f} s", flush=True)

    spec = detail._digest_json(ticket, ticket_sha)
    _require(
        set(spec) <= {"layers", "diagnostic_only", "hedge_kit_sha256"}
        and type(spec.get("diagnostic_only", False)) is bool,
        "Unexpected foliage selection",
    )
    option = None
    if "hedge_kit_sha256" in spec:
        from integrations.foliage_native_hedge import Hedge

        option = Hedge(spec["hedge_kit_sha256"])
    models = MODELS if option is None else option.models
    fields = _layers(spec["layers"], models)
    prior = _prior()
    ids, placement = _reference()
    dest = _fresh(ROOT, label)
    trial = Trial(dest)
    trial.compile()
    view = PARENT / "view" if option is None else option.stage(trial)
    mark("preflight")
    path = dest / "shell" / CELL
    compact(PARENT / "back" / CELL, path)
    reserved = dest / "ids.txt"
    reserved.write_text("\n".join(ids), encoding="utf8")
    job = {
        "cell": str(path),
        "output": str(dest / "legacy" / CELL),
        "ids": str(dest / "hism.json"),
        "previous": str(reserved),
        "models": models,
        "layers": fields,
        "placement": placement,
    }
    _json(dest / "job.json", job)
    trial.invoke(view, "write", dest / "job.json")
    record = json.loads((dest / "hism.json").read_bytes())
    mark("cluster")
    size = _package(trial, record, option)
    mark("pack_and_compare")
    hashes = _mount(trial)
    if option is not None:
        option.verify_mount(trial)
    mark("native_readback")
    counts, drift = _poses(dest, job, record)
    mark("placement_check")
    _require(
        _layers(spec["layers"], models) == fields
        and grass.digest(ticket) == ticket_sha,
        "Source changed during build",
    )
    grass.pinned(dest / "dist", hashes)
    grass.pinned(PARENT / "dist", prior["files"])
    mark("recheck")
    return booth._record(
        dest,
        {
            "source": str(PARENT / "dist"),
            "control": prior["files"],
            "trial": str(dest / "dist"),
            "files": hashes,
            "package_bytes": sum(f.stat().st_size for f in (dest / "dist").iterdir()),
            "cell_bytes": size,
            "parent_sha256": PIN,
            "mesh_sha256": MESH,
            "collision_sha256": booth.COLLISION,
            "events_sha256": prior["events_sha256"],
            "event_instances": 31,
            "retained_chunks": 252 if option is None else 251,
            **({} if option is None else option.receipt()),
            "retained_exports": COUNT - 1,
            "prior_components": EXISTING,
            "old_instances": 26634,
            "added_instances": record["instances"],
            "clusters": record["clusters"],
            "components": record["components"],
            "component_bytes": record["bytes"],
            "tiers": counts,
            "ticket_sha256": ticket_sha,
            "tool_sha256": _tool_key(),
            "hism_sha256": grass.digest(dest / "hism.json"),
            "job_sha256": grass.digest(dest / "job.json"),
            "mounted_sha256": grass.digest(dest / "mounted.bin"),
            "maximum_error": drift,
            "seconds": elapsed,
            "total_seconds": round(time.perf_counter() - begin, 3),
            "game_tested": False,
            "diagnostic_only": spec.get("diagnostic_only", False),
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("label")
    cli.add_argument("ticket", type=Path)
    cli.add_argument("ticket_sha")
    args = cli.parse_args()
    print(json.dumps(build(args.label, args.ticket, args.ticket_sha), indent=2))
