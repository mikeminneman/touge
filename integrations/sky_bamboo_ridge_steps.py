"""Matched projected LOD switches and a conservative 4800 m gap estimate."""

import numpy as np
from scipy.spatial import ConvexHull

from integrations import sky_bamboo_ridge_proof as study
from integrations.growth_sites import require

ridge, kit, road = study.ridge, study.kit, study.road


def projection(mesh, texture, angle, width, distance):
    # Unit scales. Look horizontally at 1 m above the root and centre on a
    # pixel boundary at both widths. Hold the lens fixed across each switch.
    v, uv, faces = kit.arrays(mesh)
    a = np.deg2rad(angle)
    z = distance + v[:, 1] * np.cos(a) - v[:, 0] * np.sin(a)
    x = v[:, 0] * np.cos(a) + v[:, 1] * np.sin(a)
    focal = width * 0.5 / np.tan(np.deg2rad(47))
    q = np.c_[100 + focal * x / z, 100 + focal * (1 - v[:, 2]) / z, 1 / z]
    require(q[:, :2].min() > 0 and q[:, :2].max() < 200, "Clipped transition")
    pic = study.proof.Mask(200, 200)
    pic.draw(q, uv, faces, v[:, 2], texture, True)
    return np.isfinite(pic.z)


def switches(edge, trial, texture):
    table = []
    for w in (982, 2150):
        for i, threshold in enumerate((0.105, 0.043)):
            distance = 1.47 / (threshold * np.tan(np.deg2rad(47)))
            for n in kit.PLANTS:
                record = {
                    "name": n,
                    "width": w,
                    "levels": [i, i + 1],
                    "distance_m": distance,
                }
                for label, shape in (("Edge", edge), ("Ridge", trial)):
                    values = []
                    for angle in range(0, 360, 15):
                        a, b = [
                            projection(shape[n][j], texture, angle, w, distance)
                            for j in (i, i + 1)
                        ]
                        scores = study.pair(a, b)
                        scores["absolute_change_pct"] = float(
                            100 * abs(scores["delta"]) / a.sum()
                        )
                        values.append(scores)
                    record[label] = study.average(values)
                    record[label]["worst_overlap"] = min(v["overlap"] for v in values)
                table.append(record)
    return table


def beyond_reach(axis, rows, depth):
    """Overestimate by an opaque vertical prism over every old horizontal hull.

    The actual waist may be narrower. Allow the entire original height, all
    windless positions and no alpha. Compute a second limit with depth.
    """
    raw = kit.source()
    envelopes = []
    for name in kit.PLANTS:
        p = np.vstack([kit.arrays(k)[0] for k in kit.baseline(raw, name)])
        xy = p[ConvexHull(p[:, :2]).vertices, :2]
        envelopes.append(
            np.vstack(
                [np.c_[xy, np.full(len(xy), z)] for z in (p[:, 2].min(), p[:, 2].max())]
            )
        )
    y, x = np.mgrid[243:267, 380:537] + 0.5
    samples = np.c_[x.ravel(), y.ravel()]
    cover = np.zeros(len(samples), bool)
    clear = cover.copy()
    delta = (
        axis[3:6]
        + ((samples[:, 0:1] / 491 - 1) * axis[12]) * axis[6:9]
        + ((1 - samples[:, 1:2] / 276) * axis[13]) * axis[9:12]
    )
    stop = depth[243:267, 380:537].ravel()
    v = rows["xyz"] - axis[:3]
    take = (v @ axis[3:6] > 4) & (np.linalg.norm(v, axis=1) < 56)
    for row, mat in zip(rows[take], ridge.guard.transforms(rows[take]), strict=True):
        prism = envelopes[int(row["model"]) - 24] @ mat.T + row["xyz"]
        pts = study.camera.project(prism, axis)
        require((pts[:, 2] > 0).all(), "Near clipping in envelope")
        eq = ConvexHull(pts[:, :2]).equations
        visible = (samples @ eq[:, :2].T + eq[:, 2]).max(1) <= 1e-5
        cover |= visible
        if visible.any():
            planes = ConvexHull(prism).equations
            side = delta[visible] @ planes[:, :3].T
            offset = planes[:, :3] @ axis[:3] + planes[:, 3]
            start = np.max(
                np.divide(
                    -offset, side, where=side < 0, out=np.full_like(side, -np.inf)
                ),
                axis=1,
            )
            clear[visible] |= (stop[visible] <= 0) | (start <= stop[visible] + 0.002)
    return [
        (np.flatnonzero(~m.reshape(y.shape).any(0)) + 380).tolist()
        for m in (cover, clear)
    ]


def run():
    rows, names, _, _, _, _ = road.registration()
    main = np.array([n[2] == "proposal" for n in names])
    axis, depth = study.frame(4800)
    no_plant, terrain = beyond_reach(axis, rows[main], depth)
    print("Outside limits without and with depth", no_plant, terrain, flush=True)
    table = switches(
        ridge.read_edge(), ridge.variant(), study.proof.atlas(kit.source()["color.dds"])
    )
    output = {
        "kit": road.KIT,
        "selector": road.SEL,
        "unreachable_4800": no_plant,
        "unreachable_with_depth": terrain,
        "switches": table,
    }
    study.OUT.mkdir(exist_ok=True, parents=True)
    (study.OUT / "steps.json").write_bytes(ridge.encode(output))
    for row in table:
        print(
            row["width"],
            row["levels"][0],
            row["name"],
            row["Edge"]["overlap"],
            row["Ridge"]["overlap"],
        )


if __name__ == "__main__":
    run()
