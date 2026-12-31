"""Private, matched driver and plant audit. See docs/GROWTH_AUDIT.md."""

import argparse
import json
import re
from pathlib import Path

from integrations import growth_audit_civil as civil
from integrations import growth_audit_evidence as ev
from integrations import growth_audit_plants as plants
from integrations import growth_audit_probe as probe
from integrations import growth_audit_report as report
from integrations import growth_audit_sight as sight
from integrations import growth_audit_source as src
from integrations import growth_audit_stock as stock
from integrations import growth_audit_view as view
from touge.acr import _require
from touge.project import sha


def name(label):
    _require(
        re.fullmatch("[a-z][a-z0-9_-]{0,47}", label)
        and label
        not in (
            "before",
            "source",
            "trial",
            "probe",
            "summit",
            "summit-probe",
            "bend",
            "dotnet-home",
        ),
        "Use a new candidate name",
    )
    return src.ROOT / label


def inputs(ticket, pin):
    doc = src.checked(ticket, pin)
    layers = doc["layers"]
    _require(
        layers and len({r["name"] for r in layers}) == len(layers),
        "Duplicate or empty ticket",
    )
    paths = []
    for layer in layers:
        path = Path(layer["file"])
        _require(
            path.suffix == ".jsonl"
            and path.resolve().is_relative_to(src.WORK.resolve())
            and sha(path) == layer["sha256"],
            "Changed additive file",
        )
        paths.append(path)
    _require(len(set(paths)) == len(layers), "Reused layer")
    return doc, paths


def write(path, record):
    path.write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def compile_helper():
    probe.compile_probe(view.CAMERA + sight.SIGHT + stock.STOCK)


def plot(folder, **checks):
    for action in ("plants", "views", "outer-plants"):
        probe.run(folder, action)
    return report.summarize(folder, **checks)


def before():
    folder = src.ROOT / "before"
    folder.mkdir(parents=True, exist_ok=True)
    _require(
        not any(
            (folder / part).exists()
            for part in (
                "trees.bin",
                "brush.bin",
                "low.bin",
                "stock.bin",
                "cards.bin",
                "hedge.bin",
                "mat.bin",
            )
        ),
        "Control includes additions",
    )
    src.prepare()
    compile_helper()
    stock.registered()
    probe.run(folder, "ground")
    probe.run(folder, "outer-ground")
    ev.classify()
    sight.segments()
    civil.prepare()
    civil.possible()
    controls = plants.original_bounds(folder)
    probe.run(folder, "sight")
    tests = sight.inspect(folder)
    diameter = sight.diameter(folder)
    _require(
        not sum(v["overlaps"] for v in tests.values()) and not diameter["hits"],
        "Control grass crosses registered views",
    )
    return plot(folder, plants=controls, sight=tests, diameter=diameter)


def compare(label, ticket, pin, *, compile_first=True):
    folder = name(label)
    _require(
        not folder.exists() and not (src.ROOT / (label + ".json")).exists(),
        "Use a fresh audit name",
    )
    doc, paths = inputs(ticket, pin)
    civil.labels()
    prior = json.loads((src.ROOT / "before.json").read_bytes())
    _require(
        prior["control"] == src.MESH
        and prior["grid"] == {k: sha(src.SOURCE / k) for k in report.FILES}
        and prior["coverage"] == sha(src.ROOT / "before/coverage.bin")
        and prior["view"] == sha(src.ROOT / "before/view.bin")
        and prior["outer"]["register"] == sha(src.ROOT / "before/outer-coverage.bin"),
        "Changed control grid or plant coverage",
    )
    if compile_first:
        compile_helper()
    folder.mkdir()
    data = plants.additions(folder, paths, layers=doc["layers"])
    for kind in ("mat", "hedge"):
        key = kind + "_kit"
        if key in data and key + "_sha256" in doc:
            _require(data[key] == doc[key + "_sha256"], "Wrong optional plant kit")
    write(folder / "plants.json", data)
    probe.run(folder, "sight")
    protected = sight.inspect(folder)
    print("Sightlines", protected, flush=True)
    check = civil.replay(folder, data["files"])
    print("Civil", check, flush=True)
    write(folder / "civil.json", check)
    diameter = sight.diameter(folder)
    print("Full diameter", diameter, flush=True)
    doc2, _ = inputs(ticket, pin)
    _require(doc == doc2, "Changed ticket")
    result = plot(
        folder, plants=data, sight=protected, civil=check, ticket=pin, diameter=diameter
    )
    _require(
        check["failed_either"]
        == data["beyond_declared_radius"]
        == data["beyond_declared_top"]
        == 0
        and sum(v["overlaps"] for v in protected.values()) == 0
        and not diameter["hits"],
        "Potential obstruction or envelope issue. Retain the report for inspection.",
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("before")
    check = sub.add_parser("compare")
    check.add_argument("label")
    check.add_argument("ticket", type=Path)
    check.add_argument("sha256")
    args = parser.parse_args()
    record = (
        before()
        if args.mode == "before"
        else compare(args.label, args.ticket, args.sha256)
    )
    print(src.ROOT / (record["label"] + ".json"))
    print(record["drive"])


if __name__ == "__main__":
    main()
