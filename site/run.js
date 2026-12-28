const $ = id => document.getElementById(id);
const key = "touge:hakone:baseline:v1";
const memory = bytes => `${(bytes / 1048576).toFixed(2)} MiB`;
const integer = value => value.toLocaleString("en-US");
const metres = value => `${value.toFixed(1)} m`;
const fields = [
  ["Time through export", "seconds_through_export", n => `${n.toFixed(2)} s`],
  ["Peak working set", "peak_working_set_bytes", memory],
  ["Stage files", "bytes", memory],
  ["Road length", "length_m", metres],
  ["Vertices", "vertices", integer],
  ["Triangles", "triangles", integer],
  ["Ground returns", "ground_points", integer],
];
const format = (field, value) => Number.isFinite(value) ? field(value) : "—";
function change(value, baseline) {
  if (!Number.isFinite(value) || !Number.isFinite(baseline) || baseline === 0) return "—";
  const percent = (value / baseline - 1) * 100;
  return `${percent > 0 ? "+" : ""}${percent.toFixed(1)}%`;
}

async function run() {
  const response = await fetch("generated/summary.json", { cache: "no-store" });
  if (!response.ok) throw Error("Run uv run touge generate --route routes/hakone.geojson --site and reload.");
  const { metrics } = await response.json();
  let saved;
  try { saved = JSON.parse(localStorage.getItem(key)); } catch { /* storage is optional */ }

  function draw() {
    const baseline = saved?.values;
    $("status").textContent = baseline
      ? `Baseline saved in this browser ${new Date(saved.date).toLocaleString()}`
      : "Save this run in your browser to compare it with your next build.";
    $("save").hidden = false;
    $("save").textContent = baseline ? "Replace baseline" : "Save baseline";
    $("clear").hidden = !baseline;
    $("stats").innerHTML = fields.slice(0,3).map(([label, id, field]) => {
      const prior = baseline?.[id];
      return `<article><h2>${label}</h2><strong>${format(field, metrics[id])}</strong>
        ${baseline ? `<p>Baseline ${format(field, prior)} · <span class="delta">${change(metrics[id], prior)}</span></p>` : ""}
      </article>`;
    }).join("");
    $("inventory").innerHTML = fields.slice(3).map(([label, id, field]) => {
      const prior = baseline?.[id];
      return `<tr><td>${label}</td><td>${format(field, metrics[id])}</td>
        <td>${format(field, prior)}</td><td class="delta">${change(metrics[id], prior)}</td></tr>`;
    }).join("");
    document.querySelector("main").hidden = false;
  }

  $("save").onclick = () => {
    const values = Object.fromEntries(fields.map(([, id]) => [id, metrics[id]]));
    const next = { date: new Date().toISOString(), values };
    try {
      localStorage.setItem(key, JSON.stringify(next));
      saved = next;
      draw();
    } catch { $("error").textContent = "Storage unavailable. Download the run report to keep these values."; }
  };
  $("clear").onclick = () => {
    try {
      localStorage.removeItem(key);
      saved = null;
      draw();
    } catch { $("error").textContent = "Cannot access browser storage."; }
  };
  draw();
}

run().catch(error => {
  $("status").textContent = "Local report unavailable";
  $("error").textContent = error.message;
});
