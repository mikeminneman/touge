import test from "node:test";
import assert from "node:assert/strict";
import {best,link,prepare,colour,bandRow} from "./growth-atlas.mjs";

function fixture(){
  return {
    id:"skyline-growth-atlas-v1",
    frame:"a4d5ebe7fbf8424ccc68",
    mesh:"6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2",
    ticket:"4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a",
    supplement:"ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a",
    bin:50,length:13596.883,offsets:[0,1,4,8,16,32],
    fields:"timeBinIndex,side,bandIndex,samples,referenceSeen,baseNoReach,strictNoReach,optNoReach,baseNoMask,strictNoMask,optNoMask,baseNoBlade,strictNoBlade,optNoBlade,civilHold,heldSight,noSurvey,heldHollow,heldCut,signalLow,signalMid,signalHigh".split(","),
    rows:Array.from({length:2720},(_,i)=>[Math.floor(i/10),i%10>=5?1:0,i%5,50,20,18,4,2,19,8,7,14,3,1,...Array(8).fill(0)])
  };
}

test("The left band next to the road faces the first band on the right",()=>{
  const {table,n}=prepare(fixture());
  assert.equal(n,272);
  assert.equal(bandRow(0,0),4);
  assert.equal(bandRow(1,0),5);
  assert.deepEqual(table.get(2719).slice(0,3),[271,1,4]);
  assert.equal(colour(0),"rgb(22,103,89)");
  assert.equal(colour(1),"rgb(172,52,33)");
});

test("A blank strip cannot outrank a usable case and the gap measure follows the selection",()=>{
  const [empty,first,last]=fixture().rows;
  empty.fill(0,4);
  first[7]=12;first[13]=0;
  assert.equal(best([empty,first,last],7),first);
  assert.equal(best([empty,first,last],7,true),last);
  assert.equal(best([empty,first,last],13,true),first);
});

test("Driver links keep side, timing and the opt-in thicket setting separate",()=>{
  const from=(row,q)=>new URL(link(row,q),"http://127.0.0.1/").searchParams;
  assert.equal(from([225,0,3],1).get("m"),"11257");
  assert.equal(from([225,0,3],1).get("yaw"),"-34");
  assert.equal(from([225,0,3],1).has("habitat"),false);
  assert.equal(from([225,1,3],2).get("habitat"),"thickets");
  assert.equal(from([225,1,3],2).get("yaw"),"34");
});

test("Refuse shifted frames, incomplete surveys, incompatible columns and impossible counts",()=>{
  for(const corrupt of [d=>d.rows.pop(),d=>d.rows[4]=d.rows[3],d=>d.rows[0][8]=21,d=>d.fields.reverse(),d=>d.ticket="",d=>d.bin=100,d=>d.offsets.pop()]){
    const data=fixture();
    corrupt(data);
    assert.throws(()=>prepare(data));
  }
});
