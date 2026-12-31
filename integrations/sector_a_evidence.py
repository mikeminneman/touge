"""Resolve empty areas in V9 against the registered FY2019 ground and orthos."""

import zipfile
from pathlib import Path

import laspy
import numpy as np

from integrations import growth_field as field
from integrations import growth_limits_lawn_sites as lawn
from integrations import growth_limits_tall_sites as tall
from integrations import growth_sites as sites
from integrations import sector_a_survey as a
from integrations import sky_verge_survey as src
from touge import ground_art, survey
from touge.acr import _require
from touge.project import sha

IMAGES = {
    **src.IMAGES,
    "08MF7067": "21954399e1ee93fae0f5cbf22ca31d3becef7469438a143c3bd35921c8e4c12d",
    "08MF7077": "fa0a2101f1824c7414dd5398bad26db892e2c4df7cab27fd86416c9f6662ff7d",
    "08MF7087": "49afc9df2eca3468deb00bb7a980d8253e9f969e935c81601590eb77edf42b30",
    "08MF7068": "0004efb1e3bf526ce2c49e5e93179b744099f292d392b39ad453867dfb7e4de2",
    "08MF7088": "b1bf1e395398f76cc09977a3cd4b87c47521052488a019c668f4fdc2ea6df988",
}
EVIDENCE = a.HOME / "evidence.npz"
OFFSET = field.control.ORIGIN


def openings(d):
    t = d["timed"]
    terrain = d["terrain"]
    ok = (
        (t >= 0)
        & (t < a.END - 2)
        & field.brush.guard(d["guide"], t, 1.0, d["left"], [])
    )
    ok &= (
        np.isin(d["habitat"], ["wood", "bamboo", "scrub", "mixed"])
        & np.isin(terrain[:, 3], [1, 2])
        & np.isin(d["screen"][:, -1], [1, 12])
        & (abs(d["screen"][:, 2] - terrain[:, 0]) < 0.001)
        & (np.linalg.norm(terrain[:, 1:3], axis=1) < 1.15)
    )
    ok &= (
        (d["hard_m"] > 0.60)
        & (d["pavement_m"] > 1.50)
        & (d["distance"] < 29)
        & ~d["parking"]
    )
    return (
        ok
        & (d["low"] > 0)
        & (d["canopy"] > 0)
        & (d["any"] > 0.4)
        & (d["tree"] > 1.15)
        & (d["shrub"] > 1.0)
    )


def crop(xy):
    """One stream per source, with a full 3 m halo around every requested cell."""
    path = Path("data/raw/2019/LP/Ground/08")
    h = lawn.hills
    registry = h.ar.pinned(h.av.HOME / "sheets.json", h.av.SHEETS)
    absolute = xy + OFFSET[:2]
    step = 8
    blocks = np.unique(np.floor(absolute / step).astype(int), axis=0)
    around = np.indices((3, 3)).reshape(2, -1).T - 1
    keys = np.unique((blocks[:, None] + around).reshape(-1, 2), axis=0)
    base = keys.min(0)
    keep = np.zeros(keys.max(0) - base + 1, bool)
    keep[tuple((keys - base).T)] = True
    cells = np.unique(
        np.floor((absolute[:, None] + 3 * around) / [400, -300])
        .reshape(-1, 2)
        .astype(int),
        axis=0,
    )
    names = sorted(survey.sheet(i, j) for i, j in cells)
    pieces = []
    for name in names:
        file = path / name[2:4] / name[4:6] / (name + ".zip")
        _require(
            name in registry and sha(file) == registry[name]["raw"],
            "Stale LP registration " + name,
        )
        print("LP", name, flush=True)
        with (
            zipfile.ZipFile(file) as archive,
            archive.open(name + ".las") as raw,
            laspy.open(raw) as reader,
        ):
            for chunk in reader.chunk_iterator(200000):
                x, y = np.asarray(chunk.x), np.asarray(chunk.y)
                i = np.floor(x / step).astype(int) - base[0]
                j = np.floor(y / step).astype(int) - base[1]
                ix = np.flatnonzero(
                    (i >= 0) & (j >= 0) & (i < keep.shape[0]) & (j < keep.shape[1])
                )
                ix = ix[keep[i[ix], j[ix]]]
                if len(ix):
                    pieces.append(
                        np.c_[
                            x[ix],
                            y[ix],
                            np.asarray(chunk.z)[ix],
                            np.asarray(chunk.classification)[ix],
                        ]
                    )
    # Do not count coincident samples twice, including along source seams.
    pts = np.unique(np.vstack(pieces), axis=0)
    return pts[:, :3] - OFFSET, pts[:, 3], names


def orthos(xy):
    centre = xy + OFFSET[:2]
    cell = np.unique(np.floor(centre / [400, -300]).astype(int), axis=0)
    names = sorted(survey.sheet(i, j) for i, j in cell)
    files = []
    for name in names:
        file = src.ortho_path(Path("data/processed/skyline"), name)
        _require(sha(file) == IMAGES[name], "Changed ortho " + name)
        files.append(file)
    offsets = np.array(
        [[0.0, 0.0], [0.35, 0.0], [-0.35, 0.0], [0.0, 0.35], [0.0, -0.35]]
    )
    return survey.orthophoto(files, centre[:, None, :] + offsets), names


def measure(xy, terrain, pts, labels):
    ground, raised = pts[labels == 2], pts[labels == 1]
    direct = src.support(xy, ground, raised)
    strong, obs = tall.strong(xy, terrain, pts, labels)
    multi, signal = lawn.measure(xy, terrain[:, 0], pts, labels)
    return {
        "plane": direct,
        "strong": strong,
        "tall": obs,
        "multi": multi,
        "signal": signal,
    }


def extract(path=EVIDENCE):
    _require(not path.exists(), "Protected LP extraction")
    d = a.read()
    i = np.flatnonzero(openings(d))
    xy = d["xy"][i]
    _require(len(i) > 0, "No openings")
    grid, observed = sites.read_evidence()
    cache = ground_art.sample(grid, observed, xy + OFFSET[:2])
    print(
        len(i),
        "candidates",
        np.count_nonzero(cache["owner"] == 0),
        "unallocated",
        flush=True,
    )
    rgb, sheets = orthos(xy)
    pts, labels, codes = crop(xy)
    print(len(pts), "LP observations", flush=True)
    proof = measure(xy, d["terrain"][i], pts, labels)
    with path.open("xb") as file:
        np.savez_compressed(
            file,
            **proof,
            ids=i,
            rgb=rgb,
            sheets=np.array(sheets),
            codes=np.array(codes),
            cache=cache,
            base=np.array(a.PIN),
        )
    print(sha(path), flush=True)


if __name__ == "__main__":
    extract()
