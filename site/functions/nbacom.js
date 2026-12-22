/* GET /nbacom?u=<absolute nba.com url>  ->  that url's JSON

   NBA.com's stats (who guarded whom, shot detail, play types, bios) live on
   stats.nba.com and its game files on cdn.nba.com. The GitHub runner cannot
   read either: stats.nba.com never answers it and cdn.nba.com says 403
   (data/nba_com_probe.json, Dec 22, 2026). This asks from Cloudflare's
   network instead, the way NBA.com's own pages ask, so the nightly pull
   (build/nba_com.py) needs no Mac.

   Only these two hosts, only the paths listed, only GET: it cannot be
   pointed at anything else. Nothing of the caller's is passed on -- no
   cookie, no address, no header of theirs. */

const STATS = [
  "boxscoretraditionalv3", "boxscoreadvancedv3", "boxscorematchupsv3",
  "boxscoreplayertrackv3", "boxscorehustlev2", "boxscoredefensivev2",
  "playbyplayv3", "leagueseasonmatchups", "matchupsrollup",
  "leaguedashptstats", "leaguedashptdefend", "leaguedashplayerptshot",
  "leaguedashplayerstats", "leaguedashplayerbiostats", "playerdashptshots",
  "playerdashptshotdefend", "synergyplaytypes", "commonplayerinfo",
  "playerindex", "commonallplayers", "shotchartdetail", "scoreboardv3",
  "leaguegamelog", "leaguegamefinder"
];
const CDN = ["/static/json/liveData/", "/static/json/staticData/"];

function allowed(t) {
  if (t.protocol !== "https:") return false;
  if (t.hostname === "stats.nba.com") {
    const m = /^\/stats\/([a-z0-9]+)\/?$/.exec(t.pathname);
    return !!m && STATS.indexOf(m[1]) >= 0;
  }
  if (t.hostname === "cdn.nba.com") {
    return t.pathname.indexOf("..") < 0 && /\.json$/.test(t.pathname) &&
           CDN.some((p) => t.pathname.indexOf(p) === 0);
  }
  return false;
}

export async function onRequestGet({ request }) {
  const want = new URL(request.url).searchParams.get("u") || "";
  let target;
  try {
    target = new URL(want);
  } catch (e) {
    return json({ error: "bad url" }, 400);
  }
  if (!allowed(target)) return json({ error: "not allowed" }, 403);
  const stats = target.hostname === "stats.nba.com";
  /* a finished game's numbers do not move: an hour for stats, a minute for
     the game files (the scoreboard is among them) */
  const ttl = stats ? 3600 : 60;
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 25000);
  const t0 = Date.now();
  let r;
  try {
    r = await fetch(target.toString(), {
      headers: {
        accept: "application/json, text/plain, */*",
        "accept-language": "en-US,en;q=0.9",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
                      "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
        referer: "https://www.nba.com/",
        origin: "https://www.nba.com",
        "x-nba-stats-origin": "stats",
        "x-nba-stats-token": "true"
      },
      signal: stop.signal,
      cf: { cacheTtl: ttl, cacheEverything: true }
    });
  } catch (e) {
    clearTimeout(timer);
    /* stats.nba.com does not refuse a caller it dislikes, it never answers */
    return json({ error: "no answer", note: String(e && e.message || e).slice(0, 120),
                  secs: (Date.now() - t0) / 1000 }, 504);
  }
  let body;
  try {
    body = await r.arrayBuffer();
  } catch (e) {
    clearTimeout(timer);
    return json({ error: "no body", status: r.status, secs: (Date.now() - t0) / 1000 }, 504);
  }
  clearTimeout(timer);
  return new Response(body, {
    status: r.status,
    headers: {
      "content-type": r.headers.get("content-type") || "application/json",
      "access-control-allow-origin": "*",
      "cache-control": r.ok ? "public, max-age=" + ttl : "no-store",
      "x-nba-secs": String((Date.now() - t0) / 1000)
    }
  });
}

function json(o, status) {
  return new Response(JSON.stringify(o), {
    status: status,
    headers: { "content-type": "application/json", "access-control-allow-origin": "*",
               "cache-control": "no-store" }
  });
}
