"""Verify the final Skyline package against the two-station parent, offline.

Check the original gameplay cell byte for byte, except its actor's component
list, which must grow by exactly eight HISM references. Check the new imports
and component IDs independently of the mounted mesh and placement readers.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

from integrations import grove_chunks as chunks
from integrations import nagao_native as pilot
from integrations import toll_grass as toll
from scripts.pilot_files import STAGES, _digest, _directory
from touge.acr import _require

ROOT = toll.grass.WORK / "skyline/sward-toll"
FORMS = ("Cut", "Fringe", "Early", "Field", "Silver", "High", "Crest", "Cover")
BASE = "/Game/TougeBrush/Sward/"
ASSETS = {f"touge_susuki_{s.lower()}": BASE + "SM_Susuki_" + s for s in FORMS}
PACKAGES = {
    "../../../acr/Content/TougeBrush/Sward/" + x + ".uasset"
    for x in (
        *("SM_Susuki_" + s for s in FORMS),
        "Mat/MI_susuki",
        "Tex/T_susuki_color",
        "Tex/T_susuki_normal",
        "Tex/T_susuki_spec",
    )
}
OWNER = 1753
PARENT = 1866
GATES = {
    "mesh_bytes": 334763400,
    "mesh_sha256": toll.TOLL_MESH,
    "station_offset": 306271198,
    "station_bytes": 4567437,
    "station_sha256": toll.STATION_HASH,
    "station_triangles": 20628,
}
FIELD_SHA256 = "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"


def _packages(data, index, body):
    start, _ = index.ranges[index.paths[pilot.CELL]]
    header = data[start:body]
    h = struct.unpack_from("<15I", header)
    return toll._names(header, h[12]), header[h[6] : h[7]]


def _remap(meta, positions):
    """Reindex only package imports. Keep the public export hash index intact."""
    out = bytearray(meta)
    for offset in (8, 16, 24, 32):
        (ref,) = struct.unpack_from("<Q", meta, offset)
        if ref >> 62 == 2:
            package = (ref >> 32) & 0x3FFFFFFF
            _require(package < len(positions), "Invalid package reference")
            struct.pack_into("<I", out, offset + 4, 0x80000000 | positions[package])
    return bytes(out)


def _owner(original, revised, number):
    """Preserve both the prefix and unaltered tail of the owner object."""
    old = struct.pack("<18i", 17, *range(1794, 1811))
    new = struct.pack(
        f"<{18 + number}i",
        17 + number,
        *range(1794, 1811),
        *range(PARENT + 1, PARENT + 1 + number),
    )
    _require(
        len(original) == 181
        and original[45 : 45 + len(old)] == old
        and revised == original[:45] + new + original[45 + len(old) :],
        "Unexpected HISM owner edit",
    )


def _rows(field, receipt):
    source = field["instances"]
    expected = {x["id"]: x["template"] for x in source}
    _require(
        len(expected) == len(source) == receipt["instances"]
        and set(expected.values()) == ASSETS.keys(),
        "Incomplete or duplicate source field",
    )
    rows = receipt["component_list"]
    _require(
        len(rows) == len(ASSETS) == receipt["components"], "Expected eight plant meshes"
    )
    observed = {}
    by_name = {}
    for row in rows:
        ids = row["ids"]
        _require(
            row["class"] == "HierarchicalInstancedStaticMeshComponent"
            and row["material"] is None
            and len(row["templates"]) == 1
            and ASSETS.get(row["templates"][0]) == row["mesh"]
            and row["mesh"] in ASSETS.values()
            and row["export"] not in by_name
            and len(ids) == row["instances"] > 0
            and not set(ids).intersection(observed)
            and len(set(ids)) == len(ids),
            "Incorrect component rows",
        )
        by_name[row["export"]] = row
        observed.update(dict.fromkeys(ids, row["templates"][0]))
    _require(
        observed == expected and {x["mesh"] for x in rows} == set(ASSETS.values()),
        "Changed root IDs or plant assignment",
    )
    return by_name


def _unchanged(original, index, data, final):
    _require(
        len(index.paths) == 240 and set(final.paths) == set(index.paths) | PACKAGES,
        "Missing station asset or unexpected greenery",
    )
    for path, key in index.paths.items():
        _require(final.paths[path] == key, "Changed package identity")
        if path == pilot.CELL:
            continue
        i, n = index.ranges[key]
        j, m = final.ranges[key]
        _require(
            n == m and final.tags[key] == index.tags[key], "Changed inherited asset"
        )
        chunks._identical(original, data, i, j, n)


def _cell(original, index, data, final, rows, geometry=GATES):
    start, _, old, imports, names = toll._cell(original, index, PARENT)
    base, end, new, bindings, table = toll._cell(data, final, PARENT + len(rows))
    parent, keys = _packages(original, index, start)
    combined, combined_keys = _packages(data, final, base)
    _require(
        len(parent) == 64
        and len(combined) == 72
        and set(combined) == set(parent) | set(ASSETS.values())
        and len(combined_keys) == len(keys) + 64
        and combined_keys.startswith(keys),
        "Unexpected imported package or changed export hashes",
    )
    positions = [combined.index(p) for p in parent]
    _require(
        table[: len(names)] == names
        and bindings[: len(imports)] == imports
        and bindings[195]
        == (
            "/Game/Touge/Stages/TougeSkylinePilot/Mat/MI_strip_touge_toll_stations",
            0xF7A2D0D91EFAA194,
        ),
        "Changed import table or station material",
    )
    step = 4 * len(rows)
    for i, (pos, size, meta) in enumerate(old):
        _require(
            new[i]
            == (
                pos + step * (i > OWNER),
                size + step * (i == OWNER),
                _remap(meta, positions),
            ),
            "Modified parent export",
        )
    p, n, _ = old[OWNER]
    chunks._identical(original, data, start, base, p)
    _owner(
        original[start + p : start + p + n],
        data[base + p : base + p + n + step],
        len(rows),
    )
    off, last, _ = old[-1]
    chunks._identical(
        original, data, start + p + n, base + p + n + step, off + last - p - n
    )
    mesh, length, _ = new[882]
    _require(
        (mesh, length) == (41155811, geometry["mesh_bytes"])
        and hashlib.sha256(
            memoryview(data)[base + mesh : base + mesh + length]
        ).hexdigest()
        == geometry["mesh_sha256"],
        "Road or booth mesh differs",
    )
    booth = base + mesh + geometry["station_offset"]
    _require(
        hashlib.sha256(data[booth : booth + geometry["station_bytes"]]).hexdigest()
        == geometry["station_sha256"],
        "Station strip changed",
    )
    next_offset = off + last + step
    pieces = {}
    for pos, size, meta in new[PARENT:]:
        text, number = struct.unpack_from("<II", meta)
        name = table[text]
        _require(
            pos == next_offset
            and number == 0
            and meta[8:] == old[1793][2][8:]
            and name in rows
            and name not in pieces
            and size == rows[name]["bytes"],
            "Changed HISM metadata",
        )
        next_offset += size
        row = rows[name]
        body = data[base + pos : base + pos + size]
        matrices, nodes = pilot._matrices(body, row["ids"])
        marker = body.index(struct.pack("<ii", 128, len(matrices)))
        ref = -struct.unpack_from("<i", body, marker - 37)[0] - 1
        _require(
            len(imports) <= ref < len(bindings)
            and isinstance(bindings[ref], tuple)
            and bindings[ref][0] == row["mesh"],
            "HISM mesh binding mismatch",
        )
        pieces[name] = {"mesh": row["mesh"], "plants": len(matrices), "clusters": nodes}
    _require(
        base + next_offset + 4 == end and pieces.keys() == rows.keys(),
        "Unexpected HISM trailer",
    )
    return pieces


def _parent(ticket, digest):
    original = toll._inputs()
    if ticket is None and digest is None:
        return original / "dist", GATES
    from integrations import sward_native

    _require(
        ticket is not None and digest is not None,
        "Require both building ticket and digest",
    )
    parent, record = sward_native.buildings_parent(original, ticket, digest)
    geometry = record["mesh"]
    _require(
        geometry["station_triangles"] == 23260
        and geometry["mesh_bytes"] > GATES["mesh_bytes"]
        and geometry["station_bytes"] > GATES["station_bytes"]
        and geometry["station_offset"] + geometry["station_bytes"]
        < geometry["mesh_bytes"]
        and record["unchanged_chunks"] == 236,
        "Unexpected building evidence",
    )
    return parent / "dist", geometry


def verify(dest, field, ticket=None, digest=None):
    dest = dest.resolve()
    _require(
        _digest(field) == _digest(dest / "field.json") == FIELD_SHA256,
        "Unapproved field",
    )
    before, geometry = _parent(ticket, digest)
    final = dest / "dist"
    _directory(final)
    _require(
        {p.name for p in final.iterdir()} == set(STAGES["skyline"]),
        "Expected six standalone files",
    )
    hashes = {n: _digest(final / n) for n in STAGES["skyline"]}
    _require(
        all(hashes[n] == v for n, v in pilot.STATIC.items()),
        "Registry or stage pak changed",
    )
    toll.grass.pinned(dest / "view" / pilot.PAKS, hashes)
    rows = _rows(
        json.loads(field.read_bytes()), json.loads((dest / "hism.json").read_bytes())
    )
    with toll._read(before) as src, toll._read(final) as out:
        _unchanged(*src, *out)
        plants = _cell(*src, *out, rows, geometry)
    return {
        "files": hashes,
        "package_bytes": sum((final / n).stat().st_size for n in hashes),
        "field_sha256": _digest(field),
        "proof": _digest(dest / "hism.json"),
        "toll_mesh_sha256": geometry["mesh_sha256"],
        "station_sha256": geometry["station_sha256"],
        "station_triangles": geometry["station_triangles"],
        **({"buildings_ticket_sha256": digest} if ticket is not None else {}),
        "collision_sha256": toll.COLLISION,
        "original_components": 17,
        "original_instances": 4852,
        "unchanged_chunks": 239,
        "total_grass": sum(p["plants"] for p in plants.values()),
        "clusters": sum(p["clusters"] for p in plants.values()),
        "groups": plants,
        "game_tested": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--field", type=Path, default=ROOT / "field.json")
    parser.add_argument("--buildings", type=Path)
    parser.add_argument("--ticket-sha")
    args = parser.parse_args()
    proof = verify(args.folder, args.field, args.buildings, args.ticket_sha)
    with (args.folder / "packed-proof.json").open("x", encoding="utf8") as out:
        json.dump(proof, out, indent=2)
        out.write("\n")
    print(
        proof["total_grass"], "plants verified in", proof["clusters"], "cluster nodes"
    )
