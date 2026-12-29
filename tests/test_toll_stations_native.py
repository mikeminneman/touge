import copy
import hashlib

import numpy as np
import pytest

from integrations import toll_detail as detail
from integrations import toll_kerb
from integrations import toll_stations_native as native


def example():
    data = {
        "stage_sha256": "a" * 64,
        "collision_sha256": "b" * 64,
        "model_sha256": detail.MODEL,
        "delta": 20228,
        "collision_changed": False,
        "triangles": 20628,
        "vertices": 44080,
        "removed": 584,
        "kerb_removed": 40,
        "kerb_added": 224,
        "kerb": {
            "register_lf_sha256": toll_kerb.REGISTER_PIN,
            "warning": "unresolved shoulder",
        },
        "binary_sha256": native.STREAM_PIN,
        "texture_sha256": native.TEXTURE_PIN,
    }
    data["sha256"] = hashlib.sha256(native.compact(data) + b"\n").hexdigest()
    layers = {"touge_plaza_" + k: n for k, n in native.RESULT.items()}
    layers[native.LAYER] = 20628
    pairs = [("other" + str(i), "material" + str(i)) for i in range(39)]
    objects = {"triangles": 218157, "unrelated": {"nested": [1, 2, 3]}}
    for slot, (name, count) in zip(
        [25, 26, 27, 28, 29, 35], layers.items(), strict=True
    ):
        pairs[slot] = ("objects:strip:render/" + name + ".dds", "MI_strip_" + name)
        objects["strip:render/" + name + ".dds"] = (
            f"{count} triangles, render/{name}.dds through a MIC"
        )
    return data, {
        "objects": objects,
        "sections": [p[0] for p in pairs],
        "materials": [p[1] for p in pairs],
        "triangles_total": 2973882,
        "export_bytes": 1234,
        "uv_wrap": {"copies": 17},
        "touge_toll_wing": {"parents": 756},
        "warnings": ["shoulder"],
        native.LAYER: native.receipt(data),
    }


def test_restore_is_limited_to_the_station_report():
    info, trial = example()
    original = copy.deepcopy(trial)
    restored = native.restore_view(trial, info)
    assert trial == original and native.LAYER not in restored
    assert (
        len(restored["sections"]) == 42 and restored["objects"]["triangles"] == 197929
    )
    assert restored["sections"][25:34] == [
        f"objects:strip:render/touge_plaza_{role}.dds" for role in native.PARENT
    ]
    assert restored["materials"][25:34] == [
        f"MI_strip_touge_plaza_{role}" for role in native.PARENT
    ]
    assert restored["sections"][39:] == trial["sections"][36:]
    assert restored["objects"]["strip:render/touge_plaza_kerb.dds"].startswith(
        "3153 triangles"
    )
    for k in [
        "triangles_total",
        "export_bytes",
        "uv_wrap",
        "touge_toll_wing",
        "warnings",
    ]:
        assert restored[k] == original[k]
    restored["objects"]["unrelated"]["nested"].append(0)
    assert original == trial


@pytest.mark.parametrize(
    "mutation",
    [
        "slot",
        "count",
        "order",
        "materials",
        "changed",
        "duplicate",
        "absent",
        "old",
        "parent",
        "wrong stream",
    ],
)
def test_reject_bad_report_before_restoring(mutation):
    info, v = example()
    if mutation == "slot":
        v["sections"][35] = "different"
    if mutation == "count":
        v["objects"]["triangles"] -= 1
    if mutation == "order":
        v["sections"][25:30] = reversed(v["sections"][25:30])
    if mutation == "materials":
        v["materials"][26] = "fake"
    if mutation == "changed":
        v[native.LAYER]["checked_after_wrap"] = False
    if mutation == "duplicate":
        v["materials"][17] = v["materials"][35]
    if mutation == "absent":
        del v["objects"]["strip:render/touge_plaza_hazard.dds"]
    if mutation == "old":
        v["objects"]["strip:render/touge_plaza_roof.dds"] = "40 triangles"
    if mutation == "parent":
        info["kerb"]["warning"] = "changed"
    if mutation == "wrong stream":
        del info["sha256"]
        info["texture_sha256"] = "x" * 64
        info["sha256"] = hashlib.sha256(native.compact(info) + b"\n").hexdigest()
    with pytest.raises(ValueError):
        native.restore_view(v, info)


def test_adapt_requires_single_hook_in_post_median_order():
    info, _ = example()
    control = f"""source
{native.START}
TrimMedian("touge_plaza_kerb", 2380, 220, 2720);
pooledKerb.Idx.AddRange(taper.Idx);
{native.HOOK}
UvWrap.Apply();
{native.END}"""
    adapted = native.adapt(control, info)
    native.verify_source(adapted, info)
    assert (
        adapted.index("pooledKerb")
        < adapted.index("ReadStationPart")
        < adapted.index(native.HOOK)
    )
    assert adapted.index("UvWrap") < adapted.index("Missing toll stations")
    for broken in [
        adapted,
        control + native.HOOK,
        control.replace("pooledKerb", "prior"),
    ]:
        with pytest.raises(ValueError):
            native.adapt(broken, info)
    with pytest.raises(ValueError):
        native.verify_source(adapted.replace("218157", "1"), info)


def test_basis_corners_and_degenerate_geometry():
    source = np.array(
        [
            [0, 0, 1, 0, 0, 1, 0.2, 0.2],
            [1, 0, 1, 0, 0, 1, 0.8, 0.2],
            [0, 2, 1, 0, 0, 1, 0.2, 0.8],
        ]
    )
    f = np.array([[0, 1, 2]])
    v, faces, n = native.prepare_vertices(source, f, 907.5)
    assert n == 0 and np.array_equal(faces, f)
    np.testing.assert_allclose(v[2], [0, 908.5, -2, 0, 1, 0, 0.2, 0.8])
    for bad in [np.array([[0, 0, 1]]), np.array([[0, 3, 2]])]:
        with pytest.raises(ValueError):
            native.prepare_vertices(source, bad, 907.5)
    with pytest.raises(ValueError):
        native.prepare_vertices(source * np.nan, f, 907.5)


def test_reject_wrong_wing_parents_and_seams():
    v = np.ones((4, 8))
    faces = np.tile([0, 1, 2], (756, 1))
    rows = [{"ground": i} for i in range(756)]
    with pytest.raises(ValueError, match="already paved"):
        detail.split(v, faces, rows, [67])
    with pytest.raises(ValueError, match="reordered"):
        detail.split(v, faces, rows[::-1], [])
    rows[0]["pieces"] = [(1, np.eye(3)[::-1])]
    with pytest.raises(ValueError, match="subdivision"):
        detail.split(v, faces, rows, [])
    with pytest.raises(ValueError, match="Overlapping"):
        detail.perimeter(np.ones((3, 3, 3)))
