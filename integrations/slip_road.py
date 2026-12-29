"""Display-only access roads at pre-reviewed junctions. Preserve all earlier choices."""

import hashlib
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import (
    apron,
    apron_edges,
    apron_review,
    landing_mobile,
    restore_landing,
)
from integrations import branch_apron as branch
from touge import aprons, project, survey, terrain_ir
from touge.acr import _require

ACCEPT = ("survey", "grade", "raised", "amber")
ROLES = ACCEPT + ("disagree", "rim", "hold", "detached")
WARNING = (
    "Paving appearance only. Mobile coverage is partial. Grade, raised returns and amber paint "
    "remain reviewed exceptions. Preserve disagreements and the existing tyre surface."
)


def _lf(file):
    return hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _registered(stage, folder=None):
    parent, key, origin, at, axes, _, _, kerb, supports = branch._registered(
        stage, folder
    )
    root = apron.ROOT / "routes"
    name = stage["id"]
    source = root / (name + ".slip.toml")
    cfg = aprons.read(source)
    _require(
        all(cfg[k] == parent[k] for k in ("stage", "area", "station_m", "frame"))
        and cfg["branch_lf_sha256"] == _lf(root / (name + ".branch.toml"))
        and cfg["landing_lf_sha256"] == _lf(root / (name + ".landing.toml"))
        and [s["name"] for s in cfg["section"]] == ["spur", "continuation"]
        and cfg["credit"].strip()
        and cfg["mms"],
        "Unregistered access road",
    )
    return cfg, project.sha(source), key, origin, at, axes, kerb, supports


def _labels(cfg, status, low, rim, mobile):
    """Only explicitly reviewed triangles may override an automatic rejection."""
    n = cfg["candidates"]
    _require(
        len(status) == len(mobile) == len(low) == len(rim) == n
        and apron_review._hash(status.astype("S24")) == cfg["surface_sha256"]
        and apron_review._hash(mobile.astype("u1")) == cfg["mobile_sha256"]
        and (mobile == 1).sum() == cfg["mobile_support"]
        and np.flatnonzero(mobile == 2).tolist() == cfg["disagree"],
        "Access evidence changed",
    )
    labels = np.where(status == "supported", "survey", "hold").astype("U12")
    for role, flag in (
        ("grade", "steep"),
        ("raised", "raised"),
        ("amber", "ortho_reject"),
    ):
        ids = np.array(cfg[role])
        if ids.size == 0:
            continue
        _require(
            ids.ndim == 1
            and ids.dtype.kind in "iu"
            and np.all(np.diff(ids.astype("i8")) > 0)
            and ids[0] >= 0
            and ids[-1] < n,
            "Bad exception list",
        )
        _require(
            (status[ids] == flag).all()
            and not rim[ids].any()
            and (
                (mobile[ids] == 1).all()
                if role != "amber"
                else (mobile[ids] == 0).all()
            )
            and (role == "grade" or low[ids].all()),
            "Unsupported paving exception",
        )
        labels[ids] = role
    labels[rim] = "rim"
    labels[mobile == 2] = "disagree"
    return labels


def _decide(cfg, status, low, rim, mobile, polys, candidates, faces, paved):
    labels = _labels(cfg, status, low, rim, mobile)
    selected = np.flatnonzero(np.isin(labels, ACCEPT))
    keep = branch._linked(faces, paved, candidates[selected])
    labels[selected[~keep]] = "detached"
    hit = selected[keep]
    _require(
        len(hit) > 0
        and apron_review._hash(labels.astype("S12")) == cfg["roles_sha256"],
        "Access decisions changed",
    )
    area = sh.coverage_union_all(polys[hit])
    _require(
        area.is_valid and area.geom_type == "Polygon" and not len(area.interiors),
        "Disconnected access paving or hole",
    )
    groups = {}
    for role in ROLES:
        subset = labels == role
        groups[role] = {
            "faces": candidates[subset].tolist(),
            "m2": float(sh.area(polys[subset]).sum()),
            "flags": dict(Counter(status[subset].tolist())),
            "mobile_supported": int(np.sum(mobile[subset] == 1)),
        }
    return candidates[hit], groups, labels


def _features(name, groups, pts, faces, origin, area):
    for role, row in groups.items():
        if not row["faces"]:
            continue
        xy = pts[faces[row["faces"]]][:, :, [0, 2]].astype(float) * [1, -1] + origin
        shape = sh.coverage_union_all(sh.polygons(xy))
        yield {
            "type": "Feature",
            "geometry": sh.geometry.mapping(
                sh.transform(shape, survey.INV.transform, interleaved=False)
            ),
            "properties": {
                "area": area,
                "role": f"access_{name}_{role}",
                "display_paving": role in ACCEPT,
                "m2": row["m2"],
                "mobile_supported": row["mobile_supported"],
            },
        }


def prepare(stage_dir, folder, info):
    """Apply the two passes successively and freeze every accepted or declined candidate."""
    stage_dir, folder = Path(stage_dir), Path(folder)
    stage = branch._read(stage_dir / "stage.json")
    render = stage_dir / "render"
    layer = render / apron.LAYER
    source = render / apron.SURFACE
    file = layer.with_suffix(".json")
    saved = branch._read(file)
    cfg, digest, parent, origin, at, axes, kerb, supports = _registered(stage, folder)
    _require(
        "slip_review" not in saved
        and "branch_review" in saved
        and saved["branch_review"]["settings_sha256"] == parent
        and info == {**saved, "sha256": project.sha(file)}
        and project.sha(source) == saved["refined_sha256"]
        and not (render / "touge_gutter.json").exists()
        and all(
            project.sha(layer.with_suffix(k)) == h for k, h in saved["outputs"].items()
        ),
        "Access roads need the intact branch before gutter preparation",
    )
    apron_edges.verify(saved)
    points, faces, original = apron.read_surface(stage_dir)
    prior = saved["branch_review"]["groups"]
    rejected = [i for k in branch.ROLES[4:] for i in prior[k]["faces"]]
    locked = np.r_[original, np.array(rejected, dtype=int)]
    paved = original
    v, f, repair = restore_landing.repair(stage_dir, points, faces, locked)
    _require(repair["source_lf_sha256"] == cfg["landing_lf_sha256"], "Stale repair")
    road = apron.surface(stage_dir, stage)[2]
    mobile = landing_mobile.surface(folder, cfg, at * [1, -1] + origin, axes * [1, -1])
    regions = branch._read(layer.with_suffix(".geojson"))
    # The continuation also uses the adjoining mobile sheet.
    regions["attribution"] = cfg["credit"]
    sections = []
    with TemporaryDirectory(dir=render) as tmp:
        root = Path(tmp)
        for s in cfg["section"]:
            region = sh.Polygon(s["boundary_uv"])
            _require(region.is_valid and region.area > 0, "Invalid access envelope")
            before = len(v)
            v, f, rows, drift = branch._refine(v, f, locked, region, (at, axes))
            ids, poly, signature = branch._candidates(
                v, f, rows, locked, region, (at, axes)
            )
            _require(
                len(v) - before == s["added_vertices"]
                and len(ids) == s["candidates"]
                and signature == s["positions_sha256"],
                "Changed access geometry",
            )
            xyz = v[f[ids]].astype(float)
            tri = xyz[:, :, [0, 2, 1]] * [1, -1, 1] + [*origin, 0]
            local = np.concatenate(
                [(xyz[:, :, ::2] - at) @ axes.T, xyz[:, :, 1:2]], axis=-1
            )
            code, reach, residual = landing_mobile.check(local, mobile)
            sub = root / s["name"]
            sub.mkdir()
            status, low = branch._sources(tri, s, sub)
            rim = branch._on_pavement(stage_dir, stage, xyz)
            extra, groups, _ = _decide(s, status, low, rim, code, poly, ids, f, paved)
            gap = sh.distance(poly[np.isin(ids, extra)], kerb).min()
            _require(gap >= branch.INSET, "Access overlaps island")
            clearance = branch._clearance(
                stage_dir, stage, folder, v, v[f[extra]].astype(float), supports, road
            )
            regions["features"].extend(
                _features(s["name"], groups, v, f, origin, cfg["area"])
            )
            sections.append(
                {
                    "name": s["name"],
                    "positions_sha256": signature,
                    "groups": groups,
                    "added_vertices": len(v) - before,
                    "new_paving": len(extra),
                    "max_plane_error_m": drift,
                    "added_m2": sum(groups[k]["m2"] for k in ACCEPT),
                    "kerb_gap_m": float(gap),
                    "mobile_checked": int((code != 0).sum()),
                    "mobile_supported": int((code == 1).sum()),
                    "mobile_max_radius_m": float(reach[code != 0].max(initial=0)),
                    "max_verified_residual_m": float(
                        residual[code == 1].max(initial=0)
                    ),
                    **clearance,
                }
            )
            locked = np.r_[locked, ids]
            paved = np.r_[paved, extra]
        target = root / source.name
        apron.write_surface(source, target, v, f)
        test, idx = terrain_ir._arrays(*apron.glb(target), 1, terrain_ir.GRASS)
        _require(
            np.array_equal(test, v)
            and np.array_equal(idx, f)
            and np.array_equal(v[f[original]], points[faces[original]]),
            "Access changed earlier paving",
        )
        shared, attached = terrain_ir._check_tin(
            road, test, idx, stage["validation"]["terrain"]["outer_count"]
        )
        _require(
            attached == saved["refinement"]["attachment_edges"],
            "Changed access road rim",
        )
        audit = {
            "area": cfg["area"],
            "settings_sha256": digest,
            "input_sha256": saved["refined_sha256"],
            "sections": sections,
            "repair": repair,
            "credit": cfg["credit"],
            "warning": WARNING,
            "added_vertices": len(v) - len(points),
            "added_triangles": len(f) - len(faces),
            "new_paving": len(paved) - len(original),
            "added_m2": sum(s["added_m2"] for s in sections),
            "max_plane_error_m": sum(s["max_plane_error_m"] for s in sections),
        }
        result = branch._update(saved, audit, paved[len(original) :], shared)
        result["slip_review"] = result.pop("branch_review")
        result["branch_review"] = saved["branch_review"]
        result["refined_sha256"] = project.sha(target)
        apron_edges.verify(result)
        out = root / layer.name
        out.with_suffix(".glb").write_bytes(apron.preview(v, f[result["faces"]]))
        survey.write_json(out.with_suffix(".geojson"), regions)
        for ext in (".glb", ".geojson"):
            result["outputs"][ext] = project.sha(out.with_suffix(ext))
        survey.write_json(out.with_suffix(".json"), result)
        target.replace(source)
        for ext in (".glb", ".geojson", ".json"):
            out.with_suffix(ext).replace(layer.with_suffix(ext))
    return {**result, "sha256": project.sha(file)}


def verify(stage_dir):
    """After the normal apron and branch checks, audit both registered face decisions."""
    stage_dir = Path(stage_dir)
    cfg, digest, *_ = _registered(branch._read(stage_dir / "stage.json"))
    data = branch._read(stage_dir / "render" / (apron.LAYER + ".json"))
    receipt = data.get("slip_review", {})
    _require(
        receipt.get("settings_sha256") == digest
        and receipt["warning"] == WARNING
        and receipt["area"] == cfg["area"]
        and receipt["credit"] == cfg["credit"]
        and receipt["repair"]["source_lf_sha256"] == cfg["landing_lf_sha256"]
        and receipt["repair"]["collision_sha256"]
        == project.sha(stage_dir / "collision.glb")
        and receipt["added_triangles"] == 2 * receipt["added_vertices"]
        and receipt["added_vertices"]
        == sum(s["added_vertices"] for s in cfg["section"])
        + receipt["repair"]["added_vertices"]
        and receipt["new_paving"] == sum(s["new_paving"] for s in receipt["sections"]),
        "Access evidence missing or stale",
    )
    v, f, paved = apron.read_surface(stage_dir)
    prior = {
        i for row in data["branch_review"]["groups"].values() for i in row["faces"]
    }
    for s, block in zip(cfg["section"], receipt["sections"], strict=True):
        labels = [k for k in ROLES for _ in block["groups"][k]["faces"]]
        ids = np.asarray([i for k in ROLES for i in block["groups"][k]["faces"]])
        _require(
            len(ids) == len(set(ids)) == s["candidates"]
            and ids.dtype.kind in "iu"
            and ids.min() >= 0
            and ids.max() < len(f)
            and not prior.intersection(ids),
            "Duplicate or invalid access faces",
        )
        prior.update(ids)
        xyz = v[f[ids]].astype("<f4")
        order = np.lexsort(xyz.reshape(-1, 9).T[::-1])
        roles = np.asarray(labels, dtype="S12")[order]
        use = np.isin(labels, ACCEPT)
        _require(
            s["name"] == block["name"]
            and apron_review._hash(xyz[order])
            == block["positions_sha256"]
            == s["positions_sha256"]
            and apron_review._hash(roles) == s["roles_sha256"]
            and np.array_equal(use, np.isin(ids, paved))
            and use.sum() == block["new_paving"]
            and block["mobile_supported"] == s["mobile_support"]
            and block["mobile_checked"] == s["mobile_support"] + len(s["disagree"])
            and 0 <= block["mobile_max_radius_m"] <= 0.07
            and 0 <= block["max_verified_residual_m"] <= 0.1
            and 0 <= block["max_contact_error_m"] <= 0.1
            and block["support_gap_m"] >= 0.35
            and block["kerb_gap_m"] >= branch.INSET,
            "Changed access decisions or clearance",
        )
    return receipt
