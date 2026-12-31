"""Conservative visibility guard for the local preview's permanent regional terrain.

The raster derived from the original triangles is a certificate of crossings,
never a replacement surface. Only two-dimensional support without a projected
open edge is eligible. Every eligible triangle retains its original vertices.
"""

from itertools import pairwise
from pathlib import Path

import numpy as np

from integrations import sky_horizon as h
from integrations import sky_horizon_raster as raster

ORIGIN = np.array([-768.0, -9088.0])
N, M = 1280, 2560
STEP = 4.0
BANDS = 5
BOUNDARY = 0.30


def unmatched(triangles):
    """Every interior edge must have exactly one reverse with matching XYZ."""
    xyz = np.ascontiguousarray(triangles.reshape(-1, 3), dtype="<f4")
    key = xyz.view("V12").reshape(-1)
    _, indices = np.unique(key, return_inverse=True)
    ids = indices.reshape(-1, 3)
    a = ids.reshape(-1).astype(np.int64)
    b = np.roll(ids, -1, axis=1).reshape(-1).astype(np.int64)
    address = (np.minimum(a, b) << 32) | np.maximum(a, b)
    order = np.argsort(address, kind="stable")
    seq = address[order]
    start = np.flatnonzero(np.r_[True, seq[:-1] != seq[1:]])
    pairs = start[np.diff(np.r_[start, len(seq)]) == 2]
    i = order[pairs]
    j = order[pairs + 1]
    ok = (a[i] == b[j]) & (a[j] == b[i])
    keep = np.ones(len(a), bool)
    keep[i[ok]] = False
    keep[j[ok]] = False
    return np.stack(
        [
            triangles.reshape(-1, 3)[keep],
            np.roll(triangles, -1, axis=1).reshape(-1, 3)[keep],
        ],
        axis=1,
    )


def boxes(p, origin, n, m, step, pad):
    lo = np.floor((p[:, :, :2].min(1) - origin - pad) / step).astype(int)
    hi = np.floor((p[:, :, :2].max(1) - origin + pad) / step).astype(int)
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [n - 1, m - 1])
    size = np.maximum(hi + 1 - lo, 0)
    total = (size[:, 0] * size[:, 1]).cumsum()
    i = 0
    while i < len(p):
        at = 0 if i == 0 else total[i - 1]
        j = max(i + 1, int(np.searchsorted(total, at + 150000, side="right")))
        count = np.diff(np.r_[at, total[i:j]])
        group = np.repeat(np.arange(i, j), count)
        offset = np.arange(len(group)) - np.repeat(np.cumsum(count) - count, count)
        x = lo[group, 0] + offset % size[group, 0]
        y = lo[group, 1] + offset // size[group, 0]
        yield group, x, y
        i = j


def envelope(triangles, origin=ORIGIN, n=N, m=M, step=STEP):
    """Return the lowest and highest possible terrain height per certified pixel."""
    p = triangles.astype(float)
    norm = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    h.require(
        np.isfinite(p).all() and (norm[:, 2] >= 0).all(), "Folded regional terrain"
    )
    select = norm[:, 2] > 1e-10
    p = p[select]
    norm = norm[select]
    low = np.full((m, n), np.inf)
    high = np.full((m, n), -np.inf)
    covered = np.zeros((m, n), bool)
    for g, x, y in boxes(p, origin, n, m, step, 0.01):
        middle = np.column_stack([x, y]) * step + origin + 0.5 * step
        inside = np.ones(len(g), bool)
        touch = inside.copy()
        for k in range(3):
            a = p[g, k, :2]
            d = p[g, (k + 1) % 3, :2] - a
            q = middle - a
            dist = d[:, 0] * q[:, 1] - d[:, 1] * q[:, 0]
            inside &= dist >= 0
            touch &= dist >= -(0.5 * step + 1e-4) * np.abs(d).sum(1)
        covered[y[inside], x[inside]] = True
        xy = middle[touch]
        j = g[touch]
        slope = -norm[j, :2] / norm[j, 2, None]
        z = p[j, 0, 2] + np.einsum("ij,ij->i", slope, xy - p[j, 0, :2])
        halo = (0.5 * step + 1e-4) * np.abs(slope).sum(1)
        uv = y[touch], x[touch]
        np.minimum.at(low, uv, np.maximum(p[j, :, 2].min(1), z - halo))
        np.maximum.at(high, uv, np.minimum(p[j, :, 2].max(1), z + halo))
    for _, x, y in boxes(unmatched(p), origin, n, m, step, BOUNDARY):
        covered[y, x] = False
    good = covered & np.isfinite(low) & np.isfinite(high) & (low <= high)
    low[~good] = -np.inf
    high[~good] = np.inf
    return np.stack([low - 0.02, high + 0.02], axis=2).astype("<f4")


def terrain(sky):
    groups = [v[f] for p, v, f, _ in h.parts(sky, h.trace.packet(sky)) if p[0] == 38]
    vertices = np.concatenate(groups)
    use = (
        (vertices[:, :, :2].max(1) > ORIGIN - 20)
        & (vertices[:, :, :2].min(1) < ORIGIN + [N * STEP, M * STEP] + 20)
    ).all(1)
    return envelope(vertices[use])


def cells(tiles):
    active = np.zeros((len(tiles), 256), bool)
    low = np.full((len(tiles), 256, 3), np.inf)
    high = np.full_like(low, -np.inf)
    for i, tile in enumerate(tiles):
        for part, v, f, _ in h.parts(tile, h.trace.packet(tile)):
            if part[0] not in h.GROUND:
                continue
            key = raster.bins(v, f, tile["id"])
            active[i, key] = True
            np.minimum.at(low[i], key, v[f].min(1))
            np.maximum.at(high[i], key, v[f].max(1))
    return active, np.concatenate([low, high], axis=2)


def eyes(drive, bands=BANDS):
    """Axis-aligned upper bounds for the entire moving eye, independent of yaw."""
    boxes = []
    for guide in np.arange(282) * 50.0:
        edges = guide + np.linspace(-25.001, 25.001, bands + 1)
        for a, b in pairwise(edges):
            left, right = np.searchsorted(drive[:, 0], [a, b])
            path = drive[max(0, left - 1) : right + 1, 1:4]
            boxes.append(
                np.r_[path.min(0) - [4.1, 4.1, -0.45], path.max(0) + [4.1, 4.1, 14.1]]
            )
    return np.array(boxes, "<f4").reshape(282, bands, 6)


def prepare(folder, old, baseline):
    _, tiles, sky, drive = h.registered()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    atlas = terrain(sky)
    print("Certified terrain cells", np.isfinite(atlas[:, :, 0]).sum(), flush=True)
    atlas.tofile(folder / "land.bin")
    active, bounds = cells(tiles)
    kept = np.unpackbits(baseline.view("u1"), axis=2, bitorder="little").astype(bool)
    test = old[:, :, None] & active[None, :, :] & ~kept
    i, t, k = np.nonzero(test)
    np.column_stack([i, t, k]).astype("<i4").tofile(folder / "ids.bin")
    bounds[t, k].astype("<f4").tofile(folder / "boxes.bin")
    eyes(drive).tofile(folder / "eyes.bin")
    print("Group/range pairs to examine", len(i), flush=True)


CERT = r"""
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using P=System.Numerics.Vector3;

record struct Box(P Low,P High);
record struct Location(int Band,int Tile,int Group);
record struct Height(float Low,float High);
class Cert {
    const int W=1280,H=2560;
    static Height[][] land=new Height[5][];
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    static Height Union(Height a, Height b) => new(MathF.Min(a.Low,b.Low),MathF.Max(a.High,b.High));

    // Each square range table stores a conservative lower/upper terrain
    // bound. Four overlapping squares cover a swept eye-to-target box.
    static void Build(){
        land[0]=Read<Height>("land.bin");
        if(land[0].Length!=W*H)throw new InvalidDataException();
        for(int level=1;level<land.Length;level++){
            var from=land[level-1];
            var to=land[level]=new Height[W*H];
            int r=1<<(level-1);
            for(int j=0;j<H-2*r+1;j++)for(int i=0;i<W-2*r+1;i++){
                int p=i+j*W,k=p+r*W;
                to[p]=Union(Union(from[p],from[p+r]),Union(from[k],from[k+r]));
            }
        }
    }

    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    static Height Range(P a,P b){
        int x=(int)MathF.Floor((a.X+767.94f)*.25f);
        int y=(int)MathF.Floor((a.Y+9087.94f)*.25f);
        int u=(int)MathF.Floor((b.X+768.06f)*.25f);
        int v=(int)MathF.Floor((b.Y+9088.06f)*.25f);
        int width=Math.Max(u-x+1,v-y+1);
        int level=BitOperations.Log2((uint)width),stride=1<<level;
        if(level>=land.Length||x<0||y<0||Math.Max(x+stride-1,u)>=W||Math.Max(y+stride-1,v)>=H)
            return new(float.NegativeInfinity,float.PositiveInfinity);
        var map=land[level];
        int left=x+y*W,right=Math.Max(x,u+1-stride)+y*W;
        int dy=Math.Max(0,v-y+1-stride)*W;
        return Union(Union(map[left],map[right]),Union(map[left+dy],map[right+dy]));
    }

    static bool Hidden(Box origin,Box target){
        var d0=target.Low-origin.Low;
        var d1=target.High-origin.High;
        float span=MathF.Max(MathF.Abs(d0.X),MathF.Abs(d0.Y));
        int n=Math.Max(12,(int)MathF.Ceiling(span/12f));
        float step=1f/n;
        int state=0;
        // Leave a margin at both endpoints. Overlapping closed intervals
        // cover every straight line connecting these two bounding boxes.
        P last=origin.Low+d0*step,prev=origin.High+d1*step;
        for(int i=2;i<n;i++){
            float t=i*step;
            P next=origin.Low+d0*t,after=origin.High+d1*t;
            P a=P.Min(last,next),b=P.Max(prev,after);
            var cell=Range(a,b);
            if(!float.IsFinite(cell.Low)||!float.IsFinite(cell.High))state=0;
            else {
                int position=a.Z>cell.High+.28f?1:b.Z<cell.Low-.28f?-1:0;
                if(position!=0){
                    if(position==-state)return true;
                    state=position;
                }
            }
            last=next;prev=after;
        }
        return false;
    }
    static T[] Read<T>(string file) where T:unmanaged{
        using var f=File.OpenRead(file);
        int k=Marshal.SizeOf<T>();
        if(f.Length%k!=0)throw new InvalidDataException();
        var rows=new T[f.Length/k];
        f.ReadExactly(MemoryMarshal.AsBytes(rows.AsSpan()));
        return rows;
    }
    static void Main(){
        Build();
        var boxes=Read<Box>("boxes.bin");
        var eyes=Read<Box>("eyes.bin");
        var locations=Read<Location>("ids.bin");
        int per=eyes.Length/282;
        if(per*282!=eyes.Length||boxes.Length!=locations.Length||per!=5)throw new InvalidDataException();
        byte[] hidden=new byte[boxes.Length];
        Parallel.For(0,boxes.Length,new ParallelOptions{MaxDegreeOfParallelism=2},i=>{
            int start=locations[i].Band*per;
            for(int p=0;p<per;p++)if(!Hidden(eyes[start+p],boxes[i]))return;
            hidden[i]=1;
        });
        File.WriteAllBytes("occluded.bin",hidden);
        Console.WriteLine($"Hidden {hidden.Count(x=>x!=0)}/{boxes.Length}");
    }
}
"""


def certify(folder):
    (folder / "Guard.csproj").write_text(raster.PROJECT, encoding="utf8")
    (folder / "Guard.cs").write_text(CERT, encoding="utf8")
    raster.run(
        folder,
        [
            "build",
            "Guard.csproj",
            "-c",
            "Release",
            "-o",
            "out",
            "-m:1",
            "-p:UseSharedCompilation=false",
            "--nologo",
        ],
    )
    raster.run(folder, ["out/Guard.dll"])


def combine(folder, baseline):
    ids = np.fromfile(folder / "ids.bin", "<i4").reshape(-1, 3)
    hidden = np.fromfile(folder / "occluded.bin", "u1")
    h.require(
        len(ids) == len(hidden) and (hidden <= 1).all(), "Invalid relief certificate"
    )
    rows = np.unpackbits(baseline.view("u1"), axis=2, bitorder="little")
    i, t, k = ids[hidden == 0].T
    rows[i, t, k] = 1
    return np.packbits(rows, axis=2, bitorder="little").view("<u2")
