// Shared helpers for the local benchmark sites (docs/BENCH_WEB.md). Plain JS, no framework.
const qs = (k) => new URLSearchParams(location.search).get(k);
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const money = (x) => "$" + Number(x).toFixed(2);
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function say(text, bad) {  // the page's status line (role=status)
  const s = $("status");
  s.textContent = text;
  s.className = bad ? "bad" : "ok";
}
