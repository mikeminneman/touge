"""Read-only Skyline Detailed controls. Survey east, north and original survey Z in m."""

import hashlib
import tomllib
import zipfile
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import art_control as ac
from integrations import art_review as ar
from integrations import art_vista as av
from integrations import (
    brush_survey,
    detail_native,
    detail_vista,
    stage_preview,
    verge_sites,
)
from scripts import art_hills
from scripts.ground_survey import require
from touge import scenery
from touge.project import sha

DETAILED = Path(".work/skyline/detail-native/detailed")
RECEIPT = "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58"
HEIGHTS = "357aaadc1085b8287e6b003a9a8e11f1bc18085c2b6a5797fb20660e93c2faa6"
GROUND = "23b263f7933d91042384e5c36d8f2df318b43c89468e680496a87e83884b5cd7"
SURVEY = Path("data/processed/skyline")
MOE = brush_survey.MOE
surface = verge_sites._surface
preview_mesh = verge_sites._mesh
ZONE = Path(".work/brush-survey/data/processed/skylines/vegetation.geojson")
PREVIEW = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
STAGE = "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f"
PLAN = Path(".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/plant-plan.json")
ORIGIN = np.asarray(ac.ORIGIN)
ROOT = Path(".work/skyline/growth-hills")


def sheets():
    """Keep only one half-metre sheet mapped. Never ask upstream to fill a cache."""
    register = ar.pinned(av.HOME / "sheets.json", av.SHEETS)
    top = ar.pinned(av.HOME / "heights/index.json", HEIGHTS)
    require(
        len(register) == 71 and set(register) == set(top), "Unregistered hill tiles"
    )
    tiles = {}
    check = hashlib.sha256()
    for code, info in sorted(register.items()):
        lower = art_hills.origin(code)
        source = (
            Path("data/raw/2019/LP/Ground/08") / code[2:4] / code[4:6] / (code + ".zip")
        )
        with zipfile.ZipFile(source) as z:
            entry = z.getinfo(code + ".las")
        name = f"{code}-{entry.CRC:08x}-{entry.file_size}.npy"
        ground = SURVEY.parent / "terrain-cache/halfmetre-v1" / name
        check.update((name + " " + sha(ground) + "\n").encode())
        first = av.HOME / (code + ".npz")
        second = av.HOME / "heights" / first.name
        require(
            sha(first) == info["cache"] and sha(second) == top[code],
            "Height or survey drift",
        )
        with np.load(first) as a, np.load(second) as b:
            obs = a["data"]
            crowns = b["tops"]
            require(
                a["sha"].item() == info["raw"]
                and b["cache"].item() == info["cache"]
                and obs.shape == (400, 300, 4)
                and np.isfinite(crowns).all()
                and np.array_equal(crowns >= 4, obs[:, :, 3]),
                "Mixed survey grids",
            )
        tiles[tuple(lower)] = (code, ground, obs, crowns)
    require(check.hexdigest() == GROUND, "Unregistered ground cache")
    return tiles


def halo(tiles, key, pad=6):
    """Read real neighbours across the ownership boundary, zero where unobserved."""
    sx, sy = art_hills.GRID
    out = np.zeros((sx + pad * 2, sy + pad * 2, 5), "f4")
    for i in (-sx, 0, sx):
        for j in (-sy, 0, sy):
            tile = tiles.get((key[0] + i, key[1] + j))
            if tile is None:
                continue
            x, y = max(-pad, i), max(-pad, j)
            a, b = min(sx + pad, i + sx), min(sy + pad, j + sy)
            dst = out[x + pad : a + pad, y + pad : b + pad]
            dst[:, :, :4] = tile[2][x - i : a - i, y - j : b - j]
            dst[:, :, 4] = tile[3][x - i : a - i, y - j : b - j]
    return out


def stage():
    rules = tomllib.loads(ar.RECIPE.read_text(encoding="utf-8"))
    pin = rules["pin"]
    record = ar.pinned(ac.RECORDS[ac.RELEASE][0], ac.RECORDS[ac.RELEASE][1])
    prepared = Path(record["stage"])
    st = ar.pinned(prepared / "stage.json", STAGE)
    archive = ar.pinned(ar.B43 / "index.json", PREVIEW)
    receipt = ar.pinned(DETAILED / "summary.json", RECEIPT)
    require(
        archive["frame"] == rules["frame"] == ac.FRAME
        and tuple(archive["origin"]) == ac.ORIGIN
        and archive["hashes"]["stage.json"] == STAGE
        and receipt["parent_sha256"] == detail_native.PRIOR_SHA
        and receipt["collision_sha256"]
        == sha(prepared / "collision.glb")
        == pin["collision"]
        and sha(Path("routes/skyline.overrides.json")) == pin["overrides"]
        and sha(SURVEY / "road.npz") == archive["hashes"]["road.npz"] == pin["road"]
        and sha(SURVEY / "mesh.npz") == archive["hashes"]["mesh.npz"]
        and sha(SURVEY / "scenery.geojson") == archive["hashes"]["scenery.geojson"],
        "Wrong frame or road",
    )
    plan = ar.pinned(
        PLAN, "744e0bbc81513200878f27bc672e7d3db9a5ffc4a6fd83f9b8c57e944b4eaa82"
    )
    require(
        plan["plan_sha256"] == st["validation"]["native_cover"]["plan_sha256"],
        "Mismatched Fuji guards",
    )
    with np.load(SURVEY / "mesh.npz") as mesh:
        path = stage_preview.station_path(st, mesh)[0]
    targets = np.asarray(plan["plan"]["targets"]) - ORIGIN
    require(len(path) == 69960 and targets.shape == (1, 3), "Missing sightline path")
    return st, prepared, archive, receipt, path, targets[0]


def meshes(receipt):
    """Read actual detailed mesh 882. Neither screenshots nor a preview TIN give contact."""
    folder = DETAILED / "dist"
    for key in (detail_native.pilot.DATA, detail_native.pilot.TOC):
        require(sha(folder / key) == receipt["files"][key], "Detailed file changed")
    _, _, placement, _, _ = ac._control(ac.RELEASE)
    with detail_native.booth._read(folder) as (data, index):
        _, _, at, size, _ = detail_native._mesh(data, index)
        with memoryview(data)[at : at + size] as raw:
            require(
                size == receipt["mesh_bytes"]
                and hashlib.sha256(raw).hexdigest() == receipt["mesh_sha256"],
                "Detailed export mismatch",
            )
            out = {}
            # 334 Lake View faces moved to the apron, changing both streams.
            for name, start, stop, num in (
                ("mixed", 340, 80640965, 978129),
                ("apron", 180828167, 185908932, 71523),
                ("gutter", 185908932, 185952273, 389),
                ("flank", 185952273, 186742622, 7188),
                ("red", 186742622, 186894579, 1388),
            ):
                p, t, last = ac.scenery_trial._stream(raw, start, num)
                require(stop == last, "Wrong Detailed stream boundary")
                out[name] = ac.Mesh(ac.local(p, placement), t.copy())
                del p, t
            vista = bytes(raw[314323925:338009944])
    v, t = detail_vista._unpack(vista)
    out["vista"] = ac.Mesh(ac.local(v["xyz"], placement), t.copy())
    require(len(t) == 377516 and len(v) == 195467, "Unexpected Detailed foothills")
    ac.anchors(out)
    return out


def guides(points, path):
    """Nearest clipped XY segment, also across hairpins. Do not project to a tangent."""
    p = path[:, 1:3]
    ab = np.diff(p, axis=0)
    l2 = np.sum(ab**2, axis=1)
    require(
        (l2 > 0).all() and np.all(np.diff(path[:, 7]) > 0), "Invalid guide segments"
    )
    # Triangle inequality includes the two open ends and clipped obtuse corners.
    tree = cKDTree(p[:-1] + ab * 0.5)
    d, _ = cKDTree(p).query(points)
    distances = np.empty(len(points))
    station = np.empty_like(distances)
    for lo in range(0, len(d), 1024):
        sl = slice(lo, lo + 1024)
        near = tree.query_ball_point(
            points[sl], d[sl] + np.sqrt(l2.max()) * 0.5 + 1e-7, return_sorted=True
        )
        i = np.repeat(np.arange(len(near)), list(map(len, near)))
        j = np.concatenate(near).astype(int)
        offset = points[sl][i] - p[j]
        k = (np.einsum("ij,ij->i", offset, ab[j]) / l2[j]).clip(0, 1)
        length = np.linalg.norm(offset - k[:, None] * ab[j], axis=1)
        best = np.full(len(near), np.inf)
        np.minimum.at(best, i, length)
        chosen = length == best[i]
        distances[sl] = best
        station[lo + i[chosen]] = (
            path[j[chosen], 7] + k[chosen] * np.diff(path[:, 7])[j[chosen]]
        )
    return distances, station


def obstacles(st, prepared, archive):
    """Registered local EN buffers. Keep explicit holds and uncertain human land use out."""
    recipe, _, _, _, _, holds = ar.bind()
    items = [geom.buffer(pad + 1) for geoms, pad in holds.values() for geom in geoms]
    park = tomllib.loads(Path("routes/skyline.toml").read_text(encoding="utf8"))[
        "stage"
    ]["park_footprint_en_m"]
    require(
        park == [[-77, 39], [-145, 466], [60, 499], [127, 71]], "Service park moved"
    )
    items.append(sh.Polygon(park).buffer(55))
    lake = av.region_path(Path("routes/skyline"), ".lake.geojson")
    require(sha(lake) == av.SHORE, "Lake changed")
    water = av.horizon.read_lake(lake, ORIGIN[:2])[0]
    items.append(water.buffer(8))
    osm = ar.pinned(
        Path("data/processed/hakone/osm.geojson"),
        "f3bdf96ba6806c98c352b6ee7c68d32ebb6075c61634c5c546dd5347d718f620",
    )
    for f in osm["features"]:
        tags = f["properties"]["tags"]
        if set(tags) & {
            "highway",
            "building",
            "tourism",
            "amenity",
            "power",
            "parking",
            "aerialway",
            "railway",
            "waterway",
        }:
            geo = scenery._project(sh.geometry.shape(f["geometry"]))
            local = sh.affinity.translate(geo, -ORIGIN[0], -ORIGIN[1])
            items.append(local.buffer(8 if "highway" in tags else 12))
    return recipe["hold"], sh.STRtree(items)
