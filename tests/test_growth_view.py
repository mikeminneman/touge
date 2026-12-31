"""Asset-free checks for the packed driver-view comparison."""

import hashlib
import json
import struct
import zlib

import numpy as np
import pytest

from integrations import neighbour_mesh_check as native
from scripts import growth_view as gv


def patch(**changes):
    row = {
        "key": "original",
        "model": "touge_susuki_field",
        "x": 127.6,
        "up": gv.control.ORIGIN[2] + 2.5,
        "south": 5,
        "a": 0,
        "b": 0.6,
        "c": 0,
        "w": 0.8,
        "sx": 0.5,
        "sy": 1.75,
        "sz": 1.25,
        "radius": 3,
        "height": 2,
        "layer": "grass",
        "role": "cut",
    }
    return list((row | changes).values())


def test_container_signed_coordinate_order_and_axis_scale():
    data = gv.encode_patch(patch())
    assert len(data) == gv.INSTANCE.size == 36
    assert struct.unpack_from("<3f", data) == pytest.approx((127.6, -5, 2.5))
    q = np.array(struct.unpack_from("<4h", data, 12)) / 32767
    assert q == pytest.approx([0, 0, -0.6, 0.8], abs=2e-5)
    assert struct.unpack_from("<5e", data, 20) == (0.5, 1.25, 1.75, 3, 2)
    assert data[30:32] == bytes([gv.MODELS.index("touge_susuki_field"), 0])
    assert struct.unpack_from("<I", data, 32)[0] == zlib.crc32(b"original")


@pytest.mark.parametrize(
    "edit",
    [
        {"key": ""},
        {"model": "bad"},
        {"model": "touge_hedge_bamboo"},
        {"w": 0.45},
        {"up": float("nan")},
        {"south": float("inf")},
        {"sx": -1},
        {"radius": 0},
        {"height": True},
        {"layer": "invalid"},
        {"role": ""},
    ],
)
def test_reject_bad_placement(edit):
    with pytest.raises(ValueError):
        gv.encode_patch(patch(**edit))


def test_invalid_jsonl_and_repeated_plant(tmp_path):
    f = tmp_path / "rows.jsonl"
    f.write_text(json.dumps(patch()) + "\n[]\n")
    with pytest.raises(ValueError, match="line 2"):
        list(gv.candidates([f]))
    with pytest.raises(ValueError, match="Repeated"):
        gv.fields([patch(), patch()])


def test_hedge_slots_after_all_original_models():
    for i, name in enumerate(gv.HEDGES):
        packed = gv.encode_patch(patch(model=name, layer="shrub"))
        assert packed[30:32] == bytes([24 + i, 1])


def test_verge_family_has_its_own_material_indices():
    for i, name in enumerate(gv.MATS):
        value = gv.encode_patch(patch(model=name))
        assert value[30:32] == bytes([26 + i, 0])
        with pytest.raises(ValueError):
            gv.encode_patch(patch(model=name, layer="tree"))


def test_kit_requires_registered_models_and_winding_indices(tmp_path, monkeypatch):
    source = tmp_path / "Brush"
    source.mkdir()
    maps = {}
    for channel in ("color", "normal", "spec"):
        path = tmp_path / (channel + ".dds")
        path.write_bytes(channel.encode())
        maps[path.name] = gv.sha(path)
    for i in range(3):
        model = {
            "pos": [[0, 0, 0], [0, 1, 0], [0, 0, 1]],
            "uv": [[0, 0], [1, 0], [1, 1]],
            "indices": [0, 1, 2],
        }
        path = source / f"grass-{i}.json"
        path.write_bytes(gv.encode(model))
        maps["Brush/" + path.name] = gv.sha(path)
    index = tmp_path / "hashes.json"
    index.write_bytes(gv.encode(maps))
    monkeypatch.setattr(gv, "publish", lambda payload, *args, **kwargs: payload)
    ok = gv.read_kit(tmp_path, gv.sha(index), ["Brush"])
    assert len(json.loads(ok["lod"])[0]) == 3
    assert ok["maps"]["color"] == b"color"
    model["indices"] = [0, 1, 3]
    path.write_bytes(gv.encode(model))
    with pytest.raises(ValueError, match="Changed"):
        gv.read_kit(tmp_path, gv.sha(index), ["Brush"])
    maps["Brush/" + path.name] = gv.sha(path)
    index.write_bytes(gv.encode(maps))
    with pytest.raises(ValueError, match="Malformed"):
        gv.read_kit(tmp_path, gv.sha(index), ["Brush"])


def test_same_id_cannot_be_appended_via_habitat():
    with pytest.raises(ValueError, match="Repeated plant ID"):
        gv.fields([patch()], ids={"original"})
    with pytest.raises(ValueError, match="strict proposal"):
        gv.generate(habitat=["supplement"])


def test_woodland_support_requires_dark_vegetation_away_from_water():
    rgb = np.full((48, 48, 3), (31, 64, 28), dtype=np.uint8)
    classes = np.full(rgb.shape[:2], 4, np.uint8)
    east = np.full(classes.shape, 200.0)
    east[10, 20] = 55
    classes[15, 20] = 6
    classes[20, 20] = 5
    rgb[25, 20] = [90, 144, 98]
    rgb[30, 20] = [48, 49, 47]
    out = gv.forest_pixels(rgb, classes, east)
    assert out.shape == (48, 48, 2)
    assert out[24, 35].tolist() == [255, 128]
    for i in [10, 15, 20, 25, 30]:
        assert out[i, 20].tolist() == [0, 128]
    assert not out[:, [0, -1], 0].any()
    assert not out[[0, -1], :, 0].any()
    # Nearby bright buildings must not push the surrounding tone darker.
    assert np.all(out[:, :, 1] == 128)
    rgb[28:36, 30:40] -= 10
    dark = gv.forest_pixels(rgb, classes, east)
    assert dark[32, 35, 1] < 128
    with pytest.raises(ValueError, match="source window"):
        gv.forest_pixels(rgb, classes[:, 1:], east)


def test_content_address_and_tampering(tmp_path, monkeypatch):
    monkeypatch.setattr(gv, "PRIVATE", tmp_path)
    raw = gv.encode_patch(patch())
    rec = gv.publish(raw, compress=True, root=tmp_path)
    file = tmp_path / rec["file"]
    assert hashlib.sha256(file.read_bytes()).hexdigest() == file.stem
    assert zlib.decompress(file.read_bytes()) == raw
    file.write_bytes(raw)
    with pytest.raises(ValueError, match="cache"):
        gv.publish(raw, compress=True, root=tmp_path)


def test_native_geometry_round_trip_spanning_cell_preserves_winding_and_masks():
    verts = np.zeros(4, native.VERTEX)
    verts["header"] = b"\x80\x11\xe0"
    verts["tangent_header"] = b"\x80\x05\x02"
    verts["xyz"][:, :2] = [[0, 0], [100, 0], [100, 100], [0, 100]]
    verts["normal"][:, 2] = 1
    verts["tangent"][:, 0] = 1
    verts["uv"] = [[0.125, 0.25], [0.5, 0.25], [0.5, 0.75], [0.125, 0.75]]
    verts["colour"] = 0x12345678
    faces = np.array([[0, 1, 2], [0, 2, 3]], "<u4")
    data = native._section(verts, faces)
    decoded, f, end = gv.section(data, 15, 0)
    assert end == len(data)
    assert np.array_equal(faces, f)
    assert np.array_equal(decoded["uv"], verts["uv"])
    assert np.all(decoded["normal"] == [0, 0, 127])
    assert np.all(decoded["bgra"] == [0x78, 0x56, 0x34, 0x12])
    assert gv.VERTEX.itemsize == 28
    decoded["xyz"] = [[127, 0, 0], [129, 0, 2], [129, 10, 3], [127, 10, 1]]
    parts = list(gv.split(decoded, f))
    assert {k for k, *_ in parts} == {(0, 0), (1, 0)}
    assert {v[ids].tobytes() for _, v, ids in parts} == {
        decoded[face].tobytes() for face in faces
    }
    # Two identical vertices straddle the boundary. Neither can be rounded separately.
    assert sum(len(row[1]) for row in parts) == 6
    with pytest.raises(ValueError):
        gv.section(data[:-1], 15, 0)
    with pytest.raises(ValueError):
        gv.section(b"bad" + data[3:], 15, 0)
    with pytest.raises(ValueError):
        gv.section(native._section(verts, np.array([[0, 1, 8]], "<u4")), 15, 0)


def test_station_bands_keep_left_and_right_and_ignore_fade_bits():
    # Drive north. Negative east is driver's left, positive east is right.
    path = np.array([[n, 0, n, 0, n, 0] for n in range(-10, 110)])
    raw = bytearray()
    for x, y in [(-1, 48), (2, 53), (100, 54), (1, -5)]:
        raw += gv.encode_patch(patch(x=x, south=-y))
        raw[-5] |= 60 << 2
    data = np.array(gv.histogram({"a": raw}, path))
    assert data[0, 0, 0] == data[1, 1, 0] == 1
    assert data.sum() == 2


def test_first_proposal_registration_rejects_mismatched_evidence():
    args = [
        np.array([[0.0, 1.0], [-2.0, 3.0], [3.0, 4.0]]),
        np.array([5.0, 6.0, 7.0]),
        np.array([-1.0, 50.0, 51.0]),
        np.array([False, True, False]),
        np.array([1, 3, 7], np.uint8),
        np.array(["", "", "edge"]),
    ]
    data, names, density = gv.decision_points(*args)
    assert data.dtype.itemsize == 16
    assert data["band"].tolist() == [65535, 1, 1]
    assert names == ["", "edge"]
    assert density[1][0][3] == density[1][1][7] == 1
    for pos in range(6):
        bad = list(args)
        bad[pos] = bad[pos][:-1]
        with pytest.raises(ValueError, match="Misaligned"):
            gv.decision_points(*bad)
    args[4][0] = 255
    with pytest.raises(ValueError):
        gv.decision_points(*args)
