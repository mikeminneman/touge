"""The building option must leave all unrelated assets and transforms intact."""

from types import SimpleNamespace

import pytest

from integrations import sward_packed as grass
from scripts import building_trial as trial


def _tables():
    old = [(i, 1, bytes([i % 256])) for i in range(1866)]
    old[882] = (41155811, 334763400, b"mesh")
    new = [
        (a + 30 * (i > 882), b + 30 * (i == 882), meta)
        for i, (a, b, meta) in enumerate(old)
    ]
    return old, new


@pytest.mark.parametrize("index", [0, 881, 882, 883, 1753, 1793, 1865])
def test_export_identity_and_offsets(index):
    old, new = _tables()
    assert trial._base_exports(old, new) == (41155811, 334763400, 334763430)
    a, b, meta = new[index]
    for replacement in ((a + 1, b, meta), (a, b + 1, meta), (a, b, b"wrong")):
        new[index] = replacement
        with pytest.raises(ValueError):
            trial._base_exports(old, new)


def _inventory():
    entries = [trial.base.pilot.CELL, *trial.TEX, *map(str, range(236))]
    paths = {p: i for i, p in enumerate(entries)}

    def make(before):
        ranges = {240: (0, 0)}
        tags = {}
        data = b""
        for path, key in paths.items():
            tile = not before and path in trial.TEX
            payload = b"mips" if tile else b"x"
            tags[key] = tile
            ranges[key] = (len(data), len(payload))
            data += payload
        return data, SimpleNamespace(paths=dict(paths), ranges=ranges, tags=tags)

    return *make(True), *make(False)


def test_only_expected_landmark_packages_can_change():
    a, i, b, j = _inventory()
    assert trial._packages(a, i, b, j, b"mips") == 236
    with pytest.raises(ValueError):
        trial._packages(a, i, b[:-1] + b"z", j, b"mips")
    with pytest.raises(ValueError):
        trial._packages(a, i, b.replace(b"mips", b"bad!", 1), j, b"mips")
    j.paths["unapproved"] = 4
    with pytest.raises(ValueError):
        trial._packages(a, i, b, j, b"mips")


@pytest.mark.parametrize(
    "field", ["mesh_bytes", "station_bytes", "station_triangles", "station_offset"]
)
def test_sward_rejects_unverified_geometry(monkeypatch, tmp_path, field):
    from integrations import sward_native

    data = {
        "mesh_bytes": 337915020,
        "station_bytes": 5239549,
        "station_triangles": 23260,
        "station_offset": 308750706,
    }
    monkeypatch.setattr(grass.toll, "_inputs", lambda: tmp_path)
    monkeypatch.setattr(
        sward_native,
        "buildings_parent",
        lambda *args: (tmp_path, {"mesh": data, "unchanged_chunks": 236}),
    )
    assert grass._parent(tmp_path, "digest") == (tmp_path / "dist", data)
    data[field] = 400_000_000 if field == "station_offset" else 0
    with pytest.raises(ValueError):
        grass._parent(tmp_path, "digest")
