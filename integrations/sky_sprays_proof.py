"""Read-only hedge and terrain comparison. No additional artwork is saved."""

import numpy as np

from integrations import sky_bamboo_proof as proof
from integrations import sky_bamboo_sector_proof as camera
from integrations import sky_sprays as study
from integrations import sky_sprays_road as road
from integrations.growth_sites import require

kit = study.kit
VIEWS = (1500, 2700, 9350, 10200, 11150, 12300)


def widths(hit):
    """Mean opaque widths in three height bands in a 2 × 2 metre profile."""
    height, width = hit.shape
    require(width == height and hit.any(), "Empty or distorted profile")
    scale = height / 2
    z = (height - np.arange(height) - 0.5) / scale
    values = []
    for lo, hi in ((0.03, 0.33), (0.33, 0.77), (1.1, 1.62)):
        values.append(float(hit[(z >= lo) & (z < hi)].sum(1).mean() / scale))
    require(values[1] > 0, "Missing mid-stems")
    top = np.argmax(hit[:, hit.any(0)], axis=0)
    return [
        *values,
        values[2] / values[1],
        np.ptp(np.percentile(top, [10, 90])) / scale,
    ]


def profiles(edge, option, texture):
    """Swap the atlas coordinates and positions independently for diagnosis."""
    result = {}
    for name in kit.PLANTS:
        levels = []
        for a, b in zip(edge[name], option[name], strict=True):
            require(a["indices"] == b["indices"], "Different topology")
            masks = {}
            res = {}
            for label, mesh in (
                ("edge", a),
                ("uv", {**a, "uv": b["uv"]}),
                ("shape", {**a, "pos": b["pos"]}),
                ("both", b),
            ):
                values = []
                for angle in range(0, 360, 15):
                    view = proof.profile(mesh, texture, angle, scale=96)
                    hit = np.isfinite(view.z)
                    old = masks.setdefault(angle, hit)
                    difference = np.sum(old ^ hit) / np.sum(old | hit)
                    values.append([*widths(hit), difference, hit.sum(), view.fragments])
                res[label] = np.mean(values, axis=0).round(5).tolist()
            levels.append(res)
        result[name] = levels
    return result


def scoped(vertices, axis):
    offset = vertices - axis[:3]
    along, x, y = (offset @ axis[3:12].reshape(3, 3).T).T
    tx, ty = axis[12:]
    if (
        (along < 0.12).all()
        or (x < -along * tx).all()
        or (x > along * tx).all()
        or (y < -along * ty).all()
        or (y > along * ty).all()
    ):
        return False
    require(along.min() >= 0.12, "Clip the close shrub before replay")
    return True


def exposure(m, texture, models, data):
    """First-hit foliage owners at the 982×552 left sweep angle.

    Every original triangle can occlude the nearest hedge. The root range
    is 56 m. This isolates model changes and leaves the other layers out.
    """
    roots, names, held, base, selected = data
    axis, terrain = camera.frame(m)
    main = np.array([name[2] == "proposal" for name in names])
    distance = np.linalg.norm(roots["xyz"] - axis[:3], axis=1)
    ids = np.flatnonzero(main & (distance < 56))
    ids = ids[np.argsort(distance[ids], kind="stable")]
    basis = study.ridge.guard.transforms(roots[ids])
    d = (
        1.47
        * roots["scale"].astype(float).max(1)
        / (axis[12] * np.maximum(0.12, distance))
    )
    lod = np.where(d >= 0.105, 0, np.where(d >= 0.043, 1, 2))
    views = []
    result = {}
    for label, alternate in (("ridge", base), ("sprays", base | selected)):
        image = proof.Mask(982, 552)
        image.z = np.divide(
            1.0, terrain, out=np.zeros_like(terrain, dtype=float), where=terrain > 0
        )
        owner = np.full_like(terrain, -1, dtype=int)
        for i, matrix in zip(ids, basis, strict=True):
            index = 0 if held[i] else 2 if alternate[i] else 1
            category = kit.PLANTS[int(roots["model"][i]) - 24]
            v, uv, tri = models[index][category][lod[i]]
            xyz = v @ matrix.T + roots["xyz"][i]
            if not scoped(xyz, axis):
                continue
            pos = camera.project(xyz, axis)
            x, y = np.maximum(np.floor(pos[:, :2].min(0)), [0, 0]).astype(int)
            x1, y1 = np.minimum(np.ceil(pos[:, :2].max(0)), [982, 552]).astype(int)
            if x1 <= x or y1 <= y:
                continue
            crop = np.s_[y:y1, x:x1]
            previous = image.z[crop].copy()
            image.draw(pos, uv, tri, np.ones(len(v)), texture, True)
            owner[crop][image.z[crop] > previous] = i
        hits = owner[owner >= 0]
        counts = np.bincount(hits, minlength=len(roots))
        peaks = np.argsort(-counts, kind="stable")[:12]
        result[label] = {
            "pixels": len(hits),
            "bamboo": int(np.sum(roots["model"][hits] == 24)),
            "unique": int((counts > 0).sum()),
            "held_pixels": int(held[hits].sum()),
            "selected_pixels": int(selected[hits].sum()),
            "fragments": image.fragments,
            "lod": np.bincount(lod[hits], minlength=3).tolist(),
            "leading": [
                [
                    *names[k][:2],
                    int(roots["model"][k]),
                    int(counts[k]),
                    bool(selected[k]),
                ]
                for k in peaks
                if counts[k]
            ],
        }
        views.append(owner)
    a, b = views
    result["changed_owner"] = int(np.sum(a != b))
    result["gained"] = int(np.sum((a < 0) & (b >= 0)))
    result["lost"] = int(np.sum((a >= 0) & (b < 0)))
    return result


def main():
    data = road.registration()
    files = kit.source()
    texture = proof.atlas(files["color.dds"])
    texture[:, :, 3][texture[:, :, 3] < 40] = 0
    old = {n: kit.baseline(files, n) for n in kit.PLANTS}
    edge = study.ridge.read_edge()
    option = study.ridge.variant()
    groups = [
        {n: [kit.arrays(m) for m in g[n]] for n in kit.PLANTS}
        for g in (old, edge, option)
    ]
    report = {
        "rows": road.RANGES,
        "profiles": profiles(edge, option, texture),
        "views": {},
    }
    for m in VIEWS:
        r = exposure(m, texture, groups, data)
        print(
            m,
            r["ridge"]["pixels"],
            r["sprays"]["pixels"],
            r["changed_owner"],
            flush=True,
        )
        report["views"][m] = r
    raw = study.ridge.encode(report)
    study.save(study.HOME / "proof.json", raw)
    print(kit.sha(raw))


if __name__ == "__main__":
    main()
