"""Register local variations against the exact Skyline preview inputs.

Only content-addressed assets and an optional sidecar are written. This module
neither edits V9 rows nor applies a change to the native stage.
"""

import argparse
import hashlib
import json
import math
import struct
import zlib

import numpy as np

from scripts import growth_view as gv
from scripts.sky_lab import CONTROL, EDGE_HOLDS, EDGE_KIT, LAB, manifest, validate_holds
from touge.acr import _require

HAKONE = "a61268af4f9309cf339c324ea1a798b14b9d480aa9703081dc1faefb2d2ad73e"
SECTORS = "98689e44913e6617623582d92eb5ec237f0dd14020e844a06d8317b8a1911080"
SECTOR_A = "d0fe5d47b449035b7879bfb076cb20cceebb35b790d01265fe51892af8c9bf5c.bin"
PLINTH = "1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e"
WALL_CELLS = {"-1_-10", "0_-10"}
TOE = "fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61"
RELIEF_EDGE = "f07e00ced94dd49b2b1e7c1e0fb35a84221e5754c7b44170297c64e47b8c659a"
RELIEF = "49b17a5f2b8dd6441432248c0dde3972b54d68be5d5825982c275651b0d7fc58"
LITTER = "9960a571ac44d161227b2b8faea39db72e383e0a28883a72a3360bb760bdc26c"
RUBBLE = "7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e"
STONE = "f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5"
CREST = "a12df4a4fe8ef7e8841589dbdc38ec8749bbeb6864bd04f574c1e46abcb8e658"
CREST_REPORT = "fe609b97ebeda42c2c4a7266e7397834edd514aa9aad4123ab7f8ab77f52df17"


HOLLOW = "9b0bbf5ab8e837f090a370f4bef38f12fc6c821da0c66dd6aff91289d225e872"
HOLLOW_LEDGER = "b1fbc3f1c77e7dfe51cf84b52688ae000e33a6d08ce0dbec5992478b93ec733b"
HOLLOW_AUDIT = "32e9edcbf172890a34954d8d1ad71dc364e8a78b2cec695e186ecba06b245cbc"


def hollow_cells(rows, ledger):
    """Keep the historic approach warning attached to every exceptional row."""
    _require(len(rows) == len(ledger) == 33, "Incomplete Nagao trial")
    seen = set()
    groups = {}
    for row, proof in zip(rows, ledger, strict=True):
        uid = row[0]
        _require(
            uid.startswith("hollow-")
            and uid not in seen
            and proof["id"] == uid
            and proof["status"] == "separate preview only"
            and proof["ordinary_guard"] is False
            and min(proof["approach_sweep_margin_m"]) > 0
            and len(proof["approach_sweep_margin_m"]) == 2
            and 0 < proof["bound_top_m"] <= 0.14
            and row[1] == "touge_mat_skirt"
            and row[14:] == ["grass", "mow"],
            "Unregistered start exception",
        )
        seen.add(uid)
        raw = gv.encode_patch(row)
        cell = tuple(math.floor(v / 128) for v in struct.unpack_from("<ff", raw))
        groups.setdefault(cell, []).append(raw)
    return groups


def hollow(meta):
    home = LAB / "hollow/trial"
    audit = json.loads(gv.checked(home / "receipt.json", HOLLOW_AUDIT))
    _require(
        audit["batch_sha256"] == HOLLOW
        and audit["ledger_sha256"] == HOLLOW_LEDGER
        and audit["default"] is False
        and audit["preview_only"] is True
        and audit["height_max_m"] <= 0.14
        and audit["count"] == 33,
        "Missing start exception audit",
    )
    rows = list(map(json.loads, gv.checked(home / "plants.jsonl", HOLLOW).splitlines()))
    ledger = list(
        map(
            json.loads,
            gv.checked(home / "exceptions.jsonl", HOLLOW_LEDGER).splitlines(),
        )
    )
    groups = hollow_cells(rows, ledger)
    cells = []
    for xy, items in sorted(groups.items()):
        rec = gv.publish(b"".join(items), compress=True)
        cells.append(dict(rec, xy=xy, n=len(items), trees=False, reach=105))
    return manifest(
        "hollow",
        {
            "parent": CONTROL,
            "frame": meta["frame"],
            "audit": HOLLOW_AUDIT,
            "ledger": HOLLOW_LEDGER,
            "warning": audit["warning"],
            "preview_only": True,
            "default": False,
            "cells": cells,
        },
    )


def crest_cells(rows):
    """Partition the rounded positions the same way as the client."""
    ids = set()
    groups = {}
    expected = {"04": 1, "11": 46, "12": 6, "14": 1}
    for row in rows:
        uid, key = row[:2]
        _require(
            uid.startswith("crest-")
            and uid not in ids
            and row[14:] == ["tree", "fuji-crest"]
            and key == "acrmg_decor_silverbirch" + key[-2:]
            and key[-2:] in expected,
            "Invalid crest tree",
        )
        expected[key[-2:]] -= 1
        ids.add(uid)
        raw = gv.encode_patch(row)
        cell = tuple(math.floor(v / 128) for v in struct.unpack_from("<ff", raw))
        groups.setdefault(cell, []).append(raw)
    _require(not any(expected.values()), "Missing or extra crest trees")
    return groups


def crest(meta):
    home = LAB / "foliage/survey"
    audit = json.loads(gv.checked(home / "crest.json", CREST_REPORT))
    _require(audit["sha256"] == CREST, "Crest audit mismatch")
    rows = gv.checked(home / "crest.jsonl", CREST).splitlines()
    groups = crest_cells(map(json.loads, rows))
    cells = []
    for xy, items in sorted(groups.items()):
        rec = gv.publish(b"".join(items), compress=True)
        cells.append(dict(rec, xy=xy, n=len(items), trees=True, reach=1020))
    return manifest(
        "crest",
        {
            "parent": CONTROL,
            "frame": meta["frame"],
            "audit": CREST_REPORT,
            "cells": cells,
            "fade": [880, 1020],
        },
    )


def hakone(meta):
    sectors = json.loads(gv.checked(gv.SITE / "lab-sectors.json", SECTORS))
    row = sectors["sections"][0]
    _require(
        sectors["parent"] == CONTROL
        and row["name"] == "a"
        and row["data"]["file"] == SECTOR_A
        and row["total"] == 721,
        "Unknown Hakone planting",
    )
    raw = unpacked(gv.SITE, row["data"])
    models = np.frombuffer(raw, dtype=np.uint8).reshape(721, 36)[:, 30]
    _require(
        dict(zip(*np.unique(models, return_counts=True), strict=True))
        == {24: 335, 25: 176, 26: 210},
        "Unexpected Hakone models",
    )
    kit = gv.read_kit(LAB / "bamboo/sector-a/kit", HAKONE, ("Bamboo", "Coppice"))
    _require(kit["maps"] == meta["hedges"]["maps"], "Unexpected material change")
    return manifest(
        "hakone",
        {"kit": HAKONE, "lod": kit["lod"], "packet": SECTOR_A, "sectors": SECTORS},
    )


def unpacked(src, rec):
    name = rec["file"]
    _require(
        name.endswith(".bin")
        and len(name) == 68
        and all(c in "0123456789abcdef" for c in name[:64]),
        "Invalid packet address",
    )
    buf = gv.checked(src / name, name[:64])
    raw = zlib.decompress(buf) if rec["compressed"] else buf
    _require(
        len(raw) == rec["size"] and len(buf) == rec["bytes"], "Changed trial length"
    )
    return raw


def verify_plinth(base, next_cell, old, new):
    _require(
        base["id"] in WALL_CELLS
        and base["id"] == next_cell["id"]
        and base["box"] == next_cell["box"],
        "Changed cell bounds",
    )
    offset = 0
    touched = set()
    for orig, trial in zip(base["parts"], next_cell["parts"], strict=True):
        slot, n, count = orig[:3]
        _require(trial[:3] == orig[:3] and n > 0 and count > 0, "Changed topology")
        end = offset + 28 * n
        stop = end + 4 * count
        _require(old[end:stop] == new[end:stop], "Changed triangle indices")
        if old[offset:end] != new[offset:end]:
            _require(slot in (30, 32, 33), "Unexpected surface change")
            touched.add(slot)
            a = np.frombuffer(old, dtype=np.uint8, count=n * 28, offset=offset).reshape(
                n, 28
            )
            b = np.frombuffer(new, dtype=np.uint8, count=n * 28, offset=offset).reshape(
                n, 28
            )
            _require(
                np.array_equal(a[:, 15:20], b[:, 15:20])
                and np.array_equal(a[:, 24:], b[:, 24:]),
                "Changed material data",
            )
            xyz = np.ndarray((n, 3), "<f4", new, offset=offset, strides=(28, 4))
            _require(
                np.all(np.isfinite(xyz))
                and np.array_equal(xyz.min(0), trial[3:6])
                and np.array_equal(xyz.max(0), trial[6:9]),
                "Bad wall bounds",
            )
        else:
            _require(orig == trial, "Unrelated draw bounds changed")
        offset = stop
    _require(
        offset == len(old) == len(new) and touched == {30, 32, 33},
        "Incomplete wall change",
    )


def plinth(meta):
    home = LAB / "civil-edge"
    doc = json.loads(gv.checked(home / "index.json", PLINTH))
    gv.checked(home / "survey.json", doc["survey_sha256"])
    _require(
        doc["version"] == 1
        and doc["control"] == meta["id"]
        and doc["vertexStride"] == 28
        and doc["cell"] == 128
        and all(doc[k] == meta[k] for k in ("origin", "mesh", "frame"))
        and len(doc["cells"]) == 2
        and {r["key"] for r in doc["cells"]} == WALL_CELLS,
        "Unmatched wall pair",
    )
    old = {r["id"]: r for r in meta["terrain"]}
    pending = []
    for item in doc["cells"]:
        base = old[item["key"]]
        _require(
            item["original"] + ".bin" == base["file"]
            and item["group"] == "plinth_hypothesis"
            and item["slots"] == [30, 32, 33],
            "Unexpected wall registration",
        )
        new = unpacked(home, item["cell"])
        verify_plinth(base, item["cell"], unpacked(gv.SITE, base), new)
        pending.append((new, item["cell"]["file"]))
    for new, expected in pending:
        _require(
            gv.publish(new, compress=True)["file"] == expected, "Different compression"
        )
    return manifest("plinth", doc)


def verify_stone(old, new, baseline, trial):
    """Compare the eight original terrain draws before replacing both traces."""
    before, after = baseline["parts"], trial["parts"]
    _require(
        baseline["id"] == trial["id"] == "25_-66"
        and baseline["box"] == trial["box"]
        and before[:-2] == after[:-1]
        and [p[0] for p in before[:-2]] == [1, 2, 3, 5, 6, 11, 12, 13]
        and [p[:3] for p in before[-2:]] == [[31, 1568, 2352], [34, 768, 1152]]
        and after[-1][:3] == [30, 19866, 19866],
        "Unexpected barrier or stone draw",
    )
    offset = sum(28 * p[1] + 4 * p[2] for p in before[:-2])
    _require(
        len(old) == offset + 28 * (1568 + 768) + 4 * 3504
        and len(new) == offset + 32 * 19866
        and old[:offset] == new[:offset],
        "Terrain or road changed with the stone option",
    )
    xyz = np.ndarray((19866, 3), "<f4", new, offset=offset, strides=(28, 4))
    idx = np.frombuffer(new, dtype="<u4", offset=offset + 28 * 19866)
    _require(
        np.all(np.isfinite(xyz))
        and np.array_equal(xyz.min(0), after[-1][3:6])
        and np.array_equal(xyz.max(0), after[-1][6:9])
        and np.array_equal(np.sort(idx), np.arange(len(idx))),
        "Invalid stone vertices",
    )


def stone(meta):
    home = LAB / "civil-edge/stone"
    doc = json.loads(gv.checked(home / "index.json", STONE))
    gv.checked(home / "survey.json", doc["survey_sha256"])
    (item,) = doc["cells"]
    base = next(row for row in meta["terrain"] if row["id"] == "25_-66")
    _require(
        doc["version"] == 1
        and doc["control"] == meta["id"]
        and doc["vertexStride"] == 28
        and doc["cell"] == 128
        and all(doc[k] == meta[k] for k in ("origin", "mesh", "frame"))
        and item["key"] == base["id"]
        and item["original"] + ".bin" == base["file"]
        and item["group"] == "stone_hypothesis"
        and item["slots"] == [30, 31, 34],
        "Unmatched stone trial",
    )
    cell = item["cell"]
    new = unpacked(home, cell)
    verify_stone(unpacked(gv.SITE, base), new, base, cell)
    _require(
        gv.publish(new, compress=True)["file"] == cell["file"], "Changed stone packet"
    )
    return manifest("stone", doc)


def _draws(raw, cell):
    """Check the actual indexed ranges before comparing the two proposals."""
    start = 0
    for slot, n, count, *bounds in cell["parts"]:
        vertices = np.frombuffer(raw, gv.VERTEX, n, start)
        start += n * gv.VERTEX.itemsize
        indices = np.frombuffer(raw, "<u4", count, start)
        start += count * 4
        _require(
            count > 0
            and n > 0
            and count % 3 == 0
            and np.all(vertices["slot"] == slot)
            and indices.max() < n
            and np.isfinite(vertices["uv"]).all()
            and np.isfinite(vertices["xyz"]).all()
            and np.array_equal(vertices["xyz"].min(0), bounds[:3])
            and np.array_equal(vertices["xyz"].max(0), bounds[3:]),
            "Wrong indexed geometry or material",
        )
        yield slot, vertices, indices
    _require(start == len(raw), "Unexpected trailing draw data")


def verify_rubble(old_cell, cell, old, new):
    _require(
        old_cell["id"] == cell["id"] == "25_-66"
        and old_cell["box"] == cell["box"]
        and [p[0] for p in old_cell["parts"]] == [1, 2, 3, 5, 6, 11, 12, 13, 30],
        "Wrong bank control",
    )
    added = {1: (2655, 10239), 12: (965, 3489)}
    for source, trial in zip(_draws(old, old_cell), _draws(new, cell), strict=True):
        k, prior, original = source
        slot, verts, idx = trial
        _require(
            k == slot
            and (len(verts) - len(prior), len(idx) - len(original))
            == added.get(k, (0, 0)),
            "Unexpected change to bank topology",
        )
        if k in added:
            subset = verts[: len(prior)]
            _require(
                np.array_equal(subset["xyz"][:, :2], prior["xyz"][:, :2])
                and np.array_equal(subset["uv"], prior["uv"])
                and np.array_equal(subset["bgra"], prior["bgra"]),
                "Moved or repainted an original soil vertex",
            )
            continue
        _require(idx.tobytes() == original.tobytes(), "Changed a fixed triangle")
        if k == 30:
            change = (verts["uv"] != prior["uv"]).any(1)
            same = verts.copy()
            same["uv"] = prior["uv"]
            _require(
                change.sum() == 312
                and len(np.unique(verts["uv"][change], axis=0)) == 1
                and same.tobytes() == prior.tobytes(),
                "Changed the masonry outside its joints",
            )
        else:
            _require(prior.tobytes() == verts.tobytes(), "Changed a fixed surface")


def rubble(meta):
    home = LAB / "civil-edge/rubble"
    doc = json.loads(gv.checked(home / "index.json", RUBBLE))
    gv.checked(home / "survey.json", doc["survey_sha256"])
    earlier = home.parent / "stone"
    prior = json.loads(gv.checked(earlier / "index.json", STONE))
    (item,) = doc["cells"]
    cell = item["cell"]
    previous = prior["cells"][0]["cell"]
    base = next(row for row in meta["terrain"] if row["id"] == "25_-66")
    _require(
        doc["version"] == 1
        and doc["control"] == meta["id"]
        and doc["vertexStride"] == 28
        and doc["cell"] == 128
        and all(doc[k] == meta[k] for k in ("origin", "mesh", "frame"))
        and item["key"] == base["id"]
        and item["original"] + ".bin" == base["file"]
        and item["group"] == "rubble_hypothesis"
        and item["slots"] == [1, 12, 30, 31, 34],
        "Unmatched split bank",
    )
    old = unpacked(earlier, previous)
    verify_stone(unpacked(gv.SITE, base), old, base, previous)
    new = unpacked(home, cell)
    verify_rubble(previous, cell, old, new)
    _require(
        gv.publish(new, compress=True)["file"] == cell["file"], "Different bank packet"
    )
    return manifest("rubble", doc)


def verify_toe(base, cell, old, new, allowed):
    """Compare to the existing plinth so the wall is held constant."""
    _require(
        base["id"] == cell["id"] and base["box"] == cell["box"], "Wrong toe extents"
    )
    start, touched = 0, set()
    for a, b in zip(base["parts"], cell["parts"], strict=True):
        _require(a[:3] == b[:3], "Toe topology changed")
        slot, n, count = a[:3]
        end = start + n * 28
        stop = end + count * 4
        if old[start:end] != new[start:end]:
            _require(
                slot in allowed and old[end:stop] == new[end:stop],
                "Toe moved a locked surface",
            )
            touched.add(slot)
            views = [np.ndarray((n, 28), "u1", raw, offset=start) for raw in (old, new)]
            xyz = [
                np.ndarray((n, 3), "<f4", raw, offset=start, strides=(28, 4))
                for raw in (old, new)
            ]
            dz = xyz[0][:, 2] - xyz[1][:, 2]
            _require(
                np.array_equal(views[0][:, :8], views[1][:, :8])
                and np.array_equal(views[0][:, 15:], views[1][:, 15:])
                and np.all((dz >= 0) & (dz <= 0.3501))
                and np.array_equal(xyz[1].min(0), b[3:6])
                and np.array_equal(xyz[1].max(0), b[6:9]),
                "Invalid soil lowering",
            )
        else:
            _require(
                a == b and old[end:stop] == new[end:stop], "Toe changed a held draw"
            )
        start = stop
    _require(
        start == len(old) == len(new) and touched == allowed, "Incomplete toe pass"
    )


def toe(meta):
    home = LAB / "civil-edge/toe"
    doc = json.loads(gv.checked(home / "index.json", TOE))
    gv.checked(home / "survey.json", doc["survey_sha256"])
    wall = json.loads(gv.checked(gv.SITE / "lab-plinth.json", PLINTH))
    _require(
        doc["control"] == meta["id"]
        and len(doc["cells"]) == 2
        and {r["key"] for r in doc["cells"]} == WALL_CELLS
        and all(
            doc[k] == wall[k]
            for k in (
                "mesh",
                "control",
                "frame",
                "origin",
                "version",
                "vertexStride",
                "cell",
            )
        ),
        "Unmatched wall and toe",
    )
    for row in doc["cells"]:
        key = row["key"]
        original = next(r for r in wall["cells"] if r["key"] == key)
        allowed = {1, 12, 13} if key == "-1_-10" else {1, 13}
        _require(
            row["original"] == original["original"]
            and row["group"] == "toe_hypothesis"
            and row["slots"] == sorted(allowed | {30, 32, 33}),
            "Unexpected slots for toe",
        )
        raw = unpacked(home, row["cell"])
        verify_toe(
            original["cell"],
            row["cell"],
            unpacked(gv.SITE, original["cell"]),
            raw,
            allowed,
        )
        _require(
            gv.publish(raw, compress=True)["file"] == row["cell"]["file"],
            "Changed toe packet",
        )
    return manifest("toe", doc)


BENCH = "f03a9e764509a36225396e6a824a6e04ebb1a3606bccf273850ddd586b5d76ce"
TERRACE = "3aaa6a2c28092509dcaa3e9b5199a676cda104cf1bfcfd8fd731cdbaa03f1f61"
TERRACE_EXTRA = (*range(9314, 9321), 9322, 9440)
BENCH_ROWS = (7290, 7335, *range(9391, 9414), *range(9473, 9478))
BENCH_PLANTS = "582a60b7598ae74d0ba1a9555d92cc998b871e282f39619c708b518650643cd5.bin"


def verify_bench_roots(doc, original, *, terrace=False):
    """Limit lowering to the registered mat pivots on each shelf."""
    allowed = sorted((*BENCH_ROWS, *TERRACE_EXTRA)) if terrace else BENCH_ROWS
    _require(
        doc["version"] == 1
        and doc["layer"] == "proposal"
        and doc["cell"] == [25, -66]
        and doc["file"] == BENCH_PLANTS
        and doc["stride"] == 36
        and doc["count"] == 10505
        and len(original) == 36 * 10505
        and hashlib.sha256(original).hexdigest() == doc["raw_sha256"],
        "Unexpected proposal source",
    )
    patched = bytearray(original)
    for i, row in zip(allowed, doc["rows"], strict=True):
        x, y, old = struct.unpack_from("<fff", original, 36 * i)
        model, seed = struct.unpack_from("<BxI", original, 36 * i + 30)
        _require(
            type(row["row"]) is int
            and row["row"] == i
            and [x, y, old] == [row["x"], row["y"], row["old"]]
            and model in (26, 28)
            and model == row["model"]
            and seed == row["seed"]
            and 0 < old - row["z"] <= (0.70 if terrace and i in TERRACE_EXTRA else 0.50)
            and float(np.float32(row["z"])) == row["z"],
            "Mismatched bench mat",
        )
        struct.pack_into("<f", patched, 36 * i + 8, row["z"])
    _require(
        hashlib.sha256(patched).hexdigest() == doc["patched_sha256"],
        "Invalid vertical fit",
    )


def bench(meta, *, terrace=False):
    name = "terrace" if terrace else "bench"
    home = LAB / "civil-edge" / name
    doc = json.loads(gv.checked(home / "index.json", TERRACE if terrace else BENCH))
    layout = (
        {1: (13790, 49335), 12: (9950, 28935), 13: (1021, 2346)}
        if terrace
        else {1: (12468, 44478), 12: (7162, 19140)}
    )
    gv.checked(home / "survey.json", doc["survey_sha256"])
    moves = json.loads(gv.checked(home / "roots.json", doc["roots_sha256"]))
    prior = home.parent / "rubble"
    previous = json.loads(gv.checked(prior / "index.json", RUBBLE))["cells"][0]["cell"]
    (item,) = doc["cells"]
    base = next(row for row in meta["terrain"] if row["id"] == "25_-66")
    cell = item["cell"]
    _require(
        item["group"] == name + "_hypothesis"
        and item["slots"] == [*layout, 30, 31, 34]
        and item["key"] == cell["id"] == base["id"]
        and base["file"] == item["original"] + ".bin"
        and cell["box"] == base["box"]
        and doc["control"] == meta["id"] == moves["control"]
        and doc["vertexStride"] == 28
        and doc["cell"] == 128
        and doc["version"] == 1
        and all(doc[k] == meta[k] == moves[k] for k in ("mesh", "frame"))
        and doc["origin"] == meta["origin"],
        "Unexpected shelf registration",
    )
    old, new = unpacked(prior, previous), unpacked(home, cell)
    for a, b in zip(_draws(old, previous), _draws(new, cell), strict=True):
        k, v, f = a
        slot, u, idx = b
        _require(k == slot, "Unexpected shelf material")
        if slot in layout:
            _require((len(u), len(idx)) == layout[slot], "Wrong shelf geometry")
        else:
            _require(
                v.tobytes() == u.tobytes() and f.tobytes() == idx.tobytes(),
                "Changed a fixed shelf surface",
            )
    rec = next(row for row in meta["proposal"]["cells"] if row["file"] == BENCH_PLANTS)
    verify_bench_roots(moves, unpacked(gv.SITE, rec), terrace=terrace)
    if terrace:
        source = home.parent / "bench"
        previous_doc = json.loads(gv.checked(source / "index.json", BENCH))
        original = json.loads(
            gv.checked(source / "roots.json", previous_doc["roots_sha256"])
        )
        _require(
            [r for r in moves["rows"] if r["row"] in BENCH_ROWS] == original["rows"],
            "Changed eastern ledge",
        )
    _require(
        gv.publish(new, compress=True)["file"] == cell["file"], "Different shelf packet"
    )
    return manifest(name, {**doc, "moves": moves})


RIDGE_KIT = "7699d4e536645745f59616250fb779cc170afe01a42cfc8333f0f8091beedd68"
RIDGE_SELECT = "f7293b2e4e8d0e3733e86d001394fdb5dc3af2348819c0f8b467e166e180725e"
SHOULDER2 = "77838e2bcf6c2aa720d9bac00c02a61c6019502e7c5ef98ee449e3b2e57ff1ab"
SHOULDER = "6de2e16175a618a2b813a2eb8948c87e123a1fbad41af3ee650c1380a8f53c58"
LANDMARK = "efb994a55fd7d3b33806246d489274b72384863ec208d670f5b1c482d3a6b223"
AUTUMN_VISTA = "4d8af9b907b7b024260ec05e617eba0810fe95db31d4184bf49b662ae2f025fd"
AUTUMN = "f9a122814fcd83568faa1fbe6b147cac6da072f0130ea2f5d30195b238cd4e3d"
SECOND = "9d9860ffdca6ee4ad0644f90407e579d623b04ba766c70d31dff8a1ff6642842"
STAND = "17b8ead8536cc698e6401f92b3cb1b90313256337f31efb329e58d5cac87eec0"


def ridge_hedge(meta):
    home = LAB / "bamboo/ridge"
    select = json.loads(gv.checked(home / "select.json", RIDGE_SELECT))
    holds = json.loads(gv.checked(home.parent / "edge-screen/holds.json", EDGE_HOLDS))
    gv.checked(
        home / "receipt.json",
        "74536ddfd7821d114f78be9e06765b5d26188f615b83a4e63090a28c1d8caa62",
    )
    _require(
        select["v9_sha256"] == CONTROL
        and select["kit_sha256"] == RIDGE_KIT
        and select["edge_sha256"] == EDGE_KIT
        and select["holds_sha256"] == EDGE_HOLDS,
        "Different ridge registration",
    )
    rows = select["packets"]
    validate_holds(meta, rows, 6865)
    _require(
        len(rows) == 42
        and all(
            set(indices).isdisjoint(holds["packets"].get(name, ()))
            for name, indices in rows.items()
        ),
        "A held shrub would change",
    )
    kit = gv.read_kit(home / "kit", RIDGE_KIT, ("Bamboo", "Coppice"))
    _require(kit["maps"] == meta["hedges"]["maps"], "Changed hedge material")
    return manifest(
        "ridge-hedge",
        {
            "kit": RIDGE_KIT,
            "lod": kit["lod"],
            "include": gv.publish(gv.encode(rows), compress=True),
        },
    )


def material(meta, name, src, pin):
    sidecars = {
        "litter": "lab-litter.json",
        "autumn": "lab-autumn.json",
        "autumn-vista": "lab-autumn-vista.json",
        "landmark": "lab-landmark.json",
        "shoulder": "index.json",
        "shoulder2": "index.json",
    }
    data = gv.checked(src / sidecars.get(name, name + ".json"), pin)
    doc = json.loads(data)
    _require(all(doc[k] == meta[k] for k in ("mesh", "frame")), "Wrong material frame")
    if name == "litter":
        packet = doc["mask"]
        _require(
            packet["size"] == 2048**2 and doc["id"] == meta["id"],
            "Unmatched litter texture",
        )
    elif name in {"autumn", "shoulder", "shoulder2"}:
        packet = doc["packet"]
        _require(doc["control"] == meta["id"], "Unexpected parent viewer")
        if name == "autumn":
            _require(
                doc["files"] == 541 and packet["size"] == 52761,
                "Unexpected autumn registration",
            )
        else:
            rows, cells, count = (
                (50020, 119, 43085) if name == "shoulder" else (67888, 125, 58113)
            )
            _require(
                doc["slot"] == 12
                and doc["stride"] == 16
                and doc["vertexStride"] == 28
                and doc["rows"] == rows
                and len(doc["cells"]) == cells
                and packet["size"] == count * 16
                and doc["origin"] == meta["origin"],
                "Unexpected shoulder registration",
            )
    elif name == "landmark":
        packet = doc["packet"]
        _require(
            doc["version"] == 1
            and doc["control"] == CONTROL
            and doc["id"] == meta["id"]
            and doc["slots"] == [22, 23, 24]
            and doc["original"]
            == [meta["textures"][str(s)]["file"] for s in doc["slots"]]
            and packet["file"]
            == "2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7.dds"
            and packet["size"] == packet["bytes"] == 699192
            and packet["compressed"] is False,
            "Unexpected building registration",
        )
    elif name == "autumn-vista":
        packet = doc["packet"]
        _require(
            doc["control"] == meta["id"]
            and doc["vista"] == meta["textures"]["38"]["file"]
            and doc["cell"] == 4
            and doc["origin"] == [-320, -6720]
            and doc["size"] == [620, 1800]
            and packet["size"] == 620 * 1800
            and doc["nonzero"] == 30578,
            "Unexpected autumn extent",
        )
    elif name == "second":
        packet = doc["packet"]
        _require(
            doc["cell"] == 4
            and doc["origin"] == [832, -6704]
            and doc["size"] == [288, 384]
            and packet["size"] == 288 * 384 * 2,
            "Incorrect secondary forest extent",
        )
    elif name == "stand":
        packet = doc["packet"]
        _require(
            doc["cell"] == 4
            and doc["origin"] == [-64, -4832]
            and doc["size"] == [320, 448]
            and packet["size"] == 320 * 448 * 2,
            "Unexpected stand coverage",
        )
    else:
        packet = doc["packet"]
        _require(
            packet["size"] == 768**2 * 2
            and doc["size"] == [768, 768]
            and doc["origin"] == [-5760, -11920]
            and doc["cell"] == 20,
            "Wrong relief transform",
        )
    if name != "landmark":
        unpacked(src, packet)
    source = gv.checked(src / packet["file"], packet["file"][:64])
    _require(len(source) == packet["bytes"], "Changed material size")
    target = gv.SITE / packet["file"]
    if not target.exists():
        target.write_bytes(source)
    gv.checked(target, packet["file"][:64])
    path = gv.SITE / ("lab-" + name + ".json")
    tmp = gv.PRIVATE / (path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return hashlib.sha256(data).hexdigest()


def main():
    tasks = {
        "hakone": hakone,
        "plinth": plinth,
        "crest": crest,
        "hollow": hollow,
        "stone": stone,
        "rubble": rubble,
        "bench": bench,
        "terrace": lambda meta: bench(meta, terrace=True),
        "ridge-hedge": ridge_hedge,
        "autumn-vista": lambda meta: material(
            meta, "autumn-vista", LAB / "season", AUTUMN_VISTA
        ),
        "landmark": lambda meta: material(meta, "landmark", LAB / "landmark", LANDMARK),
        "autumn": lambda meta: material(meta, "autumn", LAB / "season", AUTUMN),
        "shoulder2": lambda meta: material(
            meta, "shoulder2", LAB / "shoulder2", SHOULDER2
        ),
        "shoulder": lambda meta: material(meta, "shoulder", LAB / "shoulder", SHOULDER),
        "second": lambda meta: material(meta, "second", LAB / "relief/second", SECOND),
        "stand": lambda meta: material(meta, "stand", LAB / "relief/stands", STAND),
        "toe": toe,
        "relief": lambda meta: material(meta, "relief", LAB / "relief", RELIEF),
        "relief-edge": lambda meta: material(
            meta, "relief-edge", LAB / "relief/edges/page", RELIEF_EDGE
        ),
        "litter": lambda meta: material(meta, "litter", LAB / "litter/first", LITTER),
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=(*tasks, "all"))
    name = parser.parse_args().study
    meta = json.loads(gv.checked(gv.SITE / "index.json", CONTROL))
    for key, fn in tasks.items():
        if name in (key, "all"):
            print(key, fn(meta))


if __name__ == "__main__":
    main()
