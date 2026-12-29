"""Optional display-only welded turf and isolated island setback finish."""

import hashlib
import itertools
import json
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import approach_paint, gutter_builder, island
from touge import project, survey
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
LAYER = "touge_island_finish"
MANIFEST = LAYER + ".json"
TIN = LAYER + ".bin"
SECTION = "terrain:lining_touge_island_setback"
GRASS = "render/touge_island_grass.dds"
KERB = "render/touge_island_kerb.dds"
WARNING = (
    "Display-only setback material and trimmed grass. No additional surveyed asphalt. "
    "The uncertain wedge and road-edge slivers remain ground."
)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _digest(triangles):
    # Compare positions and winding even when unrelated faces were renumbered.
    return _sha(
        b"".join(sorted(t.tobytes() for t in np.asarray(triangles, dtype="<f4")))
    )


def _read(path):
    return json.loads(path.read_bytes())


def _review(stage):
    root = ROOT / "routes"
    name = stage["id"]
    _require(re.fullmatch(r"[\w-]+", name), "Invalid island finish project")
    source = root / (name + ".island.toml")
    settings = root / (name + ".island-finish.toml")
    cfg = tomllib.loads(settings.read_text("utf8"))
    data = tomllib.loads(source.read_text("utf8"))
    _require(re.fullmatch(r"[\w-]+", cfg["guide"]), "Invalid island finish guide")
    guide = root / (cfg["guide"] + ".geojson")
    meta = stage["validation"]["island"]
    _require(
        cfg["stage"] == name
        and meta["enabled"] is True
        and meta["collision"] is False
        and project.sha(source) == cfg["island_sha256"] == meta["source_sha256"]
        and project.sha(guide) == cfg["guide_sha256"]
        and island.strip_digest(stage["objects"])
        == meta["strip_sha256"]
        == cfg["strip_sha256"]
        and cfg["credit"].strip(),
        "Unregistered island finish or altered source geometry",
    )
    anchor, basis = island.frame(guide, data, stage["coordinates"]["origin"])
    rim, installed = island.outline(data)
    _require(
        np.allclose(
            island.world(rim, anchor, basis), meta["rim_x_y_z"], atol=1e-6, rtol=0
        )
        and set(meta["supports"]) == set(data["supports"]),
        "Displaced island or missing signs",
    )
    return cfg, data, installed, anchor, basis, project.sha(settings)


def _profile(plan, installed, cfg):
    """Split both incident courses at their common endpoints and falloff knots."""
    courses = list(island.courses(plan, installed))
    rows = [np.round(line[:, 0], 9) for _, line, _, _ in courses]
    last = courses[-1]
    levels = np.round([r[1][0, 1] for r in courses] + [last[1][0, 1] + last[2][1]], 9)
    lo, hi = cfg["course_range_m"]
    a, b = cfg["inset_range_m"]
    _require(
        0 < cfg["tuck_m"] <= 0.025
        and 0 < lo < hi < installed.bounds[3]
        and 0.19 < a < b <= 0.40
        and np.min(abs(levels - hi)) < 1e-7,
        "Unreviewed turf adjustment",
    )
    curves = [
        installed.buffer(-offset, join_style="mitre").boundary for offset in (a, b)
    ]
    x0, _, x1, _ = installed.bounds

    def cuts(v):
        if v > hi + 1e-7:
            return np.empty(0)
        line = sh.LineString([[x0 - 1, v], [x1 + 1, v]])
        return np.unique(
            np.round(sh.get_coordinates(sh.intersection(curves, line))[:, 0], 9)
        )

    knots = [cuts(v) for v in levels]
    points = {}
    faces = []

    def key(u, v):
        return points.setdefault((u, v), len(points))

    def stations(i, j, left, right):
        row = rows[j] if 0 <= j < len(rows) else np.empty(0)
        q = knots[i + (j > i)]
        # A near-coincident transition never moves an existing edge.
        q = q[np.min(abs(q[:, None] - np.r_[rows[i], row]), axis=1) > 0.006]
        shared = np.r_[row, q]
        return np.unique(np.r_[left, shared[(shared > left) & (shared < right)], right])

    for i, row in enumerate(rows):
        for left, right in itertools.pairwise(row):
            low = stations(i, i - 1, left, right)
            high = stations(i, i + 1, left, right)
            j = k = 0
            while j < len(low) - 1 or k < len(high) - 1:
                p = key(low[j], levels[i])
                q = key(high[k], levels[i + 1])
                if k == len(high) - 1 or (
                    j < len(low) - 1 and low[j + 1] <= high[k + 1]
                ):
                    j += 1
                    faces.append([p, key(low[j], levels[i]), q])
                else:
                    k += 1
                    faces.append([p, key(high[k], levels[i + 1]), q])
    uv = np.asarray(list(points))
    t = np.asarray(faces, dtype="<u4")
    extent = sh.union_all(
        [sh.box(*line[0, :2], *(line[-1] + d)[:2]) for _, line, d, _ in courses]
    )
    edge = np.stack([t, np.roll(t, -1, axis=1)], axis=-1).reshape(-1, 2)
    _, idx, n = np.unique(
        np.sort(edge, axis=1), axis=0, return_index=True, return_counts=True
    )
    rim = edge[idx[n == 1]]
    boundary = sh.multilinestrings(uv[rim])
    _require(
        n.max() == 2
        and len(uv) - len(idx) + len(t) == 1
        and len(t) == cfg["top_triangles"]
        and len(rim) == cfg["border_edges"]
        and sh.hausdorff_distance(extent.boundary, boundary) < 1e-7
        and abs(boundary.length - extent.length) < 1e-6
        and np.all(np.linalg.det(uv[t][:, 1:] - uv[t][:, :1]) > 0),
        "Open or displaced turf course",
    )
    inset = sh.distance(sh.points(uv), installed.boundary)
    drop = (
        cfg["tuck_m"]
        * np.interp(uv[:, 1], [lo, hi], [1, 0])
        * np.interp(inset, [a, b], [1, 0])
    )
    surface = np.c_[uv, island.fill_z(plan, uv) - drop]
    inv = np.unique(rim)
    _require(
        len(inv) == len(rim) and np.max(drop) <= cfg["tuck_m"], "Broken turf border"
    )
    under = np.searchsorted(inv, rim) + len(surface)
    sides = np.vstack(
        [
            np.c_[rim[:, 1], rim[:, 0], under[:, 0]],
            np.c_[rim[:, 1], under[:, 0], under[:, 1]],
        ]
    )
    whole = np.vstack([surface, surface[inv] - [0.0, 0.0, 0.16]])
    # Local metre scale. An independent bottom V avoids collapsed skirt UVs.
    tex = whole[:, :2] / 1.50
    tex[len(surface) :, 1] += 0.16 / 1.50
    return whole, tex, np.vstack([t, sides]).astype("<u4"), len(t), extent


def _closed(xy, t):
    tri = xy[t].astype(float)
    polys = sh.polygons(tri)
    _require(
        np.min(np.linalg.det(tri[:, 1:] - tri[:, :1])) > 1e-8
        and sh.coverage_is_valid(polys),
        "Folded or nonconforming turf",
    )
    shell = sh.coverage_union_all(polys)
    _require(
        shell.is_valid and shell.geom_type == "Polygon" and not shell.interiors,
        "Cracked turf",
    )
    return shell


def _height(q, p):
    a, b, c = q[:, 0], q[:, 1], q[:, -1]
    n = np.cross(b - a, c - a)
    _require(np.all(abs(n[:, 2]) > 1e-12), "Degenerate turf profile")
    return a[:, 2] - ((p - a[:, :2]) * n[:, :2]).sum(1) / n[:, 2]


def _clear(plan, installed, cfg, tri):
    caps = []
    for role, p, d, _ in island.geometry(plan):
        if role == "kerb" and d[2] > -0.09:
            caps.append(np.array([p[0], p[1], p[1] + d, p[0] + d]))
    k = np.asarray(caps)
    kp = sh.polygons(k[:, :, :2])
    gp = sh.polygons(tri[:, :, :2])
    a, b = sh.STRtree(kp).query(gp, predicate="intersects")
    # Retain the exposed 19 cm cap. Concealed inside returns extend farther.
    zone = installed.difference(
        installed.buffer(-0.19, join_style="mitre")
    ).intersection(
        sh.box(
            cfg["review_u_min_m"],
            installed.bounds[1] - 1,
            installed.bounds[2] + 1,
            cfg["review_v_max_m"],
        )
    )
    hit = sh.intersection(sh.intersection(gp[a], kp[b]), zone)
    xy, index = sh.get_coordinates(hit, return_index=True)
    _require(len(xy) > 0, "Empty turf lip check")
    gap = _height(k[b[index]], xy) - _height(tri[a[index]], xy)
    _require(gap.min() > 0.002, "Turf through reviewed kerb cap")
    return float(gap.min())


def _geometry(plan, installed, cfg, anchor, basis, supports):
    xyz, tex, faces, count, extent = _profile(plan, installed, cfg)
    world = island.world(xyz, anchor, basis).astype("<f4")
    top = faces[:count]
    shell = _closed(world[:, ::2] * [1, -1], top)
    local = (world[:, ::2].astype(float) - anchor) @ basis.T
    tri = np.c_[local, world[:, 1]][top]
    _require(abs(shell.area - extent.area) < 0.005, "Island turf footprint moved")
    gap = _clear(plan, installed, cfg, tri)
    anchors = np.vstack([i["supports_xz"] for i in supports.values()])
    xy = (anchors - anchor) @ basis.T
    i, j = sh.STRtree(sh.polygons(tri[:, :, :2])).query(
        sh.points(xy), predicate="intersects"
    )
    _require(
        len(np.unique(i)) == len(xy) > 0
        and np.allclose(
            _height(tri[j], xy[i]), island.fill_z(plan, xy[i]), atol=0.0001, rtol=0
        ),
        "Moved island sign base",
    )
    return world, tex.astype("<f4"), faces, count, gap


def _setback(v, f, protected, groups, plan, installed, cfg, anchor, basis):
    """Only undecided ground fully inside the historical survey and crossing the installed rim."""
    original = sh.Polygon(np.asarray(plan["rim"])[:, :2])
    area = (v[:, ::2].astype(float) - anchor) @ basis.T
    near = np.all(
        (area >= np.asarray(original.bounds[:2]) - 1)
        & (area <= np.asarray(original.bounds[2:]) + 1),
        axis=1,
    )
    kept = np.concatenate(protected)
    _require(
        kept.size
        and len(np.unique(kept)) == len(kept)
        and kept.min() >= 0
        and kept.max() < len(f),
        "Invalid protected island materials",
    )
    for role in ("unresolved", "rim"):
        ids = groups[role]["faces"]
        _require(
            not np.isin(ids, kept).any()
            and _digest(v[f[ids]]) == cfg[role + "_sha256"],
            "Altered unresolved island margin",
        )
    exclude = np.r_[
        kept, *[np.asarray(group["faces"], int) for group in groups.values()]
    ]
    idx = np.setdiff1d(np.flatnonzero(near[f].all(1)), exclude)
    polys = sh.polygons(area[f[idx]])
    use = (
        sh.covers(original, polys)
        & sh.intersects(installed, polys)
        & ~sh.covers(installed, polys)
    )
    ids = idx[use]
    flat = sh.union_all(polys[use])
    _require(
        len(ids) == cfg["faces"] > 0
        and _digest(v[f[ids]]) == cfg["setback_sha256"]
        and original.covers(flat)
        and flat.is_valid
        and flat.difference(installed).area > 0,
        "Changed or unregistered island setback",
    )
    return ids, round(flat.difference(installed).area, 6), len(f) - len(kept)


def _reviewed_groups(apron):
    """Keep accepted and held road decisions out of the visual-only treatment."""
    groups = dict(apron["branch_review"]["groups"])
    if "slip_review" in apron:
        for index, section in enumerate(apron["slip_review"]["sections"]):
            for role, block in section["groups"].items():
                groups[f"access_{index}_{role}"] = block
    return groups


def _plan(stage_dir):
    stage = _read(stage_dir / "stage.json")
    render = stage_dir / "render"
    cfg, data, shape, anchor, basis, stamp = _review(stage)
    meta = stage["validation"]["island"]
    src = _read(render / "touge_apron.json")
    approach = (render / approach_paint.SURFACE).is_file()
    _require(
        approach == (render / "touge_approach_paint.json").is_file(),
        "Incomplete approach register",
    )
    if approach:
        arrays = approach_paint.read_surface(stage_dir)
        surface = approach_paint.SURFACE
    else:
        arrays = gutter_builder.read_surface(stage_dir)
        surface = gutter_builder.SURFACE
    v, f, *masks = arrays
    ids, visible, ground = _setback(
        v, f, masks, _reviewed_groups(src), data, shape, cfg, anchor, basis
    )
    world, tex, t, count, gap = _geometry(
        data, shape, cfg, anchor, basis, meta["supports"]
    )
    binary = np.c_[world, tex].astype("<f4").tobytes() + t.tobytes()
    info = {
        "stage": stage["id"],
        "settings_sha256": stamp,
        "stage_sha256": project.sha(stage_dir / "stage.json"),
        "collision_sha256": project.sha(stage_dir / "collision.glb"),
        "surface_sha256": project.sha(render / surface),
        "strip_sha256": meta["strip_sha256"],
        "apron_sha256": project.sha(render / "touge_apron.json"),
        "gutter_sha256": project.sha(render / "touge_gutter.json"),
        "approach_sha256": project.sha(render / "touge_approach_paint.json")
        if approach
        else None,
        "kerb_sha256": project.sha(stage_dir / KERB),
        "grass_sha256": project.sha(stage_dir / GRASS),
        "binary_sha256": _sha(binary),
        "collision_changed": False,
        "input_grass": meta["triangles"]["grass"],
        "grass": 2 * len(t),
        "vertices": len(world),
        "top": count,
        "faces": ids.tolist(),
        "setback": len(ids),
        "input_ground": ground,
        "ground": ground - len(ids),
        "max_drop_m": cfg["tuck_m"],
        "exposed_setback_m2": visible,
        "min_cap_clearance_m": round(gap, 6),
        "warning": WARNING,
        "credit": cfg["credit"],
    }
    return info, binary, (world, tex, t), v[f[ids]]


def prepare(stage_dir):
    render = stage_dir / "render"
    info, binary, *_ = _plan(stage_dir)
    _require(
        not (render / TIN).exists() and not (render / MANIFEST).exists(),
        "Repeated island finish",
    )
    with TemporaryDirectory(dir=render) as tmp:
        (Path(tmp) / TIN).write_bytes(binary)
        survey.write_json(Path(tmp) / MANIFEST, info)
        (Path(tmp) / TIN).replace(render / TIN)
        (Path(tmp) / MANIFEST).replace(render / MANIFEST)
    return {**info, "sha256": project.sha(render / MANIFEST)}


def replay(stage_dir):
    render = stage_dir / "render"
    info, binary, mesh, setback = _plan(stage_dir)
    _require(
        info == _read(render / MANIFEST) and (render / TIN).read_bytes() == binary,
        "Stale island finish",
    )
    return {**info, "sha256": project.sha(render / MANIFEST)}, mesh, setback


def _balance(info, visuals):
    row = visuals.get(LAYER, {})
    sections = visuals["sections"]
    objects = visuals["objects"]
    _require(
        all(
            row.get(k) == info[k]
            for k in (
                "sha256",
                "binary_sha256",
                "surface_sha256",
                "input_grass",
                "grass",
                "setback",
                "input_ground",
                "ground",
            )
        )
        and row.get("collision_changed") is False
        and row["ground"] + row["setback"] == row["input_ground"]
        and objects.get("strip:" + GRASS)
        == f"{info['grass']} triangles, {GRASS} through a MIC"
        and sections.count(SECTION) == 1
        and len(visuals["materials"]) == len(sections)
        and visuals["materials"][sections.index(SECTION)]
        == "MI_strip_touge_island_kerb",
        "Missing or miscounted island finish",
    )


def verify(stage_dir, report):
    from integrations import flank_paint

    info, (v, _, f), setback = replay(stage_dir)
    _require(info["stage"] == report["stage"], "Wrong island finish stage")
    _balance(info, report["cell"]["visuals"])
    checks = flank_paint.check_placement(v, f[: info["top"]], report["placement"])
    # Validate the fine infill using a shared position index as well.
    p, idx = np.unique(setback.reshape(-1, 3), axis=0, return_inverse=True)
    flank_paint.check_placement(p, idx.reshape(-1, 3), report["placement"])
    return {
        **{
            k: info[k]
            for k in (
                "sha256",
                "input_grass",
                "grass",
                "setback",
                "max_drop_m",
                "min_cap_clearance_m",
                "exposed_setback_m2",
                "warning",
            )
        },
        **checks,
    }


def preview_mesh(mesh, z0):
    from integrations import stage_preview

    v, tex, t = mesh
    xyz = stage_preview.local(v, z0)
    return (
        np.vstack([xyz, xyz]),
        np.vstack([t, t[:, ::-1] + len(v)]),
        np.vstack([tex, tex]),
    )


def adapt(text, info):
    """Patch a private builder after the final terrain and approach partitions."""
    _require(
        info["collision_changed"] is False
        and all(
            type(info[k]) is int and 0 < info[k] < 2**28
            for k in (
                "input_grass",
                "grass",
                "vertices",
                "top",
                "setback",
                "ground",
                "input_ground",
            )
        )
        and info["ground"] + info["setback"] == info["input_ground"]
        and info["grass"] % 2 == 0
        and 2 * info["top"] < info["grass"]
        and all(
            re.fullmatch("[0-9a-f]{64}", info[k])
            for k in (
                "sha256",
                "surface_sha256",
                "binary_sha256",
                "stage_sha256",
                "grass_sha256",
                "kerb_sha256",
            )
        ),
        "Invalid island finish registration",
    )
    painted = bool(info["approach_sha256"])
    ground = "approachGround" if painted else "gutterGround"
    glb = f"var glb = new Glb({ground});"
    mapping = "if (gutterMap != null) Array.Fill(gutterMap, -1);"
    choose = "else target = pave ? apron : originalTarget;"
    normals = (
        "new[] { terrain, road, apron, gutter"
        + (", approach" if painted else "")
        + " }"
    )
    strips = 'AddStripSections(ir, objSecs, sections, mats, sectionNames, dr2, MatPath, Mat("object_materials", "concrete"), objRep);'
    _require(
        LAYER not in text
        and all(text.count(s) == 1 for s in (glb, mapping, choose, normals, strips))
        and text.index(glb)
        < text.index(mapping)
        < text.index(choose)
        < text.index(normals)
        < text.index(strips)
        and f'ApronHash({ground}) != "{info["surface_sha256"]}"' in text,
        "Missing, repeated or stale island finish insertion",
    )
    source = f'''var islandFile = Path.Combine(ir.Dir, "render", "{MANIFEST}");
        var islandTin = Path.Combine(ir.Dir, "render", "{TIN}");
        if (ApronHash(islandFile) != "{info["sha256"]}"
            || ApronHash(islandTin) != "{info["binary_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "{GRASS}")) != "{info["grass_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "{KERB}")) != "{info["kerb_sha256"]}")
            throw new InvalidDataException("Unverified island finish");
        var islandFaces = JsonNode.Parse(File.ReadAllText(islandFile))!["faces"]!
            .AsArray().Select(item => item!.GetValue<int>()).ToHashSet();
        var islandSetback = new ProcMesh.Section();
        '''
    maps = """
            var islandMap = apronMap == null ? null : new int[nv];
            if (islandMap != null) Array.Fill(islandMap, -1);"""
    transfer = """else if (islandMap != null && islandFaces.Remove(t / 3))
                    {
                        if (pave || originalTarget != terrain)
                            throw new InvalidDataException("Island finish crosses a registered surface");
                        map = islandMap;
                        target = islandSetback;
                    }
                    """
    replacement = f'''const string grassKey = "strip:{GRASS}";
            if (islandFaces.Count != 0 || islandSetback.Idx.Count != {info["setback"] * 3}
                || objSecs[grassKey].Idx.Count != {info["input_grass"] * 3})
                throw new InvalidDataException("Unexpected island source count");
            var islandGrass = new ProcMesh.Section();
            const int islandVertices = {info["vertices"]};
            using (var bin = new BinaryReader(File.OpenRead(islandTin)))
            {{
                for (var j = 0; j < islandVertices; ++j)
                {{
                    var p = pl.ToPhysics(bin.ReadSingle(), bin.ReadSingle(), bin.ReadSingle());
                    islandGrass.Pos.Add(PhysToUe(p.X, p.Y, p.Z));
                    islandGrass.Nrm.Add(Vector3.Zero);
                    islandGrass.Uv.Add(new Vector2(bin.ReadSingle(), bin.ReadSingle()));
                }}
                for (var j = 0; j < {info["grass"] // 2}; ++j)
                {{
                    int ia = bin.ReadInt32(), ib = bin.ReadInt32(), ic = bin.ReadInt32();
                    var normal = Vector3.Cross(islandGrass.Pos[ic]-islandGrass.Pos[ia],
                        islandGrass.Pos[ib]-islandGrass.Pos[ia]);
                    if (!(normal.LengthSquared() > 0) || (j < {info["top"]} && !(normal.Z > 0)))
                        throw new InvalidDataException("Collapsed or inverted island face");
                    foreach (var id in new[] {{ia, ib, ic}})
                    {{
                        islandGrass.Nrm[id] += normal;
                        islandGrass.Idx.Add((uint)id);
                    }}
                }}
                if (bin.BaseStream.Position != bin.BaseStream.Length)
                    throw new InvalidDataException("Unexpected island payload");
            }}
            // Separate back normals prevent cancellation across the two-sided shell.
            for (int j = 0; j < islandVertices; ++j)
            {{
                var n = islandGrass.Nrm[j];
                if (!(n.LengthSquared() > 0)) throw new InvalidDataException("Unreferenced island vertex");
                n = Vector3.Normalize(n);
                islandGrass.Nrm[j] = n;
                islandGrass.Nrm.Add(-n);
                islandGrass.Pos.Add(islandGrass.Pos[j]);
                islandGrass.Uv.Add(islandGrass.Uv[j]);
            }}
            for (int j = 0; j < {info["grass"] * 3 // 2}; j += 3)
            {{
                islandGrass.Idx.Add(islandGrass.Idx[j+2] + islandVertices);
                islandGrass.Idx.Add(islandGrass.Idx[j+1] + islandVertices);
                islandGrass.Idx.Add(islandGrass.Idx[j] + islandVertices);
            }}
            int total = objRep["triangles"]!.GetValue<int>();
            objRep["triangles"] = total - {info["input_grass"]} + islandGrass.Idx.Count / 3;
            objSecs[grassKey] = islandGrass;
            {strips}
            int kerbSlot = sections.IndexOf(objSecs["strip:{KERB}"]);
            sections.Add(islandSetback);
            mats.Add(mats[kerbSlot]);
            sectionNames.Add("{SECTION}");
            r["{LAYER}"] = new JsonObject
            {{
                ["sha256"] = "{info["sha256"]}", ["binary_sha256"] = "{info["binary_sha256"]}",
                ["surface_sha256"] = "{info["surface_sha256"]}", ["collision_changed"] = false,
                ["input_grass"] = {info["input_grass"]}, ["grass"] = islandGrass.Idx.Count / 3,
                ["input_ground"] = {info["input_ground"]}, ["ground"] = islandRemaining,
                ["setback"] = islandSetback.Idx.Count / 3
            }};'''
    check = 'if (opt.Ground == "render") (terrain, r["ground"])'
    _require(text.count(check) == 1, "Missing island source count check")
    guard = f"""int islandRemaining = terrain.Idx.Count / 3;
        if (islandRemaining != {info["ground"]})
            throw new InvalidDataException("Lost island ground triangles");
        """
    return (
        text.replace(glb, source + glb)
        .replace(mapping, mapping + maps)
        .replace(choose, transfer + choose)
        .replace(check, guard + check)
        .replace(normals, normals[:-2] + ", islandSetback }")
        .replace(strips, replacement)
    )


def patch(path: Path, info):
    path.write_text(adapt(path.read_text("utf8"), info), encoding="utf8")


def registration(stage_dir, visuals):
    """Quick receipt check for the parent inventory. Full geometric replay is separate."""
    render = stage_dir / "render"
    path = render / MANIFEST
    info = {**_read(path), "sha256": project.sha(path)}
    _require(
        info["binary_sha256"] == project.sha(render / TIN)
        and info["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and info["collision_sha256"] == project.sha(stage_dir / "collision.glb")
        and info["surface_sha256"]
        == project.sha(
            render
            / (
                approach_paint.SURFACE
                if info["approach_sha256"]
                else gutter_builder.SURFACE
            )
        )
        and info["grass_sha256"] == project.sha(stage_dir / GRASS)
        and info["kerb_sha256"] == project.sha(stage_dir / KERB)
        and info["apron_sha256"] == project.sha(render / "touge_apron.json")
        and info["gutter_sha256"] == project.sha(render / "touge_gutter.json")
        and info["approach_sha256"]
        == (
            project.sha(render / "touge_approach_paint.json")
            if (render / "touge_approach_paint.json").is_file()
            else None
        )
        and bool(info["approach_sha256"]) == (render / approach_paint.SURFACE).is_file()
        and info["collision_changed"] is False,
        "Stale island finish material or input",
    )
    _balance(info, visuals)
    return info
