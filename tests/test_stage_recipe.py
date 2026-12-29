"""The private recipe compiler only reads registered sources and emits data."""

import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from touge.project import builder_ids

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import stage_recipe as recipe
finally:
    sys.path.pop(0)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "A B"
    root.mkdir()
    (root / "scripts").mkdir()
    (root / "routes").mkdir()
    for item in (recipe.BUILDER, "routes/skyline.recipe.toml"):
        (root / item).write_bytes((recipe.ROOT / item).read_bytes())
    monkeypatch.setattr(recipe, "ROOT", root)
    return root


def add_common_inputs(root):
    for entry in recipe.plan("skyline")["requires"]:
        for item in entry.get("paths", []):
            (root / item).parent.mkdir(exist_ok=True, parents=True)
            (root / item).touch()


def write(repo, body, project="hill-2"):
    path = repo / "routes" / f"{project}.recipe.toml"
    path.write_text(f'schema = 1\nproject = "{project}"\n' + body, encoding="utf8")
    return path


def test_generic_fit_only_by_default_and_no_side_effects(repo, monkeypatch, capsys):
    path = write(repo, '[[step]]\nname = "check"')
    (repo / "stamp").write_text("untouched")
    before = sorted(repo.rglob("*"))
    monkeypatch.setenv("ACR_GAME_DIR", "PRIVATE_VALUE")
    monkeypatch.setattr(
        subprocess, "Popen", lambda *a, **k: pytest.fail("process started")
    )
    recipe.main(["hill-2"])
    output = capsys.readouterr().out
    assert "PRIVATE_VALUE" not in output and "skyline" not in output
    data = json.loads(output)
    assert data["plan_only"] and data == recipe.plan("hill-2")
    assert data["recipe_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert (
        data["builder_sha256"]
        == hashlib.sha256((repo / recipe.BUILDER).read_bytes()).hexdigest()
    )
    location, identity = builder_ids("hill-2", False)
    assert data["steps"][0]["argv"] == [
        "pwsh",
        "-NoProfile",
        "-File",
        "scripts/build-stage.ps1",
        "-Ir",
        "build/hill-2/stage",
        "-Id",
        identity,
        "-LocationRow",
        location,
    ]
    assert data["requires"][1]["paths"] == []
    assert data["steps"][0]["status"] == "blocked"
    assert "build/hill-2/stage/collision.glb" in data["steps"][0]["missing_inputs"]
    assert (
        sorted(repo.rglob("*")) == before
        and (repo / "stamp").read_text() == "untouched"
    )


def test_skyline_paint_and_planting_contract(repo, monkeypatch):
    add_common_inputs(repo)
    monkeypatch.setenv("ACR_USMAP", "PRIVATE_VALUE")
    plan = recipe.plan("skyline", "b21", ["b20=45", "b21=46"], ["b20"])
    assert [s["name"] for s in plan["steps"]] == ["b20", "b21"]
    dry, paint = plan["steps"]
    assert dry["status"] == "requires_review"
    assert not dry["missing_inputs"] and not dry["unbound_slots"]
    assert paint["status"] == "blocked"
    assert paint["unbound_slots"] == ["<b20.paths.json>"]
    assert paint["missing_inputs"] == ["routes/skyline.flank-paint.toml"]
    assert dry["argv"] == [
        "pwsh",
        "-NoProfile",
        "-File",
        "scripts/build-stage.ps1",
        "-Ir",
        "build/skyline/stage",
        "-Id",
        "TougeSkylinePilot",
        "-LocationRow",
        "TougeSkyline",
        "-MaxLengthM",
        "15000",
        "-WorldMarginM",
        "600",
        "-Ridge",
        "balanced",
        "-Walls",
        "weathered",
        "-Relief",
        "refined",
        "-LeafStrength",
        "0.73",
        "-SlimMarkers",
        "-CompactSurface",
        "-Aprons",
        "-Foothills",
        "-Fixtures",
        "-ApronEdges",
        "-ApronReview",
        "-BranchApron",
        "-ForkPaint",
        "-CenterDashes",
        "-Island",
        "-Grove",
        "-CanopyShade",
        "-GroveDetail",
        "-TerrainGuard",
        "-Gutters",
        "-Package",
        "-Review",
        "-ArchiveNumber",
        "45",
        "-CompareInstalled",
    ]
    assert paint["argv"] == dry["argv"][:-5] + [
        "-FlankTrial",
        "extended",
        "-FlankReference",
        "<b20.paths.json>",
        "-Package",
        "-Review",
        "-ArchiveNumber",
        "46",
    ]
    assert "PRIVATE_VALUE" not in json.dumps(plan)
    assert paint["requires"][0]["from"] == "b20"
    assert paint["requires"][0]["register"] == "routes/skyline.flank-paint.toml"
    assert "routes/skyline.branch.toml" in plan["requires"][1]["paths"]
    chain = recipe.plan("skyline", "b24")["steps"]
    assert [s["name"] for s in chain] == ["b20", "b22", "b23", "b24"]
    assert all("-ArchiveNumber" not in s["argv"] for s in chain)
    planted = chain[-1]
    assert planted["depends_on"] == ["b20", "b22", "b23"]
    assert [item["slot"] for item in planted["requires"] if "slot" in item] == [
        "<b20.paths.json>",
        "<b22.paths.json>",
        "<b23.plant-plan.json>",
    ]
    plant = planted["requires"][2]
    assert (
        plant["density"] == "lean"
        and plant["green_banks"]
        and plant["fringe_cap"] == 11
    )


def test_missing_parameter_blocks_steps_and_dependents(repo):
    add_common_inputs(repo)
    path = repo / recipe.BUILDER
    # A similarly named body variable, parameter with the wrong type, or a
    # commented declaration is insufficient.
    path.write_text(
        "param(\n[switch]$FlankReference,\n# [string]$FlankTrial\n)\n$FlankTrial = 1"
    )
    dry, paint = recipe.plan("skyline", "b21")["steps"]
    assert dry["status"] == paint["status"] == "blocked"
    assert paint["blocked_by"] == ["b20"]
    assert {"FlankReference", "FlankTrial"} <= set(paint["unsupported_parameters"])


def test_sign_finish_requires_the_survey_and_stays_off_by_default(repo):
    assert all(
        "-SignFinish" not in step["argv"] for step in recipe.plan("skyline")["steps"]
    )
    options = "[options]\nsign_finish = true\n"
    control = '[[step]]\nname="dry"\nmode="review"'
    write(repo, options + control, "skyline")
    with pytest.raises(ValueError, match="fixtures"):
        recipe.plan("skyline")
    script = options + "fixtures = true\n" + control
    write(repo, script, "skyline")
    row = recipe.plan("skyline")["steps"][0]
    assert not row["unsupported_parameters"]
    assert "-Fixtures" in row["argv"] and "-SignFinish" in row["argv"]
    write(repo, script)
    with pytest.raises(ValueError, match="Skyline"):
        recipe.plan("hill-2")


def test_unresolved_private_inputs_are_blocked_even_with_registers(repo):
    add_common_inputs(repo)
    (repo / "routes/skyline.flank-paint.toml").touch()
    dry, paint = recipe.plan("skyline", "b21")["steps"]
    assert not paint["missing_inputs"] and not paint["blocked_by"]
    assert paint["status"] == "blocked" and paint["unbound_slots"]
    (repo / "data/processed/skyline/cloud.npz").unlink()
    dry, paint = recipe.plan("skyline", "b21")["steps"]
    assert dry["status"] == "blocked"
    assert dry["missing_inputs"] == ["data/processed/skyline/cloud.npz"]
    assert paint["blocked_by"] == ["b20"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows argument parsing")
def test_windows_slots_stay_one_argument_no_shell(repo):
    import ctypes as c

    # In-memory example only. No process, file or game is opened for these paths.
    final = recipe.plan("skyline", "b24")["steps"][-1]
    replacements = dict(
        zip(
            final["unbound_slots"],
            [
                r"C:\A B\x.json",
                r"C:\A B\(1) & 2\paths.json",
                r"C:\A B\緑\lean plants.json",
            ],
            strict=True,
        )
    )
    argv = [replacements.get(arg, arg) for arg in final["argv"]]
    parse = c.WinDLL("shell32").CommandLineToArgvW
    parse.argtypes = [c.c_wchar_p, c.POINTER(c.c_int)]
    parse.restype = c.POINTER(c.c_wchar_p)
    count = c.c_int()
    values = parse(subprocess.list2cmdline(argv), c.byref(count))
    assert values
    try:
        assert values[: count.value] == argv
    finally:
        free = c.WinDLL("kernel32").LocalFree
        free.argtypes = [c.c_void_p]
        free.restype = c.c_void_p
        assert free(values) is None


def test_reversed_declaration_order(repo):
    write(
        repo,
        """
[options]
compact_surface = true
aprons = true
[[step]]
name = "plants"
mode = "package"
plant_from = "paint"
flank_reference = "dry"
flank_trial = "core"
[[step]]
name = "paint"
mode = "review"
flank_reference = "dry"
flank_trial = "core"
[[step]]
name = "dry"
mode = "package"
""",
    )
    steps = recipe.plan("hill-2")["steps"]
    assert [s["name"] for s in steps] == ["dry", "paint", "plants"]
    assert "core" in steps[-1]["argv"] and "-Review" not in steps[-1]["argv"]
    assert "-CompareInstalled" not in steps[-1]["argv"]


@pytest.mark.parametrize(
    "bad", ["../foo", "C:/bad", "a;b", "h\n", "a.b", "-File", "CON", "NUL"]
)
def test_unsafe_name_rejected_before_file_access(repo, bad):
    with pytest.raises(ValueError, match="local project"):
        recipe.plan(bad)


@pytest.mark.parametrize(
    "entry",
    [
        'script = "elsewhere.ps1"',
        'game = "PRIVATE_VALUE"',
        'args = ["-Game"]',
        'ir = "../private"',
        'stage_id = "-File"',
        "compare_installed = true",
        "[options]\nmax_length_m = true",
        "[options]\nworld_margin_m = 801",
        "[options]\nmax_length_m = 0",
        "[options]\nleaf_strength = 0.73",
        '[options]\nridge = "source; bad"',
        "[options]\naprons = 1",
        "[options]\ngrove_detail = true",
        "[options]\nbranch_apron = true",
        "[options]\nslip_road = true",
        "[options]\ngutters = true",
        "[options]\nterrain_guard = true",
        '[options]\nleaf_strength = "0.73"',
        "[options]\ncanopy_shade = true",
        '[options]\ngrove=true\nfoothills=true\naprons=true\nridge="lean"',
    ],
)
def test_reject_unknown_fields_injection_and_wrong_types(repo, entry):
    write(repo, entry + '\n[[step]]\nname="a"')
    with pytest.raises(ValueError) as exc:
        recipe.plan("hill-2")
    assert "PRIVATE_VALUE" not in str(exc.value)


def test_reject_malformed_schema_and_toml(repo):
    path = write(repo, '[[step]]\nname="one"')
    text = path.read_text()
    for change in (
        text.replace("= 1", "= true"),
        text.replace("hill-2", "skyline"),
        "[PRIVATE_VALUE",
    ):
        path.write_text(change)
        with pytest.raises(ValueError) as exc:
            recipe.plan("hill-2")
        assert "PRIVATE_VALUE" not in str(exc.value)


def test_unknown_private_arguments_do_not_echo_paths(repo, capsys):
    with pytest.raises(SystemExit) as exc:
        recipe.main(["skyline", "--game", "PRIVATE_VALUE"])
    assert exc.value.code == 2
    result = capsys.readouterr()
    assert not result.out and "PRIVATE_VALUE" not in result.err


@pytest.mark.parametrize(
    "args",
    [
        ["b20=1", "b21=1"],
        ["b20=1", "b20=2"],
        ["b23=3"],
        ["b20=0"],
        ["b20=10000"],
        ["b20=2;foo"],
        ["b20=-1"],
        ["b20=01"],
    ],
)
def test_archive_validation(repo, args):
    with pytest.raises(ValueError):
        recipe.plan("skyline", "b21", args)


def test_existing_archive_and_installed_guards(repo):
    path = repo / "site/generated/projects/skyline/history/b7"
    path.mkdir(parents=True)
    with pytest.raises(ValueError, match="Archive exists"):
        recipe.plan("skyline", "b20", ["b20=7"])
    with pytest.raises(ValueError, match="numbered"):
        recipe.plan("skyline", "b20", compare=["b20"])
    write(repo, '[[step]]\nname="a"\nmode="review"')
    with pytest.raises(ValueError, match="numbered"):
        recipe.plan("hill-2", "a", ["a=1"], ["a"])


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("b20", {"name": "b21"}, "Duplicate"),
        ("b20", {"mode": "fit"}, "dry package"),
        ("b20", {"flank_reference": "b21", "flank_trial": "core"}, "Cyclic"),
        ("b21", {"flank_reference": "absent"}, "Unknown"),
        ("b21", {"flank_trial": "island"}, "flank_trial"),
        ("b21", {"flank_trial": None}, "flank_trial"),
        ("b21", {"plant_from": "../path"}, "local project"),
        ("b21", {"mode": "fit"}, "References require"),
        ("b22", {"coping_control": "b21"}, "untreated"),
        ("b23", {"flank_reference": "b20"}, "Mismatched coping"),
        ("b24", {"flank_trial": "core"}, "match dry paint"),
        ("b24", {"plant_from": "b22"}, "match dry paint"),
        ("b24", {"fringe_cap": 33}, "fringe_cap"),
        ("b24", {"green_banks": 1}, "green_banks"),
    ],
)
def test_control_failures(repo, name, change, message):
    data = tomllib.loads((repo / "routes/skyline.recipe.toml").read_text())
    row = next(s for s in data["step"] if s["name"] == name)
    row.update(change)
    with pytest.raises(ValueError, match=message):
        recipe._steps(data["step"], data["options"], None)


def test_approach_recipe_is_opt_in_and_needs_its_register(repo):
    with pytest.raises(ValueError, match="approach_paint needs"):
        recipe._options({"approach_paint": True})
    path = repo / "routes/skyline.recipe.toml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "[options]", "[options]\napproach_paint = true"
        ),
        encoding="utf-8",
    )
    plan = recipe.plan("skyline")
    assert any("-ApproachPaint" in row["argv"] for row in plan["steps"])
    assert any(
        "routes/skyline.approach-paint.toml" in row.get("paths", [])
        for row in plan["requires"]
    )


def test_cables_and_poles_reuse_only_matching_dry_steps(repo):
    path = repo / "routes/skyline.recipe.toml"
    body = path.read_text(encoding="utf8").split('name = "b23"')[0]
    stages = """
name = "cables"
mode = "review"
coping_control = "b20"
chord_control = "b22"
utility_spans = true

[[step]]
name = "painted"
mode = "review"
coping_control = "b20"
chord_control = "b22"
utility_spans = true
flank_reference = "cables"
flank_trial = "extended"
"""
    path.write_text(body + stages, encoding="utf8")
    steps = recipe.plan("skyline", target="painted")["steps"]
    for item in steps[-2:]:
        assert "-UtilitySpans" in item["argv"]
        arg = item["argv"].index("-ChordControl")
        assert item["argv"][arg + 1] == "<b22.paths.json>"
        assert "routes/skyline.utility.toml" in item["missing_inputs"]
    for old, replacement, error in [
        ("utility_spans = true", "utility_spans = false", "treatment must match"),
        ("utility_spans = true", 'utility_spans = "yes"', "boolean"),
        ('chord_control = "b22"', 'chord_control = "b20"', "Mismatched coping"),
        ('chord_control = "b22"', "", "treatment must match"),
    ]:
        path.write_text(body + stages.replace(old, replacement, 1), encoding="utf8")
        with pytest.raises(ValueError, match=error):
            recipe.plan("skyline")


def test_camera_control_can_share_the_untreated_coping_slot(repo):
    path = repo / "routes/skyline.recipe.toml"
    initial = path.read_text("utf8")
    reviewed = """
[[step]]
name = "spans"
mode = "review"
coping_control = "b20"
chord_control = "b22"
utility_spans = true
utility_camera_control = "b20"
"""
    painted = (
        reviewed.replace('"spans"', '"painted"')
        + """
flank_reference = "spans"
flank_trial = "extended"
"""
    )
    path.write_text(initial + reviewed + painted, encoding="utf8")
    items = recipe.plan("skyline", "painted")["steps"]
    assert [s["name"] for s in items] == ["b20", "b22", "spans", "painted"]
    assert items[-2]["depends_on"] == ["b20", "b22"]
    for row in items[-2:]:
        idx = row["argv"].index("-UtilityCameraControl")
        assert row["argv"][idx + 1] == "<b20.paths.json>"
        assert row["unbound_slots"].count("<b20.paths.json>") == 1
        assert not row["unsupported_parameters"]
        assert "routes/skyline.utility-camera.toml" in row["missing_inputs"]
        assert "-UtilitySpans" in row["argv"]
    for old, new, reason in [
        ('utility_camera_control = "b20"', "", "Replay treatment"),
        (
            'utility_camera_control = "b20"',
            'utility_camera_control = "b21"',
            "Replay control",
        ),
        ("utility_spans = true", "utility_spans = false", "needs utility_spans"),
    ]:
        path.write_text(initial + reviewed + painted.replace(old, new), encoding="utf8")
        with pytest.raises(ValueError, match=reason):
            recipe.plan("skyline")


@pytest.mark.parametrize("choice", ["measured", "survey"])
def test_path_fence_per_step_respects_dry_and_flank_controls(repo, choice):
    path = repo / "routes/skyline.recipe.toml"
    initial = path.read_text("utf8")
    first = f"""
[[step]]
name = "fence"
mode = "review"
coping_control = "b20"
chord_control = "b22"
utility_spans = true
utility_camera_control = "b20"
path_fence = "{choice}"
"""
    later = (
        first.replace('"fence"', '"painted"')
        + """
flank_reference = "fence"
flank_trial = "extended"
"""
    )
    path.write_text(initial + first + later, encoding="utf8")
    items = recipe.plan("skyline", "painted")["steps"]
    assert all("-PathFence" not in i["argv"] for i in items[:-2])
    for i in items[-2:]:
        assert i["argv"][i["argv"].index("-PathFence") + 1] == choice
        assert "routes/skyline.path-fence.toml" in i["missing_inputs"]
        assert not i["unsupported_parameters"]
    path.write_text(
        initial + first + later.replace(f'path_fence = "{choice}"', ""), encoding="utf8"
    )
    with pytest.raises(ValueError, match="Path fence treatment"):
        recipe.plan("skyline", "painted")


@pytest.mark.parametrize("bad", ["true", '"raw"', '"survey -Package"'])
def test_path_fence_reject_unknown_choice(repo, bad):
    write(
        repo,
        f'[options]\ncompact_surface = true\n[[step]]\nname = "fence"\nmode = "package"\npath_fence = {bad}',
    )
    with pytest.raises(ValueError, match="Choose path_fence"):
        recipe.plan("hill-2")


def test_path_fence_not_in_registration_control(repo):
    write(
        repo,
        """
[options]
compact_surface = true
slim_markers = true
aprons = true
gutters = true
[[step]]
name = "dry"
mode = "review"
path_fence = "measured"
[[step]]
name = "fit"
mode = "review"
chord_control = "dry"
""",
    )
    with pytest.raises(ValueError, match="Dry controls"):
        recipe.plan("hill-2")
