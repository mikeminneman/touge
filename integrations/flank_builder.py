"""Optional warm centreline flanks after UVs, road edge cuts and white paint."""

import argparse
import hashlib
import json
import re
import struct
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from touge import acr, paint_ir, project, survey, terrain_ir
from touge.acr import _require

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import (
    apron,
    center_dashes,
    flank_paint,
    fork_paint,
    gutter_builder,
    visual_native,
)

LAYER = "touge_flank"
SECTION = "terrain:lining_" + LAYER
HELPER = Path(__file__).with_name("TougeFlank.cs")
HEADER = struct.Struct("<4s5I")


def texture():
    """Original, muted ochre pigment. No aerial or game texture samples."""
    rng = np.random.default_rng(7263)
    grain = rng.integers(-13, 14, (128, 128, 1))
    flecks = rng.integers(0, 32, (128, 128, 1)) == 0
    return np.clip(grain + [177, 132, 66] - flecks * [65, 37, 7], 0, 255).astype("u1")


def interpolation(points, parents, children, base):
    """One basis per new point, common to both sides of an original edge."""
    ids = children[:, 2:].ravel()
    adjacent = np.column_stack((ids, np.repeat(children[:, 0], 3)))
    pairs = np.unique(adjacent[ids >= base], axis=0)
    ix, first, counts = np.unique(pairs[:, 0], return_index=True, return_counts=True)
    _require(
        np.array_equal(ix, np.arange(base, len(points))) and max(counts) <= 2,
        "Unreferenced or ambiguous flank point",
    )
    keys = np.sort(parents[pairs[first, 1], 1:], axis=1)
    shared = counts == 2
    other = parents[pairs[first[shared] + 1, 1], 1:]
    common = (keys[shared, :, None] == other[:, None, :]).any(2)
    _require(np.all(common.sum(1) == 2), "Flank point joins unrelated parents")
    edge = keys[shared][common].reshape(-1, 2)
    keys[shared] = edge[:, [0, 1, 0]]
    xz = points[:, [0, 2]].astype(float)
    a, b, c = xz[keys].transpose(1, 0, 2)
    u, v, q = b - a, c - a, xz[base:] - a
    weights = np.zeros((len(keys), 3))
    weights[shared, 1] = (u[shared] * q[shared]).sum(1) / (u[shared] ** 2).sum(1)
    weights[~shared, 1:] = np.linalg.solve(
        np.stack([u, v], axis=2)[~shared], q[~shared, :, None]
    )[:, :, 0]
    weights[:, 0] = 1 - weights.sum(1)
    _require(np.all((weights >= -0.003) & (weights <= 1.003)), "Flank outside parent")
    weights = weights.clip(0, 1)
    weights /= weights.sum(1, keepdims=True)
    error = np.linalg.norm(
        (weights[:, :, None] * points[keys]).sum(1) - points[base:], axis=1
    )
    _require(error.max() < 0.0005, "Unregistered flank interpolation")
    return keys, weights.astype("<f4")


def encode(points, faces, patch):
    """Bind each child to an ordered source triangle before builder placement."""
    ids = patch["replace"]
    old = np.unique(faces[ids])
    vertices = np.vstack([points[old], patch["append_points"]])
    source = np.r_[
        old, np.arange(len(points), len(points) + len(patch["append_points"]))
    ]
    original = np.searchsorted(old, faces[ids])
    parents = np.column_stack([ids, original]).astype("<u4")
    child_ids = np.r_[
        ids, np.arange(len(faces), len(faces) + len(patch["append_faces"]))
    ]
    paint = np.isin(child_ids, patch["flank_ids"])
    triangles = np.vstack([patch["replacement_faces"], patch["append_faces"]])
    local = np.searchsorted(source, triangles)
    _require(
        np.array_equal(source[local], triangles), "Flank references distant vertex"
    )
    plan = vertices[:, [0, 2]]
    tree = sh.STRtree(sh.polygons(plan[original]))
    hit, parent = tree.query(sh.centroid(sh.polygons(plan[local])), "within")
    _require(
        np.array_equal(hit, np.arange(len(local)))
        and np.array_equal(parent[: len(ids)], np.arange(len(ids))),
        "Ambiguous flank parent triangle",
    )
    children = np.column_stack([parent, paint, local]).astype("<u4")
    keys, weights = interpolation(vertices, parents, children, len(old))
    header = HEADER.pack(
        b"TFL1", len(old), len(keys), len(ids), len(local), int(paint.sum())
    )
    # All arrays are little endian, contiguous, four bytes per scalar.
    return header + b"".join(
        a.tobytes()
        for a in (
            old.astype("<u4"),
            vertices.astype("<f4"),
            parents,
            children,
            keys,
            weights,
        )
    )


def decode(blob, points, faces):
    """Recover the sparse display edit against the original tarmac primitive."""
    magic, n, m, p, c, k = HEADER.unpack_from(blob)
    _require(
        magic == b"TFL1"
        and 0 < p < c == p + 2 * m
        and 0 < k < c
        and n > 0
        and len(blob) == HEADER.size + 4 * (n + 3 * (n + m) + 4 * p + 5 * c + 6 * m),
        "Bad flank binary",
    )
    values = np.frombuffer(blob, dtype="<u4", offset=HEADER.size)
    old, xyz, raw, children, _ = np.split(
        values, np.cumsum([n, 3 * (n + m), 4 * p, 5 * c])
    )
    xyz = xyz.view("<f4").reshape(-1, 3)
    parents = raw.reshape(-1, 4)
    ids = parents[:, 0]
    child = children.reshape(-1, 5)
    _require(
        np.all(old < len(points))
        and np.all(ids < len(faces))
        and np.all(parents[:, 1:] < n)
        and np.all(child[:, 2:] < n + m)
        and np.array_equal(points[old], xyz[:n])
        and np.array_equal(faces[ids], old[parents[:, 1:]])
        and np.all(child[:, 1] <= 1)
        and child[:, 1].sum() == k,
        "Wrong flank vertices",
    )
    out = np.r_[old, np.arange(len(points), len(points) + m)][child[:, 2:]].astype(
        "<u4"
    )
    patch = {
        "replace": ids,
        "replacement_faces": out[:p],
        "append_faces": out[p:],
        "append_points": xyz[n:],
        "flank_ids": np.r_[ids, np.arange(len(faces), len(faces) + c - p)][
            child[:, 1] == 1
        ],
    }
    _require(
        encode(points, faces, patch) == blob, "Changed flank parent or UV interpolation"
    )
    return patch


def _source(stage):
    render = stage / "render"
    file, _ = fork_paint._surface(stage)
    doc, raw = apron.glb(file)
    points, faces = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    _, paint = terrain_ir._arrays(doc, raw, 2, paint_ir.PAINT)
    prior = next(
        (
            k
            for k in (center_dashes.LAYER, fork_paint.LAYER)
            if (render / (k + ".json")).exists()
        ),
        None,
    )
    state = {}
    if prior:
        path = render / (prior + ".json")
        state = json.loads(path.read_bytes())
        _require(
            state["surface_sha256"] == project.sha(file)
            and state["stage_sha256"] == project.sha(stage / "stage.json")
            and state["input_paint"] == len(paint),
            "Stale preceding paint pass",
        )
        state.update(layer_name=prior, sha256=project.sha(path))
    return points, faces, paint, state


def _counts(visual):
    road = re.search(r"([0-9]+) triangles", visual["road"])
    _require(road, "Missing visual road count")
    return int(road[1])


def _previous(visual, state, expected):
    key = state.get("layer_name")
    _require(
        [k for k in (center_dashes.LAYER, fork_paint.LAYER) if k in visual]
        == ([key] if key else []),
        "Wrong preceding paint transfer",
    )
    if key:
        data = visual[key]
        _require(
            data["sha256"] == state["sha256"]
            and data["input_paint"] == state["input_paint"]
            and data["input_paint"] - data["output_paint"]
            == data["triangles"]
            == state["triangles"]
            == data["output_road"] - data["input_road"]
            and data["output_road"] == expected
            and data["collision_changed"] is False,
            "Wrong paint transfer before flanks",
        )


def _reference(file):
    """Accept a private paths.json or its report, including relative paths."""
    file = Path(file).resolve(strict=True)
    data = json.loads(file.read_bytes())
    if "report" in data and "prepared" in data:
        report = (file.parent / data["report"]).resolve(strict=True)
        prepared = (file.parent / data["prepared"]).resolve(strict=True)
        return report, prepared
    return file, None


def _dry_register(render, prior, current, original):
    """Change only stage-dependent hash fields. Never normalize a face or observation."""
    if not prior or original == current:
        return prior

    def replace(layer, replacements):
        raw = (render / (layer + ".json")).read_bytes()
        for old, new in replacements:
            _require(
                len(old) == len(new) == 64 and raw.count(old.encode()) == 1,
                "Ambiguous prior register digest",
            )
            raw = raw.replace(old.encode(), new.encode())
        return hashlib.sha256(raw).hexdigest()

    changes = [(current, original)]
    if prior.get("fork_sha256"):
        fork = render / (fork_paint.LAYER + ".json")
        _require(project.sha(fork) == prior["fork_sha256"], "Stale embedded fork mask")
        changes.append((prior["fork_sha256"], replace(fork_paint.LAYER, changes)))
    return {**prior, "sha256": replace(prior["layer_name"], changes)}


def _control(stage, reference_stage, control, info, prior):
    visual = control["cell"]["visuals"]
    current = info["stage_sha256"]
    meta = json.loads((stage / "stage.json").read_bytes())
    cover = meta["validation"].get("native_cover")
    dry = visual.get("touge_grove_stage_sha256")
    if reference_stage is not None:
        expected = project.sha(reference_stage / "stage.json")
        _require(
            (not dry or dry == expected)
            and project.sha(reference_stage / "collision.glb")
            == info["collision_sha256"],
            "Flank reference paths disagree with control",
        )
        dry = expected
    if cover and dry != current:
        # The regular planting pass snapshots this file next to the private IR.
        data = json.loads((stage.parent.parent / "plant-plan.json").read_bytes())
        plan = data["plan"]
        dry = dry or plan["inputs"]["stage.json"]
        _require(
            visual_native.digest(plan) == data["plan_sha256"] == cover["plan_sha256"]
            and plan["inputs"]["collision.glb"] == info["collision_sha256"]
            and plan["project"] == info["stage"]
            and plan["frame"] == info["frame"]
            and plan["surface_sha256"]
            == project.sha(stage / "render/touge_surface.glb")
            and plan["apron_sha256"] == project.sha(stage / "render" / apron.SURFACE)
            and plan.get("gutter_sha256", plan["apron_sha256"])
            == info["surface_sha256"]
            and (
                dry == plan["inputs"]["stage.json"]
                or (
                    "refined_stage_digest" in plan
                    and meta["validation"]["horizon"]["relief"]["profile"] == "refined"
                    and (
                        reference_stage is None
                        or visual_native.digest(
                            json.loads((reference_stage / "stage.json").read_bytes())
                        )
                        == plan["refined_stage_digest"]
                    )
                )
            ),
            "Planting does not match the flank reference",
        )
    else:
        _require(dry in (None, current), "Wrong unplanted flank stage")
        dry = current
    _require(
        LAYER not in visual
        and "touge_vermilion" not in visual
        and "touge_inscription" not in visual
        and "touge_south_dashes" not in visual
        and SECTION not in visual["sections"]
        and all(
            control["baked"]["dr2_triangles_per_material"][s["code"]] == s["triangles"]
            for s in meta["surfaces"]
        ),
        "Flank reference is already painted or stale",
    )
    expected = _dry_register(stage / "render", prior, current, dry)
    _previous(visual, expected, _counts(visual))
    return dry, expected.get("sha256")


def prepare(stage, folder, reference, trial="core"):
    """Prepare in a disposable IR, using the selected unpainted build as control."""
    from acr_map_generator.export import dds

    reference, reference_stage = _reference(reference)
    patch, info = flank_paint.compute(stage, folder, trial, reference)
    points, faces, _, prior = _source(stage)
    control = json.loads(reference.read_bytes())
    visual = control["cell"]["visuals"]
    count = _counts(visual)
    dry, prior_sha = _control(stage, reference_stage, control, info, prior)
    selected = np.r_[
        patch["replace"], np.arange(len(faces), len(faces) + info["added_triangles"])
    ]
    children = np.vstack([patch["replacement_faces"], patch["append_faces"]])
    strip = children[np.isin(selected, patch["flank_ids"])]
    render = stage / "render"
    with TemporaryDirectory(dir=render) as temp:
        root = Path(temp)
        binary, texture_path, manifest = [
            root / (LAYER + ext) for ext in (".bin", ".dds", ".json")
        ]
        binary.write_bytes(encode(points, faces, patch))
        dds.write_bc1_dds(texture_path, texture())
        info.update(
            binary_sha256=project.sha(binary),
            texture_sha256=project.sha(texture_path),
            previous=prior.get("layer_name"),
            previous_sha256=prior.get("sha256"),
            reference_stage_sha256=dry,
            reference_previous_sha256=prior_sha,
            placement=control["placement"],
            input_road=count,
            strip_records=len(np.unique(strip)),
            reference_triangles=visual["triangles_total"],
        )
        if "touge_approach_paint" in visual:
            info["reference_approach"] = _approach_signature(
                visual["touge_approach_paint"]
            )
        if "touge_tapered_median" in visual:
            from integrations import median_review

            info["reference_median"] = median_review.signature(visual)
        if "touge_gutter_extension" in visual:
            from integrations import gutter_extension

            _require(
                reference_stage is not None, "Extended gutters need dry paths.json"
            )
            registered = gutter_extension.registration(reference_stage, visual)
            info["reference_gutter_extension"] = gutter_extension.signature(registered)
        survey.write_json(manifest, info)
        for item in (binary, texture_path, manifest):
            item.replace(render / item.name)
    return {**info, "sha256": project.sha(render / manifest.name)}


def _load(stage):
    render = stage / "render"
    manifest = render / (LAYER + ".json")
    info = json.loads(manifest.read_bytes())
    metadata = json.loads((stage / "stage.json").read_bytes())
    path, layer = fork_paint._surface(stage)
    _require(
        info["stage"] == metadata["id"]
        and re.fullmatch("[a-zA-Z0-9_-]+", info["stage"])
        and info["stage_sha256"] == project.sha(stage / "stage.json")
        and info["collision_sha256"] == project.sha(stage / "collision.glb")
        and info["surface_sha256"] == project.sha(path)
        and info["layer"] == layer
        and info["texture_sha256"] == project.sha(render / (LAYER + ".dds"))
        and info["binary_sha256"] == project.sha(render / (LAYER + ".bin"))
        and info["collision_changed"] is False
        and info["open_interior_edges"] == 0,
        "Stale flank files",
    )
    config = apron.ROOT / "routes" / (info["stage"] + ".flank-paint.toml")
    trial = tomllib.loads(config.read_text(encoding="utf8"))["trial"][info["trial"]]
    v, f, p, prior = _source(stage)
    patch = decode((render / (LAYER + ".bin")).read_bytes(), v, f)
    _require(
        info["settings_sha256"] == project.sha(config)
        and info["previous"] == prior.get("layer_name")
        and info["previous_sha256"] == prior.get("sha256")
        and info["guide_m"] == trial["guide_m"]
        and info["added_vertices"] == len(patch["append_points"])
        and info["added_triangles"] == len(patch["append_faces"])
        and info["flank_triangles"] == len(patch["flank_ids"])
        and info["source_triangles"]
        == len(patch["replace"])
        == trial["source_triangles"]
        and trial["positions_sha256"]
        == hashlib.sha256(v[f[patch["replace"]]].tobytes()).hexdigest(),
        "Flank geometry or previous transfer changed",
    )
    out = np.vstack([v, patch["append_points"]])
    road = np.vstack([f, patch["append_faces"]])
    road[patch["replace"]] = patch["replacement_faces"]
    _require(
        info["strip_records"] == len(np.unique(road[patch["flank_ids"]])),
        "Stale strip vertex count",
    )
    compact = json.loads((render / "touge_surface.json").read_bytes())
    shape = compact["road"]["retained_rows"], metadata["validation"]["columns"]
    affected = np.r_[patch["replace"], np.arange(len(f), len(road))]
    stats = flank_paint.check_placement(out, road[affected], info["placement"])
    _require(
        paint_ir.verify_edges(np.vstack([road, p]), shape)
        == info["output_paired_edges"]
        and all(info[k] == value for k, value in stats.items()),
        "Flank seam or placement failed",
    )
    return (
        {**info, "sha256": project.sha(manifest)},
        prior,
        (v, f, p, out, road, patch["flank_ids"]),
    )


def read_surface(stage, vertices, asphalt, paint, *, report=None):
    """Keep the existing paint index stream, including any prior white transfer."""
    info, prior, (v, f, p, out, road, ids) = _load(stage)
    if report is not None:
        _verify(
            info,
            prior,
            json.loads((stage / "stage.json").read_bytes()),
            report,
            stage=stage,
        )
    expected, white = fork_paint.partition(f, p, prior["faces"]) if prior else (f, p)
    _require(
        np.array_equal(v, vertices)
        and np.array_equal(expected, asphalt)
        and np.array_equal(white, paint),
        "Wrong post-transfer preview surface",
    )
    return out, np.vstack([np.delete(road, ids, axis=0), asphalt[len(f) :]]), road[ids]


def adapt(source, info):
    """After the native edge and white passes, before section assembly."""
    keys = (
        "sha256",
        "stage_sha256",
        "surface_sha256",
        "binary_sha256",
        "texture_sha256",
    )
    prior = info["previous"]
    _require(
        info["layer"] in (apron.LAYER, gutter_builder.LAYER)
        and prior in (None, center_dashes.LAYER, fork_paint.LAYER)
        and info["collision_changed"] is False
        and type(info["input_road"]) is int
        and info["input_road"] > 0
        and all(re.fullmatch("[0-9a-f]{64}", info[k]) for k in keys),
        "Invalid flank metadata",
    )
    name = "gutterGround" if info["layer"] == gutter_builder.LAYER else "apronGround"
    edge = "var edgeStrips = edges?.Cut("
    finish = 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    sections = 'var mats = new List<int> { 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") };'
    wrap = "if (UvWrap.Apply("
    audit = 'r["sections"] = sectionNames;'
    marks = [f"var glb = new Glb({name});", "RoadUv.Apply(ir, pl, cfg, road);", edge]
    if prior:
        marks.append(f'r["{prior}"] = forkPaint.Transfer(')
    marks.extend([finish, sections, wrap, audit])
    _require(
        "new TougeFlank(" not in source
        and source.count("forkPaint.Transfer(") == int(bool(prior))
        and all(source.count(m) == 1 for m in marks)
        and [source.index(m) for m in marks] == sorted(source.index(m) for m in marks),
        "Missing or reordered flank adapter hook",
    )
    transfer = f'''var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");
        var flankTex = Path.Combine(ir.Dir, "render", "touge_flank.dds");
        if (!opt.Textured || opt.Dr2 || opt.NativeGround is null || dr2 is null
            || opt.Ground != "collision" || styledRoads.Count != 0 || edges is null
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "render", "touge_flank.json")) != "{info["sha256"]}"
            || ApronHash({name}) != "{info["surface_sha256"]}"
            || ApronHash(flankFile) != "{info["binary_sha256"]}"
            || ApronHash(flankTex) != "{info["texture_sha256"]}")
            throw new InvalidDataException("Stale Touge flank render inputs");
        var flank = new TougeFlank(flankFile, "{info["sha256"]}", pl, road,
            linings["RoadLine"].Section, {info["input_road"]});
        r["touge_flank"] = flank.Audit;
        '''
    material = """bakeSections.Add((GroundLooks.SectionPrefix + "touge_flank", flank.Strip,
            MatPath(dr2.Mic("touge_flank", dr2.TextureFromFile(flankTex, "touge_flank")))));
        """
    return (
        source.replace(finish, transfer + finish)
        .replace(sections, material + sections)
        .replace(audit, "flank.Finish();\n        " + audit)
    )


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    source = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in source
        and "string ApronHash(" in source,
        "Missing private vista or apron adapter",
    )
    updated = adapt(source, info)
    with path.with_name(HELPER.name).open("xb") as out:
        out.write(HELPER.read_bytes())
    path.write_text(updated, encoding="utf8")


def _approach_signature(row):
    return {k: row[k] for k in ("surface_sha256", "added_triangles", "triangles")}


def _approach_delta(stage, info, visual):
    """Count only registered display cuts absent from the chosen reference."""
    baseline = info.get("reference_approach")
    if "touge_approach_paint" not in visual:
        _require(baseline is None, "Missing reference approach markings")
        return 0

    from integrations import approach_paint

    _require(stage is not None, "Expected a prepared approach surface")
    row = visual[approach_paint.LAYER]
    render = stage / "render"
    path = render / (approach_paint.LAYER + ".json")
    cuts = json.loads(path.read_bytes())
    _require(
        project.sha(path) == row["sha256"]
        and cuts["stage_sha256"] == info["stage_sha256"]
        and cuts["collision_sha256"] == info["collision_sha256"]
        and cuts["input_sha256"] == info["surface_sha256"]
        and cuts["surface_sha256"] == project.sha(render / approach_paint.SURFACE)
        and cuts["collision_changed"] is False
        and cuts["added_triangles"] == 2 * cuts["added_vertices"] > 0
        and (baseline is None or baseline == _approach_signature(row)),
        "Inconsistent approach cuts in flank trial",
    )
    grid = json.loads((render / "touge_surface.json").read_bytes())
    approach_paint._balance(
        {**cuts, "sha256": row["sha256"]}, visual, grid["paint_triangles"]
    )
    return 0 if baseline is not None else cuts["added_triangles"]


def _verify(info, prior, metadata, report, *, stage=None):
    visual = report["cell"]["visuals"]
    if "reference_gutter_extension" in info or "touge_gutter_extension" in visual:
        from integrations import gutter_extension

        _require(
            stage is not None
            and "touge_gutter_extension" in visual
            and info.get("reference_gutter_extension")
            == gutter_extension.signature(gutter_extension.registration(stage, visual)),
            "Terminal surface differs from the flank reference",
        )
    if "reference_median" in info or "touge_tapered_median" in visual:
        from integrations import median_review

        _require(
            "reference_median" in info
            and info["reference_median"] is not None
            and info["reference_median"] == median_review.signature(visual),
            "Median, approach, island or markers differ from the flank reference",
        )
    r = visual.get(LAYER, {})
    slots = visual["sections"]
    baked = report["baked"]["dr2_triangles_per_material"]
    _previous(visual, prior, info["input_road"])
    flank_input, panel_delta = info["input_road"], 0
    if "touge_south_dashes" in visual:
        from integrations import south_dashes

        flank_input = south_dashes.transition(visual, flank_input)
    if "touge_inscription" in visual:
        from integrations import inscription_builder

        flank_input = inscription_builder.transition(visual, flank_input)
        panel_delta += visual["touge_inscription"]["added_triangles"]
    if "touge_vermilion" in visual:
        from integrations import vermilion

        flank_input = vermilion.transition(visual, flank_input)
        panel_delta += visual["touge_vermilion"]["added_triangles"]
    _require(
        report["stage"] == info["stage"]
        and report["placement"] == info["placement"]
        and all(baked[s["code"]] == s["triangles"] for s in metadata["surfaces"])
        and visual.get(info["layer"] + "_surface_sha256") == info["surface_sha256"]
        and r.get("sha256") == info["sha256"]
        and r["collision_changed"] is False
        and r["checked_after_wrap"] is True
        and re.fullmatch("[0-9a-f]{64}", r["corners_sha256"])
        and r["triangles"] == info["flank_triangles"] > 0
        and r["input_road"] == flank_input
        and r["output_road"] == _counts(visual)
        and r["matched_parents"] == info["source_triangles"]
        and r["placed_triangles"] == r["matched_parents"] + info["added_triangles"]
        and r["output_road"] + r["triangles"] - r["input_road"]
        == info["added_triangles"]
        and visual["triangles_total"]
        == info["reference_triangles"]
        + info["added_triangles"]
        + _approach_delta(stage, info, visual)
        + panel_delta
        and r["strip_records"] == info["strip_records"]
        and 0 <= r["retired_road_records"] <= 3 * r["matched_parents"]
        and info["added_vertices"]
        <= r["added_road_records"]
        <= 2 * info["added_vertices"]
        and r["minimum_placed_area_mm2"] == info["minimum_placed_area_mm2"] > 0
        and abs(r["minimum_up_component"] - info["minimum_up_component"]) < 1e-6
        and r["minimum_up_component"] >= 0.3
        and slots.count(SECTION) == 1
        and len(slots) == len(visual["materials"])
        and visual["materials"][slots.index(SECTION)] == "MI_" + LAYER,
        "Missing or inconsistent placed flank material",
    )
    return {
        **r,
        **{
            k: info[k]
            for k in (
                "trial",
                "guide_m",
                "confidence",
                "warning",
                "flagged_samples",
                "samples",
                "added_triangles",
                "max_plane_error_m",
                "area_m2",
            )
        },
    }


def verify(stage, report, *, reference=None, trial=None):
    info, prior, _ = _load(stage)
    if reference is not None:
        control, _ = _reference(reference)
        _require(
            project.sha(control) == info["report_sha256"] and trial == info["trial"],
            "Different flank control or trial",
        )
    return _verify(
        info,
        prior,
        json.loads((stage / "stage.json").read_bytes()),
        report,
        stage=stage,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.prepared, json.loads(args.report.read_bytes())), indent=2
        )
    )
