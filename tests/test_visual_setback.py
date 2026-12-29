"""Setback, apron paint and gutter are separate no-plant partitions."""

import sys
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import approach_paint, gutter_builder, island_finish
    from integrations import verge_banks as banks
finally:
    sys.path.pop(0)


def _fixture(folder, monkeypatch, painted=True):
    index = {"hashes": {}, "meshes": []}
    render = folder / "render"
    render.mkdir()
    documents = [
        "touge_gutter.json",
        "touge_gutter.dds",
        gutter_builder.SURFACE,
        island_finish.MANIFEST,
        island_finish.TIN,
    ]
    if painted:
        documents += ["touge_approach_paint.json", approach_paint.SURFACE]
    for name in documents:
        file = render / name
        file.write_bytes(name.encode())
        index["hashes"]["render/" + name] = sha(file)
    p = np.array([[x, 900, z] for z in (0, 20) for x in (0, 20, 40, 60)], float)
    f = np.array([[0, 4, 5], [0, 5, 1], [1, 5, 6], [1, 6, 2], [2, 6, 7], [2, 7, 3]])
    tex = np.zeros((len(p), 2))
    xyz = banks.vc.stage_preview.local(p, 900)
    info = {
        "sha256": sha(render / island_finish.MANIFEST),
        "binary_sha256": sha(render / island_finish.TIN),
        "input_grass": 4,
        "grass": 2,
        "setback": 1,
        "exposed_setback_m2": 0.075,
        "max_drop_m": 0.024,
    }
    index["island_finish"] = dict(info)
    info.update(faces=[4], input_ground=3, ground=2, collision_changed=False)
    turf = p.copy()
    turf[:, 1] += 0.35
    overlay = (turf, tex, f[[4]])
    patch = p[f[[4]]].copy()
    monkeypatch.setattr(island_finish, "replay", lambda _: (info, overlay, patch))
    road = np.array([0] if painted else [0, 1])
    gutter = np.array([2])
    white = np.array([1])
    base = (p, f, road, gutter)
    layers = {"touge_apron": road, "touge_gutter": gutter, "touge_island_setback": [4]}
    if painted:
        index["approach_paint"] = {
            "sha256": sha(render / "touge_approach_paint.json"),
            "triangles": 1,
        }
        layers["touge_approach_paint"] = white
        monkeypatch.setattr(approach_paint, "read_surface", lambda _: (*base, white))
    else:
        monkeypatch.setattr(gutter_builder, "read_surface", lambda _: base)

    def pack(layer, v, t):
        points, ids = banks.vc.stage_preview.packed(v, t)
        file = folder / (layer + ".bin")
        file.write_bytes(points.tobytes() + ids.tobytes())
        index["meshes"].append(
            {
                "name": layer,
                "file": file.name,
                "vertices": len(points),
                "indices": ids.size,
                "sha256": sha(file),
            }
        )

    for layer, ids in layers.items():
        pack(layer, xyz, f[ids])
    a, b, _ = island_finish.preview_mesh(overlay, 900)
    pack("touge_island_grass", a, b)
    keep = np.array([3, 5])
    pack("ground", xyz, f[keep])
    terrain = banks.vc.verge_sites._mesh(folder, index, "ground")
    return (folder, folder, index, terrain, [0, 0, 900]), info, patch


@pytest.mark.parametrize("painted", [False, True])
def test_setback_is_neither_grass_nor_a_root_site(tmp_path, monkeypatch, painted):
    args, _, _ = _fixture(tmp_path, monkeypatch, painted)
    _, _, ids = banks._partition(*args)
    assert ids.tolist() == [0, 1, 4]
    hit = banks._apron_hits(*args[:3], np.array([[45, -15], [59, -1]]), np.ones(2))
    assert hit.tolist() == [0]


@pytest.mark.parametrize(
    "fault",
    [
        "file",
        "pin",
        "payload",
        "mesh",
        "double",
        "count",
        "collision",
        "apron",
        "white",
        "gutter",
        "repeat",
        "negative",
        "bounds",
        "moved",
        "touge_island_grass",
        "touge_island_setback",
    ],
)
def test_bad_setback_rejected(tmp_path, monkeypatch, fault):
    args, info, patch = _fixture(tmp_path, monkeypatch)
    index = args[2]
    if fault == "file":
        (tmp_path / "render" / island_finish.MANIFEST).unlink()
    elif fault == "pin":
        del index["hashes"]["render/" + island_finish.TIN]
    elif fault == "payload":
        (tmp_path / "render" / island_finish.TIN).write_bytes(b"stale")
    elif fault in {"mesh", "double"}:
        item = next(m for m in index["meshes"] if m["name"] == "touge_island_setback")
        if fault == "mesh":
            index["meshes"].remove(item)
        else:
            index["meshes"].append(item)
    elif fault == "count":
        index["island_finish"]["grass"] += 2
    elif fault == "collision":
        info["collision_changed"] = True
    elif fault == "moved":
        patch[0, 1, 0] += 0.01
    elif fault.startswith("touge_"):
        # Rehash a valid but displaced browser mesh. The final TIN must still win.
        item = next(m for m in index["meshes"] if m["name"] == fault)
        file = tmp_path / item["file"]
        raw = bytearray(file.read_bytes())
        np.frombuffer(raw, dtype="<f4")[0] += 0.01
        file.write_bytes(raw)
        item["sha256"] = sha(file)
    else:
        info["faces"] = {
            "apron": [0],
            "white": [1],
            "gutter": [2],
            "repeat": [4, 4],
            "negative": [-1],
            "bounds": [6],
        }[fault]
    with pytest.raises(ValueError):
        banks._partition(*args)
