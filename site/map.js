// Slippy map coordinates in the same rotated, zoom 12 frame as relief.py.
function project([lon, lat]) {
  const x = (lon + 180) / 360 * 4096 - 3629.27664;
  const y = (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) * 2048 - 1619.23010;
  const a = -43 * Math.PI / 180;
  return [
    410 + 720 * (x * Math.cos(a) - y * Math.sin(a)),
    240 + 720 * (x * Math.sin(a) + y * Math.cos(a)),
  ];
}

export function prepareRoute(feature, pilot, markCount = 3) {
  if (feature.type === "FeatureCollection") return prepareRoute(feature.features[0], pilot, markCount);
  if (feature.geometry?.type !== "LineString") throw Error("Expected a route LineString");
  const coordinates = feature.geometry.coordinates;
  const points = coordinates.map(project);
  const path = points.map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join(" ");
  const lengths = [0];
  for (let i = 1; i < points.length; i++) {
    const [x, y] = points[i], [u, v] = points[i-1];
    lengths.push(lengths.at(-1) + Math.hypot(x - u, y - v));
  }
  const km = +feature.properties.length_m / 1000;
  const marks = feature.properties.landmarks.map(({index, distance_m}) =>
    ({ x: points[index][0], y: points[index][1], km: distance_m / 1000 }));
  if (!(km > 0 && marks.length === markCount)) throw Error("Missing Hakone route landmarks");
  const route = { points, path, coordinates, lengths, km, marks };
  if (pilot?.start_m >= 0 && pilot.end_m > pilot.start_m && pilot.end_m <= km * 1000) {
    const a = pilot.start_m / (km * 1000), b = pilot.end_m / (km * 1000);
    const start = cursorAt(route, a), end = cursorAt(route, b);
    const middle = (a + b) / 2;
    const inside = points.filter((_, i) => {
      const f = lengths[i] / lengths.at(-1);
      return f > a && f < b;
    });
    route.pilot = {
      middle,
      anchor: cursorAt(route, middle),
      points: [[start.x, start.y], ...inside, [end.x, end.y]].join(" "),
      label: `${(pilot.start_m / 1000).toFixed(2)}–${(pilot.end_m / 1000).toFixed(2)} KM`,
    };
  }
  return route;
}

// Locate an approximate distance on the mapped road alignment, never on a chord
// between passes. This interpolation is for the map cursor only.
export function cursorAt(route, fraction) {
  const distance = route.lengths.at(-1) * Math.min(1, Math.max(0, fraction));
  const to = Math.max(1, route.lengths.findIndex(n => n >= distance));
  const from = to - 1;
  const d = route.lengths[to] - route.lengths[from];
  const f = d ? (distance - route.lengths[from]) / d : 0;
  const mix = array => array[from].map((value, i) => value + f * (array[to][i] - value));
  const [x, y] = mix(route.points);
  const [lon, lat] = mix(route.coordinates);
  return { x, y, lon, lat };
}

export const attribution = `<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>
  · <a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">USGS / Mapzen</a>`;

export function mapSvg(route, large = false) {
  const places = [
    ["Nagao Pass", 36, -5, "Start"],
    ["Kojiri Pass", 40, -56, "Junction"],
    ["Shakushi Pass", -65, -8, "Finish"],
  ];
  return `<svg class="terrain" viewBox="0 0 800 480" role="img" aria-label="Southbound route from Nagao Pass via Kojiri Pass to the approach to Shakushi Pass">
    <image href="hakone.webp" x="-280" y="0" width="1080" height="480"/>
    <text class="lake" transform="translate(577 202) rotate(28)">Lake Ashi</text>
    <g class="north" transform="translate(740 67) rotate(-43)">
      <text y="-26" text-anchor="middle">N</text>
      <path d="M0 -17 11 14 0 7 -11 14Z" stroke="white" fill="none"/>
      <path d="M0 -17 0 7 -11 14Z" fill="white"/>
    </g>
    ${route ? `<polyline class="road-halo" points="${route.path}"/>
    <polyline class="road-line" points="${route.path}"/>
    ${route.pilot ? `<polyline class="pilot-line" points="${route.pilot.points}"/>
      <g transform="translate(${route.pilot.anchor.x} ${route.pilot.anchor.y})">
        <path stroke="#ffe78b" d="M0 0 -36 42"/>
        <g class="pin-text pilot-pin" text-anchor="end" transform="translate(-46 42)">
          <text y="3">Pilot</text>
          <text y="22" class="pin-note">${route.pilot.label}</text>
        </g>
      </g>` : ""}
    ${route.marks.map(({x, y, km}, i) => {
      const [name, dx, dy, kind] = places[i];
      const end = dx < 0;
      return `<g transform="translate(${x} ${y})">
        <path stroke="#fcfcf8" opacity=".8" d="M0 0 L${dx + (end ? 10 : -10)} ${dy}"/>
        <circle fill="#18272b" stroke="#fafaf6" stroke-width="3" r="${i === 1 ? 6 : 8}"/>
        <circle r="3" fill="#ff6239"/>
        <g class="pin-text" text-anchor="${end ? "end" : "start"}" transform="translate(${dx} ${dy})">
          <text y="3">${name}</text>
          <text class="pin-note" y="22">${kind.toUpperCase()} · ${km.toFixed(2)} KM</text>
        </g>
      </g>`;
    }).join("")}
    ${large ? '<circle id="route-cursor" r="9" fill="#ffdc79" stroke="#122226" stroke-width="4"/>' : ""}` : ""}
  </svg>`;
}

export function openMap(route) {
  const modal = document.getElementById("map-modal");
  modal.innerHTML = `<div class="map-head"><h2 id="map-title">Route explorer</h2>
    <form method="dialog"><button aria-label="Close map" autofocus>×</button></form></div>
    <div class="explorer">${mapSvg(route, true)}</div>
    <div class="scrub">
      <label for="distance">Distance from start</label>
      <output id="position" for="distance"></output>
      <input type="range" id="distance" min="0" max="1000" value="0" step="1">
      ${route.pilot ? '<button class="text-link" id="pilot-jump">Jump to pilot</button>' : ""}
      <p>Approximate position along the OpenStreetMap centerline. Relief uses USGS SRTM terrain data, with 50 m contours.</p>
      <small>${attribution}</small>
    </div>`;
  const slider = modal.querySelector("input");
  function update() {
    const fraction = slider.valueAsNumber / 1000;
    const { x, y, lon, lat } = cursorAt(route, fraction);
    modal.querySelector("#route-cursor").setAttribute("transform", `translate(${x} ${y})`);
    const km = `${(route.km * fraction).toFixed(2)} km`;
    slider.setAttribute("aria-valuetext", km);
    modal.querySelector("output").value = `${km}  /  ${lat.toFixed(5)}° N   ${lon.toFixed(5)}° E`;
  }
  slider.addEventListener("input", update);
  modal.querySelector("#pilot-jump")?.addEventListener("click", () => {
    slider.value = Math.round(route.pilot.middle * 1000);
    update();
    slider.focus();
  });
  update();
  modal.showModal();
}
