"""Trace optional vegetation masking previously visible road pixels.

Reuses the fixed camera, packed terrain and registered alpha sampling. Every
optional blocker on a previously clear road pixel is retained, even if screened
by another optional layer. The measurements do not imply a game drive.
"""

import csv
import json
import shutil
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_habitat as habitat
from integrations import growth_audit_probe as probe
from integrations import growth_audit_source as src
from integrations import growth_audit_view as view
from touge.acr import _require
from touge.project import sha

# Only this source belongs to each probe. The companion subproject is separate.
PROJECT = probe.PROJECT.replace(
    "</PropertyGroup>",
    '<EnableDefaultCompileItems>false</EnableDefaultCompileItems></PropertyGroup><ItemGroup><Compile Include="Census.cs" /></ItemGroup>',
)

ROAD = r"""
    static int current = -1;
    static List<(int id,int pixel)> contacts = new();
    static bool[] hit = new bool[W*H];
    static int[] last = new int[W*H];
    static partial void Drive(){
        Models();Terrain();
        radii=Read<float>(Input+"/radii.bin");
        Array.Resize(ref radii,13);
        Read<float>(Work+"/hedge-radii.bin").CopyTo(radii,8);
        Read<float>(Work+"/mat-radii.bin").CopyTo(radii,10);
        Stems(Input+"/original.bin");
        Stems(Work+"/cards.bin");
        Stems(Work+"/supplement.bin",true);
        var route=Read<Station>(Input+"/axis.bin");
        bool selected=File.Exists(Work+"/selected.bin");
        var locate=selected?Read<int>(Work+"/selected.bin"):Enumerable.Range(0,route.Length-1).Where(i=>i%Step==0).ToArray();
        using var hits=new BinaryWriter(File.Create(Work+"/hits.bin"));
        using var receipt=new StreamWriter(Work+"/frames.csv");
        receipt.WriteLine("station,strict,combined,road,covered,combined_covered,open_upto25,open25to30,new_upto25,new25to30");
        foreach(int n in locate){
            contacts.Clear();Array.Clear(hit);Array.Fill(last,-1);
            Render(route[n],route[Math.Min(route.Length-1,n+5)]);
            int strict=0,combined=0,road=0,covered=0,paired=0,u=0,v=0,newU=0,newV=0;
            var world=new Dictionary<int,P>();
            for(int i=0;i<mask.Length;i++){
                if(blades[i]>0)strict++;
                if(blades[i]>0||hit[i])combined++;
                if(mask[i] is not(2 or 6 or 10 or 11))continue;
                road++;
                if(blades[i]>0||hit[i])paired++;
                if(blades[i]>0){covered++;continue;}
                float z=1/zbuf[i];
                if(z>30&&!hit[i])continue;
                float x=(i%W+.5f-W*.5f)/Focal, y=(H*.5f-.5f-i/W)/Focal;
                P relative=(Forward+Right*x+Up*y)*z;
                float range=relative.Length();
                if(range<25){u++;if(hit[i])newU++;}
                else if(range<=30){v++;if(hit[i])newV++;}
                if(hit[i])world.Add(i,Eye+relative);
            }
            receipt.WriteLine($"{n},{strict},{combined},{road},{covered},{paired},{u},{v},{newU},{newV}");
            foreach(var pair in contacts){
                if(!world.TryGetValue(pair.pixel,out var point))continue;
                hits.Write(n);hits.Write(pair.pixel);hits.Write(pair.id);hits.Write(mask[pair.pixel]);
                hits.Write(point.X);hits.Write(point.Y);hits.Write(point.Z);
            }
        }
    }
}
"""


def camera():
    """Instrument the actual neutral camera. Fail closed on interface drift."""
    code = view.CAMERA.split("    static partial void Drive(){")[0]
    for old, new in [
        ("List<Instance>", "List<(Instance instance,int row)>"),
        (
            "static void Stems(string file){",
            "static void Stems(string file,bool extra=false){ int row=0;",
        ),
        ("all.Add(r);", "all.Add((r,extra?row++:-1));"),
        (
            "foreach(var inst in plants){",
            "foreach(var entry in plants){current=entry.row; var inst=entry.instance;",
        ),
        (
            "if(d<=blades[i])continue;",
            "if(current<0 ? d<=blades[i] : blades[i]>0)continue;",
        ),
        (
            "if(Opaque(st,-slot-1))blades[i]=d;",
            """
                if(Opaque(st,-slot-1)){
                    if(current<0)blades[i]=d;
                    else {
                        hit[i]=true;
                        if((mask[i] is 2 or 6 or 10 or 11)&&last[i]!=current){
                            last[i]=current;contacts.Add((current,i));
                        }
                    }
                }""",
        ),
    ]:
        _require(code.count(old) == 1, "Camera registration changed")
        code = code.replace(old, new)
    return code + ROAD


def trace(case, study, *, selected=False, label=None):
    """Run in a scratch folder with immutable copies of prior plant poses."""
    from integrations import growth_audit as audit

    source_case = json.loads((src.ROOT / (case.name + ".json")).read_bytes())
    _require(
        source_case["control"] == src.MESH
        and all(
            sha(src.SOURCE / name) == digest
            for name, digest in source_case["grid"].items()
        ),
        "Changed registered surface",
    )
    root = src.ROOT / "road-visibility"
    root.mkdir(exist_ok=True)
    folder = root / (
        audit.name(label or case.name).name + ("-selected" if selected else "")
    )
    folder.mkdir(exist_ok=False)
    checks = json.loads((study / "review.json").read_bytes())
    (item,) = checks["plants"]["files"]
    source = Path(item["source"])
    _require(sha(source) == item["sha256"], "Changed supplemental input")
    rows = [json.loads(line) for line in source.read_bytes().splitlines()]
    index = list(
        csv.DictReader((study / "index.csv").read_text(encoding="utf8").splitlines())
    )
    _require(
        [(v["id"], v["template"]) for v in index] == [(r[0], r[1]) for r in rows],
        "Changed supplemental plant identities",
    )
    habitat.registered_cards(study, rows)
    for name in (
        "cards",
        "hedge",
        "hedge-radii",
        "hedge-alpha",
        "mat",
        "mat-radii",
        "mat-alpha",
    ):
        file = name + ".bin"
        if name != "cards":
            _require(sha(study / file) == sha(case / file), "Changed plant kit")
        shutil.copyfile(case / file, folder / file)
    shutil.copyfile(study / "cards.bin", folder / "supplement.bin")
    if selected:
        np.array([11965, 12000, 8250], "<i4").tofile(folder / "selected.bin")
    (root / "Census.csproj").write_text(PROJECT, encoding="utf-8")
    (root / "Census.cs").write_text(probe.CORE + camera(), encoding="utf-8")
    probe._run(
        [
            "build",
            "road-visibility/Census.csproj",
            "-c",
            "Release",
            "-o",
            "road-visibility/out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ]
    )
    probe._run(
        [
            (root / "out/Census.dll").resolve(),
            src.SOURCE.resolve(),
            folder.resolve(),
            "views",
        ]
    )
    return folder


HIT = np.dtype(
    [
        ("station", "<i4"),
        ("pixel", "<i4"),
        ("id", "<i4"),
        ("slot", "<i4"),
        ("xyz", "<f4", (3,)),
    ]
)


def fractions(axis, points):
    """Interpolate both registered edges on the closest centre segment in 3-D."""
    center = axis[:, 3:6]
    nearest = cKDTree(center).query(points)[1]
    left = np.clip(nearest - 1, 0, len(axis) - 2)
    right = np.clip(nearest, 0, len(axis) - 2)
    start = np.column_stack((left, right))
    step = center[start + 1] - center[start]
    length = (step**2).sum(-1)
    _require(np.all(length > 0), "Degenerate road station")
    along = np.clip(
        ((points[:, None, :] - center[start]) * step).sum(-1) / length, 0, 1
    )
    sq = ((center[start] + step * along[:, :, None] - points[:, None, :]) ** 2).sum(-1)
    best = sq.argmin(1)
    i = np.arange(len(points))
    k = start[i, best]
    a = along[i, best, None]
    cross = axis[k] * (1 - a) + axis[k + 1] * a
    v = cross[:, 8:10] - cross[:, 6:8]
    _require(np.all((v * v).sum(-1) > 0), "Empty road span")
    f = ((points[:, :2] - cross[:, 6:8]) * v).sum(-1) / (v * v).sum(-1)
    return f, cross[:, 2]


def classify(folder, case, study, paired):
    frames = np.loadtxt(
        folder / "frames.csv", delimiter=",", skiprows=1, dtype=np.int64, ndmin=2
    )
    stations = frames[:, 0]
    if not (folder / "selected.bin").is_file():
        _require(
            np.array_equal(stations, np.arange(0, 14006, 5)), "Incomplete road sweep"
        )
    k = stations // 5
    before = np.loadtxt(case / "drive.csv", delimiter=",", skiprows=1)
    after = np.loadtxt(paired / "drive.csv", delimiter=",", skiprows=1)
    axis = np.load(src.SOURCE / "axis.npy")
    _require(
        np.array_equal(before[:, [0, 1, 2, 4]], after[:, [0, 1, 2, 4]])
        and np.array_equal(frames[:, [1, 3, 4]], before[k][:, [3, 4, 5]])
        and np.array_equal(frames[:, [2, 3, 5]], after[k][:, [3, 4, 5]]),
        "Instrumented camera does not match either drive",
    )
    _require(
        np.all(stations % 5 == 0)
        and np.all(np.abs(before[k, 0] - axis[stations, 0]) < 0.001),
        "Wrong registered drive camera",
    )
    arr = np.fromfile(folder / "hits.bin", HIT)
    records = list(
        csv.DictReader((study / "index.csv").read_text(encoding="utf-8").splitlines())
    )
    _require(
        not len(arr) or (arr["id"].min() >= 0 and arr["id"].max() < len(records)),
        "Wrong plant indices",
    )
    s, p, r = arr["station"], arr["pixel"], arr["id"]
    pos = arr["xyz"].astype(float)
    distances = np.linalg.norm(pos - axis[s, 3:6] - [0, 0, 1.33], axis=1)
    f, target = fractions(axis, pos)
    unique, first = np.unique(s.astype(np.int64) * 36864 + p, return_index=True)
    _require(
        len(unique) == (frames[:, 5] - frames[:, 4]).sum()
        and np.array_equal(
            np.bincount(s[first], minlength=len(axis))[stations],
            frames[:, 5] - frames[:, 4],
        ),
        "Missing changed pavement pixels",
    )
    _require(
        np.all(
            abs(
                np.bincount(s[first[distances[first] <= 30]], minlength=len(axis))[
                    stations
                ]
                - frames[:, 8:10].sum(1)
            )
            <= 1
        ),
        "Disagreement on road distance",
    )
    keep = distances <= 30.001
    centre = (f >= 0.25) & (f <= 0.75)
    with (folder / "blockers.csv").open("w", encoding="utf-8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "guide_m",
                "timed_m",
                "road_timed_m",
                "range_m",
                "lateral_fraction_from_left",
                "x",
                "y",
                "slot",
                "optional_row",
                "id",
                "template",
                "within_30m",
            )
        )
        for i in np.lexsort((r, p, distances, s)):
            row = records[r[i]]
            w.writerow(
                (
                    round(axis[s[i], 0], 3),
                    round(axis[s[i], 2], 3),
                    round(target[i], 3),
                    round(distances[i], 4),
                    round(f[i], 5),
                    int(p[i] % 256),
                    int(p[i] // 256),
                    int(arr["slot"][i]),
                    int(r[i]) + 1,
                    row["id"],
                    row["template"],
                    int(keep[i]),
                )
            )
    counts = np.bincount(r[keep], minlength=len(records))
    main = np.bincount(r[keep & centre], minlength=len(records))
    minimum = np.full(len(records), np.inf)
    np.minimum.at(minimum, r, distances)
    active = np.flatnonzero(counts)
    with (folder / "screen30.csv").open("w", encoding="utf-8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "id",
                "template",
                "optional_row",
                "min_range_m",
                "pixels",
                "middle_half_pixels",
            )
        )
        for i in active:
            row = records[i]
            w.writerow(
                (
                    row["id"],
                    row["template"],
                    i + 1,
                    round(minimum[i], 4),
                    counts[i],
                    main[i],
                )
            )
    summary = {
        "frames": len(frames),
        "changed_road_pixels": len(unique),
        "nearest_road_m": float(minimum.min()) if len(arr) else None,
        "strict_clear_below_25": int(frames[:, 6].sum()),
        "strict_clear_25_to_30": int(frames[:, 7].sum()),
        "new_below_25": int(frames[:, 8].sum()),
        "new_25_to_30": int(frames[:, 9].sum()),
        "new_to_40": int((distances[first] <= 40).sum()),
        "frames_changed_to_30": int((frames[:, 8:10].sum(1) > 0).sum()),
        "new_inner_half_to_30": int((keep[first] & centre[first]).sum()),
        "roots_to_30": len(active),
        "roots_inner_half_to_30": int((main > 0).sum()),
        "screen30_sha256": sha(folder / "screen30.csv"),
        "warning": "Fixed 5 m camera samples and 256 by 144 preview. Retain every overlap ID when screening. No inference of a verified drive.",
    }
    (folder / "review.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    return summary


RAYS = r"""
    // All candidate bins touched by a segment sampled at <=1 m. Each object
    // occupies every 2-D bin of its true bounds enlarged by .51 m.
    static Dictionary<(int,int),List<int>> bins=new(),plantBins=new();
    static List<Tri> faces=new();
    static List<(Instance p,int row,float r)> plants=new();
    static int[] stamps=Array.Empty<int>(),leafStamps=Array.Empty<int>();
    static int token=0;
    static float[] radius=new float[13];
    static int Cell(float x)=>(int)MathF.Floor(x/3f);
    static void Add(Dictionary<(int,int),List<int>> db,Q lo,Q hi,int id) {
        for(int x=Cell(lo.X-.51f);x<=Cell(hi.X+.51f);x++)
        for(int y=Cell(lo.Y-.51f);y<=Cell(hi.Y+.51f);y++){
            if(!db.TryGetValue((x,y),out var list))db.Add((x,y),list=new());
            list.Add(id);
        }
    }
    static void Register(string path,bool extra){
        int n=0;
        foreach(var p in Read<Instance>(path)){
            float r=radius[(int)p.Id]*Math.Max(p.X.Length(),Math.Max(p.Y.Length(),p.Z.Length()))+.01f;
            Add(plantBins,Horiz(p.Root)-new Q(r),Horiz(p.Root)+new Q(r),plants.Count);
            plants.Add((p,extra?n:-1,r));
            n++;
        }
    }
    static float Hit(P o,P d,P a,P b,P c,out Q uv){
        uv=default;
        P u=b-a,v=c-a,w=o-a,t=P.Cross(d,v);
        float det=P.Dot(u,t);
        if(MathF.Abs(det)<1e-9f)return -1;
        float x=P.Dot(w,t)/det;
        if(x<0||x>1)return -1;
        P k=P.Cross(w,u);
        float y=P.Dot(d,k)/det;
        if(y<0||x+y>1)return -1;
        uv=new Q(x,y);
        return P.Dot(v,k)/det;
    }
    static int Road(P point,out P target){
        int slot=0;target=point;
        if(!bins.TryGetValue((Cell(point.X),Cell(point.Y)),out var list))return 0;
        float best=1f;
        foreach(var id in list){
            var t=faces[id];if(t.Slot is not(2 or 6 or 10 or 11))continue;
            float offset=Hit(point+P.UnitZ*2,-P.UnitZ,t.A,t.B,t.C,out _);
            float gap=Math.Abs(2-offset);
            if(gap>=best)continue;
            best=gap;slot=t.Slot;target=point+P.UnitZ*(2-offset);
        }
        return slot;
    }
    static bool Blade(Instance p,P direction,float length) {
        float d=(p.Root-Eye).Length();
        int name=(int)p.Id;
        float r=radii[name]*Math.Max(p.X.Length(),Math.Max(p.Y.Length(),p.Z.Length()));
        float screen=r*(Focal/(H*.5f))/Math.Max(.25f,d);
        int lod=screen>.105f?0:screen>.043f?1:2;
        var m=model[name,lod];
        foreach(var f in m.F){
            Card a=m.V[f.A],b=m.V[f.B],c=m.V[f.C];
            float distance=Hit(Eye,direction,p.Place(a.Point),p.Place(b.Point),p.Place(c.Point),out var uv);
            if(distance<=Near||distance>=length-.001f)continue;
            if(Opaque(a.UV*(1-uv.X-uv.Y)+b.UV*uv.X+c.UV*uv.Y,name))return true;
        }
        return false;
    }
    static List<int> rows=new();
    static int Test(P point,out int slot,out float length){
        rows.Clear();token++;
        slot=Road(point,out var target);
        length=(target-Eye).Length();
        if(slot==0)return 0;
        if(!InFront(View(target),0))return -1;
        P d=(target-Eye)/length;
        int samples=(int)Math.Ceiling(length);
        for(int n=0;n<=samples;n++){
            P q=Eye+d*n;
            if(!bins.TryGetValue((Cell(q.X),Cell(q.Y)),out var list))continue;
            foreach(var i in list){
                if(stamps[i]==token)continue;stamps[i]=token;
                var t=faces[i];
                float s=Hit(Eye,d,t.A,t.B,t.C,out _);
                if(s>Near&&s<length-.01f)return -10-t.Slot;
            }
        }
        for(int n=0;n<=samples;n++){
            P q=Eye+d*n;
            if(!plantBins.TryGetValue((Cell(q.X),Cell(q.Y)),out var list))continue;
            foreach(var i in list){
                if(leafStamps[i]==token)continue;leafStamps[i]=token;
                var (p,index,r)=plants[i];P delta=p.Root-Eye;
                float t=Math.Clamp(P.Dot(delta,d),0,length);
                if((delta-d*t).LengthSquared()>r*r)continue;
                if(!Blade(p,d,length))continue;
                if(index<0)return -2;
                rows.Add(index);
            }
        }
        return rows.Count==0?1:2;
    }
    static partial void Drive(){
        Models();
        radii=Read<float>(Input+"/radii.bin");Array.Resize(ref radii,13);
        Read<float>(Work+"/hedge-radii.bin").CopyTo(radii,8);
        Read<float>(Work+"/mat-radii.bin").CopyTo(radii,10);
        for(int i=0;i<13;i++)for(int j=0;j<3;j++)
            foreach(var v in model[i,j].V)radius[i]=Math.Max(radius[i],v.Point.Length());
        foreach(var m in Meshes())foreach(var f in m.F){
            P a=m.V[f.A],b=m.V[f.B],c=m.V[f.C];
            Add(bins,Horiz(P.Min(a,P.Min(b,c))),Horiz(P.Max(a,P.Max(b,c))),faces.Count);
            faces.Add(new(a,b,c,m.Slot));
        }
        Register(Input+"/original.bin",false);
        Register(Work+"/cards.bin",false);Register(Work+"/supplement.bin",true);
        stamps=new int[faces.Count];leafStamps=new int[plants.Count];
        var route=Read<Station>(Input+"/axis.bin");
        using var receipt=new StreamWriter(Work+"/lines.csv");
        receipt.WriteLine("station,ahead_m,lateral,slot,range_m,status,optional_rows");
        for(int n=0;n<route.Length-1;n+=Step){
            Station a=route[n],b=route[Math.Min(route.Length-1,n+5)];
            Eye=a.C+new P(0,0,1.33f);
            P tangent=P.Normalize(b.C-a.C);
            Right=P.Normalize(P.Cross(tangent,P.UnitZ));
            Forward=P.Normalize(tangent-.044f*P.Cross(Right,tangent));Up=P.Cross(Right,Forward);
            int j=n;
            for(int along=5;along<=40;along++){
                if(along<25&&along%5!=0)continue;
                float t=a.Time+along;
                while(j+1<route.Length&&t>route[j+1].Time)j++;
                if(j+1>=route.Length)break;
                var f=route[j];var g=route[j+1];
                float u=(t-f.Time)/(g.Time-f.Time);
                P center=P.Lerp(f.C,g.C,u);
                Q l=Q.Lerp(f.L,g.L,u),r=Q.Lerp(f.R,g.R,u);
                for(int lane=-2;lane<=2;lane++){
                    var point=Q.Lerp(Horiz(center),lane<0?l:r,Math.Min(.98f,Math.Abs(lane)*.5f));
                    int code=Test(new P(point,center.Z),out int slot,out float length);
                    string ids=code==2?string.Join('|',rows):"";
                    receipt.WriteLine(FormattableString.Invariant($"{n},{along},{lane},{slot},{length:F4},{code},{ids}"));
                }
            }
            if(n%2500==0)Console.WriteLine($"Road {n}");
        }
    }
}
"""


def lines(folder):
    name = "road-visibility/rays"
    root = src.ROOT / name
    root.mkdir(parents=True, exist_ok=True)
    (root / "Census.csproj").write_text(PROJECT, encoding="utf8")
    code = view.CAMERA.split("    static partial void Drive(){")[0] + RAYS
    (root / "Census.cs").write_text(probe.CORE + code, encoding="utf8")
    probe._run(
        [
            "build",
            name + "/Census.csproj",
            "-c",
            "Release",
            "-o",
            name + "/out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ]
    )
    probe._run(
        [
            (root / "out/Census.dll").resolve(),
            src.SOURCE.resolve(),
            folder.resolve(),
            "views",
        ]
    )


def line_report(folder, study):
    """Return the union, including blockers behind the first optional plant."""
    from collections import Counter

    records = list(
        csv.DictReader((study / "index.csv").read_text(encoding="utf-8").splitlines())
    )
    sources = list(
        csv.DictReader(
            (folder / "screen30.csv").read_text(encoding="utf8").splitlines()
        )
    )
    optical = {r["id"]: int(r["pixels"]) for r in sources}
    with (folder / "blockers.csv").open(encoding="utf8") as fd:
        alpha40 = Counter(
            r["id"] for r in csv.DictReader(fd) if float(r["range_m"]) <= 40
        )
    trace = Counter()
    road = Counter()
    status = Counter()
    windows = {}
    seen = set()
    with (folder / "lines.csv").open(encoding="utf8") as fd:
        for row in csv.DictReader(fd):
            slot, lane, code, dist, n = map(
                int,
                (
                    row["slot"],
                    row["lateral"],
                    row["status"],
                    row["ahead_m"],
                    row["station"],
                ),
            )
            key = n, lane, dist
            _require(key not in seen, "Duplicate road line")
            seen.add(key)
            status[code] += 1
            groups = [
                "all",
                "centre" if not lane else "edge" if abs(lane) == 2 else "lane",
            ]
            if lane < 0 and abs(lane) == 1:
                groups.append("left_lane")
            band = "to30" if dist <= 30 else "31to40"
            for g in groups:
                window = windows.setdefault(g + "_" + band, [0, 0, 0])
                window[0] += 1
                window[1] += int(code > 0)
                window[2] += int(code == 2)
            if code != 2:
                continue
            ids = [int(v) for v in row["optional_rows"].split("|")]
            _require(
                slot in (2, 6, 10, 11)
                and len(ids) == len(set(ids))
                and min(ids) >= 0
                and max(ids) < len(records),
                "Changed road screen",
            )
            for i in ids:
                trace[i] += 1
                if abs(lane) <= 1:
                    road[i] += 1
    _require(
        len(seen) == 279600 and len(seen) == 5 * len({(n, d) for n, l, d in seen}),
        "Incomplete cross section",
    )
    active = sorted(i for i, r in enumerate(records) if trace[i] or r["id"] in optical)
    _require(
        sum(records[i]["id"] in optical for i in active) == len(optical),
        "Screen IDs not in supplement",
    )
    file = folder / "screen40.csv"
    with file.open("w", encoding="utf-8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "id",
                "template",
                "optional_row",
                "pixels_to30",
                "rays_to40",
                "centre_or_lane_rays",
            )
        )
        for i in active:
            r = records[i]
            w.writerow(
                (
                    r["id"],
                    r["template"],
                    i + 1,
                    optical.get(r["id"], 0),
                    trace[i],
                    road[i],
                )
            )
    summary = {
        "rays": len(seen),
        "windows": windows,
        "states": dict(status),
        "combined": len(active),
        "only_rays": len(active) - len(optical),
        "ray_ids": len(trace),
        "lane_ids": len(road),
        "sha256": sha(file),
    }
    all40 = folder / "combined40.csv"
    with all40.open("w", encoding="utf8", newline="") as fd:
        w = csv.writer(fd)
        w.writerow(
            (
                "id",
                "template",
                "optional_row",
                "pixels_to40",
                "rays_to40",
                "centre_or_lane_rays",
            )
        )
        for i, r in enumerate(records):
            if trace[i] or r["id"] in alpha40:
                w.writerow(
                    (r["id"], r["template"], i + 1, alpha40[r["id"]], trace[i], road[i])
                )
    summary["combined_40m"] = len(
        set(active) | {i for i, r in enumerate(records) if r["id"] in alpha40}
    )
    summary["combined_40m_sha256"] = sha(all40)
    (folder / "lines.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    return summary


def main():
    import argparse

    from integrations.growth_audit import name

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("--base", required=True)
    parser.add_argument("--study", required=True)
    parser.add_argument("--paired", required=True)
    args = parser.parse_args()
    case, study, paired = map(name, (args.base, args.study, args.paired))
    folder = trace(case, study, label=args.label)
    print(classify(folder, case, study, paired), flush=True)
    lines(folder)
    print(line_report(folder, study), flush=True)


if __name__ == "__main__":
    main()
