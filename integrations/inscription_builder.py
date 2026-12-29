"""Transfer registered asphalt faces into the existing RoadLine material."""

import re

from integrations import flank_builder, vermilion, white_finish
from touge.acr import _require
from touge.project import sha

LAYER = "touge_inscription"
REGISTER, BINARY = FILES = ("render/" + LAYER + ".json", "render/" + LAYER + ".bin")
OPTIONS = {
    "inscription",
    "inscription_sha256",
    "inscription_reference",
    "inscription_reference_sha256",
}


def _helper():
    """Reuse the hash-locked matcher and use its temporary strip only for collection."""
    code = (
        vermilion._helper()
        .replace("TougeVermilion", "TougeInscription")
        .replace("Touge vermilion", "Touge inscription")
    )
    # Ordered white corners are snapshotted after appending the glyphs.
    # Native BoxUv supplies their actual 2 m UVs, including any subsequent wraps.
    append = """Require(white.Idx.Count > 0 && white.Idx.Count % 3 == 0
            && white.Nrm.Count == white.Pos.Count && white.Uv.Count == white.Pos.Count
            && white.Uv1.Count + white.Uv2.Count + white.Uv3.Count + white.Tan.Count
             + white.TanFlip.Count + white.Colors.Count == 0, "incompatible white lining");
        int prior = white.Idx.Count / 3;
        uint offset = (uint)white.Pos.Count;
        white.Pos.AddRange(Strip.Pos);
        white.Nrm.AddRange(Strip.Nrm);
        white.Uv.AddRange(Strip.Uv);
        white.Idx.AddRange(Strip.Idx.Select(i => checked(i + offset)));
        geometry = Digest(false);"""
    for before, after in (
        ("geometry = Digest(false);", append),
        (
            '["input_road"] = expected,',
            '["input_paint"] = prior, ["output_paint"] = prior + k,\n            ["input_road"] = expected,',
        ),
        (
            'Audit["wrapped_strip_records"] = Strip.Pos.Count;',
            'Audit["wrapped_strip_records"] = white.Idx.TakeLast(Strip.Idx.Count).Distinct().Count();',
        ),
    ):
        _require(code.count(before) == 1, "Unknown sparse transfer helper")
        code = code.replace(before, after)
    return code


def adapt(source, info):
    """Install before the optional vermilion and flank constructors."""
    incoming, outgoing = info["input_road"], info["output_road"]
    _require(
        all(
            re.fullmatch("[a-f0-9]{64}", info[k])
            for k in ("sha256", "binary_sha256", "surface_sha256", "stage_sha256")
        )
        and all(
            type(n) is int and n > 0
            for n in (incoming, outgoing, info["triangles"], info["added_triangles"])
        )
        and incoming + info["added_triangles"] == outgoing + info["triangles"]
        and info["layer"] == "touge_gutter"
        and info["collision_changed"] is False,
        "Invalid inscription registration",
    )
    flank = "new TougeFlank(" in source
    anchor = (
        'var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");'
        if flank
        else 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    )
    end = 'r["sections"] = sectionNames;'
    hooks = ["RoadUv.Apply(ir, pl, cfg, road);", "var edgeStrips = edges?.Cut("]
    for key in (
        "forkPaint.Transfer(",
        'r["touge_approach_paint"] = new JsonObject',
        'r["touge_south_dashes"] =',
    ):
        if key in source:
            hooks.append(key)
    hooks.extend((anchor, "if (UvWrap.Apply(", end))
    _require(
        "TougeInscription" not in source
        and "TougeVermilion" not in source
        and "string ApronHash(" in source
        and 'const string layer = "touge_vista";' in source
        and all(source.count(token) == 1 for token in hooks)
        and [source.index(token) for token in hooks]
        == sorted(source.index(token) for token in hooks),
        "Missing or reordered inscription hook",
    )
    if flank:
        old = f'linings["RoadLine"].Section, {incoming});'
        _require(source.count(old) == 1, "Unexpected flank input for inscription")
        source = source.replace(old, f'linings["RoadLine"].Section, {outgoing});')
    action = f'''var inkFile = Path.Combine(ir.Dir, "render", "{LAYER}.bin");
        if (!opt.Textured || opt.Dr2 || opt.NativeGround is null || dr2 is null
            || opt.Ground != "collision" || styledRoads.Count != 0 || edges is null
            || linings["RoadLine"].Name != "paint" || linings["RoadLine"].TileM != 2
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "render", "{LAYER}.json")) != "{info["sha256"]}"
            || ApronHash(gutterGround) != "{info["surface_sha256"]}"
            || ApronHash(inkFile) != "{info["binary_sha256"]}")
            throw new InvalidDataException("Unregistered Touge inscription");
        var ink = new TougeInscription(inkFile, "{info["sha256"]}", pl, road,
            linings["RoadLine"].Section, {incoming});
        ink.Audit["surface_sha256"] = "{info["surface_sha256"]}";
        ink.Audit["binary_sha256"] = "{info["binary_sha256"]}";
        ink.Audit["added_triangles"] = {info["added_triangles"]};
        r["{LAYER}"] = ink.Audit;
        '''
    finish = (
        'ink.Finish(r.ContainsKey("touge_flank") || r.ContainsKey("touge_vermilion"));'
    )
    return source.replace(anchor, action + anchor).replace(
        end, finish + "\n        " + end
    )


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder",
    )
    code = adapt(path.read_text(encoding="utf8"), info)
    with path.with_name("TougeInscription.cs").open("x", encoding="utf8") as file:
        file.write(_helper())
    path.write_text(code, encoding="utf8")


def paint(visual, prior):
    if LAYER not in visual:
        return prior
    row = visual[LAYER]
    _require(
        type(prior) is int
        and row["input_paint"] == prior > 0
        and row["output_paint"] - prior == row["triangles"] > 0
        and row["collision_changed"] is False
        and row["checked_after_wrap"] is True,
        "Unbalanced white inscription",
    )
    return row["output_paint"]


def transition(visual, incoming):
    row = visual[LAYER]
    _require(
        row["input_road"] == incoming
        and row["output_road"] + row["triangles"] == incoming + row["added_triangles"]
        and row["placed_triangles"] == row["matched_parents"] + row["added_triangles"]
        and 0 < row["matched_parents"] < row["placed_triangles"]
        and 0 < row["triangles"] < row["placed_triangles"]
        and white_finish._section(visual)["triangles"]
        == paint(visual, row["input_paint"])
        and all(
            re.fullmatch("[a-f0-9]{64}", row[k])
            for k in (
                "sha256",
                "binary_sha256",
                "surface_sha256",
                "corners_sha256",
                "road_corners_sha256",
            )
        )
        and row["wrapped_strip_records"] >= row["strip_records"] > 0
        and row["wrapped_road_records"] > 0,
        "Unexpected inscription transfer",
    )
    return row["output_road"]


def verify_info(info, report):
    visual = report["cell"]["visuals"]
    row = visual[LAYER]
    after = transition(visual, info["input_road"])
    later = visual.get(vermilion.LAYER) or visual.get("touge_flank")
    _require(
        report["stage"] == info["stage"]
        and report["placement"] == info["placement"]
        and visual[info["layer"] + "_surface_sha256"] == info["surface_sha256"]
        and info["output_road"]
        == after
        == (later["input_road"] if later else flank_builder._counts(visual))
        and all(
            info[k] == row[k]
            for k in (
                "sha256",
                "binary_sha256",
                "surface_sha256",
                "triangles",
                "added_triangles",
                "strip_records",
                "minimum_placed_area_mm2",
            )
        )
        and info["source_triangles"] == row["matched_parents"]
        and 0 <= row["retired_road_records"] <= 3 * info["source_triangles"]
        and info["added_vertices"]
        <= row["added_road_records"]
        <= 2 * info["added_vertices"]
        and abs(info["minimum_up_component"] - row["minimum_up_component"]) < 1e-6,
        "Inscription does not match the checked transfer",
    )


def review(stage, visual):
    if LAYER not in visual:
        _require(
            not any((stage / file).exists() for file in FILES),
            "Missing inscription receipt",
        )
        return None
    info = {**white_finish._read(stage / REGISTER), "sha256": sha(stage / REGISTER)}
    row = visual[LAYER]
    _require(
        info["sha256"] == row["sha256"]
        and info["binary_sha256"] == sha(stage / BINARY) == row["binary_sha256"]
        and info["stage_sha256"] == sha(stage / "stage.json"),
        "Stale inscription",
    )
    return info


def verify(stage, report):
    from integrations import inscription

    info = inscription.check(stage)
    verify_info(info, report)
    return info


def summary(info):
    return {
        k: info[k]
        for k in (
            "sha256",
            "binary_sha256",
            "triangles",
            "added_triangles",
            "area_m2",
            "max_plane_error_m",
            "warning",
        )
    }
