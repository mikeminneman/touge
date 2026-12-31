"""CPU silhouette estimate against a frozen V3 control, with no renderer changes.

Compare actual authored card triangles and stem shapes as opaque geometry.
Skip alpha holes, lighting, shadows, non-stock low cards and atmospheric effects.
Counts are a screen-space diagnostic, never a claim about in-game pixel coverage.
"""

import argparse
import json
import subprocess
from pathlib import Path

from integrations import growth_hills_close as close
from integrations import growth_hills_data as g
from integrations import growth_hills_gaps as gaps
from scripts import growth_view
from scripts.ground_survey import require
from touge.project import sha

SIM = (
    gaps.SCENE
    + r"""
import {species,crown} from "./site/growth-crown.mjs";
import {plantShapes} from "./site/growth-plants.mjs";
import {visibleRoot} from "./site/growth-model.mjs";
const W=640,H=360;
const plain=plantShapes(Array(8).fill([]));
const family=new Map();
function mesh(model,lod,seed){
  if(model<10)return plain[model===8||model===9?8:9][lod];
  const n=species(model,seed);
  if(!family.has(n*3+lod))family.set(n*3+lod,crown(n,lod));
  return family.get(n*3+lod);
}
function render(view,items,depth,id,layer){
 const {eye,right,up,forward,tx,ty}=view;
 for(const [x,y,z,r,h,seed,model,kind] of items){
  const a=x-eye[0],b=y-eye[1],c=z-eye[2];
  const range=Math.hypot(a,b,c),tree=kind===2;
  if(range>(tree?600:kind===1?200:132.5)||!visibleRoot(view,a,b,c,Math.hypot(r,h)))continue;
  const lod=tree?(range<65?0:range<172?1:2):(range<16?0:range<45?1:2);
  const {vertices,indices}=mesh(model,lod,seed);
  const buf=[];
  const sn=Math.sin(6.283185*seed)*r,cs=Math.cos(6.283185*seed)*r;
  for(let k=0;k<vertices.length;k+=6){
    const dx=a+sn*vertices[k]-cs*vertices[k+1],dy=b+cs*vertices[k]+sn*vertices[k+1],dz=c+h*vertices[k+2];
    const dot=v=>v[0]*dx+v[1]*dy+v[2]*dz;
    const w=dot(forward);
    buf.push([W*.5*(1+dot(right)/(w*tx))-.5,H*.5*(1-dot(up)/(w*ty))-.5,1/w]);
  }
  for(let k=0;k<indices.length;k+=3){
   const [x0,y0,w0]=buf[indices[k]],[x1,y1,w1]=buf[indices[k+1]],[x2,y2,w2]=buf[indices[k+2]];
   if(Math.min(w0,w1,w2)<=0||Math.max(w0,w1,w2)>8)continue;
   const dx=x1-x0,dy=y1-y0,ex=x2-x0,ey=y2-y0;
   const det=dx*ey-dy*ex;
   if(Math.abs(det)<1e-7)continue;
   const l=Math.max(0,Math.ceil(Math.min(x0,x1,x2))),r=Math.min(W-1,Math.floor(Math.max(x0,x1,x2)));
   const t=Math.max(0,Math.ceil(Math.min(y0,y1,y2))),b=Math.min(H-1,Math.floor(Math.max(y0,y1,y2)));
   for(let j=t;j<=b;j++)for(let i=l;i<=r;i++){
    const p=((i-x0)*ey-(j-y0)*ex)/det,q=(dx*(j-y0)-dy*(i-x0))/det;
    if(p<0||q<0||p+q>1)continue;
    const w=w0+(w1-w0)*p+(w2-w0)*q;
    const u=j*W+i;
    if(w>depth[u]){depth[u]=w;id[u]=layer;}
   }
  }
 }
}
const layers=points.map(([path,hash])=>JSON.parse(checked(path,hash)));
const answer=[];
for(const [i,[label,m,yaw,pitch]] of stations.entries()){
 const view=viewpoint(drive,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
 const {eye,forward,right,up,tx,ty}=view;
 const depth=new Float64Array(W*H),id=new Uint8Array(W*H);
 render(view,layers[0],depth,id,1);
 const baseline=depth.slice();
 for(let j=1;j<layers.length;j++)render(view,layers[j],depth,id,j+1);
 const counts=layers.map(()=>({visible:0,open:0,sky:0,lake:0,columns:new Set(),bands:[0,0,0,0]}));
 for(let pixel=0;pixel<id.length;pixel++){
  if(id[pixel]<2)continue;
  const x=pixel%W,y=Math.floor(pixel/W);
  const u=tx*((x+.5)*2/W-1),v=ty*(1-(y+.5)*2/H);
  const ray=forward.map((q,j)=>q+u*right[j]+v*up[j]);
  const length=Math.hypot(...ray);
  const dir=ray.map(d=>d/length);
  const limit=length/depth[pixel];
  let far=45000,layer="";
  for(const [name,hit] of blocks){
   const t=hit(eye,dir,far);
   if(t<far){far=t;layer=name;}
   if(far<=limit)break;
  }
  if(far<=limit)continue;
  const item=counts[id[pixel]-1];
  item.visible++;item.bands[Math.floor(x*4/W)]++;
  if(baseline[pixel]*far>=length)continue;
  item.open++;
  if(layer===""){item.sky++;item.columns.add(x);}
  if(layer==="touge_lake")item.lake++;
 }
 for(const item of counts)item.columns=item.columns.size;
 answer.push({i,label,changes:counts.slice(1)});
}
console.log(JSON.stringify(answer));
"""
)


def stock(rows):
    for r in rows:
        if not r[1].startswith("acrmg_decor_") or r[13] < 0.7:
            continue
        x, y, z, _, _, _, _, _, _, _, radius, height, model, kind, seed = (
            growth_view.INSTANCE.unpack(growth_view.encode_patch(r))
        )
        yield (x, y, z, radius, height, seed / 4294967296, model, kind)


def base():
    yield from stock(growth_view.control_rows())
    for f in g.ar.pinned(close.AGGREGATE, close.AGG_PIN)["files"]:
        path = Path(f["source"])
        require(sha(path) == f["sha256"], "Earlier mixture changed")
        with path.open(encoding="utf8") as stream:
            yield from stock(json.loads(row) for row in stream if "acrmg_decor_" in row)


def packet(file, rows):
    with file.open("x", encoding="utf8") as out:
        json.dump(list(rows), out, allow_nan=False, separators=(",", ":"))
    return str(file), sha(file)


def compare(folder, files):
    dest = folder.resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "New depth study required",
    )
    dest.mkdir(parents=True)
    packets = [packet(dest / "control.json", base())]
    for i, file in enumerate(files):
        with file.open(encoding="utf8") as stream:
            packets.append(
                packet(dest / f"set{i}.json", stock(map(json.loads, stream)))
            )
    _, _, _, drive, _, _ = g.ar.bind()
    data = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "control": gaps.review.POSES,
        "points": packets,
    }
    modules = ["growth-crown.mjs", "growth-plants.mjs", "growth-model.mjs"]

    def pins():
        return {key: sha(Path("site") / key) for key in modules}

    version = pins()
    out = subprocess.run(
        ["node", "--input-type=module", "-e", SIM],
        input=json.dumps(data),
        stdout=subprocess.PIPE,
        check=True,
        text=True,
    )
    require(version == pins(), "Plant proxies changed during the review")
    runs = json.loads(out.stdout)
    with (dest / "counts.json").open("x", encoding="utf8") as report:
        json.dump(
            {"size": [640, 360], "inputs": packets, "versions": version, "poses": runs},
            report,
            indent=2,
        )
    for row in runs:
        print(
            row["i"],
            row["label"],
            [
                (r["visible"], r["open"], r["columns"], r["lake"])
                for r in row["changes"]
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    compare(args.folder, args.files)
