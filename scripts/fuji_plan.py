"""Compare the 9 + 11 and 9 + 15 planting plans on the same unplanted archive.

Project local ENU in metres. Keep the original survey Z and the independent
GSI Kengamine reference. The earlier case is the current nine-tree parent,
with the same low vegetation as both plans. The legacy Trackside v3/v4
pair has its own earlier planting and is left untouched.
"""

import argparse
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np

from touge.acr import _require
from touge.project import sha

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import skyline_study as study
    from integrations import stage_preview, visual_planting
    from integrations import visual_fringe as fringe
    from integrations import visual_native as native
finally:
    sys.path.pop(0)

GSI = [20674.427934839438, -70886.67185253251, 3776]
VIEWS = ("centre", "low-left", "low-right")


def _read(path):
    return json.loads(path.read_bytes())


def _write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _verify_registers(parent, standard, extended, index, routes, report):
    """Require a common green parent, identical first twenty and four surveyed peaks."""
    p = parent["plan"]
    first = p["stand"]
    _require(
        "fringe" not in first
        and len(first["stems"]) == 9
        and p["profile"] == "lean"
        and p["axes"] == index["axes"] == "ENU"
        and p["frame"] == index["frame"]
        and p["origin"] == index["origin"]
        and len(p["targets"]) == 1
        and np.allclose(p["targets"][0], GSI, rtol=0, atol=1e-5),
        "Expected nine registered bench trees and the GSI summit",
    )
    prior = first["stems"]
    stamps = []
    registers = []
    for data, cap, name in (
        (standard, 11, "skyline.fringe.toml"),
        (extended, 15, "skyline.fringe15.toml"),
    ):
        body = data["plan"]
        stand = body["stand"]
        info = stand["fringe"]
        stems = stand["stems"]
        path = routes / name
        cfg = tomllib.loads(path.read_text(encoding="utf-8"))
        en = fringe._cells(cfg, index, cap)
        _require(
            dict(body, stand=first) == p
            and info["parent_sha256"] == parent["plan_sha256"]
            and info["config_sha256"] == sha(path)
            and info["sheets"] == cfg["sheets"]
            and info["report_sha256"] == report
            and info["added"] == cap
            and info["protected_deg"] == 5
            and len(stems) == 9 + cap
            and stems[: len(prior)] == prior
            and len(cfg["cells_en"]) == cap,
            "Mismatched parent, foliage, report or fringe register",
        )
        xy = np.array([s["position"][:2] for s in stems[9:]])
        _require(
            np.allclose(xy + p["origin"][:2], en, atol=1e-6, rtol=0),
            "Different fringe positions or registration order",
        )
        prior = stems
        stamps.append(info["config_sha256"])
        registers.append(cfg)
    _require(
        dict(registers[1], cells_en=registers[1]["cells_en"][:11]) == registers[0]
        and all(
            s["local_maximum"] and s["support_fraction"] >= 0.95 for s in prior[20:]
        ),
        "Expected four supported maxima on the original survey",
    )
    return stamps


def _archive(source, snapshot, number):
    _require(
        type(source.get("archive")) is int
        and number == "b" + str(source["archive"])
        and snapshot.get("archive", source["archive"]) == source["archive"]
        and dict(snapshot, archive=source["archive"]) == source
        and not source["cover"]
        and "ground_cover" not in source["build"],
        "Expected the same unplanted archive and planting preview",
    )


def _verify_rows(control, trial, tag):
    rows = {}
    for name in VIEWS:
        file = f"{tag}-{name}.csv"
        a, b = control / file, trial / file
        n = len(a.read_bytes().splitlines()) - 1
        _require(n > 0 and sha(a) == sha(b), f"Changed or empty {name} visibility")
        rows[name] = {"records": n, "sha256": sha(a)}
    return rows


def compare(manifest, archive, preview, survey, green, standard, extended, out, routes):
    prepared, pins = visual_planting._control(manifest, preview, survey)
    snapshot = _read(preview / "index.json")
    source = _read(archive / "index.json")
    _archive(source, snapshot, archive.name)
    base = green / "lean.json"
    files = (base, standard, extended)
    hashes = [sha(p) for p in files]
    docs = [_read(p) for p in files]
    for doc in docs:
        native._read_plan(doc, prepared)
    stamps = _verify_registers(*docs, snapshot, routes, pins["report"])
    stage = _read(prepared / "stage.json")
    with np.load(survey / "mesh.npz") as raw:
        path, timed = stage_preview.station_path(stage, raw)
    clock = -float(path[0, 0])
    path[:, 0] += clock
    _require(abs(timed - source["length"]) < 1e-5, "Wrong timed length")
    out.mkdir(parents=True, exist_ok=False)
    scanner = ROOT / "scripts/fuji_scan.mjs"
    proof = {
        "scheme": "skyline-fringe15-v1",
        "archive": archive.name,
        "index": sha(archive / "index.json"),
        "stage": pins["stage.json"],
        "manifest": pins["manifest"],
        "preview": pins["index"],
        "report": pins["report"],
        "scanner": sha(scanner),
        "registers": stamps,
        "plans": [d["plan_sha256"] for d in docs],
        "files": hashes,
        "sheets": docs[-1]["plan"]["stand"]["fringe"]["sheets"],
        "sources": docs[-1]["plan"]["sources"],
    }
    fields = (
        "project",
        "frame",
        "surface",
        "axes",
        "origin",
        "length",
        "cover",
        "trees",
        "hashes",
    )
    shared = {k: source[k] for k in fields}
    for i, label in enumerate(("control", "trial"), start=1):
        work = out / label
        before, after = work / "before", work / "after"
        before.mkdir(parents=True)
        after.mkdir()
        early = study.native_sites(prepared, preview, green / "upper", base, before)
        later = study.native_sites(prepared, preview, green / "upper", files[i], after)
        _require(early["sha256"] == later["sha256"], "Changed low sites")
        (before / early["file"]).rename(after / "earlier.bin")
        early["file"] = "earlier.bin"
        guide = after / "path.bin"
        path.astype("<f4").tofile(guide)
        data = dict(
            shared,
            type="trackside",
            total=float(path[-1, 0]),
            clockStart=clock,
            pathRows=len(path),
            pathSha256=sha(guide),
            earlier=early,
            native=later,
        )
        _write(before / "index.json", dict(data, previous=False))
        _write(after / "index.json", dict(data, previous=True))
        args = [
            "node",
            "--v8-pool-size=1",
            str(scanner),
            str(archive),
            str(before),
            str(after),
            str(work / "scan"),
            "--target",
            ",".join(map(str, GSI)),
        ]
        if label == "control":
            proof["trees"] = later["trees"]
            proof["low"] = later["sha256"]
            proof["path"] = data["pathSha256"]
        else:
            proof["extra"] = later["trees"][20:]
            proof["before"] = sha(before / "index.json")
            proof["after"] = sha(after / "index.json")
            _write(work / "proof.json", proof)
            args.extend(["--fringe15-proof", str(work / "proof.json")])
        subprocess.run(args, check=True)
    rows = _verify_rows(out / "control/scan", out / "trial/scan", archive.name)
    _require(
        visual_planting._control(manifest, preview, survey) == (prepared, pins)
        and hashes == [sha(p) for p in files]
        and sha(archive / "index.json") == proof["index"]
        and sha(scanner) == proof["scanner"]
        and stamps
        == [sha(routes / n) for n in ("skyline.fringe.toml", "skyline.fringe15.toml")],
        "Inputs changed during Fuji comparison",
    )
    result = {"provenance": proof, "identical_views": rows}
    _write(out / "comparison.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (
        "manifest",
        "archive",
        "preview",
        "survey",
        "green",
        "standard",
        "extended",
        "out",
    ):
        parser.add_argument(key, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    result = compare(**vars(parser.parse_args()))
    print(result["identical_views"])
