"""Synthetic checks for the optional pass, including the parent projection."""

import copy

import pytest

from integrations import toll_neighbours_native as native
from integrations import toll_stations_native as stations


def example():
    info = native._info(
        {
            "stage_sha256": "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
            "collision_sha256": "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56",
            "frame": "a4d5ebe7fbf8424ccc68",
        },
        native.BINARY_SHA256,
        native.TEXTURE_SHA256,
    )
    info["sha256"] = native.SHA256
    view = {
        stations.LAYER: {"sha256": native.CONTROL},
        native.LAYER: native.receipt(info),
        "objects": {"triangles": native.OBJECTS, "unrelated": 17},
        "sections": [f"source{i}" for i in range(39)],
        "materials": [f"material{i}" for i in range(39)],
        "triangles_total": 777,
        "planting": {"private": True},
        "warnings": ["unchanged"],
    }
    for slot in native.SLOTS:
        i, name = slot["slot"], slot["name"]
        view["sections"][i], view["materials"][i] = stations.material(name)
        view["objects"][stations.strip(name)] = native.description(slot)
    return view, info


def test_matching_receipt_restores_only_the_four_slots_and_object_total():
    view, info = example()
    original = copy.deepcopy(view)
    parent = native.restore_view(view, info)
    assert view == original and native.LAYER not in parent
    assert parent["objects"]["triangles"] == 218157
    assert sum(s["triangles"] - s["previous"] for s in native.SLOTS) == native.DELTA
    assert (
        parent["sections"] == view["sections"]
        and parent["materials"] == view["materials"]
    )
    for row in native.SLOTS:
        assert parent["objects"][stations.strip(row["name"])] == stations.description(
            row["name"], row["previous"]
        )
    assert parent["triangles_total"] == 777 and parent["objects"]["unrelated"] == 17
    parent["warnings"].clear()
    parent["planting"]["private"] = False
    assert view == original


@pytest.mark.parametrize(
    "case",
    [
        "count",
        "section",
        "old",
        "map",
        "image",
        "parent",
        "stale",
        "duplicate",
        "material",
    ],
)
def test_receipt_fails_closed_before_restoring(case):
    view, info = example()
    if case == "count":
        view["objects"]["triangles"] -= 1
    if case == "section":
        view["sections"].reverse()
    if case == "old":
        view["objects"][stations.strip(native.SLOTS[0]["name"])] = "108 triangles"
    if case == "map":
        view["objects"]["strip:render/touge_landmark_v2/a.dds"] = "stale"
    if case == "image":
        view[native.LAYER]["texture_sha256"] = "0" * 64
    if case == "parent":
        del view[stations.LAYER]
    if case == "stale":
        info["delta"] = 0
    if case == "duplicate":
        view["materials"][1] = view["materials"][35]
    if case == "material":
        view["materials"][23] = view["materials"][22]
    with pytest.raises(ValueError):
        native.restore_view(view, info)


def test_implant_preserves_the_parent_verification_then_adds_new_bounds():
    _, info = example()
    fragments = [
        "parent",
        native.VARS,
        native.START,
        "// TOUGE STATIONS END",
        stations.HOOK,
        "UvWrap.Apply(...);",
        "tollStationFinish ?? throw",
        stations.END,
        'r["triangles_total"] = sections.Sum(...);',
    ]
    text = "\n".join(fragments)
    result = native.adapt(text, info)
    native.verify_source(result, info)
    assert result.index(native.BIND) < result.index("UvWrap.Apply")
    assert result.index("tollStationFinish ??") < result.index(native.FINISH)
    for damage in (text.replace(native.START, ""), text + stations.HOOK, result):
        with pytest.raises(ValueError):
            native.adapt(damage, info)
    with pytest.raises(ValueError):
        native.verify_source(result.replace("6192u", "6193u"), info)


def test_refuse_registered_job_and_stale_manifest(tmp_path):
    stage = tmp_path / "ir" / "pilot"
    (stage / "render").mkdir(parents=True)
    (tmp_path / "paths.json").write_text("{}")
    with pytest.raises(ValueError, match="fresh private"):
        native.prepare(stage, tmp_path)
    with pytest.raises(ValueError, match="Unregistered building"):
        native.read(stage, "stale")
    assert not list((stage / "render").iterdir())
