"""Optional final toll finish for a disposable export after the gutter extension.

The caller stages the already reviewed mask in render/ and passes the temporary
builder text through adapt. This module never changes a file or runs the builder.
"""

from integrations import apron, gutter_extension, tapered_median, toll_paving
from touge.acr import _require

LAYER = "touge_toll_paving"
MANIFEST = LAYER + ".json"
GROUND = 862_687
APRON = 56_218
MOVED = 14_121
COUNTS = {
    "input_ground": GROUND,
    "input_apron": APRON,
    "output_ground": GROUND - MOVED,
    "output_apron": APRON + MOVED,
    "moved": MOVED,
}

# Observe each upstream selection before the last assignment. Earlier material
# receipts still describe their own pass. The final receipt counts actual indices.
LOAD = "var glb = new Glb(extraGround);"
CHOOSE = "else target = pave ? apron : originalTarget;"
COUNT = "int islandRemaining = terrain.Idx.Count / 3;"
END = 'r["touge_gutter_extension"]!["checked_after_wrap"] = true;'


def adapt(text):
    """Return source for the approved parent only, leaving upstream guards intact."""
    start = f'''var tollFile = Path.Combine(ir.Dir, "render", "{MANIFEST}");
        var tollBytes = File.ReadAllBytes(tollFile);
        if (Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(tollBytes)) != "{toll_paving.REVIEW_SHA256}")
            throw new InvalidDataException("Wrong toll pavement review");
        var tollInfo = JsonNode.Parse(tollBytes)!;
        var tollInputs = tollInfo["inputs"]!;
        if (ApronHash(extraGround) != tollInputs["{toll_paving.SURFACE}"]!.GetValue<string>() ||
            ApronHash(Path.Combine(ir.Dir, "stage.json")) != tollInputs["stage.json"]!.GetValue<string>() ||
            ApronHash(Path.Combine(ir.Dir, "collision.glb")) != tollInputs["collision.glb"]!.GetValue<string>())
            throw new InvalidDataException("Changed toll surface");
        var tollFaces = new HashSet<int>();
        foreach (var pair in tollInfo["surface"]!.AsArray())
            for (int q = pair![0]!.GetValue<int>(); q < pair[1]!.GetValue<int>(); q++)
                if (!tollFaces.Add(q)) throw new InvalidDataException("Repeated toll ID");
        if (tollFaces.Count != {MOVED}) throw new InvalidDataException("Incomplete toll mask");
        int islandRemaining = 0, tollPriorApron = 0, tollMoved = 0;
        '''
    choose = """
                    if (target == terrain) islandRemaining++;
                    if (target == apron) tollPriorApron++;
                    if (tollFaces.Remove(t / 3))
                    {
                        if (pave || originalTarget != terrain || target != terrain || map != originalMap)
                            throw new InvalidDataException("Toll pavement outside bare ground");
                        map = apronMap;
                        target = apron;
                        tollMoved++;
                    }"""
    count = f'''if (tollFaces.Count != 0 || tollMoved != {MOVED} ||
            islandRemaining != {GROUND} || tollPriorApron != {APRON} ||
            terrain.Idx.Count != 3 * (islandRemaining - tollMoved) ||
            apron.Idx.Count != 3 * (tollPriorApron + tollMoved) || apron.Collision)
            throw new InvalidDataException("Unexpected toll surface counts");
        var tollCorners = apron.Idx.Select(q => apron.Pos[(int)q]).ToArray();
        r["{LAYER}"] = new JsonObject
        {{
            ["sha256"] = "{toll_paving.REVIEW_SHA256}", ["collision_changed"] = false,
            ["input_ground"] = islandRemaining, ["output_ground"] = terrain.Idx.Count / 3,
            ["input_apron"] = tollPriorApron, ["output_apron"] = apron.Idx.Count / 3,
            ["moved"] = tollMoved
        }};'''
    finish = f'''
        int tollSlot = sections.IndexOf(apron);
        if (tollSlot < 0 || sections.LastIndexOf(apron) != tollSlot ||
            sectionNames[tollSlot]!.GetValue<string>() != "{apron.SECTION}" ||
            apron.Collision || !tollCorners.SequenceEqual(apron.Idx.Select(q => apron.Pos[(int)q])))
            throw new InvalidDataException("Toll apron changed after cutting or wrap");
        r["{LAYER}"]!["checked_after_wrap"] = true;'''
    gate = f"if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {APRON})"
    _require(
        LAYER not in text
        and text.find(LOAD)
        < text.find(CHOOSE)
        < text.find(COUNT)
        < text.find(gate)
        < text.find(END)
        and f"if (islandRemaining != {GROUND})" in text,
        "Expected registered final gutter and apron passes",
    )
    changes = [
        (LOAD, start + LOAD),
        (CHOOSE, CHOOSE + choose),
        (COUNT, count),
        (gate, gate.replace("apron.Idx.Count / 3", "tollPriorApron")),
        (END, END + finish),
    ]
    # Cost, paint and kerb checks use the actual upstream selection count.
    for row in (
        '["output_apron"] = apron.Idx.Count / 3 - 1406,',
        '["input_apron"] = 54812, ["output_apron"] = apron.Idx.Count / 3',
        'r["touge_apron_triangles"] = apron.Idx.Count / 3 + approach.Idx.Count / 3 - 3322 - 1406;',
    ):
        changes.append((row, row.replace("apron.Idx.Count / 3", "tollPriorApron")))
    for old, new in changes:
        _require(text.count(old) == 1, "Missing or repeated toll pavement hook")
        text = text.replace(old, new)
    return text


def verify(visual):
    """Require a terminal receipt in addition to the parent and physical checks."""
    row = visual.get(LAYER, {})
    sections = visual.get("sections", [])
    materials = visual.get("materials", [])
    _require(
        row.get("sha256") == toll_paving.REVIEW_SHA256
        and row.get("collision_changed") is False
        and row.get("checked_after_wrap") is True
        and all(row.get(k) == v for k, v in COUNTS.items())
        and visual.get(gutter_extension.LAYER, {}).get("output_ground") == GROUND
        and visual.get(tapered_median.LAYER, {}).get("output_apron") == APRON
        and len(sections) == len(materials)
        and sections.count(apron.SECTION) == 1
        and materials[sections.index(apron.SECTION)] == "MI_touge_apron",
        "Missing or changed toll pavement receipt",
    )
