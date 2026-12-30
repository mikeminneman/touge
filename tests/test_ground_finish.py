import numpy as np
import pytest
import shapely as sh

from integrations import art_review
from touge import bank_detail as tiles
from touge import ground_art as ga
from touge import ground_finish as gf


def road():
    x = np.arange(12, dtype=float)
    return {
        "xy": np.column_stack([x, x * 0]),
        "s": x + 2300,
        "edges": np.tile([2, 2], (12, 1)),
    }


def rules():
    return [
        {
            "guide": [2300, 2311],
            "cut": [2302, 2309],
            "side": "left",
            "width": [1.35, 5.9],
            "fade": 1.5,
            "reference": "season, approximate",
        }
    ]


def strip():
    # Exactly shared edge in opposite winding, with two duplicated UV corners.
    p = np.array(
        [
            [4, 5, 21.0],
            [5, 5, 21.0],
            [5, 6, 21.0],
            [4, 6, 21.0],
            [5, 5, 21.0],
            [4, 6, 21.0],
        ]
    )
    return {
        "mixed": (p, np.array([[0, 1, 3], [4, 2, 5]])),
        "rock": (
            np.array([[5, 6, 21.0], [5, 5, 21.0], [6, 6, 21.0]]),
            np.array([[0, 1, 2]]),
        ),
    }


def survey(full=True):
    grid = ga.Grid.along(road()["xy"])
    cells = ga.empty_field(grid.size)
    if full:
        cells["middle"][:] = 4
        cells["height"][:] = 21
        cells["ok"][:] = True
        cells["owner"][:] = 1
    return grid, cells


def test_material_shared_edge_uses_one_mask_and_does_not_change_geometry():
    source = strip()
    raw = [(v.tobytes(), f.tobytes()) for v, f in source.values()]
    transforms, report = gf.paint(
        source, road(), *survey(), [0, 0, 0], {"mowing": rules()}, {}
    )
    assert report["seam"]["shared_edges"] == 1
    mask = transforms["mixed"][0]
    assert np.array_equal(mask[[1, 2]], transforms["rock"][0][[1, 0]])
    assert np.array_equal(mask[1], mask[4])
    assert np.array_equal(mask[3], mask[5])
    assert np.all(mask[[1, 2], 3] == 255)
    assert np.all(mask[:2, 2] > 0)
    for original, (v, f) in zip(raw, source.values(), strict=True):
        assert original == (v.tobytes(), f.tobytes())


def test_absent_support_and_unrelated_route_leave_mat_off():
    p = strip()["mixed"][0]
    weights, _, _ = gf.weights(
        p, [], road(), *survey(False), [0, 0, 0], {"mowing": rules()}
    )
    assert not weights.any()
    values, _, _ = gf.weights(p, [], road(), *survey(), [0, 0, 0], {})
    assert not values[:, 2].any() and values[:, 0].all()
    wrong_z, _, _ = gf.weights(p, [], road(), *survey(), [0, 0, 2], {"mowing": rules()})
    assert not wrong_z.any()


def test_hold_blocks_full_triangle_and_shared_neighbours():
    source = strip()
    holds = {"event": ([sh.box(4.66, 5.63, 4.70, 5.66)], 0.01)}
    masks, summary = gf.paint(
        source, road(), *survey(), [0, 0, 0], {"mowing": rules()}, holds
    )
    assert not masks["mixed"][0][[4, 5, 2]].any()
    assert not masks["rock"][0][[0, 1]].any()
    assert summary["exclusions"]["mixed"]["event"] == 1
    assert art_review.verify_masks(source, masks, holds)["mixed"]["event"] == 0
    bad = masks["mixed"][0].copy()
    bad[4, 0] = 1
    with pytest.raises(ValueError, match="enters event"):
        art_review.verify_masks(source, {**masks, "mixed": (bad, None)}, holds)


def test_protected_corner_can_be_inside_an_edge_not_at_either_vertex():
    p = np.array(
        [
            [0.0, 0.0, 1.0],
            [5.0, 0.0, 1.0],
            [4.0, 0.0, 2.0],
            [9.0, 0.0, 2.0],
            [9.0, 2.0, 2.0],
        ]
    )
    f = np.array([[0, 1, 2], [1, 3, 4]])
    assert gf.protected_faces(p, f, [sh.Point(2.0, 0.1)], 0.11).tolist() == [
        True,
        False,
    ]
    with pytest.raises(ValueError):
        gf.protected_faces(p, f, [sh.Polygon()], 0.2)
    with pytest.raises(ValueError):
        gf.protected_faces(p, f, [sh.Point(2.0, 0.1)], -1)


def test_left_mat_cannot_cross_guide_or_repeat_at_a_different_chainage():
    s = np.array([2305.0, 2305.0, 2305.0, 2305.0, 2311.0, 2345.0])
    f = gf.season(
        s, np.array([-5, 5, 5, 12, 5, 5]), np.array([3, 0.7, 3, 10, 3, 3]), rules()
    )
    assert f.tolist() == [0, 0, 1, 0, 0, 0]
    assert np.all(gf.safe_section(s, [[2304, 2306]])[:4] == 0)
    for key, value in [
        ("guide", [1, 2]),
        ("side", "west"),
        ("width", [0.78, 4]),
        ("reference", " "),
    ]:
        with pytest.raises(ValueError):
            gf.season(s, s, s, [{**rules()[0], key: value}])


def test_winding_rejected():
    source = strip()
    p, f = source["rock"]
    with pytest.raises(ValueError, match="winding"):
        gf.paint(
            {**source, "rock": (p, f[:, ::-1])}, road(), *survey(), [0, 0, 0], {}, {}
        )


def test_event_equipment_must_retain_host():
    def event(key, x):
        return {"id": key, "transform": {"position": [x, 8.0, -5.0]}}

    def group(x):
        return {"count": 2, "instances": [event("desk", 2.0), event("radio", x)]}

    sites = {
        "placements": [
            {
                "id": "desk",
                "ok": True,
                "attached": ["radio"],
                "footprint": [[1, 4], [1, 6], [3, 6], [3, 4]],
            }
        ]
    }
    assert len(art_review.event_polygons(sites, group(2.7))) == 1
    with pytest.raises(ValueError):
        art_review.event_polygons(sites, group(3.3))
    sites["placements"][0]["attached"] = []
    with pytest.raises(ValueError):
        art_review.event_polygons(sites, group(2.7))


def test_periodic_texture_does_not_open_up_at_horizontal_or_vertical_join():
    pixels = tiles.grain("stone", 128).astype(float)
    for axis in [0, 1]:
        dif = np.abs(pixels - np.roll(pixels, 1, axis=axis))
        assert dif.take(0, axis=axis).mean() <= 1.5 * dif.mean()
    assert np.array_equal(pixels, tiles.grain("stone", 128))
    with pytest.raises(ValueError):
        tiles.grain("external", 256)
