/* What his open slips are riding on, read while their games are on, and what
   is worth telling him (Jose, Sep 29, 2026: push alerts, the badge, "2 PTD
   happened, the next is...", red zone, win probability, you won).

   Every leg is tied to its game by DraftKings' own selection id against the
   board's prices (site/prices.json), never by a written name -- the same rule
   the wallet's tracker keeps. */
import { propPct, tdPct, secsOf } from "./legpct.js";
/* ESPN's edge is Akamai and turns away a bare machine call, so every read
   here is made the way a browser makes it -- the site's /espn relay does the
   same (Jose, Sep 17, 2026). Without this the clock's reads failed quietly. */
const ESPN_HEADS = {
  accept: "application/json, text/plain, */*", "accept-language": "en-US,en;q=0.9",
  "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
  referer: "https://www.espn.com/", origin: "https://www.espn.com" };
export async function espnGet(u) {
  /* straight to site.api.espn.com, the host the relay itself falls back to
     since site.web.api began refusing Cloudflare (Oct 13, 2026). Every read
     through the site's /espn relay was a Pages request: the clock's reads on
     each DraftKings beat ran the board to 47,000 a day (Nov 1, 2026). The
     relay stays only for a read ESPN refuses here. */
  try {
    const d = new URL(u);
    if (d.hostname === "site.web.api.espn.com") d.hostname = "site.api.espn.com";
    const r = await fetch(d.toString(), { headers: ESPN_HEADS, cf: { cacheTtl: 5, cacheEverything: true } });
    if (r.ok) return r;
  } catch (e) {}
  return fetch("https://the-arenasports.pages.dev/espn?u=" + encodeURIComponent(u), { headers: ESPN_HEADS });
}
const SITE = "https://the-arenasports.pages.dev";
const MIN = 60000;

/* sel -> {gid, kind, side, n, team, qb, qbName, lg} for every leg the board prices */
export function legIndex(prices, sched) {
  const rows = {};
  for (const r of sched) if (r[0] === "game" || r[0] === "bout") rows[r[1]] = r;
  const out = {};
  const put = (oid, v) => { if (oid && !out[oid]) out[oid] = v; };
  for (const lgk of ["SCHED", "CFB"]) {
    for (const [gid, ml] of Object.entries(prices[lgk] || {})) {
      const r = rows[gid]; if (!r) continue;
      put(ml[1], { gid, kind: "ml", side: 0, team: r[4], lg: r[3] });
      put(ml[3], { gid, kind: "ml", side: 1, team: r[5], lg: r[3] });
    }
  }
  for (const [gid, p] of Object.entries(prices.PROPS || {})) {
    const r = rows[gid]; if (!r) continue;
    for (const side of [0, 1]) {
      const team = side ? r[5] : r[4], qb = side ? r[9] : r[7], qbName = side ? r[8] : r[6];
      ((p.ptd || [])[side] || []).forEach((c, i) => { if (c && c[1]) put(c[1], { gid, kind: "ptd", side, n: i + 1, team, qb, qbName, lg: r[3] }); });
      ((p.atd || [])[side] || []).forEach((c, i) => { if (c && c[1]) put(c[1], { gid, kind: "atd", side, n: i + 1, team, qb, qbName, lg: r[3] }); });
      const h = (p.h2h || [])[side];
      if (h && h[1]) put(h[1], { gid, kind: "h2h", side, team, qb, qbName, lg: r[3] });
    }
  }
  // fights: the moneyline and every prop the board prices, by DraftKings id
  for (const [bid, f] of Object.entries(prices.FIGHTS || {})) {
    const r = rows[bid] || null;
    put(f[1], { gid: bid, kind: "fml", side: 0, fight: 1, who: r ? r[4] : "" });
    put(f[3], { gid: bid, kind: "fml", side: 1, fight: 1, who: r ? r[5] : "" });
  }
  for (const [bid, fp] of Object.entries(prices.FPROPS || {})) {
    for (const [key, v] of Object.entries(fp || {})) {
      if (!Array.isArray(v)) continue;
      const one = v.length === 1;
      v.forEach((c, s0) => { if (c && c[1]) put(c[1], { gid: bid, kind: "fm", key, side: one ? -1 : s0, fight: 1 }); });
    }
  }
  return out;
}

/* a bout as ESPN's fight scoreboard has it: on or over, the round, the
   winner's side and how */
export function readBout(bid, board) {
  const b = { state: "pre", period: 0, clock: "", winner: null, how: "", ids: [] };
  for (const e of board.events || []) for (const c of e.competitions || []) {
    if (String(c.id) !== String(bid)) continue;
    const st = c.status || {};
    b.state = (st.type || {}).state || "pre";
    b.period = st.period || 0; b.clock = st.displayClock || "";
    (c.competitors || []).forEach((m, i) => { b.ids.push(String(m.id)); if (m.winner) b.winner = String(m.id); });
    for (const d of c.details || []) { const t = (d.type || {}).text || ""; if (t.indexOf("Unofficial Winner") === 0) b.how = t.slice(17).trim(); }
    // ESPN's own words for how, said the way a card says them
    b.how = ({ Kotko: "KO/TKO", Decision: "decision", Submission: "submission" })[b.how] || b.how;
  }
  return b;
}

const last = (n) => String(n || "").split(" ").filter(w => !/^(jr\.?|sr\.?|ii|iii|iv)$/i.test(w)).pop() || n;

/* a drive ESPN files under "Downs" is a stop on 4th down only where its last
   play was run on 4th: a half that ran out after one snap on 1st down was
   filed the same way and went out as a turnover (Dec 30, 2026) */
export function stoppedOnFourth(dv) {
  if (!/downs/i.test(String((dv || {}).displayResult || ""))) return false;
  const on = (dv.plays || []).filter(x => !/timeout|end (period|of)|penalty/i.test(((x.type || {}).text) || "")).slice(-1)[0];
  return !!on && +((on.start || {}).down) === 4;
}

/* "1st & Goal at MIA 3" is the red zone for the club with the ball unless the
   yard line named is its own; a down that names no spot is not one */
export function inRedZone(down, club) {
  const m = / at (\S+) (\d{1,2})$/.exec(String(down || "").trim());
  return !!m && m[1] !== club && +m[2] <= 20;
}

/* one game as ESPN has it now: status, score, win chance, possession, red
   zone, and each passer's TDs and yards */
export async function readGame(gid, lg, board) {
  const g = { state: "pre", sc: [0, 0], wpHome: null, poss: null, rz: false, down: "", clock: "", qb: {} };
  const ev = (board.events || []).find(e => String(e.id) === String(gid));
  if (ev) {
    const c = (ev.competitions || [])[0] || {}, st = (c.status || {});
    g.state = (st.type || {}).state || "pre";
    g.clock = (st.type || {}).shortDetail || "";
    for (const x of c.competitors || []) g.sc[x.homeAway === "home" ? 1 : 0] = +x.score || 0;
    g.names = []; g.abbr = []; g.place = [];
    for (const x of c.competitors || []) g.place[x.homeAway === "home" ? 1 : 0] = (x.team || {}).location || "";
    for (const x of c.competitors || []) g.abbr[x.homeAway === "home" ? 1 : 0] = (x.team || {}).abbreviation || "";
    for (const x of c.competitors || []) g.names[x.homeAway === "home" ? 1 : 0] = (x.team || {}).name || (x.team || {}).shortDisplayName || (x.team || {}).abbreviation;
    const s = c.situation || {};
    g.poss = s.possession ? String(s.possession) : null;
    g.down = s.downDistanceText || "";
    const pr = (s.lastPlay || {}).probability;
    if (pr && pr.homeWinPercentage != null) g.wpHome = pr.homeWinPercentage;
    g.teamId = {};
    for (const x of c.competitors || []) g.teamId[String((x.team || {}).id)] = (x.team || {}).abbreviation;
    /* ESPN's flag is up inside either 20: only the other side's 20 is the red
       zone (OSU sacked to its own 16 was sent as "in the red zone", Oct 17, 2026) */
    const side = String(s.possessionText || "").split(" ")[0];
    /* and the down as written must be in there too: on an 85-yard touchdown
       the flag was already up at the goal line while the down still read "2nd
       & 10 at UTAH 15", their own 15 (Dec 30, 2026) */
    g.rz = !!s.isRedZone && !!side && side !== g.teamId[g.poss] && inRedZone(g.down, g.teamId[g.poss]);
  }
  if (g.state !== "pre") {
    try {
      const d = await (await espnGet("https://site.web.api.espn.com/apis/site/v2/sports/football/" + lg + "/summary?event=" + gid)).json();
      for (const t of ((d.boxscore || {}).players) || []) {
        for (const st of t.statistics || []) {
          if (st.name !== "passing" && st.name !== "rushing") continue;
          const lb = st.labels || [], iTD = lb.indexOf("TD"), iY = lb.indexOf("YDS");
          for (const a of st.athletes || []) {
            const id = String((a.athlete || {}).id), q = g.qb[id] = g.qb[id] || { ptd: 0, rtd: 0, pyd: 0 };
            const v = a.stats || [];
            if (st.name === "passing") { q.ptd = +v[iTD] || 0; q.pyd = +v[iY] || 0; }
            else q.rtd = +v[iTD] || 0;
          }
        }
      }
      /* the drive the red-zone alert is keyed on: one alert per trip, however
         many plays, penalties or extra points it takes (Oct 25, 2026) */
      g.drive = String((((d.drives || {}).current) || {}).id || "");
      /* the last drive over, where it ended in a turnover */
      const dv = ((d.drives || {}).previous || []).filter(x => x.displayResult).slice(-1)[0], how = String((dv || {}).displayResult || "");
      if (dv && (/intercept|fumble/i.test(how) || stoppedOnFourth(dv))) {
        const end = ((dv.plays || []).slice(-1)[0] || {}).end || {};
        const on = (dv.plays || []).filter(x => /intercept|fumble/i.test(((x.type || {}).text) || "")).slice(-1)[0] || (dv.plays || []).filter(x => !/timeout|end period/i.test(((x.type || {}).text) || "")).slice(-1)[0] || {};
        g.turn = { id: String(dv.id), side: String((dv.team || {}).abbreviation) === String(((((d.header || {}).competitions || [])[0] || {}).competitors || []).filter(x => x.homeAway === "home").map(x => (x.team || {}).abbreviation)[0]) ? 1 : 0,
                   how: /intercept/i.test(how) ? "Interception" : /fumble/i.test(how) ? "Fumble" : "Stopped on 4th down", at: end.possessionText || "",
                   clock: on.clock && on.period ? on.clock.displayValue + " - " + (["", "1st", "2nd", "3rd", "4th"][on.period.number] || "OT") : "", ms: Date.parse(on.wallclock || "") || 0 };
      }
      const wp = d.winprobability || [];
      if (wp.length && g.wpHome == null) g.wpHome = wp[wp.length - 1].homeWinPercentage;
      /* every man's line and each quarter's points, so a leg the board holds
         no price for still settles off the game (Oct 9, 2026) */
      g.box = {};
      g.plays = (d.scoringPlays || []).map(x => String(x.text || ""));
      g.playTm = (d.scoringPlays || []).map(x => String((x.team || {}).abbreviation || ""));
      g.fg = fgCount(d);
      g.td = tdCount(d);
      g.rec = recCount(d);
      g.hv = halvesOf(d);
      for (const t of ((d.boxscore || {}).players) || []) for (const st of t.statistics || []) {
        const lb = st.labels || [];
        for (const a of st.athletes || []) {
          const nm = (a.athlete || {}).displayName || "", m = g.box[nm] = g.box[nm] || {};
          m.id = String((a.athlete || {}).id || "");
          const line = m[st.name] = {};
          lb.forEach((l, i) => { line[l] = (a.stats || [])[i]; });
        }
      }
      g.ls = {};
      for (const c of ((((d.header || {}).competitions) || [{}])[0] || {}).competitors || [])
        g.ls[(c.team || {}).abbreviation] = (c.linescores || []).map(q => +(q.displayValue != null ? q.displayValue : q.value) || 0);
    } catch (e) {}
  }
  return g;
}

/* the sides of a game being played whose card passer is not among that
   club's passers in ESPN's box score, while someone else is throwing: the
   only case played_qb.py corrects, so the only case worth a live pass
   (Oct 12, 2026: most live passes printed "rows corrected: 0"). A side with
   no passer yet, or a card with no passer on it, says nothing. */
export function qbOff(row, d) {
  const comp = ((((d || {}).header || {}).competitions) || [])[0] || {};
  if (((((comp.status || {}).type) || {}).state) !== "in") return [];
  const side = {};
  for (const c of comp.competitors || []) side[String(((c.team || {}).abbreviation) || "").toUpperCase()] = c.homeAway === "home" ? 1 : 0;
  const threw = [[], []];
  for (const t of ((d.boxscore || {}).players) || []) {
    const s = side[String(((t.team || {}).abbreviation) || "").toUpperCase()];
    if (s === undefined) continue;
    for (const st of t.statistics || []) if (st.name === "passing")
      for (const a of st.athletes || []) threw[s].push(String((a.athlete || {}).id || ""));
  }
  const out = [];
  for (const s of [0, 1]) {
    const card = String(row[s ? 9 : 7] || "");
    if (card && threw[s].length && !threw[s].includes(card)) out.push(s);
  }
  return out;
}

/* a leg off no board price, settled once its game is over: half time / full
   time off the quarters, a count prop off the man's own box-score line --
   the same stats the wallet draws (Jose, Oct 9, 2026: "if the game is over
   ... the markets within" settle) */
const LOOSE = [
  // a TD leg on a game the board drew no ladder for (Sayin 2+, Oct 17, 2026)
  [/passing touchdowns|pass tds/i, [["passing", "TD"]]], [/rushing touchdowns|rush tds/i, [["rushing", "TD"]]],
  [/rush(ing)? \+ rec(eiving)? yards/i, [["rushing", "YDS"], ["receiving", "YDS"]]],
  [/receiving yards|rec yds/i, [["receiving", "YDS"]]], [/longest reception/i, [["receiving", "LONG"]]],
  [/receptions/i, [["receiving", "REC"]]], [/rushing yards|rush yds/i, [["rushing", "YDS"]]],
  [/rushing attempts|carries/i, [["rushing", "CAR"]]], [/passing yards|pass yds/i, [["passing", "YDS"]]],
  [/completions/i, [["passing", "C/ATT", 0]]], [/pass(ing)? attempts/i, [["passing", "C/ATT", 1]]],
  [/interceptions/i, [["passing", "INT"]]], [/solo tackles/i, [["defensive", "SOLO"]]],
  [/tackles/i, [["defensive", "TOT"]]], [/sacks/i, [["defensive", "SACKS"]]],
  [/field goals?/i, [["kicking", "FG", 0]]], [/extra points?/i, [["kicking", "XP", 0]]],
  [/\b(anytime (touchdown|td)( scorer)?|touchdown scorer)\b/i, [["rushing", "TD"], ["receiving", "TD"]]]
];
/* one man's count, off the lines the box holds for him */
const looseSum = (m, src0) => {
  let have = 0;
  for (const src of src0) { let v = ((m[src[0]] || {})[src[1]]); if (src[2] !== undefined && v) v = String(v).split("/")[src[2]]; have += parseFloat(v) || 0; }
  return have;
};
const looseFold = x => String(x).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").replace(/\s+/g, " ").trim().toLowerCase();
/* the touchdowns a man scored any way but a run or a catch. DraftKings'
   anytime scorer is whoever has the ball in the end zone, so a kick or a punt
   back, an interception and a fumble all count, and a pass he threw does not.
   ESPN's defensive TD column repeats some returns and not others, so the
   larger of the two is his count; an offensive man's fumble recovery is only
   in the scoring play's words (Dec 27, 2026; the page counts the same way,
   otherTd in src/34-app-5.js) */
export function otherTd(m, name, plays) {
  const n = c => parseInt((((m || {})[c] || {}).TD), 10) || 0, k = looseFold(name || "");
  let back = n("kickReturns") + n("puntReturns") + n("interceptions");
  if (k) for (const x of plays || []) {
    if (/SAFETY/.test(x)) continue;
    for (const f of x.matchAll(/(?:-?\d+\s+Yds?\s+)?(?:Fumble (?:Recovery|Return)|Return of Blocked)\b/ig))
      if ((" " + looseFold(x.slice(0, f.index))).endsWith(" " + k)) back++;
  }
  return Math.max(n("defensive"), back);
}
/* a scoring play, as a club's defense or special teams has it: 1 when it is
   their touchdown (an interception, a fumble, a kick or a punt back, a
   blocked kick), 0 when it is not, null when its words do not settle it. A
   fumble is theirs only where the man who took it in has a defensive
   touchdown in the box: an offense can fall on its own (Dec 27, 2026) */
export function dstPlay(x, box) {
  if (/(Interception|Kickoff|Kick|Punt)\s+Return\b|Return of (a )?(Blocked|Missed)/i.test(x)) return 1;
  const f = /^(.*?)\s+(?:-?\d+\s+Yds?\s+)?Fumble (?:Return|Recovery)\b/i.exec(x);
  if (f) {
    const k = looseFold(f[1]), nm = Object.keys(box || {}).find(n => looseFold(n) === k);
    return nm && parseInt((((box[nm].defensive || {}).TD)), 10) > 0 ? 1 : null;
  }
  if (/\bpass from\b|\bYds?\s+(Run|Rush)\b|field goal|\bFG\b|safety|two.?point|2.?pt/i.test(x)) return 0;
  return null;
}
function dstState(ab, g) {
  if (!g.plays || !g.playTm) return "open";
  const mine = g.plays.map((x, i) => g.playTm[i] === ab ? dstPlay(x, g.box) : 0);
  if (mine.includes(1)) return "won";
  if (g.state !== "post" || mine.includes(null)) return "open";
  /* points with no scoring play to show for them is a read with a hole in it */
  const i = (g.abbr || []).indexOf(ab);
  return i < 0 || (g.sc[i] > 0 && !g.playTm.includes(ab)) ? "open" : "lost";
}
/* the man a leg names: by his ESPN id where the leg carries it, else his
   whole name, and only for a leg with no id the one man whose surname and
   first initial fit */
function looseMan(g, name, id) {
  const all = Object.keys(g.box);
  const own = id && all.find(x => g.box[x].id === String(id));
  if (own) return g.box[own];
  const who = looseFold(name);
  let hit = all.filter(n => looseFold(n) === who);
  if (hit.length !== 1 && !id) { const p = who.split(" "), last = p[p.length - 1], ini = (p[0] || "")[0];
    hit = all.filter(n => { const f = looseFold(n).split(" "); return f[f.length - 1] === last && f[0][0] === ini; }); }
  return hit.length === 1 ? g.box[hit[0]] : null;
}
/* ---- a leg on the game itself, no man's (Dec 30, 2026) ----
   "Total Field Goals", Over 2.5: both clubs' made field goals added up. The
   market is the whole written name and nothing else, so one club's total or a
   half's is never taken for the game's. A new count of the game is a row in
   GAMELEG and a reading of it on g; build/slip_track.py writes the leg and
   src/36-app-7.js (gameLeg) draws it by the same names. */
const GAMELEG = [[/^total field goals(?: made)?$/i, "fg"], [/^total touchdowns$/i, "td"], [/^team receptions$/i, "rec", true]];
/* a made field goal in ESPN's two ways of writing one ("38 Yd Field Goal",
   "C. Davis 38 yd FG GOOD"). ESPN also writes a miss run back for a touchdown
   as "FG GOOD, ... returns for a TD": that one is not a make */
export const FGMADE = /\byds?\.?\s+(?:field goal\b(?!\s*(?:return|attempt|is\s+no|no\b|miss|block))|FG\s+GOOD\b(?![^(]*\breturn))/i;
/* the kickers' own lines and the scoring plays, which must agree: {box,
   plays, last: the club of the last one, over: ESPN's own word that the game
   is done and every score of it is written down} */
export function fgCount(d) {
  const o = { box: 0, plays: 0, last: "", over: false }, sp = (d || {}).scoringPlays || [], pl = ((d || {}).boxscore || {}).players || [];
  for (const t of pl) for (const st of t.statistics || []) if (st.name === "kicking") {
    const i = (st.labels || []).indexOf("FG");
    for (const a of st.athletes || []) o.box += parseInt(String((a.stats || [])[i] || ""), 10) || 0;
  }
  for (const p of sp) if (FGMADE.test(String(p.text || ""))) { o.plays++; o.last = String((p.team || {}).abbreviation || ""); }
  const c = ((((d || {}).header || {}).competitions) || [])[0] || {}, end = sp[sp.length - 1] || {};
  const pts = (c.competitors || []).reduce((n, x) => n + (+x.score || 0), 0), said = end.homeScore == null ? (sp.length ? pts : 0) : +end.awayScore + +end.homeScore;
  o.over = (((c.status || {}).type) || {}).state === "post" && pl.length === 2 && said === pts;
  return o;
}
/* every touchdown of the game, both clubs', however it was scored (Jan 1,
   2027). plays is the scoring plays that are one: ESPN's own word for it, and
   in a settled file, which keeps only the words, any that is no field goal,
   no safety and no conversion run back. box is how many of them the points on
   the board can pay for, six each, so a play listed before or after its
   points is not counted on its own word */
export const isTd = p => {
  const k = String(((p || {}).scoringType || {}).name || ""), x = String((p || {}).text || "").replace(/\([^)]*\)/g, " ");
  return k ? k === "touchdown" : !!x.trim() && !FGMADE.test(String((p || {}).text || "")) && !/\bsafety\b|\bdefensive (?:pat|2|two|extra)|conversion/i.test(x);
};
export function tdCount(d) {
  const sp = (d || {}).scoringPlays || [], fg = fgCount(d), c = ((((d || {}).header || {}).competitions) || [])[0] || {};
  const pts = (c.competitors || []).reduce((n, x) => n + (+x.score || 0), 0), td = sp.filter(isTd), rest = sp.length - td.length - fg.plays;
  const o = { plays: td.length, box: Math.max(0, Math.min(td.length, Math.floor((pts - 3 * fg.plays) / 6))), last: "", over: fg.over };
  if (td.length) o.last = String((td[td.length - 1].team || {}).abbreviation || "");
  /* points with no scoring play to show for them: the list has a hole in it */
  if (pts > 8 * td.length + 3 * fg.plays + 2 * rest) o.over = false;
  return o;
}
/* each club's catches, [away, home]: its receivers' lines added up (box) and
   its passers' completions (plays), which are the same number */
export function recCount(d) {
  const c = ((((d || {}).header || {}).competitions) || [])[0] || {}, over = fgCount(d).over, out = [0, 1].map(() => ({ box: 0, plays: 0, last: "", over }));
  for (const t of ((d || {}).boxscore || {}).players || []) {
    const x = (c.competitors || []).find(y => String((y.team || {}).id || y.id) === String((t.team || {}).id) || (y.team || {}).abbreviation === (t.team || {}).abbreviation);
    if (!x) continue;
    const o = out[x.homeAway === "home" ? 1 : 0];
    for (const st of t.statistics || []) {
      const k = st.name === "receiving" ? ["box", "REC"] : st.name === "passing" ? ["plays", "C/ATT"] : null;
      if (k) for (const a of st.athletes || []) o[k[0]] += parseInt(String((a.stats || [])[(st.labels || []).indexOf(k[1])] || ""), 10) || 0;
    }
  }
  return out;
}
/* each half's points, [away, home], off the quarters: one and two; half: the
   first is over; over: the game is; sound: the quarters add up to the score.
   Overtime is in the second half: Fanatics' house rules take overtime into
   every football bet "unless otherwise stated" and into second-half markets
   by name (Jan 1, 2027). The NBA's summary reads the same way */
export function halvesOf(d) {
  const c = ((((d || {}).header || {}).competitions) || [])[0] || {}, st = c.status || {}, ty = st.type || {};
  const cs = ["away", "home"].map(s => (c.competitors || []).find(x => x.homeAway === s) || {});
  const q = cs.map(x => (x.linescores || []).map(y => parseFloat(y.displayValue != null ? y.displayValue : y.value) || 0)), sum = a => a.reduce((x, y) => x + y, 0);
  return { one: q.map(a => sum(a.slice(0, 2))), two: q.map(a => sum(a.slice(2))), half: ty.state === "post" || +st.period > 2 || /halftime/i.test(String(ty.name || "") + String(ty.shortDetail || "")),
           over: ty.state === "post" && /^final/i.test(String(ty.shortDetail || ty.detail || "")), ab: cs.map(x => String((x.team || {}).abbreviation || "").toUpperCase()),
           sound: q[0].length > 1 && q[1].length > 1 && cs.every((x, i) => sum(q[i]) === +x.score) };
}
/* ---- a club to win both halves (Jan 1, 2027) ----
   market "Win Both Halves", pick "UGA": ahead in the first half on its own and
   in the second on its own; a half tied is a half not won. Lost the moment the
   first half ends without a lead, won only at the final. {ab, side, hv, st},
   null for any other leg. The page's halvesLeg (src/36-app-7.js) is the same */
export function halvesLeg(l, hv) {
  const ab = /^win both halves$/i.test(String((l || {}).market || "").trim()) && String(l.pick || "").trim().toUpperCase();
  if (!ab) return null;
  const o = { ab, side: String(l.evn || "").split("@").map(t => t.trim().toUpperCase()).indexOf(ab), hv: hv || null, st: "open" };
  if (!hv || o.side < 0 || !hv.sound) return o;
  const up = h => h[o.side] > h[1 - o.side];
  if (hv.half && !up(hv.one)) o.st = "lost";
  else if (hv.over) o.st = up(hv.two) ? "won" : "lost";
  return o;
}
/* how it stands at a break, for the break's alert */
const halvesSay = (nm, h) => {
  const by = a => a[h.side] - a[1 - h.side], say = n => n > 0 ? "up " + n : n < 0 ? "down " + -n : "tied";
  return !h.hv.half ? nm + " " + say(by(h.hv.one)) + ", need both halves" : nm + " won the 1st half by " + by(h.hv.one) + (h.hv.two[0] + h.hv.two[1] ? ", " + say(by(h.hv.two)) + " in the 2nd" : ", need the 2nd");
};
/* {have, need, line, under, sure, over} for a leg on the game or on one club's
   count of it (pick "UGA 20+"), else null. have counts only what both of
   ESPN's lists hold; sure is that they agree. A club's catches at the final
   are its receivers' own lines */
export function gameLeg(l, g) {
  const row = GAMELEG.find(x => x[0].test(String((l || {}).market || "").trim())), k = /^(?:(\S+)\s+)?(?:(over|under)\s+(\d+(?:\.\d+)?)|(\d+)\+)$/i.exec(String((l || {}).pick || "").trim());
  if (!row || !k || !!row[2] !== !!k[1]) return null;
  const side = k[1] ? String(l.evn || "").split("@").map(t => t.trim().toUpperCase()).indexOf(k[1].toUpperCase()) : -1;
  let c = g && g[row[1]];
  if (c && row[2]) { c = c[side]; if (c && c.over && c.box) c = { ...c, plays: c.box }; }
  const line = k[4] ? +k[4] - 0.5 : +k[3], o = { kind: row[1], side, line, under: /^u/i.test(k[2] || ""), need: Math.floor(line) + 1, have: 0, sure: false, over: false, last: "" };
  return c ? Object.assign(o, { have: Math.min(c.box, c.plays), sure: c.box === c.plays, over: c.over, last: c.last }) : o;
}
/* past the line it is decided at once; short of it only when the game is
   over; a whole number landed on is given back */
export function gameLegState(x) {
  if (x.have > x.line) return x.under ? "lost" : "won";
  if (!x.over || !x.sure) return "open";
  return x.have === x.line ? "void" : x.under ? "won" : "lost";
}
/* ---- the winning margin (Jan 1, 2027) ----
   market "Winning Margin", pick "ND by 1-12" or "UGA by 13+": that club wins
   the game by that many, overtime counted. Only the final settles it, and a
   tie or the other club winning loses. {side, lo, hi, by: his club's lead
   now, st}, null for any other leg. The page's marginLeg (src/36-app-7.js)
   is the same rule */
export function marginLeg(l, g) {
  const k = /^winning margin$/i.test(String((l || {}).market || "").trim()) && /^(\S+) by (\d+)(?:-(\d+)|\+)$/i.exec(String(l.pick || "").trim());
  if (!k) return null;
  const two = String(l.evn || "").split("@").map(t => t.trim().toUpperCase()), ab = k[1].toUpperCase();
  const o = { ab, side: two.length === 2 ? two.indexOf(ab) : -1, lo: +k[2], hi: k[3] ? +k[3] : Infinity, by: null, st: "open" };
  if (!g || g.state === "pre" || o.side < 0 || !g.sc) return o;
  o.by = g.sc[o.side] - g.sc[1 - o.side];
  /* a game called off is "post" too: only the word Final decides */
  if (g.state === "post" && /^final/i.test(String(g.clock || ""))) o.st = o.by >= Math.max(1, o.lo) && o.by <= o.hi ? "won" : "lost";
  return o;
}
/* the count a leg asks for and how many he has: {have, need, stat, who}, or
   null when the market or the man is not found. An anytime touchdown is any
   he scored; a man with no line of his own can still have one, off the
   scoring play's words */
function looseHave(l, g) {
  const gl = gameLeg(l, g);
  if (gl) return { have: gl.have, need: gl.under ? 0 : gl.need, who: "", any: false, rec: gl.kind === "rec" };
  const mk = String(l.market || ""), stat = LOOSE.find(x => x[0].test(mk));
  if (!stat || !g || !g.box) return null;
  const who = mk.replace(stat[0], "").replace(/\b(made|o\/u|over\/under|milestones?|alt(ernate)?)\b/ig, "").trim(), any = /anytime|scorer/i.test(String(stat[0]));
  const man = looseMan(g, who, l.pid), m = /^(\d+)\+/.exec(String(l.pick || "").trim()), more = any ? otherTd(man, who, g.plays) : 0;
  if (!man && !more) return null;
  return { have: (man ? looseSum(man, stat[1]) : 0) + more, need: m ? +m[1] : 0, who, any, rec: stat[1].length === 1 && stat[1][0][1] === "REC" };
}
/* a club's big count, 15 or more asked for, is said at every fifth one, then
   one away, then the hit (Jose, Jan 1, 2027: "5, 10, 15, 19 and 20"); a
   smaller one is said one away only. A new club count is a row here and in
   GAMELEG: what one is called, and more than one */
const CLUBSAY = { rec: ["catch", "catches"] };
/* each club's counts as far as they have got, [away, home], kept from look to
   look so a fifth already passed is never said late. Null until a game first
   read under way has been looked at once */
export function clubCounts(g, was) {
  const out = {};
  for (const k of Object.keys(CLUBSAY)) {
    const now = (g || {})[k], old = (was || {})[k];
    out[k] = now ? [0, 1].map(i => Math.max(Math.min(now[i].box, now[i].plays), (old || [])[i] || 0)) : g && g.state === "pre" ? [0, 0] : old || null;
  }
  return out;
}
/* a receptions leg still short, in the shape threeSteps reads (hoopState).
   was: clubCounts of the look before */
export function looseStep(l, g, was) {
  if (!g || g.state !== "in" || / - .+ moneyline$/i.test(String(l.market || ""))) return null;
  const f = gameLeg(l, g);
  if (f && f.side >= 0) {
    const old = ((was || {})[f.kind] || [])[f.side], ab = String(l.pick || "").trim().split(/\s+/)[0];
    if (f.under || !CLUBSAY[f.kind] || !f.have || f.have >= f.need) return null;
    const five = f.need >= 15 && old != null && Math.floor(f.have / 5) > Math.floor(old / 5) ? Math.floor(f.have / 5) * 5 : 0;
    return { stat: f.kind, club: (g.place || [])[f.side] || (g.names || [])[f.side] || ab, ab, five, have: f.have, need: f.need, at: String(g.clock || "").replace(" - ", " ") };
  }
  /* each field goal, said as each three is, with the club that made it */
  if (f) return !f.under && f.have && f.sure && f.have < f.need
    ? { stat: f.kind, have: f.have, need: f.need, by: (g.names || [])[(g.abbr || []).indexOf(f.last)] || f.last, at: hoopWhen({ type: { shortDetail: g.clock } }) } : null;
  const x = looseHave(l, g);
  return x && x.rec && x.need && x.have < x.need ? { stat: "rec", have: x.have, need: x.need, at: hoopWhen({ type: { shortDetail: g.clock } }) } : null;
}
export function looseState(l, g) {
  /* a count leg lands the moment the count reaches it, live, not at the
     final (Oct 12, 2026: Bass's 1+ FG went in at 13:23 of the 1st and no
     alert came); HT/FT and an under still wait for the final */
  if (!g || g.state === "pre") return "open";
  const post = g.state === "post";
  const mk = String(l.market || ""), pick = String(l.pick || "").split(" \u00b7 ")[0].trim();
  if (/half ?time ?\/ ?full ?time/i.test(mk)) {
    if (!post) return "open";
    const two = pick.split("/").map(t => t.trim().split(" ")[0].toUpperCase()), ab = Object.keys(g.ls || {});
    if (ab.length !== 2) return "open";
    const lead = n => { const a = (g.ls[ab[0]] || []).slice(0, n).reduce((x, y) => x + y, 0), b = (g.ls[ab[1]] || []).slice(0, n).reduce((x, y) => x + y, 0);
      return a > b ? ab[0] : b > a ? ab[1] : "TIE"; };
    const want = t => /^(TIE|DRAW)/.test(t) ? "TIE" : t;
    return lead(2) === want(two[0]) && lead(4) === want(two[1]) ? "won" : "lost";
  }
  /* two men head to head ("Javonte Williams v Bhayshul Tuten - Rushing Yards
     Moneyline", the pick a man's name): the higher count, at the final only.
     DraftKings' football rules: a two-way market pushes on a tie, and every
     man in a player prop must be in on one play or it is void. A push is given
     back like a void. A man with no line in the box may have played without a
     touch or not at all, so that stays open here (satOut says which)
     (Dec 27, 2026). A spread or a total between two men is not this market */
  const vs = /^(.+?)\s+vs?\.?\s+(.+?)\s+-\s+(.+?)\s+moneyline$/i.exec(mk.trim());
  if (vs) {
    const sv = LOOSE.find(x => x[0].test(vs[3]));
    if (!post || !sv || !g.box) return "open";
    const p = looseFold(pick), one = p === looseFold(vs[1]), two = p === looseFold(vs[2]);
    if (one === two) return "open";
    const me = looseMan(g, one ? vs[1] : vs[2], l.pid), him = looseMan(g, one ? vs[2] : vs[1], l.opp);
    if (!me || !him || me === him) return "open";
    const a = looseSum(me, sv[1]), b = looseSum(him, sv[1]);
    return a > b ? "won" : b > a ? "lost" : "void";
  }
  const mg = marginLeg(l, g) || halvesLeg(l, g.hv);
  if (mg) return mg.st;
  const gl = gameLeg(l, g);
  if (gl) return gameLegState(gl);
  const stat = LOOSE.find(x => x[0].test(mk));
  if (!stat || !g.box) return "open";
  const dst = /^([A-Z]{2,4})\b.*\bD\/ST\b/.exec(mk);
  if (dst) return /anytime (touchdown|td)|touchdown scorer/i.test(mk) ? dstState(dst[1], g) : "open";
  const x = looseHave(l, g);
  if (!x) return "open";
  const have = x.have;
  let m;
  if ((m = /^(\d+)\+$/.exec(pick))) return have >= +m[1] ? "won" : post ? "lost" : "open";
  if ((m = /^over\s+([\d.]+)$/i.exec(pick))) return have > +m[1] ? "won" : post ? "lost" : "open";
  if ((m = /^under\s+([\d.]+)$/i.exec(pick))) return have >= +m[1] ? "lost" : post ? "won" : "open";
  return "open";
}

/* ---- a basketball leg, off ESPN's own box score (Dec 26, 2026) ----
   The clock's rows are football games and bouts, so a "2+ 3PM" leg had no
   path here at all: a five-leg threes ticket sat open nine hours after DEN @
   GS went final with Jokic at 0 (only the screenshot's own word had marked
   its first two legs). Every NBA leg now settles here with no device open:
   threes, points, rebounds, assists, the sums, a double-double, a
   triple-double and the moneyline, whichever book the ticket came from.

   The man is found by his ESPN id (the leg's pid); with none, by his name
   only where exactly one man in that box score fits. A count leg is won the
   moment the count is reached and lost only at the final. A man who did not
   play is never won or lost: the books void that leg, and so does this. */
const HOOP_FOOT = /touchdown|\btds?\b|passing|rushing|receiving|yards|interception|field goal|tackle|completions|receptions|extra point|sack|kick|punt|carries|longest|attempts|round|decision|distance|knockout|submission|\bko\b/i;
const HOOP_STATS = [
  ["pra", /p(oin)?ts?\s*\+\s*reb\w*\s*\+\s*ast|points.*rebounds.*assists|\bpra\b/i, ["PTS", "REB", "AST"]],
  ["pr", /points.*rebounds|pts\s*\+\s*reb|\bp\s*\+\s*r\b|\bpr\b/i, ["PTS", "REB"]],
  ["pa", /points.*assists|pts\s*\+\s*ast|\bp\s*\+\s*a\b|\bpa\b/i, ["PTS", "AST"]],
  ["td", /triple.?double/i, null], ["dd", /double.?double/i, null],
  ["tpm", /three|3.?pointers?|3pm|3.?pt/i, ["3PT"]],
  ["pts", /\bpoints?\b|\bpts\b/i, ["PTS"]], ["reb", /rebound|\breb\b/i, ["REB"]], ["ast", /assist|\bast\b/i, ["AST"]]
];
/* each man's threes as the last read had them, for the words of an alert */
const SHOT = {};
export const shotOf = l => SHOT[l.g + ":" + (String(l.pid || "") || l.label)] || "";
/* his night beside his usual (Dec 27, 2026: "Can you add avg attempt. And
   mins"): minutes off the same read, and the season's threes tried and
   minutes a game off ESPN's log of his games (hoopAvg, once a day a man) */
const MINS = {};
export const AVG = {};
export function hoopAvg(j) {
  const st = ((((j || {}).seasonTypes) || []).find(x => /regular/i.test(String(x.displayName || ""))) || {}).summary;
  const v = ((((st || {}).stats) || []).find(x => x.type === "avg") || {}).stats, lb = (j || {}).labels || [];
  if (!v) return null;
  const t = /-([\d.]+)$/.exec(String(v[lb.indexOf("3PT")] || "")), m = parseFloat(v[lb.indexOf("MIN")]);
  return { a: t ? +t[1] : null, m: isFinite(m) ? Math.round(m) : null };
}
/* "1 for 3 (5.2/g), 22 min (32/g), " -- what is not known is not said */
function hoopNow(l, xs, shot) {
  const v = AVG[String(l.pid || "")] || {}, so = shot || shotOf(l), mn = MINS[l.g + ":" + String(l.pid || "")];
  /* 0/0, 1/3 (Dec 27, 2026: "No threes up can be 0/0") */
  const a = xs.stat !== "tpm" ? "" : (so || "0/0") + (v.a != null ? " (" + v.a + "/g)" : "");
  const b = mn == null ? "" : mn + " min" + (v.m != null ? " (" + v.m + "/g)" : "");
  return [a, b].filter(Boolean).map(x => x + ", ").join("");
}
const hoopFold = x => String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").replace(/\s+/g, " ").trim().toLowerCase();
export function hoopStat(l) {
  for (const text of [String(l.market || ""), String(l.label || "")]) {
    if (!text || HOOP_FOOT.test(text)) continue;
    const hit = HOOP_STATS.find(x => x[1].test(text));
    if (hit) return hit;
  }
  return null;
}
/* "SA Spurs/SA Spurs" on Half Time / Full Time: who leads at the half and who
   wins, by their letters; null for any other leg (Jan 1, 2027) */
export function hoopHtft(l) {
  if (!/half ?time ?\/ ?full ?time/i.test(String((l || {}).market || ""))) return null;
  const two = String(l.pick || "").split(" \u00b7 ")[0].split("/").map(t => t.trim().split(" ")[0].toUpperCase().replace(/^DRAW$/, "TIE"));
  return two.length === 2 && two[0] && two[1] ? two : null;
}
const hoopMl = l => !hoopHtft(l) && /money\s*line/i.test(String(l.market || "")) || /(^|[\s\u2016])ML\b/.test(String(l.label || "") + " " + String(l.pick || ""));
/* is this leg the NBA's? rows are the clock's football games and bouts, tips
   the schedule's NBA rows, clubs the NBA's abbreviations. A game leaves the
   schedule once it is played, so a late game's leg is known by what is
   written on the leg itself: DraftKings' NBA league in its id, the tracker's
   own nba: id, a basketball market, or a moneyline between two NBA clubs */
export function isHoop(l, rows, tips, clubs) {
  if (!l || !l.g || (rows && rows[String(l.g)])) return false;
  if (l.lgx) return String(l.lgx).toLowerCase() === "nba";
  const sel = String(l.sel || "");
  if (/^nba:/.test(sel) || /L42648Q/.test(sel) || (tips && tips[String(l.g)])) return true;
  if (hoopStat(l)) return true;
  if (hoopMl(l) && clubs) {
    const two = String(l.evn || "").split("@").map(t => t.trim().toUpperCase());
    return two.length === 2 && clubs.has(two[0]) && clubs.has(two[1]);
  }
  return false;
}
/* ---- a void leg leaves its ticket, and the ticket goes on without it ----
   bet.legs holds the legs still in play or decided, bet.voidLegs the ones the
   book gives back, so nothing that walks the legs ever counts one. The price
   is worked out by taking the void leg's decimal odds off the ticket's; what
   it was stays in odds0 and topay0, and worked says ours is a figure we made,
   which the book's own replaces. A leg or a ticket with no odds is never
   guessed at: the price and the payout go blank. FanCash is not paid back
   with a win, so its payout is the winnings alone. build/voids.py is the same
   rule; change both together (Dec 27, 2026) */
const decOf = o => { const n = parseInt(String(o == null ? "" : o).replace(/\u2212/g, "-"), 10); return !n ? 0 : n > 0 ? 1 + n / 100 : 1 + 100 / -n; };
const isVoid = l => /^void$/i.test(String((l || {}).status || ""));
export function settleVoids(bet) {
  const out = (bet.legs || []).filter(isVoid);
  if (!out.length) return false;
  bet.legs = bet.legs.filter(l => !isVoid(l));
  bet.voidLegs = (bet.voidLegs || []).concat(out);
  if (!bet.legs.length) {
    Object.assign(bet, { status: "void", returned: +bet.wager || 0, settledAt: bet.settledAt || Date.now() });
    return true;
  }
  if (bet.odds0 === undefined) { bet.odds0 = bet.odds || ""; bet.topay0 = bet.topay == null ? null : bet.topay; }
  const d = decOf(bet.odds), cut = out.reduce((t, l) => t * decOf(l.odds), 1), fan = /fan\s*cash/i.test(String(bet.boost || ""));
  if (d && cut && d / cut > 1) {
    const n = d / cut, f = x => fan ? x - 1 : x;
    bet.topay = +bet.topay ? Math.round(bet.topay * f(n) / f(d) * 100) / 100 : null;
    bet.odds = n >= 2 ? "+" + Math.round((n - 1) * 100) : "\u2212" + Math.round(100 / (n - 1));
  } else { bet.odds = ""; bet.topay = null; }
  bet.worked = 1;
  return true;
}
/* the ticket's own answer off its legs: void ones are out of it */
export function betState(bet) {
  const ls = (bet.legs || []).filter(l => !isVoid(l)).map(l => String(l.status || "").toLowerCase());
  if (!ls.length) return (bet.voidLegs || []).length || (bet.legs || []).length ? "void" : "open";
  return ls.includes("lost") ? "lost" : ls.every(x => x === "won") ? "won" : "open";
}
/* the men of an NFL leg a finished game's box score does not hold, by id: a
   man there has played. none for a leg with no id: a name that did not match
   is never a man who did not play */
export function offBox(l, g, v, other) {
  if (!g || g.state !== "post" || !g.box) return [];
  const ids = v ? (/^(ptd|atd|h2h)$/.test(v.kind) ? [v.qb].concat(v.kind === "h2h" ? [other] : []) : []) : [l.pid, l.opp];
  const men = new Set(Object.values(g.box).map(m => String(m.id || "")));
  return men.size < 2 ? [] : ids.filter(Boolean).map(String).filter(x => !men.has(x));
}
/* who was on an NFL club's sheet for a finished game and never played (the
   inactives and those scratched), off ESPN's own game roster: a Set of ids,
   or null when a roster would not come. A man on neither sheet is not known */
export async function satOut(gid, lg, clubs) {
  const out = new Set();
  for (const id of clubs || []) {
    try {
      const r = await espnGet("https://sports.core.api.espn.com/v2/sports/football/leagues/" + lg + "/events/" + gid + "/competitions/" + gid + "/competitors/" + id + "/roster");
      const list = r.ok ? ((await r.json()) || {}).entries || [] : [];
      if (list.length < 30) return null;
      for (const e of list) if (e.didNotPlay === true || e.valid === false) out.add(String(e.playerId));
    } catch (e) { return null; }
  }
  return out;
}
/* ESPN's summary with NBA.com's counts laid over it (Dec 31, 2026: ESPN had a
   made three 29 to 46 seconds after the shot, NBA.com 5 to 15). rec is the last
   reading of build/nba_live.py: {at, per, clk, men: {ESPN id: [points, rebounds,
   assists, steals, blocks, threes, threes tried]}, names: the same by whole name
   for a man with no id on record}. Each count is the higher of the two, so ESPN
   arriving late neither says a make again nor takes it back, and a basket that
   is changed goes back once both have it so. A reading is let go once ESPN's
   game has passed its moment and it is two minutes old: a wrong one cannot
   stand over ESPN's own box. With no reading this is ESPN's summary untouched */
const HOOP_AT = { PTS: 0, REB: 1, AST: 2, STL: 3, BLK: 4 };
export function hoopOver(d, rec, now) {
  const comp = ((((d || {}).header || {}).competitions) || [])[0], st = (comp || {}).status || {}, state = (st.type || {}).state;
  if (!comp || !rec || !(state === "in" || state === "post")) return d;
  const per = +st.period || 0, clk = secsOf(st.displayClock);
  const past = state === "post" || per > rec.per || (per === rec.per && clk <= rec.clk);
  if (past && now - rec.at > 2 * MIN) return d;
  const men = (((d.boxscore || {}).players) || []).flatMap(t => (t.statistics || []).flatMap(s => s.athletes || []));
  const by = {};
  for (const [nm, c] of Object.entries(rec.names || {})) {
    const fit = men.filter(a => hoopFold((a.athlete || {}).displayName) === hoopFold(nm));
    if (fit.length === 1) by[String(fit[0].athlete.id)] = c;
  }
  Object.assign(by, rec.men || {});
  const lay = (a, labels) => {
    const c = by[String((a.athlete || {}).id || "")];
    if (!c || !c.some(x => x > 0)) return a;
    const had = (a.stats || []).length ? a.stats : null;
    const stats = labels.map((lab, i) => {
      const v = had ? had[i] : lab === "MIN" ? "" : /^(FG|3PT|FT)$/.test(lab) ? "0-0" : "0";
      if (lab === "3PT") { const k = String(v).split("-"), m = Math.max(+k[0] || 0, c[5]); return m + "-" + Math.max(+k[1] || 0, c[6], m); }
      return lab in HOOP_AT ? String(Math.max(parseFloat(v) || 0, c[HOOP_AT[lab]])) : v;
    });
    return { ...a, didNotPlay: false, stats };
  };
  const q = +rec.per > 4 ? "OT" : ["", "1st", "2nd", "3rd", "4th"][+rec.per];
  return { ...d, when: past || !q || !rec.clk ? undefined : Math.floor(rec.clk / 60) + ":" + String(rec.clk % 60).padStart(2, "0") + " - " + q,
    boxscore: { ...d.boxscore, players: (((d.boxscore || {}).players) || []).map(t => ({ ...t, statistics: (t.statistics || []).map(s => ({ ...s, athletes: (s.athletes || []).map(a => lay(a, s.labels || [])) })) })) } };
}
/* the men NBA.com is to be read for: {game: [ESPN ids]}, "*" for a leg with no
   id, off every ticket still open, in the games given */
export function hoopWant(sent, live) {
  const out = {};
  for (const b of sent || []) {
    if (/^cash/i.test(String(b.status || "")) || betState(b) !== "open") continue;
    for (const l of b.legs || []) {
      const g = String(l.g || "");
      if (!live.has(g) || !hoopStat(l) || /^(lost|void)$/i.test(String(l.status || ""))) continue;
      const m = out[g] = out[g] || [], k = String(l.pid || "") || "*";
      if (!m.includes(k)) m.push(k);
    }
  }
  return out;
}
/* {st: won|lost|void|open, why} for one leg against ESPN's summary of its game.
   void: the game is over and the man did not play (his own row says so, or
   ESPN lists him out and he has no row), or a whole-number line landed on
   itself. A man who could not be found is open, never void */
export function hoopState(l, d) {
  const open = (why) => ({ st: "open", why: why || "" });
  const comp = ((((d || {}).header || {}).competitions) || [])[0];
  if (!comp) return open("nogame");
  const state = (((comp.status || {}).type) || {}).state || "pre";
  if (state === "pre") return open();
  const post = state === "post";
  const bh = halvesLeg(l, halvesOf(d));
  if (bh) return bh.side < 0 || (bh.st === "open" && bh.hv.over) ? open("nohalf") : bh.st === "open" ? open() : { st: bh.st, why: "" };
  const hf = hoopHtft(l);
  if (hf) {
    /* lost the moment the half ends without them ahead, won only at the final;
       overtime counts toward the full time */
    const cs = comp.competitors || [], ab = c => String(((c || {}).team || {}).abbreviation || "").toUpperCase();
    const a = cs.find(c => c.homeAway === "away"), h = cs.find(c => c.homeAway === "home"), two = [ab(a), ab(h)];
    if (!a || !h || hf.some(x => x !== "TIE" && !two.includes(x))) return open("noside");
    const lead = (x, y) => x > y ? two[0] : y > x ? two[1] : "TIE", st = comp.status || {};
    const q = c => (c.linescores || []).slice(0, 2).map(x => parseFloat(x.displayValue != null ? x.displayValue : x.value));
    const qa = q(a), qh = q(h), half = (post || +st.period > 2 || /halftime/i.test(String((st.type || {}).name || ""))) &&
      qa.length === 2 && qh.length === 2 && qa.concat(qh).every(isFinite) ? lead(qa[0] + qa[1], qh[0] + qh[1]) : "";
    if (half && half !== hf[0]) return { st: "lost", why: "" };
    if (!post) return open();
    const x = +a.score, y = +h.score;
    if (!isFinite(x) || !isFinite(y) || x === y) return open("noscore");
    if (lead(x, y) !== hf[1]) return { st: "lost", why: "" };
    return half ? { st: "won", why: "" } : open("nohalf");
  }
  const stat = hoopStat(l);
  if (!stat) {
    if (!hoopMl(l)) return open("nomarket");
    if (!post) return open();
    const cs = comp.competitors || [], ab = c => String(((c || {}).team || {}).abbreviation || "").toUpperCase();
    const away = cs.find(c => c.homeAway === "away"), home = cs.find(c => c.homeAway === "home");
    if (!away || !home) return open("nogame");
    /* the side: the tracker's own (an lgx leg), else the club written on the
       pick, else the club's full name in the market */
    let side = -1;
    if (l.lgx && (+l.side === 0 || +l.side === 1) && l.side !== "" && l.side != null) side = +l.side;
    if (side < 0) {
      const words = (String(l.pick || "") + " " + String(l.label || "")).toUpperCase().split(/[^A-Z0-9]+/);
      const a = words.includes(ab(away)), h = words.includes(ab(home));
      if (a !== h) side = a ? 0 : 1;
    }
    if (side < 0) {
      const mk = hoopFold(l.market), nm = c => hoopFold(((c || {}).team || {}).displayName);
      const a = !!nm(away) && mk.includes(nm(away)), h = !!nm(home) && mk.includes(nm(home));
      if (a !== h) side = a ? 0 : 1;
    }
    if (side < 0) return open("noside");
    const me = side ? home : away, him = side ? away : home;
    if (me.winner === true || him.winner === true) return { st: me.winner === true ? "won" : "lost", why: "" };
    const a = +me.score, b = +him.score;
    if (!isFinite(a) || !isFinite(b) || a === b) return open("noscore");
    return { st: a > b ? "won" : "lost", why: "" };
  }
  // the man, by id; by name only where exactly one man in this box fits
  const men = [];
  for (const t of ((d.boxscore || {}).players) || []) for (const s of t.statistics || [])
    for (const a of s.athletes || []) men.push({ a, labels: s.labels || [] });
  let fit = [];
  const pid = String(l.pid || "");
  if (pid) fit = men.filter(m => String((m.a.athlete || {}).id || "") === pid);
  else {
    const title = String(l.market || "").replace(/\b(three pointers?( made)?|3.?pointers?( made)?|points?|rebounds?|assists?|triple.?double|double.?double|made|o\/u|over\/under|milestones?|alt(ernate)?|total|player)\b|[+]/ig, " ");
    const who = hoopFold(title);
    if (who) fit = men.filter(m => hoopFold((m.a.athlete || {}).displayName) === who);
    if (fit.length !== 1) {
      /* the label's own surname ("Murray 2+ 3PM"), where one man has it */
      const sur = hoopFold(String(l.label || "").split(/\s+\d|\s+(over|under|double|triple)\b/i)[0]);
      const lastOf = m => { const w = hoopFold((m.a.athlete || {}).displayName).split(" "); return w[w.length - 1]; };
      const by = sur ? men.filter(m => hoopFold((m.a.athlete || {}).displayName) === sur || lastOf(m) === sur.split(" ").pop()) : [];
      fit = by.length === 1 ? by : fit.length > 1 ? fit : by;
    }
  }
  if (!fit.length && post && pid && (d.injuries || []).some(t => (t.injuries || []).some(i => String((i.athlete || {}).id || "") === pid && /^out$/i.test(String(i.status || "")))))
    return { st: "void", why: "dnp" };
  if (fit.length !== 1) return open("noman");
  const m = fit[0], vals = m.a.stats || [];
  if (m.a.didNotPlay || !vals.length) return post ? { st: "void", why: "dnp" } : open();
  const num = lab => { const i = m.labels.indexOf(lab); return i < 0 ? NaN : parseFloat(String(vals[i]).split("-")[0]); };
  let have, need = 0, under = false, whole = false, tally = "";
  const pick = String(l.pick || "").split(" \u00b7 ")[0].trim(), words = pick + " " + String(l.label || "");
  if (!stat[2]) {
    // ten or more in two (or three) of the five counted columns
    const tens = ["PTS", "REB", "AST", "STL", "BLK"].map(num);
    if (tens.slice(0, 3).some(x => !isFinite(x))) return open("nostat");
    /* his real numbers, 9P-2R-2A, never "0 of 2" (Dec 29, 2026): points, rebounds and
       assists, and steals or blocks only once they are near ten */
    tally = tens.map((x, i) => i < 3 || x >= 5 ? x + ["P", "R", "A", "S", "B"][i] : "").filter(Boolean).join("-");
    have = tens.filter(x => x >= 10).length; need = stat[0] === "td" ? 3 : 2;
    under = /\bno\b/i.test(pick);
  } else {
    have = 0;
    for (const lab of stat[2]) { const x = num(lab); if (!isFinite(x)) return open("nostat"); have += x; }
    let k;
    if ((k = /(\d+)\s*\+/.exec(pick)) || (k = /(?:^|\s)(\d+)\s*\+/.exec(String(l.label || "")))) need = +k[1];
    else if ((k = /\b(over|under|o|u)\s*(\d+(?:\.\d+)?)/i.exec(words))) {
      under = /^u/i.test(k[1]);
      const line = parseFloat(k[2]); whole = line === Math.floor(line);
      need = Math.floor(line) + 1;
    } else return open("noline");
  }
  if (!need) return open("noline");
  const shot = /^(\d+)-(\d+)$/.exec(String(vals[m.labels.indexOf("3PT")] || ""));
  const mnt = parseInt(vals[m.labels.indexOf("MIN")], 10);
  if (l.g && pid && isFinite(mnt)) MINS[l.g + ":" + pid] = mnt;
  if (stat[0] === "tpm" && shot && l.g) SHOT[l.g + ":" + (pid || l.label)] = shot[1] + "/" + shot[2];
  /* a whole-number line landing exactly on it is a push: the book gives it back */
  if (whole && post && have === need - 1) return { st: "void", why: "push" };
  if (under) return have >= need ? { st: "lost", why: "" } : post ? { st: "won", why: "" } : open();
  return have >= need ? { st: "won", why: "", sure: true } : post ? { st: "lost", why: "" } : Object.assign(open(), { have, need, stat: stat[0], tally, clk: String(d.when || ((comp.status || {}).type || {}).shortDetail || "").replace(" - ", " "), at: hoopWhen(d.when ? { type: { shortDetail: d.when } } : comp.status) });
}
/* "with 4:12 left in the 2nd", "at halftime" */
function hoopWhen(st) {
  const t = String((((st || {}).type) || {}).shortDetail || ""), k = /^([\d:.]+)\s*-\s*(\w+)/.exec(t);
  return k ? " with " + k[1] + " left in " + (/^\d/.test(k[2]) ? "the " : "") + k[2] : /half/i.test(t) ? " at halftime" : /^end/i.test(t) ? " at the " + t.replace(/^E/, "e") : "";
}
/* the man and the threes a "2+ 3PM" leg asks for, off the leg alone */
export function threesOf(l) {
  const st = hoopStat(l), k = /(\d+)\s*\+/.exec(String(l.pick || "")) || /(\d+)\s*\+/.exec(String(l.label || ""));
  if (!st || st[0] !== "tpm" || !k) return null;
  return { who: String(l.label || "").split(/\s+\d/)[0] || String(l.market || "").replace(/\s*(three pointers?|3.?pointers?|3pm)( made)?.*$/i, "").trim(), n: +k[1] };
}
/* the end of a quarter and the half, in a game he has an open leg on (Dec 27,
   2026: "I need half time too", "End of quarter like we still needs two and
   percentage"): the score, what each of his men still needs, and the leg's
   chance, the number My Bets shows. One alert a game a quarter, whichever
   tickets it is on: H is filled leg by leg, breakSay words it. The fourth has
   the final for its own word.
   Which break it is: ESPN's own word, or the next quarter's first ninety
   seconds, since a quarter's end can come and go between two looks */
export function breakOf(per, text, clock, len) {
  if (/half/i.test(text)) return "half";
  const e = /end of (?:the )?(\d)/i.exec(text);
  if (e) return +e[1] === 2 ? "half" : +e[1] < 4 ? +e[1] : 0;
  const s = secsOf(clock);
  if (s === 0 && /\d/.test(String(clock))) return per === 2 ? "half" : per === 1 || per === 3 ? per : 0;
  return (per === 2 || per === 4) && s >= len - 90 ? per - 1 : 0;
}
export function breakAdd(H, bet, l, d, g, v) {
  if ((bet.legs || []).some(x => /^lost$/i.test(String(x.status || "")))) return;
  const gid = String((v && v.gid) || l.g || ""), nm = String(l.label || "").split(/\s+(?:\d+\+|ATD\b|(?:double|triple).?double)/i)[0];
  const say = p => p == null ? "" : " (" + p + "%)", hund = p => Math.max(1, Math.min(99, Math.round(100 * p)));
  let t = null, line = "", at = 0;
  if (d) {
    const c = (((d.header || {}).competitions) || [])[0] || {}, stt = c.status || {}, ty = stt.type || {};
    /* the tip (Dec 27, 2026: "I also need game starts for basketball"): said
       in the first three minutes, with who of his is starting */
    const tip = ty.state === "in" && +stt.period === 1 && secsOf(stt.displayClock) >= 540;
    at = tip ? "tip" : breakOf(+stt.period || 0, String(ty.name || "").replace(/_/g, " ") + " " + String(ty.shortDetail || ""), stt.displayClock, 720);
    if (!at) return;
    const s = w => (c.competitors || []).find(x => x.homeAway === w) || {}, n = x => (x.team || {}).name || (x.team || {}).abbreviation || "";
    t = [n(s("away")), +s("away").score || 0, n(s("home")), +s("home").score || 0];
    const xs = hoopState(l, d), T = { state: "in", detail: String(ty.shortDetail || ""), per: +stt.period || 1, clock: stt.displayClock, sc: [t[1], t[3]] };
    if (tip && xs.st === "open" && hoopStat(l)) {
      const want = String(l.label || "").replace(nm, "").trim(), av = AVG[String(l.pid || "")] || {};
      let on = null;
      for (const tm of ((d.boxscore || {}).players) || []) for (const x of ((tm.statistics || [])[0] || {}).athletes || [])
        if (String((x.athlete || {}).id) === String(l.pid)) on = !!x.starter;
      line = nm + (on === null ? "" : on ? " starting" : " off the bench") + ", " + want.replace("3PM", "threes") +
        (hoopStat(l)[0] === "tpm" && av.a != null ? " (" + av.a + "/g)" : "");
    } else if (xs.need !== undefined && xs.st === "open") {
      const left = xs.need - xs.have, now = hoopNow(l, xs);
      line = xs.tally ? nm + " " + now + xs.tally + say(propPct(T, { g: gid, k: xs.stat, n: xs.need, p: { id: String(l.pid || "") } }, xs.have)) : nm + " " + (xs.stat === "tpm" ? "" : xs.have + " " + ({ pts: "points", reb: "rebounds", ast: "assists" }[xs.stat] || "") + ", ").replace(" ,", ",") + now + left + " to go" +
        say(propPct(T, { g: gid, k: xs.stat, n: xs.need, p: { id: String(l.pid || "") } }, xs.have));
    } else if (hoopHtft(l) && xs.st === "open") {
      const k = hoopHtft(l)[1], m = (c.competitors || []).find(x => String((x.team || {}).abbreviation || "").toUpperCase() === k), i = m && m.homeAway === "home" ? 3 : 1;
      if (m) { const by = t[i] - t[4 - i]; line = n(m) + (by ? (by > 0 ? " up " : " down ") + Math.abs(by) : " tied") + (at === "half" || at === 3 ? ", need the win" : ", need the half and the win"); }
    } else if (halvesLeg(l, halvesOf(d))) {
      const h = halvesLeg(l, halvesOf(d));
      if (h.side >= 0 && h.hv.sound && h.st === "open") line = halvesSay(t[h.side * 2], h);
    } else if (hoopMl(l)) {
      /* the leg's side, asked of the settler itself with a made-up final */
      const d2 = { header: { competitions: [{ status: { type: { state: "post" } }, competitors: (c.competitors || []).map(x => ({ ...x, winner: undefined, score: x.homeAway === "away" ? 1 : 0 })) }] } };
      const r = hoopState(l, d2).st, wp = (d.winprobability || []).slice(-1)[0];
      if ((r === "won" || r === "lost") && wp && wp.homeWinPercentage != null) line = (r === "won" ? t[0] : t[2]) + " to win" + say(hund(r === "won" ? 1 - wp.homeWinPercentage : wp.homeWinPercentage));
    }
  } else if (g && g.state === "in" && (g.names || []).length === 2) {
    const k = /^([\d:.]+)\s*-\s*(\d)/.exec(String(g.clock || "")), per = k ? +k[2] : 0;
    at = breakOf(per, String(g.clock || ""), k ? k[1] : "", 900);
    if (!at) return;
    t = [g.names[0], +g.sc[0] || 0, g.names[1], +g.sc[1] || 0];
    const p = at === "half" ? 2 : at, clk = "0:00";
    if (v && (v.kind === "ptd" || v.kind === "atd")) {
      const q = (g.qb || {})[String(v.qb)] || {}, have = (v.kind === "ptd" ? q.ptd : q.rtd) || 0, n = v.n || 1;
      if (have < n) line = last(v.qbName) + " " + have + " of " + n + (v.kind === "ptd" ? " passing TDs" : " rushing TDs") + say(tdPct(l.odds, n, have, p, clk, false, false));
    } else if (v && v.kind === "ml") {
      if (g.wpHome != null) line = g.names[v.side ? 1 : 0] + " to win" + say(hund(v.side ? g.wpHome : 1 - g.wpHome));
    } else if (!v && marginLeg(l, g)) {
      const m = marginLeg(l, g), c = g.names[m.side];
      if (c && m.by != null) line = c + (m.by ? (m.by > 0 ? " up " : " down ") + Math.abs(m.by) : " tied") + ", need to win by " + m.lo + (m.hi === Infinity ? "+" : "-" + m.hi);
    } else if (!v && halvesLeg(l, g.hv)) {
      const h = halvesLeg(l, g.hv);
      if (h.hv && h.side >= 0 && h.hv.sound && h.st === "open") line = halvesSay(g.names[h.side], h);
    } else if (!v) {
      const x = looseHave(l, g);
      if (x && x.need && x.have < x.need) line = (x.any && !x.have ? nm + " no TD yet" : nm + " " + x.have + " of " + x.need + (x.rec && !x.who ? " catches" : "")) + (x.any || /touchdowns?/i.test(String(l.market)) ? say(tdPct(l.odds, x.need, x.have, p, clk, false, false)) : "");
    }
  }
  if (!t) return;
  const h = H[gid] = H[gid] || { t, at, lines: [], bet: bet.id };
  if (line && !h.lines.includes(line)) h.lines.push(line);
}
export function breakSay(H) {
  return Object.keys(H).map(gid => {
    const [a, x, b, y] = H[gid].t, at = H[gid].at;
    return { tag: "half:" + gid, key: at === "tip" ? "tip@" + gid : at === "half" ? "half@" + gid : "qtr@" + gid + "@" + at, type: at === "tip" || at === "half" ? at : "qtr",
             title: at === "tip" ? a + " at " + b + " just tipped off" : (at === "half" ? "Halftime: " : "End of the " + (at === 1 ? "1st" : "3rd") + ": ") + (y > x ? b + " " + y + ", " + a + " " + x : a + " " + x + ", " + b + " " + y),
             /* his men first, the moneyline last (Dec 27, 2026: "Props first then ml") */
             body: H[gid].lines.slice().sort((p, q) => / to win\b/.test(p) - / to win\b/.test(q)).join("\n"), url: "/#slip=" + H[gid].bet };
  });
}
/* everything his man does toward an open leg, off ESPN's own play list (Dec
   27, 2026: "when they check in and check out and then all attempts"): in
   and out of the game, and each shot at the leg's number. A made three is not
   said here, threeSteps and the leg's own alert say it. One line a man on the
   phone (tag), each play said once (key), and none older than four minutes, so
   a clock that slept through a quarter does not read it all out */
/* a man's line as it stood at one play, off the play list from the tip through
   that play. An alert is sent some seconds after its play, and the box by then
   can hold a make that came later: "checks in" was sent with the count he had
   after it (Dec 31, 2026). null where the list does not start at the tip */
export function lineAt(plays, pid, upto) {
  const n = { pts: 0, reb: 0, ast: 0, stl: 0, blk: 0, tpm: 0, tpa: 0 };
  if (!plays || !plays.length || +((plays[0].period || {}).number) !== 1) return null;
  for (const p of plays) {
    const ids = (p.participants || []).map(x => String(((x || {}).athlete || {}).id || "")), text = String(p.text || ""), i = ids.indexOf(String(pid));
    if (i >= 0) {
      const ty = String((p.type || {}).text || "");
      if (p.shootingPlay && !/\bblocks\b/i.test(text) && i === 0) {
        if (+p.pointsAttempted === 3 && (p.scoringPlay || !/heave/i.test(ty))) n.tpa++;   // a missed heave is the club's, not his
        if (p.scoringPlay) { n.pts += +p.scoreValue || 0; if (+p.scoreValue === 3) n.tpm++; }
      } else if (p.shootingPlay && p.scoringPlay && i === 1 && /assists\)/i.test(text)) n.ast++;
      else if (p.shootingPlay && /\bblocks\b/i.test(text)) { if (i === 1) n.blk++; else if (+p.pointsAttempted === 3) n.tpa++; }
      else if (/rebound/i.test(ty) && i === 0) n.reb++;
      else if (i === 1 && /steals\)/i.test(text)) n.stl++;
    }
    if (p.id === upto) return n;
  }
  return upto === undefined ? n : null;
}
export function hoopPlays(bet, l, xs, d, now) {
  if (!d || xs.need === undefined || !l.pid || (bet.legs || []).some(x => /^lost$/i.test(String(x.status || "")))) return [];
  const pid = String(l.pid), st = xs.stat, out = [];
  const nm = String(l.label || "").split(/\s+(?:\d+\+|(?:double|triple).?double)/i)[0] || "He";
  const word = { tpm: "three", pts: "point", reb: "rebound", ast: "assist" }[st], sums = (hoopStat(l) || [])[2];
  const COL = { PTS: "pts", REB: "reb", AST: "ast", STL: "stl", BLK: "blk", "3PT": "tpm" };
  for (const p of (d.plays || []).slice(-60)) {
    const at = Date.parse(p.wallclock || ""), who = (p.participants || []).map(x => String(((x || {}).athlete || {}).id || ""));
    if (!at || now - at > 4 * 60000 || !who.includes(pid)) continue;
    const q = +((p.period || {}).number) || 0, clk = String((p.clock || {}).displayValue || "");
    const when = (clk ? clk + " " : "") + (q > 4 ? "OT" : ["", "1st", "2nd", "3rd", "4th"][q] || "");
    /* his count at that play, never the box's later one */
    const was = lineAt(d.plays, pid, p.id);
    const have = was && sums && sums.every(c => COL[c]) ? Math.min(xs.have, sums.reduce((a, c) => a + was[COL[c]], 0)) : xs.have;
    const tens = was && ["pts", "reb", "ast", "stl", "blk"].map((c, i) => i < 3 || was[c] >= 5 ? was[c] + "PRASB"[i] : "").filter(Boolean).join("-");
    const need = xs.tally ? tens || xs.tally : !word ? have + " of " + xs.need : (xs.need - have) + " to go";
    const has = hoopNow(l, xs, was && st === "tpm" ? was.tpm + "/" + was.tpa : "");
    const say = (type, title) => out.push({ tag: "man:" + l.g + ":" + pid, key: "play@" + l.g + "@" + p.id + "@" + pid, type, title,
                                            body: (has + need).replace(/^n/, "N") + " \u00b7 " + when, url: "/#slip=" + bet.id });
    if (String((p.type || {}).id) === "584" || /substitution/i.test(String((p.type || {}).text || ""))) {
      const t = /^(.+?) enters the game for (.+)$/i.exec(String(p.text || ""));
      if (t && who.length === 2 && who[0] !== who[1]) say("sub", nm + (who[0] === pid ? " checks in" : " checks out"));
      continue;
    }
    if (!p.shootingPlay || who[0] !== pid || p.scoringPlay) continue;
    if (st === "tpm" && +p.pointsAttempted === 3) say("shot", nm + " misses a three");
    /* a points leg says no miss at all, a two or a three: it has its fives (countSteps) */
  }
  return out;
}
/* a man's points, a sum with points in it, his rebounds or his assists (Jose,
   Jan 1, 2027: "5, 10, 15 ... then one bucket away"): said at every fifth one
   below his number, once when he is close -- two points or fewer off, or one
   rebound or assist -- and then the leg's own hit. seen is each man's count as
   the look before left it, kept: a step he was already past when his leg was
   first looked at is never said, and a look that passes two says the later.
   A five inside the last stretch gives way to it. A five is one key for the
   man, so two tickets on him say it once */
const COUNTSAY = { pts: ["point", "points", 2], pra: ["", "PRA", 2], pr: ["", "PR", 2], pa: ["", "PA", 2], reb: ["rebound", "rebounds", 1], ast: ["assist", "assists", 1] };
export function countSteps(bet, l, xs, seen, now) {
  const say = COUNTSAY[xs.stat], man = String(l.pid || l.label || ""), k = l.g + ":" + man + ":" + xs.stat;
  if (!say || xs.have == null || !xs.need) return [];
  const was = (seen[k] || {}).n, have = xs.have;
  now[k] = Math.max(have, was || 0);
  if (was == null || have <= was || have >= xs.need || (bet.legs || []).some(x => /^lost$/i.test(String(x.status || "")))) return [];
  const left = xs.need - have, near = left <= say[2], five = Math.floor(have / 5) * 5;
  if (near ? xs.need - was <= say[2] : five <= was) return [];
  const nm = String(l.label || "").split(/\s+\d+\+/)[0] || man;
  return [{ tag: "man:" + l.g + ":" + man, key: "step@" + l.g + "@" + man + "@" + xs.stat + (near ? "near/" + xs.need : "five" + five), type: "step",
            title: near ? nm + " is one " + (say[2] === 2 ? "bucket" : say[0]) + " away" : nm + " " + have + " " + say[1] + ", " + left + " to go",
            body: have + " of " + xs.need + (xs.clk ? " \u00b7 " + xs.clk : "") + ".", url: "/#slip=" + bet.id }];
}
/* a man on a ticket still alive has made a three and is short of his number
   (Dec 27, 2026): said once for each make, whichever tickets he is on.
   steps: [{l, xs}] of one bet. A football receptions leg says one thing
   only, that he is one catch away; yards have no steps */
export function threeSteps(bet, steps) {
  if ((bet.legs || []).some(l => /^lost$/i.test(String(l.status || "")))) return [];
  return steps.filter(x => x.xs.have > 0 && (x.xs.club ? x.xs.five || x.xs.need - x.xs.have === 1 : x.xs.stat === "tpm" || x.xs.stat === "fg" || x.xs.stat === "td" ? x.xs.have < x.xs.need : x.xs.stat === "rec" && x.xs.need - x.xs.have === 1)).map(({ l, xs }) => {
    if (xs.club) {
      /* one look past two of them says the last, once, with the count as it is */
      const left = xs.need - xs.have, u = CLUBSAY[xs.stat];
      return { tag: "man:" + l.g + ":" + xs.ab + xs.stat, key: "step@" + l.g + "@" + xs.ab + "@" + xs.stat + (left === 1 ? xs.have : "five" + xs.five) + "/" + xs.need, type: "step",
               title: left === 1 ? xs.club + " is one " + u[0] + " away" : xs.club + " " + xs.have + " " + u[1] + ", " + left + " to go",
               body: xs.have + " of " + xs.need + (xs.at ? " \u00b7 " + xs.at : "") + ".", url: "/#slip=" + bet.id };
    }
    if (xs.stat === "rec") {
      const nm = String(l.label || l.market || "").split(/\s+\d+\+/)[0];
      return { tag: "man:" + l.g + ":" + String(l.pid || nm), key: "step@" + l.g + "@" + String(l.pid || nm) + "@rec" + xs.have + "/" + xs.need, type: "step",
               title: nm + " is one catch away", body: xs.have + " of " + xs.need + (xs.at || "") + ".", url: "/#slip=" + bet.id };
    }
    if (xs.stat === "fg" || xs.stat === "td")
      return { tag: "man:" + l.g + ":" + xs.stat, key: "step@" + l.g + "@" + xs.stat + "@" + xs.have + "/" + xs.need, type: "step",
               title: (xs.stat === "td" ? (xs.by ? xs.by + " touchdown" : "Touchdown") : xs.by ? xs.by + " field goal" : "Field goal") + ", " + (xs.need - xs.have) + " to go", body: xs.have + " of " + xs.need + (xs.at || "") + ".", url: "/#slip=" + bet.id };
    const left = xs.need - xs.have, who = threesOf(l).who, man = String(l.pid || who);
    return { tag: "man:" + l.g + ":" + man, key: "step@" + l.g + "@" + man + "@" + xs.have + "/" + xs.need, type: "step",
             title: who + (left === 1 ? " is one three away" : " is " + left + " threes away"),
             body: (shotOf(l) || xs.have + " made") + (xs.at || "") + ".", url: "/#slip=" + bet.id };
  });
}

/* a leg's standing: won, lost or open */
export function legState(v, g, other, row) {
  if (!v || !g) return "open";
  if (v.fight) {
    if (g.state !== "post") return "open";
    const sideId = row ? String(v.side === 0 ? row[6] : row[7]) : null;
    const mine = v.side === -1 ? !!g.winner : g.winner === sideId;
    const how = /sub/i.test(g.how) ? "sub" : /dec/i.test(g.how) ? "dec" : /ko|knock/i.test(g.how) ? "ko" : "";
    if (v.kind === "fml") return mine ? "won" : "lost";
    const k = v.key || "";
    if (k === "ko" || k === "koonly") return mine && how === "ko" ? "won" : "lost";
    if (k === "sub" || k === "subonly") return mine && how === "sub" ? "won" : "lost";
    if (k === "dec" || k === "deconly" || k === "cards") return mine && how === "dec" ? "won" : "lost";
    if (k === "anyko") return how === "ko" ? "won" : "lost";
    if (k === "anysub") return how === "sub" ? "won" : "lost";
    if (k === "dist" || k === "anydec") return how === "dec" ? "won" : "lost";
    if (k === "nodist") return how && how !== "dec" ? "won" : "lost";
    /* the round markets, off the round it ended in (Oct 3, 2026: Smith and
       Wint won in round 1 and the alert counted them as open) */
    const rd = +g.period || 0, fin = how === "ko" || how === "sub";
    let m;
    if (k === "kosub" || k === "finish") return mine && fin ? "won" : "lost";
    if (k === "kodec") return mine && (how === "ko" || how === "dec") ? "won" : "lost";
    if (k === "subdec") return mine && (how === "sub" || how === "dec") ? "won" : "lost";
    if (k === "rd12" || k === "rd34") { const a = k === "rd12" ? 1 : 3; return mine && fin && rd >= a && rd <= a + 1 ? "won" : "lost"; }
    if ((m = /^rd(\d+)$/.exec(k))) return mine && fin && rd === +m[1] ? "won" : "lost";
    if ((m = /^kord(\d+)$/.exec(k))) return mine && how === "ko" && rd === +m[1] ? "won" : "lost";
    if ((m = /^subrd(\d+)$/.exec(k))) return mine && how === "sub" && rd === +m[1] ? "won" : "lost";
    if ((m = /^anykord(\d+)$/.exec(k))) return how === "ko" && rd === +m[1] ? "won" : "lost";
    if ((m = /^anysubrd(\d+)$/.exec(k))) return how === "sub" && rd === +m[1] ? "won" : "lost";
    if ((m = /^rg?(\d+)-?(\d+)$/.exec(k.replace("rd12", "r1-2").replace("rd34", "r3-4")))) return mine && fin && rd >= +m[1] && rd <= +m[2] ? "won" : "lost";
    if (k === "rd1only") return fin && rd === 1 ? "won" : "lost";
    if (k === "first60") { const t = String(g.clock || "").split(":"); return fin && rd === 1 && t.length === 2 && (+t[0] * 60 + +t[1]) <= 60 ? "won" : "lost"; }
    return "open";      // the rest wait on DraftKings' own word
  }
  const over = g.state === "post";
  const q = g.qb[String(v.qb)] || { ptd: 0, rtd: 0, pyd: 0 };
  if (v.kind === "ml") return over ? (g.sc[v.side] > g.sc[1 - v.side] ? "won" : "lost") : "open";
  if (v.kind === "ptd") return q.ptd >= v.n ? "won" : over ? "lost" : "open";
  if (v.kind === "atd") return q.rtd >= v.n ? "won" : over ? "lost" : "open";
  if (v.kind === "h2h") {
    const o = g.qb[String(other)] || { pyd: 0 };
    return over ? (q.pyd > o.pyd ? "won" : "lost") : "open";
  }
  return "open";
}

/* a placed anytime touchdown on a man the board prices as no passer */
const isAtd = l => /anytime (touchdown|td)|touchdown scorer/i.test(String(l.market || "")) && !!l.pid;
/* every man's touchdowns in one game, by his ESPN id, kept from look to look */
export function manTds(g) {
  const out = {};
  for (const [nm, m] of Object.entries((g || {}).box || {}))
    if (m.id) { const n = looseSum(m, [["rushing", "TD"], ["receiving", "TD"]]) + otherTd(m, nm, g.plays); if (n) out[m.id] = n; }
  return out;
}
/* what the last leg still needs, in place of its name and line: "Chase 57
   yards to go" (Jose, Dec 31, 2026) */
export function countLeft(l, g) {
  const x = g && g.box && !/under/i.test(String(l.pick || "")) ? looseHave(l, g) : null;
  if (!x || !x.who || !(x.need > 1) || x.have >= x.need) return "";
  const n = x.need - x.have, unit = /yards|yds/i.test(String(l.market || "")) ? "yard" : x.rec ? "catch" : "";
  return last(x.who) + " " + n + (unit ? " " + unit + (n === 1 ? "" : unit === "catch" ? "es" : "s") : "") + " to go";
}
/* what changed since the last look, as messages, each with the key that
   keeps it from being said twice */
export function news(slips, idx, games, prev, rows) {
  const out = [];
  const lab = (lg, v) => ((lg.label || lg.pick || "").split(" · ")[0] || (v && v.qbName ? last(v.qbName) : "")).replace(/\s*\u2016\s*/g, " \u00b7 ");
  for (const bet of slips) {
    const legs = (bet.legs || []).map(lg => {
      const v = idx[lg.sel], g = v && games[v.gid], r = v && rows[v.gid];
      const other = v && r && !v.fight ? (v.side ? r[7] : r[9]) : null;
      const dk = String(lg.status || "").toLowerCase();
      const gl = !v && lg.g ? games[String(lg.g)] : null;
      const st = dk === "won" || dk === "lost" ? dk : v ? legState(v, g, other, r) : gl ? looseState(lg, gl) : "open";
      return { lg, v, g: g || gl, st };
    });
    if (legs.some(x => x.st === "lost")) continue;
    const open = legs.filter(x => x.st === "open");
    const odds = String(bet.odds || "").replace(/^([+\u2212-]?)(\d{4,})$/, (_, a, b) => a + (+b / 1000).toFixed(1) + "k");
    const pays = "$" + (+bet.topay || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    if (!open.length && legs.length) {
      /* a win is said once, when it lands: the record of what was sent keeps
         fourteen days, and a slip won two weeks ago was told "You won" again
         the day its key aged out (Oct 17, 2026: the Oct 3 UFC parlay). Decided
         more than two days ago -- by settledAt, else its last event's start,
         else when it was placed -- it has nothing left to say */
      const ends = (bet.legs || []).map(l => rows[String(l.g || "")] ? Date.parse(rows[String(l.g)][2]) : Date.parse(l.start || "")).filter(t => t > 0);
      const decided = +bet.settledAt || Math.max(Date.parse(bet.placed || "") || 0, ...ends);
      if (decided && Date.now() - decided > 2 * 86400000) continue;
      /* its own alert, never folded into the slip's running one, so the win
         is never just a quiet replacement of "one leg left" (Oct 3, 2026) */
      out.push({ tag: "won:" + bet.id, key: "won@" + bet.id, type: "slip", /* one row: you won, how much, keep stacking (Jose, Oct 17, 2026) */
                 title: "You won" + (+bet.topay ? " $" + (+bet.topay).toFixed(2) : "") + " \u00b7 Keep stacking.", body: "", url: "/#slip=" + bet.id });
      continue;
    }
    /* a leg that lands, with the count: "Carr 2+ PTD ✓ · 1 of 6 hit, 5 left"
       (Jose, Oct 3, 2026). The last two are said by "One leg left" and "You won". */
    if (open.length > 1) {
      const hit = legs.filter(x => x.st === "won");
      for (const x of hit) {
        /* his touchdown is told as the touchdown it is, below: never twice */
        if (!x.v && isAtd(x.lg)) continue;
        /* a threes leg says his shooting, what is left and what it pays (Dec 27, 2026) */
        const t3 = x.v ? null : threesOf(x.lg);
        if (t3) {
          out.push({ tag: "man:" + x.lg.g + ":" + String(x.lg.pid || t3.who), key: "hit@" + bet.id + "@" + x.lg.sel, type: "leghit",
                     same: "hit:" + x.lg.g + ":" + String(x.lg.pid || t3.who) + ":" + t3.n, left: open.length, part: open.length + " to go" + (+bet.topay ? " for " + pays : ""),
                     title: t3.who + " cashed \u2713" + (shotOf(x.lg) ? " " + shotOf(x.lg) : ""), body: open.length + " legs to go" + (+bet.topay ? " for " + pays : ""), url: "/#slip=" + bet.id });
          continue;
        }
        out.push({ tag: "slip:" + bet.id, key: "hit@" + bet.id + "@" + x.lg.sel, type: "leghit",
                   same: "hit:" + String(x.lg.g || (x.v && x.v.gid) || "") + ":" + lab(x.lg, x.v), left: open.length, part: open.length + " to go" + (+bet.topay ? " for " + pays : ""),
                   title: lab(x.lg, x.v) + " \u2713", body: open.length + " legs to go" + (+bet.topay ? " for " + pays : ""), url: "/#slip=" + bet.id });
      }
    }
    if (open.length === 1 && legs.length > 1) {
      const x = open[0], g = x.g;
      out.push({ tag: "slip:" + bet.id, key: "one@" + bet.id + "@" + x.lg.sel, type: "slip", title: +bet.topay ? "One leg from " + pays : "One leg left",
                 body: (countLeft(x.lg, g) || lab(x.lg, x.v)) + (g && g.clock ? " \u00b7 " + g.clock : "") + " \u00b7 " + odds + " slip", url: "/#slip=" + bet.id });
    }
  }
  // per game, per passer and per club on his legs
  const seen = {};
  /* a leg that has already hit or missed says nothing more, and a slip with a
     leg lost says nothing at all (Jose, Oct 3, 2026: "these shouldn't be
     notifying after my legs go thru") */
  const stOf = (l) => {
    const w = idx[l.sel], gg = w && games[w.gid], rr = w && rows[w.gid];
    const d = String(l.status || "").toLowerCase();
    if (d === "won" || d === "lost") return d;
    return w && gg && rr ? legState(w, gg, w.fight ? null : (w.side ? rr[7] : rr[9]), rr) : "open";
  };
  for (const bet of slips) for (const lg of bet.legs || []) {
    const v = idx[lg.sel];
    if (!v) {
      /* a man who is not the card's passer has scored: said once for the
         touchdown, whichever tickets he is on, and only the ones his leg was
         waiting for. Not said off the first look at a game (prev holds no
         counts yet): that is not news. The "leghit" switch passes it too,
         since it is the only word that leg gets (Dec 27, 2026) */
      const g = games[String(lg.g || "")], r = rows[String(lg.g || "")], was = (prev[String(lg.g || "")] || {}).td;
      if (!g || !r || !was || !isAtd(lg) || !g.box || /^(won|lost)$/i.test(String(bet.status || ""))) continue;
      if ((bet.legs || []).some(l => stOf(l) === "lost" || (!idx[l.sel] && looseState(l, games[String(l.g || "")]) === "lost"))) continue;
      const x = looseHave(lg, g), n0 = was[String(lg.pid)] || 0;
      if (!x || x.have <= n0 || n0 >= (x.need || 1)) continue;
      const k = "atd@" + lg.g + "@" + lg.pid + "@" + x.have;
      if (seen[k]) continue;
      seen[k] = 1;
      const nm = String(lg.label || x.who).split(/\s+(?:\d+\+|ATD\b)/)[0];
      out.push({ tag: "man:" + lg.g + ":" + lg.pid, key: k, type: "td", also: "leghit", title: nm + " touchdown" + (x.have > 1 ? " (" + x.have + ")" : ""),
                 body: (x.have >= (x.need || 1) ? "Your " + nm + (x.need > 1 ? " " + x.need + "+" : "") + " TD leg hit. " : "Needs " + (x.need - x.have) + " more. ") + r[4] + " " + g.sc[0] + "\u2013" + g.sc[1] + " " + r[5] + ".", url: "/#slip=" + bet.id });
      continue;
    }
    const g = games[v.gid], p = prev[v.gid] || {}, r = rows[v.gid];
    if (!g || !r) continue;
    /* a dead slip goes quiet: no finals, nothing (Jose, Nov 14, 2026:
       "Those bets that are done should shut off" -- SC 6-34 ARK pushed
       after the +8024 had already lost) */
    if ((bet.legs || []).some(l => stOf(l) === "lost")) continue;
    const done = stOf(lg) !== "open";
    if (v.fight) {
      if (g.state === "in" && !seen["fon@" + v.gid]) {
        seen["fon@" + v.gid] = 1;
        out.push({ tag: "slip:" + bet.id, key: "fon@" + v.gid, type: "fight", title: r[4] + " vs " + r[5], body: "Your fight is on" + (g.period ? " · R" + g.period : "") + ".", url: "/#bout=" + v.gid });
      }
      if (g.state === "post" && !seen["ffin@" + v.gid]) {
        seen["ffin@" + v.gid] = 1;
        const won = g.winner === String(r[6]) ? r[4] : g.winner === String(r[7]) ? r[5] : "";
        const said = (bet.legs || []).map(l => ({ l, w: idx[l.sel] })).filter(x => x.w && x.w.gid === v.gid)
          .map(x => lab(x.l, x.w) + " " + (legState(x.w, g, null, r) === "won" ? "hit" : legState(x.w, g, null, r) === "lost" ? "missed" : "")).join(" · ");
        out.push({ tag: "slip:" + bet.id, key: "ffin@" + v.gid, type: "fight", title: "Final: " + (won ? won + " wins" : r[4] + " vs " + r[5]) + (g.how ? " by " + g.how : ""),
                   body: (g.period ? "R" + g.period + " " + g.clock + ". " : "") + said + ".", url: "/#bout=" + v.gid });
      }
      continue;
    }
    const away = r[4], home = r[5];
    if (v.kind === "ptd" || v.kind === "atd") {
      const q = g.qb[String(v.qb)] || { ptd: 0, rtd: 0 }, q0 = (p.qb || {})[String(v.qb)] || { ptd: 0, rtd: 0 };
      /* the touchdown that lands the rung is still told; any after it is not */
      if (v.kind === "ptd" && q.ptd > (q0.ptd || 0) && (!done || (q0.ptd || 0) < (v.n || 1))) {
        const k = "td@" + v.gid + "@" + v.qb + "@" + q.ptd;
        if (!seen[k]) {
          seen[k] = 1;
          const mine = (bet.legs || []).map(l => idx[l.sel]).filter(w => w && w.kind === "ptd" && w.qb === v.qb).map(w => w.n);
          const hit = mine.filter(n => n <= q.ptd), next = mine.filter(n => n > q.ptd).sort((a, b) => a - b)[0];
          out.push({ tag: "slip:" + bet.id, key: k, type: "td", title: last(v.qbName) + " TD pass (" + q.ptd + ")",
                     body: [hit.length ? hit.sort().pop() + "+ PTD hit." : "", next ? "Next: " + next + "+ needs " + (next - q.ptd) + " more." : "",
                            away + " " + g.sc[0] + "–" + g.sc[1] + " " + home + "."].filter(Boolean).join(" "),
                     url: "/#game=" + v.gid });
        }
      }
      if (v.kind === "atd" && q.rtd > (q0.rtd || 0) && (!done || (q0.rtd || 0) < (v.n || 1))) {
        const k = "rtd@" + v.gid + "@" + v.qb + "@" + q.rtd;
        if (!seen[k]) { seen[k] = 1; out.push({ tag: "slip:" + bet.id, key: k, type: "td", title: last(v.qbName) + " rushing TD", body: q.rtd + "+ rushing TD hit. " + away + " " + g.sc[0] + "–" + g.sc[1] + " " + home + ".", url: "/#game=" + v.gid }); }
      }
    }
    // red zone, for his club on the ball
    if (!done && g.state === "in" && g.rz && g.teamId && g.teamId[g.poss] === v.team && v.kind !== "h2h") {
      /* keyed on the moment, not the score: the touchdown and its extra point
         move the score while the red-zone flag is still up, and the same
         "1st & 5 · 10:01" went out twice, 13-3 then 14-3 (Jose, Oct 25, 2026) */
      const k = "rz@" + v.gid + "@" + v.team + "@" + (g.drive || g.sc.join("-"));
      if (!seen["rz@" + v.gid + v.team] && !p["rz" + v.team]) {
        seen["rz@" + v.gid + v.team] = 1;
        out.push({ tag: "slip:" + bet.id, key: k, type: "redzone", title: v.team + " in the red zone", body: (g.down ? g.down + ". " : "") + (v.qbName ? last(v.qbName) + " " + (v.kind === "ptd" ? v.n + "+ PTD" : v.kind === "atd" ? "1+ rushing TD" : "") : v.team + " ML") + " · " + g.clock + ".", url: "/#game=" + v.gid });
      }
    }
    if (!done) for (const m of scoreNews(v, g, p, bet)) if (!seen[m.key]) { seen[m.key] = 1; out.push(m); }
    // win chance, once each way, on a moneyline
    if (!done && v.kind === "ml" && g.state === "in" && g.wpHome != null) {
      const mine = v.side ? g.wpHome : 1 - g.wpHome, pct = Math.round(mine * 100);
      for (const [edge, word, test] of [["low", "down to", mine <= 0.25], ["high", "up to", mine >= 0.8]]) {
        const k = "wp" + edge + "@" + v.gid + "@" + v.team;
        if (test && !seen[k]) { seen[k] = 1; out.push({ tag: "slip:" + bet.id, key: k, type: "wp", title: v.team + " win chance " + word + " " + pct + "%", body: away + " " + g.sc[0] + "–" + g.sc[1] + " " + home + " · " + g.clock + ".", url: "/#game=" + v.gid }); }
      }
    }
    // the final, once a game
    if (g.state === "post") {
      const k = "fin@" + v.gid;
      if (!seen[k]) {
        seen[k] = 1;
        const said = (bet.legs || []).map(l => ({ l, w: idx[l.sel] })).filter(x => x.w && x.w.gid === v.gid)
          .map(x => lab(x.l, x.w) + " " + (legState(x.w, g, x.w.side ? r[7] : r[9], r) === "won" ? "hit" : "missed")).join(" · ");
        out.push({ tag: "slip:" + bet.id, key: k, type: "final", title: "Final: " + away + " " + g.sc[0] + "–" + g.sc[1] + " " + home, body: said + ".", url: "/#game=" + v.gid });
      }
    }
  }
  return out;
}

/* a score in a game he has a moneyline on, either side's, from his club's side
   of it (Dec 27, 2026: the Jets and the Ravens both scored on his tickets and
   the phone said nothing). The extra point and the two after a touchdown are
   not said again: last is each side's last jump */
export function scored(g, p) {
  const was = p.sc || [0, 0], last = p.last || [0, 0], out = [];
  const now = [0, 1].map(i => g.sc[i] === was[i] ? last[i] : g.sc[i] - was[i]);
  for (const i of [0, 1]) {
    const d = g.sc[i] - was[i];
    if (d < 2 || (d === 2 && last[i] === 6)) continue;
    out.push({ side: i, from: was[i], what: d === 3 ? "field goal" : d === 2 ? "safety" : d >= 6 && d <= 8 ? "touchdown" : "score" });
  }
  return { out, last: now };
}
export function scoreNews(v, g, p, bet) {
  if (v.kind !== "ml" || g.state !== "in") return [];
  const me = v.side, him = 1 - me, a = g.sc[me], b = g.sc[him], nm = i => (g.names || [])[i] || "";
  const at = /^([\d:.]+)\s*-\s*(\w+)/.exec(g.clock || ""), left = c => { const k = /^([\d:.]+)\s*-\s*(\w+)/.exec(c || ""); return k ? " with " + k[1] + " left in " + (/^\d/.test(k[2]) ? "the " : "") + k[2] : ""; };
  const when = at ? " with " + at[1] + " left in " + (/^\d/.test(at[2]) ? "the " : "") + at[2] : "";
  /* the ball changing hands, either way (Dec 27, 2026: Hall fumbled at the
     Patriots' 3 and the phone said nothing) */
  /* its own clock, and never one more than three minutes old */
  const t = g.turn, turn = !t || (t.ms && Date.now() - t.ms > 3 * MIN) ? [] : [{ tag: "game:" + v.gid, key: "to@" + v.gid + "@" + t.id, type: "turnover",
    title: t.side === me ? nm(me) + " turn it over" : nm(me) + " take it away",
    body: t.how + (t.at ? ", ball at the " + t.at : "") + ". " + (a === b ? "Tied at " + a : (a > b ? "Up " : "Down ") + Math.max(a, b) + "\u2013" + Math.min(a, b)) + (left(t.clock) || when) + ".", url: "/#game=" + v.gid }];
  return turn.concat(scored(g, p).out.map(x => ({ tag: "game:" + v.gid, key: "sc@" + v.gid + "@" + x.side + "@" + x.from, type: "score",
    title: nm(x.side) + " " + x.what,
    body: nm(me) + (a === b ? " tied at " + a : (a > b ? " up " : " down ") + Math.max(a, b) + "\u2013" + Math.min(a, b)) + when + ".", url: "/#game=" + v.gid })));
}

/* the games that keep the clock looking every minute: those on a leg of a
   slip still open (a won or lost slip has nothing left to say -- Oct 12,
   2026), and never a boxing bout, which has no live feed here and only ever
   read as "not yet seen", holding the clock at a minute for sixteen hours */
export function liveGames(slips, idx, rows, now) {
  const out = new Set();
  for (const bet of slips) {
    const bs = String(bet.status || "").toLowerCase();
    if (bs === "won" || bs === "lost") continue;
    for (const l of bet.legs || []) {
      const ls = String(l.status || "").toLowerCase();
      if (ls === "won" || ls === "lost") continue;
      const v = idx[l.sel] || (l.g && rows[String(l.g)] && ls === "open" ? { gid: String(l.g) } : null);
      const r = v && rows[v.gid];
      if (!r || r[3] === "boxing") continue;
      const st = Date.parse(r[2]);
      if (now >= st - 5 * MIN && now < st + 16 * 60 * MIN) out.add(v.gid);
    }
  }
  return out;
}

/* slips still being played, for the icon's badge */
export function liveLegs(slips, idx, games, rows) {
  let n = 0;
  for (const bet of slips) {
    const st = (bet.legs || []).map(lg => {
      const v = idx[lg.sel], r = v && rows[v.gid];
      const dk = String(lg.status || "").toLowerCase();
      if (dk === "won" || dk === "lost") return dk;
      /* a leg the board holds no price for (HT/FT, a kicker, tackles) has no
         state here: once its game is five hours past kickoff it is not still
         being played (Oct 9, 2026: the TB@DAL slip held the badge at 3) */
      if (!v && lg.g && games[lg.g]) { const ls = looseState(lg, games[lg.g]); if (ls !== "open") return ls; }
      const r0 = !v && lg.g && rows[lg.g];
      if (r0 && Date.now() > Date.parse(r0[2]) + 5 * 60 * MIN) return "done";
      return legState(v, v && games[v.gid], v && r && !v.fight ? (v.side ? r[7] : r[9]) : null, r);
    });
    if (st.includes("lost")) continue;
    /* one a slip, not one a leg: two 4-leg slips read 2, not 8 (Jose, Oct 12, 2026) */
    if (st.includes("open")) n += 1;
  }
  return n;
}

export { SITE, MIN };

/* a slip's end as far as can be told now: won, lost or open */
export function slipState(bet, idx, games, rows) {
  const st = (bet.legs || []).map(lg => {
    const v = idx[lg.sel], r = v && rows[v.gid];
    const dk = String(lg.status || "").toLowerCase();
    return dk === "won" || dk === "lost" ? dk : legState(v, v && games[v.gid], v && r && !v.fight ? (v.side ? r[7] : r[9]) : null, r);
  });
  if (st.includes("lost")) return "lost";
  return st.length && st.every(x => x === "won") ? "won" : "open";
}

/* what could sink a leg before its game, in words: his passer's mark, and a
   teammate out who matters to this kind of leg -- the page's own rules */
export function risks(v, a, wire) {
  const out = [];
  if (v.qb && wire[String(v.qb)] && wire[String(v.qb)].status && v.kind !== "ml")
    out.push(last(v.qbName) + " is " + String(wire[String(v.qb)].status).toLowerCase() + ".");
  const passing = v.kind === "ptd" || v.kind === "h2h";
  for (const x of a.out || []) {
    if (x.team !== v.team || x.pos === "QB" || x.sh == null) continue;
    const big = passing ? (x.tsh >= 0.15 || (x.tds >= 2 && x.rtd * 4 >= x.tds)) : v.kind === "ml" ? x.sh >= 0.15 : false;
    if (big) out.push(x.name + " (" + x.pos + ") is " + String(x.status).toLowerCase().replace("injured reserve", "on injured reserve") + ".");
  }
  return out;
}

/* one leg that lands on two tickets is one alert, each ticket a line of it,
   the one with the fewest left first (Dec 27, 2026: "Two notifications to say
   the same thing"). Joined after each ticket's own key is checked, so a leg
   already said for one ticket is not said again for it */
export function oneEach(msgs) {
  const out = [], by = {};
  for (const m of msgs) {
    if (!m.same) { out.push(m); continue; }
    if (by[m.same]) { by[m.same].all.push(m); continue; }
    by[m.same] = { ...m, all: [m] };
    out.push(by[m.same]);
  }
  for (const m of out) if (m.all && m.all.length > 1) {
    m.all.sort((a, b) => a.left - b.left);
    m.url = m.all[0].url;
    m.body = m.all.map((x, i) => i ? x.part : x.body).join("\n");
  }
  return out;
}
