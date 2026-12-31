"""Independent mixed V9 / Edge / Ridge line and pavement tests, CPU only."""

import csv
import json
import os
import subprocess

import numpy as np

from integrations import sky_bamboo_ridge as ridge
from integrations import sky_bamboo_road as road
from integrations.growth_sites import require

kit = ridge.kit
OLD = kit.LAB / "edge-screen/mixed"
STUDY = ridge.HOME / "mixed"
PINS = {
    "reader": "dc71bb25bf4f620eac9500a6988394395c2dad6a9390b11f1e55d9e7902651ec",
    "main-reader": "0d8ab13dc20cac4c1d6d9b4e16120facceb04d9a3fa14d0d0613a5bd0683be36",
    "habitat-reader": "137e87a26fdd1833f11125948a96a740a1653fbc2375e69eabac4924aefe5863",
}
SEL = "f7293b2e4e8d0e3733e86d001394fdb5dc3af2348819c0f8b467e166e180725e"
KIT = "7699d4e536645745f59616250fb779cc170afe01a42cfc8333f0f8091beedd68"


def registration():
    rows = json.loads(kit.checked(ridge.HOME / "select.json", SEL))
    require(
        (
            rows["v9_sha256"],
            rows["holds_sha256"],
            rows["edge_sha256"],
            rows["kit_sha256"],
        )
        == (kit.V9_SHA, ridge.HOLDS, ridge.EDGE, KIT),
        "Wrong version",
    )
    roots, names, held, drive, origin = ridge.records()
    pick = ridge.resolve(rows["packets"], names, held)
    require(pick.sum() == 6865, "Wrong population")
    path = ridge.HOME / "kit"
    manifest = json.loads(kit.checked(path / "hashes.json", KIT))
    blobs = {name: kit.checked(path / name, pin) for name, pin in manifest.items()}
    expected = ridge.sector.bundle(ridge.variant())
    require(
        blobs == {n: v for n, v in expected.items() if n != "hashes.json"}, "Stale kit"
    )
    return roots, names, held, drive, origin, pick


def prepare():
    roots, _, held, _, _, pick = registration()
    mapping, _ = ridge.guard.contact_map(roots)
    STUDY.mkdir(parents=True, exist_ok=True)
    for name, pin in road.PINS.items():
        source = road.AUDIT / name
        raw = kit.checked(source, pin)
        if source.parent == road.ROAD and source.suffix == ".bin":
            (STUDY / source.name).write_bytes(raw)
    for name, pin in {
        "hedge.bin": "56f93414d6889f7bb1859c3096c7c80bdd10a4ae239fe9d77af809c3d2e19585",
        "kit.bin": "30082a3b89748ca99c0b7c7d676a3eb9fd5f742e4a237adcd307c664f26b4816",
        "alternate.bin": "69fa17328b62ef0b85dfad7237eefcae1b819da7585ecb5440173361d82af7dd",
    }.items():
        (STUDY / name).write_bytes(kit.checked(OLD / name, pin))
    road.pack(STUDY / "ridge.bin", list(ridge.variant().values()))
    groups = []
    for file in ("cards.bin", "supplement.bin"):
        rows = np.fromfile(STUDY / file, "<f4").reshape(-1, 13)
        groups.append(rows[np.isin(rows[:, 0], [8, 9]), 1:4])
    xyz = np.vstack(groups)
    require(
        len(np.unique(xyz, axis=0)) == len(roots)
        and xyz[~held[mapping]].tobytes() == (STUDY / "alternate.bin").read_bytes(),
        "Guard identity mismatch",
    )
    xyz[pick[mapping]].tofile(STUDY / "chosen.bin")


def instrument(folder):
    """Keep original atlas lookup and IDs, change just the selected mesh."""
    src = kit.checked(OLD / folder / "Census.cs", PINS[folder]).decode("utf8")
    edits = [
        ("new Model[15,3];", "new Model[17,3]; static HashSet<P> chosen=new();"),
        (
            'Pack(Work+"/kit.bin",13,15,hedge);',
            (
                'Pack(Work+"/kit.bin",13,15,hedge); Pack(Work+"/ridge.bin",15,17,hedge); '
                'chosen=new HashSet<P>(Read<P>(Work+"/chosen.bin")); if(chosen.Count!=6865)throw new InvalidDataException();'
            ),
        ),
    ]
    if folder == "reader":
        edits.append(
            (
                "alternate.Contains(p.Root) ? name+5 : name",
                "alternate.Contains(p.Root) ? (chosen.Contains(p.Root)?name+7:name+5) : name",
            )
        )
    else:
        edits.append(
            (
                "(testing&&alternate.Contains(inst.Root))?name+5:name",
                "alternate.Contains(inst.Root)?(testing&&chosen.Contains(inst.Root)?name+7:name+5):name",
            )
        )
    for before, after in edits:
        require(src.count(before) == 1, "Changed mixed reader")
        src = src.replace(before, after)
    return src


def run(folder):
    sdk = kit.ROOT / ".work/acr/dotnet/dotnet.exe"
    env = dict(
        os.environ,
        DOTNET_ROOT=str(sdk.parent),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_GCHeapHardLimit="60000000",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_HOME=str(STUDY / "dotnet-home"),
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    dest = STUDY / folder
    dest.mkdir(exist_ok=True)
    project = kit.checked(
        road.AUDIT / "road-visibility/rays/Census.csproj",
        "502e8ccf9f5a67ac458f4180bfc15f64d94856fab182e97448a529f8d59e81ab",
    )
    (dest / "Census.csproj").write_bytes(project)
    (dest / "Census.cs").write_text(instrument(folder), encoding="utf8")
    subprocess.run(
        [
            sdk,
            "build",
            "Census.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
        cwd=dest,
        env=env,
        check=True,
    )
    subprocess.run(
        [sdk, dest / "out/Census.dll", road.AUDIT / "source", STUDY, "views"],
        cwd=STUDY,
        env=env,
        check=True,
    )
    if folder == "reader":
        result = road.compare(road.ROAD / "lines.csv", STUDY / "lines.csv")
        result["lines_sha256"] = kit.sha((STUDY / "lines.csv").read_bytes())
        require(
            result["lines_sha256"] == road.PINS["road-visibility/v9/lines.csv"],
            "Different road replay",
        )
    else:
        mode = folder.split("-")[0]
        path = STUDY / (mode + "-pixel-frames.csv")
        with path.open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        require(
            [int(s["station"]) for s in rows] == list(range(0, 14006, 5)),
            "Incomplete pixel frames",
        )
        result = {
            k: sum(int(s[k]) for s in rows)
            for k in ("road", "old", "new", "lost", "opened")
        }
        result["frames"] = len(rows)
        old = 5605 if mode == "main" else 5618
        require(
            list(result.values()) == [39190373, old, old, 0, 0, 2802],
            "Pavement changed",
        )
    print(folder, result, flush=True)
    return result


def replay():
    prepare()
    results = {folder: run(folder) for folder in PINS}
    report = dict(kit=KIT, selector=SEL, holds=ridge.HOLDS, **results)
    (STUDY / "replay.json").write_bytes(ridge.encode(report))


if __name__ == "__main__":
    replay()
