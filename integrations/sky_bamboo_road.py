"""Read the existing low-memory V9 line-of-sight tool. Isolate every write."""

import csv
import json
import os
import subprocess

import numpy as np

from integrations import sky_bamboo as art
from integrations.growth_audit_source import pack

AUDIT = art.WORK / "growth-audit"
ROAD = AUDIT / "road-visibility/v9"
PINS = {
    "road-visibility/v9/lines.csv": "f22d0c0003e002074e247697026e3adc0707e1df90e10b4a45f94b8b9aae8619",
    "road-visibility/rays/out/Census.dll": "06003fb19a37057ca96fc3d06f7b02a653cca7622fc3f2ede983b0f2a645d949",
    "source/mesh.bin": "86465880eb623bcefd44b872fc632fa7d806fb0f39aadce816663161388291b1",
    "source/axis.bin": "6d691b36553a3b9dded21e6a2ef5c260a6ff0b29e01cf27c96e6285e4c3cd822",
    "source/radii.bin": "0edcf9d0cb94a46190b75219dc839910c9252ef59ee4cd82b31a98aad0e7710a",
    "source/alpha.bin": "bb8a24fb0b26e52adce55daeb19e71c76cd2b6f615b536e3e5b5dbcb9e2e1840",
    "source/original.bin": "4fe641f595766b22b898ab71e792bb3ca613000ed005774b31e49934b6419643",
    "source/cards.bin": "35dc87d81bc13be3d45b3afcf182a63972a55eefeec9c2baccbee3de2db8a0f5",
    "road-visibility/v9/hedge-radii.bin": "07f57b367d9f6c831f2b7df7916eafd26663b43d0426609a9ec67671a6269eba",
    "road-visibility/v9/hedge-alpha.bin": "79b6e44cc768bb0a66e7e0262bace3f52bdeaf933b88ccbcc531f345affe122d",
    "road-visibility/v9/mat.bin": "99077f740dcc5dff95e76f7f432f37953909da9502fdc608c554cc66c3a9e11a",
    "road-visibility/v9/mat-alpha.bin": "1dca2117ba283058ea43a78a4b0a1179141f5b0f4887709cd32e8b488f0960a8",
    "road-visibility/v9/mat-radii.bin": "fee2a248be3e4a5caaeadb467d1f5cc45491c6bc0f5e4c10e1dcf8e7685e81e6",
    "road-visibility/v9/supplement.bin": "49c6fd278f5073334c471c483f9b94f7b8696db1a43d7b8b85f54047dee1d4cc",
    "road-visibility/v9/cards.bin": "e533a0d75204b26f587b33364c5f31d8355e42018f2961b2b6c849eb28b6b728",
}


def compare(control, candidate):
    lost = []
    count = clear = newly_visible = unsupported = 0
    with control.open(encoding="utf8") as a, candidate.open(encoding="utf8") as b:
        old, new = csv.reader(a), csv.reader(b)
        if next(old) != next(new):
            raise ValueError("Wrong line schema")
        for before, after in zip(old, new, strict=True):
            if before[:5] != after[:5]:
                raise ValueError("Road target changed")
            count += 1
            if before[5] == "0":
                unsupported += 1
            if before[5] == "1":
                clear += 1
                if after[5] != "1":
                    lost.append(after)
            elif after[5] == "1":
                newly_visible += 1
    return {
        "count": count,
        "clear_v9": clear,
        "lost": len(lost),
        "lost_rows": lost,
        "newly_visible": newly_visible,
        "unsupported": unsupported,
    }


def mixed_reader(sdk, env, study, *, pixels=False):
    """Compile a private copy with two alternate mesh slots. No target edits."""
    source = AUDIT / "road-visibility/rays"
    project = art.checked(
        source / "Census.csproj",
        "502e8ccf9f5a67ac458f4180bfc15f64d94856fab182e97448a529f8d59e81ab",
    )
    code = art.checked(
        source / "Census.cs",
        "72bb874eaf8d5069d5f115e25d2a8471bc30cf97108b55b39c61a4135f2da882",
    ).decode("utf8")
    # Neutral LOD radius, atlas, positions and acceleration volumes are fixed.
    # The guard checks the original transformed radius and height on each root.
    code = code.replace(
        "static Model[,] model=new Model[13,3];",
        "static Model[,] model=new Model[15,3]; static HashSet<P> alternate=new();",
    )
    code = code.replace(
        'Pack(Work+"/hedge.bin",8,10,hedge);',
        'Pack(Work+"/hedge.bin",8,10,hedge); Pack(Work+"/kit.bin",13,15,hedge); '
        'alternate=new HashSet<P>(Read<P>(Work+"/alternate.bin"));',
    )
    prefix, body = code.split("static bool Blade(")
    body = body.replace(
        "var m=model[name,lod];",
        "var m=model[(name is 8 or 9) && alternate.Contains(p.Root) ? name+5 : name,lod];",
    )
    output = prefix + "static bool Blade(" + body
    if pixels:
        from integrations.sky_bamboo_pixels import instrument

        output = instrument(output, pixels)
    folder = study / (f"{pixels}-reader" if pixels else "reader")
    folder.mkdir(exist_ok=True)
    (folder / "Census.csproj").write_bytes(project)
    (folder / "Census.cs").write_text(output, encoding="utf8")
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
        cwd=folder,
        env=env,
        check=True,
    )
    return folder / "out/Census.dll"


def run(control=False, *, edge=False, screened=False):
    if screened:
        edge = True
    kit = art.EDGE if edge else art.LAB
    folder = art.LAB / "edge-screen" if screened else kit
    study = folder / "mixed"
    from integrations.sky_bamboo_guard import contact_map, read

    digest = art.sha((kit / "kit/hashes.json").read_bytes())
    payload = json.loads((folder / "holds.json").read_bytes())
    if payload["kit_sha256"] != digest or payload["v9_sha256"] != art.V9_SHA:
        raise ValueError("Regenerate the guard for this kit")
    roots, names = read()
    mapping, _ = contact_map(roots)
    keep = {(p, r) for p, rows in payload["packets"].items() for r in rows}
    switch = np.array([names[i][:2] not in keep for i in mapping])
    if len(keep) + switch.sum() != len(roots):
        raise ValueError("Unexpected guard rows")
    study.mkdir(parents=True, exist_ok=True)
    for name, pin in PINS.items():
        path = AUDIT / name
        data = art.checked(path, pin)
        if path.parent == ROAD and path.suffix == ".bin":
            target = study / path.name
            if not target.exists():
                target.write_bytes(data)
            art.checked(target, pin)
    pins = json.loads(art.checked(kit / "kit/hashes.json", digest))
    files = {name: art.checked(kit / "kit" / name, pin) for name, pin in pins.items()}
    control_assets = art.source()
    if set(files) != set(control_assets) or any(
        data != control_assets[name]
        for name, data in files.items()
        if name.endswith(".dds")
    ):
        raise ValueError("Unexpected atlas or asset set")
    fixed = art.checked(
        ROAD / "hedge.bin",
        "56f93414d6889f7bb1859c3096c7c80bdd10a4ae239fe9d77af809c3d2e19585",
    )
    (study / "hedge.bin").write_bytes(fixed)
    pack(study / "kit.bin", [art.baseline(files, p) for p in art.PLANTS])
    anchors = []
    for name in ("cards", "supplement"):
        rows = np.fromfile(study / (name + ".bin"), "<f4").reshape(-1, 13)
        anchors.append(rows[np.isin(rows[:, 0], [8, 9]), 1:4])
    xyz = np.concatenate(anchors)
    if len(np.unique(xyz, axis=0)) != len(roots):
        raise ValueError("Ambiguous soil pivot")
    xyz[switch & (not control)].tofile(study / "alternate.bin")
    sdk = art.ROOT / ".work/acr/dotnet/dotnet.exe"
    env = dict(
        os.environ,
        DOTNET_ROOT=str(sdk.parent),
        DOTNET_PROCESSOR_COUNT="1",
        DOTNET_GCHeapHardLimit="60000000",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_CLI_HOME=str(study / "dotnet-home"),
        DOTNET_NOLOGO="1",
        DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
    )
    probe = mixed_reader(sdk, env, study)
    subprocess.run(
        [sdk, probe, AUDIT / "source", study, "views"], cwd=study, env=env, check=True
    )
    report = compare(ROAD / "lines.csv", study / "lines.csv")
    report["sha256"] = digest
    report["swaps"] = 0 if control else int(switch.sum())
    report["holds_sha256"] = art.sha((folder / "holds.json").read_bytes())
    report["lines_sha256"] = art.sha((study / "lines.csv").read_bytes())
    if control and report["lines_sha256"] != PINS["road-visibility/v9/lines.csv"]:
        raise ValueError("Control replay differs from V9")
    (study / ("control.json" if control else "check.json")).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    print({k: v for k, v in report.items() if k != "lost_rows"})
    if (report["count"], report["clear_v9"], report["unsupported"], report["lost"]) != (
        279600,
        270506,
        164,
        0,
    ):
        raise ValueError("Incomplete audit or lost previously clear V9 targets")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge", action="store_true")
    parser.add_argument("--screened", action="store_true")
    args = parser.parse_args()
    run(control=True, edge=args.edge, screened=args.screened)
    run(edge=args.edge, screened=args.screened)
