import numpy as np
import pytest

from integrations import sky_rim as rim


def fixture():
    top = np.array([[[0, 0, 1], [2, 0, 2]]], "<f4")
    lower = np.zeros(4, rim.VERTEX)
    lower["p"] = [[0, 0, 0], [2, 0, 1], [0, 1, 1], [0, -1, 1]]
    lower["slot"] = 38
    lower["uv"] = [[0.1, 0.1], [0.104, 0.107], [0.2, 0.1], [0.5, 0.4]]
    lower["color"] = np.arange(16).reshape(4, 4)
    return top, lower, np.array([[0, 1, 2], [3, 1, 0]])


def test_material_and_tile_seams_do_not_expose_duplicate_edges():
    top, _, _ = fixture()
    edges = np.vstack([top, top[:, ::-1], top + [1, 4, 0]])
    np.testing.assert_array_equal(rim.singleton(edges), edges[-1:])


def test_covered_vista_faces_use_one_pair_and_exact_source_attributes():
    top, far, faces = fixture()
    before = far.copy()
    for n in (1, 2):
        upper, lower, reasons, counts = rim.pair(top, far, faces[:n])
        assert counts == {n: 1}
        assert reasons.tolist() == ["eligible"]
        tri = rim.triangles(upper, lower)
        assert tri.shape == (2, 3)
        for row in tri.reshape(-1):
            i = int(row["p"][0] / 2)
            for key in ("n", "slot", "color", "uv"):
                np.testing.assert_array_equal(row[key], far[i][key])
            assert row["p"][2] in (top[0, i, 2], far["p"][i, 2])
    np.testing.assert_array_equal(before, far)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("xy", "no_edge"),
        ("z", "other_height"),
        ("unchanged", "level"),
        ("material", "material_seam"),
        ("multiple", "ambiguous"),
        ("absent", "no_edge"),
    ],
)
def test_no_nearest_neighbour_or_interpolated_repairs(change, reason):
    top, far, faces = fixture()
    if change == "xy":
        far["p"][1, 0] = np.nextafter(np.float32(2), np.float32(3))
    if change == "z":
        far["p"][1, 2] = np.nextafter(np.float32(1), np.float32(2))
    if change == "unchanged":
        far["p"][:2, 2] += 1
    if change == "material":
        far["uv"][0, 0] += 0.5
    if change == "multiple":
        far = np.concatenate([far, far[0:1]])
        far["p"][-1, 2] += 1
        faces[-1, -1] = 4
    if change == "absent":
        faces = np.array([[0, 2, 3], [1, 3, 2]])
    a, b, reasons, counts = rim.pair(top, far, faces)
    assert not len(a) and not len(b) and not counts
    assert reasons.tolist() == [reason]


@pytest.mark.parametrize("index", [0, 1])
def test_coincident_end_creates_exactly_one_nondegenerate_triangle(index):
    top, far, faces = fixture()
    top[0, index, 2] -= 1
    a, b = rim.pair(top, far, faces)[:2]
    raw, parts = rim.encode(a, b)
    assert parts == [[38, 3, 3, 0, 0, 0, 2, 0, 2 - index]]
    assert len(raw) == 3 * (28 + 4)
    assert raw == rim.encode(a, b)[0]


def test_verticality_and_height_screen_are_also_checked_by_packer():
    top, far, faces = fixture()
    a, b = rim.pair(top, far, faces)[:2]
    with pytest.raises(ValueError, match="Non-vertical"):
        rim.encode(a + [0.01, 0, 0], b)
    with pytest.raises(ValueError, match="height"):
        rim.encode(a + [0, 0, 0.5], b)
    b["slot"] = 6
    with pytest.raises(ValueError, match="vista"):
        rim.encode(a, b)


def test_finite_rays_include_parallel_grazing_and_keep_unrelated_edges():
    top, far, faces = fixture()
    a, b = rim.pair(top, far, faces)[:2]
    a = np.vstack([a, a + [10, 0, 0]])
    b = np.vstack([b, b])
    b[1]["p"][:, 0] += 10
    rays = np.array(
        [
            [[0, 0, 0], [0, 1, 0]],
            [[-1, 0.25, 1], [4, 0.25, 1]],
            [[-1, 0.251, 1], [4, 0.251, 1]],
            [[-1, 0, 1], [-0.251, 0, 1]],
            [[0, -1, 1], [0, -0.25, 1]],
        ]
    )
    assert rim.screen(a, b, rays).tolist() == [[0, 0], [0, 1], [0, 4]]
    assert not len(rim.screen(a[1:], b[1:], rays))


def test_lower_bound_accounts_for_segment_and_route_sampling_interval():
    top, _, _ = fixture()
    samples = np.array([[1, 10], [1, 11]])
    assert rim.horizontal_bound(top, samples, 1)[0] == pytest.approx(8.5)


def test_terrain_registration_rejects_another_mesh_and_empty_tiles():
    doc = {
        "terrain": [],
        "drive": {"file": rim.DRIVE + ".bin"},
        "frame": rim.FRAME,
        "id": rim.CONTROL,
        "mesh": rim.MESH,
        "origin": [43072.8238889594, -82134.17447920142, 907.9273217012517],
    }
    with pytest.raises(ValueError, match="Different V9 terrain"):
        rim.register(doc)
