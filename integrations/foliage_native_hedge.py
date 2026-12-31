"""Private two-species hedge option. Reuse the isolated sward packer and
the installed material binding. No game asset or installed stage is edited.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct

from integrations import foliage_native as native
from integrations.foliage_native import PARENT, ROOT, booth, detail, grass, pilot, sward
from touge.acr import _require

ASSETS = grass.WORK / "skyline/growth/hedge-kit"
KIT = "359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"
VARIANTS = ("Bamboo", "Coppice")
BRUSH = "acr/Content/TougeBrush/Hedge"
MODELS = {
    f"touge_hedge_{key.lower()}": f"/Game/TougeBrush/Hedge/SM_Hedge_{key}"
    for key in VARIANTS
}
PKGS = {
    f"../../../{BRUSH}/{part}.uasset"
    for part in (
        *(f"SM_Hedge_{key}" for key in VARIANTS),
        "Mat/MI_hedge",
        "Tex/T_hedge_color",
        "Tex/T_hedge_spec",
        "Tex/T_hedge_normal",
    )
}


def check_kit(path=ASSETS):
    pins = detail._digest_json(path / "hashes.json", KIT)
    _require(
        set(pins)
        == {"color.dds", "normal.dds", "spec.dds"}
        | {f"{k}/grass-{i}.json" for k in VARIANTS for i in range(3)},
        "Wrong hedge kit layout",
    )
    grass.pinned(path, pins)


def _lab_source():
    """Bind only the explicit variant list and names in a disposable source copy."""
    code = (sward.SRC / "SwardLab.cs").read_text(encoding="utf8")
    variants = json.dumps(sward.VARIANTS)
    _require(
        code.count(variants) == 1
        and code.count("/Game/TougeBrush/Sward") == 1
        and code.count("SM_Susuki_") == 1,
        "Unexpected sward packer",
    )
    return (
        code.replace(variants, json.dumps(VARIANTS))
        .replace("/Game/TougeBrush/Sward", "/Game/TougeBrush/Hedge")
        .replace("SM_Susuki_", "SM_Hedge_")
        .replace("susuki", "hedge")
    )


def _lab_files():
    files = {
        name: (sward.LAB / name).read_bytes()
        for name in (
            "BambooLab.csproj",
            "StaticPackage.cs",
            "Materials.cs",
            "BrushMeshCook.cs",
        )
    }
    entry = (sward.LAB / "BambooLab.cs").read_text(encoding="utf8")
    _require(entry.count("GrassLab.Run(") == 1, "Unexpected lab entry point")
    files["BambooLab.cs"] = entry.replace("GrassLab.Run(", "SwardLab.Run(").encode()
    files["SwardLab.cs"] = _lab_source().encode()
    files["SwardCheck.cs"] = (sward.SRC / "SwardCheck.cs").read_bytes()
    return files


def _lab_key(files):
    digest = hashlib.sha256(KIT.encode())
    for filename, data in sorted(files.items()):
        digest.update(filename.encode())
        digest.update(data)
    for f in sorted(sward.READER.glob("*.cs")):
        digest.update(f.name.encode())
        digest.update(f.read_bytes())
    return digest.hexdigest()


def _checks(root):
    return {
        f.relative_to(root).as_posix(): grass.digest(f)
        for d in ("bin", "assets", "probe")
        for f in (root / d).rglob("*")
        if f.is_file() and (d != "probe" or f.name.startswith("zz_hedge_P."))
    }


def run_lab(trial, root, view, mode, *args):
    trial.env["ACR_GAME_DIR"] = str(view)
    trial.run(sward.DOTNET, root / "bin/BambooLab.dll", "grass", mode, ASSETS, *args)


def prepare():
    """Build once and hold the probe in a distinct private view."""
    check_kit()
    files = _lab_files()
    key = _lab_key(files)
    parent = ROOT / "kits"
    root = parent / key[:16]
    if (root / "success.json").is_file():
        pins = json.loads((root / "success.json").read_bytes())
        _require(
            pins["source"] == key and pins["files"] == _checks(root),
            "Changed hedge probe or source",
        )
        return root
    trial = native.Trial(native._fresh(parent, key[:16]))
    source = root / "source"
    source.mkdir()
    for name, data in files.items():
        (source / name).write_bytes(data)
    feed = root / "offline"
    feed.mkdir()
    trial.run(
        sward.DOTNET,
        "build",
        source / "BambooLab.csproj",
        "-c",
        "Release",
        f"-p:Reader={sward.READER}",
        "-o",
        root / "bin",
        "--source",
        feed,
        "-p:UseSharedCompilation=false",
        "-p:NuGetAudit=false",
        "-v:q",
    )
    shutil.copyfile(pilot.LAB / "bin" / sward.CMP, root / "bin" / sward.CMP)
    grass.pinned(root, {"bin/" + sward.CMP: pilot.TOOL_PINS["bin/" + sward.CMP]})
    probe = sward._view(root, "probe")
    run_lab(
        trial,
        root,
        root / "probe",
        "pack",
        root / "assets",
        grass.BUILDER,
        sward.TEMPLATES,
    )
    single = probe / "zz_hedge_P.utoc"
    trial.run(sward.RETOC, "to-zen", "--version", "UE5_6", root / "assets", single)
    inventory = trial.inspect(single, "hedge")
    _require(inventory.keys() == PKGS | {"-"}, "Wrong hedge package inventory")
    run_lab(trial, root, root / "probe", "inspect")
    trial.compile()
    native._json(root / "models.json", MODELS)
    trial.invoke(root / "probe", "inspect", root / "models.json", root / "bounds.json")
    bounds = json.loads((root / "bounds.json").read_bytes())
    for name, path in MODELS.items():
        model = bounds[name]
        _require(
            model["path"] == path
            and model["instanced"]
            and [r["triangles"] for r in model["lods"]] == [144, 56, 16]
            and model["screens"][:3] == [1, 0.105, 0.043],
            "Unexpected hedge kit LODs or instancing",
        )
    check_kit()
    _require(_lab_key(_lab_files()) == key, "Changed packer")
    native._json(
        root / "success.json",
        {
            "source": key,
            "files": _checks(root),
            "inventory": inventory,
            "bounds_sha256": grass.digest(root / "bounds.json"),
        },
    )
    return root


# These signatures are from full to-zen conversions of the two qualified
# packages (all 251 and 257 assets respectively). A compact conversion must
# regenerate the exact same load graph before it is allowed into the trial.
PARENT_HEADER = "7b1799481b1eac44ecac544eff6e4f5f05eb146cb546fb16ea5fee74ed47a795"
PACKED_HEADER = "93b55b197a0cf7b656a47e90443e9834f7e22d31996c30b197f749f34fb909fd"


def _metadata(data, index):
    (key,) = index.ranges.keys() - set(index.paths.values())
    i, n = index.ranges[key]
    body = data[i : i + n]
    _require(key[-1] == 6 and body[8:16] == key[:8], "Unexpected container")
    return key, body


def _packages(data):
    """UE 5.6 v5 store entries without shader maps or redirects."""
    (version,) = struct.unpack_from("<I", data, 4)
    (n,) = struct.unpack_from("<I", data, 16)
    _require(version == 5 and 0 < n <= 257, "Wrong package store")
    names = struct.unpack_from(f"<{n}Q", data, 20)
    base = 24 + 8 * n
    (size,) = struct.unpack_from("<I", data, base - 4)
    cursor = base + 16 * n
    imports = {}
    for i, k in enumerate(names):
        p = base + 16 * i
        count, offset, maps, extra = struct.unpack_from("<4I", data, p)
        _require(
            maps == extra == 0
            and offset == (cursor - p if count else 0)
            and count <= 512
            and k not in imports,
            "Unexpected load dependencies",
        )
        imports[k] = struct.unpack_from(f"<{count}Q", data, cursor)
        cursor += 8 * count
    _require(
        cursor == base + size and len(data) == cursor + 48, "Unexpected package trailer"
    )
    return imports


def _extend_header(old, small, cell):
    """Merge the compact seven-package conversion into the exact parent.
    Each store row references its own list by a relative byte offset."""
    _require(
        hashlib.sha256(old).hexdigest() == PARENT_HEADER and old[:16] == small[:16],
        "Unexpected source store",
    )
    packages = _packages(old)
    patch = _packages(small)
    _require(
        len(packages) == 251
        and len(patch) == 7
        and packages.keys() & patch.keys() == {cell}
        and len(patch[cell]) == len(packages[cell]) + 2
        and set(packages[cell]) <= set(patch[cell]),
        "Wrong gameplay imports or package additions",
    )
    packages.update(patch)
    n = len(packages)
    table = bytearray()
    body = bytearray()
    ids = sorted(packages)
    for i, k in enumerate(ids):
        refs = packages[k]
        offset = 16 * (n - i) + len(body) if refs else 0
        table.extend(struct.pack("<4I", len(refs), offset, 0, 0))
        body.extend(struct.pack(f"<{len(refs)}Q", *refs))
    result = bytearray(old[:16])
    result.extend(struct.pack(f"<I{n}QI", n, *ids, len(table) + len(body)))
    result.extend(table)
    result.extend(body)
    result.extend(old[-48:])
    struct.pack_into("<I", result, len(result) - 28, len(result) - 12)
    _require(
        hashlib.sha256(result).hexdigest() == PACKED_HEADER,
        "Different from full conversion",
    )
    return result


def _verify_bindings(a, ha, b, hb):
    old = booth._bindings(a, ha)
    new = booth._bindings(b, hb)
    original = booth._names(a, 60)
    names = booth._names(b, 60)
    packages = booth._names(a, ha[12])
    updated = booth._names(b, hb[12])
    extra = new[len(old) :]
    _require(
        len(extra) == 4
        and new[: len(old)] == old
        and extra[::2] == [2**64 - 1] * 2
        and set(extra[1::2])
        == {
            (MODELS["touge_hedge_bamboo"], 8455916182150170552),
            (MODELS["touge_hedge_coppice"], 6616852091486208842),
        }
        and original == names[: len(original)]
        and len(names) == len(original) + 2
        and set(names[len(original) :])
        == {"AcrMgHISM_SM_Hedge_Bamboo", "AcrMgHISM_SM_Hedge_Coppice"}
        and len(updated) == len(packages) + 2
        and set(updated) == set(packages) | set(MODELS.values()),
        "Changed name, mesh or dependency outside original hedge bindings",
    )


def _retag(tag, indices):
    fields = list(struct.unpack("<II6Q", tag))
    for i in (3, 5):
        ref = fields[i]
        if ref >> 62 == 2:
            package = (ref >> 32) & 0x3FFFFFFF
            _require(package < len(indices), "Unregistered package index")
            fields[i] = (2 << 62) | (indices[package] << 32) | (ref & 0xFFFFFFFF)
    return struct.pack("<II6Q", *fields)


class Hedge:
    models = native.MODELS | MODELS
    check_bindings = staticmethod(_verify_bindings)

    @staticmethod
    def adjust_indices(prior, old, new):
        # Sorted import packages gain two names. Only package indices in
        # class and template object references move. The public export
        # hashes and all existing export payload bytes must remain exact.
        a, ha = old
        b, hb = new
        names = booth._names(a, ha[12])
        after = booth._names(b, hb[12])
        _require(
            a[ha[6] : ha[7]] == b[hb[6] : hb[7] - 16], "Changed public export hashes"
        )
        indices = [after.index(p) for p in names]
        entries = []
        for offset, size, tag in prior:
            entries.append((offset, size, _retag(tag, indices)))
        _require(
            sum(x != y for x, y in zip(entries, prior, strict=True)) == 17,
            "Unexpected package index shifts",
        )
        return entries

    def __init__(self, pin):
        _require(pin == KIT, "Unreviewed hedge kit")
        self.root = prepare()
        self.proof = json.loads((self.root / "success.json").read_bytes())

    def stage(self, trial):
        # A separate view suffices, vanilla foliage plus the two private packs.
        probe = sward._view(trial.dest, "probe")
        for root in (PARENT / "dist", self.root / "probe" / pilot.PAKS):
            for path in root.glob("zz_*"):
                _require(not (probe / path.name).exists(), "Repeated package")
                shutil.copyfile(path, probe / path.name)
        shutil.copytree(self.root / "assets" / BRUSH, trial.dest / "legacy" / BRUSH)
        return trial.dest / "probe"

    def _verify_additions(self, index):
        for name in PKGS:
            key, digest, kind, length = self.proof["inventory"][name]
            _require(
                index.paths[name].hex() == key
                and index.tags[index.paths[name]].hex() + "00" * 12 == digest
                and index.ranges[index.paths[name]][1] == length
                and kind == "ExportBundleData",
                "Hedge mesh, material or texture differs from the mounted kit",
            )

    def extend(self, manifest, raw, a, old, b, new):
        _require(
            new.paths.keys() == PKGS | {pilot.CELL} and not PKGS & old.paths.keys(),
            "Unexpected compact inventory",
        )
        self._verify_additions(new)
        key, before = _metadata(a, old)
        other, compact = _metadata(b, new)
        _require(key == other, "Mismatched package names")
        cell = int.from_bytes(old.paths[pilot.CELL][:8], "little")
        header = _extend_header(before, compact, cell)
        with (raw / "chunks" / key.hex()).open("xb") as f:
            f.write(header)
        for name in sorted(PKGS):
            k = new.paths[name]
            i, n = new.ranges[k]
            with (raw / "chunks" / k.hex()).open("xb") as out:
                detail._copy(out, b, i, i + n)
            manifest["chunk_paths"][k.hex()] = name
        native._json(raw / "manifest.json", manifest)
        return {key}

    def verify_inventory(self, old, b, new):
        key, header = _metadata(b, new)
        _require(
            len(old.ranges) == 253
            and len(new.ranges) == 259
            and new.paths.keys() == old.paths.keys() | PKGS
            and old.paths.items() <= new.paths.items()
            and key in old.ranges
            and hashlib.sha256(header).hexdigest() == PACKED_HEADER,
            "Unexpected hedge stage packages",
        )
        self._verify_additions(new)
        return {key}

    def verify_mount(self, trial):
        run_lab(trial, self.root, trial.dest / "view", "inspect")
        check_kit()

    def receipt(self):
        return {
            "hedge_kit_sha256": KIT,
            "hedge_bounds_sha256": self.proof["bounds_sha256"],
            "hedge_packages": sorted(PKGS),
            "container_header_sha256": PACKED_HEADER,
        }
