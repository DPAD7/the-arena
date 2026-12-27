import { store } from "./_store.js";
/* The double tap on the back of his phone: a placed DraftKings bet, read off
   a screenshot and put in the wallet (Jose, Oct 17, 2026: "just do the double
   tap reader").

   The phone's shortcut takes the screenshot, saves it to Photos as before,
   and reads its text on the phone. Only a screenshot showing a DraftKings
   bet ID is sent here, so nothing else he screenshots ever leaves the phone
   and nothing else costs a cent.

   Here Claude reads the slip -- legs, prices, wager, payout, boost, bet ID --
   and the reading is kept in the store. A bet already in the wallet is
   answered at once and read no further. The reading is then handed to
   .github/workflows/slip.yml, which ties each leg to its game and DraftKings'
   own selection id the way the wallet's legs are always tied (build/slip_track.py),
   and posts the bet to /bets. The site cannot do that part itself:
   DraftKings turns away anything that does not shake hands like Chrome.

     POST /slip?k=<key>   {"image": <base64 JPEG or PNG>}
                       -> {"say": "OSU, NU, TEX · $100 pays $348", "bets": n}
     GET  /slip?key=<bet id>        x-ask-secret: S   (the run reads it back)

   ADD BET on the board (Dec 26, 2026) is the same reader in two steps, for
   DraftKings and Fanatics, and for a slip that runs past one screen:

     POST /slip?k=<key>   {"reading": {book, bets}, "hold": true}
                       -> {"hold": <key>}   read, kept, and the run started
                          with hold: it ties the legs, finds a bet already on
                          the board, and writes nothing
     GET  /slip?k=<key>&tied=<key>  -> {"wait": true} until the run answers,
                          then {"bets": [{bet, show, book, have, fill}]} --
                          the page posts the bet to /bets only when ADD BET
                          is tapped
     POST /slip  {"tied": <key>, "result": {...}}   x-ask-secret: S (the run)

   The model's key is ANTHROPIC_API_KEY, a Pages secret he set himself. At
   most DAY_CAP readings a day, so the month's free credit is never passed.
*/
const REPO = "DPAD7/the-arena";
const FLOW = "slip.yml";
const MODEL = "claude-sonnet-5-5";
const DAY_CAP = 50;

function ok(body, status) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: { "content-type": "application/json", "cache-control": "no-store" }
  });
}

function signed(request, env) {
  const said = request.headers.get("x-ask-secret") || "";
  const want = env.ASK_SECRET || "";
  if (!want || said.length !== want.length) return false;
  let diff = 0;
  for (let i = 0; i < want.length; i++) diff |= said.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

function today() {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
  }).format(new Date());
}

const ASK = `These are screenshots of one sportsbook's placed bets (DraftKings or Fanatics Sportsbook: My Bets, or the bet-placed receipt). Several images may be the same bet scrolled or opened: put together what they show of each bet, matching by leg count, bet type and odds; never list one bet twice.
Read every placed bet. Return JSON only, no prose, in exactly this shape:
{"book":"DraftKings|Fanatics","bets":[{"bet_id":"DK639278387459988247","type":"Single|Parlay|SGP|SGPx|SGP+","legs_said":3,
  "odds":"+248","was":"+165","boost":"50% Parlay Boost","wager":100.00,"topay":348.00,
  "placed":"2026-10-17T10:24:40","placed_text":"Today 7:50pm","result":"open","legs":[
   {"who":"Ohio State","team":"","market":"Moneyline","line":"","odds":"-162","game":"OSU vs IND","league":"","group":"","when":"Today 12:00 PM","status":"open"},
   {"who":"Julian Sayin","team":"OSU","market":"Passing Touchdowns","line":"2+","odds":"-155","game":"OSU vs IND","league":"","group":"1","when":"","status":"open"}]}]}
Rules: "who" is the team or person exactly as written; "team" is the club tag in brackets after a person, else "".
"market" is the market as written (Moneyline, Money Line, Spread, Total, Passing Touchdowns, Three Pointers Made, Points, Rebounds, Assists, Anytime Touchdown Scorer, Method of Victory...).
"line" is the pick's own line as written ("2+", "Over 47.5", "-3.5", "By KO/TKO"), "" for a moneyline.
"game" is the leg's game as the slip shows it: the two clubs of the score box under the leg, or of its group's header ("DEN at GSW"), written "A vs B"; "" if not shown.
"league" is the league only where the slip writes it (NBA, NFL, NCAAF, UFC, Boxing), else "".
"group": on a slip made of several same-game groups ("2 Leg SGP", "3 Leg SGP" inside an SGP+ or SGPx), the number of the leg's group, "1", "2"...; "" for a leg in no group.
"was" is the price before a boost, "" if none. "boost" as written, "" if none. "legs_said" is the leg count the slip states ("5 Leg", "3 PICK PARLAY"), else the legs you read.
"status": "won" for a green check, "lost" for a red mark, "void" where the leg says VOID, PUSH or REFUNDED, else "open". "result" is the whole bet as the slip says: "won", "lost", "cashed out", else "open".
"placed" in ISO local time only if a full date and time is shown, else ""; "placed_text" is the placed line exactly as written ("Today 7:50pm"), else "".
"odds", "wager" and "topay" are the bet's own price, stake and payout exactly as shown. Use "" or null for anything not visible. Never work out or guess a value that is not on the screen: no computed odds, wager or payout.
A bet whose legs are shown only as icons (a folded card: no team or player name on any image) is left out entirely; a bet is read only where every leg's name can be seen.
"bet_id" is the Bet ID as written, "" if none is visible. If the images show no placed bet, return {"book":"","bets":[]}.`;

async function read(env, list) {
  const content = list.map(b64 => ({ type: "image", source: { type: "base64",
    media_type: b64.startsWith("/9j/") ? "image/jpeg" : "image/png", data: b64 } }));
  content.push({ type: "text", text: ASK });
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "x-api-key": env.ANTHROPIC_API_KEY,
      "anthropic-version": "2023-06-01",
      "content-type": "application/json"
    },
    /* thinking is the model's own (adaptive), so the room is for it and the
       answer both; a long slip was cut off at 2,000 */
    body: JSON.stringify({
      model: MODEL,
      max_tokens: 12000,
      output_config: { effort: "medium" },
      messages: [{ role: "user", content: content }]
    })
  });
  if (!r.ok) throw new Error("Claude said " + r.status + ": " + (await r.text()).slice(0, 200));
  const d = await r.json();
  if (d.stop_reason === "refusal" || d.stop_reason === "max_tokens") throw new Error("the reading stopped (" + d.stop_reason + ")");
  const text = (d.content || []).filter(c => c.type === "text").map(c => c.text || "").join("");
  const m = text.match(/\{[\s\S]*\}/);
  if (!m) throw new Error("no JSON in the reading");
  return JSON.parse(m[0]);
}

/* the board's key, the one /bets and /state ask for: the two-step way writes
   to nothing, but it spends a reading */
function allowed(request, env) {
  if (!env.STATE_KEY) return true;
  const said = new URL(request.url).searchParams.get("k") || request.headers.get("x-arena-key") || "";
  return said === env.STATE_KEY;
}

async function sentIds(env) {
  let list = [];
  try { list = JSON.parse((await store(env).get("dkbets:sent")) || "[]"); } catch (e) {}
  return new Set(list.map(b => String(b.id || "")));
}

function money(n) { return "$" + (Math.round(Number(n || 0) * 100) / 100).toFixed(2).replace(/\.00$/, ""); }

function short(bet) {
  const names = (bet.legs || []).map(l => {
    const w = String(l.who || "").trim();
    const last = w.split(" ").pop();
    return l.team ? last + " " + (l.line || "") : w;
  }).map(s => s.trim()).slice(0, 4).join(", ");
  return names + " · " + money(bet.wager) + " pays " + money(bet.topay);
}

async function dispatch(env, key, hold) {
  const r = await fetch("https://api.github.com/repos/" + REPO + "/actions/workflows/" + FLOW + "/dispatches", {
    method: "POST",
    headers: {
      "authorization": "Bearer " + env.GH_TOKEN,
      "accept": "application/vnd.github+json",
      "x-github-api-version": "2022-11-28",
      "user-agent": "the-arena-slip",
      "content-type": "application/json"
    },
    body: JSON.stringify({ ref: "main", inputs: hold ? { key: key, hold: "1" } : { key: key } })
  });
  if (r.status !== 204 && r.status !== 200) throw new Error("GitHub said " + r.status);
}

/* a DraftKings share link pasted on the wallet: the post carries the whole
   bet as the book holds it, read here with no login, and handed to
   share.yml (build/dk_share.py) to tie each leg to the board (Jose, Oct 17,
   2026: "a place to put the shared link and then it does it on its own") */
async function fromLink(env, link) {
  const m = /draftkings\.com\/social\/post\/([0-9a-f-]{36})/.exec(link || "");
  if (!m) return ok({ say: "That isn't a DraftKings bet link." }, 400);
  const r = await fetch("https://api.draftkings.com/comments/feed/post/details.json", {
    method: "POST", headers: { "content-type": "application/json", origin: "https://sportsbook.draftkings.com",
                               referer: "https://sportsbook.draftkings.com/" },
    body: JSON.stringify({ postKey: m[1] })
  });
  let bet = null;
  try {
    const d = await r.json();
    for (const e of (d.post || {}).postEntries || []) {
      let props = (e.metadataProperties || {}).properties || [];
      if (!Array.isArray(props)) props = [props];
      for (const p of props) if (p.name === "betJSON") bet = JSON.parse(atob(p.value));
    }
  } catch (e) {}
  /* DraftKings may turn the site away; the run on GitHub reads it either way */
  const id = bet && bet.betId ? "board-dk" + bet.betId : "";
  if (id && (await sentIds(env)).has(id)) return ok({ say: "Already in your wallet.", bets: 0 });
  const legs = bet ? (bet.combinationOutcomes || []).reduce((n, o) => n + ((o.nestedSGPSelections || []).length || 1), 0) : 0;
  const r2 = await fetch("https://api.github.com/repos/" + REPO + "/actions/workflows/share.yml/dispatches", {
    method: "POST",
    headers: { "authorization": "Bearer " + env.GH_TOKEN, "accept": "application/vnd.github+json",
               "x-github-api-version": "2022-11-28", "user-agent": "the-arena-slip", "content-type": "application/json" },
    body: JSON.stringify({ ref: "main", inputs: { link: "https://sportsbook.draftkings.com/social/post/" + m[1] } })
  });
  if (r2.status !== 204 && r2.status !== 200) return ok({ say: "Read it, but could not start the tracker." }, 502);
  return ok({ say: bet ? legs + " legs · " + money(bet.stake) + " pays " + money(bet.potentialPayout) + " · in your wallet in a minute"
                       : "Got it · in your wallet in a minute", bets: 1, id });
}

function idOf(book, betId) {
  const digits = String(betId || "").replace(/\D/g, "");
  return /fanatics/i.test(book || "") ? "board-fan-" + digits : "board-dk" + digits;
}

/* ADD BET (Dec 26, 2026): the phone reads its own screenshots (lib/ocr and
   slipread.js) and sends only the reading; no picture comes here and no model
   reads one. The reading is checked field by field, kept, and tied by the
   run; nothing goes on the board from here. */
const TXT = /^[\p{L}\p{N} .'\-+&\/()]*$/u;
const PRICE = /^[+\-]\d{3,6}$/;
function tidy(reading) {
  const str = (v, n) => { const x = String(v == null ? "" : v).trim(); if (x.length > n || !TXT.test(x)) throw new Error("text"); return x; };
  const cash = v => { if (v == null || v === "") return null; const x = Number(v); if (!isFinite(x) || x <= 0 || x > 1e6) throw new Error("money"); return Math.round(x * 100) / 100; };
  const price = v => { const x = String(v || "").trim(); if (x && !PRICE.test(x)) throw new Error("price"); return x; };
  const book = ["Fanatics", "DraftKings"].find(b => b === (reading && reading.book));
  const list = reading && Array.isArray(reading.bets) ? reading.bets : [];
  if (!book || !list.length || list.length > 6) throw new Error("bets");
  return list.map(b => {
    const legs = Array.isArray(b.legs) ? b.legs : [];
    if (!legs.length || legs.length > 40) throw new Error("legs");
    const id = String(b.bet_id || "");
    if (id && !/^\d{8,24}$/.test(id)) throw new Error("id");
    const type = ["Single", "Parlay", "SGP", "SGP+"].find(t => t === b.type);
    if (!type) throw new Error("type");
    const loose = !id || !!b.unplaced;
    return {
      bet_id: id, book: book, type: type, legs_said: Math.min(40, Math.max(0, parseInt(b.legs_said, 10) || 0)),
      odds: price(b.odds), was: "", boost: "",
      /* a slip not placed yet has no wager, whatever is sent */
      wager: b.unplaced ? null : cash(b.wager), topay: b.unplaced ? null : cash(b.topay),
      placed: "", placed_text: String(b.placed_text || "").replace(/[^\w :\/,.\-]/g, "").slice(0, 40), result: "open", unplaced: !!b.unplaced && loose,
      edited: !!b.edited,
      /* what the slip says it holds: the run checks the matched legs against it */
      head: b.head && typeof b.head === "object" ? { n: Math.min(40, Math.max(0, parseInt(b.head.n, 10) || 0)), odds: price(b.head.odds) } : null,
      groups: (Array.isArray(b.groups) ? b.groups : []).slice(0, 20).map(g => {
        const gid = String((g && g.id) || "");
        if (!/^\d{1,2}$/.test(gid)) throw new Error("group");
        return { id: gid, n: Math.min(40, Math.max(0, parseInt(g.n, 10) || 0)), odds: price(g.odds), game: str(g.game, 90) };
      }),
      notes: (Array.isArray(b.notes) ? b.notes : []).slice(0, 12).map(n => String(n).replace(/[<>&"]/g, " ").slice(0, 160)),
      legs: legs.map(l => {
        const who = str(l.who, 60), line = String(l.line || "").trim();
        if (who.length < 2) throw new Error("who");
        if (line && !/^(\d{1,3}\+|(Over|Under|O|U) ?\d{1,3}(\.\d)?)$/i.test(line)) throw new Error("line");
        const group = String(l.group || "");
        if (!/^\d{0,2}$/.test(group)) throw new Error("group");
        const market = str(l.market, 60);
        if (!market) throw new Error("market");
        return { who: who, team: "", market: market, line: line, odds: price(l.odds), game: str(l.game, 90), league: str(l.league, 8),
                 group: group, when: String(l.when || "").replace(/[^\w :\/,.\-]/g, "").slice(0, 40), status: l.status === "void" ? "void" : "open", over: !!l.over };
      })
    };
  });
}

async function held(request, env, body) {
  if (!allowed(request, env)) return ok({ say: "Not allowed." }, 403);
  let bets;
  try { bets = tidy(body.reading); } catch (e) { return ok({ say: "Could not read that slip" }, 400); }
  const dayKey = "slip:day:" + today();
  const used = parseInt((await store(env).get(dayKey)) || "0", 10) || 0;
  if (used >= DAY_CAP) return ok({ say: "Today's " + DAY_CAP + " slip readings are used up." }, 429);
  await store(env).put(dayKey, String(used + 1), { expirationTtl: 3 * 86400 });
  const key = "h" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  await store(env).put("slip:read:" + key, JSON.stringify({ at: Date.now(), bets: bets }), { expirationTtl: 7 * 86400 });
  try { await dispatch(env, key, true); } catch (e) { return ok({ say: "Could not read that slip" }, 502); }
  return ok({ hold: key, bets: bets.length });
}

export async function onRequestPost({ request, env }) {
  let body = null;
  try { body = await request.json(); } catch (e) { return ok({ say: "That screenshot did not come through." }, 400); }
  /* the run's answer to a held reading */
  if (body && body.tied) {
    if (!signed(request, env)) return ok({ error: "no" }, 403);
    await store(env).put("slip:tied:" + String(body.tied), JSON.stringify(body.result || {}), { expirationTtl: 86400 });
    return ok({ ok: true });
  }
  if (body && body.link) return fromLink(env, body.link);
  const hold = !!(body && body.hold);
  if (hold) return held(request, env, body);
  if (!env.ANTHROPIC_API_KEY) return ok({ say: "The slip reader has no key yet." }, 500);
  const clean = x => String(x || "").replace(/^data:[^,]*,/, "").replace(/\s+/g, "");
  const list = (body && Array.isArray(body.images) ? body.images : [body && body.image]).map(clean).filter(x => x.length >= 1000).slice(0, 6);
  if (!list.length) return ok({ say: "That screenshot did not come through." }, 400);

  const dayKey = "slip:day:" + today();
  const used = parseInt((await store(env).get(dayKey)) || "0", 10) || 0;
  if (used >= DAY_CAP) return ok({ say: "Today's " + DAY_CAP + " slip readings are used up." }, 429);
  await store(env).put(dayKey, String(used + 1), { expirationTtl: 3 * 86400 });

  let got;
  try { got = await read(env, list); } catch (e) { return ok({ say: "Could not read the slip: " + e.message }, 502); }
  const all = got && Array.isArray(got.bets) ? got.bets : [];
  all.forEach(b => { if (!b.book) b.book = got.book || "DraftKings"; });

  const bets = all.filter(b => /\d{8,}/.test(String(b.bet_id || "")));
  if (!bets.length) return ok({ say: "No placed DraftKings bet on that screen.", bets: 0 });

  const have = await sentIds(env);
  const said = [], fresh = [];
  for (const bet of bets) {
    const id = idOf(bet.book, bet.bet_id);
    bet.id = id;
    if (have.has(id)) { said.push("Already in the wallet: " + short(bet)); continue; }
    const n = (bet.legs || []).length;
    if (bet.legs_said && n < bet.legs_said) {
      said.push("Only " + n + " of " + bet.legs_said + " legs showed. Scroll so the whole slip is on screen and tap again.");
      continue;
    }
    fresh.push(bet);
    said.push(short(bet));
  }
  if (fresh.length) {
    const key = fresh.map(b => b.id.replace(/^board-(fan-|dk)/, "")).join("-");
    await store(env).put("slip:read:" + key, JSON.stringify({ at: Date.now(), bets: fresh }), { expirationTtl: 7 * 86400 });
    try { await dispatch(env, key); } catch (e) { return ok({ say: "Read it, but could not start the tracker: " + e.message }, 502); }
  }
  return ok({ say: said.join("\n"), bets: fresh.length });
}

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  /* the page, waiting on a held reading */
  const tied = url.searchParams.get("tied");
  if (tied) {
    if (!allowed(request, env)) return ok({ error: "no" }, 403);
    const got = await store(env).get("slip:tied:" + tied);
    return got ? new Response(got, { headers: { "content-type": "application/json", "cache-control": "no-store" } }) : ok({ wait: true });
  }
  if (!signed(request, env)) return ok({ error: "no" }, 403);
  const key = url.searchParams.get("key") || "";
  const held = await store(env).get("slip:read:" + key);
  return held ? new Response(held, { headers: { "content-type": "application/json", "cache-control": "no-store" } }) : ok({ error: "none" }, 404);
}
