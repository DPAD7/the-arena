/* GET /oc?p=<path>    ->  https://www.oddschecker.com<path>, as Maryland sees it
   GET /oc?czr=<path>  ->  Caesars' own sportsbook API (Maryland), <path> under v4/

   The sweep runs on GitHub Actions, and Oddschecker and Caesars both turn
   GitHub's servers away: on Dec 18, 2026 a run read 16 Oddschecker events
   and 263 Fanatics legs where the Mac read 79 and 3245 with the same code,
   and Caesars refused every ask -- so the slip's Fanatics and Caesars
   buttons went dark on most of the night's NBA legs. build/books.py asks
   through here when it runs on GitHub, and Cloudflare is let in.

   Not an open proxy: GET only, and only Oddschecker's US pages and its
   market grids, or Caesars' read-only v4 paths for Maryland. */

const OC = "https://www.oddschecker.com";
const OC_PATHS = [/^\/us\/[a-z0-9\-\/]+$/, /^\/api\/cx\/sports-catalogue\/v1\/grid\/\d+$/];
const CZR = "https://api.americanwagering.com/regions/us/locations/md/brands/czr/sb/";
const CZR_PATH = /^v4\/[A-Za-z0-9_\-\/]+(\?[A-Za-z0-9_\-=&,.%]*)?$/;
const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
           "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36";
const GEO = encodeURIComponent(JSON.stringify({ locationForIp: { countryCode: "US", subdivisionCode: "MD" } }));

export async function onRequestGet({ request }) {
  const q = new URL(request.url).searchParams;
  const p = q.get("p"), c = q.get("czr");
  let url, headers;
  if (p && OC_PATHS.some((re) => re.test(p)) && p.indexOf("..") < 0) {
    url = OC + p;
    const grid = p.startsWith("/api/");
    headers = {
      accept: grid ? "application/json" : "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "accept-language": "en-US,en;q=0.9",
      "user-agent": UA,
      cookie: "ocGeo=" + GEO
    };
    if (grid) Object.assign(headers, { repub: "US", "country-code": "US", "subdivision-code": "MD" });
  } else if (c && CZR_PATH.test(c) && c.indexOf("..") < 0) {
    url = CZR + c;
    headers = {
      accept: "application/json",
      "accept-language": "en-US,en;q=0.9",
      "user-agent": UA,
      origin: "https://sportsbook.caesars.com",
      referer: "https://sportsbook.caesars.com/"
    };
  } else {
    return new Response(JSON.stringify({ error: "path not allowed" }), {
      status: 403, headers: { "content-type": "application/json" }
    });
  }
  const r = await fetch(url, { headers, redirect: "follow" });
  return new Response(r.body, {
    status: r.status,
    headers: {
      "content-type": r.headers.get("content-type") || "text/plain",
      "cache-control": "no-store"
    }
  });
}
