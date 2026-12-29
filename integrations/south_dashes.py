"""Transfer whole, repeatedly supported centre-line gaps after earlier white decisions."""

import hashlib
import itertools
import json
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations import center_dashes, dash_evidence, flank_paint, fork_paint
from touge import paint_ir, project, road, survey
from touge.acr import _require
from touge.preview import _rotation

LAYER = "touge_south_dashes"
REGISTER = "render/touge_south_dashes.json"
FILES = (REGISTER,)
APPROACH = "touge_approach_paint"
ROOT = Path(__file__).resolve().parents[1]
HELPER_SHA256 = "c8748ca84712942333490e42765deee793be18572263a9bfba2eb5fe2aa7c118"
WARNING = (
    "Interior visual gaps only. Inward row snapping leaves longer white strokes. "
    "Other unconfirmed gaps remain white. LP holdout is from the same survey. "
    "All road review flags remain."
)


def _hash(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def _digest(rows):
    """Compare reviewed evidence to six decimals across platforms."""

    def normal(value):
        if isinstance(value, list):
            return [normal(item) for item in value]
        if isinstance(value, dict):
            return {k: normal(v) for k, v in value.items()}
        return round(value, 6) if isinstance(value, float) else value

    token = json.dumps(
        normal(rows), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(token.encode("utf8")).hexdigest()


def _sequences(limits):
    """Only pre-reviewed groups of three or more with approximately 10 m pitch."""
    q = np.asarray(limits, dtype=float)
    _require(
        q.ndim == 2
        and q.shape[1] == 4
        and len(q) >= 3
        and np.isfinite(q).all()
        and (np.abs(q[:, :2] - q[:, 2:]) <= 0.61).all()
        and (np.min(q[:, 1::2], axis=1) - np.max(q[:, ::2], axis=1) >= 4).all()
        and (q[:, 1] - q[:, 0] <= 5.5).all(),
        "Unregistered southern dash limits",
    )
    pitch = np.diff(q[:, 0])
    groups = np.split(q, np.flatnonzero(pitch > 11.25) + 1)
    _require(
        (pitch >= 8.75).all() and all(len(g) >= 3 for g in groups),
        "Isolated or repeated southern dash",
    )
    return len(groups)


def _project(vertices, paint, shape, origin, fit):
    points = vertices[:, [0, 2]] * [1, -1] + origin
    grid = points[: np.prod(shape)].reshape(*shape, 2)
    i, ds, offset = road.project(fit["xy"], points)
    s = fit["s"][i] + ds
    row_s = s[: np.prod(shape)].reshape(shape)[:, shape[1] // 2]
    centre = np.flatnonzero((abs(offset[paint]) < 0.5).all(1))
    return points, grid, s, offset, row_s, centre, s[paint[centre]]


def _observe(folder, config, arrays, shape, origin):
    projected = None
    v, _, paint = arrays
    windows = []
    for band in config["band"]:
        fit, profile = dash_evidence.profiles(
            folder, {**band, "frame": config["frame"]}, origin
        )
        if projected is None:
            projected = _project(v, paint, shape, origin, fit)
        points, grid, s, offset, row_s, centre, nearby = projected
        for limits in band["limits_m"]:
            evidence = dash_evidence.measure(profile, limits)
            # Keep a 5 m context on both sides to test the two caps against
            # their surviving white neighbours. IDs always address the full GLB.
            keys = centre[
                ((nearby > min(limits) - 5) & (nearby < max(limits) + 5)).all(1)
            ]
            choice, row = center_dashes.select(
                points, paint[keys], grid, s, offset, row_s, limits
            )
            trace = (fit["s"] >= min(limits)) & (fit["s"] <= max(limits))
            windows.append(
                {
                    **row,
                    "limits_m": limits,
                    "evidence": evidence,
                    "faces": keys[choice].tolist(),
                    "flagged_samples": int(fit["flags"][trace].sum()),
                }
            )
    return windows


def _reviewed(config, windows, vertices, paint):
    source = []
    groups = 0
    pos = 0
    last = -1
    for band in config["band"]:
        limits = band["limits_m"]
        groups += _sequences(limits)
        lo, hi = band["range_m"]
        rows = windows[pos : pos + len(limits)]
        _require(
            lo < hi
            and hi - lo < 500
            and lo <= min(limits[0]) - 4
            and max(limits[-1]) + 4 <= hi
            and min(limits[0]) > last
            and [w["limits_m"] for w in rows] == limits
            and _digest(rows) == band["evidence_sha256"],
            "Stale southern dash evidence or station frame",
        )
        last = max(limits[-1])
        pos += len(rows)
        ids = []
        for row in rows:
            dash_evidence.validate(row["evidence"])
            a, b = row["caps_m"]
            span = row["limits_m"]
            first, end = max(span[::2]), min(span[1::2])
            faces = row["faces"]
            _require(
                0 < len(faces)
                and (np.diff(faces) > 0).all()
                and 0 <= faces[0] <= faces[-1] < len(paint)
                and row["flagged_samples"] >= 0
                and first <= a < b <= end
                and max(a - first, end - b) <= 1.25
                and b - a >= 2.25
                and 0.18 <= row["area_m2"] / (b - a) <= 0.22
                and len(row["widths_m"]) == 2
                and all(abs(w - 0.2) < 0.01 for w in row["widths_m"]),
                "Unsafe southern dash cap",
            )
            ids.extend(faces)
        raw = vertices[paint[ids]].tobytes()
        _require(
            hashlib.sha256(raw).hexdigest() == band["positions_sha256"],
            "Southern dash corners changed",
        )
        source.extend(ids)
    _require(len(windows) == pos > 0, "Unexpected southern dash count")
    return sorted(source), groups


def remap(paint, prior, source):
    """Map reviewed raw face IDs through the first stable white compaction."""
    indices = np.asarray(source)
    _require(
        indices.dtype.kind in "iu"
        and indices.ndim == 1
        and 0 < len(indices) < len(paint)
        and 0 <= indices[0] <= indices[-1] < len(paint)
        and (indices[1:] > indices[:-1]).all()
        and len(set(prior)) == len(prior)
        and all(0 <= i < len(paint) for i in prior),
        "Invalid or repeated southern face",
    )
    kept = np.setdiff1d(np.arange(len(paint)), prior, assume_unique=True)
    ids = np.searchsorted(kept, indices)
    _require(
        ids[-1] < len(kept) and np.array_equal(kept[ids], indices),
        "Southern face already transferred",
    )
    before = paint[kept]
    after = np.delete(before, ids, axis=0)
    return ids.tolist(), len(np.unique(before)) - len(np.unique(after))


def _records(vertices, paint, prior, source, placement):
    """Predict placed corners and released UV records from the affected one-ring."""
    # Approach and inscription are separately indexed, they cannot share a
    # record with the original white. Only incident triangles can keep a copy.
    moving = np.zeros(len(paint), dtype=bool)
    moving[source] = True
    affected = np.zeros(len(vertices), dtype=bool)
    affected[paint[source]] = True
    local = affected[paint].any(1)
    local[prior] = False
    faces = paint[local]
    retain = ~moving[local]
    original, inverse = np.unique(faces.ravel(), return_inverse=True)
    coords = vertices[original].astype(float)
    xz = (coords[:, ::2] - [placement["cx"], placement["cz"]]) @ _rotation(
        -placement["theta_deg"]
    )
    xz += [placement["tx"], placement["tz"]]
    placed = np.column_stack((xz, coords[:, 1] + placement["dy"]))
    corners = (placed * 100).astype("<f4")[inverse.reshape(faces.shape)]
    # Plan projection is a prerequisite for the native white material.
    # Distinct per-triangle shifts of one point require distinct UV records.
    uv = corners[:, :, :2] / np.float32(200)
    columns = [faces.ravel()]
    for _ in range(2):
        centre = (uv[:, 0] + uv[:, 1] + uv[:, 2]) / np.float32(3)
        shifts = np.rint(centre / np.float32(16))
        columns.extend(np.repeat(shifts.astype(int), 3, axis=0).T)
        uv = uv - shifts[:, None, :] * np.float32(16)
    keys = np.column_stack(columns)
    released = len(np.unique(keys, axis=0)) - len(
        np.unique(keys[retain.repeat(3)], axis=0)
    )
    return {
        "corners_sha256": hashlib.sha256(corners[~retain].tobytes()).hexdigest(),
        "wrapped_removed_paint_records": released,
    }


def _assemble(stage_dir, windows, input_road, placement, provenance, folder=None):
    render = stage_dir / "render"
    prior, arrays = center_dashes.check(
        stage_dir, (render / (fork_paint.LAYER + ".json")).exists()
    )
    name = prior["stage"]
    settings = ROOT / "routes" / (name + ".south-dashes.toml")
    config = tomllib.loads(settings.read_text(encoding="utf8"))
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    surface = json.loads((render / "touge_surface.json").read_bytes())
    shape = surface["road"]["retained_rows"], stage["validation"]["columns"]
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    incoming = prior["input_paint"] - prior["triangles"]
    _require(
        name == config["stage"]
        and type(input_road) is int
        and input_road > 0
        and prior["collision_changed"] is False
        and prior["open_interior_edges"] == 0
        and set(provenance)
        == {"reference_sha256", "report_sha256", "inputs_sha256", "proof_sha256"}
        and all(_hash(v) for v in provenance.values()),
        "Missing southern reference or incompatible geometry",
    )
    approach = render / (APPROACH + ".json")
    approach_sha = None
    if approach.is_file():
        entry = json.loads(approach.read_bytes())
        _require(
            entry["stage_sha256"] == prior["stage_sha256"]
            and entry["collision_sha256"] == prior["collision_sha256"]
            and entry["input_sha256"] == prior["surface_sha256"]
            and entry["surface_sha256"]
            == project.sha(render / "touge_approach_surface.glb")
            and entry["collision_changed"] is False
            and entry["open_interior_edges"] == entry["max_shared_gap_m"] == 0
            and entry["triangles"] == len(set(entry["faces"])) > 0,
            "Unverified approach paint",
        )
        approach_sha = project.sha(approach)
        incoming += entry["triangles"]
    if folder is not None:
        _require(folder.name == name, "Wrong southern project")
        windows = _observe(folder, config, arrays, shape, origin)
    vertices, asphalt, paint = arrays
    source, groups = _reviewed(config, windows, vertices, paint)
    faces, removed = remap(paint, prior["faces"], source)
    placed = flank_paint.check_placement(vertices, paint[source], placement)
    records = _records(vertices, paint, prior["faces"], source, placement)
    moved, left = fork_paint.partition(asphalt, paint, sorted(prior["faces"] + source))
    pairs = paint_ir.verify_edges(np.vstack([moved, left]), shape)
    _require(
        pairs == prior["paired_edges"]
        and 0 < removed <= records["wrapped_removed_paint_records"] <= 3 * len(source),
        "Changed southern road topology or UV release",
    )
    info = {
        **{
            k: prior[k]
            for k in (
                "stage",
                "stage_sha256",
                "collision_sha256",
                "collision_changed",
                "layer",
                "surface_sha256",
            )
        },
        "settings_sha256": project.sha(settings),
        "frame": config["frame"],
        "credit": config["credit"],
        "warning": WARNING,
        "previous_sha256": prior["sha256"],
        "approach_sha256": approach_sha,
        "control": provenance,
        "placement": placement,
        "input_road": input_road,
        "output_road": input_road + len(source),
        "source_paint": len(paint),
        "input_paint": incoming,
        "output_paint": incoming - len(source),
        "triangles": len(source),
        "added_triangles": 0,
        "added_vertices": 0,
        "source_faces": source,
        "faces": faces,
        "removed_paint_records": removed,
        **records,
        "windows": windows,
        "groups": groups,
        "dash_length_m": sum(w["caps_m"][1] - w["caps_m"][0] for w in windows),
        "dash_area_m2": sum(w["area_m2"] for w in windows),
        "paired_edges": pairs,
        "open_interior_edges": 0,
        **placed,
    }
    return info, arrays, prior


def prepare(stage_dir, folder, *, input_road, placement, provenance):
    info, _, _ = _assemble(stage_dir, None, input_road, placement, provenance, folder)
    target = stage_dir / REGISTER
    with TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / target.name
        survey.write_json(out, info)
        out.replace(target)
    return {**info, "sha256": project.sha(target)}


def _replay(stage_dir):
    path = stage_dir / REGISTER
    data = path.read_bytes()
    doc = json.loads(data)
    info, arrays, prior = _assemble(
        stage_dir, doc["windows"], doc["input_road"], doc["placement"], doc["control"]
    )
    _require(info == doc, "Stale southern dash register")
    return {**info, "sha256": hashlib.sha256(data).hexdigest()}, arrays, prior


def check(stage_dir):
    return _replay(stage_dir)[0]


def review(stage_dir, visual):
    """Pair a lightweight ledger with its receipt. Full replay runs in verify."""
    path = stage_dir / REGISTER
    if LAYER not in visual:
        _require(not path.exists(), "Missing southern dash receipt")
        return None
    data = path.read_bytes()
    info = {**json.loads(data), "sha256": hashlib.sha256(data).hexdigest()}
    _require(
        info["sha256"] == visual[LAYER]["sha256"]
        and info["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and info["previous_sha256"] == visual[center_dashes.LAYER]["sha256"]
        and info["approach_sha256"] == visual.get(APPROACH, {}).get("sha256")
        and info["surface_sha256"] == visual[info["layer"] + "_surface_sha256"],
        "Stale southern dash receipt",
    )
    return info


def paint(visual, prior):
    if LAYER not in visual:
        return prior
    row = visual[LAYER]
    _require(
        type(prior) is int
        and row["input_paint"] == prior
        and row["checked_corners"] == 3 * prior
        and prior - row["output_paint"] == row["triangles"] > 0
        and row["output_paint"] > 0
        and row["checked_after_wrap"] is True
        and row["collision_changed"] is False,
        "Unbalanced southern white transfer",
    )
    return row["output_paint"]


def transition(visual, incoming):
    if LAYER not in visual:
        return incoming
    row = visual[LAYER]
    _require(
        type(incoming) is int
        and row["input_road"] == incoming > 0
        and row["output_road"] - incoming == row["triangles"] > 0
        and paint(visual, row["input_paint"]) > 0
        and 0 <= row["planar_fallbacks"] <= row["triangles"]
        and 0 <= row["added_road_records"] <= 3 * row["triangles"]
        and 0
        < row["removed_paint_records"]
        <= row["wrapped_removed_paint_records"]
        <= 3 * row["triangles"]
        and row["wrapped_road_records"] > 0
        and _hash(row["sha256"])
        and _hash(row["corners_sha256"]),
        "Unbalanced southern tarmac transfer",
    )
    return row["output_road"]


def verify_info(info, report):
    visual = report["cell"]["visuals"]
    prior = visual[center_dashes.LAYER]
    ap = visual.get(APPROACH, {})
    row = visual[LAYER]
    outgoing = transition(visual, prior["output_road"])
    remaining = paint(visual, ap.get("output_paint", prior["output_paint"]))
    white = [
        q
        for q in visual["native_ground"]["sections"]
        if q["name"] == "terrain:lining_paint"
    ]
    if "touge_inscription" in visual:
        from integrations import inscription_builder

        remaining = inscription_builder.paint(visual, remaining)
    _require(
        report["stage"] == info["stage"]
        and info["placement"] == report["placement"]
        and info["previous_sha256"] == prior["sha256"]
        and prior["input_paint"] == info["source_paint"]
        and prior["output_paint"] == prior["input_paint"] - prior["triangles"]
        and prior["collision_changed"] is False
        and info["approach_sha256"] == ap.get("sha256")
        and (APPROACH in visual) == (info["approach_sha256"] is not None)
        and (
            not ap
            or (
                ap["collision_changed"] is False
                and ap["output_paint"] - ap["triangles"]
                == ap["input_paint"]
                == prior["output_paint"]
            )
        )
        and visual[info["layer"] + "_surface_sha256"] == info["surface_sha256"]
        and outgoing == info["output_road"]
        and all(
            row[k] == info[k]
            for k in (
                "sha256",
                "triangles",
                "input_road",
                "input_paint",
                "output_paint",
                "removed_paint_records",
                "wrapped_removed_paint_records",
                "corners_sha256",
            )
        )
        and len(white) == 1
        and white[0]["triangles"] == remaining
        and white[0]["tile_m"] == 2
        and fork_paint.final_road(visual, prior["output_road"]),
        "Unverified southern dash placement or materials",
    )
    return info


def verify(stage_dir, report):
    info = check(stage_dir)
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    baked = report["baked"]["dr2_triangles_per_material"]
    _require(
        all(baked[r["code"]] == r["triangles"] for r in stage["surfaces"]),
        "Changed southern collision counts",
    )
    return verify_info(info, report)


def read_surface(stage_dir, vertices, asphalt, paint, *, report=None):
    """After sparse tarmac cuts, before appending any separate white letters."""
    info, (v, f, p), prior = _replay(stage_dir)
    if report is not None:
        verify_info(info, report)
    original = fork_paint.partition(f, p, prior["faces"])[1]
    _require(
        np.array_equal(vertices[: len(v)], v)
        and np.array_equal(paint, original)
        and np.array_equal(paint[info["faces"]], p[info["source_faces"]]),
        "Wrong southern preview register or paint ordering",
    )
    return fork_paint.partition(asphalt, paint, info["faces"])


def summary(info):
    return {
        "sha256": info["sha256"],
        "windows": [
            {k: w[k] for k in ("limits_m", "caps_m", "flagged_samples", "evidence")}
            for w in info["windows"]
        ],
        "groups": info["groups"],
        "triangles": info["triangles"],
        "metres": info["dash_length_m"],
        "area_m2": info["dash_area_m2"],
        "added_triangles": info["added_triangles"],
        "warning": info["warning"],
    }


def _helper():
    """Reuse Touge's reviewed transfer, observing original IDs before compaction."""
    template = fork_paint.HELPER.read_text(encoding="utf8")
    _require(
        hashlib.sha256(template.encode()).hexdigest() == HELPER_SHA256,
        "Unreviewed southern paint helper",
    )
    source = template.replace("TougeForkPaint", "TougeSouthDashes").replace(
        "Touge fork paint", "Touge southern dashes"
    )
    edits = [
        (
            "using System.Numerics;",
            """using System.Numerics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;""",
        ),
        (
            "readonly HashSet<int> mask;",
            """readonly HashSet<int> mask, raw;
    readonly int incoming;
    readonly Func<ProcMesh.Section, float, string> box;""",
        ),
        (
            "string path, string hash)",
            "string path, string hash, Func<ProcMesh.Section, float, string> mapping)",
        ),
        (
            "digest = hash;",
            """digest = hash;
        box = mapping;
        incoming = doc["input_road"]!.GetValue<int>();
        raw = doc["source_faces"]!.AsArray().Select(x => x!.GetValue<int>()).ToHashSet();
        int total = doc["source_paint"]!.GetValue<int>();
        Require(raw.Count == doc["triangles"]!.GetValue<int>() && raw.All(i => i >= 0 && i < total),
            "invalid original white faces");""",
        ),
        ("if (mask.Contains(face))", "if (raw.Contains(face))"),
        (
            "var rest = Select(paint, mask, false);",
            """var rest = Select(paint, mask, false);
        Require(incoming > 0 && road.Idx.Count == checked(3 * incoming), "wrong input road");
        Require(lining.TileM == 2 && cfg.Num("textured", "uv_wrap_repeats") == 16
            && cfg.Num("textured", "uv_wrap_trajectory_repeats") == 4,
            "unsupported paint projection");
        int released = Wrapped(paint) - Wrapped(rest);""",
        ),
        (
            '["removed_paint_records"] = removed,',
            """["removed_paint_records"] = removed,
            ["wrapped_removed_paint_records"] = released,""",
        ),
        (
            "    internal JsonObject Transfer(",
            """    // Use the actual box projection and wrapping on detached white copies.
    int Wrapped(ProcMesh.Section input)
    {
        var clone = new ProcMesh.Section();
        clone.Pos.AddRange(input.Pos);
        clone.Nrm.AddRange(input.Nrm);
        clone.Idx.AddRange(input.Idx);
        box(clone, 200);
        Require(clone.Pos.Count == input.Pos.Count, "white projection changed vertex count");
        UvWrap.Wrap(clone, 16, 4);
        UvWrap.Wrap(clone, 16, 4);
        return clone.Pos.Count;
    }

    // Downstream sparse cuts may reorder the road. Each selected ordered
    // triple must remain in tarmac exactly once and never return to white.
    internal void Finish(ProcMesh.Section road, ProcMesh.Section white, JsonObject audit)
    {
        var selected = new HashSet<(Vector3, Vector3, Vector3)>();
        var seen = new HashSet<(Vector3, Vector3, Vector3)>();
        for (int i = 0; i < original.Count; i += 3)
            Require(selected.Add((original[i], original[i + 1], original[i + 2])),
                "duplicate original triangle");
        foreach (var section in new[] { road, white })
        {
            Require(!section.Collision && section.Idx.Count % 3 == 0, "invalid final sections");
            for (int i = 0; i < section.Idx.Count; i += 3)
            {
                var face = (section.Pos[(int)section.Idx[i]], section.Pos[(int)section.Idx[i + 1]],
                    section.Pos[(int)section.Idx[i + 2]]);
                if (selected.Contains(face))
                    Require(ReferenceEquals(section, road) && seen.Add(face), "duplicate final triangle");
            }
        }
        Require(seen.SetEquals(selected), "southern corners changed during downstream cuts");
        var bytes = MemoryMarshal.AsBytes(CollectionsMarshal.AsSpan(original));
        audit["corners_sha256"] = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
        audit["checked_after_wrap"] = true;
        audit["wrapped_road_records"] = road.Pos.Count;
    }

    internal JsonObject Transfer(""",
        ),
    ]
    for old, new in edits:
        _require(source.count(old) == 1, "Changed southern transfer template")
        source = source.replace(old, new)
    return source


def adapt(source, info):
    """Install before sparse cuts, after earlier dashes and optional approach paint."""
    hashes = ("stage_sha256", "sha256", "surface_sha256", "previous_sha256")
    _require(
        all(_hash(info[k]) for k in hashes)
        and info["layer"] in ("touge_gutter", "touge_apron")
        and info["collision_changed"] is False
        and all(
            type(info[k]) is int and info[k] > 0
            for k in (
                "input_road",
                "output_road",
                "input_paint",
                "output_paint",
                "triangles",
            )
        )
        and info["input_road"] + info["triangles"] == info["output_road"]
        and info["input_paint"] - info["triangles"] == info["output_paint"]
        and info["open_interior_edges"]
        == info["added_triangles"]
        == info["added_vertices"]
        == 0,
        "Invalid southern transfer metadata",
    )
    anchor = (
        'var forkPath = Path.Combine(ir.Dir, "render", "touge_center_dashes.json");'
    )
    observe = 'if (prim.Material == "RoadLine") forkPaint.Observe(target, t / 3);'
    complete = 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    report = 'r["sections"] = sectionNames;'
    marks = [
        anchor,
        observe,
        "RoadUv.Apply(ir, pl, cfg, road);",
        "var edgeStrips = edges?.Cut(",
        'r["touge_center_dashes"] = forkPaint.Transfer(',
    ]
    ap = 'r["touge_approach_paint"] = new JsonObject'
    _require(
        (info["approach_sha256"] is not None) == (ap in source),
        "Approach paint prerequisite changed",
    )
    if ap in source:
        _require(_hash(info["approach_sha256"]), "Invalid southern approach hash")
        marks.append(ap)
    insert = complete
    if "new TougeFlank(" in source:
        insert = 'var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");'
        marks.extend([insert, "new TougeFlank("])
        before = f'linings["RoadLine"].Section, {info["input_road"]});'
        after = f'linings["RoadLine"].Section, {info["output_road"]});'
        _require(source.count(before) == 1, "Wrong southern dry reference")
        source = source.replace(before, after)
    marks.extend([complete, "if (UvWrap.Apply(", report])
    _require(
        not any(
            s in source
            for s in (
                "new TougeSouthDashes(",
                "new TougeInscription(",
                "new TougeVermilion(",
            )
        )
        and all(source.count(m) == 1 for m in marks)
        and all(
            source.index(a) < source.index(b) for a, b in itertools.pairwise(marks)
        ),
        "Missing, duplicate or reordered southern dash hook",
    )
    ground = "gutterGround" if info["layer"] == "touge_gutter" else "apronGround"
    check = ""
    if ap in source:
        check = f'''\n            || ApronHash(Path.Combine(ir.Dir, "render", "touge_approach_paint.json")) != "{info["approach_sha256"]}"'''
    loading = f'''{anchor}
        var southFile = Path.Combine(ir.Dir, "render", "touge_south_dashes.json");
        if (ApronHash(southFile) != "{info["sha256"]}"
            || ApronHash(forkPath) != "{info["previous_sha256"]}"
            || ApronHash({ground}) != "{info["surface_sha256"]}"{check}
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}")
            throw new InvalidDataException("Changed Touge southern dash inputs");
        var southPaint = new TougeSouthDashes(southFile, "{info["sha256"]}", BoxUv);'''
    append = """r["touge_south_dashes"] = southPaint.Transfer(ir, pl, cfg, road, linings["RoadLine"]);
        """
    finish = """southPaint.Finish(road, linings["RoadLine"].Section, r["touge_south_dashes"]!.AsObject());
        """
    return (
        source.replace(anchor, loading)
        .replace(
            observe,
            observe
            + '\n                if (prim.Material == "RoadLine") southPaint.Observe(target, t / 3);',
        )
        .replace(insert, append + insert)
        .replace(report, finish + report)
    )


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder",
    )
    source = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in source
        and "string ApronHash(" in source,
        "Missing vista or apron adapter",
    )
    updated = adapt(source, info)
    with path.with_name("TougeSouthDashes.cs").open("x", encoding="utf8") as out:
        out.write(_helper())
    path.write_text(updated, encoding="utf8")
