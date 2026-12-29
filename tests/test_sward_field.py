"""Negative tests for the sward pilot transform and uphill field join."""

import json
from collections import Counter
from copy import deepcopy

import numpy as np
import pytest

from integrations import sward_field as sf


def item():
    return {
        "id": "susuki_1",
        "kind": "basic",
        "template": "touge_susuki_cut",
        "tag": None,
        "transform": {
            "position": [15, 920, 103],
            "rotation": [-0.5, 0.5, -0.5, 0.5],
            "scale": [0.5, 0.8, 0.6],
            "matrix": None,
        },
    }


def study():
    ref = {"frame": "a", "origin": [2, -1, 20], "instances": [item()]}
    groups = {k: [] for k in sf.TYPES}
    groups["Cut"] = [item()]
    return {
        "site": "Nagao",
        "frame": "a",
        "origin": ref["origin"][:],
        "collision": False,
        "cull_cm": [10000, 15000],
        "template_root": "/Game/TougeBrush/Sward",
        "groups": groups,
    }, ref


def test_pilot_preserves_mixed_vertical_reference_and_signed_rotation():
    doc, ref = study()
    items, rows, labels = sf.pilot("Nagao", doc, ref)
    assert items == ref["instances"] and labels.tolist() == ["Cut"]
    assert rows.tolist() == [[15, -103, 920, 0.5, 0.5, -0.5, 0.5, 0.5, 0.6, 0.8]]


@pytest.mark.parametrize(
    "change",
    ["wrong_site", "changed_z", "missing", "variant", "collision", "repeat", "origin"],
)
def test_reject_shifted_reference_and_duplicate_roots(change):
    doc, ref = study()
    cut = doc["groups"]["Cut"]
    if change == "changed_z":
        cut[0]["transform"]["position"][1] += 0.03
    if change == "missing":
        cut.clear()
    if change == "repeat":
        cut.append(deepcopy(cut[0]))
    if change == "variant":
        cut[0]["template"] = "touge_susuki_high"
    if change == "collision":
        doc["collision"] = True
    if change == "origin":
        doc["origin"][2] += 0.03
    if change == "wrong_site":
        doc["site"] = "Minami"
    with pytest.raises(ValueError):
        sf.pilot("Nagao", doc, ref)


def patch(x, width=1):
    return [x, 0, 925, 0, 0, 0, 1, width, width, 1]


def test_endpoints_reflect_south_to_north_and_reject_a_three_cm_lift():
    # A 10% bank rises to the north. The endpoint is south of its pivot.
    vertices = np.array([[-2, -2, 924.8], [2, -2, 924.8], [0, 2, 925.2]])
    terrain = (vertices, np.array([[0, 1, 2]]))
    rows = np.array([patch(0)], dtype=float)
    roots = np.array([[0, 0.8, -0.1]])
    assert sf.contact(rows, terrain, roots)[0, 0] == pytest.approx(0.02)
    rows[:, 2] += 0.03
    with pytest.raises(ValueError, match="Floating"):
        sf.contact(rows, terrain, roots)


def test_check_all_cross_pairs_including_a_wider_second_neighbour():
    ext = np.array([patch(0)])
    assert sf.spacing(ext, np.array([patch(1.21)]))["margin_m"] == pytest.approx(0.11)
    with pytest.raises(ValueError, match="spacing"):
        sf.spacing(ext, np.array([patch(0.85, 0.1), patch(0.9, 1)]))


def test_edge_projection_uses_the_actual_left_and_right_limits():
    path = np.array([[199.0, 0, 0, 100], [201, 0, 2, 101]])
    grid = np.array([[[4, 0, 0], [-3, 0, 0]], [[4, 2, 1], [-3, 2, 1]]], dtype=float)
    timed, edge = sf.distances(path, grid, np.array([[-8, 1], [6, 1]], float))
    np.testing.assert_allclose(edge, [5, 2])
    np.testing.assert_allclose(timed, [200, 200])


@pytest.mark.skipif(
    not (sf.OUTPUT / "field-proof.json").is_file(), reason="Private field absent"
)
def test_combined_private_field_is_registered_and_preserves_existing_records():
    proof = json.loads((sf.OUTPUT / "field-proof.json").read_bytes())
    data = sf.pinned(sf.OUTPUT / "field.json", proof["field_sha256"])
    rows = data["instances"]
    assert len({r["id"] for r in rows}) == len(rows) == 21782
    assert proof["pins"] == sf.PINS and proof["assets"] == sf.ASSETS
    assert proof["pavement_m"] > 0.78 and proof["cable_m"] > 0.36
    assert proof["cover_ends"] == 97440 and proof["summit_eyes"] == 69960
    assert proof["joins"]["cover"]["margin_m"] > 0.13
    assert proof["joins"]["pilot"]["margin_m"] > 0.23
    assert proof["approach_limits"][0] >= 200 and proof["approach_limits"][1] <= 650
    for name, start, stop in [("Nagao", 0, 8678), ("Minami", 8678, 15978)]:
        doc = sf.pinned(sf.ROOT / name / "studio/Study/native.json", sf.PINS[name])
        assert rows[start:stop] == [
            r for group in doc["groups"].values() for r in group
        ]
    extension = sf.pinned(sf.nagao_slopes.TRIAL, sf.PINS["Approach"])
    assert [dict(r, template="touge_susuki") for r in rows[15978:]] == extension[
        "instances"
    ]
    assert Counter(r["template"] for r in rows[15978:]) == {
        "touge_susuki_" + k.lower(): v for k, v in proof["groups"]["Approach"].items()
    }
