// Values come from the current local build. The project log is historical.
export function measurements(id, { metrics: m, objects }) {
  const number = n => n.toLocaleString("en-US");
  const metres = n => `${n.toFixed(1)} m`;
  const cm = n => `${(n * 100).toFixed(2)} cm`;
  const pct = n => `${(n * 100).toFixed(1)}%`;
  switch (id) {
    case 1:
      return {
        rows: [
          ["Fitted length", metres(m.length_m)],
          ["Ground returns", number(m.ground_points)],
          ["Ground density", `${m.ground_per_m2.toFixed(1)} / m²`],
          ["Cell coverage", pct(m.coverage_fraction)],
        ],
        note: "Coverage counts occupied cells inside the estimated road, using six strips across the road and one-metre intervals along it.",
      };
    case 2:
      return {
        rows: [
          ["Mesh triangles", number(m.triangles)],
          ["Median height error", cm(m.median_abs_m)],
          ["95th percentile", cm(m.p95_abs_m)],
          ["Flagged stations", pct(m.flagged_fraction)],
        ],
        note: `Height errors use ${number(m.held_out)} withheld interior returns. Width review keeps the original photo flags and adds alignment, roadside and shoulder checks. Independent outer-edge coverage is unavailable on the pilot.`,
      };
    case 3:
      return {
        rows: [
          ["Timed distance", metres(m.ir.length_m)],
          ["Approach", metres(m.ir.approach_m)],
          ["Runoff", metres(m.ir.runoff_m)],
          ["Route gates", number(m.ir.gates)],
        ],
        note: "First Free Practice run · Split 1 at 13.785 s · Split 2 at 19.552 s · Finish at 27.045 s. The HUD rounded the distance to 0.6 km.",
      };
    case 4:
      return {
        rows: [
          ["All candidates", number(Object.values(objects).reduce((a,b) => a + b, 0))],
          ["Tree candidates", number(objects.tree || 0)],
          ["Forest edges", number(objects.forest_edge || 0)],
          ["Paint segments", number(objects.road_marking || 0)],
        ],
        note: "Mapped features span the route. Canopy and paint detections cover the pilot section. The first drive had no trees. The revised package references 235 visual trees. Review the excluded crowns in the tree map.",
      };
    default:
      return null;
  }
}
