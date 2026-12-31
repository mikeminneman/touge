"""Far-side Ashi colour diagnosis. Report only, never writes a texture or scene."""

import json
import subprocess

import numpy as np
import shapely as sh
from scipy.ndimage import map_coordinates

from integrations import growth_hills_data as g
from integrations import growth_hills_gaps as gaps
from scripts import growth_view
from scripts.ground_survey import require
from touge import visual_relief
from touge.project import sha

CAST = (
    gaps.SCENE
    + r"""
const results=[];
for(const i of [12,13,15]){
 const [label,m,yaw,pitch]=stations[i];
 const {eye,forward,right,up,tx,ty}=viewpoint(drive,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
 for(let y=35;y<160;y++)for(let x=0;x<480;x++){
   const u=tx*((x+.5)/240-1),v=ty*(1-(y+.5)/135);
   const ray=forward.map((q,j)=>q+u*right[j]+v*up[j]),dir=ray.map(r=>r/Math.hypot(...ray));
   let depth=45000,layer="";
   for(const [name,hit] of blocks){
     const distance=hit(eye,dir,depth);
     if(distance<depth){depth=distance;layer=name;}
   }
   if(layer==="touge_vista"&&depth>1000)results.push(i,x,y,depth,...eye,...dir.map((d,j)=>eye[j]+depth*d));
 }
}
process.stdout.write(Buffer.from(new Float64Array(results).buffer));
"""
)


def rays():
    _, _, _, drive, _, _ = g.ar.bind()
    doc = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "control": gaps.review.POSES,
    }
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", CAST],
        input=json.dumps(doc).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    return np.frombuffer(raw, "<f8").reshape(-1, 10)


def smooth(lo, hi, a):
    t = np.clip((a - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def colour(control, uv):
    # Unchanged regional quadrant of the 4.201 texture. Ignore the 1 km
    # foreground and the separate near-LP subchart.
    size, start, end = g.av.hill_art.layouts(control)[0]
    require(size == 4096, "Unexpected surface resolution")
    decode = g.av.valley_trial._encoder().__globals__["decode_bc1"]
    part = decode(control[start:end], size, size)[:2048, :2048]
    return (
        np.column_stack(
            [
                map_coordinates(
                    part[:, :, c].astype("f4"), (uv * 2048 - 0.5).T[::-1], order=1
                )
                for c in range(3)
            ]
        )
        / 255.0
    )


def survey():
    a = rays()
    _, info, lake, _, _ = g.av.register()
    water = sh.affinity.translate(lake, -g.ORIGIN[0], -g.ORIGIN[1])
    lines = sh.linestrings(np.stack([a[:, 4:6], a[:, 7:9]], axis=1))
    crossing = sh.intersects(lines, water)
    uv = visual_relief.uv(a[:, 7:9], info["relief"])
    tex = g.detail_vista.ROOT / "final/touge_vista.dds"
    require(sha(tex) == growth_view.VISTA, "Changed regional texture")
    rgb = colour(tex.read_bytes(), uv)
    addr = np.floor(uv * 2048).astype(int)
    ranges = a[:, 3]
    summary = {}
    for view in (12, 13, 15):
        selected = a[:, 0] == view
        hit = crossing & selected
        result = {"rays": int(selected.sum()), "crossing": int(hit.sum())}
        if hit.any():
            d = ranges[hit]
            c = rgb[hit]
            y = c @ np.array([0.21, 0.72, 0.07])
            compression = 0.60 * smooth(225, 1190, d)
            grey = (1 - compression[:, None]) * c + compression[:, None] * (
                y[:, None] * [0.93, 0.987, 1.08]
            )
            strength = (1 - smooth(0.11, 0.32, y)) * smooth(110, 495, d) * 0.34
            local = grey + (np.array([0.31, 0.39, 0.408]) - grey) * strength[:, None]
            mix = 0.18 + 0.41 * (1 - np.exp(-0.000079 * d))
            low = 1 - smooth(0.10, 0.34, local @ [0.21, 0.72, 0.07])
            mix = np.minimum(0.66, mix + 0.14 * low)
            base = np.array([0.358, 0.417, 0.482])
            air = base + smooth(850, 7900, d)[:, None] * ([0.646, 0.709, 0.769] - base)
            final = local + mix[:, None] * (air - local)
            pix = addr[hit]
            q0 = visual_relief.offsets(pix / 2048.0, info["relief"])
            q1 = visual_relief.offsets((pix + 1) / 2048.0, info["relief"])
            result.update(
                range_m=np.percentile(d, [10, 50, 90]).round(1).tolist(),
                unique_texels=len(np.unique(pix, axis=0)),
                median_m_per_texel=np.median(q1 - q0, axis=0).round(1).tolist(),
                nominal_m_per_pixel=round(
                    float(np.median(d) * np.tan(np.deg2rad(40.5)) / 960), 1
                ),
                rgb_source=np.median(c * 255, axis=0).round(1).tolist(),
                rgb_preview=np.median(final * 255, axis=0).round(1).tolist(),
                air_fraction=round(float(np.median(mix)), 3),
                tint_fraction=round(float(np.median(strength)), 3),
                luma_spread=np.percentile(y * 255, [10, 90]).round(1).tolist(),
            )
        summary[view] = result
    return summary


if __name__ == "__main__":
    print(json.dumps(survey(), ensure_ascii=False, indent=2))
