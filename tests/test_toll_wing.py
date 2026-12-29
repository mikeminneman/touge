"""The terminal wing pass must retain the original apron, terrain and counts."""

import hashlib

import pytest

from integrations import (
    apron,
    gutter_extension,
    tapered_median,
    toll_paving,
)
from integrations import toll_paving_native as base
from integrations import toll_wing as wing


def mock_parent(monkeypatch):
    # Minimal ordered anchors. The real surface loop has a separate B43 pin.
    loop = wing.START + "();\n" + wing.SELECT + "\n" + wing.CHECK + "\n"
    monkeypatch.setattr(wing, "PARENT", hashlib.sha256(loop.encode()).hexdigest())
    return (
        loop
        + wing.STOP
        + " ...)\nAddStripSections();\nif (!"
        + wing.CORNERS
        + ") throw;\n"
        + wing.END
    )


def test_native_keeps_parent_selection_and_all_original_strip_slots(monkeypatch):
    text = mock_parent(monkeypatch)
    revised = wing.adapt(text.replace("\n", "\r\n"))
    assert revised.count(wing.MANIFEST) == 1
    assert (
        revised.index("tollMoved++")
        < revised.index("wing.Observe")
        < revised.index("wing.Apply")
    )
    assert (
        revised.index("wing.Apply")
        < revised.index("AddStripSections")
        < revised.index("wing.AfterWrap")
    )
    assert (
        "target != terrain || originalTarget != terrain || map != originalMap"
        in revised
    )
    assert wing.SHA256 in revised and wing.MODEL_SHA256 in revised
    assert wing.PREFIX in revised
    assert "248" in revised and "503" in revised
    assert revised.count("AddStripSections();") == 1
    composed = revised.replace(
        "AddStripSections();", "StationAndKerb();\nAddStripSections();"
    )
    wing.verify_source(composed)
    wing.verify_source(composed.replace("\n", "\r\n"))


def test_changed_parent_or_composed_pass_fails_closed(monkeypatch):
    text = mock_parent(monkeypatch)
    revised = wing.adapt(text)
    for other in [
        revised,
        text + wing.CHECK,
        text.replace("tollMoved++", "other++"),
        text.replace(wing.STOP, ""),
        text.replace(wing.CORNERS, ""),
        text + wing.END,
    ]:
        with pytest.raises(ValueError):
            wing.adapt(other)
    for before, after in [
        (wing.SHA256, "changed"),
        (wing.OBSERVE, ""),
        (wing.PREFIX, "true"),
        (wing.APPLY, wing.APPLY * 2),
        (wing.WRAP, ""),
        ("max_plane_mm", "other"),
        ("tollMoved++;", "tollMoved--;"),
    ]:
        with pytest.raises(ValueError):
            wing.verify_source(revised.replace(before, after))


def receipt():
    return {
        base.LAYER: {
            **base.COUNTS,
            "sha256": toll_paving.REVIEW_SHA256,
            "checked_after_wrap": True,
            "collision_changed": False,
        },
        gutter_extension.LAYER: {"output_ground": 862687},
        tapered_median.LAYER: {"output_apron": 56218},
        "sections": [apron.SECTION],
        "materials": ["MI_touge_apron"],
        wing.LAYER: {
            **wing.COUNTS,
            "max_plane_mm": 0.02724975347518921,
            "sha256": wing.SHA256,
            "model_manifest_sha256": wing.MODEL_SHA256,
            "prior_paving_sha256": toll_paving.REVIEW_SHA256,
            "checked_after_wrap": True,
            "collision_changed": False,
        },
    }


def test_both_receipts_are_mandatory_and_count_separate_passes():
    visual = receipt()
    wing.verify(visual)
    row = visual[wing.LAYER]
    assert row["input_apron"] == base.COUNTS["output_apron"] == 70339
    assert row["input_ground"] == base.COUNTS["output_ground"] == 848566
    assert row["output_apron"] == row["input_apron"] + row["apron_children"] == 71189
    assert (
        row["output_ground"]
        == row["input_ground"] - row["parents"] + row["ground_children"]
        == 848016
    )
    assert row["ground_children"] + row["apron_children"] - row["parents"] == 300
    for key in (wing.LAYER, base.LAYER, gutter_extension.LAYER, tapered_median.LAYER):
        with pytest.raises(ValueError):
            wing.verify({k: v for k, v in visual.items() if k != key})
    for key in ("output_apron", "output_ground"):
        with pytest.raises(ValueError):
            wing.verify(visual | {base.LAYER: visual[base.LAYER] | {key: row[key]}})
    for materials in ([], ["MI_touge_gutter"]):
        with pytest.raises(ValueError):
            wing.verify(visual | {"materials": materials})


def test_no_stale_parent_model_clipped_edges_or_rounding_change():
    visual = receipt()
    row = visual[wing.LAYER]
    for key, value in [
        ("checked_after_wrap", False),
        ("collision_changed", 0),
        ("max_plane_mm", True),
        ("sha256", "stale"),
        ("model_manifest_sha256", "stale"),
        ("prior_paving_sha256", "stale"),
        *(
            ("max_plane_mm", x)
            for x in (None, -0.001, 0.05, float("inf"), float("nan"))
        ),
        *((k, v + 1) for k, v in wing.COUNTS.items()),
    ]:
        with pytest.raises(ValueError, match="wing receipt"):
            wing.verify(visual | {wing.LAYER: row | {key: value}})
