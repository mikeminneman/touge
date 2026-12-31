"""Unit checks on synthetic roads. No generated stage data is needed."""

import numpy as np
import pytest

from integrations import sky_runoff as road


def test_white_paint_and_cell_edges_share_the_same_water():
    points = np.array(
        [
            [0, 0, 0],
            [1, 0, 0.025],
            [0, 1, -0.01],
            [1, 0, 0.025],
            [0, 1, -0.01],
            [1, 1, 0],
        ]
    )
    faces = np.arange(6).reshape(2, 3)

    def topo():
        return road.topology(points, faces, np.array([2, 6]), np.array([1, 2]))

    p, _, ids, _, _, _, _, stats = topo()
    assert len(p) == 4
    assert ids[1] == ids[3] and ids[2] == ids[4]
    assert stats["white"] == 2 and stats["tile_edges"] == stats["material_edges"] == 1
    field = np.arange(8, dtype=np.uint8).reshape(-1, 2)
    groups = [("a", ["x"], [(2, 0, 3)]), ("b", ["y"], [(6, 3, 3)])]
    cells, data = road.pack(field, ids, groups)
    assert cells[1][-1] == [[6, 3, 6]] and data[2:6] == data[6:10]
    points[3, 2] += 0.00001
    p, _, ids, _, _, _, _, stats = topo()
    assert len(p) == 5 and ids[1] != ids[3]
    assert stats["tile_edges"] == stats["material_edges"] == 0


def test_change_to_any_material_or_vertex_bytes_rejects_overlay():
    raw = np.zeros(3, dtype=road.ROW)
    raw["slot"] = 6
    raw["xyz"][:, 0] = [0, 1, 2]
    record = {"parts": [[6, 3, 3]]}

    def make(faces):
        data = raw.tobytes() + np.array(faces, dtype="<i4").tobytes()
        return [(slot, digest) for slot, _, _, digest in road.parts(record, data)]

    base = make([0, 1, 2])
    road.verify_cell(base, make([0, 1, 2]))
    with pytest.raises(ValueError, match="Replacement"):
        road.verify_cell(base, make([0, 2, 1]))
    raw["xyz"][1, 2] = 0.00001
    with pytest.raises(ValueError, match="Replacement"):
        road.verify_cell(base, make([0, 1, 2]))
    raw["slot"][2] = 3
    with pytest.raises(ValueError, match="Invalid pavement"):
        make([0, 1, 2])


def test_spill_is_set_by_lowest_path_and_locked_to_a_horizontal_level():
    u = np.array([0, 1, 2])
    v = np.array([1, 2, 3])
    rim = np.array([0, 3])
    z = np.array([0.01, 0, 0.005, 0.04])
    head, adj = road.basins(z, u, v, rim)
    np.testing.assert_allclose(head, [0.01, 0.01, 0.01, 0.04])
    blocked = np.zeros(4, bool)
    signed, count = road.waterline(z, head, adj, blocked)
    assert count == 1
    np.testing.assert_allclose(signed + z, 0.008)
    blocked[1] = True
    signed, _ = road.waterline(z, head, adj, blocked)
    assert np.all(signed < 0)
    with pytest.raises(ValueError, match="open edge"):
        road.basins(z, u, v, np.array([], int))


def test_horizontal_road_and_downhill_flow_do_not_form_pools():
    u = np.array([0, 1])
    v = np.array([1, 2])
    rim = np.array([0, 2])
    for heights in ([0, 0, 0], [2, 1, 0], [0, 0.04, 0]):
        z = np.array(heights)
        head, adj = road.basins(z, u, v, rim)
        np.testing.assert_array_equal(head, z)
        assert road.waterline(z, head, adj, np.zeros(3, bool))[1] == 0


def test_triangles_only_feed_lower_neighbours_and_can_be_sheltered():
    p = np.array(
        [[0.0, 0.0, -0.04], [1.0, 0.0, 0.0], [1.0, 1.0, 0.04], [0.0, 1.0, 0.0]]
    )
    f = np.array([[0, 1, 3], [1, 2, 3]])
    u = np.array([0, 0, 1, 1, 2])
    v = np.array([1, 3, 2, 3, 3])
    blocked = np.zeros(4, bool)
    area, q, d, source = road.specific(p, f, u, v, [0], blocked)
    assert area.sum() == pytest.approx(1)
    assert np.all(area == source)
    # The top feeds both equally, along two paths of length two.
    np.testing.assert_allclose(q, [5 / 12, 1 / 4, 1 / 12, 1 / 4])
    np.testing.assert_allclose(d, q * 0.04)
    area, q, d, source = road.specific(p, f, u, v, [0], ~blocked)
    assert np.all(q == 0) and np.all(d == 0) and np.all(source == 0)


def test_shelter_is_plan_and_height_clipped():
    tri = np.array([[[0.0, 0.0, 4.0], [2.0, 0.0, 4.0], [0.0, 2.0, 5.0]]])
    p = np.array(
        [
            [0.1, 0.1, 0.0],
            [1.0, 1.0, 0.0],
            [0.5, 0.5, 4.5],
            [1.5, 1.5, 0.0],
            [0.2, 0.1, -40.0],
        ]
    )
    assert road.shelter(p, tri).tolist() == [True, True, False, False, False]


def test_kernel_has_no_discontinuity_at_128_m_tile_boundary():
    row = np.array(
        [[127.75, 1.2], [127.99, 0.9], [128.0, 1.1], [128.22, 1.2], [128.72, 1.1]]
    )
    values = np.array([[1.0, 0.1], [1.0, 0.2], [1.0, 0.3], [1.0, 0.4], [1.0, 0.5]])
    outside = road.kernel(row, values)
    inside = road.kernel(row - [64, 0], values)
    np.testing.assert_allclose(outside, inside, rtol=0, atol=1e-12)
