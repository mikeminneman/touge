const $ = id => document.getElementById(id);
const el = (tag, text = "") => Object.assign(document.createElement(tag), {textContent: text});
const metres = value => value.toFixed(1) + " m";
const estimated = span => span.method === "raised_return_continuation";

async function read(file) {
  const response = await fetch("generated/" + file, {cache:"no-store"});
  if (!response.ok) throw Error("Missing " + file);
  return response.json();
}

function railTrack(label, coverage) {
  const {length, covered, percent, longest, spans} = coverage;
  const row = el("div");
  row.className = "row";
  const title = el("span", label + " · " + percent.toFixed(1) + "%");
  title.className = "railname";
  row.append(title, el("small", metres(covered) + " covered · Longest gap " + metres(longest)));
  const track = el("div");
  track.className = "track";
  for (const span of spans) {
    const block = el("span");
    block.className = estimated(span) ? "inferred" : "trace";
    if (estimated(span)) $("inferred").hidden = false;
    block.style.left = 100 * span.from / length + "%";
    block.style.width = 100 * (span.to - span.from) / length + "%";
    block.title = metres(span.from) + " to " + metres(span.to) +
      (estimated(span) ? " · Inferred" : " · Raised returns") +
      (span.offset > 0 ? " · Up to " + Math.round(span.offset * 100) + " cm outward" : "");
    track.append(block);
  }
  const cursor = el("i");
  cursor.className = "cursor";
  track.append(cursor);
  $("coverage").append(row, track);
  return distance => {
    cursor.hidden = !Number.isFinite(distance) || distance < 0 || distance > length;
    if (!cursor.hidden) cursor.style.left = 100 * distance / length + "%";
  };
}

function timeline(drive, prepared) {
  const d = drive.coverage, p = prepared?.coverage;
  const positions = [railTrack(drive.title + " · Driven", d)];
  const profile = row => JSON.stringify(row.spans.map(s => [s.from, s.to, s.method, s.offset]));
  if (drive.frame && prepared?.frame === drive.frame && p && p.side === d.side &&
      Math.abs(p.length - d.length) < 0.01 && profile(d) !== profile(p)) {
    positions.push(railTrack(prepared.title || "Prepared build", p));
  }
  $("rails").textContent = "Guardrails · " + d.side + " side";
  $("finish").textContent = "Finish · " + metres(d.length);
  $("detail").textContent = "Bars show rail placement along the timed road. The orange mark estimates the car position from the HUD." +
    (positions.length === 2 ? " Photos on this page show Drive 03. The second track can include provisional visual offsets." : "");
  return distance => positions.forEach(place => place(distance));
}

function zoom(full, x = 0.5, y = 0.5) {
  const screen = $("screen");
  screen.classList.toggle("full", full);
  $("zoom").setAttribute("aria-pressed", String(full));
  $("zoom").textContent = full ? "Fit image" : "Actual size";
  screen.scrollLeft = full ? x * screen.scrollWidth - screen.clientWidth / 2 : 0;
  screen.scrollTop = full ? y * screen.scrollHeight - screen.clientHeight / 2 : 0;
}

function gallery(drive, place) {
  const {shots} = drive;
  const photo = $("photo"), strip = $("strip");
  let index = 0;
  const buttons = shots.map((shot, i) => {
    // Accept only local files within the private generated drive directory.
    if (!/^generated\/drive\d+\/[\w-]+\.(?:jpe?g|png)$/i.test(shot.src)) throw Error("Invalid private image path");
    const button = el("button");
    button.setAttribute("aria-label", "Screenshot " + (i + 1) + " · " + shot.timer);
    button.append(Object.assign(el("img"), {alt:"", src:shot.src}), el("span", String(i+1).padStart(2,"0")));
    button.onclick = () => show(i);
    strip.append(button);
    return button;
  });
  function show(i) {
    buttons[index].removeAttribute("aria-current");
    index = (i + shots.length) % shots.length;
    const shot = shots[index], button = buttons[index];
    button.setAttribute("aria-current", "true");
    strip.scrollLeft = button.offsetLeft - (strip.clientWidth - button.offsetWidth) / 2;
    $("count").textContent = (index+1) + " of " + shots.length;
    $("timer").textContent = shot.timer;
    $("note").textContent = shot.note;
    $("distance").textContent = Number.isFinite(shot.timed_m)
      ? "About " + Math.round(shot.timed_m) + " m after timing start" : "Outside timed review";
    $("survey").hidden = !Number.isFinite(shot.station_m);
    if (!$("survey").hidden) {
      $("survey").href = "width.html?s=" + shot.station_m;
      $("survey").textContent = "Survey at " + metres(shot.station_m) + " ↗";
    } else $("survey").removeAttribute("href");
    $("original").href = shot.src;
    $("missing").hidden = true;
    photo.hidden = false;
    photo.alt = shot.note;
    photo.src = shot.src;
    zoom(false);
    place(shot.timed_m);
  }
  photo.onerror = () => { photo.hidden = true; $("missing").hidden = false; };
  photo.onclick = event => zoom(!$("screen").classList.contains("full"),
    event.offsetX / photo.clientWidth, event.offsetY / photo.clientHeight);
  $("zoom").onclick = () => zoom(!$("screen").classList.contains("full"));
  $("prev").onclick = () => show(index-1);
  $("next").onclick = () => show(index+1);
  document.addEventListener("keydown", event => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.key === "Escape") zoom(false);
    if (event.target === $("screen") && $("screen").classList.contains("full")) return;
    if (["ArrowLeft", "ArrowRight"].includes(event.key)) {
      event.preventDefault();
      show(index + (event.key === "ArrowLeft" ? -1 : 1));
      if (strip.contains(event.target)) buttons[index].focus({preventScroll:true});
    }
  });
  show(0);
}

async function start() {
  if (window.self !== window.top) {
    document.body.classList.add("embedded");
    $("back").hidden = true;
  }
  const [drive, prepared] = await Promise.all([
    read("drive-review.json"), read("drive04/review.json").catch(() => read("roadside-review.json").catch(() => null)),
  ]);
  if (!drive.shots?.length) throw Error("No screenshots");
  $("title").textContent = drive.title;
  document.querySelector("main").hidden = false;
  gallery(drive, timeline(drive, prepared));
  $("status").hidden = true;
}
start().catch(() => {
  document.querySelector("main").hidden = true;
  $("status").textContent = "Drive review unavailable. This page needs the private drive log and local screenshots.";
});
