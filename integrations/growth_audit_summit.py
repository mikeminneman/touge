"""Supplemental analysis of terrain that may already screen the Fuji ray.

Keep the complete protected set intact. No classification in this module can
remove a protected ray or change any placement. Use the same eye, summit,
linear curvature convention and signed local ENU metres as the full audit.
"""

import csv
import json
import mmap
import struct

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_probe as probe
from integrations import growth_audit_sight as sight
from integrations import growth_audit_source as src
from touge.acr import _require
from touge.project import sha

ROOT = src.ROOT / "summit"
SLOTS = (1, 5, 12, 13, 14)
PINS = {
    "sites": "f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244",
    "field": "106677a2d655287c8552bd1b2b752eb0a257571811e4814bab0b0c2744b58a5c",
    "fitted": "7ecce26c006520a6e70d136458613dd09c94f4f38aee093d1e4a36eefd8e6de3",
}
SIGHT_PIN = "b420201b1f26008ec990d296f03a3d6c2f17cad0063a2c6404f36938b43a4c05"
CROSSING = {
    "ground": "0e83bae57142a6b4ff0f9ed11f7f6ba4424b44ee8685da711320acf0f87e9bf9",
    "vista": "e7284c71eb8cd133c5a2dd4916a165bffbcce5b2c3e5e9aa0a1e4dda666209b5",
    "road": "7be5942e38be5b7e92f4eb8a07c0b506038b19d3863b116fe87d1947cf8b55c9",
}
DT = np.dtype(
    [
        *[
            (k, "<f8")
            for k in ("first", "z", "highest", "peak", "start", "width", "crosses")
        ],
        ("slot", "<i4"),
        ("face", "<i4"),
    ]
)


def crossing(part):
    """Use only the registered foreground crossing at each ordered camera."""
    path = ROOT / f"{part}-cross.bin"
    _require(sha(path) == CROSSING[part], f"Changed {part} crossing")
    return np.fromfile(path, DT)


def inputs(parts=(("ground", SLOTS), ("vista", (38,)))):
    ROOT.mkdir(exist_ok=True, parents=True)
    source = src.REVIEW / "detailed/visuals.bin"
    _require(sha(source) == src.MESH, "Changed detailed ground")
    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)[:69960]
    with np.load("data/processed/skyline/mesh.npz") as mesh:
        station = mesh["centerline"]
    expected = station + [0, 0, 1.32] + [0, 0, src.art_control.ORIGIN[2]]
    _require(
        len(expected) == 69960 and np.array_equal(expected, rays[:, 0]),
        "Unmatched eye position",
    )
    # Use the double precision inverse transform of native centimetre floats.
    with (
        source.open("rb") as fd,
        mmap.mmap(fd.fileno(), 0, access=mmap.ACCESS_READ) as data,
    ):
        for basename, slots in parts:
            with (ROOT / f"{basename}.bin").open("wb") as out:
                out.write(struct.pack("<i", len(slots)))
                for i in slots:
                    with memoryview(data)[
                        src.OFFSETS[i] : src.OFFSETS[i + 1]
                    ] as section:
                        xyz, f = src.event_ground._section(section)
                    out.write(struct.pack("<iii", i, len(xyz), len(f)))
                    xyz.astype("<f8").tofile(out)
                    f.astype("<i4").tofile(out)


SUMMIT = r"""
record struct Pt(double X,double Y,double Z);
record struct Slope(Pt A,Pt B,Pt C,int Id,int FaceId);
record struct Sweep(double X,double Y,double Z,double U,double V,double Grade);
record struct Interval(double A,double B);
record struct Crossings(double First,double FirstZ,double Highest,double PeakDist,
    double FirstRun,double MaxWidth,double NumCross,int Id,int FaceId);
static partial class Probe {
    const double Headroom=2.0,Run=5,NearSoil=6;
    class Land {
        public double x0=1e9,y0=1e9,x1=-1e9,y1=-1e9,high=-1e9;
        public int a,b;
        public Land left,right;
    }
    static Slope[] slopes;
    static int[] landOrder;
    static double first,firstZ,highest,peak;
    static int face,slot;
    static List<Interval> spans=new();
    static double Mid(Slope s,bool x)=>x?(s.A.X+s.B.X+s.C.X)/3:(s.A.Y+s.B.Y+s.C.Y)/3;
    static Land Partition(int a,int b,int depth=0){
        Land n=new(){a=a,b=b};
        void Add(Pt p){
            n.x0=Math.Min(n.x0,p.X);n.y0=Math.Min(n.y0,p.Y);
            n.x1=Math.Max(n.x1,p.X);n.y1=Math.Max(n.y1,p.Y);n.high=Math.Max(n.high,p.Z);
        }
        for(int i=a;i<b;i++){
            ref readonly var s=ref slopes[landOrder[i]];
            Add(s.A);Add(s.B);Add(s.C);
        }
        if(b-a>8){
            bool x=n.x1-n.x0>n.y1-n.y0;
            double half=x?(n.x1+n.x0)*.5:(n.y1+n.y0)*.5;
            int mid=a;
            for(int k=a;k<b;k++){
                if(Mid(slopes[landOrder[k]],x)>=half)continue;
                int tmp=landOrder[k];landOrder[k]=landOrder[mid];landOrder[mid++]=tmp;
            }
            if(mid==a||mid==b||depth>48)mid=(a+b)/2;
            n.left=Partition(a,mid,depth+1);n.right=Partition(mid,b,depth+1);
        }
        return n;
    }
    static void Intersect(Sweep p,in Slope t,double lo,double hi) {
        Pt a=t.A,b=t.B,c=t.C;
        double x=b.X-a.X,y=b.Y-a.Y,u=c.X-a.X,v=c.Y-a.Y;
        double area=x*v-y*u;
        if(area<=1e-10)return;
        double i=((p.X-a.X)*v-(p.Y-a.Y)*u)/area;
        double j=(x*(p.Y-a.Y)-y*(p.X-a.X))/area;
        double di=(p.U*v-p.V*u)/area,dj=(x*p.V-y*p.U)/area;
        if(!Clip(ref lo,ref hi,i,di,0,1)||!Clip(ref lo,ref hi,j,dj,0,1)||
           !Clip(ref lo,ref hi,i+j,di+dj,0,1))return;
        double origin=a.Z-p.Z+i*(b.Z-a.Z)+j*(c.Z-a.Z);
        double gradient=di*(b.Z-a.Z)+dj*(c.Z-a.Z)-p.Grade;
        double z0=origin+gradient*lo,z1=origin+gradient*hi;
        if(Math.Max(z0,z1)>highest){
            highest=Math.Max(z0,z1);peak=z0>z1?lo:hi;
        }
        if(gradient>1e-9&&z0<=0&&z1>=0){
            double d=-origin/gradient;
            if(d<first){first=d;firstZ=p.Z+d*p.Grade;slot=t.Id;face=t.FaceId;}
        }
        lo=Math.Max(lo,NearSoil);
        if(lo<hi&&Clip(ref lo,ref hi,origin,gradient,Headroom,1e6))
            spans.Add(new(lo,hi));
    }
    static void Visit(Sweep p,Land node,double lo,double hi){
        if(!Clip(ref lo,ref hi,p.X,p.U,node.x0,node.x1)||
           !Clip(ref lo,ref hi,p.Y,p.V,node.y0,node.y1))return;
        if(p.Z+p.Grade*lo>node.high+1e-8)return;
        if(node.left!=null){
            Visit(p,node.left,lo,hi);Visit(p,node.right,lo,hi);return;
        }
        for(int k=node.a;k<node.b;k++)Intersect(p,in slopes[landOrder[k]],lo,hi);
    }
    static List<Interval> Union(){
        spans.Sort((a,b)=>a.A.CompareTo(b.A));
        List<Interval> merged=new();
        foreach(var item in spans){
            double a=Math.Max(item.A,first);
            if(a>=item.B)continue;
            if(merged.Count==0||a>merged[^1].B+1e-6)merged.Add(new(a,item.B));
            else if(item.B>merged[^1].B)merged[^1]=new(merged[^1].A,item.B);
        }
        return merged;
    }
    static List<Interval> Common(List<Interval> a,List<Interval> b){
        var result=new List<Interval>();int i=0,j=0;
        while(i<a.Count&&j<b.Count){
            double low=Math.Max(a[i].A,b[j].A),high=Math.Min(a[i].B,b[j].B);
            if(high>low)result.Add(new(low,high));
            if(a[i].B<b[j].B)i++;else j++;
        }
        return result;
    }
    static Crossings Classify(Line r,Land tree,double limit){
        double u=r.A-r.X,v=r.B-r.Y;
        double length=Math.Sqrt(u*u+v*v),pitch=(r.C-r.Z)/length;
        if(pitch<=0)throw new InvalidDataException("bad Fuji endpoint");
        u/=length;v/=length;
        var common=new List<Interval>();
        Crossings central=default;
        int count=0;
        for(int i=0;i<5;i++){
            int lateral=i==0?0:(i%2==1?(i+1)/2:-i/2);
            var p=new Sweep(r.X-lateral*v,r.Y+lateral*u,r.Z,u,v,pitch);
            first=1e9;firstZ=-1;highest=-1e9;peak=-1;face=slot=-1;
            spans.Clear();
            Visit(p,tree,.25,Math.Min(length,limit));
            if(i==0){
                central=new(first<1e9?first:-1,firstZ,highest,peak,-1,0,0,slot,face);
                if(first>=1e9)return central;
            }
            if(first<1e9)count++;
            var list=Union();
            common=i==0?list:Common(common,list);
            if(i==0&&common.Count==0)break;
        }
        double start=-1,width=0;
        foreach(var span in common){
            width=Math.Max(width,span.B-span.A);
            if(span.B-span.A>=Run&&start<0)start=span.A;
        }
        return central with{FirstRun=start,MaxWidth=width,NumCross=count};
    }
    static void ClassifyAll(string name,double limit){
        var rays=Read<Line>(Input+"/sight.bin");
        using var r=new BinaryReader(File.OpenRead(Work+"/"+name+".bin"));
        int n=r.ReadInt32();
        var data=new List<Slope[]>();
        for(int k=0;k<n;k++){
            int id=r.ReadInt32(),v=r.ReadInt32(),f=r.ReadInt32();
            var xyz=Read<Pt>(r.BaseStream,v);var faces=Read<Face>(r.BaseStream,f);
            Slope[] part=new Slope[f];
            for(int j=0;j<f;j++){
                var t=faces[j];part[j]=new(xyz[t.A],xyz[t.B],xyz[t.C],id,j);
            }
            data.Add(part);
        }
        slopes=new Slope[data.Sum(a=>a.Length)];int pos=0;
        foreach(var chunk in data){chunk.CopyTo(slopes,pos);pos+=chunk.Length;}
        data.Clear();
        landOrder=Enumerable.Range(0,slopes.Length).ToArray();
        Land tree=Partition(0,slopes.Length);
        var result=new Crossings[69960];
        for(int i=0;i<result.Length;i++)result[i]=Classify(rays[i],tree,limit);
        Write(Work+"/"+name+"-cross.bin",result);
        Console.WriteLine(name+" centre "+result.Count(x=>x.First>0)+" durable "+result.Count(x=>x.FirstRun>0));
    }
    static partial void Summit(){
        ClassifyAll("ground",5000);
        ClassifyAll("vista",5000);
    }
}
"""


def run():
    inputs()
    probe.compile_probe(sight.SIGHT + SUMMIT, "summit-probe")
    probe.run(ROOT, "summit")
    summarize()


def contacts(rays, xy, lower, upper, radius):
    """Enumerate every ray implicated by the conservative legacy guard.

    The possible height range spans the full diameter. A second flag tests
    the exact chord. Keep the larger set for the durable-blocker analysis.
    """
    vectors = rays[:, 1] - rays[:, 0]
    length = np.linalg.norm(vectors[:, :2], axis=1)
    u = vectors / length[:, None]
    delta = xy - rays[0, 1, :2]
    distance = np.linalg.norm(delta, axis=1)
    _require(
        (distance > radius + 0.25).all()
        and (length > 0).all()
        and (u[:, 2] > 0).all()
        and np.all(rays[:, 1, :2] == rays[0, 1, :2]),
        "Unexpected summit frame",
    )
    angle = np.arcsin((radius + 0.25) / distance)
    near = cKDTree(-u[:, :2]).query_ball_point(
        delta / distance[:, None], 2 * np.sin(0.5 * angle) + 1e-10
    )
    i = np.repeat(np.arange(len(xy)), list(map(len, near)))
    j = np.concatenate(near).astype(int)
    dx = xy[i] - rays[j, 0, :2]
    along = np.sum(dx * u[j, :2], axis=1)
    perp = dx[:, 0] * u[j, 1] - dx[:, 1] * u[j, 0]
    reach = radius[i] + 0.25
    h = rays[j, 0, 2] + u[j, 2] * along
    margin = u[j, 2] * reach + 0.25
    hit = (
        (along >= -reach)
        & (along <= length[j] + reach)
        & (upper[i] >= h - margin)
        & (lower[i] <= h + margin)
    )
    half = np.sqrt(np.maximum(0, reach**2 - perp**2))
    enter = np.maximum(0, along - half)
    leave = np.minimum(length[j], along + half)
    exact = (
        (enter <= leave)
        & (np.abs(perp) <= reach)
        & (upper[i] + 0.25 >= rays[j, 0, 2] + u[j, 2] * enter)
        & (lower[i] - 0.25 <= rays[j, 0, 2] + u[j, 2] * leave)
    )
    return i[hit], j[hit], (along - reach)[hit], exact[hit]


def matches(ground, vista):
    folder = src.WORK / "growth"
    for key, digest in PINS.items():
        _require(
            sha(folder / f"{key}.npz") == digest, "Changed original candidate register"
        )
    with (
        np.load(folder / "fitted.npz") as raw,
        np.load(folder / "field.npz") as selected,
    ):
        fitted = raw["rows"]
        rows = fitted[selected["state"][fitted["site"]] == 11]
    ids = rows["site"]
    with np.load(folder / "sites.npz") as data:
        guide, timed, left, offset, xy = [
            data[key][ids] for key in ("guide", "timed", "left", "distance", "xy")
        ]
    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)[:69960]
    z = src.art_control.ORIGIN[2]
    i, j, d, exact = contacts(
        rays, xy, rows["low"] + z, rows["high"] + z, rows["radius"]
    )
    _require(len(rows) == len(np.unique(i)) == 24786, "Omitted summit hold")
    screened = ground["start"] > 0
    both = screened | (vista["start"] > 0)

    def all_hits(condition):
        return np.bincount(i[~condition], minlength=len(ids)) == 0

    blocked = all_hits(screened[j])
    robust = all_hits(both[j])
    behind = all_hits(screened[j] & (ground["start"][j] + 5 <= d))
    pairs = np.bincount(i)
    nc = np.bincount(i[exact], minlength=len(ids))
    with (ROOT / "held.csv").open("w", newline="", encoding="utf-8") as stream:
        out = csv.writer(stream)
        out.writerow(
            (
                "site",
                "guide_m",
                "timed_m",
                "side",
                "distance_centre_m",
                "rays",
                "exact_chords",
                "all_robust_ground",
                "all_robust_incl_vista",
                "all_robust_before_root",
            )
        )
        for k, site in enumerate(ids):
            out.writerow(
                (
                    site,
                    round(guide[k], 4),
                    round(timed[k], 4),
                    "left" if left[k] else "right",
                    round(offset[k], 4),
                    pairs[k],
                    nc[k],
                    int(blocked[k]),
                    int(robust[k]),
                    int(behind[k]),
                )
            )

    def count(mask):
        selected = np.unique(j[mask[i]])
        return {
            "holds": int(mask.sum()),
            "rays": len(selected),
            "near_crossings": int((ground["first"][selected] > 0).sum()),
            "robust_rays": int(screened[selected].sum()),
            "robust_ground_per_site": int(blocked[mask].sum()),
            "robust_incl_vista_per_site": int(robust[mask].sum()),
            "all_before_site": int(behind[mask].sum()),
            "no_chord": int((nc[mask] == 0).sum()),
        }

    bank = left & (abs(timed - 11250) < 30)
    return {
        "all": count(np.ones(len(ids), bool)),
        "minami": count(bank),
        "minami_inside_16m": count(bank & (offset < 16)),
        "minami_farther": count(bank & (offset >= 16)),
    }


def summarize():
    _require(sha(src.SOURCE / "sight.bin") == SIGHT_PIN, "Changed protected views")
    ground = crossing("ground")
    vista = crossing("vista")
    _require(len(ground) == len(vista) == 69960, "Dropped summit ray")
    with np.load("data/processed/skyline/mesh.npz") as survey:
        axis = survey["centerline"][:, :2]
    clock = src.checked(src.WEB / "timing.json", src.event_ground.TIMING)
    table = np.asarray(clock["samples"])
    timed = (
        np.r_[0, np.cumsum(np.linalg.norm(np.diff(axis, axis=0), axis=1))] + table[0, 1]
    )
    _require(abs(timed[-1] - table[-1, 1]) < 0.001, "Wrong eye clock")
    guide = np.interp(timed, table[:, 1], table[:, 0])
    with (ROOT / "eyes.csv").open("w", newline="", encoding="utf-8") as stream:
        out = csv.writer(stream)
        out.writerow(
            (
                "ray",
                "guide_m",
                "timed_m",
                "first_m",
                "first_slot",
                "first_face",
                "durable_start_m",
                "durable_max_run_m",
                "vista_first_m",
                "vista_durable_start_m",
            )
        )
        for k, (a, b) in enumerate(zip(ground, vista, strict=True)):
            out.writerow(
                (
                    k,
                    round(guide[k], 4),
                    round(timed[k], 4),
                    a["first"],
                    a["slot"],
                    a["face"],
                    a["start"],
                    a["width"],
                    b["first"],
                    b["start"],
                )
            )
    full = ground["start"] > 0
    _require(np.all(ground["crosses"][full] == 5), "Missing lateral ray")
    record = {
        "rays": len(ground),
        "near_crossing": int((ground["first"] > 0).sum()),
        "robust": int(full.sum()),
        "vista_robust": int((vista["start"] > 0).sum()),
        "robust_either": int((full | (vista["start"] > 0)).sum()),
        "control": src.MESH,
        "rays_sha": SIGHT_PIN,
        "original": matches(ground, vista),
        "files": {
            name: sha(ROOT / name)
            for name in ("eyes.csv", "held.csv", "ground-cross.bin", "vista-cross.bin")
        },
        "caution": "Analytical overlap only. None of the 69,960 protected tests is waived.",
    }
    (ROOT / "review.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )
    return record


if __name__ == "__main__":
    run()
