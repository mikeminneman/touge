"""Synthetic event metadata checks. Do not depend on an ACR installation."""

import math

import pytest

from integrations import event_assets as assets


def test_reference_shapes_and_native_axes():
    assert len(assets.KEYS) == len(set(assets.KEYS)) == 35
    for key in assets.KEYS:
        row = assets.template(key)
        assert row["template"] == "event_" + key
        assert row["mesh"].startswith("/Game/") and "." not in row["mesh"]
        assert row["mesh"].split("/")[-1].startswith("SM_")
        assert all(
            a < b for a, b in zip(assets.bounds(key)[::2], assets.bounds(key)[1::2])
        )
        if key in assets.VEHICLES:
            assert row["allow_static"] is True and "custom_data" not in row
            assert assets.heading(key, 90) == 0
            assert assets.heading(key, 0) == pytest.approx(math.pi / 2)
        else:
            assert "allow_static" not in row
            assert assets.heading(key, 180) == 0
            assert assets.heading(key, 90) == pytest.approx(math.pi / 2)


def test_actor_overrides_and_unsigned_custom_data():
    for name in assets.PEOPLE:
        for pose, root in assets.POSES.items():
            key = name + "_" + pose
            row = assets.template(key, skin=3)
            assert row["custom_data"] == [0, 0xE8512203, 0x171E2600]
            assert row["mesh"].startswith("/Game/Data/Crowd/CrowdMeshes/")
            assert len(row["materials"]) == 4 and row["materials"][3] is None
            for i, slot in enumerate(row["materials"][:3]):
                assert f"/{root}/LOD{i}/" in slot and slot.endswith(f"_AnimLOD{i}")
            row["materials"][0] = None
            assert assets.template(key)["materials"][0]
            for outfit in assets.OUTFITS:
                packed = assets.template(key, outfit=outfit, skin=0)["custom_data"]
                assert all(type(n) is int and 0 <= n < 2**32 for n in packed)


@pytest.mark.parametrize("bad", ["rin", "../file", "marshal", "nathan_hands", "van_x"])
def test_rejects_unknown_assets(bad):
    with pytest.raises(ValueError):
        assets.template(bad)


@pytest.mark.parametrize("skin", [-1, 4, 1.5, False])
def test_rejects_invalid_colour_index(skin):
    with pytest.raises(ValueError):
        assets.template("ryo_standing", skin=skin)


def test_outward_rounding_without_losing_negative_pivot():
    assert assets._bounds([10, 20, 30], [20.001, 21.001, 33.123]) == (
        -0.101,
        0.301,
        -0.032,
        0.632,
        -0.011,
        0.411,
    )


def metadata():
    for key in assets.KEYS:
        ref = assets._reference(key)
        a, b, c, d, e, f = ref.bounds
        # Move corners inside their rounded millimetre by 0.1 mm on each face.
        yield {
            "key": key,
            "mesh": ref.mesh,
            "slots": ref.slots,
            "instanced": key not in assets.VEHICLES,
            "materials": assets.template(key).get("materials"),
            "lods": 2,
            "triangles": 1,
            "origin_cm": [(a + b) * 50, (e + f) * 50, (c + d) * 50],
            "extent_cm": [
                (b - a) * 50 - 0.01,
                (f - e) * 50 - 0.01,
                (d - c) * 50 - 0.01,
            ],
        }


@pytest.mark.parametrize(
    "fault",
    [
        {"mesh": "unknown"},
        {"slots": 5},
        {"lods": 0},
        {"triangles": 0},
        {"materials": None},
        {"instanced": False},
        {"origin_cm": [0, 0, 0]},
    ],
)
def test_rejects_unexpected_local_metadata(fault):
    rows = list(metadata())
    assets.check_metadata(rows)
    rows[-1].update(fault)
    with pytest.raises(ValueError):
        assets.check_metadata(rows)


def test_rejects_missing_or_duplicated_record():
    rows = list(metadata())
    for bad in (rows[:-1], rows + [rows[0]], rows[:-1] + [rows[0]]):
        with pytest.raises(ValueError):
            assets.check_metadata(bad)
