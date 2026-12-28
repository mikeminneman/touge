"""Project actual Touge strip templates onto a metre grid, without game content."""

import itertools
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

UP = np.array([0.0, 1.0, 0.0])
W, H = 1440, 720


def _unit(p):
    return p / np.linalg.norm(p)


def _parts(root, objects, key):
    """Mirror the pinned strip builder's local UV distances and downward axis."""
    textures = {}
    for instance in objects["instances"]:
        name = instance["template"]
        if not name.startswith(key + "_"):
            continue
        spec = objects["templates"][name]["acr_strip"]
        transform = instance["transform"]
        rel = spec["texture"]
        if rel not in textures:
            path = (root / rel).resolve()
            if (
                path.parent != (root / "render").resolve()
                or not path.name.startswith("touge_side_")
                or path.suffix != ".dds"
            ):
                raise ValueError("Expected a generated roadside texture")
            with Image.open(path) as image:
                textures[rel] = np.asarray(image.convert("RGB"))
        rot = Rotation.from_quat(transform["rotation"])
        points = rot.apply(spec["line"]) + transform["position"]
        down = rot.apply([0, -spec["height_m"], 0])
        yield (
            Path(rel).stem.removeprefix("touge_side_"),
            points,
            down,
            spec["repeat_m"],
            textures[rel],
        )


def _camera(parts, road, wall):
    # Focus on a real panel or post and let the nearest road determine the front.
    parts_at = [
        (p, d) for role, p, d, _, _ in parts if role == ("blocks" if wall else "post")
    ]
    p, d = parts_at[len(parts_at) // 2]
    target = p[len(p) // 2] + d * 0.48 if wall else p[:-1].mean(axis=0) + d * 0.4
    base = (
        p[len(p) // 2] + d + UP * 0.08 if wall else p[:-1].mean(axis=0) + d + UP * 0.12
    )
    at = np.argmin(np.linalg.norm(road - target, axis=1))
    tangent = _unit(road[min(at + 4, len(road) - 1)] - road[max(at - 4, 0)])
    normal = _unit(np.cross(tangent, UP))
    if normal @ (road[at] - target) < 0:
        normal = -normal
    right = _unit(np.cross(UP, normal))
    span = np.linalg.norm(d) * 2.15 if wall else 4.1
    eye = target + span * (normal * 0.84 - right * 0.56 + UP * 0.20)
    forward = _unit(target - eye)
    across = _unit(np.cross(forward, UP))
    vertical = np.cross(across, forward)
    basis = np.column_stack((across, -vertical, forward))
    # A neutral ground datum aligned to the local road grade.
    floor = _unit(UP - tangent * tangent[1])
    return eye, basis, base, floor, right, normal


def _render(parts, road, wall):
    eye, basis, base, floor, right, normal = _camera(parts, road, wall)
    focal = W * 0.96
    y, x = np.ogrid[:H, :W]
    rays = np.empty((H, W, 3), np.float32)
    rays[:, :, 0] = (x + 0.5 - W / 2) / focal
    rays[:, :, 1] = (y + 0.5 - H / 2) / focal
    rays[:, :, 2] = 1
    depth = np.full((H, W), np.inf)
    film = np.empty((H, W, 3), np.float32)
    film[:] = [29, 48, 53] + (y[:, :, None] / H) * np.array([42, 54, 54])
    slope = rays @ (basis.T @ floor)
    ground = (base - eye) @ floor / np.minimum(slope, -0.001)
    valid = (slope < 0) & (ground < 50)
    depth[valid] = ground[valid]
    rays_floor = rays[valid] * ground[valid, None]
    coords = rays_floor @ (basis.T @ np.column_stack((right, normal))) + (
        eye - base
    ) @ np.column_stack((right, normal))
    grid = np.min(np.abs(coords - np.round(coords)), axis=1)
    value = 22 * np.clip(1 - grid * focal / ground[valid], 0, 1) - 20 * np.exp(
        -np.abs(coords[:, 1]) * 4
    )
    colour = np.array([68, 86, 87]) + value[:, None]
    film[valid] += (colour - film[valid]) * np.exp(-ground[valid, None] / 28)
    light = _unit(normal + UP - 0.65 * right)
    for _role, path, down, repeat, img in parts:
        u = 0.0
        for start, end in itertools.pairwise(path):
            edge = end - start
            width = np.linalg.norm(edge) / repeat
            u0 = u
            u += width
            # Intersect camera rays with the original quad plane. Normalization
            # gives a perspective-correct material lookup even on battered cuts.
            delta = start - eye
            points = (
                np.array([delta, delta + edge, delta + edge + down, delta + down])
            ) @ basis
            if points[:, 2].max() <= 0:
                continue
            screen = points[:, :2] * focal / np.maximum(points[:, 2:], 0.0001) + [
                W / 2,
                H / 2,
            ]
            i, j = np.maximum(0, np.floor(screen.min(axis=0))).astype(int)
            m, n = np.minimum([W, H], np.ceil(screen.max(axis=0))).astype(int)
            if i >= m or j >= n:
                continue
            matrix = basis.T @ np.column_stack((edge, down, delta))
            if abs(np.linalg.det(matrix)) < 1e-10:
                continue
            region = np.s_[j:n, i:m]
            a, b, c = np.moveaxis(rays[region] @ np.linalg.inv(matrix).T, -1, 0)
            inside = (
                (c > 0)
                & (a >= 0)
                & (a <= c)
                & (b >= 0)
                & (b <= c)
                & (c > 1 / depth[region])
            )
            z = 1 / c[inside]
            v = ((b[inside] * z) * len(img)).astype(int).clip(0, len(img) - 1)
            t = ((u0 + a[inside] * z * width) * img.shape[1]).astype(int) % img.shape[1]
            facing = _unit(np.cross(edge, down))
            if delta @ facing > 0:
                facing = -facing
            shade = 0.79 + 0.52 * max(0, light @ facing) + 0.24 * max(0, facing[1])
            film[region][inside] = img[v, t] * shade
            depth[region][inside] = z
    return Image.fromarray(np.clip(film, 0, 255).astype("uint8")).resize(
        (960, 480), Image.Resampling.LANCZOS
    )


def render_samples(prepared: Path, generated: Path):
    stage = json.loads((prepared / "stage.json").read_bytes())
    rows = json.loads((prepared / "roadside-review.json").read_bytes())
    generated.mkdir(parents=True, exist_ok=True)
    chosen = {}
    for wall, category, filename in [
        (True, "retaining_wall", "wall.png"),
        (False, "guardrail", "rail.png"),
    ]:
        found = [
            r for r in rows if r["category"] == category and r["status"] == "placed"
        ]
        if not found:
            continue
        row = max(found, key=lambda r: r["length_m"])
        parts = list(_parts(prepared, stage["objects"], row["prefix"]))
        _render(parts, np.array(stage["road_line"])[:, :3], wall).save(
            generated / filename
        )
        chosen[filename] = row["id"]
    return chosen


if __name__ == "__main__":
    print(render_samples(*map(Path, sys.argv[1:])))
