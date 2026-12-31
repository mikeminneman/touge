"""Rebuild the optional distance module in the private study and audit its exports."""

import json
from pathlib import Path

from integrations import sky_canopy as art
from integrations import sky_canopy_bins as bins
from integrations import sky_canopy_bridge as bridge
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_span as span
from integrations import sky_canopy_trim as trim
from integrations.growth_sites import require

INTRO = """// Common branchlets carry the silhouette across both handoffs.
// Reproduce with integrations.sky_canopy_register in the private study.
import {crown} from "./growth-crown.mjs";
import {canopyFine,canopyFineIndex} from "./sky-canopy-fine.mjs";
export {canopyAtlas} from "./sky-canopy-fine.mjs";
"""

EXPORT = """
export function canopyTrim(shape,lod=0){
  if(!Number.isInteger(shape)||shape<17||shape>22||!Number.isInteger(lod)||lod<0||lod>2){
    throw RangeError("Unknown tree family or level");
  }
  if(lod===0)return canopyFine(shape);
  return stacks(shape,{size:.74,which:groups[shape-17]},lod===2);
}

export function canopyTrimIndex(index,file,row){
  if(!Number.isInteger(index)||index<51||index>68)return -1;
  const lod=index%3;
  const base=canopyFineIndex(index-lod,file,row);
  return base<0?-1:base+lod*6;
}
"""


def module(choices):
    require(
        len(choices) == 6 and all(c["size"] == 0.74 for c in choices),
        "Wrong trim parameters",
    )
    order = "\n".join(
        "  " + json.dumps(c["which"], separators=(",", ":")) + "," for c in choices
    )
    return (
        INTRO
        + bridge.MODULE.split("function trunk")[0].replace(
            "Preserve the original LOD1 trunk", "Preserve both original distant trunks"
        )
        + span.ANCHORS
        + "\nconst groups=[\n"
        + order
        + "\n];\n"
        + EXPORT
    )


def binding_check():
    doc, packets, rows = art.registry()
    drive = art.guard.packet(doc["drive"])
    seen = json.loads(art.kit.checked(fine.FOLDER / "rows.json", fine.LEDGER))
    header = {
        "packets": packets,
        "ranges": doc["proposal"]["ranges"],
        "bytes": len(drive),
        "rows": seen,
    }
    js = bins.PROBE.replace(
        'import {canopyIndex} from "./site/sky-canopy.mjs";',
        'import {canopyTrimIndex as canopyIndex} from "./site/sky-canopy-trim.mjs";\nconst hits=Array(18).fill(0);',
    )
    js = js.replace(
        "makeBins(ranges,null,false,canopyIndex)",
        "makeBins(ranges,null,false,canopyIndex,true)",
    )
    js = (
        js[: js.index(" const cells=tiles.filter")]
        + " const cells=tiles;\n"
        + js[js.index(" for(const [cast,natural]") :]
    )
    js = js.replace("new Uint32Array(87)", "new Uint32Array(99)")
    js = js.replace("b<=66&&b%3===0", "b<=68").replace(
        "81+b/3-17", "81+Math.floor((b-51)/3)+6*(b%3)"
    )
    js = js.replace(
        "if(close)near++;", "if(close)near++;if(which!==b)hits[which-81]++;"
    )
    js = js.replace("near,switches", "hits,eligible:near,switches")
    result = json.loads(
        art.node(js, json.dumps(header).encode() + b"\n" + drive + rows.tobytes())
    )
    require(
        result["cameras"] == 562
        and result["roots"] == 52761
        and min(result["hits"]) > 0
        and sum(result["hits"]) == result["switches"],
        "Missing mixed level",
    )
    (trim.HOME / "bins.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    return result


def reproduce():
    base = json.loads((trim.HOME / "proof.json").read_text())
    require(not any(v["additional"] for v in base["checks"]), "Unsuitable selection")
    script = module(base["choices"]).encode()
    (trim.HOME / "sky-canopy-trim.mjs").write_bytes(script)
    print(art.kit.sha(script))
    registered = Path("site/sky-canopy-trim.mjs")
    if registered.exists():
        require(registered.read_bytes() == script, "Trim source drift")
        print(binding_check())


if __name__ == "__main__":
    reproduce()
