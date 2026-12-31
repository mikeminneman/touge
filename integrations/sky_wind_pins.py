"""Rebuild the visual wind holds. No changes to signed packets or placement data.

Coordinates are local east and north in metres. Eyes, bounds and ray endpoints
use absolute survey Z. WebGL packet heights are relative to the frame origin.
The CLI runs on private lab inputs and emits only to the private lab folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import zlib
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_atlas as atlas
from integrations import growth_audit_probe as probe
from integrations import growth_audit_road as road
from integrations import growth_audit_source as src
from touge.acr import _require
from touge.project import sha

WEB = src.WEB / "growth"
LAB = src.WORK / "lab/wind/register"
PROFILE = {
    "index": "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03",
    "rays": "781ee857b22f428852c42326b2842f712b8c205861678b5c9afc5df7ad97b163",
    "lines": "f22d0c0003e002074e247697026e3adc0707e1df90e10b4a45f94b8b9aae8619",
    "road": "v9",
    "layers": {
        "proposal": (
            "v7",
            "a96005be0d62cfd954c209abe28379fc24c996494ff34f24e575ffbefd2e1800",
            "a1585e128057be22cd3356ef68729ac185e9842e70d5fe36f6bd7597f6fe2f37",
        ),
        "habitat": (
            "v9-supplement",
            "fd96035be58895137492f8d8fed57c49b1e4ded0964c04a3505d818a06d40782",
            "5a40f53385496c7c6740451497b2188990662bd083e61a98ff1f29f0abc64c45",
        ),
    },
}

INSTANCE = np.dtype(
    [
        ("xyz", "<f4", 3),
        ("q", "<i2", 4),
        ("size", "<f2", 5),
        ("model", "u1"),
        ("kind", "u1"),
        ("seed", "<u4"),
    ]
)


def packet(folder: Path, cell):
    """Inspect only verified Touge plant packets, never raw or game content."""
    filename = cell["file"]
    _require(re.fullmatch(r"[0-9a-f]{64}\.bin", filename), "Unsafe plant packet path")
    data = (folder / filename).read_bytes()
    _require(
        len(data) == cell["bytes"]
        and hashlib.sha256(data).hexdigest() == filename[:64],
        "Wind packet digest mismatch",
    )
    plain = zlib.decompress(data) if cell.get("compressed") else data
    _require(len(plain) == cell["size"], "Wrong plant packet length")
    return plain


def ray_program():
    """Only instrument the registered probe. A change of hooks fails closed."""
    code = road.RAYS
    for old, new in (
        ("static List<int> rows=new();", "static List<int> rows=new(); static P aim;"),
        ("length=(target-Eye).Length();", "length=(target-Eye).Length();aim=target;"),
        (
            "using var receipt=new StreamWriter",
            'using var ends=new BinaryWriter(File.Create(Work+"/endpoints.bin")); using var receipt=new StreamWriter',
        ),
        (
            "string ids=code",
            "ends.Write(Eye.X); ends.Write(Eye.Y); ends.Write(Eye.Z);ends.Write(aim.X); ends.Write(aim.Y); ends.Write(aim.Z);string ids=code",
        ),
    ):
        _require(code.count(old) == 1, "Changed road probe registration")
        code = code.replace(old, new)
    return (
        probe.CORE
        + road.view.CAMERA.split("    static partial void Drive(){")[0]
        + code
    )


def endpoints(work: Path, profile, rebuild: bool):
    """Reuse the original assets read-only. Recompute every sightline, including blocked ones."""
    previous = src.ROOT / "road-visibility" / profile["road"]
    _require(sha(previous / "lines.csv") == profile["lines"], "Wrong road controls")
    if rebuild:
        work.mkdir(parents=True, exist_ok=True)
        project = work / "Census.csproj"
        project.write_text(road.PROJECT, encoding="utf8")
        (work / "Census.cs").write_text(ray_program(), encoding="utf8")
        for name in (
            "cards",
            "supplement",
            "hedge",
            "hedge-alpha",
            "hedge-radii",
            "mat",
            "mat-alpha",
            "mat-radii",
        ):
            file = name + ".bin"
            (work / file).write_bytes((previous / file).read_bytes())
        env = dict(
            os.environ,
            DOTNET_ROOT=str(probe.SDK.parent),
            DOTNET_PROCESSOR_COUNT="1",
            DOTNET_CLI_HOME=str((work / "dotnet-home").resolve()),
            DOTNET_CLI_TELEMETRY_OPTOUT="1",
            DOTNET_NOLOGO="1",
            DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
        )
        for args in [
            [
                "build",
                project.name,
                "-c",
                "Release",
                "-o",
                "out",
                "-m:1",
                "-p:UseSharedCompilation=false",
                "--nologo",
            ],
            ["out/Census.dll", src.SOURCE.resolve(), work.resolve(), "views"],
        ]:
            subprocess.run([probe.SDK, *args], cwd=work, env=env, check=True)
    _require(
        sha(work / "lines.csv") == profile["lines"]
        and sha(work / "endpoints.bin") == profile["rays"],
        "Ray endpoints or pavement visibility changed",
    )
    status = np.loadtxt(work / "lines.csv", delimiter=",", skiprows=1, usecols=5)
    rays = np.fromfile(work / "endpoints.bin", "<f4").reshape(-1, 2, 3).astype(float)
    _require(
        len(rays) == len(status) and not np.any(status == 2) and np.any(status == 1),
        "Missing rays or new placement obstruction",
    )
    return rays[status == 1], len(status)


def register(rows, raw, measured, up):
    """One-to-one 3-D root match to the independently surveyed envelopes."""
    _require(
        len(rows) == len(raw) == len(measured) > 0
        and np.array_equal(raw[:, :2], measured[:, :2]),
        "Mismatched wind inputs",
    )
    dist, idx = cKDTree(raw[:, :3] - [0, 0, up]).query(rows["xyz"])
    _require(
        dist.max() < 0.001 and len(np.unique(idx)) == len(idx),
        "Missing or duplicated wind roots",
    )
    bound = measured[idx]
    model = rows["model"]
    stock = (model >= 8) & (model < 24)
    _require(
        np.all((model < 29) & (rows["size"].min(1) > 0)), "Unknown wind model or scale"
    )
    # Simple and enhanced tree placeholders have a few outer corners beyond
    # the measured canopy. They stay still, but adjacent moving faces count.
    if np.any(stock):
        sizes = rows["size"][stock].astype(float)
        h = sizes[:, 4]
        r = sizes[:, 3]
        z = rows["xyz"][stock, 2].astype(float) + up
        bound[stock, 2] = np.minimum(bound[stock, 2], z - 0.024 * h)
        bound[stock, 3] = np.maximum(bound[stock, 3], z + h)
        bound[stock, 4] = np.maximum(
            bound[stock, 4], np.where(model[stock] >= 11, 1.04, 0.99) * r + 0.001
        )
    return bound


def broad_phase(rays, bounds):
    """Segment vs upright cylinder with conservative vertical interval.

    Samples at <=4 m imply a midpoint within 2 m of any contact. The sparse
    tree query is only a broad phase. The segment test is continuous.
    """
    origins = rays[:, 0]
    delta = rays[:, 1] - origins
    length_sq = (delta[:, :2] ** 2).sum(1)
    _require(np.isfinite(rays).all() and np.all(length_sq > 0), "Invalid driver ray")
    _require(
        np.isfinite(bounds).all()
        and np.all(bounds[:, 4] > 0)
        and np.all(bounds[:, 3] >= bounds[:, 2]),
        "Invalid plant volume",
    )
    result = []
    for band in (bounds[:, 4] < 2.2, bounds[:, 4] >= 2.2):
        ids = np.flatnonzero(band)
        if not len(ids):
            continue
        tree = cKDTree(bounds[ids, :2])
        reach = bounds[ids, 4].max() + 2.003
        for start in range(0, len(rays), 1536):
            batch = np.arange(start, min(start + 1536, len(rays)))
            n = np.ceil(np.sqrt(length_sq[batch]) / 4).astype(int)
            index = np.repeat(batch, n)
            mid = (
                np.arange(len(index)) + np.repeat(n - n.cumsum(), n) + 0.5
            ) / np.repeat(n, n)
            points = origins[index, :2] + mid[:, None] * delta[index, :2]
            pairs = tree.sparse_distance_matrix(
                cKDTree(points), reach, output_type="ndarray"
            )
            if not len(pairs):
                continue
            stem, ray = ids[pairs["i"]], index[pairs["j"]]
            xy = bounds[stem, :2] - origins[ray, :2]
            t = np.clip((xy * delta[ray, :2]).sum(1) / length_sq[ray], 0, 1)
            gap2 = ((xy - t[:, None] * delta[ray, :2]) ** 2).sum(1)
            room = (bounds[stem, 4] + 0.002) ** 2 - gap2
            k = room >= 0
            pos = origins[ray[k], 2] + delta[ray[k], 2] * t[k]
            extra = (
                np.abs(delta[ray[k], 2]) * np.sqrt(room[k] / length_sq[ray[k]]) + 0.003
            )
            good = (pos + extra >= bounds[stem[k], 2]) & (
                pos - extra <= bounds[stem[k], 3]
            )
            if np.any(good):
                result.append(np.column_stack([ray[k][good], stem[k][good]]))
    return np.unique(np.vstack(result), axis=0) if result else np.empty((0, 2), int)


def shape(group):
    points = np.asarray(group["pos"], float) * 0.01
    uv = np.asarray(group["uv"], float)
    triangles = np.asarray(group["indices"], int).reshape(-1, 3)
    _require(
        points.ndim == 2
        and points.shape[1] == 3
        and np.isfinite(points).all()
        and uv.shape == (len(points), 2)
        and np.isfinite(uv).all()
        and len(triangles)
        and triangles.min() >= 0
        and triangles.max() < len(points),
        "Malformed wind shape",
    )
    return points, uv, triangles


def oriented(instances, points):
    size = instances["size"].astype(float)
    local = points[None] * size[:, None, :3]
    rotation = Rotation.from_quat(instances["q"].astype(float)).as_matrix()
    enu = local @ rotation.transpose(0, 2, 1) * [1, -1, 1]
    return local, enu, size


def check_sizes(rows, bounds, kit, up):
    """Exact hull support for every actual card corner and its motion cap.

    The affine-transformed hull preserves all horizontal and height extrema.
    The shader may move a corner to the interior cap but never increase the
    radius of a corner outside the cap. Moving vertices remain above the foot.
    """
    from scipy.spatial import ConvexHull

    count = 0
    for model in np.unique(rows["model"]):
        if 8 <= model < 24:
            continue
        index = np.flatnonzero(rows["model"] == model)
        _require(len(kit[model]) == 3, "Missing level of detail")
        for group in kit[model]:
            points, _, _ = shape(group)
            count += len(points) * len(index)
            # A planar card or a line can use all its original points.
            if np.linalg.matrix_rank(points - points[0]) == 3:
                points = points[ConvexHull(points).vertices]
            for start in range(0, len(index), 2048):
                ids = index[start : start + 2048]
                inst = rows[ids]
                b = bounds[ids]
                _, p, s = oriented(inst, points)
                radius = s[:, 3]
                if model < 8:
                    interior = np.maximum(
                        0.67 * radius, (1.18 if model == 0 else 1.29) * s[:, :2].min(1)
                    )
                else:
                    interior = (0.95 if model < 26 else 0.82) * radius
                cap = np.maximum(0, np.minimum(radius, interior) - 0.003)
                extent = np.linalg.norm(p[:, :, :2], axis=2).max(1)
                z = inst["xyz"][:, 2].astype(float) + up
                delta = np.linalg.norm(inst["xyz"][:, :2] - b[:, :2], axis=1)
                _require(
                    np.all(np.maximum(cap, extent) + delta + 0.001 <= b[:, 4])
                    and np.all(z + p[:, :, 2].max(1) + 0.001 <= b[:, 3])
                    and np.all(
                        z + np.minimum(p[:, :, 2].min(1), 0.035) - 0.001 >= b[:, 2]
                    ),
                    "Plant motion exceeds signed volume",
                )
    return count


def displacement(model, uv, local, enu, size):
    """Upper bound over all phases, before root-plane and slope attenuation."""
    head = (model < 8) & (uv[:, 0] < 0.5) & (uv[:, 1] > 0.5)
    free = np.maximum(0, np.minimum(local[:, :, 2], enu[:, :, 2]) - 0.035)
    rate = np.where(
        head, 0.045, 0.128 if model >= 26 else 0.056 if model >= 24 else 0.112
    )
    limit = 0.038 if model >= 26 else 0.092 if model >= 24 else 0.12
    # hypot(1 + .16 + .10, .18 + .06 + .12) < 1.311.
    wind = np.minimum(size[:, 4:5] * rate, limit) * 1.311
    return np.minimum(np.minimum(0.16 * free, 0.19 * size[:, 3:4]), wind)


def possible(vertices, faces, delta, displacement):
    """Discard only triangles separated from the entire ray by a support plane.

    Triangle vertices are relative to their eye. Sixteen unit normals span the
    plane perpendicular to each ray. A single separating direction suffices.
    The axial drop is <= .6 * .16 * horizontal travel and never positive.
    Opaque, infinitely long lines are deliberate conservative assumptions here.
    """
    direction = delta / np.linalg.norm(delta, axis=1, keepdims=True)
    u = np.cross(direction, [0.0, 0.0, 1.0])
    _require(np.all(np.linalg.norm(u, axis=1) > 0), "Vertical road ray")
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(direction, u)
    theta = np.arange(16) * 2 * np.pi / 16
    axes = u[:, :, None] * np.cos(theta) + v[:, :, None] * np.sin(theta)
    weight = np.linalg.norm(axes[:, :2], axis=1) + 0.096 * np.maximum(0, -axes[:, 2])
    reach = vertices @ axes + displacement[:, :, None] * weight[:, None, :] + 0.002
    support = np.maximum.reduce([reach[:, f] for f in faces.T])
    return support.min(axis=2).max(axis=1) >= 0


def hold(rows, kit, rays, hits, up):
    """A root touching any open sightline on any LOD is fixed on every LOD."""
    fixed = np.zeros(len(rows), dtype=bool)
    models = rows["model"][hits[:, 1]]
    for model in np.unique(models):
        pairs = hits[models == model]
        if 8 <= model < 24:
            # Stock placeholders have two alternative visual kits. Protect
            # their full envelope without relying on either silhouette.
            fixed[pairs[:, 1]] = True
            continue
        for group in kit[model]:
            points, uv, faces = shape(group)
            for first in range(0, len(pairs), 128):
                line, idx = pairs[first : first + 128].T
                usable = ~fixed[idx]
                if not usable.any():
                    continue
                idx = idx[usable]
                eyes, tips = rays[line[usable]].transpose(1, 0, 2)
                inst = rows[idx]
                local, p, size = oriented(inst, points)
                pivot = inst["xyz"].astype(float) + [0, 0, up]
                amount = displacement(model, uv, local, p, size)
                k = possible(p + (pivot - eyes)[:, None], faces, tips - eyes, amount)
                fixed[idx[k]] = True
    return fixed


def by_packet(cells, fixed):
    """The serialized key is the original packet and zero-based row, never a draw bin."""
    at = 0
    table = {}
    for cell in cells:
        name = cell["file"]
        selected = np.flatnonzero(fixed[at : at + cell["n"]])
        if len(selected):
            _require(name not in table, "Repeated held packet")
            table[name] = selected.tolist()
        at += cell["n"]
    _require(at == len(fixed), "Incomplete wind packet set")
    return table


def module(table, counts):
    _require(
        sum(map(len, table.values())) == sum(counts.values()), "Incomplete hold mask"
    )
    entries = []
    for packet_name, index in table.items():
        _require(
            re.fullmatch(r"[a-f0-9]{64}\.bin", packet_name)
            and index == sorted(set(index))
            and all(type(i) is int and i >= 0 for i in index),
            "Unknown packet or duplicate wind row",
        )
        entries.append(
            f'  ["{packet_name}",new Set({json.dumps(index, separators=(",", ":"))})],'
        )
    return (
        "// Fixed road silhouettes on all three LODs. See docs/SKY_WIND.md.\n"
        "// Keys are SHA-256 addressed Touge packets. Rows are zero-based before binning.\n"
        f"// Baked from V7 strict ({counts['proposal']:,}) plus optional V9 ({counts['habitat']:,}). Camera-independent.\n"
        "export const windPins=new Map([\n" + "\n".join(entries) + "\n]);\n"
    )


def lab_shapes(web, kit):
    """Recover optional demo shapes using exactly the loader's model order."""
    variants = {}
    for key in ("edge", "broad", "bamboo"):
        data = json.loads((web / f"lab-{key}.json").read_bytes())
        shapes = json.loads(packet(web, data["lod"]))
        _require(len(shapes) == 2, "Expected a bamboo and a coppice")
        variants[key] = (
            dict(zip((24, 25), shapes)),
            json.loads(packet(web, data["holds"])),
            data["lod"]["file"],
        )
    # The near tuft is procedural. Evaluate the same local JS geometry, with
    # no renderer or browser. The one mesh occupies each of three source bins.
    code = """
        import {bladeTuft} from './site/sky-blades.mjs';
        import fs from 'node:fs';
        const {vertices,indices}=bladeTuft(JSON.parse(fs.readFileSync(0,'utf8')));
        const pos=[],uv=[];
        for(let i=0;i<vertices.length;i+=6){
          pos.push(vertices.slice(i,i+3).map(x=>100*x));
          uv.push(vertices.slice(i+3,i+5));
        }
        process.stdout.write(JSON.stringify({pos,uv,indices}));
    """
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", code],
        input=json.dumps(kit[26][0]).encode(),
        capture_output=True,
        check=True,
    ).stdout
    variants["tuft"] = (
        {26: [json.loads(raw)] * 3},
        {},
        hashlib.sha256(raw).hexdigest(),
    )
    return variants


def lab_check(key, variants, cells, rows, bounds, rays, hits, fixed, up):
    """Audit each replacement only where it is actually eligible to render."""
    summary = {}
    for name, (models, held, digest) in variants.items():
        if name == "tuft" and key != "proposal":
            continue
        visible = np.isin(rows["model"], list(models))
        at = 0
        for cell in cells:
            n = cell["n"]
            ids = held.get(cell["file"], [])
            _require(
                ids == sorted(set(ids)) and all(0 <= i < n for i in ids),
                "Invalid hedge hold",
            )
            if ids:
                visible[at + np.array(ids)] = False
            at += n
        selected = hits[visible[hits[:, 1]]]
        if name == "tuft":
            distance = np.linalg.norm(
                rows["xyz"][selected[:, 1]].astype(float)
                + [0, 0, up]
                - rays[selected[:, 0], 0],
                axis=1,
            )
            selected = selected[distance < 12.01]
        count = check_sizes(rows[visible], bounds[visible], models, up)
        risky = hold(rows, models, rays, selected, up)
        _require(not np.any(risky & ~fixed), f"Additional {name} wind holds required")
        summary[name] = {
            "shape": digest,
            "eligible": int(visible.sum()),
            "checkedCorners": count,
            "volumeContacts": len(selected),
            "fixedContacts": int(risky.sum()),
        }
    return summary


def build(web: Path, output: Path, profile, *, rebuild=True, lab=False):
    data = (web / "index.json").read_bytes()
    _require(
        hashlib.sha256(data).hexdigest() == profile["index"],
        "Changed wind registration",
    )
    meta = json.loads(data)
    _require(
        meta["frame"] == atlas.FRAME
        and meta["mesh"] == atlas.MESH
        and meta["ticket"] == atlas.TICKET
        and meta["stride"] == INSTANCE.itemsize,
        "Unexpected coordinate frame or packet format",
    )
    up = meta["origin"][2]
    output.mkdir(parents=True, exist_ok=True)
    rays, total = endpoints(output / "probe", profile, rebuild)
    kit = (
        json.loads(packet(web, meta["lod"]))
        + [None] * 16
        + json.loads(packet(web, meta["hedges"]["lod"]))
        + json.loads(packet(web, meta["mats"]["lod"]))
    )
    tables = {}
    variants = lab_shapes(web, kit) if lab else {}
    results = {"id": meta["id"], "rays": total, "clear": len(rays), "layers": {}}
    for key, (label, raw_hash, bound_hash) in profile["layers"].items():
        home = src.ROOT / label
        _require(
            sha(home / "declared.bin") == raw_hash
            and sha(home / "bounds.bin") == bound_hash,
            "Wind audit envelopes changed",
        )
        raw = np.fromfile(home / "declared.bin", "<f8").reshape(-1, 5)
        measured = np.fromfile(home / "bounds.bin", "<f8").reshape(-1, 5)
        cells = meta[key]["cells"]
        rows = np.concatenate([np.frombuffer(packet(web, c), INSTANCE) for c in cells])
        bounds = register(rows, raw, measured, up)
        del raw, measured
        vertices = check_sizes(rows, bounds, kit, up)
        hits = broad_phase(rays, bounds)
        fixed = hold(rows, kit, rays, hits, up)
        tables[key] = by_packet(cells, fixed)
        stock = (rows["model"] >= 8) & (rows["model"] < 24)
        results["layers"][key] = {
            "roots": len(rows),
            "cardVertices": vertices,
            "volumeContacts": len(hits),
            "fixed": int(fixed.sum()),
            "fixedStock": int((fixed & stock).sum()),
        }
        if lab:
            results["layers"][key]["lab"] = lab_check(
                key, variants, cells, rows, bounds, rays, hits, fixed, up
            )
        print(key, results["layers"][key], flush=True)
    table = {}
    for layer in ("habitat", "proposal"):
        _require(
            not table.keys() & tables[layer].keys(), "Held packet shared by proposals"
        )
        table.update(tables[layer])
    result = module(table, {k: r["fixed"] for k, r in results["layers"].items()})
    target = output / "sky-wind-pins.mjs"
    target.write_bytes(result.encode("utf8"))
    results["packets"] = len(table)
    results["sha256"] = sha(target)
    (output / "summary.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reuse-rays",
        action="store_true",
        help="Reuse exactly registered lab endpoints.",
    )
    parser.add_argument(
        "--check", action="store_true", help="Compare with the checked-in mask."
    )
    parser.add_argument(
        "--lab", action="store_true", help="Also check optional shrub and blade meshes."
    )
    args = parser.parse_args()
    result = build(WEB, LAB, PROFILE, rebuild=not args.reuse_rays, lab=args.lab)
    if args.check:
        _require(
            result.read_text(encoding="utf8")
            == Path("site/sky-wind-pins.mjs").read_text(encoding="utf8"),
            "The published preview mask differs from this private replay",
        )
    print(result, sha(result))


if __name__ == "__main__":
    main()
