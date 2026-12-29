"""Reference-only rally operations on a pinned private Skyline grass trial.

No stock package is emitted. The only edited package is the generated gameplay
cell, with a new component tail and the corresponding owner references.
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
from pathlib import Path

from integrations import grass_native as grass
from integrations import nagao_native as pilot
from integrations import sward_native as sward
from integrations import sward_packed as packed
from integrations import toll_grass as booth
from touge.acr import _require

ROOT = grass.WORK / "skyline/event-native"
LAB = grass.ROOT / "integrations/event_lab"
COUNT = 1874
COMPONENTS = 25
HISM = "HierarchicalInstancedStaticMeshComponent"
STATIC = "StaticMeshComponent"
FILE = Path("events.json")
PROOF = "components.json"


def _label(root, label):
    _require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected private label")
    dest = root / label
    _require(
        dest.resolve() == dest and dest.is_relative_to(grass.WORK.resolve()),
        "Unexpected trial path",
    )
    return dest


def _fresh(label):
    dest = _label(ROOT, label)
    _require(not os.path.lexists(dest), "Existing private trial")
    dest.mkdir(parents=True)
    return dest


class EventTrial(sward.Trial):
    def compile(self):
        dest = self.dest
        src = dest / "source"
        src.mkdir()
        project = src / "EventLab.csproj"
        config = (sward.LAB / "BambooLab.csproj").read_text(encoding="utf8")
        _require(config.count("AcrRef.BambooLab") == 1, "Changed local lab")
        project.write_text(
            config.replace("AcrRef.BambooLab", "AcrRef.EventLab"), encoding="utf8"
        )
        shutil.copyfile(LAB / "EventLab.cs", src / "EventLab.cs")
        feed = dest / "offline"
        feed.mkdir()
        self.run(
            sward.DOTNET,
            "build",
            project,
            "-c",
            "Release",
            f"-p:Reader={sward.READER}",
            "-o",
            dest / "bin",
            "--source",
            feed,
            "-p:UseSharedCompilation=false",
            "-p:NuGetAudit=false",
            "-v:q",
        )
        shutil.copyfile(pilot.LAB / "bin" / sward.CMP, dest / "bin" / sward.CMP)
        grass.pinned(dest, {"bin/" + sward.CMP: pilot.TOOL_PINS["bin/" + sward.CMP]})

    def event(self, mode, view, report, *args):
        self.env["ACR_GAME_DIR"] = str(view)
        self.run(
            sward.DOTNET,
            self.dest / "bin/EventLab.dll",
            mode,
            self.dest / FILE,
            report,
            *args,
        )

    def assemble(self, source, summary, report, events_sha):
        dest = self.dest
        records = dest / FILE
        history = _history(report, source)
        field = sward._pinned_json(records, events_sha)
        groups = _events(field, history)
        legacy = dest / "legacy"
        before = self.inspect(source / "dist" / pilot.TOC, "prior")
        self.legacy(
            source / "view" / pilot.PAKS, "Touge/Stages/TougeSkylinePilot/", legacy
        )
        cell = legacy / grass.RELATIVE
        control = dest / "control" / grass.RELATIVE
        control.parent.mkdir(parents=True)
        for f in (cell, cell.with_suffix(".uexp")):
            _require(
                f.resolve() == f and f.stat().st_nlink == 1,
                "Unexpected conversion link",
            )
            f.rename(control.with_suffix(f.suffix))
        proof = dest / PROOF
        self.event("write", source / "view", report, control, proof, cell)
        receipt = json.loads(proof.read_bytes())
        entries = _receipt(receipt, groups, history)
        _require(
            cell.with_suffix(".uexp").stat().st_size < 400000000,
            "Exceeded display budget",
        )
        shutil.copytree(source / "assets" / sward.BRUSH, legacy / sward.BRUSH)
        temporary = dest / "pack"
        temporary.mkdir()
        self.run(
            sward.RETOC, "to-zen", "--version", "UE5_6", legacy, temporary / pilot.TOC
        )
        changing = self.inspect(temporary / pilot.TOC, "converted")
        raw = dest / "raw"
        self.run(sward.RETOC, "unpack-raw", temporary / pilot.TOC, raw)

        def fetch(key):
            target = dest / (key + ".bin")
            self.run(sward.RETOC, "get", source / "dist" / pilot.TOC, key, target)
            return target

        _restore(before, changing, raw, fetch)
        final = dest / "dist"
        final.mkdir()
        self.run(sward.RETOC, "pack-raw", raw, final / pilot.TOC)
        for filename in pilot.STATIC:
            shutil.copyfile(source / "dist" / filename, final / filename)
        grass.pinned(final, pilot.STATIC)
        self.run(sward.RETOC, "verify", final / (grass.REGISTRY + ".utoc"))
        after = self.inspect(final / pilot.TOC, "combined")
        _unchanged(before, after)
        mesh_sha = _packed(source / "dist", final, entries, groups)
        _require(
            {p.name for p in final.iterdir()} == summary["files"].keys()
            and all(
                p.is_file() and p.stat().st_nlink == 1 and p.resolve() == p
                for p in final.iterdir()
            ),
            "Wrong private dist",
        )
        view = sward._view(dest, "view")
        for name in summary["files"]:
            shutil.copyfile(final / name, view / name)
        digests = {k: grass.digest(final / k) for k in summary["files"]}
        grass.pinned(view, digests)
        self.legacy(view, "TougeSkylinePilot/_Generated_/" + grass.CELL, dest / "back")
        self.event(
            "verify", dest / "view", report, dest / "back" / grass.RELATIVE, proof
        )
        _require(grass.digest(records) == events_sha, "Event input changed")
        return booth._record(
            dest,
            {
                "source": str(source / "dist"),
                "trial": str(final),
                "control": summary["files"],
                "files": digests,
                "package_bytes": sum((final / k).stat().st_size for k in digests),
                "prior_summary_sha256": grass.digest(source / "summary.json"),
                "stock_packages_copied": 0,
                "retained_chunks": 251,
                "old_exports": COUNT,
                "collision_sha256": booth.COLLISION,
                "mesh_sha256": mesh_sha,
                "events_sha256": events_sha,
                "proof": grass.digest(proof),
                "event_instances": receipt["instances"],
                "components": len(entries),
                "static": sum(c["class"] == STATIC for c in entries.values()),
                "cull_cm": [22000, 28000],
                "game_tested": False,
            },
        )


def _material_key(row):
    values = row.get("materials", [])
    if not any(values):
        return None
    return "|".join(x or "" for x in values) + ("|" if len(values) == 1 else "")


def _events(field, old_rows):
    from integrations.event_assets import KEYS, template

    rows = field["instances"]
    used = {i for c in old_rows for i in c["ids"]}
    _require(0 < len(rows) == field.get("count", len(rows)), "Wrong event count")
    groups = {}
    vehicles = 0
    for row in rows:
        name = row["template"]
        uid = row["id"]
        _require(
            isinstance(uid, str) and uid.strip() and uid not in used,
            "Repeated or empty placement ID",
        )
        used.add(uid)
        key = name.removeprefix("event_")
        _require(name == "event_" + key and key in KEYS, "Unknown event template")
        model = template(key)
        _require(
            all(
                row.get(k) == model.get(k)
                for k in ("mesh", "materials", "allow_static")
            )
            and row.get("collision", False) is False,
            "Unknown stock binding or collision",
        )
        if row.get("allow_static"):
            vehicles += 1
            _require(
                key == "security_car" and vehicles == 1,
                "Only one approved parked security car",
            )
        custom = row.get("custom_data")
        if "custom_data" in model:
            _require(
                isinstance(custom, list)
                and len(custom) == 3
                and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in custom),
                "Expected three packed crowd values",
            )
        else:
            _require(custom is None, "Unexpected custom data")
        t = row["transform"]
        p, q, s = t["position"], t["rotation"], t["scale"]
        _require(
            t.get("matrix") is None
            and len(p) == 3
            and len(q) == 4
            and len(s) == 3
            and all(type(v) in (float, int) and math.isfinite(v) for v in (*p, *q, *s))
            and min(s) > 0
            and abs(sum(v * v for v in q) - 1) < 1e-5,
            "Wrong event transform",
        )
        groups.setdefault((row["mesh"], _material_key(row)), {})[uid] = row
    return groups


def _receipt(receipt, groups, history):
    entries = receipt["component_list"]
    _require(
        len(entries) == len(groups) == receipt["components"]
        and sum(map(len, groups.values())) == receipt["instances"],
        "Missing group",
    )
    used = {c["export"] for c in history}
    assigned = set()
    result = {}
    for entry in entries:
        name = entry["export"]
        group = (entry["mesh"], entry["material"])
        _require(
            name not in used and group in groups and group not in assigned,
            "Repeated component or binding",
        )
        assigned.add(group)
        used.add(name)
        rows = groups[group]
        static = any(v.get("allow_static") for v in rows.values())
        _require(
            entry["class"] == (STATIC if static else HISM)
            and len(rows) == entry["instances"] == len(entry["ids"])
            and rows.keys() == set(entry["ids"])
            and set(entry["templates"]) == {r["template"] for r in rows.values()},
            "Wrong instance family, template or IDs",
        )
        result[name] = entry
    return result


def _unchanged(before, after):
    _require(
        before.keys() == after.keys()
        and len(before) == 253
        and {k for k in before if before[k] != after[k]} <= {"-", pilot.CELL}
        and before[pilot.CELL] != after[pilot.CELL]
        and all(
            before[k][0] == after[k][0] and before[k][2] == after[k][2] for k in before
        ),
        "Changed original package or included stock data",
    )


def _owner(old, new, added):
    prior = struct.pack("<26i", COMPONENTS, *range(1794, 1811), *range(1867, 1875))
    active = struct.pack(
        f"<{26 + added}i",
        COMPONENTS + added,
        *range(1794, 1811),
        *range(1867, 1875),
        *range(COUNT + 1, COUNT + 1 + added),
    )
    _require(
        len(old) == 213
        and old[45 : 45 + len(prior)] == prior
        and new == old[:45] + active + old[45 + len(prior) :],
        "Changed existing component owner",
    )


def _packed(source, final, entries, groups):
    """Read original and final Zen chunks. Name and material bindings stay resolved."""
    with booth._read(source) as (a, old), booth._read(final) as (b, new):
        _require(
            old.paths == new.paths and len(old.paths) == 252, "New non-stage package"
        )
        for path, key in old.paths.items():
            if path == pilot.CELL:
                continue
            i, size = old.ranges[key]
            j, n = new.ranges[key]
            _require(
                size == n and old.tags[key] == new.tags[key], "Changed external package"
            )
            booth.chunks._identical(a, b, i, j, n)
        start, stop, exports, refs, names = booth._cell(a, old, COUNT)
        base, end, rows, bindings, table = booth._cell(b, new, COUNT + len(entries))
        packages, keys = packed._packages(a, old, start)
        appended, hashes = packed._packages(b, new, base)
        permitted = {mesh for mesh, _ in groups}
        permitted.update(
            p for _, slots in groups for p in (slots or "").split("|") if p
        )
        _require(
            set(appended) == set(packages) | permitted
            and hashes.startswith(keys)
            and bindings[: len(refs)] == refs
            and table[: len(names)] == names,
            "Changed parent name, import or material binding",
        )
        positions = [appended.index(item) for item in packages]
        delta = 4 * len(entries)
        for i, (off, size, meta) in enumerate(exports):
            _require(
                rows[i]
                == (
                    off + delta * (i > packed.OWNER),
                    size + delta * (i == packed.OWNER),
                    packed._remap(meta, positions),
                ),
                "Edited existing export metadata",
            )
        pos, n, _ = exports[packed.OWNER]
        booth.chunks._identical(a, b, start, base, pos)
        _owner(
            a[start + pos : start + pos + n],
            b[base + pos : base + pos + n + delta],
            len(entries),
        )
        booth.chunks._identical(
            a, b, start + pos + n, base + pos + n + delta, stop - 4 - start - pos - n
        )
        cursor = stop - 4 - start + delta
        seen = set()
        for off, size, meta in rows[COUNT:]:
            text, number = struct.unpack_from("<II", meta)
            name = table[text] + (f"_{number - 1}" if number else "")
            _require(
                name in entries
                and name not in seen
                and off == cursor
                and size == entries[name]["bytes"],
                "Unexpected event export",
            )
            seen.add(name)
            cursor += size
        _require(
            base + cursor + 4 == end
            and a[stop - 4 : stop] == b[end - 4 : end]
            and seen == entries.keys(),
            "Wrong cell tail",
        )
        off, size, _ = rows[882]
        return hashlib.sha256(memoryview(b)[base + off : base + off + size]).hexdigest()


def _parent(label, sha):
    source = _label(sward.ROOT, label)
    summary = sward._pinned_json(source / "summary.json", sha)
    _require(
        summary["files"].keys() == booth.PAIRED.keys()
        and summary["kit_sha256"] == sward.KIT_SHA
        and summary["field_sha256"] == packed.FIELD_SHA256
        and summary["collision_sha256"] == booth.COLLISION
        and summary["proof"]
        == sward._pinned_json(sward.ROOT / "first/summary.json", sward.FIRST_SHA)[
            "proof"
        ],
        "Unapproved stage or grass field",
    )
    grass.pinned(
        source, {sward.REPORT: summary["proof"], "field.json": summary["field_sha256"]}
    )
    grass.pinned(source / "dist", summary["files"])
    grass.pinned(source / "view" / pilot.PAKS, summary["files"])
    grass.pinned(source / "dist", pilot.STATIC)
    return source, summary


def _history(report, source):
    history = json.loads(report.read_bytes())["cell"]["visuals"]["objects"][
        "by_reference"
    ]["component_list"]
    plants = json.loads((source / sward.REPORT).read_bytes())["component_list"]
    history += plants
    _require(
        len(history) == 25 and sum(r["instances"] for r in history) == 4852 + 21782,
        "Wrong prior component set",
    )
    return history


def _restore(original, temporary, raw, fetch):
    _require(original.keys() == temporary.keys(), "Wrong conversion inventory")
    for path, (key, *_) in original.items():
        if path in ("-", pilot.CELL) or original[path] == temporary[path]:
            continue
        _require(
            Path(path).stem in grass.MATERIALS and temporary[path][0] == key,
            "Changed package outside metadata allowlist",
        )
        src = fetch(key)
        dest = raw / "chunks" / key
        before, after = src.read_bytes(), dest.read_bytes()
        _require(
            before[:20] == after[:20]
            and before[22:] == after[22:]
            and dest.resolve() == dest
            and dest.stat().st_nlink == 1,
            "Unexpected metadata drift",
        )
        shutil.copyfile(src, dest)


def build(label, source_label, parent_sha, events, events_sha):
    source, summary = _parent(source_label, parent_sha)
    report = booth._inputs() / booth.MANIFEST
    payload = Path(events).read_bytes()
    _require(hashlib.sha256(payload).hexdigest() == events_sha, "Unknown placements")
    _events(json.loads(payload), _history(report, source))
    trial = EventTrial(_fresh(label))
    (trial.dest / FILE).write_bytes(payload)
    trial.compile()
    return trial.assemble(source, summary, report, events_sha)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--parent", required=True)
    parser.add_argument("--parent-sha", required=True)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--events-sha", required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.label, args.parent, args.parent_sha, args.events, args.events_sha
            ),
            indent=2,
        )
    )
