import pytest

from integrations import apron, gutter_extension, tapered_median, toll_paving
from integrations import toll_paving_native as native


def test_toll_finish_only_after_gutter_and_median():
    text = """
    var glb = new Glb(extraGround);
    else target = pave ? apron : originalTarget;
    int islandRemaining = terrain.Idx.Count / 3;
    if (islandRemaining != 862687)
    ["output_apron"] = apron.Idx.Count / 3 - 1406,
    if (apronFaces.Count != 0 || apron.Idx.Count / 3 != 56218)
    r["touge_apron_triangles"] = apron.Idx.Count / 3 + approach.Idx.Count / 3 - 3322 - 1406;
    ["input_apron"] = 54812, ["output_apron"] = apron.Idx.Count / 3
    r["touge_gutter_extension"]!["checked_after_wrap"] = true;
    """
    out = native.adapt(text)
    assert toll_paving.REVIEW_SHA256 in out
    assert out.index("tollFaces.Remove") > out.index(native.CHOOSE)
    assert "target != terrain || map != originalMap" in out
    assert "tollCorners.SequenceEqual" in out
    assert '["output_apron"] = tollPriorApron - 1406' in out
    assert out.count("apron.Idx.Count / 3") == 1
    for stale in [
        out,
        text.replace("862687", "862688"),
        text.replace(native.END, ""),
        text.replace(" - 1406,", " - 1405,"),
        text + native.CHOOSE,
    ]:
        with pytest.raises(ValueError):
            native.adapt(stale)


def test_native_toll_finish_checks_parent_bindings_and_after_wrap():
    receipt = {
        **native.COUNTS,
        "sha256": toll_paving.REVIEW_SHA256,
        "checked_after_wrap": True,
        "collision_changed": False,
    }
    visual = {
        native.LAYER: receipt,
        gutter_extension.LAYER: {"output_ground": 862687},
        tapered_median.LAYER: {"output_apron": 56218},
        "sections": [apron.SECTION],
        "materials": ["MI_touge_apron"],
    }
    native.verify(visual)
    for change in [
        {native.LAYER: {}},
        {gutter_extension.LAYER: {"output_ground": 862686}},
        {tapered_median.LAYER: {}},
        {"materials": ["MI_touge_gutter"]},
        {"sections": [apron.SECTION] * 2, "materials": ["MI_touge_apron"] * 2},
        *(
            {native.LAYER: {**receipt, key: val}}
            for key, val in (
                ("checked_after_wrap", False),
                ("sha256", "stale"),
                ("collision_changed", True),
                ("output_ground", 848565),
                ("output_apron", 70338),
                ("moved", 14122),
            )
        ),
    ]:
        with pytest.raises(ValueError, match="receipt"):
            native.verify({**visual, **change})
