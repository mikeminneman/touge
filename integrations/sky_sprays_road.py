"""Independent visual-line and two-sided 40 m pavement replay for Sprays."""

import argparse
import csv
import json
import zlib

import numpy as np

from integrations import sector_c_camera
from integrations import sky_sprays as study
from integrations.growth_sites import require

ridge, prior, kit = study.ridge, study.prior, study.kit
road = prior.road
MIX = study.HOME / "mixed"
SUMMARY = "81eff59ebe3766fbc4f5865e3913e4324b1a52f95292c134ed6015ea65eea982"
RANGES = "f743919826e89966cc4dc513150366d5f564aa344bdac28d2e042f2ff8cff3ec"


def registration():
    """Check identity at the browser and the source precision prior to replay."""
    info = json.loads(kit.checked(study.HOME / "receipt.json", SUMMARY))
    doc = kit.checked(study.HOME / "select.json", RANGES)
    raw = kit.checked(study.HOME / info["packet"]["file"], info["packet"]["file"][:-4])
    require(zlib.decompress(raw) == doc, "Stale packet encoding")
    source = json.loads(doc)
    data = prior.registration()
    roots, names, held, _drive, _origin, baseline = data
    active = ridge.resolve(study.expand(source["rows"]), names, held | baseline)
    require(not np.any(active & study.frozen(names)), "Pinned row in extended study")
    expected, spec, again = study.publish_data(data, active)
    require(
        expected == raw and spec == info["packet"] and again == source,
        "Changed include list",
    )
    require(
        all(names[i][2] == "proposal" for i in np.flatnonzero(active)),
        "Crossed optional study",
    )
    require(
        int(active.sum()) == 7827 and int(baseline.sum()) == 6865, "Changed population"
    )
    return roots, names, held, baseline, active


def setup():
    roots, _, held, base, active = registration()
    mapping, _ = ridge.guard.contact_map(roots)
    for name, pin in road.PINS.items():
        source = road.AUDIT / name
        raw = kit.checked(source, pin)
        if source.parent == road.ROAD and source.suffix == ".bin":
            study.save(MIX / source.name, raw)
    for name, pin in {
        "hedge.bin": "56f93414d6889f7bb1859c3096c7c80bdd10a4ae239fe9d77af809c3d2e19585",
        "kit.bin": "30082a3b89748ca99c0b7c7d676a3eb9fd5f742e4a237adcd307c664f26b4816",
        "alternate.bin": "69fa17328b62ef0b85dfad7237eefcae1b819da7585ecb5440173361d82af7dd",
        "ridge.bin": "de9356aa3a8c946ee6ef73312cb47fb49f3c6c98930729a330a484c22c071e3b",
    }.items():
        study.save(MIX / name, kit.checked(prior.STUDY / name, pin))
    grouped = []
    for f in ("cards.bin", "supplement.bin"):
        rows = np.fromfile(MIX / f, "<f4").reshape(-1, 13)
        grouped.append(rows[np.isin(rows[:, 0], [8, 9]), 1:4])
    xyz = np.vstack(grouped)
    require(
        len(np.unique(xyz, axis=0)) == len(roots)
        and xyz[~held[mapping]].tobytes() == (MIX / "alternate.bin").read_bytes()
        and xyz[base[mapping]].tobytes() == (prior.STUDY / "chosen.bin").read_bytes(),
        "Earlier guards or Ridge rows moved",
    )
    study.save(MIX / "chosen.bin", xyz[(active | base)[mapping]].tobytes())


def instrument(folder):
    src = prior.instrument(folder)
    mark = "if(chosen.Count!=6865)"
    require(src.count(mark) == 1, "Changed Ridge replay")
    return src.replace(mark, "if(chosen.Count!=14692)")


def run(folder):
    project = kit.checked(
        road.AUDIT / "road-visibility/rays/Census.csproj",
        "502e8ccf9f5a67ac458f4180bfc15f64d94856fab182e97448a529f8d59e81ab",
    )
    target = MIX / folder
    study.save(target / "Census.csproj", project)
    study.save(target / "Census.cs", instrument(folder).encode("utf8"))
    sector_c_camera.run(
        target,
        "build",
        "Census.csproj",
        "-c",
        "Release",
        "-o",
        "out",
        "-m:1",
        "-p:UseSharedCompilation=false",
        "--nologo",
    )
    sector_c_camera.run(target, "out/Census.dll", road.AUDIT / "source", MIX, "views")
    if folder == "reader":
        result = road.compare(road.ROAD / "lines.csv", MIX / "lines.csv")
        result["lines_sha256"] = study.sha(MIX / "lines.csv")
        require(
            result["lines_sha256"] == road.PINS["road-visibility/v9/lines.csv"],
            "Road targets changed",
        )
    else:
        kind = folder.split("-")[0]
        f = kind + "-pixel-frames.csv"
        with (MIX / f).open(encoding="utf8") as stream:
            rows = list(csv.DictReader(stream))
        require(
            [int(r["station"]) for r in rows] == list(range(0, 14006, 5)),
            "Missing camera",
        )
        result = {
            key: sum(int(r[key]) for r in rows)
            for key in ("road", "old", "new", "lost", "opened")
        }
        result["frames"] = len(rows)
        old = 5605 if kind == "main" else 5618
        require(
            list(result.values()) == [39190373, old, old, 0, 0, 2802]
            and (MIX / f).read_bytes() == (prior.STUDY / f).read_bytes(),
            "Changed pavement sample",
        )
    print(folder, result, flush=True)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--publish",
        action="store_true",
        help="Add only the verified packet to the private viewer",
    )
    args = cli.parse_args()
    setup()
    results = {folder: run(folder) for folder in prior.PINS}
    doc = dict(summary=SUMMARY, include=RANGES, source=prior.SEL, **results)
    study.save(MIX / "replay.json", ridge.encode(doc))
    if args.publish:
        name = json.loads(kit.checked(study.HOME / "receipt.json", SUMMARY))["packet"][
            "file"
        ]
        study.save(
            ridge.guard.PACKETS / name, kit.checked(study.HOME / name, name[:-4])
        )
        print(name)


if __name__ == "__main__":
    main()
