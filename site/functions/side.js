/* The sideways screen's door. It hands two things to a worker of ours that has
   no address of its own, and answers with whatever that worker says:

     POST /side  {e}               a device proving itself -> a short session
     GET  /side?n=  x-side: <session>  one file

   Anything else is refused with nothing in it. */
export async function onRequest({ request, env }) {
  const no = () => new Response(null, { status: 403, headers: { "cache-control": "no-store" } });
  if (!env.SIDE) return no();
  try {
    if (request.method === "POST") {
      if (+(request.headers.get("content-length") || 0) > 3000) return no();
      return await env.SIDE.fetch("https://side/in", { method: "POST", body: await request.text() });
    }
    const n = new URL(request.url).searchParams.get("n") || "", t = request.headers.get("x-side") || "";
    if (request.method !== "GET" || !t || !/^[0-9a-f]{20}$/.test(n)) return no();
    return await env.SIDE.fetch("https://side/f?n=" + n, { headers: { "x-side": t } });
  } catch (e) { return no(); }
}
