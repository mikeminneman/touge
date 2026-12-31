"""Independent finite segment intersection against proposed plant envelopes.

The pre-existing masks establish a fixed set of previously clear Ashi rays.
Keep all 69,960 summit positions, including ones behind terrain. An overlap
with a conservative cylinder is a review hit, not a definite visible leaf.
"""

import csv
from pathlib import Path

import numpy as np

from integrations import art_control, stage_preview
from integrations import growth_audit_source as src
from touge.acr import _require
from touge.project import sha

LAKE = "11f6708ef509509f8a73c6b316a312cff20a3e8452c0bfe7769192a9e9818abf"
PLAN = "744e0bbc81513200878f27bc672e7d3db9a5ffc4a6fd83f9b8c57e944b4eaa82"
BATCHES = {"fuji": 69960, "ashi": 30116, "first": 29, "last": 504}


def segments():
    """Use earlier registered endpoints, never generator clearance scores."""
    file = src.SOURCE / "rays.bin"
    if not file.exists():
        from integrations.growth_hills_views import water

        water(src.SOURCE)
    _require(sha(file) == LAKE, "Changed lake registration")
    lake = np.fromfile(file, "<f8").reshape(-1, 2, 3)
    registration = src.checked(*art_control.RECORDS[art_control.RELEASE][:2])
    stage = src.checked(
        Path(registration["stage"]) / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    plant = src.checked(
        Path(".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/plant-plan.json"), PLAN
    )
    with np.load("data/processed/skyline/mesh.npz") as mesh:
        path, _ = stage_preview.station_path(stage, mesh)
    eyes = path[:, 1:4] + [0, 0, 1.32]
    (target,) = np.asarray(plant["plan"]["targets"]) - np.asarray(art_control.ORIGIN)
    end = np.tile(target, (len(eyes), 1))
    end[:, 2] -= ((end[:, :2] - eyes[:, :2]) ** 2).sum(1) / (2 * 6371000)
    _require(len(eyes) == 69960 and len(lake) == 30649, "Missing visibility samples")
    rays = np.concatenate((np.stack([eyes, end], axis=1), lake))
    rays[:, :, 2] += art_control.ORIGIN[2]
    rays.astype("<f8").tofile(src.SOURCE / "sight.bin")


def inspect(directory):
    data = np.fromfile(directory / "interceptions.bin", "<i4")
    _require(
        len(data) == sum(BATCHES.values()) and np.all(data >= 0),
        "Missing protected ray test",
    )
    offset = 0
    result = {}
    for name, count in BATCHES.items():
        span = data[offset : offset + count]
        result[name] = {
            "tested": count,
            "overlaps": int((span > 0).sum()),
            "total_hits": int(span.sum()),
        }
        offset += count
    return result


def diameter(directory):
    """Independently replay the wider original summit test at every pivot.

    Use measured all-LOD dimensions. Radius and upper height supplied by the
    producer are preserved in the separate civil and registration checks.
    """
    from integrations import growth_audit_summit as peak

    rays = np.fromfile(src.SOURCE / "sight.bin", "<f8").reshape(-1, 2, 3)[:69960]
    _require(
        sha(src.SOURCE / "sight.bin") == peak.SIGHT_PIN, "Changed view registration"
    )
    boxes = np.memmap(directory / "bounds.bin", dtype="<f8", mode="r").reshape(-1, 5)
    retained = np.zeros(len(rays), np.int32)
    exact = retained.copy()
    roots = 0
    with (directory / "diameter.csv").open("w", encoding="utf8", newline="") as fd:
        writer = csv.writer(fd)
        writer.writerow(("index", "first_ray", "hit_count", "chord_count"))
        for start in range(0, len(boxes), 8192):
            q = boxes[start : start + 8192]
            i, j, _, chord = peak.contacts(rays, q[:, :2], q[:, 2], q[:, 3], q[:, 4])
            retained += np.bincount(j, minlength=len(rays)).astype(np.int32)
            exact += np.bincount(j[chord], minlength=len(rays)).astype(np.int32)
            if len(i):
                ii, positions, counts = np.unique(
                    i, return_index=True, return_counts=True
                )
                direct = np.bincount(i[chord], minlength=len(q))
                roots += len(ii)
                for index, first, n in zip(ii, positions, counts, strict=True):
                    writer.writerow((start + index, j[first], n, direct[index]))
    _require(
        np.array_equal(
            exact, np.fromfile(directory / "interceptions.bin", "<i4")[:69960]
        ),
        "Independent cylinder checks disagree",
    )
    return {
        "instances": len(boxes),
        "tested": len(rays),
        "hits": int(retained.sum()),
        "roots": roots,
        "overlaps": int((retained > 0).sum()),
        "chord_hits": int(exact.sum()),
    }


# The horizontal ray/circle projection gives entry and exit parameters.
# Intersect them with the vertical slab and the finite segment [0,1]. AABB
# hierarchy over cylinder extents reduces work for the long lake diagonals.
SIGHT = r"""
record struct Volume(double X,double Y,double Lower,double Upper,double Radius);
record struct Line(double X,double Y,double Z,double A,double B,double C);
static partial class Probe {
    sealed class Box {
        public double x0=double.MaxValue,y0=double.MaxValue,z0=double.MaxValue;
        public double x1=double.MinValue,y1=double.MinValue,z1=double.MinValue;
        public int start,end;
        public Box l,r;
    }
    static Volume[] volumes;
    static int[] order;
    static int[] ids,counts;
    static int rayId;
    const double pad=.25;
    static Box Build(int a,int b){
        Box node=new(){start=a,end=b};
        for(int j=a;j<b;j++){
            Volume s=volumes[order[j]];
            double r=s.Radius+pad;
            node.x0=Math.Min(node.x0,s.X-r);
            node.x1=Math.Max(node.x1,s.X+r);
            node.y0=Math.Min(node.y0,s.Y-r);
            node.y1=Math.Max(node.y1,s.Y+r);
            node.z0=Math.Min(node.z0,s.Lower-pad);
            node.z1=Math.Max(node.z1,s.Upper+pad);
        }
        if(b-a>10){
            bool x=node.x1-node.x0>node.y1-node.y0;
            Array.Sort(order,a,b-a,Comparer<int>.Create((i,j)=>x?
                volumes[i].X.CompareTo(volumes[j].X):volumes[i].Y.CompareTo(volumes[j].Y)));
            int mid=(a+b)/2;
            node.l=Build(a,mid);node.r=Build(mid,b);
        }
        return node;
    }
    static bool Clip(ref double lo,ref double hi,double at,double d,double left,double right){
        if(Math.Abs(d)<1e-12)return at>=left&&at<=right;
        double x=(left-at)/d,y=(right-at)/d;
        lo=Math.Max(lo,Math.Min(x,y));hi=Math.Min(hi,Math.Max(x,y));
        return lo<=hi;
    }
    static bool Touch(Line p,Volume v){
        double dx=p.A-p.X,dy=p.B-p.Y,r=v.Radius+pad;
        double lo=0,hi=1;
        if(!Clip(ref lo,ref hi,p.Z,p.C-p.Z,v.Lower-pad,v.Upper+pad))return false;
        double x=v.X-p.X,y=v.Y-p.Y;
        double dd=dx*dx+dy*dy;
        if(dd<1e-18)return x*x+y*y<=r*r;
        double middle=(x*dx+y*dy)/dd;
        double gap=x*dy-y*dx;
        double cap=r*r-gap*gap/dd;
        if(cap < -1e-9)return false;
        double half=Math.Sqrt(Math.Max(0,cap)/dd);
        return middle+half>=lo-1e-12&&middle-half<=hi+1e-12;
    }
    static int Test(Box node,Line p){
        double lo=0,hi=1;
        if(!Clip(ref lo,ref hi,p.X,p.A-p.X,node.x0,node.x1)||
           !Clip(ref lo,ref hi,p.Y,p.B-p.Y,node.y0,node.y1)||
           !Clip(ref lo,ref hi,p.Z,p.C-p.Z,node.z0,node.z1))return 0;
        if(node.l!=null)return Test(node.l,p)+Test(node.r,p);
        int count=0;
        for(int j=node.start;j<node.end;j++){
            int i=order[j];
            if(!Touch(p,volumes[i]))continue;
            if(counts[i]++==0)ids[i]=rayId;
            count++;
        }
        return count;
    }
    static partial void Sight(){
        volumes=Read<Volume>(Work+"/bounds.bin");
        var rays=Read<Line>(Input+"/sight.bin");
        order=Enumerable.Range(0,volumes.Length).ToArray();
        ids=new int[order.Length];counts=new int[order.Length];
        Box root=Build(0,order.Length);
        int[] blocked=new int[rays.Length];
        for(rayId=0;rayId<rays.Length;rayId++)
            blocked[rayId]=Test(root,rays[rayId]);
        Write(Work+"/interceptions.bin",blocked);
        using var f=new StreamWriter(Work+"/obstructions.csv");
        f.WriteLine("index,first_ray,count");
        for(int i=0;i<counts.Length;i++)if(counts[i]!=0)f.WriteLine($"{i},{ids[i]},{counts[i]}");
    }
}
"""
