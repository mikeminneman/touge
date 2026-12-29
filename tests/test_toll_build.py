"""The two-station build must never silently run a partial selection."""

import hashlib
import json

import pytest

from integrations import toll_build as build


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    stage = tmp_path / "job/ir/Test"
    site = tmp_path / "skyline"
    root = stage / "render"
    root.mkdir(parents=True)
    models = site / "toll-models"
    models.mkdir(parents=True)
    (models / "index.json").write_bytes(b"both stations")
    monkeypatch.setattr(build, "MODEL_SHA256", digest(b"both stations"))
    parents = {
        "stage.json": b"scene",
        "collision.glb": b"mesh",
        "render/floor": b"floor",
    }
    for name, data in parents.items():
        (stage / name).write_bytes(data)
    inputs = {name: digest(data) for name, data in parents.items()}
    baseline = json.dumps({"inputs": inputs, "frame": "A"}).encode()
    (site / "toll-paving.json").write_bytes(baseline)
    monkeypatch.setattr(build.toll_paving, "REVIEW_SHA256", digest(baseline))
    monkeypatch.setattr(build.wing, "SHA256", digest(b"extension"))
    monkeypatch.setattr(build.wing, "generate", lambda *_: b"extension")
    native = build.stations

    def fixtures(*args):
        (root / native.BINARY).write_bytes(b"new mesh")
        (root / native.TILE).write_bytes(b"atlas")
        row = {
            "frame": "A",
            "triangles": 20628,
            "removed": 584,
            "delta": 20228,
            "kerb_removed": 40,
            "kerb_added": 224,
            "kerb": {"before": 3153, "after": 3337, "collision_changed": False},
            "collision_changed": False,
            "model_sha256": build.MODEL_SHA256,
            "stage_sha256": inputs["stage.json"],
            "collision_sha256": inputs["collision.glb"],
            "binary_sha256": digest(b"new mesh"),
            "texture_sha256": digest(b"atlas"),
        }
        raw = native.compact(row) + b"\n"
        (root / native.MANIFEST).write_bytes(raw)
        return {**row, "sha256": digest(raw)}

    monkeypatch.setattr(native, "prepare", fixtures)
    return stage, site


def test_sequence_and_reuse(bundle, monkeypatch):
    stage, site = bundle
    row = build.prepare(stage, site)
    assert build.read(stage, row["sha256"]) == row
    checks = []
    for label, adapter in (
        ("islands", build.paving),
        ("wing", build.wing),
        ("stations", build.stations),
    ):
        monkeypatch.setattr(adapter, "adapt", lambda s, *_, tag=label: s + "/" + tag)
        if adapter is not build.paving:
            monkeypatch.setattr(
                adapter, "verify_source", lambda s, *_: checks.append(s)
            )
    result = build.adapt(build._FIND, stage, row["sha256"])
    assert result == build._CONTACT + "/islands/wing/stations"
    assert checks == [result, result]
    with pytest.raises(ValueError, match="fresh"):
        build.prepare(stage, site)


@pytest.mark.parametrize(
    "source", ["", build._FIND * 2, build._CONTACT, build._FIND + build._CONTACT]
)
def test_road_contact_requires_a_single_original_lookup(source):
    with pytest.raises(ValueError, match="contact lookup"):
        build._contacts(source)


def test_adjacency_only_reaches_road_detection():
    tail = "\nRoadEdges.FindDitches(ir, cfg, opt, terrain, linings, ends);"
    code = build._contacts(build._FIND + tail)
    assert code.endswith("road, TollContacts(), linings, ends);" + tail)
    assert code.count("TollContacts(") == 2
    assert "contact.Idx.AddRange(terrain.Idx)" in code
    assert "AddTri(terrain" not in code


@pytest.mark.parametrize("name", ["toll-models/index.json", "toll-paving.json"])
def test_missing_baseline_or_stations_never_writes_wing(bundle, name):
    stage, site = bundle
    (site / name).unlink()
    with pytest.raises(ValueError, match="Unregistered"):
        build.prepare(stage, site)
    assert {p.name for p in (stage / "render").iterdir()} == {"floor"}


@pytest.mark.parametrize(
    "name",
    [
        "stage.json",
        "collision.glb",
        "render/floor",
        "render/" + build.paving.MANIFEST,
        "render/" + build.wing.MANIFEST,
        *("render/" + n for n in build.stations.FILES),
    ],
)
def test_tampering_stops_before_adapting(bundle, name):
    stage, site = bundle
    row = build.prepare(stage, site)
    (stage / name).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Unregistered"):
        build.adapt("", stage, row["sha256"])


def test_archived_input_stays_untouched(bundle):
    stage, site = bundle
    (stage.parent.parent / "paths.json").write_text("{}")
    with pytest.raises(ValueError, match="fresh"):
        build.prepare(stage, site)
    assert not (stage / "render" / build.wing.MANIFEST).exists()


@pytest.mark.parametrize(
    "change",
    [
        {"model_sha256": "unregistered"},
        {"triangles": 8496},
        {"triangles": 12132},
        {"kerb_added": 40},
        {"collision_changed": True},
        {"frame": "different"},
    ],
)
def test_recomputed_receipt_cannot_enable_a_partial_selection(bundle, change):
    stage, site = bundle
    row = build.prepare(stage, site)
    del row["sha256"]
    raw = build.stations.compact({**row, **change}) + b"\n"
    (stage / "render" / build.stations.MANIFEST).write_bytes(raw)
    with pytest.raises(ValueError, match="both stations|different parents"):
        build.read(stage, digest(raw))


def test_terminal_verifier_requires_both_reports(bundle, monkeypatch):
    stage, site = bundle
    info = build.prepare(stage, site)
    calls = []
    monkeypatch.setattr(build.wing, "verify", lambda v: calls.append(("wing", v)))
    monkeypatch.setattr(
        build.stations,
        "verify",
        lambda v, i: calls.append(("stations", v, i)),
    )
    visual = {"unrelated": "kept"}
    build.verify(visual, stage, info["sha256"])
    assert calls == [("wing", visual), ("stations", visual, info)]
