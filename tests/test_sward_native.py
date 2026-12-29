"""Release guards use only synthetic rows and package metadata."""

from copy import deepcopy

import pytest

from integrations import sward_native as trial


def field():
    return {
        "instances": [
            {
                "template": key,
                "id": f"plant-{index}",
                "transform": {
                    "position": [index, 300.5, -2],
                    "rotation": [0, 0, 0, 1],
                    "scale": [1, 2, 1],
                    "matrix": None,
                },
            }
            for index, key in enumerate(trial.MESH)
        ]
    }


def receipt(groups):
    return {
        "instances": sum(map(len, groups.values())),
        "component_list": [
            {
                "class": "HierarchicalInstancedStaticMeshComponent",
                "material": None,
                "mesh": trial.MESH[key],
                "templates": [key],
                "ids": sorted(ids, reverse=True),
                "instances": len(ids),
            }
            for key, ids in groups.items()
        ],
    }


def test_all_eight_meshes_can_be_independently_reordered():
    rows = field()
    extra = deepcopy(rows["instances"][0])
    extra["id"] = "unique"
    rows["instances"].append(extra)
    groups = trial.check_field(rows)
    assert len(groups) == 8 and len(trial.ADDITIONS) == 12
    parts = receipt(groups)
    parts["component_list"].reverse()
    trial.check_receipt(parts, groups)


@pytest.mark.parametrize(
    "edit",
    [
        {"id": "plant-1"},
        {"id": ""},
        {"template": "touge_susuki"},
        {"template": "touge_susuki_crest"},
    ],
)
def test_invalid_template_or_id(edit):
    rows = field()
    rows["instances"][0].update(edit)
    with pytest.raises(ValueError):
        trial.check_field(rows)


@pytest.mark.parametrize(
    "edit",
    [
        {"rotation": [1, 0, 0, 1]},
        {"scale": [-1, -1, 1]},
        {"scale": [1, 0, 1]},
        {"position": [1, 2, float("nan")]},
        {"matrix": [0] * 16},
        {"position": [1, 2]},
    ],
)
def test_invalid_transform(edit):
    rows = field()
    rows["instances"][0]["transform"].update(edit)
    with pytest.raises(ValueError):
        trial.check_field(rows)


@pytest.mark.parametrize(
    "edit",
    [
        {"class": "StaticMeshComponent"},
        {"material": "MI_Drift"},
        {"mesh": "SM_Wrong"},
        {"instances": 0},
        {"ids": ["plant-1"]},
        {"templates": ["touge_susuki_crest"]},
        {"templates": []},
    ],
)
def test_refuse_fallback_and_wrong_mesh_or_ids(edit):
    groups = trial.check_field(field())
    result = receipt(groups)
    result["component_list"][0].update(edit)
    with pytest.raises(ValueError):
        trial.check_receipt(result, groups)


def test_combined_inventory_is_only_the_toll_and_sward_kit():
    parent = {
        k: (k, "before", "asset", 7)
        for k in ["-", trial.pilot.CELL, *map(str, range(239))]
    }
    kit = {k: (k, "new", "asset", 8) for k in trial.ADDITIONS | {"-"}}
    output = {
        **parent,
        **kit,
        trial.pilot.CELL: (trial.pilot.CELL, "placed", "asset", 9),
    }
    trial._compare(parent, kit, output)
    for key in ("extra", "-", trial.pilot.CELL, "0", *trial.ADDITIONS):
        with pytest.raises(ValueError):
            trial._compare(
                parent, kit, {**output, key: ("wrong", "different", "asset", 5)}
            )


def test_output_cannot_reuse_prior_run_or_escape(monkeypatch, tmp_path):
    monkeypatch.setattr(trial.grass, "WORK", tmp_path)
    monkeypatch.setattr(trial, "ROOT", tmp_path / "build")
    dest = trial._fresh("first")
    assert dest.is_dir()
    for bad in ("first", "../other", "out/paks", ""):
        with pytest.raises(ValueError):
            trial._fresh(bad)


def test_only_the_known_metadata_field_is_repaired(tmp_path):
    key = "a" * 24
    path = next(iter(trial.grass.MATERIALS)) + ".uasset"
    source = tmp_path / "source"
    source.write_bytes(bytes(32))
    (tmp_path / "chunks").mkdir()
    target = tmp_path / "chunks" / key
    parent = {path: (key, "original")}
    temporary = {path: (key, "temporary"), **dict.fromkeys(trial.ADDITIONS)}
    for offset in (19, 20, 21, 22):
        target.write_bytes(bytes(offset) + b"Z" + bytes(31 - offset))

        def repair():
            trial._restore(parent, temporary, tmp_path, lambda _: source)

        if offset in (20, 21):
            repair()
            assert target.read_bytes() == source.read_bytes()
        else:
            with pytest.raises(ValueError):
                repair()


def _parents():
    old = {
        "stage": "skyline",
        "placement": {"cx": 3},
        "cell": {
            "visuals": {
                "sections": list(range(39)),
                "materials": list(range(39)),
                "touge_toll_paving": {"sha256": "old"},
                "touge_toll_wing": {"sha256": "wing"},
                "touge_surface_sha256": "same",
                "road": "road",
                "terrain": "terrain",
                "triangles_total": 2971645,
                "objects": {
                    "triangles": 218157,
                    "by_reference": {"component_list": [{"name": "plants"}]},
                },
            }
        },
    }
    new = deepcopy(old)
    new["cell"]["visuals"]["triangles_total"] += 14134
    new["cell"]["visuals"]["objects"]["triangles"] += 14134
    return old, new


def test_pinned_ticket_rejects_edit_and_missing_files(tmp_path):
    ticket = tmp_path / "approved.json"
    ticket.write_bytes(b'{"work":"old"}')
    pin = trial.grass.digest(ticket)
    with pytest.raises(ValueError, match="six pins"):
        trial.buildings_parent(tmp_path, ticket, pin)
    ticket.write_bytes(b'{"work":"new"}')
    with pytest.raises(ValueError, match="Wrong ticket"):
        trial.buildings_parent(tmp_path, ticket, pin)


def test_terrain_approval_counts_changes_separately():
    old, new = _parents()
    old["cell"]["visuals"]["terrain"] = "16 vertices, 4 triangles in 7 sections"
    v = new["cell"]["visuals"]
    v["terrain"] = "18 vertices, 6 triangles in 7 sections"
    v["triangles_total"] += 2
    approved = {k: v[k] for k in ("terrain", "triangles_total")}
    trial._buildings_visuals(old, new, approved)
    with pytest.raises(ValueError):
        trial._buildings_visuals(old, new)
    for change in (
        {"terrain": "18 vertices, 6 triangles in 9 sections"},
        {"triangles_total": 2985782},
    ):
        with pytest.raises(ValueError):
            trial._buildings_visuals(old, new, {**approved, **change})


def test_scenery_assets_need_explicit_approval():
    changes = trial.LANDMARKS | trial.SCENERY | {"-", trial.pilot.CELL}
    original = {k: (k, "old", "kind", 7) for k in [*changes, *map(str, range(233))]}
    after = {**original, **{k: (k, "new", "kind", 8) for k in changes}}
    trial._buildings_changes(original, after, scenery=True)
    with pytest.raises(ValueError):
        trial._buildings_changes(original, after)
    with pytest.raises(ValueError):
        trial._buildings_changes(
            original, {**after, "0": ("0", "other", "kind", 9)}, scenery=True
        )


@pytest.mark.parametrize(
    "options", [{"buildings": "one.json"}, {"ticket_sha": "a" * 64}]
)
def test_require_both_ticket_arguments(options):
    with pytest.raises(ValueError, match="Pair"):
        trial.build("three", "0" * 64, **options)


@pytest.mark.parametrize(
    "change",
    [
        "stage",
        "placement",
        "materials",
        "sections",
        "touge_toll_paving",
        "touge_toll_wing",
        "road",
        "terrain",
        "triangles_total",
        "objects",
        "by_reference",
    ],
)
def test_buildings_hold_road_frame_and_paving(change):
    old, new = _parents()
    trial._buildings_visuals(old, new)
    v = new["cell"]["visuals"]
    if change in ("stage", "placement"):
        new[change] = "other"
    elif change in ("materials", "sections"):
        v[change].reverse()
    elif change == "objects":
        v["objects"]["triangles"] -= 1
    elif change == "by_reference":
        v["objects"]["by_reference"]["component_list"].clear()
    else:
        v[change] = "wrong"
    with pytest.raises(ValueError):
        trial._buildings_visuals(old, new)


def test_buildings_only_exchange_the_three_landmark_textures():
    changes = trial.LANDMARKS | {"-", trial.pilot.CELL}
    original = {k: (k, "old", "kind", 7) for k in [*changes, *map(str, range(236))]}
    after = {**original, **{k: (k, "new", "kind", 8) for k in changes}}
    trial._buildings_changes(original, after)
    for k in trial.LANDMARKS | {trial.pilot.CELL}:
        with pytest.raises(ValueError):
            trial._buildings_changes(original, {**after, k: original[k]})
    for part in (
        {"0": ("0", "drift", "kind", 7)},
        {"-": ("other", "new", "kind", 8)},
        {"extra": ("more", "new", "kind", 9)},
    ):
        with pytest.raises(ValueError):
            trial._buildings_changes(original, {**after, **part})


def test_ticket_checks_both_package_views_and_collision(monkeypatch, tmp_path):
    import json

    old, new = _parents()
    original = tmp_path / "old"
    original.mkdir()
    parent = tmp_path / "new/acr/additive"
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "collision.glb").write_bytes(b"road")
    monkeypatch.setattr(
        trial.booth, "COLLISION", trial.grass.digest(stage / "collision.glb")
    )
    dist = parent / "dist"
    mounted = parent / "check" / trial.pilot.PAKS
    dist.mkdir(parents=True)
    mounted.mkdir(parents=True)
    (original / trial.booth.MANIFEST).write_text(json.dumps(old))
    monkeypatch.setattr(
        trial.booth, "TOLL_REPORT", trial.grass.digest(original / trial.booth.MANIFEST)
    )
    (parent / trial.booth.MANIFEST).write_text(json.dumps(new))
    for k in trial.booth.TOLL:
        for root in (dist, mounted):
            (root / k).write_bytes(b"fake")
    monkeypatch.setattr(trial.grass, "PAK", trial.grass.digest(dist / trial.pilot.DATA))
    metadata = {
        "work": str(tmp_path / "new"),
        "stage": str(stage),
        "report_sha256": trial.grass.digest(parent / trial.booth.MANIFEST),
        "files": {k: trial.grass.digest(dist / k) for k in trial.booth.TOLL},
    }
    ticket = tmp_path / "approved.json"
    ticket.write_text(json.dumps(metadata))
    pin = trial.grass.digest(ticket)
    monkeypatch.setattr(trial.booth.chunks, "registry", lambda x, y: {"chunks": 11})
    assert trial.buildings_parent(original, ticket, pin) == (parent, metadata)
    for path in (
        dist / trial.pilot.DATA,
        mounted / trial.pilot.TOC,
        stage / "collision.glb",
        parent / trial.booth.MANIFEST,
    ):
        saved = path.read_bytes()
        path.write_bytes(b"wrong")
        with pytest.raises(ValueError):
            trial.buildings_parent(original, ticket, pin)
        path.write_bytes(saved)
    monkeypatch.setattr(trial.booth.chunks, "registry", lambda x, y: {"chunks": 10})
    with pytest.raises(ValueError, match="registry"):
        trial.buildings_parent(original, ticket, pin)
