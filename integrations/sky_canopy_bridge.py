"""Test a sparse set of Fine branchlets at the registered 65–172 m interval."""

import json

import numpy as np

from integrations import sky_canopy as art
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_proof as proof
from integrations import sky_canopy_transition as switch
from integrations.growth_sites import require

HOME = art.HOME / "bridge"
MODULE = """
// Preserve the original LOD1 trunk and use a strict subset of the Fine
// spray corners. Numbering excludes wood and the original foot cards.
function sheets(shape){
  const {vertices:v,indices:ids}=canopyFine(shape);
  const pine=shape===19||shape===20;
  const foot=50+6*(pine?0:3+(shape-17)%2)+4*(shape>=21?7:9);
  const sheets=[];
  for(let i=0;i<ids.length;){
    const first=ids[i];let last=first;
    do{
      last=Math.max(last,ids[i],ids[i+1],ids[i+2]);
      i+=3;
    }while(i<ids.length&&ids[i]<=last);
    if(first<foot||v[first*6+4]>=.75)continue;
    if(last-first!==5&&last-first!==7)throw Error("Unknown branchlet order");
    sheets.push({vertices:[...v.slice(first*6,(first+2)*6),...v.slice((last-1)*6,(last+1)*6)],
                 indices:[0,1,2,2,1,3]});
  }
  return sheets;
}

function trunk(shape){
  const m=crown(shape,1);
  const vertices=m.vertices.slice(0,72),indices=m.indices.slice(0,30);
  if(vertices[4]<.75||Math.max(...indices)!==11)throw Error("Unknown LOD1 trunk");
  return {vertices,indices};
}

function assemble(shape,which){
  const parts=sheets(shape);
  const {vertices,indices}=trunk(shape);
  for(const j of which){
    const offset=vertices.length/6;
    vertices.push(...parts[j].vertices);
    indices.push(...parts[j].indices.map(i=>i+offset));
  }
  return {vertices,indices};
}
"""

# Fit only on the directions halfway between validation headings. Branchlets
# are scored by unique silhouette coverage, discounting the overlap between
# chosen strips. The ranking is independent of packet coordinates and routes.
OPTIMISE = """
const ranking=[];
for(const [s,r,height] of dimensions){
 const parts=sheets(s);
 const candidates=parts.map(()=>[]);
 const weight=new Map();
 const covered=new Set();
 let offset=0;
 for(const range of [65,172])for(let angle=15;angle<360;angle+=30){
   const a=angle*Math.PI/180,c=Math.cos(a),d=Math.sin(a);
   const paint=({vertices:v,indices:faces},fine)=>{
    const projected=[];
    visible=new Set();
    for(let i=0;i<v.length;i+=6){
      const depth=range+r*(v[i]*d+v[i+1]*c);
      const x=(w-1)*.5+focal*r*(v[i]*c-v[i+1]*d)/depth;
      const y=h-44-focal*(height*v[i+2]-1.4)/depth;
      projected.push([x,y,depth,v[i+3],v[i+4],1,0,0]);
    }
    for(let k=0;k<faces.length;k+=3)triangle(
      projected[faces[k]],projected[faces[k+1]],projected[faces[k+2]],fine?100100:100);
    return visible;
   };
   for(const p of paint(trunk(s),true))covered.add(offset+p);
   const target=range===65?paint(canopyFine(s),true):paint(crown(s,2),false);
   const ratio=range===65?1:config;
   parts.forEach((sheet,j)=>{
    for(const p of paint(sheet,true)){
      weight.set(offset+p,target.has(p)?ratio:-ratio*.68);
      candidates[j].push(offset+p);
    }
   });
   offset+=w*h*7;
 }
 // Greedy marginal gains. Keep deterministic ordering when scores tie.
 const choices=[];
 for(let k=0;k<Math.min(82,parts.length);k++){
   let best=-Infinity,winner=-1;
   for(let j=0;j<candidates.length;j++){
     const pixels=candidates[j];
     if(!pixels)continue;
     let score=0;for(const p of pixels)if(!covered.has(p))score+=weight.get(p);
     if(score>best){best=score;winner=j;}
   }
   choices.push(winner);
   for(const p of candidates[winner])covered.add(p);
   candidates[winner]=null;
 }
 ranking.push(choices);
}
console.log(JSON.stringify(ranking));
"""

CHECK = """
for(const [s,r,height] of dimensions){
 const old=crown(s,1),trial=assemble(s,chosen[s-17]);
 const models=[crown(s,0),canopyFine(s),old,trial,crown(s,2)];
 for(const range of [65,172])for(let angle=0;angle<360;angle+=30){
  const a=angle*Math.PI/180,c=Math.cos(a),d=Math.sin(a);
  const masks=models.map(({vertices:v,indices:faces},j)=>{
   if(range===65?j===4:j<2)return null;
   const projected=[];
   visible=new Set();
   for(let i=0;i<v.length;i+=6){
    const depth=range+r*(v[i]*d+v[i+1]*c);
    const x=(w-1)*.5+focal*r*(v[i]*c-v[i+1]*d)/depth;
    const y=h-44-focal*(height*v[i+2]-1.4)/depth;
    if(x<1||x>w-2||y<1||y>h-2)throw Error("Truncated mask");
    projected.push([x,y,depth,v[i+3],v[i+4],1,0,0]);
   }
   for(let k=0;k<faces.length;k+=3)triangle(
    projected[faces[k]],projected[faces[k+1]],projected[faces[k+2]],j===1||j===3?100100:100);
   return visible;
  });
  for(let j=0;j<2;j++){
   const x=masks[range===65?j:j+2],y=masks[range===65?j+2:4];
   let common=0;
   for(const p of y)if(x.has(p))common++;
   console.log(JSON.stringify([range,s,angle,j,x.size,y.size,common]));
  }
 }
}
"""


def studio():
    _, _, rows, _, base, _ = proof.assets()
    _, trial = fine.kit(base)
    renderer, alpha, _ = fine.sampler(base, trial)
    shape = art.shapes(rows)
    dimensions = [
        [s] + [float(np.median(rows[key][shape == s])) for key in ("radius", "height")]
        for s in art.SHAPES
    ]
    triangle = renderer[
        renderer.index("const sizes=") : renderer.index("function screen")
    ]
    trigger = "if(mask[lookup]<86)continue;"
    require(triangle.count(trigger) == 1, "Changed alpha protocol")
    js = (
        switch.PROJECT
        + MODULE
        + "\nlet visible;const {config,chosen}=JSON.parse(raw.subarray(0,pos));\n"
        + triangle.replace(trigger, trigger + "visible.add(k);continue;")
    )

    def run(program, width, config=None, chosen=None):
        meta = {
            "dimensions": dimensions,
            "config": config,
            "width": width,
            "chosen": chosen,
        }
        return art.node(js + program, json.dumps(meta).encode() + b"\n" + alpha)

    return run


def evaluate(run, chosen, width):
    full = [json.loads(line) for line in run(CHECK, width, chosen=chosen).splitlines()]
    output = {}
    for distance in [65, 172]:
        group = [line[1:] for line in full if line[0] == distance]
        require(len(group) == 144, "Missing comparison")
        stats = switch.metrics(group, same_mid=distance == 172)
        output[distance] = {"summary": stats, "samples": group}
    return output


def explore():
    HOME.mkdir(parents=True, exist_ok=True)
    run = studio()
    results = {}
    for factor in [0, 1.5, 5]:
        rank = json.loads(run(OPTIMISE, 1078, config=factor))
        results[factor] = {"order": rank}
        for n in [38, 50, 60, 72]:
            choice = [r[:n] for r in rank]
            res = evaluate(run, choice, 1002)
            results[factor][n] = {d: v["summary"] for d, v in res.items()}
            print(
                factor,
                n,
                [
                    [
                        round(v["summary"][key][1], 3)
                        for key in (
                            "mean_iou",
                            "mean_changed_pixels",
                            "mean_area_ratio",
                        )
                    ]
                    for v in res.values()
                ],
                flush=True,
            )
    (HOME / "trials.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    explore()
