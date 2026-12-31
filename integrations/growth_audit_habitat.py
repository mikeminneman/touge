"""Supplementary preview audit for the optional habitat study only.

The signed default ticket never reads this trial or replaces a protected ray.
Check a true centreline ray and classify previously possible blockers, retaining
ambiguous cases. Opaque CPU texels are analytical, not game screenshots.
"""

import argparse
import csv
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from integrations import growth_audit_plants as plants
from integrations import growth_audit_probe as probe
from integrations import growth_audit_sight as sight
from integrations import growth_audit_source as src
from integrations import growth_audit_stock as stock
from integrations import growth_audit_summit as peak
from touge.acr import _require
from touge.project import sha

SCENE_SHA = "fb47c481f655090f3c351bc16a3014619d512cac2086d4516f97a84b073c8928"

SCENE = r"""
static partial class Probe {
    static Pt Sub(Pt a,Pt b)=>new(a.X-b.X,a.Y-b.Y,a.Z-b.Z);
    static Pt Three(Pt a,Pt b)=>new(a.Y*b.Z-a.Z*b.Y,a.Z*b.X-a.X*b.Z,a.X*b.Y-a.Y*b.X);
    static double Dot(Pt a,Pt b)=>a.X*b.X+a.Y*b.Y+a.Z*b.Z;
    static bool Cast(in Slope t,Pt a,Pt d,double max){
        var e=Sub(t.B,t.A);var f=Sub(t.C,t.A);var h=Three(d,f);
        double det=Dot(e,h);
        if(Math.Abs(det)<1e-11)return false;
        var s=Sub(a,t.A);double u=Dot(s,h)/det;
        if(u<0||u>1)return false;
        var q=Three(s,e);double v=Dot(d,q)/det;
        if(v<0||u+v>1)return false;
        var depth=Dot(f,q)/det;
        return depth>.25&&depth<=max;
    }
    static int Intercepts(Land tree,Pt eye,Pt d,double min,double max){
        if(!Clip(ref min,ref max,eye.X,d.X,tree.x0,tree.x1)||
           !Clip(ref min,ref max,eye.Y,d.Y,tree.y0,tree.y1)||
           eye.Z+min*d.Z>tree.high+1e-7)return 0;
        if(tree.left!=null){
            int a=Intercepts(tree.left,eye,d,min,max);
            return a!=0?a:Intercepts(tree.right,eye,d,min,max);
        }
        for(int k=tree.a;k<tree.b;k++){
            ref readonly var face=ref slopes[landOrder[k]];
            if(Cast(in face,eye,d,max+1e-6))return face.Id;
        }
        return 0;
    }
    static double On(Pt p,P v)=>p.X*v.X+p.Y*v.Y+p.Z*v.Z;
    static bool Possible(Pt eye,Pt d,in StockBox b){
        double lo=.25,hi=5000;
        Pt c=new(eye.X-b.Centre.X,eye.Y-b.Centre.Y,eye.Z-b.Centre.Z);
        if(!Clip(ref lo,ref hi,c.X,d.X,-b.HalfWidth.X,b.HalfWidth.X)||
           !Clip(ref lo,ref hi,c.Y,d.Y,-b.HalfWidth.Y,b.HalfWidth.Y))return false;
        return Clip(ref lo,ref hi,On(c,b.Axis0),On(d,b.Axis0),-1,1)&&
               Clip(ref lo,ref hi,On(c,b.Axis1),On(d,b.Axis1),-1,1)&&
               Clip(ref lo,ref hi,On(c,b.Axis2),On(d,b.Axis2),-1,1);
    }
    static Pt Pt3(P p)=>new(p.X,p.Y,p.Z);
    static void PrepareScreen(int region){
        List<Slope[]> source=new();
        if(region==0){
            foreach(var m in Meshes()){
                if(m.Slot is 1 or 5 or 12 or 13 or 14)continue;
                var t=new Slope[m.F.Length];
                for(int i=0;i<t.Length;i++){
                    var f=m.F[i];
                    t[i]=new(Pt3(m.V[f.A]),Pt3(m.V[f.B]),Pt3(m.V[f.C]),m.Slot,i);
                }
                source.Add(t);
            }
        }else{
            var path=region==1?"ground":"vista";
            using var r=new BinaryReader(File.OpenRead(Work+"/"+path+".bin"));
            int n=r.ReadInt32();
            for(int i=0;i<n;i++){
                int id=r.ReadInt32(),vertices=r.ReadInt32(),count=r.ReadInt32();
                var p=Read<Pt>(r.BaseStream,vertices);var f=Read<Face>(r.BaseStream,count);
                var t=new Slope[count];
                for(int j=0;j<t.Length;j++)t[j]=new(p[f[j].A],p[f[j].B],p[f[j].C],id,j);
                source.Add(t);
            }
        }
        slopes=new Slope[source.Sum(a=>a.Length)];int pos=0;
        foreach(var chunk in source){chunk.CopyTo(slopes,pos);pos+=chunk.Length;}
        landOrder=Enumerable.Range(0,slopes.Length).ToArray();
    }
    static partial void Scene(){
        var rays=Read<Line>(Input+"/sight.bin");
        var boxes=Read<StockBox>(Input+"/stock.bin");
        int[] screen=new int[69960*4];
        for(int k=0;k<3;k++){
            PrepareScreen(k);var tree=Partition(0,slopes.Length);
            for(int i=0;i<69960;i++){
                Line r=rays[i];double x=r.A-r.X,y=r.B-r.Y;
                double distance=Math.Sqrt(x*x+y*y);
                Pt eye=new(r.X,r.Y,r.Z),d=new(x/distance,y/distance,(r.C-r.Z)/distance);
                screen[4*i+k]=Intercepts(tree,eye,d,.25,5000);
                if(k==0)for(int j=0;j<boxes.Length;j++){
                    if(!Possible(eye,d,in boxes[j]))continue;
                    screen[4*i+3]=j+1;break;
                }
            }
            slopes=null;landOrder=null;tree=null;GC.Collect();
        }
        Write(Work+"/scene.bin",screen);
        ClassifyAll("road",5000);
    }
}
"""


def prepare():
    _require(sha(src.SOURCE / "sight.bin") == peak.SIGHT_PIN, "Changed sightline set")
    peak.inputs((("road", (2, 6, 9, 10, 11)),))
    probe.compile_probe(sight.SIGHT + stock.STOCK + peak.SUMMIT + SCENE, "summit-probe")
    probe.run(peak.ROOT, "scene")
    _require(sha(peak.ROOT / "scene.bin") == SCENE_SHA, "Unexpected scene replay")
    peak.crossing("road")
    a = np.fromfile(peak.ROOT / "scene.bin", "<i4").reshape(-1, 4)
    print(
        "possible blockers",
        np.count_nonzero(a, axis=0),
        "unscreened",
        np.sum(~a.any(1)),
        flush=True,
    )


def alpha_hits(lod, texture, origins, directions):
    """Two-sided exact ray/triangle intersections, retaining marginal alpha hits.

    Inputs are local XYZ metres. Code 1 means the single nearest texel passed.
    Code 2 also survived a 3×3 native texel inset and 0.1% barycentric inset.
    """
    uv = np.asarray(lod["uv"])
    xyz = np.asarray(lod["pos"], float) * 0.01
    faces = np.asarray(lod["indices"]).reshape(-1, 3)
    a, b, c = xyz[faces].transpose(1, 0, 2)
    e = b - a
    f = c - a
    normal = np.cross(e, f)
    inverse = np.linalg.inv(np.stack([e, f, normal], axis=1))
    plane = np.sum(a * normal, axis=1)
    result = np.zeros(len(origins), np.uint8)
    for start in range(0, len(origins), 1024):
        origin = origins[start : start + 1024]
        direction = directions[start : start + 1024]
        dot = direction @ normal.T
        with np.errstate(divide="ignore", invalid="ignore"):
            depth = (plane - origin @ normal.T) / dot
        i, k = np.nonzero((abs(dot) > 1e-13) & (depth > 0.25) & (depth < 5000))
        point = origin[i] + direction[i] * depth[i, k, None] - a[k]
        st = np.einsum("nj,nji->ni", point, inverse[k, :, :2])
        weight = np.column_stack((1 - st.sum(1), st))
        hit = weight.min(1) >= -1e-8
        xy = np.einsum("ni,nij->nj", weight[hit], uv[faces[k[hit]]])
        u, v = (xy * [texture.shape[1], texture.shape[0]]).astype(int).T
        good = (
            (u >= 1)
            & (u < texture.shape[1] - 1)
            & (v >= 1)
            & (v < texture.shape[0] - 1)
        )
        x, y = u[good], v[good]
        passed = texture[y, x] > 25
        strict = weight[hit][good].min(1) > 0.001
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                strict &= texture[y + dy, x + dx] > 25
        np.maximum.at(result, start + i[hit][good], passed.astype("u1") + strict)
    return result


def cast(folder, frames, keys, i, j, rays):
    """Sample every relevant authored LOD, independently of selected screen."""
    inverse = np.linalg.inv(frames[:, 3:].reshape(-1, 3, 3))
    shifts = rays[j, 0] - frames[i, :3]
    front = rays[j, 1] - rays[j, 0]
    front /= np.linalg.norm(front, axis=1, keepdims=True)
    origin = np.einsum("ni,nij->nj", shifts, inverse[i])
    direction = np.einsum("ni,nij->nj", front, inverse[i])
    scale = np.linalg.norm(frames[:, 3:].reshape(-1, 3, 3), axis=2).max(1)
    hits = np.zeros((len(i), 3), np.uint8)
    estimate = np.zeros(len(i), np.uint8)
    for group, path, stem in (
        (plants.HEDGE, plants.KIT, "hedge"),
        (plants.MAT, plants.MAT_KIT, "mat"),
    ):
        if not any(key in keys for key in group):
            continue
        with Image.open(path / "color.dds") as tex:
            alpha = np.array(tex)[:, :, 3]
        _require(
            np.array_equal(
                alpha.ravel(), np.fromfile(folder / f"{stem}-alpha.bin", "u1")
            ),
            "Changed alpha",
        )
        radii = np.fromfile(folder / f"{stem}-radii.bin", "<f4")
        hashes = src.checked(
            path / "hashes.json", plants.MAT_HASH if stem == "mat" else plants.KIT_HASH
        )
        for code, key in enumerate(group):
            pick = keys[i] == key
            if not pick.any():
                continue
            length = np.linalg.norm(shifts[pick], axis=1)
            ratio = (
                radii[code]
                * scale[i[pick]]
                * (149.87035 / 72)
                / np.maximum(length, 0.25)
            )
            estimate[pick] = np.where(ratio > 0.105, 0, np.where(ratio > 0.043, 1, 2))
            for level in range(3):
                name = f"{key.split('_')[-1].title()}/grass-{level}.json"
                lod = src.checked(path / name, hashes[name])
                hits[pick, level] = alpha_hits(
                    lod, alpha, origin[pick], direction[pick]
                )
    return hits, estimate


def direct(folder, rows):
    """Count exposures by ID. The durable classification never removes a hit."""
    keys = np.array([r[1] for r in rows])
    _require(
        np.isin(keys, plants.HEDGE + plants.MAT).all(), "Unregistered habitat model"
    )
    frames = src.transforms([r[2:12] for r in rows])
    bounds = np.fromfile(folder / "bounds.bin", "<f8").reshape(-1, 5)
    _require(
        len(bounds) == len(rows) and np.array_equal(frames[:, :2], bounds[:, :2]),
        "Changed habitat rows",
    )
    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)[:69960]
    _require(
        sha(src.SOURCE / "sight.bin") == peak.SIGHT_PIN, "Changed view registration"
    )
    _require(sha(peak.ROOT / "scene.bin") == SCENE_SHA, "Unregistered static scene")
    i, j, near, exact = peak.contacts(
        rays, bounds[:, :2], bounds[:, 2], bounds[:, 3], bounds[:, 4]
    )
    ground = peak.crossing("ground")
    vista = peak.crossing("vista")
    road = peak.crossing("road")
    scene = np.fromfile(peak.ROOT / "scene.bin", "<i4").reshape(-1, 4)
    _require(
        len(ground) == len(vista) == len(road) == len(scene) == len(rays)
        and np.all(scene[ground["first"] > 0, 1])
        and np.all(scene[vista["first"] > 0, 2]),
        "Unmatched terrain crossings",
    )
    raw = np.fromfile(folder / "interceptions.bin", "<i4")[:69960]
    _require(
        np.array_equal(raw, np.bincount(j[exact], minlength=len(raw))),
        "Chord arithmetic disagrees",
    )
    hits, lod = cast(folder, frames, keys, i, j, rays)
    any_hit = np.any(hits > 0, axis=1)
    core = np.all(hits == 2, axis=1)
    expected = hits[np.arange(len(lod)), lod] > 0
    strong = ground["start"][j] > 0
    strong_vista = vista["start"][j] > 0
    clear = ~scene[j].any(1)
    terrain = scene[j, 1:3].any(1)
    front = (ground["first"][j] > 0) | (vista["first"][j] > 0)
    earlier = strong & (ground["start"][j] + 5 <= near)
    pavement = road["first"][j] > 0
    masks = {
        "conservative": np.ones(len(i), bool),
        "conservative_no_terrain": ~terrain,
        "conservative_no_front": ~front,
        "conservative_no_road_or_ground": ~(front | pavement),
        "conservative_not_robust": ~(strong | strong_vista),
        "chord": exact,
        "chord_near_robust": exact & strong,
        "chord_vista_robust": exact & strong_vista,
        "chord_before_root": exact & earlier,
        "chord_possible_prior": exact & ~clear,
        "chord_unscreened": exact & clear,
        "any_alpha": any_hit,
        "alpha_no_road_or_ground": any_hit & ~(front | pavement),
        "predicted_alpha": expected,
        "all_lod_core": core,
        "alpha_robust": any_hit & strong,
        "alpha_no_front": any_hit & ~front,
        "alpha_no_terrain": any_hit & ~terrain,
        "alpha_unscreened": any_hit & clear,
        "predicted_unscreened": expected & clear,
        "core_unscreened": core & clear,
    }
    _require(np.all(~any_hit | exact), "Direct leaf outside verified cylinder")
    totals = {name: np.bincount(i[m], minlength=len(rows)) for name, m in masks.items()}
    with (folder / "habitat-ids.csv").open("w", encoding="utf8", newline="") as fd:
        output = csv.writer(fd)
        output.writerow(("id", "template", "east", "north", *totals))
        for k, row in enumerate(rows):
            output.writerow(
                (row[0], row[1], row[2], -row[4], *(v[k] for v in totals.values()))
            )
    with (folder / "habitat-hits.csv").open("w", encoding="utf8", newline="") as fd:
        output = csv.writer(fd)
        output.writerow(
            (
                "index",
                "ray",
                "exact_chord",
                "robust_near",
                "robust_vista",
                "robust_before_root",
                "static",
                "terrain",
                "vista",
                "possible_legacy_box",
                "lod0",
                "lod1",
                "lod2",
                "predicted_lod",
            )
        )
        for k in range(len(i)):
            output.writerow(
                (
                    i[k],
                    j[k],
                    int(exact[k]),
                    int(strong[k]),
                    int(strong_vista[k]),
                    int(earlier[k]),
                    *scene[j[k]],
                    *hits[k],
                    lod[k],
                )
            )
    return {
        name: {
            "pairs": int(mask.sum()),
            "rays": len(np.unique(j[mask])),
            "roots": int((totals[name] > 0).sum()),
        }
        for name, mask in masks.items()
    }


def compare_parent(folder, rows):
    """Check against an unchanged fully screened main ticket, in small batches."""
    doc = json.loads((src.ROOT / f"{folder.name}.json").read_bytes())
    prior = doc["audit"]
    _require(
        doc["control"] == src.MESH
        and prior["civil"]["failed_either"] == 0
        and not any(section["overlaps"] for section in prior["sight"].values()),
        "Unscreened comparison control",
    )
    current = {row[0] for row in rows}
    with (folder / "index.csv").open(encoding="utf-8") as stream:
        _require(
            not any(row["id"] in current for row in csv.DictReader(stream)),
            "Repeated base plant ID",
        )
    planted = np.memmap(folder / "declared.bin", "<f8", mode="r").reshape(-1, 5)
    _require(len(planted) == prior["plants"]["roots"], "Changed original root count")
    near = cKDTree(planted[:, :2]).query(np.array([[r[2], -r[4]] for r in rows]))[0]
    return {
        "ticket": prior["ticket"],
        "roots": len(planted),
        "minimum_centre_distance_m": float(near.min()),
    }


def inspect(file, pin, folder, *, base=None):
    from integrations import growth_audit_civil as civil

    _require(sha(file) == pin, "Wrong habitat trial")
    folder.mkdir(exist_ok=False)
    data = plants.additions(folder, [file])
    probe.run(folder, "sight")
    result = {
        "plants": data,
        "sight": sight.inspect(folder),
        "civil": civil.replay(folder, data["files"]),
    }
    with file.open("rb") as stream:
        rows = [json.loads(line) for line in stream]
    if base:
        result["baseline"] = compare_parent(base, rows)
    result["summit"] = direct(folder, rows)
    result["status"] = "Review only. Conflicts remain flagged. No default changes."
    _require(sha(file) == pin, "Changed habitat during inspection")
    (folder / "review.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def registered_cards(folder, rows):
    """A same-length replacement must not enter a paired driver comparison."""
    keys = src.TEMPLATES + plants.HEDGE + plants.MAT
    _require(
        all(r[1] in plants.HEDGE + plants.MAT for r in rows),
        "Mixed stock supplement",
    )
    kinds = [keys.index(r[1]) for r in rows]
    frames = src.transforms([r[2:12] for r in rows])
    expected = np.column_stack((kinds, frames)).astype("<f4")
    _require(
        expected.tobytes() == (folder / "cards.bin").read_bytes(),
        "Changed supplemental placement",
    )


def paired(folder, base, trial):
    """Drive the review-only composite. Preserve raw contacts in both records."""
    from integrations import growth_audit as audit
    from integrations import growth_audit_evidence as ev

    summary = json.loads((src.ROOT / (base.name + ".json")).read_bytes())
    checks = json.loads((trial / "review.json").read_bytes())
    (item,) = checks["plants"]["files"]
    source = Path(item["source"])
    _require(sha(source) == item["sha256"], "Changed supplemental input")
    with source.open("rb") as stream:
        rows = [json.loads(line) for line in stream]
    baseline = compare_parent(base, rows)
    _require(
        not checks["civil"]["failed_either"]
        and not any(v["overlaps"] for k, v in checks["sight"].items() if k != "fuji"),
        "Unresolved civil or water contact",
    )
    _require(
        sha(base / "coverage.bin") == summary["coverage"]
        and sha(base / "view.bin") == summary["view"],
        "Changed comparison base",
    )
    registered_cards(trial, rows)
    if "baseline" in checks:
        _require(checks["baseline"] == baseline, "Wrong paired base")
    for kind in ("hedge", "mat"):
        for end in (".bin", "-alpha.bin", "-radii.bin"):
            asset = kind + end
            if (trial / asset).exists():
                _require(
                    sha(trial / asset) == sha(base / asset), "Different planted kit"
                )
    folder.mkdir(exist_ok=False)
    for part in (
        "hedge",
        "hedge-alpha",
        "hedge-radii",
        "mat",
        "mat-alpha",
        "mat-radii",
        "stock",
        "trees",
        "low",
        "brush",
    ):
        file = base / f"{part}.bin"
        if file.exists():
            shutil.copyfile(file, folder / file.name)
    with (folder / "cards.bin").open("wb") as out:
        for path in (base, trial):
            with (path / "cards.bin").open("rb") as stream:
                shutil.copyfileobj(stream, out)
    print("Paired", baseline, flush=True)
    result = audit.plot(
        folder,
        reference=baseline,
        review=checks,
        status="Optional, summit guard holds remain",
    )
    before = ev.mapped(base / "coverage.bin", ev.COVER)
    after = ev.mapped(folder / "coverage.bin", ev.COVER)
    old = ev.mapped(base / "view.bin", ev.VIEW)
    new = ev.mapped(folder / "view.bin", ev.VIEW)
    _require(
        np.array_equal(new["seen"], old["seen"])
        and ((old["plant"] & ~new["plant"]) == 0).all()
        and ((before["flags"] & ~after["flags"]) == 0).all(),
        "Lost a base footprint",
    )
    return result


def main():
    from integrations.growth_audit import name

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("scene")
    check = commands.add_parser("inspect")
    check.add_argument("label")
    check.add_argument("file", type=Path)
    check.add_argument("sha256")
    check.add_argument("--base", required=True)
    pair = commands.add_parser("paired")
    pair.add_argument("label")
    pair.add_argument("--base", required=True)
    pair.add_argument("--study", required=True)
    args = parser.parse_args()
    if args.mode == "scene":
        prepare()
        return
    if args.mode == "paired":
        print(paired(name(args.label), name(args.base), name(args.study))["drive"])
        return
    result = inspect(args.file, args.sha256, name(args.label), base=name(args.base))
    print(result["sight"], result["summit"])


if __name__ == "__main__":
    main()
