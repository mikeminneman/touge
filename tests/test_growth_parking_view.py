import hashlib
import json

import pytest

from integrations import growth_parking_view as view


def make(tmp_path):
    raw = bytes([0, 128, 255, 0])
    doc = {
        "frame": view.gl.FRAME,
        "mesh": view.gv.MESH,
        "slots": [1, 12],
        "values": {"off": 0, "paint": 255, "pavement": 128},
        "stations": {},
    }
    for i, name in enumerate(view.STATIONS):
        file = name + ".r8"
        (tmp_path / file).write_bytes(raw)
        doc["stations"][name] = {
            "origin_xy": [i * 100, -1],
            "file": file,
            "width": 2,
            "height": 2,
            "pixel_m": 0.1,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    return doc


def read(folder, doc):
    binary = json.dumps(doc).encode()
    (folder / "parking.json").write_bytes(binary)
    return view.masks(folder, hashlib.sha256(binary).hexdigest())


def test_station_order_grid_orientation_and_hash(tmp_path):
    doc = make(tmp_path)
    grids = read(tmp_path, doc)
    assert grids[1] == ([100, -1], [2, 2], bytes([0, 128, 255, 0]))
    (tmp_path / "hakone.r8").write_bytes(bytes([0, 128, 0, 255]))
    with pytest.raises(ValueError, match="Changed"):
        read(tmp_path, doc)
    with pytest.raises(ValueError, match="Changed"):
        view.masks(tmp_path, "0" * 64)


@pytest.mark.parametrize(
    "key,bad",
    [
        ("file", "../outside.r8"),
        ("width", 1),
        ("height", -2),
        ("pixel_m", 0.2),
        ("origin_xy", [0, -1]),
        ("origin_xy", [float("inf"), -1]),
    ],
)
def test_reject_invalid_projection(tmp_path, key, bad):
    doc = make(tmp_path)
    doc["stations"]["minami"][key] = bad
    with pytest.raises(ValueError):
        read(tmp_path, doc)


@pytest.mark.parametrize("samples", [[0, 128, 1, 0], [128] * 4, [255, 0, 0, 255]])
def test_material_classes_and_unpainted_margin(tmp_path, samples):
    doc = make(tmp_path)
    raw = bytes(samples)
    (tmp_path / "hakone.r8").write_bytes(raw)
    doc["stations"]["hakone"]["sha256"] = hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="samples"):
        read(tmp_path, doc)
    doc["slots"] = [1, 11]
    with pytest.raises(ValueError, match="Unregistered"):
        read(tmp_path, doc)
