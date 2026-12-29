import numpy as np
import pytest
import shapely as sh

from integrations.toll_paving import match_faces, partition, runs, select, transfer


def test_toll_select_excludes_verge_and_unrelated_road():
    area = sh.box(0, 0, 10, 10)
    window = sh.box(-2, 3, 12, 7)
    kerb = sh.box(9.9, 4, 10.2, 6)
    faces = sh.polygons(
        [
            [(3, 4), (3, 5), (4, 4)],
            [(10, 4), (10.4, 4), (10, 5)],
            [(10.2, 5), (10.3, 5), (10.2, 6)],  # touches only
            [(10, 5), (10.7, 6), (10, 6)],  # extends onto the bank
            [(5, 1), (6, 1), (5, 2)],
            [(8, 1), (9, 1), (8, 2)],
        ]
    )
    got = select(faces, area, window, kerb, None, 0.4)
    assert got.tolist() == [True, True, False, False, False, False]
    paved = area.difference(sh.box(5, 1, 6, 2))
    assert select(faces, area, window, kerb, paved, 0).tolist() == [
        True,
        False,
        False,
        False,
        True,
        False,
    ]
    with pytest.raises(ValueError, match="reach"):
        select(faces, area, window, kerb, None, 0.41)


def test_register_exact_order_and_height():
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], dtype="<f4")
    faces = np.array([[0, 1, 2], [2, 1, 3]])
    target = v[faces[1:]]
    assert match_faces(v, faces, target).tolist() == [1]
    for invalid in [target[:, ::-1], target + [0, 0, 0.001]]:
        with pytest.raises(ValueError, match="display face"):
            match_faces(v, faces, invalid)
    with pytest.raises(ValueError, match="ambiguous"):
        match_faces(v, np.vstack([faces, faces]), target)


def test_reassign_only_ground_with_no_duplicate_surface():
    grass = np.array([1, 3, 4, 7])
    apron = np.array([2, 8])
    earth, road = partition(grass, apron, [3, 4])
    assert runs(road) == [[2, 5], [8, 9]]
    assert earth.tolist() == [1, 7]
    assert grass.tolist() == [1, 3, 4, 7]
    assert apron.tolist() == [2, 8]
    for invalid in ([2], [5], [3, 3], [-1], [4, 3], []):
        with pytest.raises(ValueError):
            partition(grass, apron, invalid)
    with pytest.raises(ValueError):
        partition(grass, [1, 8], [3])


def test_stale_plaza_register_rejected_before_loading_inputs(tmp_path):
    stale = tmp_path / "stale.json"
    stale.write_bytes(b"{}")
    with pytest.raises(ValueError, match="Wrong toll review"):
        transfer(tmp_path, stale, [0, 1], [2])
