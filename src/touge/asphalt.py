"""Select the private Hakone pilot's road appearance and check the builder report."""

import argparse
import json
import re
import tomllib
from pathlib import Path

from touge.acr import CODE, MATERIAL

STYLE = "tarmac_alsace_dark"
ROAD = "MI_SaverneAsphalt2"
EDGE = "MI_SaverneAsphalt2SideFirstChildInner"


def _check_config(builder: Path) -> None:
    # The pinned builder uses its own TOML dialect. Elsewhere the file contains
    # unescaped regexes (e.g. \d). Only parse the selected, standard TOML table.
    text = (builder / "config" / "visuals.toml").read_text(encoding="utf-8-sig")
    table = rf"^\[textured\.{STYLE}\][ \t]*\n(.*?)(?=^\[|\Z)"
    matches = re.findall(table, text, re.MULTILINE | re.DOTALL)
    if len(matches) != 1:
        raise ValueError(f"Expected one [textured.{STYLE}] table")
    cfg = tomllib.loads(matches[0])
    if (
        cfg.get("road", "").split("/")[-1] != ROAD
        or cfg.get("road_edge", "").split("/")[-1] != EDGE
        or cfg.get("road_uv0_across_m") != 2.3
        or cfg.get("road_uv0_along_m") != 3.9
        or cfg.get("road_uv1_along_m") != 7.9
    ):
        raise ValueError(f"Unexpected {STYLE} materials or UV scales")


def apply_asphalt(stage: dict, builder: Path) -> dict:
    """Set only the visual style on the pilot's private Stage IR, in place."""
    _check_config(builder)
    segments = stage.get("surface_segments")
    if not segments or not any(
        s.get("code") == CODE and s.get("acr_physical_material") == MATERIAL
        for s in stage.get("surfaces", [])
    ):
        raise ValueError("Missing pilot tarmac surface or segments")
    for segment in segments:
        if segment.get("surface") != "TarmacSmooth" or segment.get("code") != CODE:
            raise ValueError("Expected pilot tarmac throughout the road")
        if segment.get("style") not in (None, STYLE):
            raise ValueError("Existing road style would be lost")
    for segment in segments:
        segment["style"] = STYLE
    return {"style": STYLE, "road": ROAD, "edge": EDGE, "segments": len(segments)}


def verify_asphalt(report: dict) -> dict:
    """Check the additive builder actually used the pilot look, including the edge."""
    options = report.get("options", {})
    visuals = report.get("cell", {}).get("visuals", {})
    textured = visuals.get("textured", {})
    materials = visuals.get("materials", [])
    if (
        options.get("visuals_style") != STYLE
        or options.get("visuals_textured") is not True
        or textured.get("road_styles")
        or ROAD not in materials
        or EDGE not in materials
    ):
        raise ValueError("Unexpected road style or missing pilot asphalt materials")
    edges = visuals.get("road_edges", {})
    if not any(
        strip.get("name") == f"road:edge_{STYLE}"
        and strip.get("material", "").split("/")[-1] == EDGE
        and strip.get("triangles", 0) > 0
        for strip in edges.get("strips", [])
    ):
        raise ValueError("Missing matching asphalt edge triangles")
    coverage = textured.get("uv0_within_tolerance", 0)
    if textured.get("road_vertices", 0) <= 0 or not 0.95 <= coverage <= 1:
        raise ValueError("Road UVs below the builder's 95% scale check")
    return {
        "style": STYLE,
        "road": ROAD,
        "edge": EDGE,
        "uv0_within_tolerance": coverage,
        "uv0_median_m_per_unit": textured.get("uv0_median_m_per_unit"),
        "stretched_planar_triangles": textured.get("stretched_planar_triangles"),
        "edge_without_strip_m": edges.get("edge_without_strip_m"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    data = json.loads(parser.parse_args().report.read_text(encoding="utf-8-sig"))
    print(json.dumps(verify_asphalt(data), indent=2, allow_nan=False))
