"""Route-independent offline art review.

Usage: uv run --frozen python -m scripts.road_art hakone minami
Only project-owned inputs, no calls to the stage builder, network or game.
Proposals and per-project profile caches never become scene overrides.
"""

import argparse
import hashlib
import json
import os
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from scripts import ground_survey as gs
from scripts.ground_survey import require
from touge import art_strip, bank_detail
from touge import ground_profile as gp
from touge.project import sha

STORE = Path("site/generated/art-routes")
ROOT = Path("data/processed")
SOURCE = "Virtual Shizuoka FY2019 LP via AIGID, Shizuoka Prefecture, CC BY 4.0. Guide © OpenStreetMap contributors, ODbL."


def floor_tile(store):
    store.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=store) as stage:
        src = Path(stage) / "floor.png"
        Image.fromarray(bank_detail.grain("floor", 256)).save(src)
        digest = sha(src)
        target = store / (digest + ".png")
        if target.exists():
            require(sha(target) == digest, "Transfer swatch no longer matches")
        else:
            os.replace(src, target)
        return digest


def survey_project(project, reuse, store=STORE, root=ROOT, routes=Path("routes")):
    directory = root / gs.name(project)
    registered = gs.review(project, reuse, root, routes)
    current = gs.read(directory / "generation.json")
    recipe = routes / (project + ".toml")
    title = (
        tomllib.loads(recipe.read_text(encoding="utf-8"))
        .get("stage", {})
        .get("name", project)
    )
    work = gs.folder(project)
    terrain_only = registered["treatment"] == "none"
    probe = None
    chunk = None
    if terrain_only:
        with np.load(directory / "mesh.npz") as mesh:
            guide, layers = gp.road_only(mesh, current["start_m"])
        frame = registered["mesh"][:20]
        method = "terrain"
        trial = {"state": "unavailable", "reason": registered["reason"]}
        credit = " ".join(registered["source"])
        reference = registered["crs"] + " · " + registered["vertical"]
    else:
        frame = registered["frame"]
        grid, data, metadata = gs.reopen(root, project, work)
        road = gs.route(directory)
        guide, layers = gp.profiles(road, grid, data)
        if "projects" in current:
            method = "linked"
            trial = {
                "state": "separate",
                "reason": "Use the registered final terrain, exclusions and material controls.",
            }
        else:
            method = "section"
            with np.load(directory / "cloud.npz") as cloud:
                ground = cloud["p"][cloud["cls"] == 2]
            with np.load(directory / "mesh.npz") as mesh:
                captured = {}
                probe, trial = gp.probe(
                    road, mesh, ground, grid, data, capture=captured
                )
                if captured:
                    chunk, trial["display"] = art_strip.pack(mesh, captured)
            del ground
        require(
            gs.sources(root, project)["clouds"] == metadata["clouds"]
            and gs.review_notes(root, project, routes) == registered["records"],
            "Survey or manual edit changed while reviewing",
        )
        credit = SOURCE
        reference = registered["reference"]
    table = gp.pack(guide, layers)
    count, stride = table.shape
    require(registered["mesh"] == sha(directory / "mesh.npz"), "Review mesh changed")
    if chunk is not None:
        # All routes share one original, repeatable display swatch. It is
        # independent of the connected-stage preview and installed resources.
        trial["display"]["tile"] = floor_tile(store)
    if probe is not None:
        probe_path = work / "strip-preview.npz"
        np.savez_compressed(
            probe_path, mask=probe, mesh=registered["mesh"], frame=frame
        )
        trial["mask"] = sha(probe_path)
    windows = registered["windows"]
    for row in windows:
        require(row["from"] < row["to"], "Invalid section")
    if not terrain_only:
        for j, side in enumerate(["right", "left"]):
            unknown = sum(w[side]["unknown"] for w in windows)
            require(
                unknown == int(np.sum(layers[:, j, :, 5] == 0)),
                "Sample totals do not match review",
            )
    index = {
        "version": 1,
        "project": project,
        "name": title,
        "type": method,
        "frame": frame,
        "reference": reference,
        "credit": credit,
        "mesh": registered["mesh"],
        "config": sha(recipe),
        "audit": sha(work / "review.json"),
        "columns": gp.CHANNELS,
        "bands": gp.BANDS,
        "offsets": gp.OFFSETS,
        "profiles": count,
        "stride": stride,
        "probe": trial,
        "start": float(guide[0, 0]),
        "end": float(guide[-1, 0]),
        "windows": windows,
        "profile_sha256": hashlib.sha256(table.tobytes()).hexdigest(),
    }
    index["id"] = hashlib.sha256(
        json.dumps(index, sort_keys=True).encode()
    ).hexdigest()[:16]
    target = store / project / index["id"]
    target.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=store / project) as stage:
        staging = Path(stage)
        table.tofile(staging / "stations.bin")
        if chunk is not None:
            (staging / "section.bin").write_bytes(chunk)
        (staging / "index.json").write_text(
            json.dumps(index, allow_nan=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        for item in staging.iterdir():
            path = target / item.name
            if path.exists():
                require(sha(path) == sha(item), "Frozen profile failed replay")
            else:
                os.replace(item, path)
    print(
        "Recorded",
        project,
        method,
        count,
        "samples",
        trial["state"],
        index["id"],
        flush=True,
    )
    return {
        k: index[k]
        for k in ("project", "name", "type", "id", "start", "end", "profiles")
    } | {"sha256": sha(target / "index.json"), "strip": chunk is not None}


def build(projects, reuse=False, store=STORE):
    require(
        len(projects) == len(set(projects)) > 0,
        "Supply one or more distinct generated projects",
    )
    selected = [survey_project(p, reuse, store) for p in projects]
    pointer = store / "index.json"
    existing = gs.read(pointer) if pointer.is_file() else {"version": 1, "routes": []}
    old = {a["project"]: a for a in existing["routes"]}
    old.update({a["project"]: a for a in selected})
    register = {"version": 1, "routes": [old[k] for k in sorted(old)]}
    with TemporaryDirectory(dir=store) as stage:
        path = Path(stage) / "new.json"
        path.write_text(
            json.dumps(register, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        require(
            not pointer.is_file() or gs.read(pointer) == existing,
            "Concurrent profile registration",
        )
        os.replace(path, pointer)
    print("Local profile register", sha(pointer), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "projects", nargs="+", help="Generated route ids in the local workspace"
    )
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="Verify and reuse the metre-grid survey cache",
    )
    args = parser.parse_args()
    build(args.projects, args.reuse)
