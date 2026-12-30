import {demoKey, matches, related, selectedDemo, taskMatch} from "./catalog.mjs";
import { milestones, tasks, statuses, effectiveStatus, taskSummary } from "./plan.js";
import { mapSvg, openMap, prepareRoute, attribution } from "./map.js";
import { icon, illustration } from "./icons.js";
import { measurements } from "./measurements.js";

const $ = selector => document.querySelector(selector);
const main = $("#content");
const menu = $("#milestone-menu");
const key = "touge:hakone:tasks:v1";
const pad = value => String(value).padStart(2, "0");
const escape = value => String(value ?? "").replace(/[&<>"']/g, ch =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
const date = value => new Date(String(value).slice(0, 10) + "T12:00:00")
  .toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
const localUrl = src => {
  const url = new URL(src, location.href);
  return url.origin === location.origin ? escape(url.href) : "";
};

let data, route, edits, recorded, status;
let page, current, demoIndex, search = "", epic = "", memoryOnly = false, timeout;
const forMilestone = id => tasks.filter(t => !id || t.milestone === id);
const summary = id => taskSummary(forMilestone(id), status);
const demos = id => data.demos.filter(d => +d.milestone === id);
const badge = state => `<span class="state ${state}">${statuses[state]}</span>`;
const bar = ({ done, total }) => `<progress max="${total}" value="${done}" aria-label="${done} of ${total} tasks complete"></progress>`;

function loadEdits() {
  try {
    const local = JSON.parse(localStorage.getItem(key)) ?? {};
    const valid = effectiveStatus(recorded, local);
    return Object.fromEntries(tasks.filter(t => valid[t.id] !== recorded[t.id]).map(t => [t.id, local[t.id]]));
  } catch {
    memoryOnly = true;
    return {};
  }
}

function announce(message) {
  clearTimeout(timeout);
  $("#notice").textContent = message;
  timeout = setTimeout(() => { $("#notice").textContent = ""; }, 3500);
}

function saveEdits(message) {
  try {
    localStorage.setItem(key, JSON.stringify(edits));
  } catch {
    memoryOnly = true;
  }
  updateTasks();
  announce(memoryOnly ? "Browser storage unavailable. Edits last until refresh." : message);
}

function updateTasks() {
  const focus = document.activeElement;
  const field = focus?.dataset.task;
  const id = focus?.tagName;
  status = effectiveStatus(recorded, edits);
  updateMenu();
  if (page === "m") {
    // Leave the running demo and its camera position intact.
    $("#detail-progress").innerHTML = progressDetail(current.id);
    $("#checklist").innerHTML = checklist(current);
  } else {
    main.innerHTML = renderPage();
  }
  if (field) $(`${id}[data-task="${field}"]`)?.focus({ preventScroll: true });
}

function setStatus(id, next) {
  if (!Object.hasOwn(statuses, next) || !Object.hasOwn(recorded, id) || next === status[id]) return;
  if (next === recorded[id]) delete edits[id];
  else edits[id] = { base: recorded[id], status: next, prior: status[id] };
  saveEdits(`Task ${id} · ${statuses[next]} · Saved in this browser`);
}

function updateMenu() {
  $("#menu-links").innerHTML = milestones.map(m =>
    `<a href="#m/${m.id}" ${page === "m" && m === current ? 'aria-current="page"' : ""}>
      <span class="mono">${pad(m.id)}</span> ${m.title} ${badge(summary(m.id).state)}
    </a>`).join("");
}

function milestoneCards() {
  return `<section class="wrap section milestones">
    <div class="section-head"><h2>Milestones</h2>
      <a class="text-link" href="#board">${summary().done} / ${tasks.length} tasks complete ${icon("next")}</a>
    </div>
    <div class="milestone-grid">
    ${milestones.map(m => {
      const s = summary(m.id);
      return `<a class="milestone-card ${s.state}" href="#m/${m.id}">
        <div class="card-head"><span class="mono">M${pad(m.id)}</span>${badge(s.state)}</div>
        <div class="drawing-row">${illustration(m.id)}${icon("external")}</div>
        <h3>${m.title}</h3>
        ${bar(s)}
        <small>${s.done} of ${s.total} tasks</small>
      </a>`;
    }).join("")}
    </div>
  </section>`;
}

function overview() {
  const first = milestones.find(m => demos(m.id).length);
  const primary = first
    ? `<a class="btn primary" href="#m/${first.id}">${icon("play")} View demo</a>`
    : `<a class="btn primary" href="#m/1">View first milestone ${icon("next")}</a>`;
  return `<section class="hero">
    <div class="wrap hero-stage">
      <div class="hero-text">
        <div class="eyebrow"><i></i> Stage 01 &nbsp; / &nbsp; Japan</div>
        <h1>Hakone <br>Skyline</h1>
        <p>Rebuilding Hakone and Ashinoko Skylines from LiDAR for <strong>Assetto Corsa Rally.</strong></p>
        <div class="hero-buttons">${primary}
          <a class="btn outline" href="#board">${icon("board")} Task board</a>
        </div>
      </div>
      <div class="hero-map">
        ${mapSvg(route)}
        ${route ? `<button class="expand-map" data-map>${icon("expand")} Explore route</button>` : ""}
        <small class="credit">${attribution}</small>
      </div>
    </div>
  </section>
  ${data.stats.length ? `<section class="readouts">
    <dl class="wrap">${data.stats.map(({ label, value }) =>
      `<div><dt class="mono">${escape(label)}</dt><dd>${escape(value)}</dd></div>`
    ).join("")}</dl></section>` : ""}
  ${milestoneCards()}
  ${data.updates.length ? `<section class="section wrap">
    <div class="section-head"><h2>Latest updates</h2>
      <a class="text-link" href="#updates">All updates ${icon("next")}</a>
    </div>${timeline(null, 3)}</section>` : ""}`;
}

function timeline(id, limit) {
  const updates = data.updates.filter(u => !id || +u.milestone === id).slice(0, limit);
  if (!updates.length) return '<p class="empty">No updates recorded yet.</p>';
  return `<ol class="timeline">${updates.map(u => {
    const m = milestones.find(m => m.id === +u.milestone);
    return `<li>
      <time datetime="${escape(u.date)}">${date(u.date)}</time>
      <article><h3>${escape(u.title)}</h3><p>${escape(u.text)}</p></article>
      ${m && !id ? `<a class="text-link" href="#m/${m.id}">M${pad(m.id)} · ${m.title} ${icon("next")}</a>` : ""}
    </li>`;
  }).join("")}</ol>`;
}

function updatesPage() {
  return `<section class="wrap intro">
    <div class="eyebrow">Project log</div>
    <h1>Updates</h1>
    <div class="toolbar">${milestoneFilter()}</div>
    ${timeline(current?.id)}
  </section>`;
}

function demoLinks(m,items) {
  const link = (d,short=false) => `<a href="#m/${m.id}/${demoKey(d)}" ${d===items[demoIndex]?'aria-current="page"':""}>${escape(short ? d.short : d.title)}</a>`;
  if(items.length<2)return "";
  if(items.length<10)return `<nav class="demo-tabs" aria-label="Demos">${items.map(d=>link(d)).join("")}</nav>`;
  const quick=items.filter(d=>d.short).sort((a,b)=>(a.order??10)-(b.order??10));
  return `<div class="catalog">
    <nav class="demo-tabs" aria-label="Featured demos">${quick.map(d=>link(d,true)).join("")}</nav>
    <details id="more-demos">
      <summary>Browse all ${items.length} demos</summary>
      <div class="library-list">
        <input type="search" id="demo-search" placeholder="Find a place, feature or build" aria-label="Find a demo">
        <nav aria-label="All demos">${items.map(d=>link(d)).join("")}</nav>
        <p class="empty" id="no-demos" hidden>No matching demos. Try another place or build.</p>
      </div>
    </details>
  </div>`;
}

function demoSection(m) {
  const items = demos(m.id);
  const d = items[demoIndex];
  if (!d) return `<section class="wrap section planned">
    ${illustration(m.id)}<div><h2>Planned demo</h2><p>${m.demo}</p></div>
  </section>`;
  const url = localUrl(d.src);
  const title = escape(d.title);
  return `<section class="wrap section demo">
    <div class="section-head"><h2>${items.length > 1 && items.length < 10 ? "Demos" : title}</h2>
      <a class="text-link" id="open-demo" hidden href="${url}" target="_blank" rel="noopener">Open separately ${icon("external")}</a>
    </div>
    ${demoLinks(m,items)}
    <figure><div id="preview"><p>Checking local build…</p></div>
      ${d.caption ? `<figcaption>${escape(d.caption)}</figcaption>` : ""}
    </figure>
    ${m.id <= 4 ? `<small class="demo-credit">Processed by Touge using
      <a href="https://registry.opendata.aws/virtual_shizuoka/">静岡県 VIRTUAL SHIZUOKA</a>
      (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>)
      and route data <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>.</small>` : ""}
    <div id="measurements" hidden></div>
  </section>`;
}

function missingPreview(slot) {
  const src = demos(current.id)[demoIndex]?.src;
  if (src?.includes("project=blackboards")) {
    $("#open-demo").hidden = true;
    slot.innerHTML = `<div class="instructions"><h3>Prepare Blackboards</h3>
      <p>See docs/BLACKBOARDS.md to prepare the open Manx terrain crop and route. With both files present, run these commands from the project root and reload.</p>
      <pre>uv run --frozen touge generate --project blackboards --site
uv run --frozen python scripts/manx_ride.py</pre></div>`;
    return;
  }
  if (src?.startsWith("stage.html")) {
    $("#open-demo").hidden = true;
    slot.innerHTML = `<div class="instructions"><h3>Private stage review</h3>
      <p>See docs/STAGE_PREVIEW.md to export the local stage or review your screenshots. The viewer runs without launching ACR.</p></div>`;
    return;
  }
  if (src === "drive.html") {
    $("#open-demo").hidden = true;
    slot.innerHTML = `<div class="instructions"><h3>Private drive captures</h3>
      <p>This gallery uses local Steam screenshots. See docs/DRIVE_REVIEW.md to review a drive on your own computer.</p></div>`;
    return;
  }
  if (["roadside.html", "roadside.html#satellite", "generated/location-art.png", "scenery.html?category=tree"].includes(src)) {
    $("#open-demo").hidden = true;
    slot.innerHTML = `<div class="instructions"><h3>Private build needed</h3>
      <p>After packaging the forward pilot, use its prepared folder and matching report. See docs/IMPORT.md for details.</p>
      <pre>uv run --frozen python integrations/local_demo.py $prepared $reportFile</pre></div>`;
    return;
  }
  $("#open-demo").hidden = true;
  slot.innerHTML = `<div class="instructions"><h3>Local build needed</h3>
    <p>The repository includes project results. To load this preview, run these commands from the project root and reload this page.</p>
    <pre>uv run python scripts/fetch_features.py
uv run python scripts/fetch_vegetation.py
uv run touge generate --route routes/hakone.geojson --site</pre></div>`;
}

async function loadPreview() {
  const slot = $("#preview");
  if (!slot) return;
  const d = demos(current.id)[demoIndex];
  const files = [d.src];
  if (d.type !== "image") {
    const defaults = { "scenery.html": "generated/scenery.geojson", "run.html": "generated/summary.json" };
    files.push(d.requires || defaults[d.src.split("?")[0]] || "generated/scene.json");
  }
  try {
    for (const file of files) {
      const url = new URL(file, location.href);
      if (url.origin !== location.origin) throw Error("Expected local output");
      const response = await fetch(url, { method: "HEAD", cache: "no-store" });
      if (!response.ok) throw Error("Missing output");
    }
    if (!slot.isConnected) return;
    const media = document.createElement(d.type === "image" ? "img" : "iframe");
    if (d.type === "image") media.alt = d.title;
    else { media.title = d.title; media.allowFullscreen = true; }
    media.onerror = () => { if (slot.isConnected) missingPreview(slot); };
    media.src = d.src;
    slot.replaceChildren(media);
    $("#open-demo").hidden = false;
    showResults(current.id, $("#measurements"));
  } catch {
    if (slot.isConnected) missingPreview(slot);
  }
}

async function showResults(id, panel) {
  try {
    const result = measurements(id, await json("generated/summary.json").catch(() => json("reports/summary.json")));
    if (!result || !panel.isConnected) return;
    panel.innerHTML = `<dl>${result.rows.map(([label,value]) =>
      `<div><dt class="mono">${escape(label)}</dt><dd>${escape(value)}</dd></div>`
    ).join("")}</dl><p>${escape(result.note)}</p>`;
    panel.hidden = false;
  } catch { /* Older builds can still show previews without a local summary. */ }
}

function progressDetail(id) {
  const s = summary(id);
  return `<div>${badge(s.state)}<strong>${s.percent}%</strong></div>${bar(s)}
    <a href="#board/${id}" class="text-link">${s.done} of ${s.total} tasks complete ${icon("next")}</a>`;
}

function taskItem(task, card) {
  const { id, title, milestone, epic, story } = task;
  const state = status[id];
  const evidence = related(demos(milestone),id);
  return `<article class="task ${card ? "tile" : "row"}" data-id="${id}" draggable="${card}">
    ${card ? `<a class="mono task-parent" href="#m/${milestone}">M${pad(milestone)} · ${epic}</a>
      <div class="story">${story}</div>` : ""}
    <label>
      <input type="checkbox" data-task="${id}" ${state === "done" ? "checked" : ""}>
      <span>${title}</span>
    </label>
    ${evidence.length ? '<div class="task-demos">'+evidence.map(d=>
      `<a href="#m/${milestone}/${demoKey(d)}">${escape(d.label||d.title)} ${icon("next")}</a>`).join("")+'</div>' : ""}
    <div class="task-meta"><small>${edits[id] ? "Local · " : ""}${id}</small>
      <select class="${state}" data-task="${id}" aria-label="Status of task ${id}">
        ${Object.entries(statuses).map(([code, name]) =>
          `<option value="${code}" ${state === code ? "selected" : ""}>${name}</option>`
        ).join("")}
      </select>
    </div>
  </article>`;
}

function storageHint() {
  return `<div class="hint"><span>${memoryOnly ? "Edits last until refresh." : "Edits stay in this browser."}
    The project file keeps the recorded results.</span>
    ${Object.keys(edits).length ? '<button class="text-link" data-reset>Reset local edits</button>' : ""}
  </div>`;
}

function checklist(m) {
  return `<div class="section-head"><h2>Task checklist</h2>
      <a class="text-link" href="#board/${m.id}">Open board ${icon("external")}</a>
    </div>
    ${storageHint()}
    ${m.epics.map(epic => `<section class="epic">
      <h3><span class="mono">Epic</span>${epic.name}</h3>
      <div>${epic.stories.map(([story]) => `<div class="story-group">
        <h4><span class="mono">Story</span>${story}</h4>
        ${forMilestone(m.id).filter(t => t.story === story).map(t => taskItem(t, false)).join("")}
      </div>`).join("")}</div>
    </section>`).join("")}`;
}

function milestonePage(m) {
  return `<section class="wrap intro detail">
    <div>
      <a class="eyebrow" href="#overview">${icon("back")} Milestone ${pad(m.id)} / 05</a>
      <h1>${m.title}</h1>
      <p>${m.goal}</p>
    </div>
    <aside id="detail-progress">${progressDetail(m.id)}</aside>
  </section>
  ${demoSection(m)}
  ${data.updates.some(u => +u.milestone === m.id) ? `<section class="section wrap">
    <div class="section-head"><h2>Updates</h2><a class="text-link" href="#updates/${m.id}">All updates ${icon("next")}</a></div>${timeline(m.id,4)}</section>` : ""}
  <section class="section wrap" id="checklist">${checklist(m)}</section>
  <nav class="wrap prev-next" aria-label="Adjacent milestones">
    <a class="text-link" href="${m.id > 1 ? "#m/" + (m.id - 1) : "#overview"}">
      ${icon("back")} ${milestones[m.id - 2]?.title || "Overview"}
    </a>
    <a class="text-link" href="${m.id < milestones.length ? "#m/" + (m.id + 1) : "#overview"}">
      ${milestones[m.id]?.title || "Overview"} ${icon("next")}
    </a>
  </nav>`;
}

function milestoneFilter() {
  return `<select id="filter" aria-label="Filter by milestone">
    <option value="">All milestones</option>
    ${milestones.map(m => `<option value="${m.id}" ${current === m ? "selected" : ""}>M${pad(m.id)} · ${m.title}</option>`).join("")}
  </select>`;
}

function boardPage() {
  const items = forMilestone(current?.id);
  const filtered = items.filter(t => (!epic || t.epic===epic) && taskMatch(t,search));
  const s = taskSummary(filtered, status);
  return `<section class="wrap intro">
    <div class="eyebrow" id="result-count" aria-live="polite">${s.done} of ${s.total} tasks complete</div>
    <h1>Task board</h1>
    <div class="toolbar">
      ${milestoneFilter()}
      <select id="epic" aria-label="Filter by epic">
        <option value="">All epics</option>
        ${[...new Set(items.map(t => t.epic))].map(name =>
          `<option ${epic === name ? "selected" : ""}>${name}</option>`
        ).join("")}
      </select>
      <input type="search" id="task-search" aria-label="Find tasks" placeholder="Place, task or ID" value="${escape(search)}">
      ${current ? `<a href="#m/${current.id}" class="text-link">View milestone ${icon("next")}</a>` : ""}
    </div>
    ${storageHint()}
    <div class="board">${Object.entries(statuses).map(([code, label]) => {
      const list = filtered.filter(t => status[t.id] === code);
      return `<section class="column" data-drop="${code}">
        <h2><span class="state ${code}">${label}</span><small>${list.length}</small></h2>
        ${list.map(t => taskItem(t, true)).join("") || '<div class="empty">No tasks</div>'}
      </section>`;
    }).join("")}</div>
  </section>`;
}

function renderPage() {
  if (page === "m") return milestonePage(current);
  if (page === "board") return boardPage();
  if (page === "updates") return updatesPage();
  return overview();
}

function navigate() {
  const [name, id, demo] = location.hash.slice(1).split("/");
  const switchingDemo = name === "m" && page === "m" && current?.id === +id;
  const previousY = window.scrollY;
  page = ["board", "updates", "m"].includes(name) ? name : "overview";
  current = milestones.find(m => m.id === +id);
  if (page === "m" && !current) page = "overview";
  demoIndex = current ? selectedDemo(demos(current.id),demo) : 0;
  const heading = { m: current?.title, board: "Task board", updates: "Updates", overview: "Hakone Skyline" };
  document.title = `${heading[page]} · Touge`;
  epic = "";
  search = "";
  menu.open = false;
  $("#map-modal").close();
  document.querySelectorAll(".mast nav > a, .mast details").forEach(a => {
    if (a.getAttribute("href") === "#" + page || (a === menu && page === "m")) {
      a.setAttribute("aria-current", "page");
    } else a.removeAttribute("aria-current");
  });
  updateMenu();
  main.innerHTML = renderPage();
  loadPreview();
  main.focus({ preventScroll: true });
  window.scrollTo(0, switchingDemo ? previousY : 0);
}

document.addEventListener("click", event => {
  if (event.target.closest(".skip")) {
    event.preventDefault();
    main.focus();
  }
  if (!menu.querySelector("summary").contains(event.target)) menu.open = false;
  const more=$("#more-demos");
  if(more && (!event.target.closest("#more-demos") || event.target.closest("#more-demos nav a")))more.open=false;
  if (event.target.closest("[data-map]")) openMap(route);
  if (event.target.closest("[data-reset]") && confirm("Reset all browser edits to the recorded project status?")) {
    edits = {};
    saveEdits("Restored recorded project status");
  }
});

document.addEventListener("keydown", event => {
  const more=$("#more-demos");
  if(event.key==="Escape" && more?.open) {
    more.open=false;
    more.querySelector("summary").focus();
  }
  if (event.key === "Escape" && menu.open) {
    menu.open = false;
    menu.querySelector("summary").focus();
  }
});

main.addEventListener("input", ({target})=>{
  if(target.id==="demo-search") {
    const links=[...main.querySelectorAll(".library-list nav a")];
    for(const link of links)link.hidden=!matches(link.textContent,target.value);
    $("#no-demos").hidden=links.some(link=>!link.hidden);
  } else if(target.id==="task-search") {
    search=target.value;
    const next=document.createElement("template");
    next.innerHTML=boardPage();
    $(".board").replaceWith(next.content.querySelector(".board"));
    $("#result-count").textContent=next.content.querySelector("#result-count").textContent;
  }
});

main.addEventListener("change", ({ target }) => {
  const id = target.dataset.task;
  if (id) {
    if (target.type === "checkbox") {
      const previous = edits[id]?.prior || "todo";
      setStatus(id, target.checked ? "done" : previous);
    } else setStatus(id, target.value);
  } else if (target.id === "filter") {
    location.hash = page + (target.value ? "/" + target.value : "");
  } else if (target.id === "epic") {
    epic = target.value;
    main.innerHTML = boardPage();
    $("#epic").focus({ preventScroll: true });
  }
});

let dragged;
main.addEventListener("dragstart", event => {
  dragged = event.target.closest(".tile")?.dataset.id;
  if (dragged) event.dataTransfer.setData("text/plain", dragged);
});
main.addEventListener("dragover", event => {
  const column = event.target.closest(".column");
  if (!dragged || !column) return;
  event.preventDefault();
  document.querySelectorAll(".column").forEach(c => c.classList.toggle("target", c === column));
});
main.addEventListener("drop", event => {
  const column = event.target.closest(".column");
  if (dragged && column) {
    event.preventDefault();
    column.classList.remove("target");
    setStatus(dragged, column.dataset.drop);
    dragged = null;
  }
});
main.addEventListener("dragend", () => {
  dragged = null;
  $(".target")?.classList.remove("target");
});

async function json(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw Error(`${path} returned ${response.status}`);
  return response.json();
}

async function start() {
  const progress = await json("progress.json");
  const signature = JSON.stringify(progress);
  data = { stats: [], demos: [], updates: [], status: {}, ...progress };
  data.updates.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  recorded = effectiveStatus(data.status, {});
  edits = loadEdits();
  status = effectiveStatus(recorded, edits);
  if (data.updated) $("#date").textContent = "Updated " + date(data.updated);
  try {
    route = prepareRoute(await json(data.route || "route.geojson"), data.pilot);
  } catch (error) {
    console.warn("Route overlay unavailable", error);
  }
  window.addEventListener("hashchange", navigate);
  window.addEventListener("storage", event => {
    if (event.key === key) { edits = loadEdits(); updateTasks(); }
  });
  navigate();
  // Avoid interrupting a running 3D view or unsaved scenery review notes.
  const refresh = $("#refresh");
  refresh.onclick = () => location.reload();
  async function checkUpdates() {
    if (document.hidden || !refresh.hidden) return;
    try {
      const next = await json("progress.json");
      refresh.hidden = JSON.stringify(next) === signature;
    } catch { /* Local server may be restarting between builds. */ }
  }
  document.addEventListener("visibilitychange", checkUpdates);
  setInterval(checkUpdates, 30000);
}

start().catch(error => {
  console.error(error);
  main.innerHTML = `<section class="wrap intro"><h1>Project unavailable</h1>
    <p>Check the local server and progress.json, then reload the page.</p>
    <p>${escape(error.message)}</p></section>`;
});
