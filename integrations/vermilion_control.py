"""Register post-approach road markings against a single untreated control."""

import re
from copy import deepcopy
from pathlib import Path

from integrations import (
    flank_builder,
    inscription_builder,
    south_dashes,
    vermilion,
    white_finish,
)
from touge.acr import _require
from touge.project import sha

LAYER = "touge_vermilion"
SECTION = "terrain:lining_" + LAYER
MATERIAL = "MI_" + LAYER
REGISTER, BINARY, TILE = FILES = tuple(
    "render/" + LAYER + ext for ext in (".json", ".bin", ".dds")
)
OPTIONS = {
    "vermilion",
    "vermilion_reference",
    "vermilion_reference_sha256",
    "vermilion_sha256",
}
DASHES = {
    "south_dashes",
    "south_dashes_sha256",
    "south_dashes_reference",
    "south_dashes_reference_sha256",
}
ALL_OPTIONS = OPTIONS | inscription_builder.OPTIONS | DASHES
ALL_FILES = FILES + inscription_builder.FILES + south_dashes.FILES
FLANK = flank_builder.LAYER


def _control(reference):
    ref = Path(reference).resolve(strict=True)
    run = white_finish._read(ref)
    _require(
        ref.name == "paths.json"
        and not ALL_OPTIONS.intersection(run)
        and not set(white_finish.OPTIONS).intersection(run)
        and run.get("gutters") is True
        and run.get("compact") is True,
        "Expected an untreated compact road control with gutters",
    )
    old = white_finish._local(ref.parent, run["prepared"])
    log = white_finish._local(ref.parent, run["report"])
    doc = white_finish._read(log)
    visual = doc["cell"]["visuals"]
    _require(
        LAYER not in visual
        and inscription_builder.LAYER not in visual
        and south_dashes.LAYER not in visual
        and SECTION not in visual["sections"]
        and MATERIAL not in visual["materials"]
        and not any((old / key).exists() for key in ALL_FILES),
        "Control already has an optional road cut",
    )
    return ref, run, old, log, doc


def _incoming(visual):
    """The existing flank register refers to the asphalt immediately after dashes."""
    total = flank_builder._counts(visual)
    if FLANK in visual:
        row = visual[FLANK]
        _require(
            row["output_road"] == total
            and row["checked_after_wrap"] is True
            and row["collision_changed"] is False,
            "Unverified control flanks",
        )
        total = row["input_road"]
    _require(type(total) is int and total > 0, "No asphalt to colour")
    return total


def _pair(*references):
    refs = {Path(p).resolve(strict=True) for p in references if p}
    _require(len(refs) == 1, "Expected one untreated road control")
    return _control(refs.pop())


def prepare(
    stage, folder, reference, *, inscription_reference=None, south_reference=None
):
    ref, _, _, _, doc = _pair(reference, inscription_reference, south_reference)
    _require(
        not any((stage / name).exists() for name in ALL_FILES),
        "Duplicate optional road cut",
    )
    # Reuse the exact stage, full file inventory and packed texture checks.
    proof = white_finish._reference(stage, ref, audit=True)
    pins = {
        k: proof[k]
        for k in ("reference_sha256", "report_sha256", "inputs_sha256", "proof_sha256")
    }
    incoming = _incoming(doc["cell"]["visuals"])
    args = {"placement": doc["placement"], "provenance": pins}
    dash = ink = red = None
    if south_reference:
        dash = south_dashes.prepare(stage, folder, input_road=incoming, **args)
        incoming = dash["output_road"]
    if inscription_reference:
        from integrations import inscription

        ink = inscription.prepare(stage, folder, input_road=incoming, **args)
        incoming = ink["output_road"]
    if reference:
        red = vermilion.prepare(stage, folder, input_road=incoming, **args)
    return dash, ink, red


def _counts(value, pattern):
    found = re.fullmatch(pattern, value)
    _require(found, "Unexpected native mesh counts")
    return tuple(map(int, found.groups()))


def _step(visual, incoming, info, adapter):
    after = adapter.transition(visual, incoming)
    row = visual[adapter.LAYER]
    added = info["added_triangles"]
    faces = info["triangles"]
    _require(
        row["sha256"] == info["sha256"]
        and (
            adapter is not vermilion or row["texture_sha256"] == info["texture_sha256"]
        )
        and row["binary_sha256"] == info["binary_sha256"]
        and row["surface_sha256"] == info["surface_sha256"]
        and row["checked_after_wrap"] is True
        and row["collision_changed"] is info["collision_changed"] is False
        and row["matched_parents"] == info["source_triangles"] > 0
        and row["placed_triangles"] - row["matched_parents"]
        == row["added_triangles"]
        == added
        == 2 * info["added_vertices"]
        > 0
        and row["triangles"] == faces > 0
        and row["input_road"] == info["input_road"] == incoming
        and row["output_road"]
        == info["output_road"]
        == after
        == incoming + added - faces
        and info["open_interior_edges"] == 0
        and row["wrapped_strip_records"]
        >= row["strip_records"]
        == info["strip_records"]
        > 0,
        "Unbalanced sparse road transfer",
    )
    return after, row


def _restore_white(visual, old, faces, vertices):
    """The native 2 m box projector must still leave all white on its plan plane."""
    prior, actual = map(white_finish._section, (old, visual))
    pattern = r"box: (\d+) triangles on the plan plane, 0 on X, 0 on Y; (\d+) -> (\d+) vertices, repeat 2 m"
    n, p, q = _counts(prior["uv"], pattern)
    m, x, y = _counts(actual["uv"], pattern)
    _require(
        n == prior["triangles"]
        and m == actual["triangles"] == n + faces
        and x - p == y - q == vertices,
        "Unexpected native white projection change",
    )
    actual.update(triangles=n, uv=prior["uv"])


def _remove_slot(visual):
    _require(
        visual["sections"].count(SECTION) == visual["materials"].count(MATERIAL) == 1
        and len(visual["sections"]) == len(visual["materials"]),
        "Incorrect vermilion slot count",
    )
    index = visual["sections"].index(SECTION)
    visual["sections"].pop(index)
    _require(
        visual["materials"].pop(index) == MATERIAL, "Wrong vermilion material slot"
    )


def _balance(visual, old, info, ink=None, dash=None):
    """Normalize only the recorded transfers. Keep every other report field."""
    incoming = after = _incoming(old)
    rows = []
    added = faces = records = projected = 0
    if dash is not None:
        after = south_dashes.transition(visual, incoming)
        row = visual[south_dashes.LAYER]
        _require(
            row["input_road"] == dash["input_road"] == incoming
            and row["output_road"] == dash["output_road"] == after
            and row["output_paint"] == dash["output_paint"]
            and row["input_paint"] == dash["input_paint"]
            and row["input_paint"] - row["output_paint"]
            == after - incoming
            == row["triangles"]
            == dash["triangles"]
            > 0
            and row["sha256"] == dash["sha256"]
            and row["removed_paint_records"] == dash["removed_paint_records"] >= 0
            and row["removed_paint_records"]
            <= row["wrapped_removed_paint_records"]
            <= 3 * row["triangles"]
            and row["collision_changed"] is dash["collision_changed"] is False
            and row["checked_after_wrap"] is True
            and dash["open_interior_edges"]
            == dash["added_triangles"]
            == dash["added_vertices"]
            == 0,
            "Unbalanced southern paint transfer",
        )
        faces = -row["triangles"]
        visual_removed = row["wrapped_removed_paint_records"]
        records = -visual_removed
        projected = -row["removed_paint_records"]
        rows.append(row)
    for active, adapter in ((ink, inscription_builder), (info, vermilion)):
        if active is None:
            continue
        after, row = _step(visual, after, active, adapter)
        added += row["added_triangles"]
        faces += row["triangles"]
        records += row["wrapped_strip_records"]
        rows.append(row)
        if adapter is inscription_builder:
            projected += row["strip_records"]
        else:
            _remove_slot(visual)
    _require(rows, "Expected a registered transfer")
    if dash or ink:
        _restore_white(
            visual, old, faces - (info["triangles"] if info else 0), projected
        )
    for active, adapter in (
        (dash, south_dashes),
        (ink, inscription_builder),
        (info, vermilion),
    ):
        if active:
            del visual[adapter.LAYER]
    slots = int(info is not None)
    if FLANK in old:
        # The dry flank input stays unchanged. Its placed digest also covers
        # the road corner stream, which now includes the earlier transfers.
        flank = visual[FLANK]
        initial = old[FLANK]
        _require(
            flank["input_road"] == after
            and flank["output_road"] == initial["output_road"] + after - incoming
            and re.fullmatch("[0-9a-f]{64}", flank["corners_sha256"]),
            "Wrong flank order or geometry after road cuts",
        )
        for key in ("input_road", "output_road", "corners_sha256"):
            flank[key] = initial[key]

    road = r"(\d+) vertices, (\d+) triangles"
    terrain = road + r" in (\d+) sections"
    v0, f0, n0 = _counts(old["terrain"], terrain)
    v1, f1, n1 = _counts(visual["terrain"], terrain)
    codes = old["road"].split(" triangles", 1)[1]
    a0, r0 = _counts(old["road"], road + re.escape(codes))
    a1, r1 = _counts(visual["road"], road + re.escape(codes))
    uv = visual["uv_wrap"]
    src0, size0 = _counts(old["export_bytes"], r"(\d+) -> (\d+)")
    src1, size1 = _counts(visual["export_bytes"], r"(\d+) -> (\d+)")
    # Each departing native white record costs at most 192 bytes including
    # normals, tangents, optional UV channels and serialization headers.
    released = 192 * visual_removed if dash else 0
    _require(
        src1 == src0
        and size1 > 0
        and (
            size1 + released > size0
            if added
            else size0 - released <= size1 <= size0 + 192 * max(0, a1 - a0)
        )
        and f1 == f0 + faces
        and n1 == n0 + slots
        and v1 - v0 == records
        and a1 > 0
        and all(r["wrapped_road_records"] == a1 for r in rows)
        and r1 == r0 + after - incoming
        and visual["triangles_total"] == old["triangles_total"] + added
        and uv["sections"] == old["uv_wrap"]["sections"] + slots
        and uv["vertices"] - old["uv_wrap"]["vertices"] == v1 - v0 + a1 - a0,
        "Wrong final road, UV or terrain totals",
    )
    # The second wrap concerns the service pad and vista. The road and
    # coloured strips were already wrapped before their final assembly.
    for key in ("sections", "vertices"):
        uv[key] = old["uv_wrap"][key]
    for key in ("road", "terrain", "triangles_total", "export_bytes"):
        visual[key] = old[key]


def _matched(stage, report, control, info, ink=None, dash=None):
    ref, _, src, log, original = control
    sources = [i for i in (info, ink, dash) if i is not None]
    _require(
        sources
        and all(
            i["control"] == sources[0]["control"]
            and i["placement"] == report["placement"]
            for i in sources
        ),
        "Inconsistent road controls or placement",
    )
    pins = sources[0]["control"]
    _require(
        src != stage.resolve()
        and report["placement"] == original["placement"]
        and pins["reference_sha256"] == sha(ref)
        and pins["report_sha256"] == sha(log),
        "Reference or placement changed",
    )
    current = white_finish._inputs(stage)
    for names, active in (
        (FILES, info),
        (inscription_builder.FILES, ink),
        (south_dashes.FILES, dash),
    ):
        if active:
            for name in names:
                current.pop(name)
    _require(
        white_finish._digest(current) == pins["inputs_sha256"]
        and current == white_finish._inputs(src),
        "Existing prepared inputs changed in road trial",
    )
    cleaned = deepcopy(report)
    visual = cleaned["cell"]["visuals"]
    _balance(visual, original["cell"]["visuals"], info, ink, dash)
    _require(
        pins["proof_sha256"]
        == white_finish._report(original, painted=False)
        == white_finish._report(cleaned, painted=white_finish.LAYER in visual),
        "Unexpected change outside registered cuts",
    )


def review(stage, visual):
    """Bind the prepared, preview and inline package inventories."""
    if LAYER not in visual:
        _require(
            not any((stage / name).exists() for name in FILES)
            and SECTION not in visual.get("sections", ())
            and MATERIAL not in visual.get("materials", ()),
            "Unregistered vermilion panels",
        )
        return None
    row = visual[LAYER]
    info = {**white_finish._read(stage / REGISTER), "sha256": sha(stage / REGISTER)}
    _require(
        info["sha256"] == row["sha256"]
        and info["binary_sha256"] == sha(stage / BINARY) == row["binary_sha256"]
        and info["texture_sha256"] == sha(stage / TILE) == row["texture_sha256"]
        and info["stage_sha256"] == sha(stage / "stage.json")
        and info["triangles"] == row["triangles"]
        and info["added_triangles"] == row["added_triangles"],
        "Stale vermilion outputs",
    )
    return info


def verify(
    stage, report, reference, *, inscription_reference=None, south_reference=None
):
    v = report["cell"]["visuals"]
    info = review(stage, v)
    ink = inscription_builder.review(stage, v)
    dash = south_dashes.review(stage, v)
    _require(
        bool(info) == bool(reference)
        and bool(ink) == bool(inscription_reference)
        and bool(dash) == bool(south_reference),
        "Road cuts disagree with selected references",
    )
    result = {}
    if info:
        vermilion.verify(stage, report)
        result["vermilion"] = summary(info)
    if ink:
        inscription_builder.verify(stage, report)
        result["inscription"] = inscription_builder.summary(ink)
    if dash:
        south_dashes.verify(stage, report)
        result["south_dashes"] = south_dashes.summary(dash)
    _matched(
        stage,
        report,
        _pair(reference, inscription_reference, south_reference),
        info,
        ink,
        dash,
    )
    return result


def summary(info):
    keys = (
        "sha256",
        "binary_sha256",
        "texture_sha256",
        "triangles",
        "added_triangles",
        "samples",
        "flagged_samples",
        "area_m2",
        "max_plane_error_m",
        "warning",
    )
    return {**{k: info[k] for k in keys}, "panels": len(info["panels"])}


def manifest(path, run, stage, report):
    v = report["cell"]["visuals"]
    info = review(stage, v)
    ink = inscription_builder.review(stage, v)
    dash = south_dashes.review(stage, v)
    if ink:
        inscription_builder.verify_info(ink, report)
    if dash:
        south_dashes.verify_info(dash, report)
    refs = []
    for name, active, options in (
        ("vermilion", info, OPTIONS),
        ("inscription", ink, inscription_builder.OPTIONS),
        ("south_dashes", dash, DASHES),
    ):
        if not active:
            _require(not options.intersection(run), "Missing road registration")
            continue
        ref = white_finish._local(path.parent, run[name + "_reference"])
        _require(
            run[name] is True
            and run[name + "_sha256"] == active["sha256"]
            and run[name + "_reference_sha256"] == sha(ref),
            "Unmatched road control",
        )
        refs.append(ref)
    if not refs:
        return None
    control = _pair(*refs)
    ref, base, *_ = control
    ignore = {
        "prepared",
        "report",
        "source",
        "markers",
        "plant_plan",
        "minami_stand",
        *ALL_OPTIONS,
        *white_finish.OPTIONS,
    }
    _require(
        {k: v for k, v in run.items() if k not in ignore}
        == {k: v for k, v in base.items() if k not in ignore},
        "Recipe differs from road reference",
    )
    for key in ("markers", "plant_plan", "minami_stand"):
        _require(
            (key in run) == (key in base)
            and (
                key not in run
                or sha(white_finish._local(path.parent, run[key]))
                == sha(white_finish._local(ref.parent, base[key]))
            ),
            "Changed marker or planting snapshot",
        )
    _matched(stage, report, control, info, ink, dash)
    return info
