// A north-up local map, with Y increasing downward. WGS84 radii are evaluated
// at the center of the route. The map scale bar is approximate over the corridor.
export function localMap([lon0, lat0]) {
  const rad = Math.PI / 180;
  const e2 = 0.0066943799901413165;
  const den = 1 - e2 * Math.sin(lat0 * rad) ** 2;
  const east = rad * 6378137 * Math.cos(lat0 * rad) / Math.sqrt(den);
  const north = rad * 6378137 * (1 - e2) / den ** 1.5;
  return {
    toMap: ([lon, lat]) => [(lon - lon0) * east, (lat0 - lat) * north],
    toGeo: ([x, y]) => [lon0 + x / east, lat0 - y / north],
  };
}

export function bounds(points) {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const [x, y] of points) {
    x0 = Math.min(x0, x);
    x1 = Math.max(x1, x);
    y0 = Math.min(y0, y);
    y1 = Math.max(y1, y);
  }
  if (!Number.isFinite(x0 + x1 + y0 + y1)) throw Error("Missing or invalid coordinates");
  return [[x0, y0], [x1, y1]];
}

export function projectFeature(feature, project) {
  const p = feature.properties;
  const polygons = [], lines = [], points = [];
  // A scenery point is the placement anchor. Retain polygon rings (including
  // holes) and polylines so that both the anchor and its footprint are selectable.
  function unpack(geometry) {
    const { type, coordinates } = geometry;
    switch (type) {
      case "Point": points.push(project(coordinates)); break;
      case "LineString": lines.push(coordinates.map(project)); break;
      case "Polygon": polygons.push(coordinates.map(ring => ring.map(project))); break;
      case "MultiPoint":
      case "MultiLineString":
      case "MultiPolygon":
        coordinates.forEach(c => unpack({ type: type.slice(5), coordinates: c }));
        break;
      case "GeometryCollection": geometry.geometries.forEach(unpack); break;
      default: throw Error("Unsupported geometry " + type);
    }
  }
  unpack(feature.geometry);
  if (p.footprint) unpack(p.footprint);
  const vertices = [...points, ...lines.flat(), ...polygons.flat(2)];
  const anchor = points[0] || vertices[Math.floor(vertices.length / 2)];
  return { p, id: feature.id ?? p.id, anchor, polygons, lines, points, box: bounds(vertices) };
}

export function scaleStep(target) {
  const unit = 10 ** Math.floor(Math.log10(target));
  return unit * [5, 2, 1].find(n => n * unit <= target);
}
