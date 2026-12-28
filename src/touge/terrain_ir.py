"""Append and validate surveyed terrain in the builder's private Stage IR copy."""

import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from . import acr
from .acr import _require
from .terrain import perimeter

GRASS = "GRS+"
MATERIAL = "PM_SurfaceGrass"
ASSET = "/Game/Data/Gameplay/PhysicalMaterials/" + MATERIAL


def _read(folder):
    """Read the compact, tightly packed GLB layout emitted by Touge."""
    stage = json.loads((folder / "stage.json").read_text(encoding="utf8"))
    raw = (folder / "collision.glb").read_bytes()
    magic, version, total, n, tag = struct.unpack_from("<4sIII4s", raw)
    _require(
        (magic, version, total, tag) == (b"glTF", 2, len(raw), b"JSON"), "Invalid GLB"
    )
    doc = json.loads(raw[20 : 20 + n])
    length, tag = struct.unpack_from("<I4s", raw, 20 + n)
    data = raw[28 + n :]
    _require(
        tag == b"BIN\0" and length == len(data) == doc["buffers"][0]["byteLength"],
        "Invalid GLB binary",
    )
    _require(
        len(doc["nodes"]) == len(doc["meshes"]) == 1 and doc["nodes"][0]["mesh"] == 0,
        "Expected a single collision mesh",
    )
    return stage, doc, data


def _arrays(doc, data, index, name):
    prim = doc["meshes"][0]["primitives"][index]
    _require(
        prim.get("mode", 4) == 4 and doc["materials"][prim["material"]]["name"] == name,
        "Wrong collision primitive or material",
    )

    def values(i, dtype, code, kind, size):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        _require(
            (a["componentType"], a["type"]) == (code, kind)
            and a.get("byteOffset", 0) == 0
            and view["buffer"] == 0
            and "byteStride" not in view
            and a["count"] * size * 4 == view["byteLength"],
            "Unexpected collision accessor",
        )
        return np.frombuffer(
            data, dtype, a["count"] * size, view.get("byteOffset", 0)
        ).reshape(-1, 3)

    verts = values(prim["attributes"]["POSITION"], "<f4", 5126, "VEC3", 3)
    faces = values(prim["indices"], "<u4", 5125, "SCALAR", 1)
    acr._check_faces(verts, faces)
    return verts, faces


def _faces(rows, columns):
    a = np.arange(rows * columns, dtype="<u4").reshape(rows, columns)[:-1, :-1].ravel()
    return np.vstack(
        [a[:, None] + tri for tri in ([0, columns, 1], [1, columns, columns + 1])]
    ).astype("<u4")


def _bounds(positions):
    return {
        "min": positions.min(axis=0).tolist(),
        "max": positions.max(axis=0).tolist(),
    }


def _strip_mesh(rows, right, left):
    grids = [np.asarray(v, dtype="<f4") for v in (right, left)]
    for grid in grids:
        _require(
            grid.ndim == 3
            and grid.shape[0] == rows
            and grid.shape[1] >= 2
            and grid.shape[2] == 3,
            "Expected terrain grids matching the road rows",
        )
    columns = [grid.shape[1] for grid in grids]
    positions = np.vstack([grid.reshape(-1, 3) for grid in grids])
    faces = np.vstack(
        [_faces(rows, columns[0]), _faces(rows, columns[1]) + rows * columns[0]]
    )
    return positions, faces, {"columns": columns}


def add_terrain(
    target: Path, right: dict | np.ndarray, left: np.ndarray | None = None
) -> dict:
    """Append one grass primitive. Preserve the original road buffers verbatim."""
    target = Path(target)
    stage, doc, data = _read(target)
    primitives = doc["meshes"][0]["primitives"]
    _require(len(primitives) == 1, "Expected an unmodified road-only stage")
    road, _ = _arrays(doc, data, 0, acr.CODE)
    meta = stage["validation"]
    rows = meta["gate_rows"][-1] + 1
    if left is None:
        positions = np.asarray(right["positions"], dtype="<f4")
        faces = np.asarray(right["faces"], dtype="<u4")
        spec = {"kind": "tin", "outer_count": int(right["outer_count"])}
    else:
        positions, faces, spec = _strip_mesh(rows, right, left)
    acr._check_faces(positions, faces)
    meta["terrain"] = {
        **spec,
        "position_sha256": acr._position_digest(positions),
    }

    def append(array, code, kind):
        nonlocal data
        payload = array.tobytes()
        doc["accessors"].append(
            {
                "componentType": code,
                "type": kind,
                "count": len(array),
                "bufferView": len(doc["bufferViews"]),
                **_bounds(array),
            }
        )
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": len(payload)}
        )
        data += payload
        return len(doc["accessors"]) - 1

    primitives.append(
        {
            "mode": 4,
            "material": len(doc["materials"]),
            "indices": append(faces.reshape(-1, 1), 5125, "SCALAR"),
            "attributes": {"POSITION": append(positions, 5126, "VEC3")},
        }
    )
    doc["materials"].append({"name": GRASS, "doubleSided": False})
    doc["buffers"][0]["byteLength"] = len(data)
    col = stage["collision"]
    col["triangles"] += len(faces)
    col["bounds"] = _bounds(np.vstack([road, positions]))
    col["source"] = "Touge fitted pavement and roadside terrain"
    col["meshes"].append(
        {
            "mesh": "collision",
            "gltf_material": GRASS,
            "acr_asset_path": ASSET,
            "acr_physical_material": MATERIAL,
            "triangles": len(faces),
        }
    )
    stage["surfaces"].append(
        {"code": GRASS, "acr_physical_material": MATERIAL, "triangles": len(faces)}
    )
    header = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    with TemporaryDirectory(dir=target) as tmp:
        folder = Path(tmp)
        with (folder / "collision.glb").open("wb") as out:
            out.write(
                struct.pack(
                    "<4sIII4s",
                    b"glTF",
                    2,
                    28 + len(header) + len(data),
                    len(header),
                    b"JSON",
                )
            )
            out.write(header)
            out.write(struct.pack("<I4s", len(data), b"BIN\0"))
            out.write(data)
        (folder / "stage.json").write_text(
            json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
            encoding="utf8",
        )
        result = validate_terrain(folder)
        for name in ("collision.glb", "stage.json"):
            (folder / name).replace(target / name)
    return result


def _check_strips(grid, terrain, faces, columns):
    rows = len(grid)
    a, b = columns
    _require(
        min(a, b) >= 2
        and len(terrain) == rows * (a + b)
        and len(faces) == 2 * (rows - 1) * (a + b - 2),
        "Wrong terrain grid counts",
    )
    first = 2 * (rows - 1) * (a - 1)
    _require(
        faces[:first].max() < rows * a and faces[first:].min() >= rows * a,
        "Collision triangles jump between terrain grids",
    )
    right = terrain[: rows * a].reshape(rows, a, 3)
    left = terrain[rows * a :].reshape(rows, b, 3)
    shared = acr._check_grid(right, faces[:first])["shared_edges"]
    shared += acr._check_grid(left, faces[first:].astype(np.int64) - rows * a)[
        "shared_edges"
    ]
    _require(
        np.array_equal(right[:, -1], grid[:, 0])
        and np.array_equal(left[:, 0], grid[:, -1]),
        "Terrain attachment gap",
    )
    return shared, 2 * (rows - 1)


def _check_tin(grid, terrain, faces, outer_count):
    """Prove a single cover of the exterior with the exact road as its hole."""
    edge = perimeter(grid)
    n = len(edge)
    k = len(terrain)
    _require(
        type(outer_count) is int and 3 <= outer_count <= k - n,
        "Invalid terrain boundary",
    )
    b = n + outer_count
    _require(np.array_equal(edge, terrain[:n]), "Terrain attachment gap")
    xy = terrain[:, [0, 2]].astype(float) * [1, -1]
    _require(len(np.unique(xy, axis=0)) == k, "Duplicate terrain vertices")
    shell = sh.Polygon(xy[n:b], [xy[:n]])
    _require(
        shell.is_valid and shell.exterior.is_ccw and shell.interiors[0].is_ccw,
        "Invalid terrain outline",
    )
    _require(len(faces) == 2 * k - b, "Wrong terrain triangle count")

    # Add the reverse of the two expected boundary loops. Every directed edge
    # must now have exactly one opposite, including each pavement attachment.
    a, c, d = faces.T.astype(np.int64)
    inner = np.arange(n, dtype=np.int64)
    outer = np.arange(n, b, dtype=np.int64)
    u = np.concatenate((a, c, d, inner, outer))
    v = np.concatenate((c, d, a, np.roll(inner, -1), np.roll(outer, 1)))
    keys = np.sort(u * k + v)
    _require(
        np.all(np.diff(keys) > 0) and np.array_equal(keys, np.sort(v * k + u)),
        "Duplicate or open terrain edges",
    )
    # A positive winding everywhere and this boundary prohibit foldovers.
    e = xy[c] - xy[a]
    f = xy[d] - xy[a]
    area = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    _require(
        np.all(area > 0) and np.isclose(np.sum(area) / 2, shell.area, rtol=1e-9),
        "Terrain coverage mismatch",
    )
    return (3 * len(faces) - b) // 2, n


def validate_terrain(target: Path) -> dict:
    """Reopen the two primitives, pair every cell edge and compare seam vertices."""
    stage, doc, data = _read(Path(target))
    meta, col = stage["validation"], stage["collision"]
    _require(
        len(doc["meshes"][0]["primitives"])
        == len(col["meshes"])
        == len(stage["surfaces"])
        == 2,
        "Expected road and terrain",
    )
    road, road_faces = _arrays(doc, data, 0, acr.CODE)
    terrain, faces = _arrays(doc, data, 1, GRASS)
    rows = meta["gate_rows"][-1] + 1
    grid = road.reshape(rows, meta["columns"], 3)
    _require(
        acr._position_digest(road) == meta["position_sha256"], "Road positions changed"
    )
    shared = acr._check_grid(grid, road_faces)["shared_edges"]
    spec = meta["terrain"]
    if spec.get("kind") == "tin":
        sides, attached = _check_tin(grid, terrain, faces, spec["outer_count"])
    else:
        sides, attached = _check_strips(grid, terrain, faces, spec["columns"])
    _require(
        acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
        "Terrain positions changed",
    )
    _require(
        col["triangles"] == len(road_faces) + len(faces)
        and col["bounds"] == _bounds(np.vstack([road, terrain])),
        "Collision counts or bounds mismatch",
    )
    for i, (code, material, asset, count) in enumerate(
        (
            (acr.CODE, acr.MATERIAL, acr.ASSET, len(road_faces)),
            (GRASS, MATERIAL, ASSET, len(faces)),
        )
    ):
        m, s = col["meshes"][i], stage["surfaces"][i]
        _require(
            m["gltf_material"] == s["code"] == code
            and m["acr_asset_path"] == asset
            and m["acr_physical_material"] == s["acr_physical_material"] == material
            and m["triangles"] == s["triangles"] == count,
            "Collision material or triangle count mismatch",
        )
    return {
        "terrain_triangles": len(faces),
        "road_triangles": len(road_faces),
        "triangles": col["triangles"],
        "attachment_edges": attached,
        "shared_edges": shared + sides + attached,
        "open_interior_edges": 0,
        "max_shared_gap_m": 0.0,
    }
