"""Adversarial checks on the combined grass and station package reader."""

import struct
from types import SimpleNamespace

import pytest

from integrations import sward_packed as packed


def test_export_references_follow_their_packages_and_keep_hash_indices():
    # Only a package-import reference carries the relocated package index.
    old = struct.pack(
        "<7Q", 17, 23, 0x8000000100000005, 2**64 - 1, 0x4000000000000008, 2, 33
    )
    expected = struct.pack(
        "<7Q", 17, 23, 0x8000000700000005, 2**64 - 1, 0x4000000000000008, 2, 33
    )
    assert packed._remap(old, [4, 7]) == expected
    with pytest.raises(ValueError, match="Invalid package"):
        packed._remap(old, [4])


def test_owner_only_appends_new_component_references():
    previous = struct.pack("<18i", 17, *range(1794, 1811))
    revised = struct.pack("<26i", 25, *range(1794, 1811), *range(1867, 1875))
    before = bytes(45) + previous + bytes(64)
    after = bytes(45) + revised + bytes(64)
    packed._owner(before, after, 8)
    for offset in (0, 45, 49, 117, 145, -1):
        changed = bytearray(after)
        changed[offset] ^= 1
        with pytest.raises(ValueError, match="owner"):
            packed._owner(before, changed, 8)


@pytest.mark.parametrize(
    "fault", ["duplicate", "swap", "mesh", "material", "export", "missing"]
)
def test_all_eight_mesh_bindings_are_required(fault):
    source, groups = [], []
    for i, (key, mesh) in enumerate(packed.ASSETS.items()):
        source.append({"id": i, "template": key})
        groups.append(
            {
                "class": "HierarchicalInstancedStaticMeshComponent",
                "material": None,
                "instances": 1,
                "templates": [key],
                "ids": [i],
                "mesh": mesh,
                "export": key,
            }
        )
    field = {"instances": source}
    receipt = {"component_list": groups, "components": 8, "instances": 8}
    assert len(packed._rows(field, receipt)) == 8
    if fault == "missing":
        groups.pop()
    elif fault == "duplicate":
        groups[0]["ids"] = [1]
    elif fault == "swap":
        groups[0]["ids"], groups[1]["ids"] = [1], [0]
    elif fault == "material":
        groups[0]["material"] = "override"
    else:
        groups[0][fault] = groups[1][fault]
    with pytest.raises(ValueError):
        packed._rows(field, receipt)


def test_rejects_modified_parent_content_and_unknown_assets():
    paths = {str(i): i for i in range(239)}
    paths[packed.pilot.CELL] = 239

    def index(files):
        return SimpleNamespace(
            paths=files,
            tags={i: i for i in range(240)},
            ranges={i: (i, 1) for i in range(240)},
        )

    old = index(paths)
    new = index({**paths, **dict.fromkeys(packed.PACKAGES, "new")})
    packed._unchanged(bytes(240), old, bytes(239) + b"x", new)
    with pytest.raises(ValueError):
        packed._unchanged(bytes(240), old, b"x" + bytes(239), new)
    new.paths["unexpected"] = "new"
    with pytest.raises(ValueError):
        packed._unchanged(bytes(240), old, bytes(240), new)
