// Private crest diagnosis. Reuse the vegetation artist's Build 43 water check.
// Run after python -m integrations.lakeside_lip. No stage or review writes.
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {strict as assert} from "node:assert";
import {sweep} from "./brush_lake.mjs";

const raw=readFileSync(".work/skyline/art/ashihill/roots.json");
assert.equal(createHash("sha256").update(raw).digest("hex"),
  "81aa971b735217034f476e872fc7cc2cf08a683d343666539c2612883ae848c8");
const source=JSON.parse(raw);
const result=sweep({
  archive:43,frame:"a4d5ebe7fbf8424ccc68",preview:source.stage,
  rows:source.rows.map(({root,radius,height},i)=>[...root,radius,height,1,i,"scrub"])
});
console.log(JSON.stringify(result));
