"""Offline composition checks for manifest-bound native vegetation trials."""

import json
from pathlib import Path

import pytest

from touge.project import sha


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import visual_planting as plants

    ir = tmp_path / "ir"
    survey = tmp_path / "region"
    preview = tmp_path / "preview"
    manifest = plants._save(
        tmp_path,
        "paths",
        {
            "prepared": "ir",
            "report": "build.json",
            "markers": "markers.json",
        },
    )
    hashes = {}
    for key in (*plants.visual_native.INPUTS, plants.visual_native.APRON):
        p = ir / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(key.encode())
        hashes[key] = sha(p)
    for key in ("report", "markers"):
        hashes[key] = sha(
            plants._save(tmp_path, "build" if key == "report" else key, {})
        )
    survey.mkdir()
    for key in ("mesh.npz", "road.npz", "scenery.geojson", "scenery.sqlite"):
        p = survey / key
        p.write_bytes(key.encode())
        if key != "scenery.sqlite":
            hashes[key] = sha(p)
    plants._save(preview, "index", {"hashes": hashes, "length": 400})
    return plants, (manifest, preview, survey, tmp_path / "result")


@pytest.mark.parametrize(
    "name", ["markers.json", "build.json", "ir/stage.json", "region/mesh.npz"]
)
def test_crossed_build_and_survey_rejected_before_generation(inputs, name):
    module, args = inputs
    (args[0].parent / name).write_bytes(b"stale")
    with pytest.raises(ValueError, match="Stale preview"):
        module.generate(*args, targets=[[40000, -87000, 3220]])
    assert not args[-1].exists()


def test_missing_manifest_marker_pin_is_rejected(inputs):
    module, args = inputs
    paths = json.loads(args[0].read_bytes())
    del paths["markers"]
    args[0].write_text(json.dumps(paths))
    with pytest.raises(ValueError, match="Incomplete"):
        module._control(*args[:3])


@pytest.mark.parametrize(
    "options",
    [
        {"upper_start": 0, "tall": True},
        {"upper_start": 0, "upper_end": 30, "side": "left"},
        {"upper_start": 0, "upper_end": 30, "side": "left", "tall": True},
        {"stand": [5, 4], "cap": 3},
        {"stand": [-10, 40], "cap": 101},
        {"cap": 2},
    ],
)
def test_incomplete_options_leave_no_output(inputs, options):
    module, args = inputs
    with pytest.raises(ValueError):
        module.generate(*args, targets=[[40000, -87000, 3220]], **options)
    assert not args[-1].exists()


def fake_stages(module, monkeypatch):
    def pair(*args, **kwargs):
        return {name: {"name": name} for name in ("lean", "mixed")}

    def plan(ir, survey, preview, source, *, tall, stable_sites, check_feet):
        name = json.loads(source.read_bytes())["name"]
        assert source.stem == name
        return {
            "plan": {"name": name, "sites": [1], "lod0_triangles": 27, "tall": tall},
            "plan_sha256": name,
        }

    monkeypatch.setattr(
        module.verge_corridor, "generate", lambda *a, **kw: {"profile": kw["profile"]}
    )
    monkeypatch.setattr(module.verge_banks, "generate", pair)
    monkeypatch.setattr(module.verge_undergrowth, "generate", pair)
    monkeypatch.setattr(module.visual_native, "plan", plan)
    monkeypatch.setattr(
        module.visual_native, "_read_plan", lambda trial, ir: trial["plan"]
    )


def test_inputs_cannot_change_during_a_pass(inputs, monkeypatch):
    module, args = inputs
    fake_stages(module, monkeypatch)

    def change(result, prepared, trial):
        with args[0].open("a") as stream:
            stream.write(" ")
        return result

    monkeypatch.setattr(module.visual_native, "allow_refined", change)
    with pytest.raises(ValueError, match="Control changed"):
        module.generate(*args, targets=[[40000, -87000, 3220]], allow_refined=args[1])
    assert not args[-1].exists()


def test_dual_profile_uses_each_own_refined_parent(inputs, monkeypatch):
    module, args = inputs
    fake_stages(module, monkeypatch)

    def refine(result, prepared, trial):
        result["plan"]["refined"] = True
        return result

    def woods(ir, survey, preview, source, ground, **opts):
        result = json.loads(ground.read_bytes())
        assert source.parent.name == "upper"
        assert result["plan"]["name"] == source.stem == ground.stem
        assert result["plan"]["refined"] and result["plan"]["tall"]
        assert (
            opts["span"] == [-10, 40] and opts["cap"] == 12 and opts["side"] == "left"
        )
        result["plan"]["stand"] = {"stats": {"lod0_triangles": 1280, "added": 1}}
        return result

    monkeypatch.setattr(module.visual_native, "allow_refined", refine)
    monkeypatch.setattr(module.visual_woods, "generate", woods)
    options = {
        "targets": [[40000, -87000, 3220]],
        "tall": True,
        "dual": True,
        "allow_refined": args[1],
        "upper_cloud": args[2] / "wide.npz",
        "upper_start": 0,
        "upper_end": 50,
        "side": "left",
        "stand": [-10, 40],
        "cap": 12,
    }
    result = module.generate(*args, **options)
    assert json.loads((args[-1] / "report.json").read_bytes()) == result
    assert set(result["plans"]) == {"lean", "mixed"}
    for name, plan in result["plans"].items():
        assert plan["sha256"] == sha(args[-1] / (name + ".json"))
        assert plan["trees"] == 1 and plan["lod0_triangles"] == 1307
    with pytest.raises(ValueError, match="new output"):
        module.generate(*args, **options)


def test_lean_only_still_uses_registered_profile_pair(inputs, monkeypatch):
    module, args = inputs
    fake_stages(module, monkeypatch)
    result = module.generate(*args, targets=[[40000, -87000, 3220]])
    assert list(result["plans"]) == ["lean"]
    assert (args[-1] / "base/mixed.json").is_file()
    assert not (args[-1] / "mixed.json").exists()
    assert result["plans"]["lean"]["trees"] == 0


@pytest.mark.parametrize("other_writer", [False, True])
def test_short_folder_lock_rechecks_destination(inputs, monkeypatch, other_writer):
    module, args = inputs
    destination = args[-1]
    scratch = destination.parent / "pending"
    scratch.mkdir()
    module._save(scratch, "report", {})
    rename = Path.rename
    attempts = []

    def locked_once(path, target):
        attempts.append(target)
        if len(attempts) == 1:
            if other_writer:
                target.mkdir()
            raise PermissionError("Folder temporarily open")
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", locked_once)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    if other_writer:
        with pytest.raises(ValueError, match="already exists"):
            module._finish(scratch, destination)
        assert len(attempts) == 1
        assert not list(destination.iterdir())
        assert (scratch / "report.json").is_file()
    else:
        module._finish(scratch, destination)
        assert len(attempts) == 2
        assert (destination / "report.json").is_file()


@pytest.mark.parametrize(
    "options",
    [
        {"banks": [(0, 20, "left", "a")]},
        {
            "banks": [(0, 20, "left", "a")],
            "tall": True,
            "upper_start": 0,
            "upper_end": 20,
        },
        {"bank_triangles": 500},
        {"bank_plants": 60},
        {"banks": [(0, 20, "left", "a")], "tall": True, "stand": [-5, 30], "cap": 4},
        {"banks": [(0, 20, "left", "a")], "tall": True, "side": "left"},
    ],
)
def test_invalid_bank_and_stand_options(inputs, options):
    module, args = inputs
    with pytest.raises(ValueError):
        module.generate(*args, targets=[[40000, -87000, 3220]], **options)
    assert not args[-1].exists()


@pytest.mark.parametrize("canopy", [True, False])
def test_bank_has_independent_cloud_side_and_canopy(inputs, monkeypatch, canopy):
    module, args = inputs
    fake_stages(module, monkeypatch)
    cloud = args[2] / "right.npz"
    stand_cloud = args[2] / "left.npz"
    site = [1, 0, 0, 1.2, 1.1, 2, 17, 25, 0]

    def banks(*a, spans, triangles, plants, routes):
        assert spans == [(20, 60, "right", cloud)]
        assert triangles == 500 and plants == 8
        return {"lean": {"name": "lean"}, "extra": {"sites": [site]}}

    def woods(*a, **kwargs):
        assert canopy and kwargs["side"] == "left" and kwargs["cloud"] == stand_cloud
        doc = json.loads(a[4].read_bytes())
        doc["plan"]["stand"] = {"stats": {"added": 1, "lod0_triangles": 1280}}
        return doc

    def plan(*a, **kwargs):
        return {
            "plan_sha256": "hash",
            "plan": {"sites": [site], "checks": {}, "lod0_triangles": 27},
        }

    monkeypatch.setattr(module.verge_undergrowth, "generate_many", banks)
    monkeypatch.setattr(module.visual_woods, "generate", woods)
    monkeypatch.setattr(module.visual_native, "plan", plan)
    optional = (
        {"stand": [-5, 30], "cap": 4, "upper_cloud": stand_cloud, "side": "left"}
        if canopy
        else {}
    )
    result = module.generate(
        *args,
        banks=[("20", "60", "right", str(cloud))],
        bank_triangles=500,
        bank_plants=8,
        tall=True,
        targets=[[40000, -87000, 3220]],
        **optional,
    )
    assert result["plans"]["lean"]["trees"] == int(canopy)


def test_dropped_bank_site_is_rejected(inputs, monkeypatch):
    module, args = inputs
    fake_stages(module, monkeypatch)

    def banks(*a, **kwargs):
        return {"lean": {"name": "lean"}, "extra": {"sites": [[1]]}}

    def plan(*a, **kwargs):
        return {
            "plan_sha256": "hash",
            "plan": {"sites": [[2]], "checks": {}, "lod0_triangles": 27},
        }

    monkeypatch.setattr(module.verge_undergrowth, "generate_many", banks)
    monkeypatch.setattr(module.visual_native, "plan", plan)
    with pytest.raises(ValueError, match="lost"):
        module.generate(
            *args,
            banks=[(0, 20, "left", "a")],
            tall=True,
            targets=[[40000, -87000, 3220]],
        )
    assert not args[-1].exists()


@pytest.mark.parametrize("reason", ["footprint_rejections", "obstacle_rejections"])
def test_only_exact_rejection_fingerprints_authorize_losses(inputs, reason):
    module, _ = inputs
    digest = module.visual_native.digest
    spans = [(0, 40, "left", "a"), (100, 120, "right", "b")]
    a = [2, 10, 0, 1.2, 1.1, 2, 17, 13, 0]
    b = [4, 12, 0, 1.2, 1.1, 2, 20, 15, 0]
    c = [110, 0, 0, 1.2, 1.1, 2, 25, 109, 1]
    plan = {"sites": [a, c], "checks": {reason: [digest(b)]}}
    module._check_banks([a, b, c], spans, plan)
    plan["checks"][reason] = [digest([*b[:-1], 1])]
    with pytest.raises(ValueError, match="lost"):
        module._check_banks([a, b, c], spans, plan)
    plan = {"sites": [a], "checks": {reason: [digest(b), digest(c)]}}
    with pytest.raises(ValueError, match="remain"):
        module._check_banks([a, b, c], spans, plan)
