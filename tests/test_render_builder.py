"""Private rendering hooks cannot redirect the collision writer or its probes."""

import json
import sys
from pathlib import Path

import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import render_builder as render
finally:
    sys.path.pop(0)


def test_render_read_only():
    scan = 'new SurfaceGrid(Path.Combine(ir.Dir, "collision.glb"), pl)'
    src = scan + "\n" + render.HOOK
    code = render.adapt(src, "a" * 64, "b" * 64)
    assert code.startswith(scan)
    assert "new Glb(renderPath)" in code
    assert "touge_surface_sha256" in code and "TougeDigest(" in code
    for bad in ("", src * 2):
        with pytest.raises(ValueError, match="ambiguous"):
            render.adapt(bad, "a" * 64, "b" * 64)
    with pytest.raises(ValueError, match="digest"):
        render.adapt(src, "X" * 64, "b" * 64)


def example(folder):
    (folder / "stage.json").write_text(
        json.dumps({"id": "s", "gates": [{"distance": 0, "left": [], "right": []}]})
    )
    (folder / "collision.glb").write_bytes(b"original")
    dest = folder / "render"
    dest.mkdir()
    visual = dest / "touge_surface.glb"
    visual.write_bytes(b"drawing")
    stats = {
        "road": {"max_plan_m": 0.007, "max_height_m": 0.0019, "max_span_m": 1.2},
        "open_interior_edges": 0,
        "max_shared_gap_m": 0,
        "attachment_edges": 20,
        "triangles": 70,
        "source_triangles": 142,
        "collision_sha256": sha(folder / "collision.glb"),
        "visual_sha256": sha(visual),
    }
    (dest / "touge_surface.json").write_text(json.dumps(stats))
    return {
        "stage": "s",
        "options": {"bounds_margin_m": 400},
        "cell": {
            "visuals": {
                "touge_surface_sha256": sha(visual),
                "edge_posts": 2,
                "touge_post_width_m": 0.15,
                "triangles_total": 200,
            }
        },
        "baked": {
            "dr2_cropped": 0,
            "dr2_triangles_per_material": {"TSD+": 100, "GRS+": 40, "RoadLine": 2},
        },
    }


@pytest.mark.parametrize("file", ["collision.glb", "render/touge_surface.glb"])
def test_bind_visual_and_physics(tmp_path, file):
    result = example(tmp_path)
    assert (
        render.verify(tmp_path, result, compact=True, slim=True)["visual_triangles"]
        == 200
    )
    (tmp_path / file).write_bytes(b"different")
    with pytest.raises(ValueError, match="Changed geometry"):
        render.verify(tmp_path, result, compact=True, slim=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("open_interior_edges", 1),
        ("max_shared_gap_m", 0.03),
        ("max_height_m", 0.003),
        ("max_plan_m", 0.009),
        ("max_span_m", 1.3),
    ],
)
def test_reject_invalid_geometry(tmp_path, field, value):
    example(tmp_path)
    audit = tmp_path / "render/touge_surface.json"
    obj = json.loads(audit.read_bytes())
    (obj if field in obj else obj["road"])[field] = value
    audit.write_text(json.dumps(obj))
    with pytest.raises(ValueError, match="Unverified visual"):
        render.surface_info(tmp_path)


def test_no_silent_visual_fallback(tmp_path):
    report = example(tmp_path)
    report["cell"]["visuals"].pop("touge_surface_sha256")
    with pytest.raises(ValueError, match="Unmatched"):
        render.verify(tmp_path, report, compact=True, slim=True)
    report["cell"]["visuals"]["edge_posts"] = 4
    with pytest.raises(ValueError, match="slim markers"):
        render.verify(tmp_path, report, compact=False, slim=True)


def test_reject_cropped_service_area_and_stale_world(tmp_path):
    report = example(tmp_path)
    for margin, cropped in [(600, 0), (400, 2199)]:
        report["baked"]["dr2_cropped"] = cropped
        with pytest.raises(ValueError, match="Placement margin"):
            render.verify(tmp_path, report, compact=True, slim=True, margin=margin)


def test_margin_hook_refuses_unrecognized_source():
    with pytest.raises(ValueError, match="Unknown Bounds"):
        render.bounds("public const double DefaultMarginM = 400;", 600)
    with pytest.raises(ValueError, match="physics margin"):
        render.bounds("", 10000)
    local = Path(".work/acr/ACRMapGenerator/builder/tools/acr-ref/Bounds.cs")
    if local.exists():
        raw = local.read_text(encoding="utf8")
        assert render.bounds(raw, 600) == raw.replace(
            "DefaultMarginM = 400;", "DefaultMarginM = 600;"
        )


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ("--aprons --compact --apron-review", "--apron-review requires"),
        ("--aprons --compact --apron-edges --branch-apron", "--branch-apron requires"),
        ("--slip-road", "--slip-road requires --branch-apron"),
        ("--aprons --apron-edges --apron-review", "--apron-review requires"),
        ("--aprons --fork-paint", "--fork-paint requires"),
        ("--compact --fork-paint", "--fork-paint requires"),
        ("--compact --center-dashes", "--center-dashes requires"),
        ("--terrain-guard", "--terrain-guard requires"),
        ("--aprons --center-dashes", "--center-dashes requires"),
    ],
)
def test_junction_edits_require_registered_surfaces(
    monkeypatch, capsys, options, message
):
    monkeypatch.setattr(sys, "argv", ["render_builder.py", "stage", *options.split()])
    with pytest.raises(SystemExit) as stop:
        render.main()
    assert stop.value.code == 2
    assert message in capsys.readouterr().err


def test_junction_report_checks_visual_edits_separately(monkeypatch, tmp_path):
    from integrations import apron, apron_review, fork_paint

    report = tmp_path / "report.json"
    report.write_text(json.dumps(example(tmp_path)))
    calls = []
    for module in (apron, apron_review, fork_paint):
        monkeypatch.setattr(
            module,
            "verify",
            lambda stage, data, name=module.__name__, **kwargs: calls.append(
                (name, stage, data["baked"]["dr2_triangles_per_material"]["RoadLine"])
            ),
        )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "render_builder.py",
            str(tmp_path),
            "--report",
            str(report),
            "--aprons",
            "--apron-edges",
            "--compact",
            "--apron-review",
            "--fork-paint",
        ],
    )
    render.main()
    assert calls == [
        (m.__name__, tmp_path, 2) for m in (apron, apron_review, fork_paint)
    ]


@pytest.mark.parametrize("with_fork", [False, True])
def test_center_dashes_check_one_transfer(tmp_path, monkeypatch, with_fork):
    from integrations import apron, center_dashes, fork_paint

    report = tmp_path / "report.json"
    report.write_text(json.dumps(example(tmp_path)))
    monkeypatch.setattr(apron, "verify", lambda *args, **kwargs: {})
    monkeypatch.setattr(
        fork_paint, "verify", lambda *args: pytest.fail("second transfer")
    )
    calls = []

    def once(stage, data, *, include_fork):
        calls.append((stage, include_fork))
        return {}

    monkeypatch.setattr(center_dashes, "verify", once)
    flags = ["--compact", "--aprons", "--center-dashes"]
    if with_fork:
        flags.append("--fork-paint")
    monkeypatch.setattr(
        sys,
        "argv",
        ["render_builder.py", str(tmp_path), "--report", str(report), *flags],
    )
    render.main()
    assert calls == [(tmp_path, with_fork)]


def test_guard_must_match_selection_and_preserve_checked_error(tmp_path):
    report = example(tmp_path)
    path = tmp_path / "render" / "touge_surface.json"
    stats = json.loads(path.read_bytes())
    with pytest.raises(ValueError, match="Mismatch in shoulder"):
        render.verify(tmp_path, report, compact=True, slim=True, guard=True)
    summary = {
        "before": {"over_20cm": 5, "max_m": 0.32},
        "after": {"over_20cm": 0, "max_m": 0.102},
        "added_triangles": 18,
    }
    stats["terrain"] = {"guard": summary}
    path.write_text(json.dumps(stats))
    render.verify(tmp_path, report, compact=True, slim=True, guard=True)
    with pytest.raises(ValueError, match="Mismatch in shoulder"):
        render.verify(tmp_path, report, compact=True, slim=True)
    for changed in ({"max_m": 0.35}, {"over_20cm": 6}):
        summary["after"] = {"over_20cm": 0, "max_m": 0.102, **changed}
        path.write_text(json.dumps(stats))
        with pytest.raises(ValueError, match="Unverified shoulder"):
            render.verify(tmp_path, report, compact=True, slim=True, guard=True)


@pytest.mark.parametrize("trial", ["core", "extended"])
def test_select_flank_reference_after_combined_paint(tmp_path, monkeypatch, trial):
    from integrations import apron, center_dashes, flank_builder

    report = tmp_path / "build.json"
    data = example(tmp_path)
    data["cell"]["visuals"]["touge_flank"] = {}
    report.write_text(json.dumps(data))
    control = tmp_path / "paths.json"
    calls = []

    def paint(*args, include_fork):
        calls.append(("paint", include_fork))

    def flanks(stage, data, *, reference, trial):
        calls.append(("flank", stage, reference, trial))

    monkeypatch.setattr(apron, "verify", lambda *args, **kwargs: None)
    monkeypatch.setattr(center_dashes, "verify", paint)
    monkeypatch.setattr(flank_builder, "verify", flanks)
    argv = [
        "render_builder.py",
        str(tmp_path),
        "--report",
        str(report),
        "--compact",
        "--aprons",
        "--center-dashes",
        "--fork-paint",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(ValueError, match="Flank selection"):
        render.main()
    argv.extend(["--flank-reference", str(control)])
    if trial == "core":
        argv.extend(["--flank-trial", "core"])
    render.main()
    assert calls == [("paint", True), ("flank", tmp_path, control, trial)]


@pytest.mark.parametrize(
    "args", [["--flank-trial", "extended"], ["--flank-reference", "ref"]]
)
def test_flank_selection_requires_matching_baseline_and_surface(
    tmp_path, monkeypatch, args
):
    monkeypatch.setattr(sys, "argv", ["render_builder.py", str(tmp_path), *args])
    with pytest.raises(SystemExit):
        render.main()


def test_approach_requires_gutter_and_branch_and_checks_last(
    tmp_path, monkeypatch, capsys
):
    from integrations import (
        approach_paint,
        apron,
        branch_apron,
        center_dashes,
        flank_builder,
        gutter_builder,
    )

    data = example(tmp_path)
    report = tmp_path / "report.json"
    args = [
        "render_builder.py",
        str(tmp_path),
        "--report",
        str(report),
        "--approach-paint",
    ]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        render.main()
    assert "--approach-paint requires" in capsys.readouterr().err
    args.extend(
        [
            "--slim",
            "--compact",
            "--aprons",
            "--apron-edges",
            "--apron-review",
            "--branch-apron",
            "--gutters",
            "--fork-paint",
            "--center-dashes",
            "--flank-reference",
            "control",
        ]
    )
    visual = data["cell"]["visuals"]
    visual["touge_flank"] = {}
    report.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Approach paint selection"):
        render.main()
    visual["touge_approach_paint"] = {}
    report.write_text(json.dumps(data))
    calls = []
    modules = [
        gutter_builder,
        apron,
        branch_apron,
        center_dashes,
        flank_builder,
        approach_paint,
    ]
    for module in modules:

        def check(*args, _module=module, **kwargs):
            calls.append(_module)
            return {}

        monkeypatch.setattr(module, "verify", check)
    monkeypatch.setattr(render, "verify", lambda *args, **kwargs: {})
    render.main()
    assert calls == modules
    args.remove("--approach-paint")
    with pytest.raises(ValueError, match="Approach paint selection"):
        render.main()
