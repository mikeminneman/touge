"""Bind the disposable stage builder to independently checked visual geometry.

Only the mesh read in Visuals.Build is redirected. Road materials, timing,
placement, the collision writer and independent probes retain collision.glb.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import horizon_builder, marker_builder

HOOK = 'var glb = new Glb(Path.Combine(ir.Dir, "collision.glb"));'
BOUNDS_SHA256 = "3b545234d14a593dbb1abce529860cd087e52bfedd07925383604b6b5bf25b61"


def bounds(source, margin):
    """The upstream additive wrapper omits the ordinary stage-build margin flag."""
    source = source.replace("\r\n", "\n")
    default = "public const double DefaultMarginM = 400;"
    _require(type(margin) is int and 400 <= margin <= 800, "Review physics margin")
    _require(
        hashlib.sha256(source.encode()).hexdigest() == BOUNDS_SHA256
        and source.count(default) == 1,
        "Unknown Bounds.cs source",
    )
    return source.replace(default, default.replace("400", str(margin)))


def adapt(source, digest, collision):
    for value in (digest, collision):
        _require(re.fullmatch("[a-f0-9]{64}", value), "Invalid surface digest")
    _require(source.count(HOOK) == 1, "Missing or ambiguous visual geometry read")
    code = f"""var renderPath = Path.Combine(ir.Dir, "render", "touge_surface.glb");
        string TougeDigest(string file) {{
            using var input = File.OpenRead(file);
            return Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(input));
        }}
        if (!ir.FromProducer || TougeDigest(renderPath) != "{digest}"
            || TougeDigest(Path.Combine(ir.Dir, "collision.glb")) != "{collision}")
            throw new InvalidDataException("Stale Touge renderer inputs");
        r["touge_surface_sha256"] = "{digest}";
        var glb = new Glb(renderPath);"""
    return source.replace(HOOK, code)


def surface_info(stage):
    render = stage / "render"
    stats = json.loads((render / "touge_surface.json").read_bytes())
    _require(
        stats["open_interior_edges"] == 0
        and stats["max_shared_gap_m"] == 0
        and stats["attachment_edges"] > 0
        and 0 < stats["triangles"] < stats["source_triangles"]
        and 0 <= stats["road"]["max_height_m"] <= 0.002
        and 0 <= stats["road"]["max_plan_m"] <= 0.008
        and 0 < stats["road"]["max_span_m"] <= 1.201,
        "Unverified visual surface or road deviation",
    )
    _require(
        sha(stage / "collision.glb") == stats["collision_sha256"]
        and sha(render / "touge_surface.glb") == stats["visual_sha256"],
        "Changed geometry after surface audit",
    )
    return stats


def verify(stage, report, *, compact, slim, margin=400, aprons=False, guard=False):
    visuals = report["cell"]["visuals"]
    meta = json.loads((stage / "stage.json").read_bytes())
    _require(meta["id"] == report["stage"], "Wrong stage report")
    if margin != 400 or compact:
        _require(
            report["options"].get("bounds_margin_m") == margin
            and report["baked"].get("dr2_cropped") == 0,
            "Placement margin changed or collision triangles clipped",
        )
    if compact:
        info = surface_info(stage)
        audit = info.get("terrain", {}).get("guard")
        _require(guard == (audit is not None), "Mismatch in shoulder refinement")
        if guard:
            _require(
                0 <= audit["added_triangles"] <= 25000
                and audit["after"]["over_20cm"] <= audit["before"]["over_20cm"]
                and audit["after"]["max_m"] <= audit["before"]["max_m"] + 0.001,
                "Unverified shoulder refinement",
            )
        _require(
            visuals.get("touge_surface_sha256") == info["visual_sha256"]
            and sum(report["baked"]["dr2_triangles_per_material"].values())
            == info["source_triangles"],
            "Unmatched render surface or changed collision triangle count",
        )
    if slim:
        reserved = marker_builder.exclusions(meta) if aprons else {}
        expected = sum(
            1 for i, _, _ in marker_builder.gate_points(meta) if i not in reserved
        )
        _require(
            expected > 0
            and visuals["edge_posts"] == expected
            and visuals.get("touge_post_width_m") == marker_builder.WIDTH,
            "Missing or incorrect slim markers",
        )
    return {
        "compact": compact,
        "slim_markers": slim,
        "visual_triangles": visuals["triangles_total"],
        "budget_remaining": 3_000_000 - visuals["triangles_total"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--builder", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--survey", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--terrain-guard", action="store_true")
    parser.add_argument("--aprons", action="store_true")
    parser.add_argument("--apron-edges", action="store_true")
    parser.add_argument("--apron-review", action="store_true")
    parser.add_argument("--branch-apron", action="store_true")
    parser.add_argument("--slip-road", action="store_true")
    parser.add_argument("--fork-paint", action="store_true")
    parser.add_argument("--center-dashes", action="store_true")
    parser.add_argument("--island-finish", action="store_true")
    parser.add_argument("--approach-paint", action="store_true")
    parser.add_argument("--turn-paint", action="store_true")
    parser.add_argument("--tapered-median", action="store_true")
    parser.add_argument("--gutter-extension", choices=("section", "both"))
    parser.add_argument("--south-dashes-reference", type=Path)
    parser.add_argument("--inscription-reference", type=Path)
    parser.add_argument("--vermilion-reference", type=Path)
    parser.add_argument("--white-reference", type=Path)
    parser.add_argument("--grove-finish-reference", type=Path)
    parser.add_argument("--flank-reference", type=Path)
    parser.add_argument("--flank-trial", choices=("core", "extended"))
    parser.add_argument("--gutters", action="store_true")
    parser.add_argument("--grove", action="store_true")
    parser.add_argument("--slim", action="store_true")
    parser.add_argument("--marker-finish", action="store_true")
    parser.add_argument("--park-control", type=Path)
    parser.add_argument("--margin", type=int, default=400)
    args = parser.parse_args()
    if args.tapered_median:
        if not (args.turn_paint and args.island_finish):
            parser.error("--tapered-median requires --turn-paint and --island-finish")
        from integrations import median_review, tapered_median
    if args.gutter_extension and not args.tapered_median:
        parser.error("--gutter-extension requires --tapered-median")
    if args.park_control and not args.gutters:
        parser.error("--park-control needs --gutters")
    if args.marker_finish and not args.slim:
        parser.error("--marker-finish requires --slim")
    if args.terrain_guard and not args.compact:
        parser.error("--terrain-guard requires --compact")
    if args.apron_edges and not args.aprons:
        parser.error("--apron-edges requires --aprons")
    if args.apron_review and not (args.apron_edges and args.compact):
        parser.error("--apron-review requires --apron-edges and --compact")
    if args.branch_apron and not args.apron_review:
        parser.error("--branch-apron requires --apron-review")
    if args.slip_road and not args.branch_apron:
        parser.error("--slip-road requires --branch-apron")
    if args.fork_paint and not (args.aprons and args.compact):
        parser.error("--fork-paint requires --aprons and --compact")
    if args.center_dashes and not (args.aprons and args.compact):
        parser.error("--center-dashes requires --aprons and --compact")
    if args.island_finish:
        if not (args.branch_apron and args.gutters):
            parser.error("--island-finish requires --branch-apron and --gutters")
        from integrations import island_finish
    if args.approach_paint and not (args.branch_apron and args.gutters):
        parser.error("--approach-paint requires --branch-apron and --gutters")
    if args.approach_paint:
        from integrations import approach_paint
    if args.turn_paint:
        if not (args.approach_paint and args.slip_road):
            parser.error("--turn-paint requires --approach-paint and --slip-road")
        from integrations import triangle_rim
    sparse = (
        args.vermilion_reference
        or args.inscription_reference
        or args.south_dashes_reference
    )
    if args.south_dashes_reference and not args.center_dashes:
        parser.error("--south-dashes-reference requires --center-dashes")
    if sparse:
        if not args.gutters:
            parser.error("Optional road cuts require --gutters")
        from integrations import (
            inscription_builder,
            south_dashes,
            vermilion,
            vermilion_control,
        )
    if args.grove_finish_reference and not (args.white_reference and args.grove):
        parser.error("--grove-finish-reference requires --grove and --white-reference")
    if args.white_reference:
        if not args.compact:
            parser.error("--white-reference requires --compact")
        from integrations import white_finish
    if args.flank_trial and not args.flank_reference:
        parser.error("--flank-trial requires --flank-reference")
    if args.flank_reference:
        if not (args.aprons and args.compact):
            parser.error("--flank-reference requires --aprons and --compact")
        from integrations import flank_builder

        trial = args.flank_trial or "extended"
    if args.gutters and not (args.slim and args.compact and args.aprons):
        parser.error("--gutters needs --aprons --slim --compact")
    if args.grove and not args.aprons:
        parser.error("--grove needs --aprons")
    if args.gutters:
        from integrations import gutter_builder
    if args.grove:
        from integrations import grove_builder
    if args.aprons:
        from integrations import apron
    if args.apron_review:
        from integrations import apron_review
    if args.branch_apron:
        from integrations import branch_apron
    if args.slip_road:
        from integrations import slip_road
    if args.fork_paint:
        from integrations import fork_paint
    if args.center_dashes:
        from integrations import center_dashes

    if args.report:
        from integrations import delineator

        report = json.loads(args.report.read_bytes())
        from integrations import grove_finish

        # Earlier validators see their original registered inputs only after the
        # complete terminal report has been matched against its own control.
        report = grove_finish.verify(args.stage, report, args.grove_finish_reference)
        delineator.verify(report["cell"]["visuals"], args.marker_finish)
        _require(
            ("touge_vermilion" in report["cell"]["visuals"])
            == bool(args.vermilion_reference)
            and ("touge_inscription" in report["cell"]["visuals"])
            == bool(args.inscription_reference)
            and ("touge_south_dashes" in report["cell"]["visuals"])
            == bool(args.south_dashes_reference),
            "Road cut selections and report disagree",
        )
        if sparse:
            print(
                "Road cut verification",
                vermilion_control.verify(
                    args.stage,
                    report,
                    args.vermilion_reference,
                    inscription_reference=args.inscription_reference,
                    south_reference=args.south_dashes_reference,
                ),
            )
        _require(
            ("touge_white" in report["cell"]["visuals"]) == bool(args.white_reference),
            "White paint selection and report disagree",
        )
        if args.white_reference:
            print(
                "White paint",
                white_finish.verify(args.stage, report, args.white_reference),
            )
        if args.park_control:
            from integrations import park_control

            print(
                "Service placement",
                park_control.check(
                    args.park_control,
                    args.stage,
                    args.report.parents[2] / "touge-markers.json",
                    report,
                )[0],
            )
        _require(
            ("touge_flank" in report["cell"]["visuals"]) == bool(args.flank_reference),
            "Flank selection and private report disagree",
        )
        _require(
            ("touge_approach_paint" in report["cell"]["visuals"])
            == args.approach_paint,
            "Approach paint selection and private report disagree",
        )
        if args.gutters:
            print("Flush lining", gutter_builder.verify(args.stage, report))
        if args.grove:
            result = grove_builder.verify(args.stage, report)
            _require(result["enabled"], "Missing far forest")
            print("Distant forest", result)
        if args.aprons:
            print(
                "Approach paving",
                apron.verify(args.stage, report, align_edges=args.apron_edges),
            )
        if args.branch_apron:
            branch = branch_apron.verify(args.stage, report)
            if args.slip_road:
                access = slip_road.verify(args.stage)
                print("Access paving", access["new_paving"], access["added_m2"])
                if args.turn_paint:
                    rim = triangle_rim.verify(args.stage)
                    print("Turn support", len(rim["faces"]), rim["added_m2"])
            print("Branch apron", {k: v for k, v in branch.items() if k != "groups"})
        elif args.apron_review:
            print("Reviewed approaches", apron_review.verify(args.stage, report))
        if args.center_dashes:
            print(
                "Centre gaps",
                center_dashes.verify(args.stage, report, include_fork=args.fork_paint),
            )
        elif args.fork_paint:
            print("Fork edge lines", fork_paint.verify(args.stage, report))
        if args.flank_reference:
            print(
                "Warm flanks",
                flank_builder.verify(
                    args.stage, report, reference=args.flank_reference, trial=trial
                ),
            )
        _require(
            ("touge_island_finish" in report["cell"]["visuals"]) == args.island_finish,
            "Island finish selection mismatch",
        )
        if args.island_finish:
            print("Island finish", island_finish.verify(args.stage, report))
        _require(
            ("touge_tapered_median" in report["cell"]["visuals"])
            == args.tapered_median,
            "Tapered median selection mismatch",
        )
        if args.tapered_median:
            row = median_review.registration(args.stage, report["cell"]["visuals"])
            verified = tapered_median.verify(args.stage, report)
            _require(verified["sha256"] == row["sha256"], "Stale tapered median")
            print("Tapered median", median_review.summary(row))
        from integrations import gutter_extension

        extra = gutter_extension.registration(args.stage, report["cell"]["visuals"])
        _require(
            (extra or {}).get("mode") == args.gutter_extension,
            "Gutter extension selection mismatch",
        )
        if extra:
            checked = gutter_extension.verify(args.stage, report)
            _require(checked["sha256"] == extra["sha256"], "Stale gutter extension")
            print("Gutter extension", gutter_extension.summary(extra))
        if args.approach_paint:
            paint_result = approach_paint.verify(args.stage, report)
            _require(
                paint_result.get("turn_paint", False) is args.turn_paint,
                "Turn paint selection mismatch",
            )
            print("Approach paint", paint_result)
        print(
            verify(
                args.stage,
                report,
                compact=args.compact,
                guard=args.terrain_guard,
                slim=args.slim,
                margin=args.margin,
                aprons=args.aprons,
            )
        )
        return
    if not (args.builder and args.work and args.survey):
        parser.error("Supply the builder, working folder and survey")
    if args.slim:
        private = marker_builder.prepare(
            args.builder, args.work, args.stage, args.survey, aprons=args.aprons
        )
        if args.marker_finish:
            from integrations import delineator

            delineator.patch(private)
    else:
        private = horizon_builder.prepare(args.builder, args.work)
    if args.margin != 400:
        source = private.with_name("Bounds.cs")
        source.write_text(
            bounds(source.read_text(encoding="utf8"), args.margin), encoding="utf8"
        )
    if args.compact:
        from touge.visual_grid import prepare

        prepare(args.stage, args.survey, guard=args.terrain_guard)
        stats = surface_info(args.stage)
        source = private.with_name("Visuals.cs")
        code = adapt(
            source.read_text(encoding="utf8"),
            stats["visual_sha256"],
            stats["collision_sha256"],
        )
        source.write_text(code, encoding="utf8")
        print("Independent render surface", stats, flush=True)
    if args.aprons:
        info = apron.prepare(args.stage, args.survey, align_edges=args.apron_edges)
        if args.apron_review:
            info = apron_review.prepare(args.stage, args.survey, info)
        if args.branch_apron:
            info = branch_apron.prepare(args.stage, args.survey, info)
        if args.slip_road:
            info = slip_road.prepare(args.stage, args.survey, info)
        if args.turn_paint:
            info = triangle_rim.prepare(args.stage, args.survey, info)
        apron.patch(private.with_name("Visuals.cs"), info)
    if args.gutters:
        plan = args.stage.parent.parent / "plant-plan.json"
        info = gutter_builder.prepare(
            args.stage,
            args.survey,
            args.work / "touge-markers.json",
            plant_plan=plan if plan.is_file() else None,
        )
        gutter_builder.patch(private.with_name("Visuals.cs"), info)
    if args.grove:
        grove_builder.patch(private.with_name("Visuals.cs"), args.stage)
    if args.fork_paint:
        info = fork_paint.prepare(args.stage, args.survey)
    # Both passes index the same paint faces. Transfer their union once.
    if args.center_dashes:
        info = center_dashes.prepare(
            args.stage, args.survey, include_fork=args.fork_paint
        )
        center_dashes.patch(private.with_name("Visuals.cs"), info)
    elif args.fork_paint:
        fork_paint.patch(private.with_name("Visuals.cs"), info)
    if args.flank_reference:
        info = flank_builder.prepare(
            args.stage, args.survey, args.flank_reference, trial=trial
        )
        _require(
            info.get("reference_gutter_extension", {}).get("mode")
            == args.gutter_extension,
            "Select the same gutter extension as the dry flank reference",
        )
        flank_builder.patch(private.with_name("Visuals.cs"), info)
        info_flank = info
    if args.approach_paint:
        info = approach_paint.prepare(args.stage, args.survey, turn=args.turn_paint)
        approach_paint.patch(private.with_name("Visuals.cs"), info)
    if args.island_finish:
        info = island_finish.prepare(args.stage)
        island_finish.patch(private.with_name("Visuals.cs"), info)
    if args.tapered_median:
        info = tapered_median.prepare(args.stage, args.survey)
        tapered_median.patch(private.with_name("Visuals.cs"), info)
    if args.gutter_extension:
        from integrations import gutter_extension

        extra = gutter_extension.prepare(
            args.stage,
            args.survey,
            args.work / "touge-markers.json",
            plant_plan=plan if plan.is_file() else None,
            mode=args.gutter_extension,
        )
        if args.flank_reference:
            _require(
                info_flank.get("reference_gutter_extension")
                == gutter_extension.signature(extra),
                "Terminal ground differs from the dry flank reference",
            )
        gutter_extension.patch(private.with_name("Visuals.cs"), extra)
    if args.park_control:
        from integrations import park_control

        park_control.patch(
            private, args.stage, args.work / "touge-markers.json", args.park_control
        )
    if sparse:
        dash, ink, red = vermilion_control.prepare(
            args.stage,
            args.survey,
            args.vermilion_reference,
            inscription_reference=args.inscription_reference,
            south_reference=args.south_dashes_reference,
        )
        if dash:
            south_dashes.patch(private.with_name("Visuals.cs"), dash)
        if ink:
            inscription_builder.patch(private.with_name("Visuals.cs"), ink)
        if red:
            vermilion.patch(private.with_name("Visuals.cs"), red)
    if args.white_reference:
        info = white_finish.prepare(args.stage, args.white_reference)
        white_finish.patch(private.with_name("Visuals.cs"), info)
    if args.grove_finish_reference:
        from integrations import grove_finish

        info = grove_finish.prepare(
            args.stage, args.survey, args.grove_finish_reference
        )
        grove_finish.patch(private.with_name("Visuals.cs"), info)
    horizon_builder.publish_project(args.builder, args.work, private)


if __name__ == "__main__":
    main()
