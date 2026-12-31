"""Isolated alternative with common broad panels on both distance models."""

import json

from integrations import sky_canopy_bridge as bridge
from integrations import sky_canopy_transition as switch
from integrations.growth_sites import require

ANCHORS = """
function common(shape,size){
 const pool=sheets(shape);
 const points=[];
 for(const part of pool)for(let j=0;j<24;j+=6)points.push(part.vertices.slice(j,j+3));
 function corner(x,y,z){
   // Use only convex combinations of actual Fine spray corners. Retain a
   // smoother projected edge than the single closest corner provides.
   let u,v,w,a=Infinity,b=Infinity,c=Infinity;
   for(const p of points){
     const d=(x-p[0])**2+(y-p[1])**2+6.25*(z-p[2])**2;
     if(d<a){w=v;c=b;v=u;b=a;u=p;a=d;}
     else if(d<b){w=v;c=b;v=p;b=d;}
     else if(d<c){w=p;c=d;}
   }
   return u.map((q,j)=>.5*q+.3*v[j]+.2*w[j]);
 }
 const pine=shape===19||shape===20;
 const kind=(shape-17)>>1;
 const options=[];
 for(let k=0;k<57;k++){
   const angle=(k*2.39996+shape*.43);
   const radial=.12+.075*(k%5),height=.30+.438*((k%13)/12);
   const width=(.68+.14*Math.cos(k*1.55))*size*(pine?1.19-height*.62:1);
   const rise=(.19+.035*Math.sin(k*.98))*size;
   const c=Math.cos(angle),s=Math.sin(angle);
   const vertices=[];
   for(const f of [-1,1])for(const t of [-1,1]){
     const across=f*width*(1+.078*t);
     const depth=radial+t*(.14+.075*Math.sin(angle*7.3));
     const z=height+t*rise+f*.071*Math.sin(angle*3.61);
     const p=corner(c*depth-s*across,s*depth+c*across,z);
     vertices.push(...p,((k%3)+.5+.489*f)*.25,(kind+.5-.489*t)*.25,
        .735+.235*height+.101*t-.026*f);
   }
   options.push({vertices,indices:[0,1,2,2,1,3]});
 }
 return options;
}
function stacks(shape,selection,far){
  const {size,which}=selection;
  const all=common(shape,size).concat(sheets(shape));
  const source=crown(shape,far?2:1);
  const vertices=source.vertices.slice(0,far?48:72);
  const indices=source.indices.slice(0,far?18:30);
  for(const id of which.slice(0,far?(shape===19||shape===20?14:12):which.length)){
    const n=vertices.length/6;
    vertices.push(...all[id].vertices);
    indices.push(...all[id].indices.map(i=>i+n));
  }
  return {vertices,indices};
}
"""

FIT = ANCHORS + bridge.OPTIMISE.replace(
    "const parts=sheets(s);", "const parts=common(s,config).concat(sheets(s));"
).replace(
    "const target=range===65?paint(canopyFine(s),true):paint(crown(s,2),false);",
    "const target=paint(canopyFine(s),true);",
).replace("const ratio=range===65?1:config;", "const ratio=range===65?1:2;").replace(
    "const pixels=candidates[j];",
    "if((k<(s===19||s===20?14:12)) !== (j<57))continue;const pixels=candidates[j];",
).replace("ratio*.68", "ratio*1.45")

CHECK = ANCHORS + bridge.CHECK.replace(
    "trial=assemble(s,chosen[s-17]);", "trial=stacks(s,chosen[s-17],false);"
).replace(
    "old,trial,crown(s,2)", "old,trial,crown(s,2),stacks(s,chosen[s-17],true)"
).replace("j===1||j===3?", "j===1||j===3||j===5?").replace(
    "j+2:4]", "j+2:4+j]"
).replace("range===65?j===4", "range===65?j>=4")


def check(run, choice, width):
    rows = [json.loads(line) for line in run(CHECK, width, chosen=choice).splitlines()]
    output = {}
    for distance in [65, 172]:
        group = [row[1:] for row in rows if row[0] == distance]
        require(len(group) == 144, "Missing comparison")
        stats = switch.metrics(group, same_mid=False)
        output[distance] = {"summary": stats, "samples": group}
    return output


def explore():
    bridge.HOME.mkdir(parents=True, exist_ok=True)
    run = bridge.studio()
    data = {}
    for size in [0.84, 1, 1.23]:
        order = json.loads(run(FIT, 1048, config=size))
        data[size] = {"order": order}
        for extra in [14, 30, 48]:
            choice = [
                {"size": size, "which": ids[: extra + (14 if i in (2, 3) else 12)]}
                for i, ids in enumerate(order)
            ]
            report = check(run, choice, 1002)
            data[size][extra] = {d: v["summary"] for d, v in report.items()}
            print(
                size,
                extra,
                [
                    [
                        round(v["summary"][key][1], 3)
                        for key in (
                            "mean_iou",
                            "mean_changed_pixels",
                            "mean_area_ratio",
                        )
                    ]
                    for v in report.values()
                ],
                flush=True,
            )
    (bridge.HOME / "span.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    explore()
