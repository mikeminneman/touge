"""Offline eight-mesh grass field on the exact two-station control.

Requires the previously verified toll comparison, installed local tools,
the original v1 sward mesh kit and a separately approved placement field.
Only the six files under <label>/dist belong to the resulting private trial.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from integrations import grass_native as grass
from integrations import nagao_native as pilot
from integrations import toll_grass as booth
from touge.acr import _require

ROOT = grass.WORK / "skyline/sward-toll"
ASSETS = grass.WORK / "reviews/brush/sward/v1/assets"
KIT_SHA = "bc0d71433bd51ab9b7b4e2fcdf97cb4b998d58294bca5afd28db59a4d3a5eb9e"
VARIANTS = ("Cover", "Crest", "Cut", "Early", "Field", "Fringe", "High", "Silver")
BRUSH = "acr/Content/TougeBrush/Sward"
MESH = {
    f"touge_susuki_{key.lower()}": f"/Game/TougeBrush/Sward/SM_Susuki_{key}"
    for key in VARIANTS
}
ADDITIONS = {
    f"../../../{BRUSH}/{part}.uasset"
    for part in (
        *(f"SM_Susuki_{key}" for key in VARIANTS),
        "Mat/MI_susuki",
        "Tex/T_susuki_color",
        "Tex/T_susuki_spec",
        "Tex/T_susuki_normal",
    )
}
RETOC = grass.TOOLS / "bin/retoc.exe"
DOTNET = grass.TOOLS / "dotnet/dotnet.exe"
READER = grass.BUILDER / "tools/acr-ref"
LAB = grass.ROOT / "integrations/bamboo_lab"
SRC = grass.ROOT / "integrations/sward_lab"
TEMPLATES = pilot.LAB / "template"
REPORT = "hism.json"
CMP = "oo2core_9_win64.dll"
FIRST_SHA = "6b21145351a5f35b1ffdb44f6bc61971de7ce1e896bcbc5eff19aede6fd67084"
LANDMARKS = {
    f"../../../{grass.PREFIX}/Tex/T_strip_touge_landmark_{name}.uasset"
    for name in ("clay", "siding", "slate")
}
SCENERY = {
    f"../../../{grass.PREFIX}/Mat/MI_native_rock_0.uasset",
    f"../../../{grass.PREFIX}/Mat/MI_edge_tarmac_alsace_dark_rock_0.uasset",
    f"../../../{grass.PREFIX}/Tex/T_strip_touge_lake.uasset",
}


def _pinned_json(path, sha):
    data = Path(path).read_bytes()
    _require(hashlib.sha256(data).hexdigest() == sha, "Wrong ticket or prior receipt")
    return json.loads(data)


def _buildings_visuals(original, updated, environment=None):
    """Hold the road and paving, and account for any explicitly approved terrain change."""
    a, b = (rep["cell"]["visuals"] for rep in (original, updated))
    _require(
        original["stage"] == updated["stage"] == "skyline"
        and original["placement"] == updated["placement"]
        and a["objects"]["by_reference"]["component_list"]
        == b["objects"]["by_reference"]["component_list"],
        "Different scene frame or prior vegetation",
    )
    _require(
        len(b["sections"]) == len(b["materials"]) == 39
        and all(
            a[k] == b[k]
            for k in (
                "sections",
                "materials",
                "touge_toll_paving",
                "touge_toll_wing",
                "touge_surface_sha256",
                "road",
            )
        ),
        "Reordered material slots or changed road, paving or wing",
    )
    expected = 2985779
    terrain = a["terrain"]
    if environment is not None:
        _require(
            isinstance(environment, dict)
            and {"terrain", "triangles_total"} <= environment.keys(),
            "Incomplete environment approval",
        )
        terrain = environment["terrain"]
        pattern = r"\d+ vertices, (\d+) triangles in (\d+) sections"
        old, new = (re.fullmatch(pattern, t) for t in (a["terrain"], terrain))
        _require(old and new and old[2] == new[2], "Unexpected terrain schema")
        expected += int(new[1]) - int(old[1])
        _require(
            environment["triangles_total"] == expected,
            "Unaccounted environment triangles",
        )
    _require(
        b["terrain"] == terrain
        and b["triangles_total"] == expected
        and b["objects"]["triangles"] == 232291
        and b["objects"]["triangles"] - a["objects"]["triangles"] == 14134,
        "Expected five neighbouring buildings and raised lettering",
    )


def buildings_parent(original, ticket, digest):
    """Validate the new private ticket against the registered original two gates."""
    meta = _pinned_json(ticket, digest)
    _require(
        {"stage", "work", "files", "report_sha256"} <= meta.keys()
        and isinstance(meta["files"], dict)
        and meta["files"].keys() == booth.TOLL.keys()
        and all(
            isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
            for v in (*meta["files"].values(), meta["report_sha256"])
        )
        and meta["report_sha256"] != booth.TOLL_REPORT
        and meta["files"][pilot.DATA] != booth.TOLL[pilot.DATA],
        "Expected a new private parent with all six pins",
    )
    parent = Path(meta["work"]) / "acr/additive"
    stage = Path(meta["stage"])
    _require(
        parent.is_absolute()
        and parent.resolve() != original.resolve()
        and stage.is_absolute()
        and {p.name for p in (parent / "dist").iterdir()} == booth.TOLL.keys(),
        "Wrong or reused buildings parent",
    )
    _buildings_visuals(
        _pinned_json(original / booth.MANIFEST, booth.TOLL_REPORT),
        _pinned_json(parent / booth.MANIFEST, meta["report_sha256"]),
        meta.get("environment"),
    )
    grass.pinned(stage, {"collision.glb": booth.COLLISION})
    grass.pinned(parent / "dist", meta["files"])
    grass.pinned(parent / "check" / pilot.PAKS, meta["files"])
    _require(
        booth.chunks.registry(original / "dist", parent / "dist")["chunks"] == 11
        and all(
            meta["files"][name] == grass.PAK
            for name in (grass.STAGE + ".pak", grass.REGISTRY + ".pak")
        ),
        "Changed registry or pack files",
    )
    return parent, meta


def _initial_sward(expected):
    first = ROOT / "first"
    prior = _pinned_json(first / "summary.json", FIRST_SHA)
    _require(
        expected == prior["field_sha256"]
        and prior["kit_sha256"] == KIT_SHA
        and prior["toll"] == booth.TOLL,
        "Buildings require the registered first sward",
    )
    grass.pinned(first, {REPORT: prior["proof"], "field.json": expected})
    grass.pinned(first / "dist", prior["files"])
    return prior


def _buildings_changes(old, new, *, scenery=False):
    """Bound the predecessor change to the known cell and three texture packages."""
    assets = LANDMARKS | SCENERY if scenery else LANDMARKS
    allowed = {"-", pilot.CELL} | assets
    _require(
        len(old) == 241
        and old.keys() == new.keys()
        and all((old[k][0], old[k][2]) == (new[k][0], new[k][2]) for k in old),
        "Changed parent inventory or package IDs",
    )
    changed = {k for k in old if old[k] != new[k]}
    _require(
        changed <= allowed and assets | {pilot.CELL} <= changed,
        "Expected only the new buildings, cell and header",
    )


def _fresh(label):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected a fresh review label"
    )
    dest = ROOT / label
    _require(
        dest.resolve() == dest
        and dest.is_relative_to(grass.WORK.resolve())
        and not os.path.lexists(dest),
        "Existing or unsafe trial",
    )
    dest.mkdir(parents=True)
    return dest


def _check_kit():
    _require(grass.digest(ASSETS / "hashes.json") == KIT_SHA, "Wrong sward kit")
    pins = json.loads((ASSETS / "hashes.json").read_bytes())
    _require(
        set(pins)
        == {"color.dds", "spec.dds", "normal.dds"}
        | {
            f"{v}/{i}"
            for v in VARIANTS
            for i in ("grass.glb", "grass-0.json", "grass-1.json", "grass-2.json")
        },
        "Incomplete sward kit",
    )
    grass.pinned(ASSETS, pins)


def _view(dest, name):
    target = dest / name / pilot.PAKS
    target.mkdir(parents=True)
    for f in (booth.PAIR / "view" / pilot.PAKS).iterdir():
        if f.name.startswith(("global.", "pakchunk")) and f.suffix in {
            ".ucas",
            ".utoc",
            ".pak",
        }:
            os.link(f, target / f.name)
    return target


class Trial:
    def __init__(self, dest):
        self.dest = dest
        mapping = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
        _require(
            grass.digest(mapping)
            == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5"
            and grass.digest(RETOC)
            == "6e9b61e1b92c0fc1b5f3fb4401673462e6525b287371aed325de6d73750e9425"
            and grass.digest(READER / "GameMeshInstances.cs")
            == "5604ea71f32e68d071605e6f5ef1d3cc14fbb0c873f763eb78d62d0dec1254c9",
            "Unexpected local tools",
        )
        self.env = {
            **os.environ,
            "ACR_GAME_DIR": str(dest / "probe"),
            "ACR_USMAP": str(mapping),
            "DOTNET_ROOT": str(DOTNET.parent),
            "DOTNET_GCServer": "0",
            "NUGET_PACKAGES": str(grass.TOOLS / "nuget"),
            "DOTNET_GENERATE_ASPNET_CERTIFICATE": "false",
            "DOTNET_NOLOGO": "1",
            "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
            "DOTNET_CLI_HOME": str(dest / "home"),
            "DOTNET_PROCESSOR_COUNT": "2",
            "DOTNET_GCHeapHardLimit": "A0000000",
            "DOTNET_GCConserveMemory": "7",
            "RAYON_NUM_THREADS": "2",
        }

    def run(self, *args, capture=False):
        return subprocess.run(
            [str(p) for p in args],
            env=self.env,
            cwd=self.dest,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            encoding="utf8",
            errors="replace",
            creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS,
        ).stdout

    def inspect(self, container, label):
        self.run(RETOC, "verify", container)
        text = self.run(
            RETOC, "list", "--path", "--size", "--hash", container, capture=True
        )
        (self.dest / (label + "-hashes.txt")).write_text(text, encoding="utf8")
        return grass.inventory(text)

    def legacy(self, mounted, mask, out):
        self.run(
            RETOC,
            "to-legacy",
            "--version",
            "UE5_6",
            "--no-shaders",
            "--no-script-objects",
            "--filter",
            mask,
            mounted,
            out,
        )

    def lab(self, mode, *args):
        self.run(DOTNET, self.dest / "bin/BambooLab.dll", "grass", mode, ASSETS, *args)

    def prepare(self):
        _check_kit()
        dest = self.dest
        src = dest / "source"
        src.mkdir()
        for file in (
            "BambooLab.csproj",
            "StaticPackage.cs",
            "Materials.cs",
            "BrushMeshCook.cs",
        ):
            shutil.copyfile(LAB / file, src / file)
        entry = (LAB / "BambooLab.cs").read_text(encoding="utf8")
        _require(entry.count("GrassLab.Run(") == 1, "Unexpected lab entry point")
        (src / "BambooLab.cs").write_text(
            entry.replace("GrassLab.Run(", "SwardLab.Run("), encoding="utf8"
        )
        for file in ("SwardLab.cs", "SwardCheck.cs"):
            shutil.copyfile(SRC / file, src / file)
        cache = dest / "offline"
        cache.mkdir()
        self.run(
            DOTNET,
            "build",
            src / "BambooLab.csproj",
            "-c",
            "Release",
            f"-p:Reader={READER}",
            "-o",
            dest / "bin",
            "--source",
            cache,
            "-p:UseSharedCompilation=false",
            "-p:NuGetAudit=false",
            "-v:q",
        )
        shutil.copyfile(pilot.LAB / "bin" / CMP, dest / "bin" / CMP)
        grass.pinned(dest, {"bin/" + CMP: pilot.TOOL_PINS["bin/" + CMP]})
        probe = _view(dest, "probe")
        self.lab("pack", dest / "assets", grass.BUILDER, TEMPLATES)
        single = probe / "zz_sward_P.utoc"
        self.run(RETOC, "to-zen", "--version", "UE5_6", dest / "assets", single)
        kit = self.inspect(single, "sward")
        _require(kit.keys() == ADDITIONS | {"-"}, "Wrong probe inventory")
        self.lab("inspect")
        return kit

    def control(self, toll):
        dest = self.dest
        before = self.inspect(toll / "dist" / pilot.TOC, "toll")
        folder = dest / "legacy"
        self.legacy(
            toll / "check" / pilot.PAKS, "Touge/Stages/TougeSkylinePilot/", folder
        )
        path = folder / grass.RELATIVE
        old = dest / "control" / grass.RELATIVE
        old.parent.mkdir(parents=True)
        for f in (path, path.with_suffix(".uexp")):
            _require(
                f.stat().st_nlink == 1 and f.resolve() == f,
                "Unexpected conversion link",
            )
            f.rename(old.with_suffix(f.suffix))
        return before

    def assemble(self, toll, before, kit, expected, *, buildings=None):
        dest = self.dest
        _check_kit()
        source = ROOT / "field.json"
        snapshot = dest / "field.json"
        with snapshot.open("xb") as f:
            f.write(source.read_bytes())
        _require(grass.digest(snapshot) == expected, "Changed field, regenerate review")
        groups = check_field(json.loads(snapshot.read_bytes()))
        folder = dest / "legacy"
        proof = dest / REPORT
        self.lab(
            "write",
            snapshot,
            toll / booth.MANIFEST,
            dest / "control" / grass.RELATIVE,
            proof,
            folder / grass.RELATIVE,
        )
        check_receipt(json.loads(proof.read_bytes()), groups)
        details = {
            "source": str(booth.PAIR / "dist"),
            "control": booth.PAIRED,
            "toll": booth.TOLL,
        }
        if buildings is not None:
            prior, meta, digest = buildings
            _require(
                grass.digest(proof) == prior["proof"],
                "Changed sward component order or IDs",
            )
            details = {
                "source": str(ROOT / "first/dist"),
                "control": prior["files"],
                "toll": meta["files"],
                "buildings_ticket_sha256": digest,
                "buildings_report_sha256": meta["report_sha256"],
            }
            if meta.get("environment") is not None:
                details["environment"] = meta["environment"]
        shutil.copytree(dest / "assets" / BRUSH, folder / BRUSH)
        pack = dest / "pack"
        pack.mkdir()
        self.run(RETOC, "to-zen", "--version", "UE5_6", folder, pack / pilot.TOC)
        temporary = self.inspect(pack / pilot.TOC, "temporary")
        raw = dest / "raw"
        self.run(RETOC, "unpack-raw", pack / pilot.TOC, raw)

        def fetch(key):
            archive = dest / (key + ".bin")
            self.run(RETOC, "get", toll / "dist" / pilot.TOC, key, archive)
            return archive

        _restore(before, temporary, raw, fetch)
        final = dest / "dist"
        final.mkdir()
        self.run(RETOC, "pack-raw", raw, final / pilot.TOC)
        for filename in pilot.STATIC:
            shutil.copyfile(booth.PAIR / "dist" / filename, final / filename)
        grass.pinned(final, pilot.STATIC)
        self.run(RETOC, "verify", final / (grass.REGISTRY + ".utoc"))
        after = self.inspect(final / pilot.TOC, "combined")
        _compare(before, kit, after)
        _require(
            {p.name for p in final.iterdir()} == booth.PAIRED.keys()
            and all(
                p.is_file() and p.resolve() == p and p.stat().st_nlink == 1
                for p in final.iterdir()
            ),
            "Expected only six independent files",
        )
        view = _view(dest, "view")
        for name in booth.PAIRED:
            shutil.copyfile(final / name, view / name)
        digests = {k: grass.digest(final / k) for k in booth.PAIRED}
        grass.pinned(view, digests)
        self.legacy(view, "TougeSkylinePilot/_Generated_/" + grass.CELL, dest / "back")
        self.env["ACR_GAME_DIR"] = str(dest / "view")
        self.lab(
            "verify",
            snapshot,
            toll / booth.MANIFEST,
            dest / "back" / grass.RELATIVE,
            proof,
        )
        _require(
            grass.digest(source) == expected == grass.digest(snapshot),
            "Field changed while building",
        )
        return booth._record(
            dest,
            {
                **details,
                "trial": str(final),
                "files": digests,
                "package_bytes": sum((final / k).stat().st_size for k in digests),
                "retained_from_toll": 239,
                "added": len(ADDITIONS),
                "field_sha256": expected,
                "kit_sha256": KIT_SHA,
                "control_instances": 4852,
                "grass": {k: len(v) for k, v in groups.items()},
                "total_grass": sum(map(len, groups.values())),
                "proof": grass.digest(proof),
                "collision_sha256": booth.COLLISION,
                "game_tested": False,
            },
        )


def check_field(field):
    groups = {k: set() for k in MESH}
    rows = field["instances"]
    _require(field.get("count", len(rows)) == len(rows), "Wrong field size")
    seen = set()
    for row in rows:
        key = row["template"]
        uid = row["id"]
        _require(
            key in groups and isinstance(uid, str) and uid.strip() and uid not in seen,
            "Unknown variant, empty or duplicate grass id",
        )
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
            "Invalid grass transform",
        )
        seen.add(uid)
        groups[key].add(uid)
    _require(all(groups.values()), "Missing grass variant")
    return groups


def check_receipt(receipt, groups):
    entries = receipt["component_list"]
    _require(
        receipt["instances"] == sum(map(len, groups.values()))
        and len(entries) == len(groups)
        and {item["mesh"] for item in entries} == set(MESH.values()),
        "Wrong mesh or instance count",
    )
    for item in entries:
        ids = item["ids"]
        _require(
            item["class"] == "HierarchicalInstancedStaticMeshComponent"
            and item["material"] is None
            and len(item["templates"]) == 1
            and item["templates"][0] in groups,
            "Unexpected component",
        )
        key = item["templates"][0]
        _require(
            item["mesh"] == MESH[key]
            and len(ids) == len(groups[key]) == item["instances"]
            and set(ids) == groups[key],
            "Wrong grass mesh or instance IDs",
        )


def _compare(before, kit, after):
    _require(
        len(before) == 241
        and kit.keys() == ADDITIONS | {"-"}
        and after.keys() == before.keys() | ADDITIONS
        and {k for k in before if before[k] != after[k]} == {"-", pilot.CELL}
        and all(
            before[k][0] == after[k][0] and before[k][2] == after[k][2]
            for k in ("-", pilot.CELL)
        ),
        "Unexpected changes outside cell and header",
    )
    _require(all(after[k] == kit[k] for k in ADDITIONS), "Changed sward asset")


def _restore(before, temporary, folder, fetch):
    """Restore only the five known length fields in the private legacy round-trip."""
    _require(
        temporary.keys() == before.keys() | ADDITIONS, "Unexpected conversion inputs"
    )
    for path, (key, *_) in before.items():
        if path in ("-", pilot.CELL) or before[path] == temporary[path]:
            continue
        _require(
            Path(path).stem in grass.MATERIALS and temporary[path][0] == key,
            "Changed material outside conversion allowlist",
        )
        src = fetch(key)
        target = folder / "chunks" / key
        x, y = src.read_bytes(), target.read_bytes()
        _require(
            x[:20] == y[:20]
            and x[22:] == y[22:]
            and target.resolve() == target
            and target.stat().st_nlink == 1,
            "Unexpected material or shared file",
        )
        shutil.copyfile(src, target)


def build(label, field_sha256, *, buildings=None, ticket_sha=None):
    _require(
        (buildings is None) == (ticket_sha is None),
        "Pair --buildings with --ticket-sha",
    )
    _require(grass.digest(ROOT / "field.json") == field_sha256, "Unknown field")
    original = toll = booth._inputs()
    successor = None
    if buildings is not None:
        prior = _initial_sward(field_sha256)
        toll, meta = buildings_parent(original, buildings, ticket_sha)
        successor = prior, meta, ticket_sha
    trial = Trial(_fresh(label))
    kit = trial.prepare()
    before = trial.control(toll)
    if successor:
        _buildings_changes(
            trial.inspect(original / "dist" / pilot.TOC, "original"),
            before,
            scenery=meta.get("environment") is not None,
        )
        prior_kit = trial.inspect(ROOT / "first/dist" / pilot.TOC, "first")
        _require(all(prior_kit[k] == kit[k] for k in ADDITIONS), "Changed sward assets")
    return trial.assemble(toll, before, kit, field_sha256, buildings=successor)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("field_sha256")
    parser.add_argument(
        "--buildings", type=Path, help="Approved two-gate buildings ticket"
    )
    parser.add_argument("--ticket-sha", help="SHA-256 of the buildings ticket")
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.label,
                args.field_sha256,
                buildings=args.buildings,
                ticket_sha=args.ticket_sha,
            ),
            indent=2,
        )
    )
