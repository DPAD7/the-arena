import { store } from "./_store.js";
/* One book's refresh, from the Leagues page's Sportsbooks (Dec 19, 2026).

   POST /bookask        {"book": "fan" | "czr" | "scr", "legs": [DraftKings id, ...]}
                     -> {"key": K, "state": "running"}
   GET  /bookask?key=K  -> {"key": K, "state": "running" | "done" | "failed"}

   It starts .github/workflows/books.yml, which reads only that book for only
   those legs (build/books.py --book), keeps what it found in site/books.json
   and deploys it; the page reloads books.json while the run is out and its
   slip button fills in when the legs come. Like /ask it answers without a
   key: what it can do is start a run over at most MOST_LEGS legs, once per
   set in flight, at most RUNS_AN_HOUR an hour.
*/
const REPO = "DPAD7/the-arena";
const FLOW = "books.yml";
const RUNS_AN_HOUR = 20;
const MOST_LEGS = 40;
const NO_RUN_MS = 3 * 60 * 1000;

function ok(body, status) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: { "content-type": "application/json", "cache-control": "no-store" }
  });
}

function github(env, path, init) {
  return fetch((env.GH_API || "https://api.github.com") + "/repos/" + REPO + path, Object.assign({}, init, {
    headers: {
      "authorization": "Bearer " + env.GH_TOKEN,
      "accept": "application/vnd.github+json",
      "x-github-api-version": "2022-11-28",
      "user-agent": "the-arena-bookask",
      "content-type": "application/json"
    }
  }));
}

function today() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
  }).format(new Date());
}

async function keyFor(book, legs) {
  const bytes = new TextEncoder().encode(book + "|" + legs.join(","));
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return today() + "-" + Array.from(hash.slice(0, 6), b => b.toString(16).padStart(2, "0")).join("");
}

/* a DraftKings selection id: 0ML84695512_3, 0QA397703079#2404999562_13L88808Q1-2015862131Q20 */
function legsOf(list) {
  if (!Array.isArray(list)) return [];
  const seen = new Set();
  for (const one of list) {
    const s = String(one == null ? "" : one).trim();
    if (/^0[A-Za-z0-9#_\-]{5,80}$/.test(s)) seen.add(s);
  }
  return Array.from(seen).sort();
}

async function readJSON(env, key) {
  const held = await store(env).get(key);
  if (!held) return null;
  try { return JSON.parse(held); } catch (e) { return null; }
}

async function runOf(env, rec) {
  if (rec.run) {
    const r = await github(env, "/actions/runs/" + rec.run);
    return r.ok ? await r.json().catch(() => null) : null;
  }
  const since = new Date(rec.at - 60 * 1000).toISOString();
  const r = await github(env, "/actions/workflows/" + FLOW +
    "/runs?event=workflow_dispatch&per_page=20&created=%3E%3D" + encodeURIComponent(since));
  if (!r.ok) return null;
  const d = await r.json().catch(() => ({}));
  for (const run of d.workflow_runs || []) {
    if ((run.display_title || run.name) === "books " + rec.key) return run;
  }
  return null;
}

async function tap(request, env) {
  let body = null;
  try { body = await request.json(); } catch (e) { return ok({ error: "bad" }, 400); }
  const book = String((body && body.book) || "");
  if (["fan", "czr", "scr"].indexOf(book) < 0) return ok({ error: "no such book" }, 400);
  const legs = legsOf(body && body.legs);
  if (!legs.length) return ok({ error: "no legs" }, 400);
  if (legs.length > MOST_LEGS) return ok({ error: "too many legs" }, 400);
  if (!env.GH_TOKEN) return ok({ error: "no GH_TOKEN" }, 500);

  const key = await keyFor(book, legs);
  const slot = "bookask:run:" + key;
  const rec = await readJSON(env, slot);
  const now = Date.now();
  if (rec) {
    let going = now - rec.at < NO_RUN_MS;
    const run = await runOf(env, rec).catch(() => null);
    if (run) going = run.status !== "completed";
    if (going) return ok({ key, state: "running", again: true });
  }
  const hour = "bookask:hour:" + new Date().toISOString().slice(0, 13);
  const count = parseInt((await store(env).get(hour)) || "0", 10) || 0;
  if (count >= RUNS_AN_HOUR) return ok({ key, state: "failed", error: "enough runs this hour" }, 429);
  await store(env).put(hour, String(count + 1), { expirationTtl: 2 * 3600 });

  const r = await github(env, "/actions/workflows/" + FLOW + "/dispatches", {
    method: "POST",
    body: JSON.stringify({ ref: "main", inputs: { book, legs: legs.join(","), key }, return_run_details: true })
  });
  let run = null;
  if (r.status === 200) run = ((await r.json().catch(() => ({}))) || {}).workflow_run_id || null;
  else if (r.status !== 204) {
    const why = await r.text().catch(() => "");
    return ok({ key, state: "failed", error: "GitHub said " + r.status + ": " + why.slice(0, 200) }, 502);
  }
  await store(env).put(slot, JSON.stringify({ key, book, legs, at: now, run }), { expirationTtl: 2 * 86400 });
  return ok({ key, state: "running", again: false });
}

async function poll(url, env) {
  const key = url.searchParams.get("key") || "";
  if (!/^\d{4}-\d{2}-\d{2}-[0-9a-f]{12}$/.test(key)) return ok({ error: "no key" }, 400);
  const slot = "bookask:run:" + key;
  const rec = await readJSON(env, slot);
  if (!rec) return ok({ key, state: "failed", error: "no such tap" }, 404);
  const run = await runOf(env, rec).catch(() => null);
  if (run && !rec.run && run.id) {
    rec.run = run.id;
    await store(env).put(slot, JSON.stringify(rec), { expirationTtl: 2 * 86400 });
  }
  let state = "running";
  if (run && run.status === "completed") state = run.conclusion === "success" ? "done" : "failed";
  else if (!run && Date.now() - rec.at > NO_RUN_MS) state = "failed";
  return ok({ key, state });
}

export async function onRequest({ request, env }) {
  if (!env.ARENA) return ok({ error: "no store" }, 500);
  const url = new URL(request.url);
  if (request.method === "GET") return poll(url, env);
  if (request.method === "POST") return tap(request, env);
  return new Response("no", { status: 405 });
}
