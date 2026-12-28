/* The chance an open leg still lands, the same number My Bets shows, for the
   alerts at the end of a quarter (Dec 27, 2026: "End of quarter like we still
   needs two and percentage"). Written from src/36-app-7.js by build/legpct.py:
   change it there and run that, never here, so the phone's alert and the sheet
   always say one number. LP.d is site/livepct.json */
export const LP = { d: null, at: 0 };
var LPK = { tpm: ["P", 1, 0], ast: ["P", 0.75, 0.3], reb: ["P", 0.7, 0.3], pts: ["N", 0.65, 0.5],
            pr: ["N", 0.75, 0.3], pa: ["N", 0.75, 0.3], pra: ["N", 0.75, 0.3] };
export function leftOf(T) {
  if (T.state === "pre") return 1;
  if (T.state === "post") return 0;
  if (/half/i.test(T.detail || "")) return 0.5;
  var per = T.per || 1, secs = secsOf(T.clock);
  return per <= 4 ? ((4 - per) * 720 + Math.min(720, secs)) / 2880 : Math.min(300, secs) / 2880;
}
export function phi(z) {
  var x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.3275911 * x);
  var erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
  return 0.5 * (1 + (z < 0 ? -erf : erf));
}
export function statP(par, K, f, need, mm) {
  var c = f >= 1 ? 1 : Math.min(1, K[1] + K[2] * f);
  if (K[0] === "P") {
    var lam = par * f * c * (mm || 1), term = Math.exp(-lam), sum = 0;
    for (var i = 0; i < need; i++) { sum += term; term *= lam / (i + 1); }
    return 1 - sum;
  }
  return 1 - phi((need - 0.5 - par[0] * f * c) / (par[1] * Math.sqrt(f)));
}
export function leadMult(T, v) {
  var R = ((LP.d || {})._lead || {})[v.k], m = ((LP.d || {})[v.g] || {})[String(v.p.id)] || {};
  if (!R || T.state !== "in") return 1;
  var per = T.per || 1;
  var x = (/half/i.test(T.detail || "") ? 1440 : per > 4 ? 2880 : (per - 1) * 720 + (720 - Math.min(720, secsOf(T.clock)))) / 360;
  if (x <= 3) return 1;
  var lead = Math.abs((+T.sc[0] || 0) - (+T.sc[1] || 0));
  var at = function (b) {
    var w = b < 4 ? null : R[String(Math.min(7, b))];
    if (!w) return 0;
    return w[0] + (!m.st || lead <= 5 ? 0 : lead <= 15 ? w[1] * (lead - 5) / 10 : w[1] + (w[2] - w[1]) * (Math.min(lead, 25) - 15) / 10);
  };
  var lo = Math.floor(x), fr = x - lo;
  return Math.exp(at(lo) * (1 - fr) + at(lo + 1) * fr);
}
export function propPct(T, v, have) {
  var par = (((LP.d || {})[v.g] || {})[String(v.p.id)] || {})[v.k], K = LPK[v.k], need = v.n - have;
  if (par == null || !K || need <= 0) return null;
  var f = leftOf(T);
  if (f <= 0) return null;
  return Math.max(1, Math.min(99, Math.round(statP(par, K, f, need, leadMult(T, v)) * 100)));
}
export function ddPct(T, vals) {
  var m = ((LP.d || {})[T.gid] || {})[T.pid] || {}, f = leftOf(T);
  if (f <= 0 || m.pts == null || m.reb == null || m.ast == null) return null;
  if (f >= 1 && m.dd != null) return Math.max(1, Math.min(99, Math.round(m.dd * 100)));
  var q = ["pts", "reb", "ast"].map(function (k, i) { return vals[i] >= 10 ? 1 : statP(m[k], LPK[k], f, 10 - vals[i]); });
  var a = q[0], b = q[1], c = q[2], p = a * b * (1 - c) + a * c * (1 - b) + b * c * (1 - a) + a * b * c;
  if (f < 1) { p = Math.min(0.995, Math.max(0.005, p)); p = 1 / (1 + Math.exp(-(Math.log(p / (1 - p)) + 0.5))); }
  return Math.max(1, Math.min(99, Math.round(p * 100)));
}
export function tdPct(od, n, have, per, clk, pre, fin) {
  var p = priceP(od, 1.06), need = n - have;
  if (p == null || need <= 0 || fin) return null;
  var lo = 0, hi = 12;
  for (var i = 0; i < 40; i++) { var m = (lo + hi) / 2; if (atLeast(m, n) < p) lo = m; else hi = m; }
  var f = pre || !per ? 1 : per > 4 ? secsOf(clk) / 3600 : ((4 - per) * 900 + Math.min(900, secsOf(clk))) / 3600;
  return Math.max(1, Math.min(99, Math.round(100 * atLeast(lo * f, need))));
}
export function atLeast(l, k) {
  var t = Math.exp(-l), sum = 0;
  for (var i = 0; i < k; i++) { sum += t; t *= l / (i + 1); }
  return 1 - sum;
}
export function priceP(od, cut) {
  var n = parseInt(String(od || "").replace(/\u2212/g, "-").replace(/[^0-9\-]/g, ""), 10);
  if (!n || Math.abs(n) < 100) return null;
  return (n < 0 ? -n / (100 - n) : 100 / (100 + n)) / cut;
}
export function secsOf(clock) {
  var cs = String(clock || "").split(":");
  return cs.length > 1 ? (+cs[0] || 0) * 60 + (parseFloat(cs[1]) || 0) : parseFloat(cs[0]) || 0;
}
