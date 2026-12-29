"""Publish an offline before/after comparison from a checked Skyline preview and relief trial."""

import argparse
import itertools
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh
from PIL import Image

from touge import horizon, visual_relief
from touge.acr import _require

if __package__:
    from . import stage_preview as preview
else:
    import stage_preview as preview


def batches(vertices, indices, side=192):
    """Spatially sort complete triangles for frustum tests. No decimation or welding."""
    faces = indices.reshape(-1, 3)
    _require(
        len(faces) > 0
        and faces.min() >= 0
        and faces.max() < len(vertices)
        and np.isfinite(vertices).all(),
        "Invalid preview buffer",
    )
    xy = vertices[faces, :2].mean(1)
    tile = np.floor(xy / side).astype(int)
    key = tile[:, 0] * 100000 + tile[:, 1]
    if len(faces) < 9000:
        key[:] = 0
    order = key.argsort(kind="stable")
    grouped = faces[order]
    breaks = np.r_[0, np.flatnonzero(np.diff(key[order])) + 1, len(faces)]
    groups = []
    for a, b in itertools.pairwise(breaks):
        xyz = vertices[grouped[a:b].ravel(), :3]
        lo, hi = xyz.min(0), xyz.max(0)
        centre = (lo + hi) * 0.5
        r = np.linalg.norm(hi - lo) * 0.5 + 0.01
        groups.append([int(3 * a), int(3 * (b - a)), *centre.tolist(), float(r)])
    return grouped, groups


def write_mesh(out, spec, v, i):
    indices, groups = batches(v, i, side=2048 if spec["kind"] == "vista" else 192)
    target = out / spec["file"]
    with target.open("wb") as file:
        v.tofile(file)
        indices.tofile(file)
    return {
        **spec,
        "vertices": len(v),
        "indices": indices.size,
        "sha256": preview.sha(target),
        "ranges": groups,
    }


def copy_scene(index, folder, out, *, keep_vistas=False):
    scene = []
    for layer in index["meshes"]:
        if not keep_vistas and layer["kind"] == "vista":
            continue  # both comparison surfaces are checked against the prepared GLB
        name = layer["file"]
        path = folder / name
        _require(
            Path(name).name == name and preview.sha(path) == layer["sha256"],
            "Preview mesh changed",
        )
        with path.open("rb") as f:
            v = np.fromfile(f, dtype="<f4", count=layer["vertices"] * 8).reshape(-1, 8)
            i = np.fromfile(f, dtype="<u4")
        _require(len(i) == layer["indices"], "Truncated mesh")
        saved = write_mesh(out, layer, v, i)
        if "texture" in layer:
            file = layer["texture"]
            _require(
                Path(file).name == file
                and preview.sha(folder / file) == layer["texture_sha256"],
                "Unregistered preview texture",
            )
            shutil.copyfile(folder / file, out / file)
        scene.append(saved)
    return scene


def far_layers(scene, out, prepared, trial, report, z0, stage):
    h = stage["validation"]["horizon"]
    selected = h.get("relief", {}).get("profile", "control")
    approved = report["profiles"][selected]
    _require(
        approved["mesh_sha256"]
        == h["vista_sha256"]
        == preview.sha(prepared / "render/vista.glb")
        and approved["albedo_sha256"]
        == h["albedo_sha256"]
        == preview.sha(prepared / "render/touge_vista.dds")
        and report["lake_sha256"] == h["lake_sha256"],
        "Different prepared regional mesh, colour or lake",
    )
    ref = trimesh.load_scene(prepared / "render/vista.glb", process=False).geometry[
        "vista"
    ]
    rim = preview.local(ref.vertices[: h["rim_vertices"]], z0)
    footprint = sh.Polygon(rim[:, :2])
    sh.prepare(footprint)
    textures = {}
    for name, row in report["profiles"].items():
        p = trial / name
        _require(
            name in {"control", "lean", "balanced", "refined", "muted"}
            and preview.sha(p / "vista.glb") == row["mesh_sha256"]
            and preview.sha(p / "touge_vista.dds") == row["albedo_sha256"],
            "Relief trial changed",
        )
        m = trimesh.load_scene(p / "vista.glb", process=False).geometry["vista"]
        v = preview.local(m.vertices, z0)
        horizon.validate_rim(v, m.faces, rim)
        core = (row.get("relief") or h.get("relief") or {"core_faces": len(m.faces)})[
            "core_faces"
        ]
        _require(
            core > 0
            and len(m.faces) >= core
            and np.array_equal(m.faces[:core], ref.faces[:core])
            and np.array_equal(
                m.vertices[np.unique(m.faces[:core])],
                ref.vertices[np.unique(ref.faces[:core])],
            ),
            "Surface differs inside original extent",
        )
        uv = m.visual.uv * [1, -1] + [0, 1]
        if extra := row.get("relief"):
            _require(
                np.array_equal(
                    m.faces[: extra["core_faces"]], ref.faces[: extra["core_faces"]]
                )
                and np.allclose(
                    uv, visual_relief.uv(v[:, :2], extra), atol=1e-7, rtol=0
                ),
                "Relief geometry or texture misregistered",
            )
        else:
            center = (v[:, :2].min(0) + v[:, :2].max(0)) / 2
            _require(
                np.allclose(
                    uv,
                    horizon.colour_uv(v[:, :2], center, h["span_m"] / 2),
                    rtol=0,
                    atol=1e-7,
                ),
                "Unregistered control texture",
            )
        outer = ~sh.contains_xy(footprint, *v[m.faces, :2].mean(1).T)
        packed = preview.packed(v, m.faces[outer], uv)
        key = row["albedo_sha256"]
        if key not in textures:
            png = "ridge_" + key[:12] + ".png"
            with Image.open(p / "touge_vista.dds") as image:
                image.convert("RGB").save(out / png, compress_level=2)
            textures[key] = png
        layer = {
            "name": "ridge_" + name,
            "kind": "vista",
            "profile": name,
            "file": "ridge_" + name + ".bin",
            "texture": textures[key],
            "texture_sha256": preview.sha(out / textures[key]),
        }
        scene.append(write_mesh(out, layer, *packed))


def vegetation(out, index, vegetation_dir):
    if not vegetation_dir:
        return None
    selected = []
    for profile in ("lean", "mixed"):
        data = json.loads((vegetation_dir / (profile + ".json")).read_bytes())
        _require(
            data["frame"] == index["frame"]
            and data["axes"] == "ENU"
            and data["origin"] == index["origin"]
            and data["length"] == index["length"]
            and all(
                data["hashes"][k] == index["hashes"][k]
                for k in (
                    "stage.json",
                    "collision.glb",
                    "mesh.npz",
                    "tree-review.json",
                    "scenery.geojson",
                )
            ),
            "Mismatched vegetation frame",
        )
        selected.append({tuple(x) for x in data["sites"]})
        _require(len(selected[-1]) == len(data["sites"]), "Duplicate vegetation")
    lean, mixed = selected
    _require(lean and lean <= mixed, "Expected nested vegetation")
    rows = [list(x[:7]) + [int(x in lean)] for x in sorted(mixed)]
    np.asarray(rows, dtype="<f8").tofile(out / "plants.bin")
    return {
        "lean": len(lean),
        "mixed": len(mixed),
        "file": "plants.bin",
        "sha256": preview.sha(out / "plants.bin"),
    }


def native_sites(prepared, baseline, vegetation_dir, plan_file, out):
    if __package__:
        from . import visual_native as native
    else:
        import visual_native as native

    data = json.loads(plan_file.read_bytes())
    p = native._read_plan(data, prepared)
    _require(
        vegetation_dir
        and p["profile"] in ("lean", "mixed")
        and preview.sha(vegetation_dir / (p["profile"] + ".json"))
        == p["proposals_sha256"]
        and p["preview_sha256"] == preview.sha(baseline / "index.json")
        and p["apron_sha256"] == preview.sha(prepared / native.APRON)
        and p["surface_sha256"] == preview.sha(prepared / native.SURFACE),
        "Different planting control",
    )
    sites = []
    for row in p["sites"]:
        x, y, z, _, _, kind, seed = row[:7]
        _, hx, hy, h = native.PALETTE[kind]
        _, scale = native.fit(row, p["tall"])
        # Original proxy cards, never game art. Use the catalog extent.
        sites.append(
            [x, y, z - native.SINK, max(hx, hy) * scale, h * scale, kind, seed, 1]
        )
    np.asarray(sites, dtype="<f8").tofile(out / "native.bin")
    stand = p.get("stand", {})
    proxies = [
        [
            s["position"][0],
            s["position"][1],
            s["position"][2] - 0.1,
            10.2 * s["scale"],
            s["radius_m"],
        ]
        for s in stand.get("stems", [])
    ]
    return {
        "lean": len(sites),
        "mixed": len(sites),
        "file": "native.bin",
        "sha256": preview.sha(out / "native.bin"),
        "digest": data["plan_sha256"],
        "trees": proxies,
        "lod0": p["lod0_triangles"] + stand.get("stats", {}).get("lod0_triangles", 0),
        "credit": p["sources"],
    }


def export(
    prepared, survey, baseline, trial, out, vegetation_dir=None, plant_plan=None
):
    index = json.loads((baseline / "index.json").read_bytes())
    stage = json.loads((prepared / "stage.json").read_bytes())
    report = json.loads((trial / "report.json").read_bytes())
    _require(
        index["axes"] == "ENU"
        and stage["id"] == index["project"] == report["stage"]
        and index["hashes"]["stage.json"] == preview.sha(prepared / "stage.json")
        and (
            report["stage_sha256"] == index["hashes"]["stage.json"]
            or "relief" in stage["validation"]["horizon"]
        )
        and report["collision_sha256"]
        == index["hashes"]["collision.glb"]
        == preview.sha(prepared / "collision.glb")
        and preview.sha(survey / "mesh.npz") == index["hashes"]["mesh.npz"],
        "Expected a single registered frame",
    )
    with np.load(survey / "mesh.npz") as mesh:
        path, length = preview.station_path(stage, mesh)
        _require(
            np.array_equal(mesh["origin"], index["origin"])
            and length == index["length"],
            "Survey origin or length changed",
        )
    start = -float(path[0, 0])
    path[:, 0] += start
    out.mkdir(parents=True, exist_ok=True)
    path.astype("<f4").tofile(out / "path.bin")
    scene = copy_scene(index, baseline, out)
    far_layers(scene, out, prepared, trial, report, index["origin"][2], stage)
    sites = vegetation(out, index, vegetation_dir)
    if vegetation_dir:
        for file in ("lean.json", "mixed.json"):
            _require(
                json.loads((vegetation_dir / file).read_bytes())["hashes"].get(
                    "index.json"
                )
                in (None, preview.sha(baseline / "index.json")),
                "Different planting surface",
            )
    result = {
        **index,
        "meshes": scene,
        "plants": sites,
        "clockStart": start,
        "total": float(path[-1, 0]),
        "pathRows": len(path),
        "pathSha256": preview.sha(out / "path.bin"),
        "costs": report["profiles"],
        "credit": report["credit"],
    }
    if plant_plan:
        result["native"] = native_sites(
            prepared, baseline, vegetation_dir, plant_plan, out
        )
    (out / "index.json").write_text(
        json.dumps(result, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("prepared", "survey", "baseline", "trial", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--vegetation-dir", type=Path)
    parser.add_argument("--plant-plan", type=Path)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as folder:
        target = Path(folder)
        result = export(
            args.prepared,
            args.survey,
            args.baseline,
            args.trial,
            target,
            args.vegetation_dir,
            args.plant_plan,
        )
        args.out.mkdir(exist_ok=True)
        for asset in sorted(target.iterdir(), key=lambda f: f.name == "index.json"):
            asset.replace(args.out / asset.name)
    print(result["frame"], len(result["meshes"]), result["total"], result["plants"])
