"""Read only repeated low and mid class-1 heights in the reviewed corridor.

The open-hills thicket register deliberately omits metres with high returns.
These measurements use the owning section crop and fitted ground plane
unchanged. A non-ground laser return can also be an object, bank or fence.
"""

import json
import zipfile
from pathlib import Path

import numpy as np

from integrations import growth_sites as sites
from integrations import sector_d_review as review
from integrations.growth_hills_returns import third
from integrations.growth_sites import require
from touge.project import sha

METADATA = "501b063aa2918fd7555ff5d22aef491f1441fb74bd869122e6a847efa84ff115"
BANDS = ((0.15, 0.8), (0.8, 4.0), (0.8, 2.25))
COLUMNS = ("low", "middle")
STEP = 180000


def points(path, chunk=STEP):
    """Stream synchronized rows of the frozen cloud without unpacking the full crop."""
    with (
        zipfile.ZipFile(path) as source,
        source.open("p.npy") as xyz,
        source.open("cls.npy") as classes,
    ):

        def header(stream):
            version = np.lib.format.read_magic(stream)
            require(version == (1, 0), "Unsupported cloud header")
            shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream)
            require(
                not fortran and dtype.kind in "uif", "Expected flat numeric records"
            )
            return shape, dtype

        shape, kind = header(xyz)
        cl, ctype = header(classes)
        require(
            shape == (cl[0], 3)
            and cl == (shape[0],)
            and kind == np.dtype("<f8")
            and ctype == np.dtype("u1"),
            "Changed section survey layout",
        )
        for start in range(0, shape[0], chunk):
            n = min(chunk, shape[0] - start)
            p = np.frombuffer(xyz.read(n * 24), kind).reshape(n, 3)
            c = np.frombuffer(classes.read(n), ctype).reshape(n)
            yield p[c == 1]
        require(
            not xyz.read(1) and not classes.read(1), "Unexpected trailing cloud data"
        )


def layer(ids, points, fit):
    delta = points[:, :2] - np.floor(points[:, :2]) - 0.5
    return (
        points[:, 2]
        - fit["height"][ids]
        - (delta[:, 0] * fit["u"][ids] + delta[:, 1] * fit["v"][ids])
    )


def measure(grid, records, ids, streams):
    """Each metre has one owner. Verify counts against fit precision bounds."""
    keys = np.asarray(ids)
    require(
        len(keys) > 0
        and (keys >= 0).all()
        and (np.diff(keys) > 0).all()
        and records["ok"][keys].all(),
        "Expected valid, sorted survey cells",
    )
    n = len(keys)
    owners = records["owner"][keys]
    lookup = np.full(grid.size + 1, -1, dtype=np.int32)
    lookup[keys] = np.arange(n)
    count = np.zeros((len(BANDS), n), dtype=np.int64)
    # The existing census counted against float64 fit coefficients and kept
    # float32 coefficients. Bound each rounded coefficient by its own ULP,
    # then ignore any return close enough to move between bands.
    fit = records[keys]
    tolerance = np.abs(np.spacing(fit["height"])).astype(float)
    tolerance += (
        0.5 * (np.abs(np.spacing(fit["u"])) + np.abs(np.spacing(fit["v"]))) + 1e-10
    )
    possible = np.zeros_like(count)
    sectors = np.zeros_like(count, dtype=np.uint16)
    peaks = np.full((len(BANDS), n, 3), -np.inf)
    for owner in np.unique(owners):
        for data in streams(int(owner)):
            target = lookup[grid.index(data)]
            keep = (target >= 0) & (owners[target] == owner)
            if not keep.any():
                continue
            index = target[keep]
            rise = layer(keys[index], data[keep], records)
            eps = tolerance[index]
            x, y = (np.floor(data[keep, :2] * 4).astype(int) % 4).T
            flags = (1 << (4 * x + y)).astype(np.uint16)
            for j, (a, b) in enumerate(BANDS):
                possible[j] += np.bincount(
                    index[(rise >= a - eps) & (rise < b + eps)], minlength=n
                )
                use = (rise >= a + eps) & (rise < b - eps)
                third(index[use], rise[use], count[j], peaks[j])
                np.bitwise_or.at(sectors[j], index[use], flags[use])
    for k, column in enumerate(COLUMNS):
        original = records[column][keys]
        require(
            ((original >= count[k]) & (original <= possible[k])).all(),
            "Plant-band count disagrees with original survey",
        )
        print(
            column,
            "discarded band-edge returns",
            int((original - count[k]).sum()),
            flush=True,
        )
    samples = (
        np.unpackbits(sectors.view("u1").reshape(-1, 2), axis=1)
        .sum(1)
        .reshape(sectors.shape)
    )
    return np.where(samples >= 3, peaks.min(axis=2), 0).T


def generate(folder=review.OUT):
    require(folder.resolve().is_relative_to(review.OUT.resolve()), "Private study only")
    folder.mkdir(exist_ok=True, parents=True)
    dest = folder / "levels.npz"
    require(not dest.exists(), "Keep previous height registers")
    meta = sites.CACHE.with_suffix(".json")
    require(sha(meta) == METADATA, "Changed survey metadata")
    registration = json.loads(meta.read_bytes())
    require(
        registration["cache_sha256"] == sites.EVIDENCE
        and registration["frame"] == sites.control.FRAME,
        "Unexpected section registration",
    )
    sources = list(registration["clouds"].items())

    def streams(owner):
        require(1 <= owner <= len(sources), "No registered source")
        source, pin = sources[owner - 1]
        file = Path("data/processed") / source / "cloud.npz"
        print("Reading", source, flush=True)
        require(sha(file) == pin, "Survey crop changed")
        yield from points(file)

    # The collar includes the camera overlap plus neighbouring cells for any
    # root jitter, including cells spanning a section or a map tile boundary.
    xy = review.source()["xy"].reshape(-1, 2) + sites.control.ORIGIN[:2]
    grid, records = sites.read_evidence()
    k = np.unique(grid.index(xy))
    xy = grid.centres(k[k >= 0])
    apron = np.indices((3, 3)).reshape(2, -1).T - 1
    k = np.unique(grid.index((xy[:, None] + apron).reshape(-1, 2)))
    mask = (
        (k >= 0)
        & records["ok"][k]
        & ((records["low"][k] >= 3) | (records["middle"][k] >= 3))
    )
    k = k[mask]
    values = measure(grid, records, k, streams)
    np.savez_compressed(dest, ids=k, heights=values)
    print("Measured", len(k), "m²", (values > 0).sum(0), sha(dest), flush=True)


if __name__ == "__main__":
    generate()
