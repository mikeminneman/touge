// Preserve older numeric links. Named entries keep new links stable as the
// team adds views at the front of an active milestone.
export function demoKey(demo) {
  return demo.key || demo.title.toLowerCase().normalize("NFKD")
    .replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"").replace(/^(?=[0-9])/,"view-");
}
export function selectedDemo(items,key) {
  if (key && /^\d+$/.test(key) && items[Number(key)]) return Number(key);
  const index=items.findIndex(d=>demoKey(d)===key);
  return index!==-1 ? index : Math.max(0,items.findIndex(d=>d.start));
}

function normalized(text) {
  return text.normalize("NFKC").toLowerCase().replace(/(\d),(?=\d{3})/g,"$1")
    .replace(/[\u2010-\u2015-]/g," ");
}
export function matches(text,query) {
  const corpus=normalized(text);
  return normalized(query).split(/\s+/).every(token=>corpus.includes(token));
}
export function taskMatch(task,query) {
  return matches([task.id,task.title,task.epic,task.story].join(" "),query);
}
export function related(items,id) {
  return items.filter(d=>d.tasks?.includes(id));
}
