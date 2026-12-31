"""Read-only diagnostics of the two residual peaks in the earlier bench."""

import numpy as np
import shapely as sh

from integrations import sky_bench as bench
from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_verify as verify
from integrations import sky_rubble as previous
from integrations import sky_rubble_grid as grid
from integrations import sky_rubble_packet as packet
from integrations import sky_terrace as terrace
from touge.acr import _require


def layer(index, variant):
    (cell,), _ = verify.contents(variant.OUT, variant.PIN, index)
    data = src.v9.packet(cell["cell"], variant.OUT)
    return np.vstack(
        [
            v["xyz"][f].astype(float)
            for k, v, f in packet.parts(cell["cell"], data)
            if k in (1, 12)
        ]
    )


def analyse(p, ground, before, after, g):
    _require(np.array_equal(before, after), "Changed eastern bench")
    points = np.unique(before.reshape(-1, 3), axis=0)
    along, side, height = grid.axes(p, points).T
    weights = mats.project(
        ground.reshape(-1, 3), np.arange(ground.size // 3).reshape(-1, 3), points[:, :2]
    )
    drop = weights @ ground[:, :, 2].ravel() - points[:, 2]
    u, v, h = grid.axes(p, g[:, :3]).T
    rows = []
    for centre in (7.85, 9.91):
        for a, b in ((-0.175, -0.012), (-0.4, -0.18), (-0.625, -0.48)):
            mask = (abs(centre - along) < 0.39) & (side >= a) & (side < b)
            _require(mask.any(), "Missing bench band")
            k = np.flatnonzero(mask)[np.argmax(height[mask])]
            support = (abs(centre - u) < 0.65) & (v >= a) & (v < b)
            evidence = {}
            for source in (90, 91):
                sample = h[support & (g[:, 3] == source)]
                evidence[source] = [
                    len(sample),
                    float(np.median(sample)) if len(sample) else None,
                ]
            rows.append(
                {
                    "window_centre_m": centre,
                    "band_m": [a, b],
                    "peak_along_side_height_drop_m": [
                        float(x[k]) for x in (along, side, height, drop)
                    ],
                    "capped": int((drop[mask] >= 0.6999).sum()),
                    "knots": int(mask.sum()),
                    "laser_count_median_m": evidence,
                }
            )
    return rows


def review():
    index = src.v9.registered()[0]
    _, track, g = previous.baseline(index)
    p = np.c_[track[:, 1:3], track[:, 5]]
    corridor = sh.LineString(p[:, :2])

    def local(tri):
        return tri[sh.dwithin(sh.polygons(tri[:, :, :2]), corridor, 1.2)]

    ground = local(cut.control_triangles(p, index)[0])
    before, after = [local(layer(index, m)) for m in (bench, terrace)]
    _require(len(before) == 7459, "Unregistered bench comparison")
    g = g[sh.dwithin(sh.points(g[:, :2]), corridor, 1.2)]
    return analyse(p, ground, before, after, g)


if __name__ == "__main__":
    for row in review():
        print(row)
