import {
  anchorsFrom, clamp, filterRuns, findAnchor, nearest, nextReview, patch, previewEdges, reviewAt,
  shoulder, sides, total,
} from "./width-model.js";
import { plots } from "./width-plots.js";

const $ = id => document.getElementById(id);
const setText = (id, text) => { $(id).textContent = text; };
const number = (n, digits = 2) => Number.isFinite(n) ? n.toFixed(digits) : "—";
const metres = n => number(n) + " m";
const wording = text => text.replaceAll("_"," ");
const legend = {
  rgb: "20 cm imagery · Straightened along the road →",
  intensity: "Dark to bright · LiDAR intensity 400–2,250",
  residual: "Blue −15 cm · Slate 0 · Orange +15 cm",
};

function showEvidence(row, run, draft) {
  setText("width", metres(total(row.edge)));
  setText("base", metres(row.base));
  setText("line", metres(total(row.line)));
  setText("flags", row.flags.length ? row.flags.map(wording).join(" · ") : "No local flags");
  const shift = row.shift || 0;
  setText("shift", "Centre adjustment " + number(Math.abs(shift)*100,1) + " cm" +
    (shift>0 ? " left" : shift<0 ? " right" : ""));
  $("flags").classList.toggle("clear", !row.flags.length);
  setText("finding", run ? wording(run.reason) + " · " + run.note : "");
  setText("elevation", "Survey centre height " + metres(row.z) +
    " · Crossfall at centre " + number(100*row.bank) + "% · Crown coefficient " +
    number(row.crown,5) + " / m");
  const rows = [
    ["Mesh edge", row.edge], ["Refined paint", row.line], ["Stripe score", row.strength],
    ["Pavement candidate", row.pavement], ["Pavement score", row.support],
    ["Shoulder width", [shoulder(row,0), shoulder(row,1)]],
    ["Drain candidate", row.drain], ["Barrier candidate", row.barrier],
  ];
  if ($("show-raw").checked) rows.push(["Original paint",row.raw]);
  if (draft) rows.unshift(["Draft edge", draft]);
  $("distances").replaceChildren(...rows.map(([name, pair]) => {
    const tr = document.createElement("tr");
    if (name === "Draft edge") tr.className = "proposed";
    if (name === "Mesh edge") tr.className = "built";
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = name;
    tr.append(th);
    tr.insertCell().textContent = number(pair[1]);
    tr.insertCell().textContent = number(pair[0]);
    return tr;
  }));
}

function start(data) {
  const { rows, offsets } = data;
  let runs = filterRuns(data);
  if (data.version !== 1 || !rows?.length || !offsets?.length || !data.frame) {
    throw Error("Unexpected width survey format.");
  }
  $("pilotVideo").hidden = data.project !== "hakone";
  if (data.project !== "hakone") setText("guideCredit",data.routeCredit || data.project);
  setText("savePath","routes/"+data.project+".width.json");
  setText("buildCommand","uv run touge generate --project "+data.project+" --site");
  const baseline = anchorsFrom(data, data.overrides);
  const key = "touge.width.v1." + data.project + "." + data.frame;
  let saved = baseline;
  let lastStored = null;
  let warning = "";
  try {
    lastStored = localStorage.getItem(key);
    if (lastStored) {
      const stored = JSON.parse(lastStored);
      const previous = anchorsFrom(data, stored.patch);
      if (JSON.stringify(previous) === JSON.stringify(baseline) ||
          JSON.stringify(stored.base) === JSON.stringify(baseline)) {
        saved = previous;
      } else {
        warning = "The build changed while there were local edits. Export the old draft before editing this build.";
        $("recover").hidden = false;
        $("recover").onclick = () => download(previous);
      }
    }
  } catch {
    warning = "Could not restore browser drafts. Export your edits to keep a copy.";
  }

  const views = plots(data, { plan: $("plan"), profile: $("profile"), overview: $("overview") });
  const query = new URLSearchParams(location.search);
  const initial = query.get("s");
  if (Object.hasOwn(legend, query.get("source"))) $("source").value = query.get("source");
  let index = nearest(rows, initial !== null && Number.isFinite(+initial) ? +initial : 180);
  let review = -1, probe = null, draft, pickStation, pickDistance;
  let editing = false;

  function layers() {
    return [
      ...($("show-raw").checked ? ["raw"] : []),
      ...($("show-roadside").checked ? ["pavement","barrier","drain"] : []),
      ...($("show-mesh").checked ? ["edge"] : []),
      ...($("show-paint").checked ? ["line"] : []),
      ...(draft && $("show-draft").checked ? ["draft"] : []),
    ];
  }

  function drawProfile() {
    const row = rows[index];
    pickDistance = views.profile(index, layers(), draft, probe);
    const offset = offsets[probe];
    setText("probe", probe === null ? "Height relative to centre" :
      number(Math.abs(offset),1) + " m " + (offset>0 ? "L" : offset<0 ? "R" : "") +
      " · Δ " + number(row.residual[probe],1) + " cm · I " + number(row.intensity[probe],0));
  }

  function draw() {
    if (!$("plan").clientWidth) return;
    const source = $("source").value;
    $("notes").href = "sections.html?s=" + rows[index].s;
    $("link").href = "width.html?s=" + rows[index].s + "&source=" + source;
    setText("layer-key", legend[source]);
    $("roadside-key").hidden = !$("show-roadside").checked;
    $("preview-control").hidden = !draft;
    pickStation = views.strip(index, layers(), source, draft);
    drawProfile();
    views.overview($("show-draft").checked ? draft : null, saved, runs);
    showEvidence(rows[index], runs[review], draft?.[index]);
  }

  function currentAnchor() {
    return findAnchor(rows, saved, index, $("side").value);
  }

  function propose() {
    const a = currentAnchor();
    const anchor = {
      s: a?.s ?? rows[index].s, side: $("side").value,
      distance: $("distance").valueAsNumber, radius: $("radius").valueAsNumber,
      note: $("note").value.trim(),
    };
    return anchorsFrom(data, patch(data, [...saved.filter(item => item !== a), anchor]));
  }

  function preview(anchors) {
    draft = JSON.stringify(anchors) === JSON.stringify(baseline)
      ? null : previewEdges(rows, anchors);
    setText("preview-width", (draft ? "Draft " : "Built ") + metres(total(draft?.[index] ?? rows[index].edge)));
    draw();
  }

  function populateEditor() {
    const row = rows[index], anchor = currentAnchor();
    setText("edit-state", (anchor ? "Edit at " : "Add at ") + metres(row.s));
    $("distance").value = anchor?.distance ?? +row.auto[sides.indexOf($("side").value)].toFixed(3);
    $("radius").value = anchor?.radius ?? 5;
    $("note").value = anchor?.note ?? "";
    $("remove").disabled = !anchor;
    $("anchors").value = anchor ? String(saved.indexOf(anchor)) : "";
    setText("message", warning);
    preview(saved);
  }

  function select(i, prefer = review) {
    index = clamp(i,0,rows.length-1);
    const s = rows[index].s;
    $("station").value = index;
    $("station").setAttribute("aria-valuetext",metres(s));
    $("metres").value = +s.toFixed(4);
    review = reviewAt(runs, s, prefer);
    $("runs").value = String(review);
    populateEditor();
  }

  function showEditor(edit) {
    editing = edit;
    $("editor").hidden = !edit;
    $("evidence").hidden = edit;
    $("inspect").setAttribute("aria-pressed", String(!edit));
    $("correct").setAttribute("aria-pressed", String(edit));
    document.querySelector("aside").scrollTop = 0;
    populateEditor();
  }

  function refreshAnchors() {
    $("anchors").replaceChildren(new Option(saved.length ? "Jump to anchor…" : "No saved anchors", ""),
      ...saved.map((a, i) => new Option(metres(a.s)+" · "+a.side+" · "+metres(a.distance),i)));
    $("anchors").disabled = !saved.length;
    $("revert").disabled = JSON.stringify(saved) === JSON.stringify(baseline);
    setText("anchor-count", "(" + saved.length + ")");
  }

  function commit(anchors, message) {
    let kept = false;
    try {
      if (localStorage.getItem(key) !== lastStored) {
        warning = "Draft changed in another tab. Export your edits, then reload to see the other draft.";
      } else {
        const value = JSON.stringify({base: baseline, patch: patch(data, anchors)});
        localStorage.setItem(key, value);
        lastStored = value;
        kept = true;
        warning = "";
      }
    } catch {
      warning = "Local storage unavailable. Export to keep this in-memory draft.";
    }
    saved = anchors;
    refreshAnchors();
    populateEditor();
    if (kept) setText("message", message);
  }

  function download(anchors) {
    const file = new Blob([JSON.stringify(patch(data, anchors), null, 2)], {type:"application/json"});
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    a.download = data.project + ".width.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }

  function tryPreview() {
    try {
      preview(propose());
      setText("message", warning || "Preview only. Save this anchor to include it in the export.");
    } catch (e) {
      preview(saved);
      setText("message", e.message);
    }
  }

  function jump(i) {
    if (runs[i]) select(nearest(rows,(runs[i].start+runs[i].end)/2), i);
  }
  function listRuns(reason) {
    runs = filterRuns(data,reason);
    $("runs").replaceChildren(new Option(runs.length + " review sections", -1));
    $("runs").options[0].disabled = true;
    runs.forEach((r, i) => $("runs").add(new Option(
      number(r.start,1)+"–"+number(r.end,1)+" m · "+wording(r.reason), i)));
    $("prev").disabled = $("next").disabled = $("runs").disabled = !runs.length;
  }
  for (const reason of new Set(runs.map(r => r.reason))) {
    const count = filterRuns(data,reason).length;
    $("reason").add(new Option(wording(reason)+" ("+count+")",reason));
  }
  listRuns("");
  $("reason").onchange = e => {
    listRuns(e.target.value);
    select(index, -1);
  };
  $("runs").onchange = e => jump(+e.target.value);
  $("prev").onclick = () => jump(nextReview(runs, rows[index].s, -1, review));
  $("next").onclick = () => jump(nextReview(runs, rows[index].s, 1, review));
  $("station").max = rows.length - 1;
  $("station").oninput = e => select(+e.target.value);
  $("metres").max = rows.at(-1).s;
  $("metres").onchange = e => select(nearest(rows, e.target.valueAsNumber || 0));
  $("metres").onkeydown = e => {
    if (e.key === "Enter") e.target.blur();
  };
  setText("length", metres(rows.at(-1).s));
  document.querySelector(".sources").onchange = draw;
  $("plan").onclick = e => select(pickStation(e.offsetX));
  $("profile").onpointermove = e => {
    const bin = Math.round((pickDistance(e.offsetX)-offsets[0])*10);
    const next = bin >= 0 && bin < offsets.length ? bin : null;
    if (next !== probe) { probe = next; drawProfile(); }
  };
  $("profile").onpointerleave = () => { probe = null; drawProfile(); };
  $("profile").onclick = e => {
    if (!editing) return;
    const y = pickDistance(e.offsetX);
    if (Math.abs(y) < 1.8 || Math.abs(y) > 5.8) {
      setText("message", "Choose a distance 1.8–5.8 m from the centre.");
      return;
    }
    const side = sides[+(y > 0)];
    if (side !== $("side").value) { $("side").value = side; populateEditor(); }
    $("distance").value = Math.abs(y).toFixed(2);
    tryPreview();
  };
  $("inspect").onclick = () => showEditor(false);
  $("correct").onclick = () => showEditor(true);
  $("side").onchange = populateEditor;
  $("distance").oninput = $("radius").oninput = tryPreview;
  $("anchors").onchange = e => {
    const anchor = saved[e.target.value];
    if (anchor) {
      $("side").value = anchor.side;
      select(nearest(rows,anchor.s));
    }
  };
  $("edit").onsubmit = e => {
    e.preventDefault();
    try {
      commit(propose(), "Anchor saved in this browser.");
    } catch (error) {
      setText("message",error.message);
    }
  };
  $("remove").onclick = () => commit(saved.filter(a => a !== currentAnchor()), "Anchor removed from draft.");
  $("revert").onclick = () => {
    if (confirm("Replace all local corrections with the last build?")) commit(baseline, "Build restored.");
  };
  $("download").onclick = () => download(saved);
  $("import").onclick = () => $("file").click();
  $("file").onchange = async e => {
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = "";
    try {
      const anchors = anchorsFrom(data, JSON.parse(await file.text()));
      if (confirm("Replace this draft with " + anchors.length + " imported anchors?")) {
        commit(anchors, "Imported " + anchors.length + " anchors.");
      }
    } catch (error) {
      setText("message", "Import failed. " + error.message);
    }
  };
  $("loading").hidden = true;
  $("workspace").hidden = false;
  refreshAnchors();
  select(index);
  const resize = new ResizeObserver(draw);
  resize.observe($("profile"));
  resize.observe($("plan"));
}

async function load() {
  const r = await fetch("generated/width.json", {cache:"no-store"});
  if (!r.ok) throw Error("No local survey found.");
  start(await r.json());
}
load().catch(error => {
  $("workspace").hidden = true;
  $("loading").hidden = false;
  setText("loading", error.message + " Generate this project with --site and reload.");
});
