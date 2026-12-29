"""Stage the joint Skyline toll option on a fresh, prepared Build 43 job.

The island pavement, Hakone wing, station meshes and shaped exit cap form
one selection. A preview of any one layer cannot enable a native build.
"""

import hashlib
import json
import os
from pathlib import Path

from integrations import toll_paving
from integrations import toll_paving_native as paving
from integrations import toll_stations_native as stations
from integrations import toll_wing as wing
from integrations.toll_wing_recipe import MODEL_SHA256
from touge.acr import _require
from touge.project import sha


def _checked(path, expected):
    _require(
        path.is_file() and path.resolve() == path and sha(path) == expected,
        f"Unregistered toll input {path.name}",
    )


def _validate(prepared, info):
    root = prepared / "render"
    _require(
        info["model_sha256"] == MODEL_SHA256
        and info["triangles"] == 20628
        and info["removed"] == 584
        and info["delta"] == 20228
        and info["kerb_removed"] == 40
        and info["kerb_added"] == 224
        and info["kerb"]["before"] == 3153
        and info["kerb"]["after"] == 3337
        and info["kerb"]["collision_changed"] is False
        and info["collision_changed"] is False,
        "Expected both stations and the shaped Hakone exit cap",
    )
    _checked(root / paving.MANIFEST, toll_paving.REVIEW_SHA256)
    _checked(root / wing.MANIFEST, wing.SHA256)
    _checked(root / stations.BINARY, info["binary_sha256"])
    _checked(root / stations.TILE, info["texture_sha256"])
    surface = json.loads((root / paving.MANIFEST).read_bytes())
    _require(
        surface["frame"] == info["frame"]
        and surface["inputs"]["stage.json"] == info["stage_sha256"]
        and surface["inputs"]["collision.glb"] == info["collision_sha256"],
        "Toll stations and pavement have different parents",
    )
    for name, digest in surface["inputs"].items():
        _checked(prepared / name, digest)


def read(prepared: Path, station_sha256: str):
    """Check the staged evidence against the digest captured at preparation."""
    prepared = prepared.absolute()
    path = prepared / "render" / stations.MANIFEST
    _checked(path, station_sha256)
    info = json.loads(path.read_bytes())
    _validate(prepared, info)
    return {**info, "sha256": station_sha256}


def prepare(prepared: Path, skyline: Path):
    """Generate the reviewed sidecars. Never replace an existing job's files."""
    prepared = prepared.absolute()
    root = prepared / "render"
    job = prepared.parent.parent
    outputs = (*stations.FILES, paving.MANIFEST, wing.MANIFEST)
    _require(
        prepared.parent.name == "ir"
        and root.is_dir()
        and root.resolve() == root
        and not os.path.lexists(job / "paths.json")
        and not any(os.path.lexists(root / name) for name in outputs),
        "Toll integration requires a fresh private job",
    )
    site = skyline.absolute()
    preview, models = site / "history/b43", site / "toll-models"
    _checked(models / "index.json", MODEL_SHA256)
    prior = site / "toll-paving.json"
    _checked(prior, toll_paving.REVIEW_SHA256)
    baseline = prior.read_bytes()
    extension = wing.generate(prepared, preview, models)
    _require(
        hashlib.sha256(extension).hexdigest() == wing.SHA256,
        "Unknown Hakone wing",
    )
    info = stations.prepare(prepared, preview, models)
    for name, payload in ((paving.MANIFEST, baseline), (wing.MANIFEST, extension)):
        with (root / name).open("xb") as stream:
            stream.write(payload)
    verified = read(prepared, info["sha256"])
    _require(
        stations.compact(verified) == stations.compact(info),
        "Station receipt disagrees with generated geometry",
    )
    return verified


_FIND = "var edges = RoadEdges.Find(ir, cfg, opt, road, terrain, linings, ends);"
_CONTACT = """// Keep the measured road boundary independent of the apron material.
        // This temporary adjacency view is never submitted for drawing or physics.
        ProcMesh.Section TollContacts()
        {
            var contact = new ProcMesh.Section();
            contact.Pos.AddRange(terrain.Pos);
            contact.Idx.AddRange(terrain.Idx);
            contact.Nrm.AddRange(terrain.Nrm);
            var prim = glb.Primitives().Single(x => x.Material == "GRS+");
            foreach (var pair in tollInfo["surface"]!.AsArray())
                for (int q = pair![0]!.GetValue<int>(); q < pair[1]!.GetValue<int>(); q++)
                {
                    int first = contact.Pos.Count;
                    for (int j = 0; j < 3; j++)
                    {
                        var v = prim.Indices[3*q+j] * 3;
                        var p = pl.ToPhysics(prim.Positions[v], prim.Positions[v+1], prim.Positions[v+2]);
                        contact.Pos.Add(PhysToUe(p.X, p.Y, p.Z));
                        contact.Nrm.Add(Vector3.Zero);
                    }
                    AddTri(contact, first, first+1, first+2);
                }
            if (terrain.Idx.Count != 3*848016 || contact.Idx.Count != 3*(848016 + 14121))
                throw new InvalidDataException("Unexpected toll road contacts");
            return contact;
        }
        var edges = RoadEdges.Find(ir, cfg, opt, road, TollContacts(), linings, ends);"""


def _contacts(text):
    _require(
        text.count(_FIND) == 1 and "TollContacts(" not in text,
        "Unexpected toll contact lookup",
    )
    return text.replace(_FIND, _CONTACT)


def adapt(text, prepared, station_sha256):
    """Apply the two pavement passes and the station strip replacement together."""
    info = read(prepared, station_sha256)
    result = _contacts(stations.adapt(wing.adapt(paving.adapt(text)), info))
    stations.verify_source(result, info)
    wing.verify_source(result)
    return result


def verify(visual, prepared, station_sha256):
    """Verify the terminal receipts, keeping the original report intact."""
    info = read(prepared, station_sha256)
    wing.verify(visual)
    return stations.verify(visual, info)
