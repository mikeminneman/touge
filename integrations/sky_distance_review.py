"""Reproduce local distance and water controls, with no renderer or game writes."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl

import numpy as np
from PIL import Image

from integrations import sky_distance as s
from integrations import sky_distance_capture as capture
from integrations import sky_distance_water as water
from integrations.growth_ridge_trace import control
from scripts.ground_survey import require
from touge.project import sha

PRIVATE = Path(".work/skyline/growth-view")
CAPTURES = {
    "v9": "f20d4fab91b3c479963993c8b2f2022b3813090b76b06aaa7a5b178373b2997d",
    "ridge1": "691fbe8b02d2b29ed1a1861556524c5351b16937a488783d054d915a61cd2846",
}
REGIONS = {
    6: {"sky": (507, 156, 529, 171), "summit": (507, 184, 529, 196)},
    15: {
        "forested_hill": (632, 195, 761, 230),
        "far_ridge": (82, 144, 187, 184),
        "water": (24, 245, 158, 264),
    },
}
REFERENCES = {
    "references/Ashinoko_Skyline_02.jpg": (
        "edf0e21856f546dda3f938c1eefd72976a3f91d0aba2135dd8d0ace47ad8fa43",
        {
            "slope": (3260, 825, 3430, 996),
            "woods": (2200, 560, 2470, 702),
            "across_lake": (1640, 369, 1810, 477),
            "horizon": (1995, 344, 2135, 378),
        },
    ),
    "vegetation-video/minami-ride/3644.jpg": (
        "c29fabd2c5076955f42e03ca13ddb5fecc0857c255410ba87879fb0403b8ef25",
        {"verge": (397, 571, 530, 668), "ridge": (1370, 539, 1480, 580)},
    ),
}
# No pixels from any of these reference images are written to the preview.


def stats(rgb):
    y = rgb @ s.LUMA
    return {
        "n": len(rgb),
        "median_rgb": np.median(rgb, axis=0).round(2).tolist(),
        "luma_p10_50_90": np.percentile(y, [10, 50, 90]).round(3).tolist(),
        "luma_sd": round(float(y.std()), 3),
    }


def measure(source, windows):
    with Image.open(source) as im:
        frame = np.asarray(im.convert("RGB"))
    out = {}
    for key, (x, y, x1, y1) in windows.items():
        require(
            0 <= x < x1 <= frame.shape[1] and 0 <= y < y1 <= frame.shape[0],
            "Invalid review region",
        )
        out[key] = stats(frame[y:y1, x:x1].reshape(-1, 3))
    return {"sha256": sha(source), "samples": out}


def cameras(version):
    f = PRIVATE / version / "captures.json"
    require(sha(f) == CAPTURES[version], "Unknown review camera list")
    return {r["i"]: r["after"] for r in json.loads(f.read_bytes())}


def match(old, new):
    require(all(old[k] == new[k] for k in ["faces", "roots", "m"]), "Different scene")

    def query(c):
        pairs = parse_qsl(
            c["url"].lstrip("?"), keep_blank_values=True, strict_parsing=True
        )
        require(len(pairs) == len(dict(pairs)), "Ambiguous camera")
        return dict(pairs)

    a, b = query(old), query(new)
    require(
        b == {**a, "distance": "1", "verge": "1"}
        and "distance" not in a
        and "verge" not in a
        and a.get("mode") == "after",
        "Different camera or switches",
    )


def references():
    report = {}
    for rel, (pin, windows) in REFERENCES.items():
        f = Path("data/raw") / rel
        require(sha(f) == pin, "Changed visual reference")
        report[rel] = measure(f, windows)
    a, b = cameras("v9"), cameras("ridge1")
    for j, windows in REGIONS.items():
        match(a[j], b[j])
        report[j] = {
            k: measure(PRIVATE / k / f"after{j}.jpg", windows) for k in CAPTURES
        }
    return report


def metrics(frame, pair):
    delta = np.any(pair[0] != pair[1], axis=1)
    allowed = (frame["slot"] == 38) & (frame["dist"] > 585)
    require(not (delta & ~allowed).any(), "Change outside the vista")
    report = {"eligible": int(allowed.sum()), "changed": int(delta.sum()), "layers": []}
    for lo, hi in [
        (585, 1500),
        (1500, 2400),
        (2400, 3600),
        (3600, 5300),
        (5300, 10000),
        (10000, 45000),
    ]:
        use = allowed & (frame["dist"] >= lo) & (frame["dist"] < hi)
        if use.any():
            report["layers"].append(
                {
                    "from_m": lo,
                    "to_m": hi,
                    "before": stats(pair[0, use]),
                    "after": stats(pair[1, use]),
                }
            )
    return report


def step(frame, tex, fields):
    """Compare identical world points after a 60 km/h, 30 fps eye step.

    Excludes visibility changes and resampling. Detect material popping when
    crossing range gates independently of geometric parallax.
    """
    advance = np.array([16.6666667 / 30, 0, 0])
    out = {}
    for slot in (21, 38):
        ix = frame["slot"] == slot
        if not ix.any():
            continue
        pt = frame["xyz"][ix]
        uv = frame["uv"][ix]
        norm = frame["norm"][ix]
        source = s.camera.sample(tex[slot], uv, "grid-wrap")
        both = []
        for eye in (frame["eye"], frame["eye"] + advance):
            d = np.linalg.norm(pt - eye, axis=1)
            if slot == 21:
                both.append(water.water(s.atmosphere(source, d), pt, eye, d))
            else:
                args = (source, pt, norm, d, uv)
                both.append(s.trial(s.original(*args, fields), *args, eye, fields[0]))
        diff = np.max(abs(both[0] - both[1]), axis=1) * 255
        out[slot] = np.percentile(diff, [50, 99, 100]).round(4).tolist()
    return out


def panel(doc, tex, fields, j, folder):
    width, height = 1056, 594
    pose = s.POSES[j]
    frame = s.camera.raster(doc, pose, width)
    pair = s.paint(frame, tex, fields)
    report = {
        "pose": pose,
        "vista": metrics(frame, pair),
        "step": step(frame, tex, fields),
    }
    ok = frame["slot"] == 21
    layers = [pair[0], pair[1]]
    if ok.any():
        a = water.baseline(doc, frame)
        b = water.water(a, frame["xyz"][ok], frame["eye"], frame["dist"][ok])
        land = water.reflected(doc, frame, pose, width)
        report["water"] = {
            "land": int(land.sum()),
            "sky": int((~land).sum()),
            "before": stats(a * 255),
            "after": stats(b * 255),
        }
        pair[:, ok] = np.rint(a * 255).astype("u1")
        test = pair[1].copy()
        test[ok] = np.rint(b * 255).astype("u1")
        layers.append(test)
    start = {6: 125, 9: 124, 12: 39, 13: 194, 15: 141, 11742: 130}[j]
    for name, px in zip(["base", "ridges", "both"], layers):
        im = px.reshape(height, width, 3)[start : start + 225]
        Image.fromarray(im).save(folder / f"{j}-{name}.png")
    return report


def sweep(doc, tex, fields):
    """All V9 camera presets with the same driver height, lateral offset and FOV."""
    out = {}
    for j, row in cameras("v9").items():
        q = dict(parse_qsl(row["url"].lstrip("?")))
        require(
            (q["height"], q["side"], q["fov"]) == ("1.4", "-1.45", "81"),
            "Driver mismatch",
        )
        pose = tuple(float(q[k]) for k in ("m", "yaw", "pitch"))
        frame = s.camera.raster(doc, pose, 320)
        s1 = metrics(frame, s.paint(frame, tex, fields))
        out[str(j)] = {
            "pose": pose,
            "vista_changed": s1["changed"],
            "lake": int((frame["slot"] == 21).sum()),
        }
    return out


def run(name, with_references=False, with_sweep=False, with_captures=False):
    require(re.fullmatch("[a-z][a-z0-9-]{0,38}", name), "Use a new local review name")
    folder = s.HOME / name
    require(not folder.exists(), "Review exists, use a new name")
    doc = control()
    fields = s.masks(doc)
    tex = s.camera.textures(doc)
    report = {
        "frame": doc["frame"],
        "mesh": doc["mesh"],
        "shaders": {
            key: sha(Path(f"site/sky-{key}.mjs")) for key in ("distance", "water")
        },
        "cameras": {},
    }
    if with_captures:
        report["webgl"] = capture.audit(stats)
    if with_references:
        report["references"] = references()
    folder.mkdir(parents=True)
    for j in s.POSES:
        report["cameras"][j] = panel(doc, tex, fields, j, folder)
        print(j, report["cameras"][j].get("water", ""), flush=True)
    if with_sweep:
        report["sweep"] = sweep(doc, tex, fields)
    (folder / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    target = "terrain.html" if with_captures else "index.html"
    (folder / target).write_text(card(False, with_captures), encoding="utf-8")
    if with_captures:
        (folder / "index.html").write_text(card(True, True), encoding="utf-8")
    return folder


CARD = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Skyline · Across the lake</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#111b22;color:#e3e9e6;max-width:1120px;padding:5vh 20px;font:16px/1.52 system-ui}
small,footer{color:#aab9c1;font-size:13px}h1{font:500 clamp(29px,4vw,48px)/1.15 Georgia,serif;margin:7px 0 22px}
header,nav,.controls{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
nav{justify-content:flex-start}button,select{background:#20323b;color:inherit;border:1px solid #43545e;border-radius:6px;font:inherit;padding:.48em .75em}
button{cursor:pointer}button[aria-pressed=true]{background:#c9ddc8;color:#172924}button:disabled{opacity:.35;cursor:default}
figure{position:relative;margin:22px 0 10px;--at:50%;background:#23332f;touch-action:pan-y;cursor:ew-resize;user-select:none}
img{display:block;width:100%}#left{position:absolute;inset:0;clip-path:inset(0 calc(100% - var(--at)) 0 0)}
figure:after{content:"";position:absolute;top:0;bottom:0;left:var(--at);width:2px;background:white;box-shadow:0 0 4px #19312b}
input{flex:1;accent-color:#c9ddc8;min-width:100px;cursor:ew-resize}
a{color:#dae6d7}footer{border-top:1px solid #43545e;padding-top:1em;margin-top:2em}
</style>
<header><div><small>PROJECT TOUGE &nbsp; / &nbsp; SKYLINE &nbsp; / &nbsp; {{title}}</small>
<h1>Across the lake and up to Fuji</h1></div>
<select id="pose" aria-label="Camera"><option value="15">13.540 km · Final ridge</option>
<option value="13">11.940 km · Lake opening</option><option value="12">11.250 km · Minami</option>
<option value="6">3.430 km · Fuji opening</option><option value="9">6.840 km · Mikuni</option>
{{last}}</select></header>
<nav aria-label="Comparison"><button data-pair="base ridges">Ridges</button>
<button data-pair="{{lakePair}}">Water</button><button data-pair="base both">Combined</button></nav>
<figure><img id="right" alt="After"><img id="left" alt="Before"></figure>
<div class="controls"><span id="from"></span><input type="range" value="50" aria-label="Show more of the earlier surface">
<span id="to"></span></div>
<p id="note" aria-live="polite"></p>
<small>{{description}} The lake uses an estimate of the surrounding light.
{{more}} ·
<a href="report.json">Measurement record</a></small>
<footer>Local study only. Contains modified Copernicus Sentinel data 2023.
SRTM data courtesy of USGS via Mapzen. 出典：静岡県 VIRTUAL SHIZUOKA, processed by Touge, Shizuoka Prefecture via AIGID, CC BY 4.0.
© OpenStreetMap contributors, ODbL. <a href="../../../../../DATA_SOURCES.md">Data credits</a></footer>
<script>
const el=id=>document.getElementById(id),pose=el("pose"),range=document.querySelector("input");
const opts=[...document.querySelectorAll("button")], names={base:"V9",water:"Water",ridges:"Ridges",both:"Ridges + water"};
const live={{live}},source=k=>live?"../../lake1/"+({base:0,water:1,ridges:2,both:3})[k]+"-"+pose.value+".png":pose.value+"-"+k+".png";
let mode=2;
function render(){
 const lake=["12","13","15"].includes(pose.value);
 if(!lake)mode=0;
 opts.forEach((btn,i)=>{btn.disabled=i>0&&!lake;btn.setAttribute("aria-pressed",i===mode?"true":"false")});
 const [a,b]=opts[mode].dataset.pair.split(" ");
 el("left").src=source(a);el("right").src=source(b);
 el("from").textContent=names[a];el("to").textContent=names[b];
 el("note").textContent=pose.value==="11742"?"The near bank stays unchanged. Watch the sliver of distant terrain at the upper left.":
 pose.value==="10"?"Watch the thin band of hills beyond the bend. The near bank stays unchanged.":
 !lake?"Compare the summit against its sky, then follow the shadow down into the valley.":
 mode===1?"The water keeps its deep blue. Look for the change from reflected hillside to brighter sky.":"Follow the different slopes from the shoreline to the skyline.";
}
opts.forEach((btn,i)=>btn.onclick=()=>{mode=i;render()});
pose.onchange=render;range.oninput=()=>document.querySelector("figure").style.setProperty("--at",range.value+"%");
const fig=document.querySelector("figure");
function slide(e){
 const rect=fig.getBoundingClientRect();
 range.value=100*(e.clientX-rect.left)/rect.width;range.oninput();
}
fig.onpointerdown=e=>{fig.setPointerCapture(e.pointerId);slide(e)};
fig.onpointermove=e=>{if(fig.hasPointerCapture(e.pointerId))slide(e)};
fig.ondragstart=()=>false;
render();
</script></html>"""


def card(live, link):
    options = {
        "title": "WEBGL CAPTURES" if live else "CPU STUDY",
        "last": '<option value="10">8.340 km · S bends</option>'
        if live
        else '<option value="11742">11.742 km · Near control</option>',
        "lakePair": "base water" if live else "ridges both",
        "live": json.dumps(live),
        "description": "Matched local viewer captures at 81° horizontal."
        if live
        else "Terrain projection at 81° horizontal. The dark foreground hides other surfaces. Individual plants are omitted.",
        "more": (
            '<a href="terrain.html">Isolate terrain</a>'
            if live
            else '<a href="index.html">View complete scene</a>'
        )
        if link
        else "Local only",
    }
    return re.sub(r"{{(\w+)}}", lambda m: options[m[1]], CARD)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--references", action="store_true")
    p.add_argument("--sweep", action="store_true")
    p.add_argument("--captures", action="store_true")
    args = p.parse_args()
    print(run(args.name, args.references, args.sweep, args.captures))
