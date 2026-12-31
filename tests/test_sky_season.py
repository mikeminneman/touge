"""Synthetic registration checks. No survey or game content required."""

import zlib

import numpy as np
import pytest

from integrations import sky_season as season


def tree(folder, xy=(0, 0), seed=5, model=19, packed=2):
    points = np.zeros(2, dtype=season.ROWS)
    points["en"] = [[127.75, 0.0], [0.125, 114.5]]
    points["en"] += np.multiply(xy, 128.0)
    points["model"] = model
    points["packed"] = packed
    points["seed"] = seed
    packet = zlib.compress(points.tobytes())
    file = season.digest(packet) + ".bin"
    (folder / file).write_bytes(packet)
    return {
        "file": file,
        "xy": xy,
        "n": 2,
        "size": 72,
        "trees": True,
        "compressed": True,
        "bytes": len(packet),
    }


def test_all_habitat_roles_and_ambiguous_zones():
    source = np.array(
        [540100, 541101, 250105, 130101, 410101, 220102, 190000, 580100, 0, -1]
    )
    np.testing.assert_array_equal(season.assign(source), [1, 1, 2, 3, 3, 3, 5, 4, 4, 4])


def test_join_across_cell_edges_preserves_exact_original_row_identity(tmp_path):
    a = tree(tmp_path)
    b = tree(tmp_path, (1, 0), 12, 11, 2 + 4 * 13)
    xy, models, order = season.read_rows(tmp_path, [a, b])
    np.testing.assert_array_equal(xy[[0, 3]], [[127.75, 0.0], [128.125, 114.5]])
    np.testing.assert_array_equal(models, [19, 19, 11, 11])
    assert season.read_rows(tmp_path, [b, a])[2] != order
    with pytest.raises(ValueError, match="registration"):
        season.read_rows(tmp_path, [a, a])
    with pytest.raises(ValueError, match="location"):
        season.read_rows(tmp_path, [a, dict(b, xy=(0, 0))])
    with pytest.raises(ValueError, match="Incomplete"):
        season.read_rows(tmp_path, [dict(a, bytes=a["bytes"] + 1)])


def test_reject_stale_files_or_non_tree_data(tmp_path):
    record = tree(tmp_path)
    (tmp_path / record["file"]).write_bytes(b"other")
    with pytest.raises(ValueError, match="season input"):
        season.read_rows(tmp_path, [record])
    with pytest.raises(ValueError, match="registration"):
        season.read_rows(tmp_path, [dict(record, file="../other.bin")])
    for change in ({"packed": 1}, {"model": 10}, {"model": 24}):
        with pytest.raises(ValueError, match="canopy form"):
            season.read_rows(tmp_path, [tree(tmp_path, **change)])
