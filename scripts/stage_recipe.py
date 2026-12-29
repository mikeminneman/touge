"""Emit private stage build plans as data. Never invoke a command or read a game path."""

import argparse
import graphlib
import hashlib
import json
import re
import tomllib
from pathlib import Path

from touge.project import builder_ids

ROOT = Path(__file__).resolve().parents[1]
BUILDER = "scripts/build-stage.ps1"
# The TOML vocabulary is closed. In particular, no paths, passthrough arguments,
# environment values or executable names are accepted from the recipe.
SWITCHES = {
    "slim_markers": "SlimMarkers",
    "marker_finish": "MarkerFinish",
    "compact_surface": "CompactSurface",
    "aprons": "Aprons",
    "foothills": "Foothills",
    "fixtures": "Fixtures",
    "sign_finish": "SignFinish",
    "apron_edges": "ApronEdges",
    "apron_review": "ApronReview",
    "branch_apron": "BranchApron",
    "slip_road": "SlipRoad",
    "fork_paint": "ForkPaint",
    "center_dashes": "CenterDashes",
    "approach_paint": "ApproachPaint",
    "island": "Island",
    "grove": "Grove",
    "canopy_shade": "CanopyShade",
    "grove_detail": "GroveDetail",
    "terrain_guard": "TerrainGuard",
    "gutters": "Gutters",
}
CHOICES = {
    "ridge": ("Ridge", ("source", "lean", "balanced")),
    "walls": ("Walls", ("source", "lean", "balanced", "weathered", "compact")),
    "relief": ("Relief", ("off", "lean", "balanced", "refined")),
    "leaf_strength": ("LeafStrength", ("0.73", "0.93")),
}
RANGES = {
    "max_length_m": ("MaxLengthM", 1, 15000),
    "world_margin_m": ("WorldMarginM", 400, 800),
}
NEEDS = {
    "marker_finish": {"slim_markers"},
    "sign_finish": {"fixtures"},
    "apron_edges": {"aprons"},
    "apron_review": {"apron_edges", "island", "compact_surface"},
    "branch_apron": {"apron_review"},
    "slip_road": {"branch_apron"},
    "approach_paint": {"branch_apron", "gutters"},
    "fork_paint": {"compact_surface", "aprons"},
    "center_dashes": {"compact_surface", "aprons"},
    "gutters": {"slim_markers", "compact_surface", "aprons"},
    "island": {"fixtures", "aprons"},
    "grove": {"aprons", "foothills"},
    "grove_detail": {"grove"},
    "leaf_strength": {"grove_detail"},
    "canopy_shade": {"grove"},
    "terrain_guard": {"compact_surface"},
}
REGISTERS = {
    "aprons": "aprons.toml",
    "fixtures": "fixtures.toml",
    "apron_review": "apron-review.toml",
    "branch_apron": "branch.toml",
    "slip_road": "slip.toml",
    "approach_paint": "approach-paint.toml",
    "fork_paint": "fork-paint.toml",
    "center_dashes": "center-dashes.toml",
    "island": "island.toml",
    "grove": "grove.toml",
    "gutters": "gutters.toml",
}
ROAD_CUTS = {
    "south_dashes_reference": ("SouthDashesReference", "south-dashes"),
    "inscription_reference": ("InscriptionReference", "inscription"),
    "vermilion_reference": ("VermilionReference", "vermilion"),
}
FINISHES = {
    **{k: v[0] for k, v in ROAD_CUTS.items()},
    "white_reference": "WhiteReference",
    "grove_finish_reference": "GroveFinishReference",
}
REFERENCES = {
    "park_control": "ParkControl",
    "coping_control": "CopingControl",
    "chord_control": "ChordControl",
    "utility_camera_control": "UtilityCameraControl",
    "flank_reference": "FlankReference",
    "plant_from": "PlantPlan",
    **FINISHES,
}
# Optional additions. A step cannot turn off the recipe's shared controls.
STEP_FINISH = ("slip_road", "sign_finish", "marker_finish", "approach_paint")
STEP_KEYS = {
    *STEP_FINISH,
    "turn_paint",
    "tapered_median",
    "gutter_extension",
    "gutter_control",
    "minami_stand",
    "island_finish",
    "path_fence",
    "utility_spans",
    "name",
    "mode",
    "flank_trial",
    "green_banks",
    "fringe_cap",
    "fringe_profile",
    *REFERENCES,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _table(data, allowed):
    require(
        type(data) is dict and data.keys() <= allowed, "Unknown field or invalid table"
    )


def _name(value):
    require(
        type(value) is str
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value)
        and not re.fullmatch(r"(?i)CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", value),
        "Expected a local project or step ID",
    )
    return value


def _options(opts):
    _table(opts, {*SWITCHES, *CHOICES, *RANGES})
    flags = {}
    for key, (flag, lo, hi) in RANGES.items():
        if key in opts:
            require(type(opts[key]) is int and lo <= opts[key] <= hi, f"Invalid {key}")
            flags[flag] = str(opts[key])
    for key, (flag, values) in CHOICES.items():
        if key in opts:
            require(opts[key] in values, f"Invalid {key}")
            flags[flag] = opts[key]
    for key, flag in SWITCHES.items():
        require(type(opts.get(key, False)) is bool, f"Expected boolean {key}")
        if opts.get(key):
            flags[flag] = None
    for key, required in NEEDS.items():
        if opts.get(key):
            require(
                all(opts.get(k) for k in required), f"{key} needs {sorted(required)}"
            )
    if opts.get("grove"):
        require(opts.get("ridge") == "balanced", "grove needs balanced ridge")
    if opts.get("canopy_shade"):
        require(opts.get("relief", "off") != "off", "canopy_shade needs relief")
    return flags


def _finish_step(row, steps):
    """Copy the complete checked parent. Only the named treatments can change."""
    _table(row, {"name", "finish_on", "add"})
    name = _name(row.get("name"))
    parent = _name(row.get("finish_on"))
    base = steps.get(parent)
    require(base and base.get("mode") == "review", "finish_on needs an earlier review")
    choices = row.get("add")
    allowed = {k.removesuffix("_reference") for k in FINISHES}
    require(
        type(choices) is list
        and choices
        and all(type(k) is str and k in allowed for k in choices)
        and len(set(choices)) == len(choices),
        "Choose distinct registered finishes",
    )
    require("grove_finish_reference" not in base, "Grove colour is a final treatment")
    if "grove_finish" in choices:
        require(
            choices == ["grove_finish"] and "white_reference" in base,
            "Grove colour needs a separate comparison after the white finish",
        )
    elif "white" in choices:
        require(
            choices == ["white"] and "white_reference" not in base,
            "White finish needs its own untreated colour control",
        )
    else:
        require(
            not base.keys() & FINISHES.keys(),
            "Cut control already has a road finish",
        )
    return {**base, "name": name, **{k + "_reference": parent for k in choices}}


def _steps(rows, opts, target):
    require(type(rows) is list and rows, "Expected one or more [[step]] tables")
    steps, deps = {}, {}
    for row in rows:
        if type(row) is dict and "finish_on" in row:
            row = _finish_step(row, steps)
        else:
            _table(row, STEP_KEYS - FINISHES.keys())
        if "grove_finish_reference" in row:
            require(opts.get("grove"), "Grove colour needs grove")
        if row.keys() & ROAD_CUTS.keys():
            require(opts.get("gutters"), "Registered road cuts need gutters")
        if "south_dashes_reference" in row:
            require(opts.get("center_dashes"), "Southern gaps need the original dashes")
        name = _name(row.get("name"))
        require(name not in steps, "Duplicate step")
        mode = row.get("mode", "fit")
        require(mode in ("fit", "package", "review"), "Invalid mode")
        for key in STEP_FINISH:
            if key in row:
                require(
                    row[key] is True
                    and mode in ("review", "package")
                    and not opts.get(key),
                    f"{key} must be a new true switch on a package or review",
                )
                require(
                    all(opts.get(k) for k in NEEDS[key]),
                    f"{key} needs {sorted(NEEDS[key])}",
                )
        steps[name] = row
        deps[name] = list(dict.fromkeys(_name(row[k]) for k in REFERENCES if k in row))
        if deps[name]:
            require(
                mode != "fit" and opts.get("compact_surface") and opts.get("aprons"),
                "References require a package, compact_surface and aprons",
            )
        if "flank_reference" in row:
            require(
                row.get("flank_trial") in ("core", "extended"), "Choose a flank_trial"
            )
        else:
            require("flank_trial" not in row, "flank_trial needs flank_reference")
        if "coping_control" in row or "chord_control" in row or "park_control" in row:
            require(
                opts.get("gutters"),
                "Wall and cable controls need registered gutters and markers",
            )
        require(
            type(row.get("utility_spans", False)) is bool,
            "Expected boolean utility_spans",
        )
        if "island_finish" in row:
            require(
                row["island_finish"] is True
                and mode in ("package", "review")
                and opts.get("branch_apron")
                and opts.get("gutters"),
                "island_finish requires true on a package or review with branch_apron and gutters",
            )
        if "turn_paint" in row:
            require(
                row["turn_paint"] is True
                and mode in ("package", "review")
                and all(
                    opts.get(k) or row.get(k) for k in ("slip_road", "approach_paint")
                ),
                "turn_paint requires true on a package or review with slip_road and approach_paint",
            )
        if "tapered_median" in row:
            require(
                row["tapered_median"] is True
                and row.get("turn_paint")
                and row.get("island_finish"),
                "tapered_median requires true with turn_paint and island_finish",
            )
        if "gutter_extension" in row or "gutter_control" in row:
            require(
                row.get("gutter_extension") in ("section", "both")
                and row.get("tapered_median"),
                "gutter_extension needs section or both and the tapered median",
            )
            require(
                ("gutter_control" in row) != ("flank_reference" in row),
                "Use gutter_control on the dry step and flank_reference on its descendants",
            )
            if "gutter_control" in row:
                require(
                    mode == "review"
                    and "plant_from" not in row
                    and not row.keys() & FINISHES.keys(),
                    "A gutter control comparison needs a dry review",
                )
                deps[name].append(_name(row["gutter_control"]))
        if "path_fence" in row:
            require(
                row["path_fence"] in ("measured", "survey")
                and opts.get("compact_surface")
                and row.get("mode") in ("package", "review"),
                "Choose path_fence measured or survey on a compact package or review",
            )
        if "utility_camera_control" in row:
            require(
                row.get("utility_spans") and opts.get("slim_markers"),
                "Replay control needs utility_spans and slim_markers",
            )
        require(
            type(row.get("green_banks", False)) is bool, "Expected boolean green_banks"
        )
        if "fringe_cap" in row:
            require(
                type(row["fringe_cap"]) is int and 1 <= row["fringe_cap"] <= 32,
                "Invalid fringe_cap",
            )
        if "fringe_profile" in row:
            require(
                row["fringe_profile"] == "nagao"
                and row.get("fringe_cap") == 15
                and row.get("green_banks") is True,
                "The Nagao fringe needs green banks and a cap of 15",
            )
        if "plant_from" not in row:
            require(
                not ({"green_banks", "fringe_cap"} & row.keys()),
                "Plant options need plant_from",
            )
    require(all(d in steps for ds in deps.values() for d in ds), "Unknown control step")
    try:
        order = list(graphlib.TopologicalSorter(deps).static_order())
    except graphlib.CycleError:
        raise ValueError("Cyclic control references") from None
    # All controls inherit exactly the same base options. A dry comparison must
    # isolate the requested change, and a plant plan must bind to that exact view.
    for row in steps.values():
        if "gutter_control" in row:
            # This manifest is used by the separate dry comparator, never
            # passed as a fictitious PowerShell builder argument.
            require(
                {
                    k: v
                    for k, v in row.items()
                    if k not in ("name", "gutter_extension", "gutter_control")
                }
                == {
                    k: v for k, v in steps[row["gutter_control"]].items() if k != "name"
                },
                "Gutter control must match the complete dry layout",
            )
        for role in REFERENCES:
            if role not in row:
                continue
            control = steps[row[role]]
            if role in FINISHES:
                # Only _finish_step can construct these references. The row
                # already contains all parent settings, including the plant plan.
                continue
            require(
                not control.keys() & FINISHES.keys(),
                "Use an unfinished control for the earlier passes",
            )
            require(
                row.get("turn_paint") == control.get("turn_paint"),
                "Turn paint must match every control",
            )
            if role in ("flank_reference", "plant_from", "park_control"):
                require(
                    row.get("tapered_median") == control.get("tapered_median"),
                    "Tapered median must match the control",
                )
            if role in ("park_control", "flank_reference"):
                require(
                    row.get("gutter_extension") == control.get("gutter_extension"),
                    "Gutter treatment must match the dry control",
                )
            if role == "park_control":
                require(
                    control.get("mode") == "review" and "park_control" not in control,
                    "Park control needs a reviewed stock placement",
                )
                continue
            require(
                control.get("mode") in ("package", "review")
                and "plant_from" not in control,
                "A control must be a dry package",
            )
            if role != "flank_reference":
                require(
                    control["mode"] == "review", "A matching dry review is required"
                )
            require(
                row.get("slip_road") == control.get("slip_road"),
                "Access paving must match every control",
            )
            if role in ("flank_reference", "plant_from", "park_control"):
                require(
                    all(row.get(k) == control.get(k) for k in STEP_FINISH),
                    "Visible finish must match the dry control",
                )
            if role == "plant_from":
                require(
                    row.get("island_finish") == control.get("island_finish"),
                    "Planting must match the island finish",
                )
            if role in ("flank_reference", "plant_from"):
                require(
                    row.get("park_control") == control.get("park_control"),
                    "Placement must match the dry control",
                )
            if role in ("chord_control", "coping_control", "utility_camera_control"):
                require(
                    "path_fence" not in control, "Dry controls must precede path_fence"
                )
            else:
                require(
                    row.get("path_fence") == control.get("path_fence"),
                    "Path fence treatment must match",
                )
            if role == "utility_camera_control":
                # A pre-coping review can also serve as a replay control.
                require(
                    not control.get("utility_spans")
                    and "chord_control" not in control
                    and "flank_reference" not in control,
                    "Replay control needs an unpainted dry review without cables or utilities",
                )
                continue
            if role in ("chord_control", "coping_control"):
                require(
                    "chord_control" not in control and not control.get("utility_spans"),
                    "Wall or cable reference already has cables refitted or utilities enabled",
                )
            else:
                require(
                    row.get("chord_control") == control.get("chord_control")
                    and row.get("utility_spans", False)
                    == control.get("utility_spans", False),
                    "Cable and pole treatment must match",
                )
                require(
                    row.get("utility_camera_control")
                    == control.get("utility_camera_control"),
                    "Replay treatment must match",
                )
            if role == "chord_control":
                require(
                    "flank_reference" not in control,
                    "Cable control needs unpainted reference",
                )
            if role == "coping_control":
                require(
                    "coping_control" not in control
                    and "flank_reference" not in control,
                    "Coping needs an untreated control",
                )
            else:
                require(
                    control.get("coping_control") == row.get("coping_control"),
                    "Mismatched coping control",
                )
            if role == "flank_reference":
                require(
                    "flank_reference" not in control, "Flank reference already painted"
                )
                # The flank budget reconciles against this exact dry triangle count.
                require(
                    row.get("island_finish") == control.get("island_finish"),
                    "Island finish must match the flank reference",
                )
            if role == "plant_from":
                # The original planting receipt binds to the pre-extension dry
                # geometry. The terminal pass rechecks each unchanged footprint.
                dry = row.get("flank_reference")
                if row.get("gutter_extension"):
                    require(
                        dry and steps[dry].get("gutter_control"),
                        "Extended planting needs a paired dry control",
                    )
                    dry = steps[dry]["gutter_control"]
                require(
                    not control.get("gutter_extension")
                    and control.get("flank_reference") == dry
                    and control.get("flank_trial") == row.get("flank_trial"),
                    "Planting must match dry paint",
                )
        if "minami_stand" in row:
            require(
                row["minami_stand"] is True
                and "plant_from" in row
                and row.get("fringe_profile") == "nagao"
                and row.get("flank_trial") == "extended"
                and row.get("gutter_extension") == "both",
                "Minami needs a true switch, the Nagao planting plan, extended flanks and both drains",
            )
    if target is not None:
        require(target in steps, "Unknown target step")
        selected = {target}
        for name in reversed(order):
            if name in selected:
                selected.update(deps[name])
        order = [name for name in order if name in selected]
    return [(steps[name], deps[name]) for name in order]


def _archive_map(project, rows, allocations, compare):
    reviews = {r["name"] for r, _ in rows if r.get("mode") == "review"}
    archives = {}
    for item in allocations:
        name, _, number = item.partition("=")
        require(
            name in reviews and re.fullmatch(r"[1-9][0-9]{0,3}", number),
            "Use --archive REVIEW_STEP=NUMBER from 1 to 9999",
        )
        require(
            name not in archives and number not in archives.values(),
            "Duplicate archive allocation",
        )
        path = ROOT / "site/generated/projects" / project / "history" / ("b" + number)
        require(
            path.resolve() == path and not path.exists(),
            "Archive exists or path redirected",
        )
        archives[name] = number
    require(len(set(compare)) == len(compare), "Duplicate comparison request")
    require(
        not compare or (project == "skyline" and set(compare) <= archives.keys()),
        "Installed comparison needs a numbered Skyline review",
    )
    return archives


def _source(relative):
    path = ROOT / relative
    require(
        path.resolve() == path and path.is_file(), "Missing or redirected project file"
    )
    return path.read_bytes()


def _missing(paths):
    # Check only project-relative file presence. Never open a survey, manifest,
    # private control or game file, or accept a path from the recipe.
    return [
        item
        for item in paths
        if (ROOT / item).resolve() != ROOT / item or not (ROOT / item).is_file()
    ]


def _parameters(script):
    """Read the builder's typed parameter block only. Never source PowerShell."""
    block = re.search(r"(?ms)^param\(\s*(.*?)^\)", script.decode("utf-8-sig"))
    require(block, "Unrecognized builder parameter block")
    return {
        name: kind
        for kind, name in re.findall(
            r"(?m)^[ \t]*(?:\[Validate(?:Set|Range|Pattern)\([^\n]*?\)\])?\[(string|int|switch)\]\$(\w+)",
            block[1],
        )
    }


def _controls(project, row, flags):
    needs = []
    for role, flag in REFERENCES.items():
        if role not in row:
            continue
        source = row[role]
        slot = f"<{source}.paths.json>"
        evidence = {
            "kind": role,
            "from": source,
            "verify": ["manifest", "report", "collision", "survey"],
        }
        if role in ("chord_control", "coping_control"):
            evidence["verify"] += [
                "unique_archived_preview",
                "markers",
                "gutter_surface",
                "roadside_review",
            ]
        if role in ROAD_CUTS:
            evidence["register"] = f"routes/{project}.{ROAD_CUTS[role][1]}.toml"
            evidence["verify"] += [
                "same_untreated_parent",
                "matching_placement",
                "ordered_corners",
                "wrapped_faces",
            ]
        if role == "white_reference":
            evidence["verify"] += [
                "matching_geometry",
                "matching_cuts",
                "white_material_only",
                "lining_contrast",
            ]
        if role == "grove_finish_reference":
            evidence["verify"] += [
                "original_grove_texture",
                "white_finish_pair",
                "same_placement",
                "grove_texture_only",
                "same_bc1_mips",
            ]
            evidence["compare_after_build"] = "--grove-only"
        if role == "flank_reference":
            flags["FlankTrial"] = row["flank_trial"]
            evidence["register"] = f"routes/{project}.flank-paint.toml"
            evidence["verify"] += ["no_flanks", "matching_road_paint"]
        if role == "park_control":
            slot = f"<{source}.park-plan.json>"
            evidence["verify"] += [
                "stock_placement",
                "private_floor_survey",
                "supported_blend",
                "approach_sightlines",
                "park_objects",
                "relocated_targets",
            ]
        if role == "utility_camera_control":
            evidence["register"] = f"routes/{project}.utility-camera.toml"
            evidence["verify"] += [
                "automatic_replay",
                "no_camera_overrides",
                "matching_route",
                "markers",
                "terminal_shaft",
                "tracking_rays",
            ]
        if role == "plant_from":
            slot = f"<{source}.plant-plan.json>"
            evidence["verify"] += [
                "matching_preview",
                "surface",
                "footprints",
                "clearance",
            ]
            evidence["density"] = "lean"
            evidence["green_banks"] = row.get("green_banks", False)
            if evidence["green_banks"]:
                evidence["verify"] += [
                    "stable_sites",
                    "check_feet",
                    "tall",
                    "registered_banks",
                ]
            if "fringe_cap" in row:
                profile = "fringe15" if "fringe_profile" in row else "fringe"
                evidence["register"] = f"routes/{project}.{profile}.toml"
                evidence["fringe_cap"] = row["fringe_cap"]
        flags[flag] = slot
        needs.append({**evidence, "slot": slot})
    return needs


def plan(project, target=None, allocations=(), compare=()):
    """Compile an ordered plan without inspecting private manifests or resolving slots."""
    raw = _source(f"routes/{_name(project)}.recipe.toml")
    try:
        recipe = tomllib.loads(raw.decode("utf-8-sig"))
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise ValueError("Invalid recipe TOML") from None
    _table(recipe, {"schema", "project", "options", "step"})
    require(
        type(recipe.get("schema")) is int and recipe["schema"] == 1,
        "Expected schema = 1",
    )
    require(recipe.get("project") == project, "Project mismatch")
    opts = recipe.get("options", {})
    location, identity = builder_ids(project, False)
    ir = f"build/{project}/stage"
    base = {"Ir": ir, "Id": identity, "LocationRow": location, **_options(opts)}
    require(
        not opts.get("sign_finish") or project == "skyline",
        "Sign finish is registered only for Skyline",
    )
    rows = _steps(recipe.get("step"), opts, target)
    require(
        project == "skyline"
        or not any(row.keys() & ROAD_CUTS.keys() for row, _ in rows),
        "Surveyed road cuts are registered only for Skyline",
    )
    require(
        project == "skyline" or not any(row.get("turn_paint") for row, _ in rows),
        "Turn paint is registered only for Skyline",
    )
    require(
        project == "skyline" or not any("park_control" in row for row, _ in rows),
        "Park control is registered only for Skyline",
    )
    require(
        project == "skyline" or not any(row.get("sign_finish") for row, _ in rows),
        "Sign finish is registered only for Skyline",
    )
    require(
        project == "skyline" or not any(row.get("fringe_profile") for row, _ in rows),
        "Nagao planting is registered only for Skyline",
    )
    archives = _archive_map(project, rows, allocations, compare)
    builder = _source(BUILDER)
    parameters = _parameters(builder)
    registers = [
        f"routes/{project}.{suffix}" for k, suffix in REGISTERS.items() if opts.get(k)
    ]
    if opts.get("relief", "off") != "off":
        registers.append(f"routes/{project}.relief.json")
    if opts.get("slip_road"):
        registers.append(f"routes/{project}.landing.toml")
    generation = [
        f"routes/{project}.toml",
        f"{ir}/stage.json",
        f"{ir}/collision.glb",
        *(
            f"data/processed/{project}/{item}"
            for item in (
                "generation.json",
                "report.json",
                "road.npz",
                "mesh.npz",
                "cloud.npz",
                "scenery.geojson",
            )
        ),
    ]
    missing = _missing(generation + registers)
    results, blocked = [], set()
    for row, deps in rows:
        name, mode = row["name"], row.get("mode", "fit")
        flags = base.copy()
        needs = _controls(project, row, flags)
        for key in STEP_FINISH:
            if not row.get(key):
                continue
            flags[SWITCHES[key]] = None
            if key in REGISTERS:
                needs.append(
                    {"kind": key, "register": f"routes/{project}.{REGISTERS[key]}"}
                )
            if key == "slip_road":
                needs.append(
                    {
                        "kind": "landing",
                        "register": f"routes/{project}.landing.toml",
                        "verify": [
                            "registered_surface",
                            "mobile_grid",
                            "display_contact",
                        ],
                    }
                )
        if row.get("turn_paint"):
            flags["TurnPaint"] = None
            needs.extend(
                [
                    {
                        "kind": "turn_paint",
                        "register": f"routes/{project}.turn-paint.toml",
                        "verify": [
                            "mobile_and_airborne_returns",
                            "registered_approach",
                            "display_partition",
                        ],
                    },
                    {
                        "kind": "triangle_rim",
                        "register": f"routes/{project}.triangle-rim.toml",
                        "verify": ["retained_grass", "survey_limit", "rim_partition"],
                    },
                ]
            )
        if row.get("tapered_median"):
            flags["TaperedMedian"] = None
            needs.append(
                {
                    "kind": "tapered_median",
                    "register": f"routes/{project}.tapered-median.toml",
                    "verify": [
                        "concrete_partition",
                        "display_contact",
                        "protected_planting",
                    ],
                }
            )
        if row.get("minami_stand"):
            parent = row["plant_from"]
            flags["MinamiStand"] = f"<{parent}.minami-stand.json>"
            needs.append(
                {
                    "kind": "minami_stand",
                    "from": parent,
                    "slot": flags["MinamiStand"],
                    "register": "integrations/minami_register.json",
                    "verify": [
                        "parent_file",
                        "registered_companion",
                        "unchanged_planting",
                        "hillside_clearance",
                        "protected_views",
                        "native_instance_totals",
                    ],
                }
            )
        if row.get("gutter_extension"):
            flags["GutterExtension"] = row["gutter_extension"]
            evidence = {
                "kind": "gutter_extension",
                "register": f"routes/{project}.gutter-extension.toml",
                "verify": [
                    "complete_footprint",
                    "placed_centimetres",
                    "unchanged_planting",
                    "wrapped_lining",
                ],
            }
            if "gutter_control" in row:
                evidence.update(
                    {
                        "from": row["gutter_control"],
                        "slot": f"<{row['gutter_control']}.paths.json>",
                        "compare_after_build": "--gutter-extension-only",
                    }
                )
            needs.append(evidence)
        if row.get("island_finish"):
            flags["IslandFinish"] = None
            needs.append(
                {
                    "kind": "island_finish",
                    "register": f"routes/{project}.island-finish.toml",
                    "verify": [
                        "setback_faces",
                        "undisturbed_kerb",
                        "welded_turf",
                        "placement",
                    ],
                }
            )
        if "path_fence" in row:
            flags["PathFence"] = row["path_fence"]
            needs.append(
                {
                    "kind": "path_fence",
                    "mode": row["path_fence"],
                    "register": f"routes/{project}.path-fence.toml",
                    "verify": [
                        "mobile_and_airborne_returns",
                        "measured_and_inferred_counts",
                        "display_and_collision_clearance",
                        "replay_sightlines",
                    ],
                }
            )
        if row.get("utility_spans"):
            flags["UtilitySpans"] = None
            needs.append(
                {
                    "kind": "utility_spans",
                    "register": f"routes/{project}.utility.toml",
                    "verify": [
                        "survey",
                        "shaft_clearance",
                        "anchors",
                        "replay_sightlines",
                    ],
                }
            )
        if mode != "fit":
            flags["Package"] = None
            needs.append(
                {
                    "kind": "private_package",
                    "approval": "manual",
                    "environment": ["ACR_GAME_DIR", "ACR_USMAP", "RETOC"],
                }
            )
        if mode == "review":
            flags["Review"] = None
        if name in archives:
            flags["ArchiveNumber"] = archives[name]
        if name in compare:
            flags["CompareInstalled"] = None
            needs.append({"kind": "installed_receipt", "approval": "manual"})
        argv = ["pwsh", "-NoProfile", "-File", BUILDER]
        unsupported = []
        for flag, value in flags.items():
            kind = (
                "switch"
                if value is None
                else "int"
                if flag in ("MaxLengthM", "WorldMarginM", "ArchiveNumber")
                else "string"
            )
            if parameters.get(flag) != kind:
                unsupported.append(flag)
            argv.append("-" + flag)
            if value is not None:
                argv.append(value)
        blockers = [d for d in deps if d in blocked]
        unbound = list(dict.fromkeys(item["slot"] for item in needs if "slot" in item))
        absent = missing + _missing(
            item["register"] for item in needs if "register" in item
        )
        if unsupported or blockers or unbound or absent:
            blocked.add(name)
        results.append(
            {
                "name": name,
                "mode": mode,
                "depends_on": deps,
                "requires": needs,
                "unsupported_parameters": unsupported,
                "missing_inputs": absent,
                "unbound_slots": unbound,
                "blocked_by": blockers,
                "status": "blocked" if name in blocked else "requires_review",
                "argv": argv,
            }
        )
    return {
        "schema": 1,
        "project": project,
        "plan_only": True,
        "recipe_sha256": hashlib.sha256(raw).hexdigest(),
        "builder_sha256": hashlib.sha256(builder).hexdigest(),
        "requires": [
            {
                "kind": "validated_generation",
                "receipt": f"data/processed/{project}/generation.json",
                "paths": generation,
                "verify": [
                    "current_inputs",
                    "stage.json",
                    "collision.glb",
                    "survey_frame",
                    "seams",
                ],
            },
            {"kind": "route_registers", "paths": registers},
            {"kind": "pinned_builder", "script": BUILDER},
        ],
        "steps": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("project")
    parser.add_argument("--step", help="Include only this target and its controls")
    parser.add_argument("--archive", action="append", default=[], metavar="STEP=NUMBER")
    parser.add_argument(
        "--compare-installed", action="append", default=[], metavar="STEP"
    )
    args, extra = parser.parse_known_args(argv)
    if extra:
        parser.error("Unknown arguments. Keep private paths out of the plan.")
    try:
        output = plan(args.project, args.step, args.archive, args.compare_installed)
    except OSError:
        parser.error("Cannot read project files")
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
