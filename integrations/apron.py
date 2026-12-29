"""Draw reviewed side paving using exact terrain faces. Never edit collision."""

import json
import re
import struct
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import marker_builder
from touge import acr, aprons, project, survey, terrain_ir
from touge.acr import _require
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
LAYER = "touge_apron"
SURFACE = "touge_apron_surface.glb"
SECTION = "terrain:lining_" + LAYER
ACCEPT = ("supported", "shadow", "roof_estimate")


def glb(path):
    raw = path.read_bytes()
    magic, version, total, n, kind = struct.unpack_from("<4sIII4s", raw)
    _require(
        (magic, version, total, kind) == (b"glTF", 2, len(raw), b"JSON")
        and struct.unpack_from("<I4s", raw, 20 + n) == (len(raw) - 28 - n, b"BIN\0"),
        "Invalid surface GLB",
    )
    return json.loads(raw[20 : 20 + n]), memoryview(raw)[28 + n :]


def surface(stage_dir, stage):
    """Load the displayed terrain, independently of the physics surface."""
    path = stage_dir / "render/touge_surface.glb"
    compact = path.exists()
    meta = stage["validation"]
    collision = project.sha(stage_dir / "collision.glb")
    if compact:
        info = json.loads(path.with_suffix(".json").read_bytes())
        digest = project.sha(path)
        _require(
            info["collision_sha256"] == collision
            and info["visual_sha256"] == digest
            and info["open_interior_edges"] == 0
            and info["max_shared_gap_m"] == 0,
            "Unverified visual surface",
        )
        rows = info["road"]["retained_rows"]
    else:
        path = stage_dir / "collision.glb"
        digest = collision
        rows = meta["gate_rows"][-1] + 1
    layout, data = glb(path)
    road, _ = terrain_ir._arrays(layout, data, 0, acr.CODE)
    ground, faces = terrain_ir._arrays(layout, data, 1, terrain_ir.GRASS)
    grid = road[: rows * meta["columns"]].reshape(rows, meta["columns"], 3)
    edge = perimeter(grid)
    _require(np.array_equal(ground[: len(edge)], edge), "Detached visual terrain")
    if not compact:
        _require(
            acr._position_digest(grid) == meta["position_sha256"]
            and acr._position_digest(ground) == meta["terrain"]["position_sha256"],
            "Stale collision surface",
        )
    return (
        ground,
        faces,
        grid,
        {
            "surface": path.name,
            "surface_sha256": digest,
            "collision_sha256": collision,
            "source_faces": len(faces),
        },
    )


def write_surface(path, target, points, faces):
    """Repack only the two GRS+ buffers. Preserve road and paint verbatim."""
    doc, data = glb(path)
    land = doc["meshes"][0]["primitives"][1]
    buffers = []
    for v in doc["bufferViews"]:
        start = v.get("byteOffset", 0)
        buffers.append(data[start : start + v["byteLength"]])
    for idx, arr in (
        (land["indices"], faces.reshape(-1, 1)),
        (land["attributes"]["POSITION"], points),
    ):
        acc = doc["accessors"][idx]
        acc.update(count=len(arr), **terrain_ir._bounds(arr))
        buffers[acc["bufferView"]] = memoryview(np.ascontiguousarray(arr)).cast("B")
    pos = 0
    for v, array in zip(doc["bufferViews"], buffers, strict=True):
        v.update(byteOffset=pos, byteLength=len(array))
        pos += len(array)
    doc["buffers"][0]["byteLength"] = pos
    header = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    header += b" " * (-len(header) % 4)
    with target.open("xb") as stream:
        stream.write(
            struct.pack(
                "<4sIII4s", b"glTF", 2, 28 + pos + len(header), len(header), b"JSON"
            )
        )
        stream.write(header)
        stream.write(struct.pack("<I4s", pos, b"BIN\0"))
        for item in buffers:
            stream.write(item)
    verify, payload = glb(target)
    for idx, (before, after) in enumerate(
        zip(doc["bufferViews"], verify["bufferViews"], strict=True)
    ):
        start = after["byteOffset"]
        _require(
            before == after
            and buffers[idx] == payload[start : start + after["byteLength"]],
            "Changed surface payload",
        )


def refined(stage_dir, stage, source, target):
    points, faces, grid, base = surface(stage_dir, stage)
    _, _, areas = aprons.outlines(source)
    origin = stage["coordinates"]["origin"]
    shift = np.array([origin["easting"], origin["northing"]])
    outlines = []
    for area in areas:
        split = sh.union_all([c for _, c in area["cuts"]])
        border = area["bounds"].difference(split).boundary
        outlines.append(sh.transform(border, lambda xy: (xy - shift) * [1, -1]))
    outer = stage["validation"]["terrain"]["outer_count"]
    rim = len(perimeter(grid))
    v, f, stats = aprons.refine(points, faces, rim + outer, outlines)
    _require(np.array_equal(points, v[: len(points)]), "Apron moved source vertices")
    path = (
        stage_dir
        / ("render" if base["surface"] != "collision.glb" else "")
        / base["surface"]
    )
    write_surface(path, target, v, f)
    result, indices = terrain_ir._arrays(*glb(target), 1, terrain_ir.GRASS)
    _require(
        np.array_equal(result, v) and np.array_equal(f, indices), "Stale apron geometry"
    )
    shared, attached = terrain_ir._check_tin(grid, result, indices, outer)
    stats.update(
        shared_edges=shared,
        attachment_edges=attached,
        open_interior_edges=0,
        max_shared_gap_m=0,
    )
    base.update(refinement=stats, refined_sha256=project.sha(target))
    return result, indices, rim, base


def obstacles(stage, scenery, points):
    """Reserve existing gutters, plinths, medians, posts, walls and rails."""
    obj = stage["objects"]
    templates = obj["templates"]
    # A canopy and its underside do not occupy the ground. Test both ends
    # of each sweep, retaining upright supports regardless of their top.
    terrain = cKDTree(points[:, [0, 2]])
    instances = []
    for i in obj["instances"]:
        strip = templates[i["template"]].get("acr_strip")
        if strip and strip["texture"].startswith("render/touge_plaza_"):
            t = i["transform"]
            rot = Rotation.from_quat(t["rotation"])
            a = rot.apply(strip["line"]) + t["position"]
            b = a + rot.apply([0, -strip["height_m"], 0])
            level = points[terrain.query(a[:, [0, 2]])[1], 1]
            if np.min(np.minimum(a[:, 1], b[:, 1]) - level) > 4.0:
                continue
        instances.append(i)
    projected = {**stage, "objects": {**obj, "instances": instances}}
    return sh.STRtree(list(marker_builder.obstacles(projected, scenery)))


def proposals(stage, survey_dir, source, points, faces, nedge, *, review=None):
    """Project the independent survey classification onto the chosen TIN."""
    raw = survey_dir / "scenery.geojson"
    _require(
        project.sha(raw) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale apron scenery",
    )
    blocks = obstacles(stage, json.loads(raw.read_bytes()), points)
    ref = stage["coordinates"]["origin"]
    offset = [ref["easting"], ref["northing"]]
    with np.load(survey_dir / "mesh.npz") as mesh:
        _require(
            ref["crs"] == "EPSG:6676" and np.array_equal(offset, mesh["origin"][:2]),
            "Unregistered apron origin",
        )
    vertices = points[:, [0, 2, 1]].astype(float) * [1, -1, 1] + [*offset, 0]
    channel = sh.Polygon(vertices[:nedge, :2])
    _require(channel.is_valid, "Invalid driving channel")
    sh.prepare(channel)
    path = survey_dir / "junctions/cloud.npz"
    with np.load(path) as cloud:
        p, cls = cloud["p"], cloud["cls"]
    line, at, areas = aprons.outlines(source)
    inventory = {}
    features = []
    runs = []
    chosen = []
    for area in areas:
        name = area["id"]

        def record(role, shape, name=name, **props):
            wgs = sh.transform(shape, survey.INV.transform, interleaved=False)
            features.append(
                {
                    "type": "Feature",
                    "properties": {"area": name, "role": role, **props},
                    "geometry": sh.geometry.mapping(wgs),
                }
            )

        record("review_boundary", area["bounds"], evidence=area["evidence"])
        for reason, exclusion in area["cuts"]:
            record("split_exclusion", exclusion, reason=reason)
        ids, shapes, status, splits = aprons.inspect(
            area, line, at, vertices, faces, p, cls, inventory
        )
        # Strictly terrain faces, with shared pavement edges allowed. Do
        # the obstruction queries in the original IR x,z coordinates.
        xz = sh.polygons(points[faces[ids]][:, :, [0, 2]])
        hits, _ = blocks.query(xz, predicate="dwithin", distance=0.02)
        status[hits] = "obstacle"
        measure = sh.area(shapes)
        accepted = np.flatnonzero(np.isin(status, ACCEPT))
        keep = aprons.connected(faces[ids[accepted]], measure[accepted])
        status[accepted[~keep]] = "isolated"
        selected = accepted[keep]
        if review is not None:
            review(name, ids, status, measure)
            selected = np.flatnonzero(np.isin(status, ACCEPT))
        _require(len(selected) > 0, f"No supported side pavement at {name}")
        _require(
            not sh.contains_xy(
                channel, *vertices[faces[ids[selected]], :2].mean(1).T
            ).any(),
            "Apron over driving channel",
        )
        for key in ACCEPT:
            if np.any(status == key):
                record(
                    "visual_proposal",
                    sh.coverage_union_all(shapes[status == key]),
                    evidence=key,
                    review=True,
                    driving_lane=False,
                )
        chosen.extend(ids[selected].tolist())
        runs.append(
            {
                "id": name,
                "triangles": len(selected),
                "m2": round(float(measure[selected].sum()), 2),
                "split_excluded": splits,
                "counts": dict(Counter(status.tolist())),
            }
        )
    _require(len(set(chosen)) == len(chosen) > 0, "Duplicate or empty apron")
    return (
        {
            "faces": sorted(chosen),
            "areas": runs,
            "tiles": inventory,
            "ground_sha256": project.sha(path),
            "settings_sha256": project.sha(source),
        },
        {
            "type": "FeatureCollection",
            "attribution": aprons.CREDIT,
            "features": features,
        },
    )


def texture():
    """Original seamless, slightly warm weathered pavement at 4 m repeat."""
    rng = np.random.default_rng(201912)
    base = rng.normal(size=(512, 512))
    grain = 8 * base
    for sigma, gain in [(1.8, 3.2), (7, 2.3), (34, 3.8)]:
        layer = gaussian_filter(base, sigma, mode="wrap")
        grain += gain * layer / layer.std()
    return np.clip(grain[:, :, None] + [103, 102, 98], 0, 255).astype("u1")


def preview(points, faces):
    """One standalone east/up/south mesh. It replaces the listed GRS+ faces."""
    import trimesh

    ids, mapping = np.unique(faces.ravel(), return_inverse=True)
    part = trimesh.Trimesh(points[ids], mapping.reshape(-1, 3), process=False)
    part.visual.vertex_colors = [103, 102, 98, 255]
    return part.export(file_type="glb")


def prepare(stage_dir: Path, survey: Path, *, align_edges=False):
    """Emit only independent render layers, bound to the prepared stage."""
    source = ROOT / "routes" / (survey.name + ".aprons.toml")
    if not source.is_file():
        _require(not align_edges, "Edge alignment requires reviewed aprons")
        return {"enabled": False}
    from acr_map_generator.export import dds

    stage = json.loads((stage_dir / "stage.json").read_bytes())
    _require(stage["id"] == survey.name, "Wrong apron project")
    render = stage_dir / "render"
    layer = render / LAYER
    with TemporaryDirectory(dir=render) as tmp:
        out = Path(tmp) / LAYER
        target = Path(tmp) / SURFACE
        points, faces, edge, base = refined(stage_dir, stage, source, target)
        if align_edges:
            from integrations import apron_edges

            points, faces, detected, regions = apron_edges.align(
                stage_dir, stage, survey, source, target, points, faces, edge, base
            )
        else:
            detected, regions = proposals(stage, survey, source, points, faces, edge)
        dds.write_bc1_dds(out.with_suffix(".dds"), texture())
        out.with_suffix(".glb").write_bytes(preview(points, faces[detected["faces"]]))
        from touge.survey import write_json

        write_json(out.with_suffix(".geojson"), regions)
        info = {
            **base,
            **detected,
            "enabled": True,
            "collision_changed": False,
            "stage": stage["id"],
            "stage_sha256": project.sha(stage_dir / "stage.json"),
            "credit": aprons.CREDIT,
            "triangles": len(detected["faces"]),
            "outputs": {
                ext: project.sha(out.with_suffix(ext))
                for ext in [".dds", ".glb", ".geojson"]
            },
        }
        write_json(out.with_suffix(".json"), info)
        target.replace(render / SURFACE)
        for ext in [*info["outputs"], ".json"]:
            out.with_suffix(ext).replace(layer.with_suffix(ext))
    return {**info, "sha256": project.sha(layer.with_suffix(".json"))}


def read_surface(stage_dir):
    """Return the full display TIN and the material selection for WebGL."""
    stage_dir = Path(stage_dir)
    render = stage_dir / "render"
    path = render / SURFACE
    info = json.loads((render / (LAYER + ".json")).read_bytes())
    source = render / "touge_surface.glb"
    if not source.is_file():
        source = stage_dir / "collision.glb"
    _require(
        info["enabled"] is True
        and info["collision_changed"] is False
        and source.name == info["surface"]
        and project.sha(stage_dir / "stage.json") == info["stage_sha256"]
        and project.sha(source) == info["surface_sha256"]
        and project.sha(stage_dir / "collision.glb") == info["collision_sha256"]
        and project.sha(path) == info["refined_sha256"]
        and project.sha(render / (LAYER + ".glb")) == info["outputs"][".glb"],
        "Stale apron display surface",
    )
    v, f = terrain_ir._arrays(*glb(path), 1, terrain_ir.GRASS)
    ids = np.asarray(info["faces"])
    _require(
        ids.ndim == 1
        and ids.dtype.kind in "iu"
        and len(ids) == info["triangles"] > 0
        and ids[0] >= 0
        and ids[-1] < len(f)
        and np.all(np.diff(ids) > 0)
        and len(f) == info["source_faces"] + info["refinement"]["added_triangles"],
        "Invalid apron face selection",
    )
    return v, f, ids


def adapt(text, info):
    """Use one material per visual face, before the native ground pass."""
    compact = info["surface"] == "touge_surface.glb"
    _require(
        info["surface"] in ("collision.glb", "touge_surface.glb")
        and info["triangles"] > 0
        and info["collision_changed"] is False
        and all(
            re.fullmatch("[0-9a-f]{64}", v)
            for v in (
                info["sha256"],
                info["surface_sha256"],
                info["outputs"][".dds"],
                info["refined_sha256"],
            )
        ),
        "Invalid apron mask",
    )
    glb = "renderPath" if compact else 'Path.Combine(ir.Dir, "collision.glb")'
    hook = f"var glb = new Glb({glb});"
    _require(text.count(hook) == 1, "Apron uses a different surface")
    text = text.replace(
        hook,
        'var apronGround = Path.Combine(ir.Dir, "render", "touge_apron_surface.glb");',
    )
    before = f'''string ApronHash(string path) {{
            using var input = File.OpenRead(path);
            return Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(input));
        }}
        var apronFile = Path.Combine(ir.Dir, "render", "touge_apron.json");
        var apronTex = Path.Combine(ir.Dir, "render", "touge_apron.dds");
        if (!ir.FromProducer || dr2 is null || opt.NativeGround is null
            || ApronHash(apronFile) != "{info["sha256"]}"
            || ApronHash(apronTex) != "{info["outputs"][".dds"]}"
            || ApronHash(apronGround) != "{info["refined_sha256"]}"
            || ApronHash({glb}) != "{info["surface_sha256"]}")
            throw new InvalidDataException("Unverified Touge apron layer");
        var glb = new Glb(apronGround);
        var apronFaces = JsonNode.Parse(File.ReadAllText(apronFile))!["faces"]!
            .AsArray().Select(item => item!.GetValue<int>()).ToHashSet();
        var apron = new ProcMesh.Section();
        '''
    mapping = """var originalMap = map;
            var originalTarget = target;
            var apronMap = prim.Material == "GRS+" ? new int[nv] : null;
            if (apronMap != null) Array.Fill(apronMap, -1);
            """
    select = """if (apronMap != null)
                {
                    bool pave = apronFaces.Remove(t / 3);
                    map = pave ? apronMap : originalMap;
                    target = pave ? apron : originalTarget;
                }
                """
    material = f'''if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {info["triangles"]})
            throw new InvalidDataException("Missing Touge apron faces");
        bakeSections.Add((GroundLooks.SectionPrefix + "touge_apron", apron,
            MatPath(dr2.Mic("touge_apron", dr2.TextureFromFile(apronTex, "touge_apron")))));
        r["touge_apron_sha256"] = "{info["sha256"]}";
        r["touge_apron_surface_sha256"] = "{info["refined_sha256"]}";
        r["touge_apron_triangles"] = apron.Idx.Count / 3;
        '''
    hooks = [
        ("foreach (var prim in glb.Primitives())", before),
        ("AddTri(target, Add(a0), Add(b0), Add(c0));", select),
        ("var mats = new List<int> { 0, terrainMat, roadMat,", material),
    ]
    for old, insert in hooks:
        _require(text.count(old) == 1, f"Missing or ambiguous apron hook {old}")
        text = text.replace(old, insert + old)
    setup = """int nv = prim.Positions.Length / 3;
            var map = new int[nv]; Array.Fill(map, -1);
            int Add(uint v)"""
    _require(text.count(setup) == 1, "Missing apron vertex map hook")
    text = text.replace(
        setup, setup.replace("int Add(uint v)", mapping + "int Add(uint v)")
    )
    normal = "foreach (var s in new[] { terrain, road })"
    _require(text.count(normal) == 1, "Missing apron normal hook")
    return text.replace(normal, "foreach (var s in new[] { terrain, road, apron })")


def patch(path: Path, info):
    """Only the disposable output of the hash-pinned vista adapter is eligible."""
    if not info["enabled"]:
        return
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    source = path.read_text(encoding="utf-8")
    _require(
        'const string layer = "touge_vista";' in source, "Missing pinned vista adapter"
    )
    path.write_text(adapt(source, info), encoding="utf-8")


def verify(stage_dir, report, *, align_edges=None):
    """Require a matching register, material slot, support and collision hash."""
    layer = stage_dir / "render" / LAYER
    path = layer.with_suffix(".json")
    name = report["stage"]
    source = ROOT / "routes" / (name + ".aprons.toml")
    if not source.is_file() and not path.exists():
        _require(not align_edges, "Missing reviewed apron edges")
        return {"enabled": False}
    info = json.loads(path.read_bytes())
    visuals = report["cell"]["visuals"]
    sections = visuals["sections"]
    _require(
        info["stage"] == name
        and info["collision_changed"] is False
        and info["settings_sha256"] == project.sha(source)
        and info["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and info["collision_sha256"] == project.sha(stage_dir / "collision.glb")
        and all(
            info["outputs"][ext] == project.sha(layer.with_suffix(ext))
            for ext in [".dds", ".glb", ".geojson"]
        ),
        "Stale apron inputs",
    )
    surface_path = stage_dir / "render/touge_surface.glb"
    if not surface_path.exists():
        surface_path = stage_dir / "collision.glb"
    _require(
        project.sha(surface_path) == info["surface_sha256"]
        and visuals.get("touge_apron_surface_sha256")
        == project.sha(stage_dir / "render" / SURFACE)
        == info["refined_sha256"]
        and visuals.get("touge_apron_sha256") == project.sha(path)
        and visuals.get("touge_apron_triangles")
        == info["triangles"]
        == len(info["faces"])
        > 0
        and sections.count(SECTION) == 1
        and visuals["materials"][sections.index(SECTION)] == "MI_touge_apron",
        "Missing apron faces or material",
    )
    result = {"enabled": True, "triangles": info["triangles"], "areas": info["areas"]}
    if align_edges is not None:
        _require(align_edges == ("edge_alignment" in info), "Wrong apron edge mode")
    if "edge_alignment" in info:
        from integrations import apron_edges

        apron_edges.verify(info)
        result["edge_alignment"] = info["edge_alignment"]
    return result
