"""Synthetic registration failures. No native package or local dataset required."""

import json

import numpy as np
import pytest

from integrations import growth_audit as audit
from integrations import growth_audit_civil as civil
from integrations import growth_audit_evidence as ev
from integrations import growth_audit_plants as plants
from integrations import growth_audit_report as report
from integrations import growth_audit_source as src
from integrations import growth_audit_stock as stock
from integrations import growth_audit_summit as summit
from touge.project import sha


def pose():
    return [10, 920, -20, 0, 0, 0, 1, 2, 3, 4]


def test_stage_axes_scale_and_bounds():
    frame = src.transforms([pose()])
    assert np.array_equal(frame[0, :3], [10, 20, 920])
    local = np.array([[1.0, 2.0, 3.0], [-1.0, 1.0, -2.0]])
    world = local @ frame[:, 3:].reshape(3, 3)
    assert np.array_equal(world, [[2, -8, 9], [-2, -4, -6]])
    assert plants.envelopes(frame, local)[0] == pytest.approx(
        [10, 20, 913.985, 929.015, np.hypot(2, 8) + 0.015]
    )


def test_transformed_asset_slab_keeps_all_corners():
    tr = pose()
    tr[3:7] = [0, 0.6, 0, 0.8]
    frame = src.transforms([tr])
    bound = {"origin_m": [0.5, 1.5, -2], "extent_m": [3.0, 2.0, 1.0]}
    box = stock.slabs(frame, bound, True)[0]
    local = plants.corners(bound)
    world = frame[0, :3] + local @ frame[:, 3:].reshape(3, 3)
    offsets = world - box[:3]
    assert np.allclose(abs(offsets @ box[3:12].reshape(3, 3).T), 1)
    assert np.allclose(np.max(abs(offsets[:, :2]), axis=0), box[12:14])
    assert box[14] == 1


@pytest.mark.parametrize("component,value", [(0, np.nan), (4, 0.6), (9, -1), (8, 0)])
def test_reject_bad_transform(component, value):
    tr = pose()
    tr[component] = value
    with pytest.raises(ValueError):
        src.transforms([tr])


def test_physical_left_and_right_lattice():
    sample = src.samples(np.array([[0, 1, 0, 0, 0, 900, 0.0, 3.0, 0.0, -3.0]]))
    assert sample.shape == (1, 2, 64, 2)
    assert np.array_equal(sample[0, 0, 0], [0, 3.25])
    assert np.array_equal(sample[0, 1, -1], [0, -34.75])


def test_partial_last_metre_is_never_lost():
    assert report.runs([True, False, True], [1.0, 1.0, 0.4]) == [(0.0, 1.0), (2.0, 2.4)]
    assert report.longest([]) == (0.0, 0.0)
    with pytest.raises(ValueError):
        report.runs([True], [0.0])


def test_unknown_evidence_and_holds_are_distinct():
    n = 6
    slot = np.array([1, 0, 1, 1, 5, 1])
    flags = np.zeros(n, int)
    none = np.zeros(n, bool)
    full = ~none
    hollow = none.copy()
    hollow[3] = True
    surveyed = full.copy()
    surveyed[2] = False
    events = none.copy()
    events[5] = True
    result = ev.decide(
        slot,
        flags,
        flags,
        none,
        np.full(n, 3.0),
        hollow,
        none,
        events,
        surveyed,
        full,
        np.ones(n),
        none,
    )
    assert [ev.REASONS[k] for k in result] == [
        "review",
        "ground_unknown",
        "survey_unknown",
        "hollow",
        "rock",
        "event",
    ]


def test_civil_only_selective_on_named_layer():
    sample = [
        {"layer": "close", "count": 2},
        {"layer": "turf", "count": 1},
        {"layer": "turf2", "count": 2},
        {"layer": "start", "count": 1},
    ]
    assert civil.profiles(sample, 6).tolist() == [
        False,
        False,
        True,
        False,
        False,
        False,
    ]
    with pytest.raises(ValueError):
        civil.profiles(sample, 7)
    with pytest.raises(ValueError):
        civil.profiles(sample, 5)


def test_tuft_respects_uncertainty_and_guard():
    obs = np.zeros(
        5, dtype=[("signals", "u1"), ("habitat", "u1"), ("protection", "u1")]
    )
    obs["signals"] = 2
    obs["habitat"] = 1
    obs["habitat"][1] = 4
    obs["protection"][2] = 2
    soil = np.zeros(5, ev.SURFACE)
    soil["slot"][1:] = 1
    cv = np.zeros(5, dtype=civil.FIELD)
    cv["kind"][3] = 2
    assert civil.potential(soil, obs, cv).tolist() == [0, 1, 2, 3, 5]


def test_unique_additive_identity_and_measured_reach():
    vertices = np.array([[1, 0, 0], [0, 0, 1.0]])
    models = {plants.MAT[0]: vertices}
    row = ["a", plants.MAT[0], *pose(), 0.5, 0.5, "grass", "cut"]
    _, _, _, _, delta = plants.field([row], set(), models)
    assert delta[0] == pytest.approx([1.515, 2.515])
    with pytest.raises(ValueError, match="identity"):
        plants.field([row, row], set(), models)
    with pytest.raises(ValueError, match="identity"):
        plants.field([row], {"a"}, models)
    with pytest.raises(ValueError, match="layer"):
        plants.field([row[:-2] + ["shrub", "cut"]], set(), models)


@pytest.mark.parametrize(
    "label", ["before", "../trial", "source", "a.json", "A", "\\", ""]
)
def test_candidate_cannot_replace_control(label):
    with pytest.raises(ValueError):
        audit.name(label)


def test_ticket_integrity(tmp_path, monkeypatch):
    monkeypatch.setattr(src, "WORK", tmp_path)
    file = tmp_path / "plants.jsonl"
    file.write_bytes(b"[]\n")
    layer = {"file": str(file), "sha256": sha(file), "name": "lawn"}
    ticket = tmp_path / "ticket.json"
    ticket.write_text(json.dumps({"layers": [layer]}))
    assert audit.inputs(ticket, sha(ticket))[1] == [file]
    file.write_bytes(b"changed\n")
    with pytest.raises(ValueError, match="Changed additive"):
        audit.inputs(ticket, sha(ticket))
    ticket.write_text(json.dumps({"layers": [layer, layer]}))
    with pytest.raises(ValueError, match="Duplicate"):
        audit.inputs(ticket, sha(ticket))


def test_lod_layout_truncation(tmp_path):
    mesh = {
        "pos": [[0, 0, 0], [0, 1, 0], [0, 0, 1]],
        "uv": [[0, 0], [1, 0], [0, 1]],
        "indices": [0, 1, 2],
    }
    target = tmp_path / "test.bin"
    src.pack(target, [[mesh] * 3])
    assert target.stat().st_size == 3 * (8 + 3 * 20 + 12)
    with pytest.raises(ValueError, match="Incomplete"):
        src.pack(target, [[mesh] * 2])
    with pytest.raises(ValueError, match="Bad LOD"):
        src.pack(target, [[dict(mesh, uv=[[0, 0]])] * 3])


def arrays(n=2):
    shape = (n, 2, 64)
    ground = np.zeros(shape, ev.SURFACE)
    evidence = np.zeros(
        shape,
        dtype=[(name, "u1") for name in ("signals", "reason", "protection", "habitat")],
    )
    cards = np.zeros(shape, ev.COVER)
    eye = np.zeros(shape, ev.VIEW)
    trial = np.full(shape, 5, np.uint8)
    limits = np.zeros(shape, civil.FIELD)
    return ground, evidence, cards, eye, trial, limits


def test_added_tree_cannot_hide_low_gap():
    ground, evidence, cards, eye, trial, limits = arrays()
    cards["flags"][:] = 8 | 1024
    eye["seen"][:] = 1
    eye["exposed"][:] = 1
    trial[0] = 3
    counts = report.markers(ground, evidence, cards, eye, trial, limits)
    assert counts["samples"].sum() == 256
    assert counts["canopy"].sum() == 256
    assert counts["measured_canopy"].sum() == 256
    assert counts["without_low_envelope"].sum() == 256
    assert counts["reference_seen_no_low"].sum() == 128
    assert counts["masked"].sum() == 0
    eye["seen"][0, 0, 0] = 2
    with pytest.raises(ValueError, match="visible sample"):
        report.markers(ground, evidence, cards, eye, trial, limits)


def test_unsupported_terrain_cannot_be_promoted_to_mask():
    values = arrays()
    values[2]["flags"][0, 1, 3] = 2
    with pytest.raises(ValueError, match="footprint"):
        report.markers(*values)


def test_strongest_airborne_gap_is_separate_from_largest_gap():
    _, obs, cards, eye, trial, _ = arrays(60)
    axis = np.zeros((60, 10))
    axis[:, 2] = np.arange(60)
    eye["seen"][:] = 1
    obs["signals"][30:, 1, :] = 4
    cards["flags"][30:, 1, 4] = 1
    raw = report.issues(axis, cards, eye, trial, obs)
    signal = report.issues(axis, cards, eye, trial, obs, measured=True)
    assert raw["2-8"][0]["gap_samples"] == 300
    assert signal["2-8"][0]["gap_with_low_or_mid_returns"] == 275
    assert signal["2-8"][0]["side"] == "right"


def test_conservative_summit_prism_retains_false_chord_warning():
    rays = np.array([[[0, 0, 0], [10, 0, 10]]], float)
    xy = np.array([[5, 0], [5, 0.99], [5, 3.0]])
    i, j, _, hits = summit.contacts(
        rays,
        xy,
        np.array([5.0, 6.0, 5.0]),
        np.array([5.2, 7.0, 5.2]),
        np.array([0.75, 0.75, 0.75]),
    )
    assert i.tolist() == [0, 1]
    assert j.tolist() == [0, 0]
    assert hits.tolist() == [True, False]


def test_masked_intersection_both_sides_and_transparent_cutout():
    from integrations import growth_audit_habitat as h

    lod = {
        "pos": [[200, -100, -100], [200, 100, -100], [200, 0, 100]],
        "uv": [[0.2, 0.2], [0.8, 0.2], [0.5, 0.8]],
        "indices": [0, 1, 2],
    }
    eye = np.array([[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 0.0, 3.0], [0.0, 0.0, 0.0]])
    direction = np.array(
        [[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]]
    )
    alpha = np.full((64, 64), 255, "u1")
    assert h.alpha_hits(lod, alpha, eye, direction).tolist() == [2, 2, 0, 0]
    alpha[:] = 0
    assert not h.alpha_hits(lod, alpha, eye, direction).any()
    alpha[32, 32] = 26
    assert h.alpha_hits(lod, alpha, eye, direction).tolist() == [1, 1, 0, 0]


def test_ticket_layer_names_do_not_turn_into_last_stock_category(monkeypatch, tmp_path):
    model = src.TEMPLATES[0]
    monkeypatch.setattr(
        plants, "geometry", lambda: {model: np.array([[0, 0, 0], [0.1, 0, 0.1]])}
    )
    monkeypatch.setattr(src, "checked", lambda path, pin: {"instances": []})
    layers, paths = [], []
    for label in ("turf", "near"):
        file = tmp_path / (label + ".jsonl")
        row = [label, model, *pose(), 1.0, 1.0, "grass", "cut"]
        file.write_text(json.dumps(row) + "\n")
        paths.append(file)
        layers.append({"name": label, "sha256": sha(file)})
    with pytest.raises(ValueError, match="selective lawn"):
        plants.additions(tmp_path, paths, layers=layers)
    monkeypatch.setattr(plants, "TURF", sha(paths[0]))
    data = plants.additions(tmp_path, paths, layers=layers)
    assert [f["layer"] for f in data["files"]] == ["turf", "near"]
    assert civil.profiles(data["files"], 2).tolist() == [True, False]
    assert data["roots"] == 2
    assert data["layers"] == {"grass": 2}


def test_exact_cylinder_rejects_mixed_eye_target_registration():
    rays = np.array([[[0, 0, 0], [10, 0, 10]], [[0, 0, 1], [10, 1, 10]]], float)
    with pytest.raises(ValueError, match="summit frame"):
        summit.contacts(
            rays,
            np.array([[5.0, 0.0]]),
            np.array([4.0]),
            np.array([6.0]),
            np.array([1.0]),
        )


def test_lake_segment_respects_height_endpoint_and_tangency():
    from integrations import growth_audit_bend as bend

    rays = np.array([[[0.0, 0, 10], [10, 0, 0]]])
    xy = np.array([[5, 0.5], [5, 0.501], [11, 0], [10.5, 0], [1, 0]])
    hits = bend.lake(rays, xy, np.full(5, 0.25), np.zeros(5), np.full(5, 5.0))
    assert [r.tolist() for r in hits] == [[0], [], [], [0], []]
    with pytest.raises(ValueError, match="lake vector"):
        bend.lake(rays * 0, xy, np.ones(5), np.zeros(5), np.ones(5))


def test_supplement_rejects_same_size_card_or_root_edit(tmp_path):
    from integrations import growth_audit_habitat as h

    rows = [["a", plants.MAT[0], *pose()], ["b", plants.HEDGE[0], *pose()]]
    frames = src.transforms([pose(), pose()])
    ids = [len(src.TEMPLATES + plants.HEDGE), len(src.TEMPLATES)]
    path = tmp_path / "cards.bin"
    cards = np.column_stack((ids, frames)).astype("<f4")
    cards.tofile(path)
    h.registered_cards(tmp_path, rows)
    cards[::-1].tofile(path)
    with pytest.raises(ValueError, match="supplemental placement"):
        h.registered_cards(tmp_path, rows)
    cards[0, 1] += 0.01
    cards.tofile(path)
    with pytest.raises(ValueError, match="supplemental placement"):
        h.registered_cards(tmp_path, rows)


def test_eye_reordering_cannot_grant_a_pavement_exception(tmp_path, monkeypatch):
    monkeypatch.setattr(summit, "ROOT", tmp_path)
    path = tmp_path / "road-cross.bin"
    eyes = np.zeros(2, dtype=summit.DT)
    eyes["first"][1] = 4
    eyes.tofile(path)
    monkeypatch.setitem(summit.CROSSING, "road", sha(path))
    assert summit.crossing("road")["first"].tolist() == [0, 4]
    eyes[::-1].tofile(path)
    with pytest.raises(ValueError, match="Changed road crossing"):
        summit.crossing("road")
