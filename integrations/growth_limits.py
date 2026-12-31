"""Horizontal vegetation constraints on Skyline Detailed 4.201, local B43 EN metres.

load() only reads the registered private cache. query(xy) returns distances
to closed sets, zero inside, with one nearest reason per set. allowed()
uses a disc around every centre. No height sampling or live stage access.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely as sh

from touge.acr import _require

ROOT = Path(".work/skyline/growth-limits/r1")
MANIFEST = "f3c7fc7c3a86657d3b277c7d075d8b3942fb55f27cb276f9045306163bfcdb71"
FRAME = "a4d5ebe7fbf8424ccc68"
VERSION = "4.201-civil-v1-" + MANIFEST[:12]
FLAT_M = 0.18
MOW_M = 0.65
BATCH = 50000


# Margins are procedural choices in metres. The caller supplies the actual
# largest plant reach, including any scatter, leaning blades and animation.
def _radii(radius_m, height_m):
    r, h = np.broadcast_arrays(
        np.asarray(radius_m, dtype=float), np.asarray(height_m, dtype=float)
    )
    _require(
        np.isfinite(r).all()
        and np.isfinite(h).all()
        and (r >= 0).all()
        and (h >= 0).all(),
        "Expected finite, nonnegative radius and height in metres",
    )
    return r + np.where(h <= FLAT_M, 0.025, 0.08), np.where(h <= FLAT_M, -1.0, r + 0.10)


def _points(x, y=None):
    if y is None:
        a = np.asarray(x, dtype=float)
        _require(
            a.ndim >= 1 and a.shape[-1] == 2,
            "Expected xy[...,2] in local B43 east, north metres",
        )
    else:
        a = np.stack(
            np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(y, dtype=float)),
            axis=-1,
        )
    _require(
        np.isfinite(a).all() and (np.abs(a) < 25000).all(),
        "Expected finite local B43 east, north metres",
    )
    return a


@dataclass(frozen=True)
class Clearance:
    """Use the first three positional arguments to replay a distance cache."""

    hard_m: np.ndarray
    soft_m: np.ndarray
    pavement_m: np.ndarray
    hard_reason: np.ndarray | None = None
    soft_reason: np.ndarray | None = None

    def allowed(self, radius_m, height_m):
        hard, soft = _radii(radius_m, height_m)
        d, e, p = np.broadcast_arrays(self.hard_m, self.soft_m, self.pavement_m)
        _require(
            np.isfinite(d).all()
            and np.isfinite(e).all()
            and np.isfinite(p).all()
            and (d >= 0).all()
            and (e >= 0).all()
            and (p + 1e-8 >= d).all(),
            "Invalid stored civil distances",
        )
        return (d > hard) & (e > soft)


def _flat(shapes, reason):
    """Index individual members without destroying holes or linear features."""
    while np.any(sh.get_type_id(shapes) > 3):
        shapes, index = sh.get_parts(shapes, return_index=True)
        reason = reason[index]
    return shapes, reason


# Resolve distance ties deterministically, including overlaps inside pavement.
_PRIORITY = (
    "event",
    "gantry",
    "parking",
    "paint",
    "gutter",
    "kerb",
    "post",
    "pole",
    "delineator",
    "fixture",
    "building",
    "toll",
    "wall",
    "low_rail",
    "road",
    "edge",
    "apron",
    "service",
    "deck",
    "lot_reserve",
    "mapped_parking",
    "mapped_roof",
    "branch",
    "turnout",
    "water",
    "median",
    "rail",
    "wire",
    "path",
    "mowing",
)
_RANK = {s: i for i, s in enumerate(_PRIORITY)}
_NAMES = np.array(_PRIORITY, dtype="<U16")


class _Index:
    def __init__(self, rows):
        _require(bool(rows), "Missing civil layer")
        labels = np.concatenate(
            [np.full(len(g), _RANK[k], dtype=np.uint8) for k, g in rows]
        )
        geometry, self.labels = _flat(np.concatenate([g for _, g in rows]), labels)
        _require(
            len(geometry) > 0 and not sh.is_empty(geometry).any(),
            "Missing obstacle geometry",
        )
        self.tree = sh.STRtree(geometry, node_capacity=5)

    def nearest(self, points):
        (i, j), d = self.tree.query_nearest(
            points, return_distance=True, all_matches=True
        )
        ds = np.empty(len(points))
        rank = np.full(len(points), 255, dtype=np.uint8)
        ds[i] = d
        np.minimum.at(rank, i, self.labels[j])
        _require((rank != 255).all(), "Missing civil distance")
        return ds, rank

    def hit(self, points, dist):
        mask = np.zeros(len(points), bool)
        # Bound pair output for unusually broad envelopes.
        for start in range(0, len(points), 4096):
            section = slice(start, start + 4096)
            i, _ = self.tree.query(
                points[section], predicate="dwithin", distance=dist[section]
            )
            mask[start + i] = True
        return mask


class Limits:
    def __init__(self, rows):
        self._paved = _Index(rows["paved"])
        self._hard = _Index(rows["hard"])
        self._soft = _Index(rows["soft"])

    def query(self, x, y=None):
        a = _points(x, y)
        shape = a.shape[:-1]
        xy = a.reshape(-1, 2)
        hard, soft, paved = np.empty((3, len(xy)))
        hr, sr = np.empty((2, len(xy)), dtype=np.uint8)
        for k in range(0, len(xy), BATCH):
            span = slice(k, k + BATCH)
            points = sh.points(xy[span])
            d, dr = self._paved.nearest(points)
            h, raw = self._hard.nearest(points)
            e, er = self._soft.nearest(points)
            paved[span] = d
            hard[span] = np.minimum(d, h)
            hr[span] = np.where((d < h) | ((d == h) & (dr < raw)), dr, raw)
            mowed = np.maximum(d - MOW_M, 0.0)
            soft[span] = np.minimum(e, mowed)
            sr[span] = np.where(mowed < e, _RANK["mowing"], er)
        return Clearance(
            hard.reshape(shape),
            soft.reshape(shape),
            paved.reshape(shape),
            _NAMES[hr].reshape(shape),
            _NAMES[sr].reshape(shape),
        )

    def pavement(self, x, y=None):
        a = _points(x, y)
        return self._paved.nearest(sh.points(a.reshape(-1, 2)))[0].reshape(a.shape[:-1])

    def allowed(self, xy, radius_m, height_m):
        a = _points(xy)
        hard, soft = _radii(radius_m, height_m)
        east, north, hard, soft = np.broadcast_arrays(a[..., 0], a[..., 1], hard, soft)
        shape = east.shape
        points = sh.points(east.ravel(), north.ravel())
        hard, soft = hard.ravel(), soft.ravel()
        reach = np.where(soft < 0, hard, np.maximum(hard, soft + MOW_M))
        ok = ~self._paved.hit(points, reach)
        i = np.flatnonzero(ok)
        ok[i] = ~self._hard.hit(points[i], hard[i])
        i = np.flatnonzero(ok & (soft >= 0))
        ok[i] = ~self._soft.hit(points[i], soft[i])
        return ok.reshape(shape)


def _verified(file, pin):
    raw = file.read_bytes()
    _require(
        hashlib.sha256(raw).hexdigest() == pin,
        f"Changed civil exclusion input {file.name}",
    )
    return raw


def load(folder=ROOT):
    """Load once per process. Runs no build, scans no game directory."""
    folder = Path(folder)
    doc = json.loads(_verified(folder / "manifest.json", MANIFEST))
    _require(doc["frame"] == FRAME and doc["stage"] == "4.201", "Wrong stage frame")
    rows = {"paved": [], "hard": [], "soft": []}
    for layer in doc["layers"]:
        raw = _verified(folder / layer["file"], layer["sha256"])
        shapes = sh.from_wkb(
            [bytes.fromhex(x) for x in raw.decode("ascii").splitlines()]
        )
        _require(len(shapes) == layer["pieces"], "Incomplete exclusion cache")
        rows[layer["class"]].append((layer["reason"], shapes))
    return Limits(rows)
