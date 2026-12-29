"""Offline checks for a combined Skyline sward package.

Run python -m integrations.sward_readback LABEL FIELD_SHA256 from the checkout.
For a visual-only successor add --successor. This also runs for the buildings
trial by default and checks byte equality with the registered sward control.
The private PlantAudit reader resolves the mounted HISM data. IDs are joined
from the writer's ordered receipt and verified against source poses. The game
does not store these IDs. Only the isolated review directory receives output.
"""

import argparse
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from integrations import grass_native as base
from integrations import nagao_native as pilot
from integrations import toll_grass as toll
from touge.acr import _require

ROOT = base.WORK / "skyline/sward-toll"
OUTPUT = base.WORK / "skyline/sward-readback"
REFERENCE = base.WORK / "skyline/grass-lead/baseline.json"
STUDIES = base.WORK / "reviews/brush/sward/v1"
PARENT = toll.ROOT / "first/dist"
FIRST = ROOT / "first"
FIRST_PINS = {
    **pilot.STATIC,
    pilot.DATA: "5dfa2d9a02274c02043ff6c5c0f60e02f42fadeb83eccfbf710443f38ca4678e",
    pilot.TOC: "a51dba0fc71823809be9f4d3a25a9ed6c4836efc36067a4deb3fd2c38eb64cf4",
}
FIRST_FIELD = "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"
FIRST_RECEIPT = "b4b30cf6e25b80da5016e7593b7fe8eb03a397629860bc53cef2878075553757"
FIRST_MOUNTED = "7202bf2fe9e7179261a2a8565fa3bac30bce693e887797db2c505d27d3aa8a2d"
VARIANTS = ("Cut", "Cover", "Crest", "Early", "Field", "Fringe", "High", "Silver")
MESH = "/Game/TougeBrush/Sward/SM_Susuki_"
HISM = "HierarchicalInstancedStaticMeshComponent"
TOOL_PINS = {
    "acr-ref.dll": "331644887a6b891a2bcdaa7e60d45a941c0e3aecfbbfb459625df535633ddc1e",
    "CUE4Parse.dll": "7eac7e70eac22d91f2597f7823127c7d413f903a404527f6c18bcd930dd2755c",
    "oodle-data-shared.dll": "cba19529d0a3b5ec9c630e95652af01e123ae29a34a8a5f7507f5bcf23d9e82b",
}
SOURCE_PINS = {
    "Nagao": "cebda106bdd80452d27a1e95b0ff6e3d972735d89a43d94cbfc2de0b65cce140",
    "Minami": "02cd8d94ce39f43225ed61ea4896689decc470cf6791f03adacf168697874d2c",
}
LIMITS = (1.0, 0.0005, 0.002)


def _load(path, digest):
    data = path.read_bytes()
    _require(hashlib.sha256(data).hexdigest() == digest, f"Changed {path.name}")
    return json.loads(data)


def _index(rows, key):
    result = {r[key]: r for r in rows}
    _require(len(result) == len(rows) > 0, f"Empty or duplicate {key}")
    return result


def _source(field):
    records = _index(field["instances"], "id")
    originals = set()
    for site, pin in SOURCE_PINS.items():
        doc = _load(STUDIES / site / "studio/Study/native.json", pin)
        for group in doc["groups"].values():
            for item in group:
                uid = item["id"]
                _require(
                    uid not in originals and records.get(uid) == item,
                    f"Changed {site} root {uid}",
                )
                originals.add(uid)
    approach = _load(
        base.WORK / "skyline/nagao-slopes/approach.json",
        "001cc76835243789c034eabbca00f899f73f1b78497864c0619b4b39c3638a74",
    )
    extensions = _index(approach["instances"], "id")
    _require(
        len(originals) == 15978
        and len(extensions) == 5804
        and records.keys() - originals == extensions.keys(),
        "Missing or unexpected approach roots",
    )
    for key, original in extensions.items():
        _require(
            records[key] == dict(original, template=records[key]["template"]),
            "Changed approach transform " + key,
        )
    return records


def _placement():
    control = _load(
        base.JOB / "paths.json",
        "0aa02b967280d026cba452c8f44a959f884f6ac1025780f3cf627dc4da45832f",
    )
    report = _load(
        Path(control["report"]),
        "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9",
    )
    return report["placement"]


def _pose(transform, placement):
    """Stage IR east, absolute height, south metres to UE east, south, up cm."""
    x, y, z = transform["position"]
    i, j, k, w = transform["rotation"]
    sx, sy, sz = transform["scale"]
    _require(
        transform["matrix"] is None
        and min(sx, sy, sz) > 0
        and all(math.isfinite(n) for n in (x, y, z, i, j, k, w, sx, sy, sz))
        and abs(math.hypot(i, j, k, w) - 1) < 1e-6,
        "Invalid source transform",
    )
    angle = math.radians(placement["theta_deg"])
    a, b = math.cos(angle / 2), math.sin(angle / 2)
    c, s = math.cos(angle), math.sin(angle)
    u, v = x - placement["cx"], z - placement["cz"]
    p = (
        100 * (c * u + s * v + placement["tx"]),
        100 * (-s * u + c * v + placement["tz"]),
        100 * (y + placement["dy"]),
    )
    # Reflect vertical and south, then rotate by -theta around the new Z axis.
    q = (-a * i - b * k, -a * k + b * i, -a * j - b * w, a * w - b * j)
    return p, q, (sx, sz, sy)


def _errors(matrix, target, roots):
    def read(name, axes):
        values = tuple(matrix[name][key] for key in axes)
        _require(all(math.isfinite(v) for v in values), "Nonfinite mounted transform")
        return values

    p, q, s = target
    xyz = read("Translation", "XYZ")
    rotation = read("Rotation", "XYZW")
    scale = read("Scale3D", "XYZ")
    norm = math.hypot(*rotation)
    _require(xyz not in roots and min(scale) > 0, "Repeated root or invalid scale")
    roots.add(xyz)
    _require(
        matrix["IsRotationNormalized"] is True
        and matrix["Rotation"]["IsNormalized"] is True
        and abs(norm - 1) < 0.002,
        "Invalid mounted rotation",
    )
    dot = abs(math.sumprod(rotation, q)) / (norm * math.hypot(*q))
    return (
        10 * math.dist(xyz, p),
        max(abs(a - b) for a, b in zip(scale, s)),
        2 * math.acos(min(1, dot)),
    )


def compare(baseline, records, placement, receipt, decoded):
    original = _index(baseline, "name")
    live = _index(decoded, "name")
    entries = _index(receipt["component_list"], "export")
    _require(
        all(live.get(k) == v for k, v in original.items()), "Changed original placement"
    )
    _require(
        live.keys() == original.keys() | entries.keys()
        and original.keys().isdisjoint(entries)
        and len(entries) == receipt["components"] == len(VARIANTS)
        and all(c["disabled"] is True for c in live.values()),
        "Unexpected component or collision",
    )
    _require(
        receipt["instances"] == len(records)
        and receipt["bytes"] == sum(r["bytes"] for r in entries.values()),
        "Incorrect totals",
    )
    seen = set()
    roots = set()
    stats = {}
    worst = [0.0] * 3
    for variant in VARIANTS:
        mesh = MESH + variant
        name = "AcrMgHISM_SM_Susuki_" + variant
        template = "touge_susuki_" + variant.lower()
        _require(name in entries, "Missing grass variant " + variant)
        item = entries[name]
        grass = live[name]
        ids = item["ids"]
        _require(
            item["mesh"] == mesh
            and item["templates"] == [template]
            and item["material"] is None
            and item["class"] == HISM
            and grass["mesh"] == mesh + ".SM_Susuki_" + variant
            and grass["size"] == item["bytes"] > 0
            and grass["nodes"] > 0
            and len(grass["matrices"])
            == grass["count"]
            == len(ids)
            == item["instances"]
            > 0,
            "Wrong mounted grass component " + variant,
        )
        for uid, matrix in zip(ids, grass["matrices"], strict=True):
            _require(
                uid not in seen
                and uid in records
                and records[uid]["template"] == template,
                "Mismatched instance " + uid,
            )
            seen.add(uid)
            delta = _errors(matrix, _pose(records[uid]["transform"], placement), roots)
            _require(
                all(x < y for x, y in zip(delta, LIMITS)),
                f"Pose differs for {uid} by {delta}",
            )
            worst = list(map(max, zip(worst, delta)))
        stats[variant] = {"instances": len(ids), "nodes": grass["nodes"]}
    _require(seen == records.keys(), "Missing source IDs")
    return {
        "original_components": len(original),
        "original_instances": sum(r["count"] for r in baseline),
        "grass_instances": len(roots),
        "groups": stats,
        "maximum_errors": dict(zip(("translation_mm", "scale", "rotation_rad"), worst)),
    }


def _bodies(paks, count):
    """Resolve imported references so a changed index cannot mask a changed binding."""
    with toll._read(paks) as (data, index):
        pos = index.ranges[index.paths[pilot.CELL]][0]
        start, end, entries, _, names = toll._cell(data, index, count)
        header = data[pos:start]
        h = struct.unpack_from("<15I", header)
        packages = toll._names(header, h[12])

        def resolve(ref):
            if ref >> 62 != 2:
                return ref
            offset = h[6] + (ref & 0xFFFFFFFF) * 8
            _require(offset + 8 <= h[7], "Body reference outside table")
            return packages[(ref >> 32) & 0x3FFFFFFF], struct.unpack_from(
                "<Q", header, offset
            )[0]

        bodies = {}
        for index, (offset, size, meta) in enumerate(entries):
            name, number, *refs, tail = struct.unpack("<IIQQQQQQ", meta)
            if names[name & 0x3FFFFFFF] != "BodySetup":
                continue
            a = start + offset
            _require(start <= a < a + size <= end, "Truncated collision payload")
            digest = hashlib.sha256(memoryview(data)[a : a + size]).hexdigest()
            bodies[index] = (
                number,
                tuple(map(resolve, refs[:4])),
                refs[4],
                tail,
                digest,
            )
        return bodies


def collision(mount):
    base.pinned(
        PARENT,
        {
            pilot.DATA: "f36ce6c26ca411af9a4854c20411de900547e08190ae581f971cb9fd863c7c6f",
            pilot.TOC: "7f47a6da33a0e2ef1f9703672ad950616c114b546dbdc7f77179f94c1fc45786",
        },
    )
    original = _bodies(PARENT, 1867)
    _require(
        len(original) == 856 and _bodies(mount, 1866 + len(VARIANTS)) == original,
        "Changed collision bodies",
    )
    return len(original)


def _components(data, start, end, entries, names):
    """Read payloads relative to each cell's own export offsets.

    A larger station section shifts later exports. Keep the component index,
    size, metadata, cluster tree and full instance bytes in the comparison.
    """
    result = {}
    for i, (offset, size, meta) in enumerate(entries):
        name_id = struct.unpack_from("<I", meta)[0] & 0x3FFFFFFF
        name = names[name_id]
        if not name.startswith("AcrMgHISM_"):
            continue
        a = start + offset
        _require(
            name not in result and start <= a < a + size <= end,
            "Duplicate or truncated HISM export",
        )
        result[name] = (i, meta, bytes(data[a : a + size]))
    return result


def _packed_components(folder):
    with toll._read(folder) as (data, index):
        start, end, entries, _, names = toll._cell(data, index, 1866 + len(VARIANTS))
        return _components(data, start, end, entries, names)


def _identical_components(old, new):
    _require(old.keys() == new.keys() and len(old) == 25, "Changed HISM inventory")
    for name, (index, meta, payload) in old.items():
        other_index, other_meta, revised = new[name]
        _require(
            index == other_index and meta == other_meta,
            "Changed HISM export metadata " + name,
        )
        if payload != revised:
            changes = [i for i, (a, b) in enumerate(zip(payload, revised)) if a != b]
            count = len(changes) + abs(len(payload) - len(revised))
            _require(False, f"Changed {count} bytes in {name} at {changes[:8]}")
    return sum(len(values[2]) for values in new.values())


def _successor(mount, mounted_sha256, field_sha256, receipt):
    """Compare the mounted result and serialized data with the first trial."""
    base.pinned(FIRST / "dist", FIRST_PINS)
    _require(field_sha256 == FIRST_FIELD, "Changed sward source")
    old = _load(FIRST / "hism.json", FIRST_RECEIPT)
    _require(
        _index(old["component_list"], "export")
        == _index(receipt["component_list"], "export"),
        "Changed sward receipt or instance order",
    )
    parent = FIRST / "dist"
    total = _identical_components(_packed_components(parent), _packed_components(mount))
    _require(mounted_sha256 == FIRST_MOUNTED, "Changed mounted HISM decode")
    count = 1866 + len(VARIANTS)
    bodies = _bodies(parent, count)
    _require(
        len(bodies) == 856 and _bodies(mount, count) == bodies,
        "Changed sward collision bodies",
    )
    return {
        "control": "first",
        "identical_components": 25,
        "identical_payload_bytes": total,
        "identical_collision_bodies": len(bodies),
    }


def _reader(view, out):
    folder = base.WORK / "skyline"
    matches = [
        p
        for p in folder.glob(
            "minami-b43-*/reader/tools/acr-ref/bin/Release/net10.0/win-x64"
        )
        if (p / "acr-ref.dll").is_file()
        and base.digest(p / "acr-ref.dll") == TOOL_PINS["acr-ref.dll"]
    ]
    _require(len(matches) == 1, "Expected one private PlantAudit reader")
    reader = matches[0]
    base.pinned(reader, TOOL_PINS)
    dotnet = base.TOOLS / "dotnet/dotnet.exe"
    mapping = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
    _require(
        base.digest(dotnet)
        == "64a0b49be5cce1c90c1d980fc195eb851be503fc6c66a314df5ccfd06308b0cd"
        and base.digest(mapping)
        == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5",
        "Changed reader environment",
    )
    env = {
        **os.environ,
        "ACR_GAME_DIR": str(view),
        "ACR_USMAP": str(mapping),
        "DOTNET_ROOT": str(dotnet.parent),
        "DOTNET_GCHeapHardLimit": "A0000000",
        "DOTNET_GCServer": "0",
        "DOTNET_PROCESSOR_COUNT": "2",
        "DOTNET_GCConserveMemory": "7",
        "DOTNET_CLI_HOME": str(out.parent),
    }
    subprocess.run(
        [
            dotnet,
            reader / "acr-ref.dll",
            "--game",
            view,
            "--usmap",
            mapping,
            "--cell",
            base.RELATIVE,
            "--out",
            out,
        ],
        env=env,
        cwd=out.parent,
        check=True,
        timeout=180,
        stdout=subprocess.PIPE,
    )


def _isolate(label):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected offline trial name"
    )
    trial = ROOT / label
    for p in (trial / "dist", trial / "view" / pilot.PAKS, OUTPUT):
        _require(
            p.resolve() == p and p.is_relative_to(base.WORK), "Outside private review"
        )
    return trial


def run(label, field_sha256, *, successor=False):
    trial = _isolate(label)
    view = trial / "view"
    paks = view / pilot.PAKS
    dist = trial / "dist"
    records = _source(_load(ROOT / "field.json", field_sha256))
    receipt = trial / "hism.json"
    proof = base.digest(receipt)
    initial = _load(
        REFERENCE, "5b104519ae2c43aeddfbf8695ddf9f3b18828f45e12acd521b3e5812bd403ef7"
    )
    _require(
        {f.name for f in dist.iterdir()} == base.BASE.keys(), "Unexpected distribution"
    )
    digests = {name: base.digest(dist / name) for name in base.BASE}
    base.pinned(paks, digests)
    base.pinned(dist, pilot.STATIC)
    OUTPUT.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=label + "-", dir=OUTPUT))
    mounted = folder / "mounted.json"
    _reader(view, mounted)
    mounted_sha256 = base.digest(mounted)
    manifest = _load(receipt, proof)
    result = compare(
        initial,
        records,
        _placement(),
        manifest,
        _load(mounted, mounted_sha256),
    )
    result["collision_bodies"] = collision(paks)
    if successor or label == "buildings":
        result["successor"] = _successor(paks, mounted_sha256, field_sha256, manifest)
    base.pinned(paks, digests)
    base.pinned(dist, digests)
    base.pinned(ROOT, {"field.json": field_sha256})
    result.update(
        field_sha256=field_sha256,
        receipt_sha256=proof,
        mounted_sha256=mounted_sha256,
        files=digests,
        game_tested=False,
    )
    target = folder / "summary.json"
    target.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("field_sha256")
    parser.add_argument("--successor", action="store_true")
    args = parser.parse_args()
    print(run(args.label, args.field_sha256, successor=args.successor))
