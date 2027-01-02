/* The board's clock.

   GitHub woke every ten minutes, all day, to ask "is anything due?", and on
   most wakes nothing was (Jose, Sep 29, 2026: "why would it go off every 10
   minutes ... there's specific rules to this"). This holds one alarm, set to
   the next moment that matters and nothing between:

     the three sweeps           9, 15, 21 ET           (refresh.py SWEEP_ET)
     before each start          120, 60, 30, 10 minutes (BEFORE: prices, inactives;
                                10 for a starter named at the last minute --
                                Thamel had Woods for Sellers at 7:35, Nov 14, 2026)
     the injury report          3:30-7 p.m. ET, each half hour, on each
                                game's three practice-report days (REPORT_DAYS);
                                the NBA's at each club's report deadlines
                                (nbarep@, Dec 17, 2026)
     a card or a game running   every ten minutes while it runs (the live passes;
                                an NFL game's only when ESPN shows a passer the
                                card does not name, and none once it is final)
     a game's final             from two and a half hours after kickoff, every
                                two minutes until ESPN says final -- then the
                                site saves it (/settled) with no phone open
     the day's last final       one close-out pass (refresh.py --day-end)

   Each wake starts GitHub through the site's /wake (which holds the token),
   naming the moments it serves (the "moments" input, Oct 12, 2026: a run
   queued behind another used to find nothing due and the work was lost),
   and sets the next alarm. The moments come from site/schedule.json, which
   every build writes. A daily cron re-arms it in case an alarm is ever lost.
*/
import { sendPush } from "./push.js";
import { legIndex, readGame, readBout, news, liveLegs, slipState, risks, espnGet, legState, looseState, qbOff, liveGames, isHoop, hoopState, hoopOver, hoopWant, threeSteps, countSteps, hoopPlays, oneEach, breakAdd, breakSay, AVG, hoopAvg, scored, looseStep, clubCounts, manTds, settleVoids, threesOf, shotOf, betState, offBox, satOut } from "./watch.js";
import { LP } from "./legpct.js";
/* the money line of a game in a sport the board does not draw, read
   straight from ESPN's summary: won or lost once it is final, open before */
/* a ticket he cashed out is over: its status and what came back are his
   own word and nothing here rewrites them or says anything more about it.
   Its legs are still settled, each by its own game (Dec 26, 2026) */
const cashed = (b) => /^cash/i.test(String((b && b.status) || ""));
const XPATH = { nba: "basketball/nba", wnba: "basketball/wnba", ncaab: "basketball/mens-college-basketball",
  nhl: "hockey/nhl", mlb: "baseball/mlb", mls: "soccer/usa.1" };
/* and every NBA leg, the props too, off the same summary (hoopState in
   watch.js; Dec 26, 2026). One read of a game serves every leg on it and is
   kept: twenty seconds while it is played, ten minutes once it is final, and
   nothing is asked before the tip. start is the leg's tip where it is known */
const xSeen = {};
const X_GAME_MS = 6 * 3600000;
async function xRead(l, now, start, posts) {
  const path = XPATH[String(l.lgx || "nba").toLowerCase()]; if (!path) return null;
  const gid = String(l.g);
  if (start && now < start - 5 * 60000) return null;
  const had = xSeen[gid];
  if (had) {
    const st = had.state;
    /* a game long over that ESPN will not give, or still calls unplayed: asked
       again every half hour, not every look */
    const stale = start ? now > start + 16 * 3600000 : true;
    const keep = st === "post" ? (now - (posts[gid] || now) < 2 * 60000 ? 20000 : 10 * 60000) : st === "in" ? 20000 : stale ? 30 * 60000 : 60000;
    if (now >= had.at && now - had.at < keep) return had.d;
  }
  let d = null;
  try {
    const r = await espnGet("https://site.api.espn.com/apis/site/v2/sports/" + path + "/summary?event=" + gid);
    d = r.ok ? await r.json() : null;
  } catch (e) { d = null; }
  const c = d && (((d.header || {}).competitions) || [])[0];
  if (!c) d = null;
  const state = c ? ((((c.status || {}).type) || {}).state || "pre") : "none";
  xSeen[gid] = { at: now, d, state };
  for (const k of Object.keys(xSeen)) if (now - xSeen[k].at > 3600000) delete xSeen[k];
  return d;
}
/* NBA.com's last reading of each game (build/nba_live.py), as the look began */
const HOOP = { d: {} };
/* {st, why, state}: the leg's standing and the game's own state.
   posts: when each final was first seen, kept in the clock's own storage (its
   memory does not outlive a quiet minute). A leg is not called lost on the
   first look at a final -- the last basket can reach the box score a moment
   after the horn -- but on a second read, ninety seconds on */
async function xState(l, now, start, posts) {
  const d = hoopOver(await xRead(l, now, start, posts), HOOP.d[String(l.g)], now);
  const c = d && (((d.header || {}).competitions) || [])[0];
  if (!c) return { st: "open", why: "", state: "" };
  const state = (((c.status || {}).type) || {}).state || "pre";
  if (state === "post" && !posts[String(l.g)]) { posts[String(l.g)] = now; posts._moved = true; }
  if (String(l.lgx || "nba").toLowerCase() === "nba") {
    const out = Object.assign(hoopState(l, d), { state });
    const postAt = posts[String(l.g)] || now;
    /* a count already reached cannot be taken back; everything else waits */
    if (state === "post" && now - postAt < 90000 && !out.sure && out.st !== "open")
      return { st: "open", why: "", state: "in" };
    /* over half an hour and still no answer (no such man): held, and not
       asked about again */
    if (state === "post" && out.st === "open" && out.why && now - postAt > 30 * 60000) out.held = out.why;
    return out;
  }
  if (state !== "post") return { st: "open", why: "", state };
  const me = (c.competitors || []).find(x => x.homeAway === (+l.side === 1 ? "home" : "away"));
  return { st: !me ? "open" : me.winner ? "won" : "lost", why: "", state };
}
/* the legs whose count has dropped under what settled them, by first sight */
const LOW = {};
/* "Spencer back to 1/1": the call was changed, one more to go */
function undoSay(bet, l, xs) {
  const t = threesOf(l), who = t ? t.who : String(l.label || l.pick || "").split(/\s+\d/)[0];
  return { tag: "man:" + l.g + ":" + l.pid, key: "undo@" + l.g + "@" + l.pid + "@" + xs.stat + xs.need, type: "leghit",
    title: who + " back to " + ((t && shotOf(l)) || xs.have + " of " + xs.need), body: "The call was changed \u00b7 " + (xs.need - xs.have) + " to go", url: "/#slip=" + bet.id };
}
const SITE = "https://the-arenasports.pages.dev";
// every kind of alert, on until he turns it off (the alert settings)
const PREFS = { td: true, redzone: true, wp: true, final: true, slip: true, leghit: true, pregame: true, change: true, fight: true, recap: true, step: true, sub: true, shot: true, half: true, qtr: true, tip: true, score: true, turnover: true };
const SWEEP_ET = [9, 15, 21];
// the 10 ET hub wake and the DraftKings login touch are gone: the hub readers
// left refresh.py and the login is read on his double tap (Oct 12, 2026)
const PICKS_EVERY = 5 * 60000;       // /state and suggest.json, not every 5-15s tick (Oct 12, 2026)
const BEFORE = [120, 60, 30, 10];
// the NFL's practice reports, by kickoff weekday (0 = Sunday): the report days
const REPORT_DAYS = { 0: [3, 4, 5], 1: [4, 5, 6], 4: [1, 2, 3], 5: [2, 3, 4], 6: [2, 3, 4], 3: [0, 1, 2] };
const MIN = 60000;
const CARD_MS = 6 * 60 * MIN;        // a fight card runs about six hours
const GAME_MS = 4 * 60 * MIN;        // a football game about three and a half
const END_AFTER = 150 * MIN;         // no game is over before this
const GIVE_UP = 7 * 60 * MIN;        // past this the sweep's catch-all has it

/* Eastern wall clock: its parts for an instant, and the instant for its parts */
function etParts(ms) {
  const f = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hourCycle: "h23",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", weekday: "short" });
  const p = {};
  for (const x of f.formatToParts(new Date(ms))) p[x.type] = x.value;
  return { y: +p.year, m: +p.month, d: +p.day, h: +p.hour, mi: +p.minute,
           wd: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].indexOf(p.weekday),
           date: p.year + "-" + p.month + "-" + p.day };
}
function etMs(y, m, d, h, mi) {
  let guess = Date.UTC(y, m - 1, d, h, mi);
  for (let k = 0; k < 2; k++) {
    const p = etParts(guess);
    const off = Date.UTC(p.y, p.m - 1, p.d, p.h, p.mi) - guess;
    guess = Date.UTC(y, m - 1, d, h, mi) - off;
  }
  return guess;
}
function dayShift(date, n) {
  const t = new Date(date + "T12:00:00Z"); t.setUTCDate(t.getUTCDate() + n);
  return t.toISOString().slice(0, 10);
}

export class Clock {
  constructor(ctx, env) { this.ctx = ctx; this.env = env; }

  async fetch(request) {
    const url = new URL(request.url);
    /* an open page: a live line down which the clock sends the games that
       just changed, so the page stops asking ESPN every ten seconds (Jose,
       Sep 29, 2026: "live without asking") */
    if (request.headers.get("Upgrade") === "websocket") {
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1]);
      /* a page that has just opened gets DraftKings' whole board at once, not
         only the next game that moves (Oct 17, 2026) */
      try {
        const held = (await this.ctx.storage.get("dklive")) || {}, now = Date.now(), dk = {};
        for (const [gid, st] of Object.entries(held)) if (now - st.at < (st.final ? 30 * 60000 : 90000)) dk[gid] = st;
        const kicks = (await this.ctx.storage.get("dkkicks")) || {};
        if (Object.keys(dk).length || Object.keys(kicks).length) pair[1].send(JSON.stringify({ dk, kicks }));
      } catch (e) {}
      const at = await this.ctx.storage.getAlarm();
      if (!at || at > Date.now() + 15000) await this.ctx.storage.setAlarm(Date.now() + 5000);
      return new Response(null, { status: 101, webSocket: pair[0] });
    }
    /* the board's own store, always current: his marks, the slip, the
       wallet's bets and the double taps' records. KV could hand back a copy a
       minute old and capped its daily writes; this cannot do either (Jose,
       Sep 29, 2026: "how does it work for sportsbooks but not us") */
    if (url.pathname.endsWith("/kv")) {
      if (request.method === "GET") {
        const rec = await this.ctx.storage.get("kv:" + url.searchParams.get("k"));
        if (!rec || (rec.exp && rec.exp < Date.now())) return new Response(null, { status: 404 });
        return new Response(rec.v, { headers: { "content-type": "text/plain" } });
      }
      const b = await request.json();
      if (b.del) await this.ctx.storage.delete("kv:" + b.k);
      else await this.ctx.storage.put("kv:" + b.k, { v: String(b.v), exp: b.ttl ? Date.now() + b.ttl * 1000 : 0 });
      return Response.json({ ok: true });
    }
    // the phone's push subscription, his alert settings, a test
    if (url.pathname.endsWith("/sub") && request.method === "POST") {
      const b = await request.json();
      const subs = (await this.ctx.storage.get("subs")) || {};
      if (b.sub && b.sub.endpoint) subs[b.sub.endpoint] = b.sub;
      if (b.drop) delete subs[b.drop];
      await this.ctx.storage.put("subs", subs);
      return Response.json({ subs: Object.keys(subs).length });
    }
    /* the subscriptions registered now, each as a salted one-way hash, and how
       many are at which push service: what proves a device to another of the
       board's workers. No site function passes this path on, and no address
       ever leaves (Dec 28, 2026) */
    if (url.pathname === "/subhash" && request.method === "POST") {
      const { salt } = await request.json();
      if (typeof salt !== "string" || salt.length < 32) return Response.json({ h: [] }, { status: 400 });
      const te = new TextEncoder(), k = await crypto.subtle.importKey("raw", te.encode(salt), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]), h = [], at = {};
      for (const ep of Object.keys((await this.ctx.storage.get("subs")) || {})) {
        h.push(btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.sign("HMAC", k, te.encode(ep))))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""));
        let w = "?"; try { w = new URL(ep).hostname; } catch (e) {}
        at[w] = (at[w] || 0) + 1;
      }
      return Response.json({ h: h.sort(), at });
    }
    // which alerts went out, newest first, for checking one was sent
    if (url.pathname.endsWith("/sent")) {
      const sent = (await this.ctx.storage.get("sent")) || {};
      return Response.json(Object.entries(sent).sort((a, b) => b[1] - a[1]).slice(0, 40));
    }
    if (url.pathname.endsWith("/prefs")) {
      let prefs = Object.assign({}, PREFS, (await this.ctx.storage.get("prefs")) || {});
      if (request.method === "POST") {
        const b = await request.json();
        for (const k of Object.keys(PREFS)) if (k in b) prefs[k] = !!b[k];
        await this.ctx.storage.put("prefs", prefs);
      }
      const subs = (await this.ctx.storage.get("subs")) || {};
      return Response.json({ prefs, subs: Object.keys(subs).length, opened: (await this.ctx.storage.get("opened")) || {} });
    }
    if (url.pathname.endsWith("/cliplog")) {
      const log = (await this.ctx.storage.get("cliplog")) || [];
      if (request.method === "POST") {
        const b = await request.json();
        log.unshift(Object.assign({ at: new Date().toISOString() }, b));
        await this.ctx.storage.put("cliplog", log.slice(0, 120));
        return Response.json({ ok: true });
      }
      return Response.json(log);
    }
    if (url.pathname.endsWith("/opened") && request.method === "POST") {
      // which alerts he opens, to cut the ones he never does
      const b = await request.json(), op = (await this.ctx.storage.get("opened")) || {};
      const t = String(b.type || "other"); op[t] = (op[t] || 0) + 1;
      await this.ctx.storage.put("opened", op);
      return Response.json({ ok: true });
    }
    /* a fault on the board, from the watcher on GitHub (build/triage.py):
       one alert per fault a day, on the phone with the rest (Jose, Sep 30,
       2026: "add a notification system so if that happens it sends you") */
    if (url.pathname.endsWith("/fault") && request.method === "POST") {
      const b = await request.json();
      const day = new Date().toISOString().slice(0, 10);
      const n = await this.tell([{ key: "fault@" + (b.key || b.title || "") + "@" + day, type: "fault", tag: "fault",
                                   title: String(b.title || "The board hit a fault").slice(0, 80),
                                   body: String(b.body || "").slice(0, 200), url: b.url || "/" }], 0);
      return Response.json({ sent: n });
    }
    /* DraftKings' live state for the games that moved, every few seconds
       while football is on (build/dk_live.py): kept for the alerts, sent to
       any open page, and the next look brought forward to now. ESPN ran two
       and a half minutes behind it (Jose, Oct 17, 2026) */
    if (url.pathname.endsWith("/dklive") && request.method === "POST") {
      const b = await request.json();
      const held = (await this.ctx.storage.get("dklive")) || {};
      const at = Number(b.at) || Date.now();
      for (const [gid, st] of Object.entries(b.games || {})) held[gid] = Object.assign({}, st, { at });
      for (const gid of Object.keys(held)) if (Date.now() - held[gid].at > 6 * 3600000) delete held[gid];
      await this.ctx.storage.put("dklive", held);
      await this.ctx.storage.put("dkbeat", Date.now());
      /* NBA.com's counts for the men on his tickets: kept for the alerts, never
         sent to a page */
      if (b.hoop) {
        const hoop = (await this.ctx.storage.get("hoop")) || {};
        for (const [gid, x] of Object.entries(b.hoop)) if (!hoop[gid] || x.at >= hoop[gid].at) hoop[gid] = x;
        for (const gid of Object.keys(hoop)) if (Date.now() - hoop[gid].at > 6 * 3600000) delete hoop[gid];
        await this.ctx.storage.put("hoop", hoop);
        if (b.fast) this.again = true;
      }
      const games = Object.keys(b.games || {}), kicks = b.kicks || {};
      if (Object.keys(kicks).length) await this.ctx.storage.put("dkkicks", Object.assign((await this.ctx.storage.get("dkkicks")) || {}, kicks));
      if (games.length || Object.keys(kicks).length)
        for (const ws of this.ctx.getWebSockets()) { try { ws.send(JSON.stringify({ dk: b.games || {}, kicks })); } catch (e) {} }
      const nextAt = await this.ctx.storage.getAlarm();
      if (!nextAt || nextAt > Date.now() + 5000) await this.ctx.storage.setAlarm(Date.now() + 1000);
      /* and the answer names the men it is to read NBA.com for */
      let want = {};
      try {
        const s0 = await this.ctx.storage.get("kv:dkbets:sent");
        want = hoopWant(JSON.parse((s0 && s0.v) || "[]"), new Set(Object.keys(held).filter(g => held[g].nba && !held[g].final && Date.now() - held[g].at < 5 * MIN)));
      } catch (e) {}
      return Response.json({ ok: true, games: games.length, want });
    }
    if (url.pathname.endsWith("/test") && request.method === "POST") {
      const n = await this.tell([{ key: "test@" + Date.now(), type: "test", title: "Alerts are on", body: "This is what they look like.", url: "/" }], 0);
      return Response.json({ sent: n });
    }
    /* send this Tuesday's recap again, built fresh (Jose, Oct 13, 2026: "send it again") */
    if (url.pathname.endsWith("/recap") && request.method === "POST") {
      const now = Date.now(), et = etParts(now);
      const told = (await this.ctx.storage.get("sent")) || {};
      delete told["recap@" + et.date]; await this.ctx.storage.put("sent", told);
      let sched = [];
      try { sched = await (await fetch(SITE + "/schedule.json")).json(); } catch (e) { sched = []; }
      let err = null;
      try { await this.picks(sched, now); } catch (e) { err = String(e); }
      const after = (await this.ctx.storage.get("sent")) || {};
      return Response.json({ sent: !!after["recap@" + et.date], err });
    }
    if (url.pathname.endsWith("/debug")) {
      let sched = [];
      try { sched = await (await fetch(SITE + "/schedule.json")).json(); } catch (e) { sched = []; }
      let res = null, err = null;
      try { res = await this.livePush(sched, Date.now()); } catch (e) { err = String(e); }
      let probe = null;
      try { const r = await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates=" + etParts(Date.now()).date.replace(/-/g, "")); probe = r.status + " " + (await r.text()).slice(0, 160); } catch (e) { probe = "ERR " + e; }
      const cards = sched.filter(r => r[0] === "card" && r[3] === "mma" && Date.parse(r[2]) <= Date.now() + 10 * MIN && Date.now() - Date.parse(r[2]) < 7 * 60 * MIN).map(r => r[1]);
      return Response.json({ sockets: this.ctx.getWebSockets().length, sched: sched.length, cards, livePush: res, err, probe });
    }
    if (url.pathname.endsWith("/status")) {
      const done = (await this.ctx.storage.get("done")) || {};
      const at = await this.ctx.storage.getAlarm();
      const dkb = await this.ctx.storage.get("dkbeat"), dkl = (await this.ctx.storage.get("dklive")) || {};
      return Response.json({ next: at ? new Date(at).toISOString() : null,
                             dk: { beat: dkb ? new Date(dkb).toISOString() : null, games: Object.keys(dkl).length },
                             recent: Object.entries(done).sort((a, b) => b[1] - a[1]).slice(0, 25) });
    }
    await this.tick();
    const at = await this.ctx.storage.getAlarm();
    return Response.json({ armed: at ? new Date(at).toISOString() : null });
  }

  async alarm() { await this.tick(); }
  async webSocketMessage(ws, msg) {}
  async webSocketClose(ws) { try { ws.close(); } catch (e) {} }

  /* while a page is open and football is being played: one scoreboard read
     per league and day, and the games whose score, clock or down moved */
  async livePush(sched, now) {
    const socks = this.ctx.getWebSockets();
    if (!socks.length) return false;
    const on = sched.filter(r => r[0] === "game" && Date.parse(r[2]) <= now + 10 * MIN && now - Date.parse(r[2]) < 5 * 60 * MIN);
    // a fight card running: its bouts on the same line, on a faster beat --
    // a knockout lands on any second (Jose, Sep 29, 2026)
    const cards = sched.filter(r => r[0] === "card" && r[3] === "mma" && Date.parse(r[2]) <= now + 10 * MIN && now - Date.parse(r[2]) < 7 * 60 * MIN);
    if (!on.length && !cards.length) return false;
    let fighting = false;
    const fsig = (await this.ctx.storage.get("fightsig")) || {}, bouts = [];
    for (const ymd of new Set(cards.map(r => etParts(Date.parse(r[2])).date.replace(/-/g, "")))) {
      try {
        const j = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates=" + ymd)).json();
        for (const e of j.events || []) for (const c of e.competitions || []) {
          const st = c.status || {}, state = (st.type || {}).state;
          if (state === "in") fighting = true;
          const w = (c.competitors || []).filter(m => m.winner).map(m => m.id).join("");
          const now1 = [state, st.period, st.displayClock, w].join("|");
          if (fsig[c.id] !== undefined && fsig[c.id] !== now1) bouts.push(String(c.id));
          fsig[c.id] = now1;
        }
      } catch (e) {}
    }
    await this.ctx.storage.put("fightsig", fsig);
    if (bouts.length) for (const ws of socks) { try { ws.send(JSON.stringify({ bouts })); } catch (e) {} }
    const sig = (await this.ctx.storage.get("livesig")) || {}, changed = [];
    const asks = new Set(on.map(r => r[3] + "|" + etParts(Date.parse(r[2])).date.replace(/-/g, "")));
    let playing = false;
    for (const a of asks) {
      const [lg, ymd] = a.split("|");
      try {
        const j = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/football/" + lg + "/scoreboard?dates=" + ymd + (lg === "college-football" ? "&groups=80&limit=400" : ""))).json();
        for (const e of j.events || []) {
          const c = (e.competitions || [])[0] || {}, st = c.status || {};
          if (((st.type || {}).state) === "in") playing = true;
          const now1 = [((st.type || {}).state), st.displayClock, st.period, (c.competitors || []).map(x => x.score).join("-"),
                        ((c.situation || {}).downDistanceText || ""), ((c.situation || {}).possession || "")].join("|");
          if (sig[e.id] !== undefined && sig[e.id] !== now1) changed.push(String(e.id));
          sig[e.id] = now1;
        }
      } catch (e) {}
    }
    await this.ctx.storage.put("livesig", sig);
    if (changed.length) for (const ws of socks) { try { ws.send(JSON.stringify({ changed })); } catch (e) {} }
    return fighting ? "fight" : playing;
  }

  /* one pass at a time: the daily re-arm and the alarm fired together at
     13:00 UTC, the 9 AM sweep, and each started a sweep -- the second one
     then could not put its commit on the first's (Oct 1 and Oct 2, 2026) */
  async tick() {
    if (this.ticking) return this.ticking;
    this.ticking = this.tickOnce().finally(() => { this.ticking = null; });
    return this.ticking;
  }

  async tickOnce() {
    const now = Date.now();
    let sched = [];
    try { sched = await (await fetch(SITE + "/schedule.json", { cf: { cacheTtl: 0 } })).json(); } catch (e) { sched = []; }
    const done = (await this.ctx.storage.get("done")) || {};
    for (const k of Object.keys(done)) if (now - done[k] > 3 * 86400000) delete done[k];
    const moments = this.moments(sched, now, done);
    // every moment that has come and not been served: one run serves them all
    const came = moments.filter(m => m.at <= now + 30000 && m.at > now - 20 * MIN && !done[m.key]);
    /* a football game's live pass is for one thing, a passer on the field the
       card does not name (played_qb.py); with none, the slot is spent here and
       nothing starts (Oct 12, 2026) */
    const due = [];
    for (const m of came) {
      if (m.gid && !(await this.qbSwapped(m.row))) { done[m.key] = now; continue; }
      due.push(m);
    }
    let failed = false;
    if (due.length) {
      /* the moments go with the wake, so a run queued behind another still
         knows what it is for; and each is marked served only once GitHub took
         the dispatch (Oct 12, 2026). tick() runs one at a time, so nothing
         else can start the same sweep in between. */
      const ok = await this.wake("due", due.map(m => m.key));
      if (ok) for (const m of due) done[m.key] = now;
      else failed = true;
    }
    // finals, with no phone needed
    const watch = await this.finals(sched, now, done);
    // the day's close-out, once every game of the day is final
    await this.dayEnd(sched, now, done);
    // his slips: what their games are doing, and what is worth a push
    let live = false;
    try { live = await this.slips(sched, now); } catch (e) { live = false; }
    // his gold marks and the board's leans, kept for the week's recap -- every
    // few minutes, not on every 5-15 second tick (Oct 12, 2026)
    if (!this.picksAt || now - this.picksAt >= PICKS_EVERY) {
      this.picksAt = now;
      try { await this.picks(sched, now); } catch (e) {}
    }
    await this.ctx.storage.put("done", done);
    // the next alarm: the next moment, or the next final check
    let next = now + 6 * 60 * MIN;
    for (const m of moments) if (m.at > now + 30000 && !done[m.key] && m.at < next) next = m.at;
    // a wake GitHub refused is tried again in a minute, inside its window
    if (failed) next = Math.min(next, now + MIN);
    if (watch.checking) next = Math.min(next, now + 2 * MIN);
    // a game or bout with his money on it, or a page open while one is on:
    // every five seconds. ESPN's own copy is ten seconds old at most, and a
    // look a minute apart sent "in the red zone" after Texas had scored
    // (Jose, Oct 17, 2026: "we're a full 30 seconds behind")
    let pushing = false;
    try { pushing = await this.livePush(sched, now); } catch (e) { pushing = false; }
    /* a slip added from a share link is settled by DraftKings' own word:
       from three hours after the last event on it starts -- the board's
       start for a game it carries, DraftKings' for one it doesn't (a boxing
       night, another sport) -- asked every half hour until DraftKings has
       it, for twelve hours. Known times, no timer (Jose, Oct 17, 2026) */
    try {
      const s0 = await this.ctx.storage.get("kv:dkbets:sent");
      const slips = s0 ? JSON.parse(s0.v || "[]") : [];
      const startOf = {};
      for (const r of sched) startOf[String(r[1])] = Date.parse(r[2]) || 0;
      let due = false;
      for (const bet of slips) {
        if (!bet.post || cashed(bet) || /^(won|lost|void)$/i.test(String(bet.status || ""))) continue;
        const last = Math.max(0, ...(bet.legs || []).map(l => startOf[String(l.g || "")] || Date.parse(l.start || "") || 0));
        if (last && now >= last + 3 * 3600000 && now < last + 15 * 3600000) due = true;
      }
      const tried = (await this.ctx.storage.get("dksettled")) || 0;
      if (due && now - tried > 30 * MIN) {
        await this.ctx.storage.put("dksettled", now);
        await this.wake("dksettle");
      }
    } catch (e) {}
    /* football on or about to be, and DraftKings' reader not heard from:
       start it, at most once in five minutes */
    /* and an NBA tip the same: its score, clock and quarters come from the
       same reader (Jose, Dec 23, 2026: "the DK clock") */
    const footy = sched.some(r => (r[0] === "game" && Date.parse(r[2]) <= now + 10 * MIN && now - Date.parse(r[2]) < 4.5 * 60 * MIN) ||
      (r[0] === "tip" && Date.parse(r[2]) <= now + 10 * MIN && now - Date.parse(r[2]) < 3.5 * 60 * MIN));
    if (footy) {
      const beat = (await this.ctx.storage.get("dkbeat")) || 0, woke = (await this.ctx.storage.get("dkwoke")) || 0;
      if (now - beat > 90000 && now - woke > 5 * MIN) {
        await this.ctx.storage.put("dkwoke", now);
        await this.wake("dklive");
      }
    }
    // fifteen seconds, not five: DraftKings' feed brings the moments in on its
    // own (it sets the alarm forward as each lands), and every alarm is a
    // request against the free 100,000 a day (Oct 18, 2026)
    // no timer of its own while football is on: each DraftKings post sets the
    // next look (Jose, Oct 18, 2026: "we have 3 clocks"). A fight card still
    // looks every 15s -- DraftKings' fight feed is not wired yet -- and if the
    // reader goes quiet the clock looks once a minute until it is back
    const beat = (await this.ctx.storage.get("dkbeat")) || 0;
    if (pushing === "fight" || live === "fight") next = Math.min(next, now + 15000);
    else if ((live || pushing) && now - beat > 90000) next = Math.min(next, now + 60000);
    // an NBA leg still open: a look as its game tips, whoever else is awake
    if (this.hoopNext && this.hoopNext > now) next = Math.min(next, this.hoopNext);
    if (watch.nextEnd && watch.nextEnd > now) next = Math.min(next, watch.nextEnd);
    /* a man's count came in while this look was under way: it is looked at now,
       not in fifteen seconds */
    const soon = this.again; this.again = false;
    await this.ctx.storage.setAlarm(soon ? Date.now() + 1000 : Math.max(now + 15000, next));
  }

  /* an NFL game's passer, off ESPN's box score now: true when a side's card
     passer has not thrown while another man has (qbOff in watch.js) */
  async qbSwapped(row) {
    if (!row) return false;
    try {
      const d = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/football/" + row[3] + "/summary?event=" + row[1])).json();
      return qbOff(row, d).length > 0;
    } catch (e) { return false; }
  }

  moments(sched, now, done) {
    done = done || {};
    const out = [], today = etParts(now).date;
    for (const date of [today, dayShift(today, 1)]) {
      const [y, m, d] = date.split("-").map(Number);
      for (const h of SWEEP_ET) out.push({ key: "sweep@" + date + " " + h, at: etMs(y, m, d, h, 0) });
      // the injury report: this date is a report day for some NFL game
      const wd = new Date(date + "T12:00:00Z").getUTCDay();
      const report = sched.some(r => {
        if (r[0] !== "game" || r[3] !== "nfl") return false;
        const kp = etParts(Date.parse(r[2]));
        const gap = Math.round((Date.parse(kp.date + "T12:00:00Z") - Date.parse(date + "T12:00:00Z")) / 86400000);
        return gap >= 1 && gap <= 4 && (REPORT_DAYS[kp.wd] || []).includes(wd);
      });
      if (report) for (let t = 15 * 60 + 30; t < 19 * 60; t += 30)
        out.push({ key: "report@" + date + " " + t, at: etMs(y, m, d, Math.floor(t / 60), t % 60) });
    }
    for (const r of sched) {
      // a bout rides its card's moments; it starts nothing of its own
      if (r[0] === "bout") continue;
      const start = Date.parse(r[2]);
      if (!(start > now - 12 * 60 * MIN && start < now + 36 * 60 * MIN)) continue;
      for (const b of BEFORE) out.push({ key: "pre@" + r[1] + "@" + b, at: start - b * MIN });
      /* an NBA tip: the league's injury-report deadlines for both clubs, a
         quarter hour after each (5 p.m. local the day before, 1 p.m. local on
         game day, 10 a.m. for an early tip; worked out per club in
         build/pagefile.py's schedule()). The key is the instant, so two games
         with the same deadline share one wake (Jose, Dec 17, 2026: known
         times, not polling) */
      if (r[0] === "tip" && Array.isArray(r[6]))
        for (const iso of r[6]) {
          const at = Date.parse(iso);
          if (at > now - 20 * MIN && !out.some(m => m.key === "nbarep@" + iso)) out.push({ key: "nbarep@" + iso, at });
        }
      // while it runs, a pass every ten minutes on the ten-minute grid
      const span = r[0] === "card" ? CARD_MS : (r[3] === "nfl" ? GAME_MS : 0);
      // a game already final has no live passes left (Oct 12, 2026)
      if (span && now >= start && now < start + span && !done["final@" + r[1]]) {
        const slot = Math.floor(now / (10 * MIN)) * 10 * MIN;
        for (const t of [slot, slot + 10 * MIN])
          if (t >= start && t < start + span)
            out.push(r[0] === "game" ? { key: "live@" + r[1] + "@" + t, at: t, gid: r[1], row: r } : { key: "live@" + r[1] + "@" + t, at: t });
      }
    }
    return out;
  }

  async finals(sched, now, done) {
    const open = sched.filter(r => r[0] === "game" && Date.parse(r[2]) < now && now - Date.parse(r[2]) < GIVE_UP && !done["final@" + r[1]]);
    const ready = open.filter(r => now - Date.parse(r[2]) >= END_AFTER);
    let nextEnd = null;
    for (const r of open) {
      const e = Date.parse(r[2]) + END_AFTER;
      if (e > now && (!nextEnd || e < nextEnd)) nextEnd = e;
    }
    if (!ready.length) return { checking: false, nextEnd };
    // one scoreboard read per league and date covers every game on it
    const want = new Set(ready.map(r => r[1])), seenFinal = [];
    const asks = new Set(ready.map(r => r[3] + "|" + etParts(Date.parse(r[2])).date.replace(/-/g, "")));
    for (const a of asks) {
      const [lg, ymd] = a.split("|");
      const url = "https://site.web.api.espn.com/apis/site/v2/sports/football/" + lg + "/scoreboard?dates=" + ymd +
                  (lg === "college-football" ? "&groups=80&limit=400" : "");
      try {
        const j = await (await espnGet(url)).json();
        for (const e of j.events || []) {
          const st = ((((e.competitions || [])[0] || {}).status || {}).type) || {};
          if (want.has(String(e.id)) && (st.state === "post" || st.completed)) seenFinal.push(String(e.id));
        }
      } catch (e) {}
    }
    if (seenFinal.length) {
      try {
        const r = await fetch(SITE + "/settled", { method: "POST", headers: { "content-type": "application/json" },
                                                   body: JSON.stringify({ games: seenFinal }) });
        if (r.ok) for (const g of seenFinal) done["final@" + g] = now;
      } catch (e) {}
    }
    return { checking: ready.length > seenFinal.length, nextEnd };
  }

  async dayEnd(sched, now, done) {
    // a date whose every football game has started and gone final
    const byDay = {};
    for (const r of sched) {
      if (r[0] !== "game") continue;
      const date = etParts(Date.parse(r[2])).date;
      (byDay[date] = byDay[date] || []).push(r);
    }
    const today = etParts(now).date;
    for (const date of [dayShift(today, -1), today]) {
      const games = byDay[date] || [];
      if (!games.length || done["dayend@" + date]) continue;
      if (games.every(r => done["final@" + r[1]])) {
        if (await this.wake("dayend")) done["dayend@" + date] = now;
      }
    }
  }

  /* his open slips, read while their games are on */
  async slips(sched, now) {
    if (!this.env.ARENA) return false;
    // the slips he added to the wallet himself (Oct 3, 2026)
    let sent = [];
    try {
      const s0 = await this.ctx.storage.get("kv:dkbets:sent");
      sent = JSON.parse((s0 && s0.v) || (await this.env.ARENA.get("dkbets:sent")) || "[]");
    } catch (e) { sent = []; }
    /* only the slips he tracks: the DraftKings read was retired Oct 3, and its
       last copy (an Oct 1 parlay still "open") was counted in the first recap
       (Jose, Oct 6, 2026: "we already moved away from that") */
    const slips = sent.filter(b => (b.legs || []).length && !cashed(b));
    const gone = sent.filter(b => (b.legs || []).length && cashed(b));
    if (!slips.length && !gone.length) return false;
    const rows = {};
    for (const r of sched) if (r[0] === "game" || r[0] === "bout") rows[r[1]] = r;
    let prices = {};
    try { prices = await (await fetch(SITE + "/prices.json")).json(); } catch (e) { return false; }
    const idx = legIndex(prices, sched);
    // a fight moneyline whose DraftKings id moved with its price: the bout it
    // was tracked on and the name on it still say which man (Oct 3, 2026: Silva)
    for (const bet of slips.concat(gone)) for (const l of bet.legs || []) {
      if (idx[l.sel] || !l.g || !/\u2016\s*ML\b/.test(String(l.label || l.pick || ""))) continue;
      const r = rows[l.g]; if (!r || r[0] !== "bout") continue;
      const who = String(l.label || l.pick).split("\u2016")[0].trim().toLowerCase();
      const a = String(r[4]).toLowerCase().split(" ").pop(), b = String(r[5]).toLowerCase().split(" ").pop();
      const side = who.includes(a) && !who.includes(b) ? 0 : who.includes(b) && !who.includes(a) ? 1 : -1;
      if (side >= 0) idx[l.sel] = { gid: String(l.g), kind: "fml", side, fight: 1, who: side ? r[5] : r[4] };
    }
    const out = [];
    // the half hour before a slip's first game: a reminder, with anything on
    // the injury wire about the passers on it
    let wire = null;
    for (const bet of slips) {
      const starts = (bet.legs || []).map(l => idx[l.sel]).filter(Boolean).map(v => Date.parse(rows[v.gid][2]));
      if (!starts.length) continue;
      const first = Math.min(...starts);
      if (first - now > 20 * MIN && first - now <= 40 * MIN) {
        if (!wire) { try { wire = await (await fetch(SITE + "/wire.json")).json(); } catch (e) { wire = {}; } }
        const qbs = [...new Set((bet.legs || []).map(l => idx[l.sel]).filter(v => v && v.qb).map(v => v.qb))];
        const hurt = qbs.map(q => wire[String(q)] && wire[String(q)].status ? (idx && Object.values(idx).find(v => v.qb === q) || {}).qbName + " is " + wire[String(q)].status.toLowerCase() : "").filter(Boolean);
        /* the event named is one of the slip's own, never another on the board
           at the same minute (Oct 13, 2026: two fight slips were told "DEL @
           MTSU kicks off in 30 minutes" because the college game also started
           at 7), and a bout is said as a fight, not a kickoff */
        const mine = (bet.legs || []).map(l => idx[l.sel]).filter(Boolean).map(v => rows[v.gid]);
        const r0 = mine.find(r => Date.parse(r[2]) === first);
        const what = !r0 ? "First game in 30 minutes."
          : r0[0] === "bout" ? r0[4] + " vs " + r0[5] + " is on the card starting in 30 minutes."
          : r0[4] + " @ " + r0[5] + " kicks off in 30 minutes.";
        out.push({ key: "pre@" + bet.id, type: "pregame", title: "Your " + (bet.odds || "") + " slip starts soon",
                   body: what + (hurt.length ? " " + hurt.join("; ") + "." : ""),
                   url: "/#slip=" + bet.id });
      }
    }
    // the games on his legs being played now
    const want = new Set();
    for (const bet of slips.concat(gone)) for (const l of bet.legs || []) {
      /* a won slip has said all it will; a lost one is still read for its
         games' final score (Oct 6), but never keeps the clock up (Oct 12, 2026) */
      if (String(bet.status || "").toLowerCase() === "won") continue;
      /* a leg off no board price reads the game it was tracked on */
      const v = idx[l.sel] || (l.g && rows[String(l.g)] && String(l.status || "").toLowerCase() === "open" ? { gid: String(l.g) } : null);
      if (!v) continue;
      if (rows[v.gid][3] === "boxing") continue;   // no live feed to read (Oct 12, 2026)
      const st = Date.parse(rows[v.gid][2]);
      /* a slip is only settled when its last leg is, so every leg on it is
         read until then: a fight from the 4 PM prelims had dropped out of
         the window by the time the main event ended, and the win was never
         said (Oct 3, 2026: Silva won and no alert came) */
      if (now >= st - 5 * MIN && now < st + 16 * 60 * MIN) want.add(v.gid);
    }
    const prev = (await this.ctx.storage.get("prev")) || {};
    const dklive = (await this.ctx.storage.get("dklive")) || {};
    const games = {};
    if (want.size) {
      const boards = {};
      for (const gid of want) {
        const r = rows[gid], ymd = etParts(Date.parse(r[2])).date.replace(/-/g, ""), k = r[3] + ymd;
        if (r[3] === "boxing") continue;       // no live feed: DraftKings' own word settles it
        if (!boards[k]) {
          const u = r[0] === "bout"
            ? "https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates=" + ymd
            : "https://site.web.api.espn.com/apis/site/v2/sports/football/" + r[3] + "/scoreboard?dates=" + ymd + (r[3] === "college-football" ? "&groups=80&limit=400" : "");
          try { boards[k] = await (await espnGet(u)).json(); } catch (e) { boards[k] = {}; }
        }
        games[gid] = r[0] === "bout" ? readBout(gid, boards[k]) : await readGame(gid, r[3], boards[k]);
        /* DraftKings' word on the score, the clock and the ball, where it is
           fresh: ESPN's trails it (Oct 17, 2026). The passers' counts stay ESPN's */
        const dk = r[0] === "bout" ? null : dklive[gid];
        if (dk && Date.now() - dk.at < (dk.final ? 30 * 60000 : 90000) && games[gid] && games[gid].state !== "post") {
          const g = games[gid];
          g.state = dk.final ? "post" : "in"; g.sc = dk.sc; g.clock = dk.clock || g.clock; g.down = dk.down || g.down;
          g.rz = !!dk.rz;
          const pid = Object.keys(g.teamId || {}).find(id => g.teamId[id] === dk.poss);
          g.poss = pid || null;
        }
      }
    }
    // a fight on his slip is up next: the bout before it on ESPN's card (which
    // lists them in fight order) has walked out or started, and his has not.
    // A card's printed times are its segments' starts, not each fight's, so
    // the order is the clock (Jose, Oct 3, 2026: "tell me before each fight")
    const cards = {};
    for (const bet of slips) {
      if ((bet.legs || []).some(l => String(l.status || "").toLowerCase() === "lost")) continue;
      for (const l of bet.legs || []) {
        const v = idx[l.sel]; if (!v || !v.fight) continue;
        const r = rows[v.gid]; if (!r || r[3] === "boxing") continue;
        const st = Date.parse(r[2]);
        if (now < st - 3 * 60 * MIN || now > st + 7 * 60 * MIN) continue;
        const ymd = etParts(st).date.replace(/-/g, "");
        if (!cards[ymd]) {
          try { cards[ymd] = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates=" + ymd)).json(); } catch (e) { cards[ymd] = {}; }
        }
        for (const ev of cards[ymd].events || []) {
          const cs = ev.competitions || [], i = cs.findIndex(c => String(c.id) === String(v.gid));
          if (i < 1) continue;
          const me = ((cs[i].status || {}).type || {}).state, before = ((cs[i - 1].status || {}).type || {}).state;
          /* the bout before it has just ended: his walkout is about five
             minutes off (Jose, Oct 3, 2026: "five minutes before walkout") */
          if (me !== "pre" || before !== "post") continue;
          const nm = c => (c.competitors || []).map(m => ((m.athlete || {}).shortName || "").split(" ").pop()).join(" vs ");
          out.push({ tag: "slip:" + bet.id, key: "walk@" + v.gid, type: "pregame", title: nm(cs[i]) + " walks out in about 5 minutes",
                     body: nm(cs[i - 1]) + " just ended. Your " + ((l.label || l.pick || "").split(" \u00b7 ")[0] || "leg") + " is next.",
                     url: "/#bout=" + v.gid });
        }
      }
    }
    // the result written onto the slips he tracked himself, so every device
    // opens on it settled, not after its own reading of every game (Oct 3,
    // 2026: all six won and his phone still showed Smith open)
    let hoopLive = false;
    this.hoopNext = 0;
    this.again = false;
    try { HOOP.d = (await this.ctx.storage.get("hoop")) || {}; } catch (e) { HOOP.d = {}; }
    try {
      let moved = false;
      /* the NBA's rows and clubs, so a basketball leg is known as one */
      const tips = {}, clubs = new Set();
      for (const r of sched) if (r[0] === "tip") { tips[String(r[1])] = r; clubs.add(String(r[4]).toUpperCase()); clubs.add(String(r[5]).toUpperCase()); }
      const posts = (await this.ctx.storage.get("xpost")) || {};
      const H = {}, redo = {};
      /* each man's points, rebounds and assists as the last look had them (countSteps) */
      const cnt = (await this.ctx.storage.get("mencount")) || {}, cntNow = {};
      /* each man's shape for the night, for the chance a break's alert says */
      if (sent.some(b => b.status === "open") && Date.now() - LP.at > 10 * MIN) {
        LP.at = Date.now();
        try { const r = await fetch(SITE + "/livepct.json"); if (r.ok) LP.d = await r.json(); } catch (e) {}
      }
      for (const bet of sent) {
        const steps = [];
        for (const l of bet.legs || []) {
          /* a leg from a sport off the board (lgx: "nba" and the like) is
             settled from ESPN's own feed for that sport: the Celtics lost and
             his slip kept sending Ravens red-zone alerts (Nov 16, 2026) */
          /* and every NBA leg, props and moneylines, a book's id or none:
             they are no football game and no bout, so nothing here ever read
             them (Dec 26, 2026: Jokic 0 threes, the ticket open nine hours) */
          const hoop = (l.lgx || isHoop(l, rows, tips, clubs)) && l.g && !idx[l.sel];
          /* a basket is sometimes changed after it is scored: Spencer's second
             three became a two and his leg stayed green (Dec 27, 2026). A
             decided leg on one man is counted again until his game is an old
             one, and goes back where the box puts it on a second look */
          if (hoop && l.pid && /^(won|lost)$/i.test(String(l.status || "")) && !cashed(bet)) {
            const tip = tips[String(l.g)], start = Date.parse(l.kick || "") || (tip ? Date.parse(tip[2]) : 0) || 0;
            if (!start || now < start || now > start + 5 * 3600000) continue;
            const xs = await xState(l, now, start, posts), k = bet.id + "@" + l.sel;
            if (xs.state === "in") hoopLive = true;
            const off = (xs.st === "open" && xs.state === "in" && xs.have != null) ||
              (xs.state === "post" && /^(won|lost)$/.test(xs.st) && xs.st !== String(l.status).toLowerCase());
            if (!off) delete LOW[k];
            else if (!LOW[k]) LOW[k] = now;
            else if (now - LOW[k] >= 15000) {
              delete LOW[k];
              l.status = xs.st; redo[k] = bet.id; moved = true;
              if (xs.st === "open") out.push(undoSay(bet, l, xs));
            }
            continue;
          }
          if (hoop && !/^(won|lost|void)$/i.test(String(l.status || ""))) {
            /* (dnp was the word for a man who did not play before a leg could
               be void, Dec 27, 2026: such a leg is asked about once more) */
            if (l.held) continue;
            const tip = tips[String(l.g)];
            const start = Date.parse(l.kick || "") || (tip ? Date.parse(tip[2]) : 0) || 0;
            const off = cashed(bet);   // read when the clock is up anyway, never the reason it is
            if (start && now < start - 5 * MIN) { if (!off && (!this.hoopNext || start - 4 * MIN < this.hoopNext)) this.hoopNext = start - 4 * MIN; continue; }
            // a game ESPN never gave: let go after three days
            if (now > (start || Date.parse(bet.placed || "") || now) + 3 * 86400000) continue;
            /* the season's tries and minutes a game, once a day a man */
            const ap = String(l.pid || ""), had1 = AVG[ap];
            if (ap && !off && (!had1 || now - had1.at > 20 * 3600000)) {
              AVG[ap] = { at: now };
              try {
                const ar = await espnGet("https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/" + ap + "/gamelog");
                if (ar.ok) Object.assign(AVG[ap], hoopAvg(await ar.json()) || {});
              } catch (e) {}
            }
            const xs = await xState(l, now, start, posts);
            if (!off && xs.st === "open" && xs.state === "in") breakAdd(H, bet, l, hoopOver((xSeen[String(l.g)] || {}).d, HOOP.d[String(l.g)], now), null, null);
            if (!off && xs.st === "open" && xs.state === "in") for (const m of hoopPlays(bet, l, xs, (xSeen[String(l.g)] || {}).d, now)) out.push(m);
            if (!off && xs.st === "open" && xs.state === "in") for (const m of countSteps(bet, l, xs, cnt, cntNow)) out.push(m);
            if (xs.st !== "open") { l.status = xs.st; moved = true; }
            else if (xs.held) { l.held = xs.held; moved = true; }
            else if (!off && xs.state === "in" && xs.have) { steps.push({ l, xs }); hoopLive = true; }
            else if (!off && (xs.state === "in" || (xs.state === "pre" && start && now < start + X_GAME_MS))) hoopLive = true;
            continue;
          }
          const v = idx[l.sel], g = v ? games[v.gid] : games[String(l.g || "")], r = v && rows[v.gid];
          if (!g) continue;
          let st = v ? legState(v, g, v.fight || !r ? null : (v.side ? r[7] : r[9]), r) : looseState(l, g);
          /* a man with no line in a finished NFL box: ESPN's game roster says
             whether he played at all. One who did not voids the leg; a roster
             that will not come holds the answer back for six hours */
          const gone1 = /^(won|lost|void)$/i.test(String(l.status || "")) ? [] : offBox(l, g, v, v && !v.fight && r ? (v.side ? r[7] : r[9]) : null);
          if (gone1.length) {
            const gr = rows[String((v && v.gid) || l.g)] || [];
            if (g.sat === undefined) g.sat = gr[3] === "nfl" ? await satOut(gr[1], "nfl", Object.keys(g.teamId || {})) : new Set();
            if (g.sat && gone1.some(x => g.sat.has(x))) st = "void";
            else if (!g.sat && now < Date.parse(gr[2]) + 6 * 3600000) st = "open";
          }
          if (st === "open" && !cashed(bet) && !(v && v.fight) && !/^(won|lost|void)$/i.test(String(l.status || ""))) breakAdd(H, bet, l, null, g, v);
          if ((st === "won" || st === "lost" || st === "void") && !/^void$/i.test(String(l.status || "")) && String(l.status || "").toLowerCase() !== st) { l.status = st; moved = true; }
          else if (!v && st === "open" && !/^(won|lost)$/i.test(String(l.status || "")) && !cashed(bet)) { const xs = looseStep(l, g, (prev[String(l.g)] || {}).club); if (xs) steps.push({ l, xs }); }
        }
        for (const m of threeSteps(bet, steps)) out.push(m);
        const bs = betState(bet);
        if (bet.status !== bs && !cashed(bet)) {
          bet.status = bs; moved = true;
          // when it was decided, so the balance adds a payout that lands
          // after the balance was set, whenever the bet was placed (Oct 17, 2026)
          if (bs !== "open") bet.settledAt = Date.now();
        }
      }
      for (const m of breakSay(H)) out.push(m);
      if (Object.keys(cntNow).some(k => (cnt[k] || {}).n !== cntNow[k])) {
        for (const k of Object.keys(cntNow)) cnt[k] = { n: cntNow[k], at: now };
        for (const k of Object.keys(cnt)) if (now - cnt[k].at > 2 * 86400000) delete cnt[k];
        await this.ctx.storage.put("mencount", cnt);
      }
      if (posts._moved) {
        delete posts._moved;
        for (const k of Object.keys(posts)) if (now - posts[k] > 4 * 86400000) delete posts[k];
        await this.ctx.storage.put("xpost", posts);
      }
      if (moved) {
        /* written onto the store as it is now, not as it was when this look
           began: the reads above take seconds, and a bet added or taken off
           in that time must not be undone. Only what was settled here goes
           on -- each leg's result, the bet's, and its moment */
        const s1 = await this.ctx.storage.get("kv:dkbets:sent");
        let fresh = null;
        try { fresh = s1 ? JSON.parse(s1.v || "[]") : null; } catch (e) { fresh = null; }
        if (!Array.isArray(fresh)) fresh = sent;
        else {
          const mine = {};
          for (const b of sent) mine[b.id] = b;
          for (const b of fresh) {
            const m = mine[b.id];
            if (!m || (m.legs || []).length !== (b.legs || []).length) continue;
            (b.legs || []).forEach((l, i) => {
              const ml = m.legs[i];
              if (String(ml.sel || "") !== String(l.sel || "")) return;
              if (redo[b.id + "@" + l.sel]) l.status = ml.status;
              else if (/^(won|lost|void)$/.test(String(ml.status || "")) && !/^(won|lost|void)$/i.test(String(l.status || ""))) l.status = ml.status;
              if (ml.held && !l.held) l.held = ml.held;
            });
            const bs = betState(b);
            if (b.status !== bs && !cashed(b)) { b.status = bs; if (bs !== "open") b.settledAt = m.settledAt || Date.now(); }
          }
          /* and only now do the void legs leave their tickets, so the legs
             above were matched one for one */
          for (const b of fresh) settleVoids(b);
        }
        await this.ctx.storage.put("kv:dkbets:sent", { v: JSON.stringify(fresh), exp: (s1 && s1.exp) || 0 });
        /* what was said off the basket that was changed can be said again */
        if (Object.keys(redo).length) {
          const told = (await this.ctx.storage.get("sent")) || {};
          for (const [k, id] of Object.entries(redo)) for (const t of Object.keys(told))
            if (t === "hit@" + k || t === "won@" + id || t.startsWith("one@" + id + "@")) delete told[t];
          await this.ctx.storage.put("sent", told);
        }
        /* the alerts below read these: without the void legs, at the new price */
        for (const b of sent) settleVoids(b);
      }
    } catch (e) {}
    // changes on a leg after it was bet: a teammate ruled out, his passer
    // downgraded -- the first read of a leg is only remembered, never said
    const future = [];
    for (const bet of slips) for (const l of bet.legs || []) {
      const v = idx[l.sel];
      if (v && !v.fight && Date.parse(rows[v.gid][2]) > now) future.push({ bet, l, v });
    }
    if (future.length) {
      let alerts = {};
      try { alerts = await (await fetch(SITE + "/alerts.json")).json(); } catch (e) { alerts = {}; }
      if (!wire) { try { wire = await (await fetch(SITE + "/wire.json")).json(); } catch (e) { wire = {}; } }
      const was = (await this.ctx.storage.get("risk")) || {};
      for (const x of future) {
        const now1 = risks(x.v, alerts[x.v.gid] || {}, wire);
        if (was[x.l.sel]) {
          for (const said of now1) if (!was[x.l.sel].includes(said))
            out.push({ key: "chg@" + x.l.sel + "@" + said, type: "change", title: "Change on your " + ((x.l.label || x.l.pick || "").split(" · ")[0] || "leg"),
                       body: said, url: "/#slip=" + x.bet.id });
        }
        was[x.l.sel] = now1;
      }
      await this.ctx.storage.put("risk", was);
      // rain or wind on a slip's game, said the first time it is read and
      // again whenever it gets worse -- not only remembered, as the risks
      // above are: ATL @ TB read 66% rain when three slips went on it and
      // nothing reached the phone (Jose, Nov 1, 2026: "I need a better alert")
      const wxSaid = (await this.ctx.storage.get("wxsaid")) || {};
      const wxNow = {};
      for (const x of future) {
        const w = (alerts[x.v.gid] || {}).wx || {};
        if (w.in) continue;
        const rain = +w.p || 0, wind = +w.g || 0;
        const windy = w.src === "hourly" ? wind >= 15 : wind >= 20;
        if (rain < 50 && !windy) continue;
        const k = x.bet.id + "@" + x.v.gid;
        const g = wxNow[k] || (wxNow[k] = { bet: x.bet, r: rows[x.v.gid], rain, wind, windy, src: w.src, legs: [] });
        const nm = (x.l.label || x.l.pick || "").split(" · ")[0];
        if (nm && !g.legs.includes(nm)) g.legs.push(nm);
      }
      for (const [k, g] of Object.entries(wxNow)) {
        const prev = wxSaid[k];
        if (prev && g.rain < prev.p + 10 && (!g.windy || prev.w)) continue;
        const bits = [];
        if (g.rain >= 50) bits.push(g.rain + "% rain");
        bits.push((g.src === "hourly" ? "wind " : "gusts to ") + g.wind + " mph");
        out.push({ key: "wx@" + k + "@" + g.rain + "@" + (g.windy ? 1 : 0), type: "change",
                   title: (g.rain >= 50 ? "Rain" : "Wind") + " on your slip: " + g.r[4] + " @ " + g.r[5],
                   body: bits.join(", ") + " at kickoff. On this slip: " + g.legs.join(", ") + ". Rain and wind cut passing and scoring.",
                   url: "/#slip=" + g.bet.id });
        wxSaid[k] = { p: Math.max(g.rain, prev ? prev.p : 0), w: g.windy || !!(prev && prev.w), at: now };
      }
      for (const k of Object.keys(wxSaid)) if (now - wxSaid[k].at > 3 * 86400000) delete wxSaid[k];
      await this.ctx.storage.put("wxsaid", wxSaid);
    }
    // each slip's end, kept for the week's recap
    const hist = (await this.ctx.storage.get("hist")) || {};
    for (const bet of slips) {
      /* the slip's own settled status first, and a result that changes is
         rewritten rather than kept from its first read -- the Oct 3 parlay
         was read as lost mid-settle (Jose, Oct 6, 2026) */
      const own = String(bet.status || "").toLowerCase();
      const st = own === "won" || own === "lost" ? own : slipState(bet, idx, games, rows);
      if (st !== "won" && st !== "lost") continue;
      if (!hist[bet.id]) hist[bet.id] = { res: st, wager: +bet.wager || 0, pay: +bet.topay || 0, at: now };
      else hist[bet.id].res = st;
    }
    for (const k of Object.keys(hist)) if (now - hist[k].at > 60 * 86400000) delete hist[k];
    await this.ctx.storage.put("hist", hist);
    for (const m of news(slips, idx, games, prev, rows)) out.push(m);
    const badge = liveLegs(slips, idx, games, rows);
    await this.tell(out, badge);
    const keep = {};
    for (const [gid, g] of Object.entries(games)) keep[gid] = { qb: g.qb, state: g.state, sc: g.sc, td: g.box || g.state === "pre" ? manTds(g) : (prev[gid] || {}).td, club: clubCounts(g, (prev[gid] || {}).club), last: g.sc ? scored(g, prev[gid] || {}).last : undefined };
    await this.ctx.storage.put("prev", Object.assign(prev, keep));
    /* live only on the games of a slip still open, and never a boxing bout:
       a skipped boxing read counted as live and a settled slip kept the clock
       at a minute for sixteen hours (Oct 12, 2026) */
    const on = liveGames(slips, idx, rows, now);
    if ([...on].some(gid => rows[gid][0] === "bout" && games[gid] && games[gid].state === "in")) return "fight";
    return [...on].some(gid => !games[gid] || games[gid].state === "in" || games[gid].state === "pre") || hoopLive;
  }

  /* The week's account (Jose, Oct 6, 2026): "if I mark something gold and it
     wins... my picks, and then board picks... we were right about this, wrong
     about that, and a parlay is separate". A gold mark is kept the moment it
     is seen -- the marks clear at the day's end -- with what it is a price on;
     the board's lean on each game is kept until kickoff and frozen there. Both
     are graded from the game's final on the site. The week is Tuesday (the
     Contender Series) through Monday Night Football, told Tuesday from 10 AM
     once nothing he tracked that week is still open. */
  async picks(sched, now) {
    const rows = {};
    for (const r of sched) if (r[0] === "game" || r[0] === "bout") rows[r[1]] = r;
    const P = (await this.ctx.storage.get("picks")) || { gold: {}, board: {} };
    let state = null;
    try { state = await (await fetch(SITE + "/state?k=arena-001bff8ddf784985", { cf: { cacheTtl: 0 } })).json(); } catch (e) { state = null; }
    /* a gold mark, and a price put on the slip from a game or fight page --
       both are his picks (Jose, Oct 6, 2026: "there should not be any gaps") */
    const marked = state ? Object.keys(state.placed || {}).filter(k => state.placed[k] === true).concat(Object.keys(state.picks || {})) : [];
    const fresh = [...new Set(marked)].filter(k => !P.gold[k]);
    if (fresh.length) {
      let prices = null;
      try { prices = await (await fetch(SITE + "/prices.json")).json(); } catch (e) { prices = null; }
      if (prices) {
        const idx = legIndex(prices, sched);
        for (const sel of fresh) {
          const v = idx[sel];
          if (!v || !rows[v.gid]) continue;
          P.gold[sel] = { gid: String(v.gid), kind: v.kind, side: v.side, n: v.n || 1, qb: v.qb ? String(v.qb) : "", start: rows[v.gid][2], at: now,
                          fight: v.fight ? 1 : 0, v: v.fight ? v : undefined, r: v.fight ? rows[v.gid] : undefined };
        }
      }
    }
    let sug = null;
    try { sug = await (await fetch(SITE + "/suggest.json")).json(); } catch (e) { sug = null; }
    for (const [gid, g] of Object.entries(sug || {})) {
      const r = rows[gid];
      if (!r || !g || !g.lean || Date.parse(r[2]) <= now) continue;
      const q = g.qb || {};
      P.board[gid] = { start: r[2], lean: g.lean, qb: [String((q.away || {}).id || ""), String((q.home || {}).id || "")] };
    }
    for (const T of [P.gold, P.board]) for (const k of Object.keys(T)) if (now - Date.parse(T[k].start) > 21 * 86400000) delete T[k];
    await this.ctx.storage.put("picks", P);

    const et = etParts(now);
    if (et.wd !== 2 || et.h < 10) return;
    /* told once: the "already sent" check was inside tell(), so the whole
       recap -- every final, every card -- was rebuilt each tick all Tuesday
       after 10 (Oct 12, 2026) */
    const told = (await this.ctx.storage.get("sent")) || {};
    if (told["recap@" + et.date]) return;
    let sent = [];
    try { const s0 = await this.ctx.storage.get("kv:dkbets:sent"); sent = JSON.parse((s0 && s0.v) || "[]"); } catch (e) { sent = []; }
    if (sent.some(b => String(b.status || "open").toLowerCase() === "open" && now - Date.parse(b.placed || 0) < 8 * 86400000)) return;
    const from = now - 7 * 86400000;
    const inWeek = (x) => { const t = Date.parse(x.start); return t >= from && t < now; };
    const finals = {};
    const final = async (gid) => {
      if (gid in finals) return finals[gid];
      let j = null;
      try { const r0 = await fetch(SITE + "/final/" + gid + ".json"); j = r0.ok ? await r0.json() : null; } catch (e) { j = null; }
      if (!j) return (finals[gid] = null);
      const comp = ((j.header || {}).competitions || [])[0] || {};
      const sc = [0, 0], teamSide = {};
      for (const c of comp.competitors || []) {
        const i = c.homeAway === "home" ? 1 : 0;
        sc[i] = +c.score || 0; teamSide[String((c.team || {}).abbreviation || "")] = i;
      }
      const qb = {}, top = [0, 0];
      for (const t of (j.boxscore || {}).players || []) {
        const side = teamSide[String((t.team || {}).abbreviation || "")];
        for (const st of t.statistics || []) {
          const L = st.labels || [];
          for (const a of st.athletes || []) {
            const id = String((a.athlete || {}).id || ""), x = qb[id] || (qb[id] = { pyd: 0, ptd: 0, rtd: 0 });
            if (st.name === "passing") {
              x.pyd = +a.stats[L.indexOf("YDS")] || 0; x.ptd = +a.stats[L.indexOf("TD")] || 0;
              if (side !== undefined && x.pyd > top[side]) top[side] = x.pyd;
            }
            if (st.name === "rushing") x.rtd = +a.stats[L.indexOf("TD")] || 0;
          }
        }
      }
      const done = (((comp.status || {}).type || {}).completed) !== false;
      return (finals[gid] = done ? { sc, qb, top } : null);
    };
    const grade = (F, kind, side, n, qb) => {
      if (!F) return null;
      const me = F.qb[qb] || { pyd: 0, ptd: 0, rtd: 0 };
      if (kind === "ml") return F.sc[side] === F.sc[1 - side] ? null : F.sc[side] > F.sc[1 - side];
      if (kind === "h2h") { const a = qb ? me.pyd : F.top[side], b = F.top[1 - side]; return a === b ? null : a > b; }
      if (kind === "ptd") return me.ptd >= (n || 1);
      if (kind === "atd") return me.rtd >= (n || 1);
      return null;
    };
    const mine = [0, 0], board = [0, 0];
    /* a fight is graded the way his slips' fights are: the card off ESPN's
       scoreboard and legState, every market it settles (ML, KO, SUB, DEC,
       the rounds) */
    const cards = {};
    const fightState = async (g) => {
      const r = g.r || rows[g.gid];
      if (!r || !g.v) return null;
      const ymd = etParts(Date.parse(r[2])).date.replace(/-/g, "");
      const sport = r[3] === "boxing" ? "boxing" : "mma/ufc";
      const k = sport + ymd;
      if (!(k in cards)) {
        try { cards[k] = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/" + sport + "/scoreboard?dates=" + ymd)).json(); } catch (e) { cards[k] = {}; }
      }
      const bout = readBout(g.gid, cards[k]);
      if (!bout || bout.state !== "post") return null;
      const st = legState(g.v, bout, null, r);
      return st === "won" ? true : st === "lost" ? false : null;
    };
    for (const g of Object.values(P.gold)) {
      if (!inWeek(g)) continue;
      const r = g.fight ? await fightState(g) : grade(await final(g.gid), g.kind, g.side, g.n, g.qb);
      if (r !== null) mine[r ? 0 : 1]++;
    }
    for (const [gid, b] of Object.entries(P.board)) {
      if (!inWeek(b)) continue;
      const F = await final(gid), L = b.lean || {};
      const one = (r) => { if (r !== null && r !== undefined) board[r ? 0 : 1]++; };
      if (L.ml) one(grade(F, "ml", L.ml === "home" ? 1 : 0));
      if (L.h2h) one(grade(F, "h2h", L.h2h === "home" ? 1 : 0, 1, ""));
      for (const [w, i] of [["away", 0], ["home", 1]]) {
        if ((L.ptd || {})[w]) one(grade(F, "ptd", i, L.ptd[w], b.qb[i]));
        if ((L.atd || {})[w]) one(grade(F, "atd", i, L.atd[w], b.qb[i]));
      }
    }
    /* his picks and the board's picks only: no parlays, no money (Jose,
       Oct 13, 2026: "don't track my parlays" ... "not how much I won") */
    const parts = [];
    if (mine[0] + mine[1]) parts.push("Your picks " + mine[0] + "–" + mine[1]);
    if (board[0] + board[1]) parts.push("Board picks " + board[0] + "–" + board[1]);
    if (!parts.length) return;
    await this.tell([{ key: "recap@" + et.date, type: "recap", title: "Your week", body: parts.join(". ") + ".", url: "/" }]);
  }

  /* send what has not been sent, of the kinds he has on */
  async tell(msgs, badge) {
    if (!msgs.length || !this.env.VAPID_JWK) return 0;
    const prefs = Object.assign({}, PREFS, (await this.ctx.storage.get("prefs")) || {});
    const sent = (await this.ctx.storage.get("sent")) || {};
    const subs = (await this.ctx.storage.get("subs")) || {};
    const jwk = JSON.parse(this.env.VAPID_JWK);
    let n = 0;
    /* claimed and stored before a single push goes out: two passes running
       side by side each read "sent" before either wrote it back, and the same
       red-zone alert came twice a minute apart (Jose, Oct 25, 2026). With no
       network wait between this read and this write, the second pass sees
       the first one's keys */
    const todo = [];
    for (const m of msgs) {
      if (sent[m.key] || (m.type in prefs && !prefs[m.type] && !(m.also && prefs[m.also]))) continue;
      sent[m.key] = Date.now();
      todo.push(m);
    }
    if (!todo.length) return 0;
    await this.ctx.storage.put("sent", sent);
    for (const m of oneEach(todo)) {
      for (const [ep, sub] of Object.entries(subs)) {
        try {
          // one alert per slip that replaces itself as its legs move -- the free
          // stand-in for DraftKings' Live Activity (Jose, Sep 29, 2026)
          const st = await sendPush(sub, { title: m.title, body: m.body, url: m.url, tag: m.tag || m.key, type: m.type, badge }, jwk);
          if (st === 404 || st === 410) delete subs[ep]; else n++;
        } catch (e) {}
      }
    }
    for (const k of Object.keys(sent)) if (Date.now() - sent[k] > 14 * 86400000) delete sent[k];
    await this.ctx.storage.put("sent", sent);
    await this.ctx.storage.put("subs", subs);
    return n;
  }

  /* the sweep, through the site's /wake; moments are the keys this wake
     serves (sweep@, pre@<id>@<min>, report@, live@<id>@<ms>), handed to
     refresh.py as the workflow's "moments" input (Oct 12, 2026) */
  async wake(mode, moments) {
    try {
      const r = await fetch(SITE + "/wake", { method: "POST",
        headers: { "content-type": "application/json", "x-wake": this.env.WAKE_SECRET || "" },
        body: wakeBody(mode, moments) });
      return r.ok;
    } catch (e) { return false; }
  }
}

export function wakeBody(mode, moments) {
  return JSON.stringify(moments && moments.length ? { mode, moments: moments.join(",") } : { mode });
}

export default {
  async fetch(request, env) {
    const stub = env.CLOCK.get(env.CLOCK.idFromName("board"));
    return stub.fetch(request);
  },
  // once a day, in case an alarm was ever lost: re-arm
  async scheduled(event, env) {
    const stub = env.CLOCK.get(env.CLOCK.idFromName("board"));
    await stub.fetch("https://clock/arm");
  }
};
