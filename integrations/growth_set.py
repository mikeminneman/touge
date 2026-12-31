"""Freeze the shoulder revision. No late additions to the strict view by glob."""

from scipy.spatial import cKDTree

from integrations import growth_blend as blend
from integrations import growth_inset as inset
from integrations import growth_mix as mix
from integrations import growth_review as review
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

OUT = HOME / "v7"
TOLL = "8ba39ece23547bb2d3d741d57e0f2cffe9fd107f29039b43b258abf2012792da"
PINS = {
    "inset": "2d40732dda08bb1cf44711df25383cd44464a014208d574d25305ae5e064f504",
    "inset-held": "bf366c46a19f8aa357bb2967733f38eb731d11baca18ed1b283deb8c2745694d",
}


def generate(output=OUT):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Use private review folder"
    )
    doc = blend.registered(HOME / "v6/ticket.json", inset.colour.TICKET)
    original = review.verified(HOME / "v6", "optional", inset.ALT)
    records = {}
    bank = review.verified(HOME.parent / "growth-limits/tollbank", "tollbank", TOLL)
    xy = mix.positions(bank)
    require(len(xy) == 436, "Wrong station set")
    tree = cKDTree(xy)
    output.mkdir(exist_ok=False, parents=True)
    doc["layers"].append(mix.layer("tollbank", bank, {"hedge": [140, 205]}))
    for key, pin in PINS.items():
        path = review.verified(inset.OUT, key, pin)
        keep = tree.query(mix.positions(path))[0] > 0.2
        dest = output / (key + ".jsonl")
        count = mix.subset(path, dest, keep)
        require(count > 0 and sha(path) == pin, "Unregistered patch source")
        records[key] = {
            "count": count,
            "dropped": int((~keep).sum()),
            "sha256": sha(dest),
        }
        if key == "inset":
            doc["layers"].append(mix.layer(key, dest, {"mat": [45, 70]}))
    opt = output / "optional.jsonl"
    opt.write_bytes(original.read_bytes() + (output / "inset-held.jsonl").read_bytes())
    issue = output / "ticket.json"
    mix.put(issue, doc)
    blend.registered(issue, sha(issue))
    record = {
        "parent": inset.colour.TICKET,
        "tollbank": TOLL,
        "audit": inset.SOURCE,
        "layers": records,
        "strict": sha(issue),
        "review": sha(opt),
        "review_parent": inset.ALT,
    }
    mix.put(output / "review.json", record)
    return record


if __name__ == "__main__":
    print(generate())
