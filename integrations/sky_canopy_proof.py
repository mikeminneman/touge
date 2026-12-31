"""Near trees under the actual review lenses. CPU, unlit, single alpha threshold."""

import json
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw

from integrations import sky_canopy as art
from integrations import sky_distance_raster as raster
from integrations.growth_sites import require

SIZE = (1002, 564)
VIEWS = [6, 0, 3, 5, 7, 10, 12, 13, 15, 16, 17]
SHADE = (137, 151, 158)
POSE = """
import{drive,viewpoint,stations}from'./site/growth-model.mjs';
import{readFileSync}from'node:fs';
const buf=readFileSync(0);
const path=drive(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength));
console.log(JSON.stringify(stations.map(([,m,yaw,pitch])=>{
 const camera={m,yaw,pitch,height:1.4,lateral:-1.45,fov:81};
 return [camera,viewpoint(path,camera,1002/564)];
})));
"""


def renderer():
    """Use the original frustum, eye-plane clipping and perspective depth."""
    js = raster.RASTER
    header = "const out=new Float32Array(w*h*7),near=.12;"
    depth = "if(out[k] && z>=out[k])continue;"
    require(js.count(header) == 1 and js.count(depth) == 1, "Changed raster protocol")
    return (
        js.replace(
            header,
            header
            + """
const mask=raw.subarray(pos,pos+1536*1536);
pos+=mask.length;let count=0;
""",
        )
        .replace(
            depth,
            """
if(slot>=100){
  count++;
  if(out[k] && z>=out[k])continue;
  const tx=Math.floor(1536*z*(i*a[3]+j*b[3]+q*c[3]));
  const ty=Math.floor(1536*z*(i*a[4]+j*b[4]+q*c[4]));
  if(mask[ty*1536+tx]<86)continue;
}else if(out[k]&&z>=out[k])continue;
""",
        )
        .replace(
            "process.stdout.write(Buffer.from(out.buffer));",
            """
process.stdout.write(Buffer.from(out.buffer));
process.stdout.write(Buffer.from(new Float64Array([count]).buffer));
""",
        )
    )


def assets():
    doc, packets, rows = art.registry()
    drive = art.guard.packet(doc["drive"])
    atlas = np.array(
        Image.open(BytesIO(art.kit.checked(art.HOME / "atlas.png", art.ATLAS))).convert(
            "RGBA"
        )
    )
    require(atlas.shape == (1536, 1536, 4), "Unexpected natural atlas")
    return doc, packets, rows, drive, atlas, json.loads(art.node(POSE, drive))


def geometry(row, mesh):
    v, faces = mesh
    seed = float(np.float32(row["seed"] / 2**32))
    theta = 6.283185 * seed
    s, c = np.sin(theta), np.cos(theta)
    xy = v[:, :2] @ np.array([[s, c], [-c, s]])
    p = np.zeros((len(v), 7), "<f4")
    p[:, :3] = (
        row["xyz"] + np.c_[xy * float(row["radius"]), v[:, 2] * float(row["height"])]
    )
    p[:, 4:6] = v[:, 3:5]
    tone = (
        v[:, 5]
        * (0.76 + 0.14 * v[:, 2] + 0.12 * (xy @ [0.34, -0.61]))
        * (0.95 + 0.11 * seed)
    )
    tone = np.where(v[:, 4] >= 0.75, v[:, 5] * (0.83 + 0.23 * v[:, 2]), tone)
    p[:, 3] = tone
    return p.tobytes() + faces.astype("<u4").tobytes()


def selected(rows, pose, reach=65):
    x = rows["xyz"] - pose["eye"]
    z = x @ pose["forward"]
    r = np.hypot(rows["radius"].astype(float), rows["height"])
    ok = (z + r > 0.12) & (np.linalg.norm(x, axis=1) < reach)
    for key, a in [("right", "tx"), ("up", "ty")]:
        k = pose[a]
        ok &= abs(x @ pose[key]) <= z * k + r * np.hypot(k, 1)
    return np.flatnonzero(ok)


def compare(assets, models, keep, view, sampler=None, distant=None):
    doc, _packets, rows, drive, atlas, cameras = assets
    camera, pose = cameras[view]
    w, h = SIZE
    parts = []
    blocks = []
    eye = np.array(pose["eye"])
    depth_range = 145 if distant is None else 330
    for desc in doc["terrain"]:
        lo, hi = np.reshape(desc["box"], (2, 3))
        if np.linalg.norm(eye - np.clip(eye, lo, hi)) > depth_range:
            continue
        parts.extend(row[:3] for row in desc["parts"])
        blocks.append(art.guard.packet(desc))
    use = selected(rows, pose, 65 if distant is None else 300)
    lod = np.searchsorted(
        [65.0, 172.0], np.linalg.norm(rows["xyz"] - eye, axis=1), side="right"
    )
    shapes = art.shapes(rows)
    pic = []
    stats = []
    for option in [False, True]:
        trees, meshes = [], []
        for i in use:
            slot = shapes[i] - 17
            candidates = models[slot] if lod[i] == 0 else distant[slot][lod[i] - 1]
            mesh = candidates[int(option and not keep[i])]
            family = 100000 if sampler and option and not keep[i] else 0
            trees.append([100 + int(i) + family, len(mesh[0]), mesh[1].size])
            meshes.append(geometry(rows[i], mesh))
        header = {
            "camera": camera,
            "width": w,
            "height": h,
            "mirror": None,
            "driveSize": len(drive),
            "parts": parts + trees,
        }
        script = renderer() if not sampler else sampler[0]
        alpha = atlas[:, :, 3].tobytes() if not sampler else sampler[1]
        raw = art.node(
            script.replace(
                "raw.readInt8(pos+12),raw.readInt8(pos+13),raw.readInt8(pos+14)",
                "raw.readFloatLE(pos+12),0,0",
            ),
            b"".join(
                [json.dumps(header).encode(), b"\n", drive, alpha, *blocks, *meshes]
            ),
        )
        frame = np.frombuffer(raw, "<f4", count=h * w * 7, offset=112).reshape(h, w, 7)
        count = float(np.frombuffer(raw, "<f8", count=1, offset=len(raw) - 8)[0])
        take = frame[:, :, 1] >= 100
        ids = frame[:, :, 1][take].astype(int) % 100000 - 100
        uv = (frame[:, :, 2:4][take] * 1536).astype(int)
        if sampler:
            colours = sampler[2][frame[:, :, 6][take].astype(int), :3]
        else:
            colours = atlas[uv[:, 1], uv[:, 0], :3]
        rgb = colours * frame[:, :, 4][take, None]
        out = np.zeros((h, w, 3), "u1")
        out[:] = SHADE
        out[(frame[:, :, 0] > 0) & ~take] = [94, 100, 84]
        out[take] = np.clip(rgb, 0, 255)
        focus = ids == 462
        pic.append(Image.fromarray(out))
        stats.append(
            {
                "plants": len(use),
                "retained": int(keep[use].sum()),
                "triangles": sum(t[-1] for t in trees) // 3,
                "fragments": int(count),
                "visible": int(take.sum()),
                "focus": int(focus.sum()),
                "changed_roots": int((~keep[use]).sum()),
            }
        )
    return pic, stats


def run(folder, views):
    data = assets()
    keep = art.readback(data)
    folder.mkdir(parents=True, exist_ok=True)
    models = [[art.arrays(m) for m in pair] for pair in art.meshes()]
    report = {}
    for view in views:
        pair, report[view] = compare(data, models, keep, view)
        side = Image.new("RGB", (2008, 605), (30, 35, 36))
        draw = ImageDraw.Draw(side)
        for i, label in enumerate(["Control", "New crowns"]):
            side.paste(pair[i], (i * 1006, 41))
            draw.text(
                (i * 1006 + 15, 8),
                f"{label}     /     View {view}     /     LOD0 trees, fixed alpha and terrain depth",
                font_size=18,
            )
        side.save(folder / f"{view}.png")
        print(view, report[view], flush=True)
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    run(art.HOME / "guarded", range(18))
