/* A bet slip, read off the text of its screenshots (Dec 26, 2026: "we want
   it free and easy"). The pictures are read on the phone (lib/ocr, tesseract)
   and never leave it; this turns the lines into the reading the tie run has
   always taken (site/functions/slip.js, build/slip_track.py):

     SlipRead.parse([text of screen 1, text of screen 2, ...])
       -> { book, bets: [{ bet_id, type, legs_said, odds, wager, topay,
            placed, placed_text, result, legs: [{ who, team, market, line,
            odds, game, league, group, when, status }], notes: [...] }] }

   Fanatics: a placed bet's folded card (its price, wager, payout and bet
   id; the legs are only pictures there) and its opened card (the legs), and
   the betslip before it is placed (no bet id, no wager). DraftKings: My Bets
   and the receipt. Several screens of one slip are put together: a leg is
   its man, its market and its line, so a leg on two screens is one leg and
   one man can hold two legs.

   Nothing is worked out or guessed. A value the screens do not show stays
   empty; a line that looks like part of the bet and cannot be read is said
   in notes, and so is a slip whose leg count or price does not agree with
   the legs that were read. */
(function (root) {
  "use strict";
  var PRICE = /(?:^|\s)([+\-]\d{3,6})\s*$/;
  var LINE = /(?:^|\s)(\d{1,3}\+|(?:Over|Under|O|U)\s?\d{1,3}(?:\.\d)?)\s*$/i;
  var LEAGUES = "NCAA Football|NBA|NFL|NCAAF|NCAAB|CFB|CBB|NHL|MLB|WNBA|UFC|MMA|Boxing";
  var GAME = new RegExp("^\\W*(" + LEAGUES + ")\\b\\s*\\S{0,2}\\s+(.+?)\\s+(?:v|vs\\.?|at|@)\\s+(.+?),?\\s+((?:Today|Tomorrow|Tonight|Mon|Tue|Wed|Thu|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\\d{1,2}\\/\\d{1,2})\\b.*)$", "i");
  var MARKET = /money\s*line|moneyline|three|pointer|points|rebounds|assists|double|touchdown|\btds?\b|passing|rushing|receiving|yards|to win|method|round|fight|spread|total|scorer|blocks|steals|\bmade\b|\balt\b|record|winner|decision|\bko\b|tko|submission|distance|goals?|shots|hits|strikeouts|runs|sacks|tackles|interceptions|completions|receptions|pts|reb|ast|3pm/i;
  var NOISE = /^(view play-by-play|home live my bets|cash out|wager payout|my\s?bets track|q open|straights|enter a wager|remove all|to win \$|expires in|buy boost|.*boost \+)/i;

  function norm(s) {
    return String(s || "").replace(/[\u2212\u2013\u2014]/g, "-").replace(/[\u2018\u2019]/g, "'").replace(/\s+/g, " ").trim();
  }
  function fold(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim(); }
  /* the marks a picture leaves in the text ahead of a name: a face, a logo,
     the trash can ("ww", "ir", "Wl") */
  function junk(tok, last) {
    if (!/^[A-Za-z0-9.'\-]+$/.test(tok)) return true;           /* any other mark */
    if (/^\d+$/.test(tok)) return !last;                        /* a bare number, but "76ers" stays */
    if (/^[wifmlr]{1,2}$/i.test(tok) || /^[a-z]$/.test(tok)) return true;
    if (/^[a-z]/.test(tok) && tok.length <= 3 && /^[wifmlr]+$/.test(tok)) return true;
    return false;
  }
  function name(s) {
    var t = norm(s).split(" ");
    while (t.length > 1 && junk(t[0], false)) t.shift();
    if (t.length === 1 && (junk(t[0], true) || !/^[A-Za-z][A-Za-z0-9.'\-]+$/.test(t[0]))) return "";
    var n = t.join(" ").replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9.+]+$/g, "");
    return n.charAt(0).toUpperCase() + n.slice(1);
  }
  function market(s) {
    var t = norm(s).split(" ");
    while (t.length > 1 && (!/^[A-Za-z0-9+'\-\/.]+$/.test(t[0]) || (t[0].length <= 2 && !/^(to|1st|2nd|3rd|4th|\d+\+?)$/i.test(t[0])))) t.shift();
    var m = t.join(" ").replace(/^[^A-Za-z0-9]+|[^A-Za-z0-9+)]+$/g, "");
    if (known(m)) return known(m);
    /* the front of a market the books write longer is a market cut short, not a market */
    var low = m.toLowerCase();
    if (COUNTED.concat(PLAIN).some(function (v) { return v.length > m.length && v.toLowerCase().indexOf(low) === 0; })) return "";
    /* and so is one that starts as a market the books write and ends as none ("Three Pc") */
    var w0 = low.split(" ")[0];
    if (COUNTED.concat(PLAIN).some(function (v) { return v.toLowerCase().split(" ")[0] === w0; })) return "";
    /* loose letters are a line the reader broke, not a market ("Tice r vinci s made") */
    if (/(^| )[b-zB-Z]( |$)/.test(m)) return "";
    return MARKET.test(m) && /^[A-Za-z0-9 +'\-\/.()&]+$/.test(m) ? m : "";
  }
  /* the markets the books write, as they write them: with a count ("2+") and without */
  var COUNTED = ["Three Pointers Made", "Points", "Rebounds", "Assists", "Steals", "Blocks", "Points + Rebounds", "Points + Assists",
    "Rebounds + Assists", "Points + Rebounds + Assists", "Passing Touchdowns", "ALT Passing Touchdowns", "Passing Yards", "ALT Passing Yards",
    "Rushing Yards", "ALT Rushing Yards", "Receiving Yards", "ALT Receiving Yards", "Receptions", "ALT Receptions", "Rushing Touchdowns",
    "Pass TDs", "Rush TDs", "Passing Completions", "Rushing Attempts", "Touchdowns"];
  var PLAIN = ["Money Line", "Moneyline", "To Record a Double Double", "To Record a Triple Double", "Anytime Touchdown Scorer", "First Touchdown Scorer"];
  /* a market with a picture's marks ahead of it ("167 Money Line") */
  function known(s) {
    var t = " " + fold(s), best = "";
    COUNTED.concat(PLAIN).forEach(function (v) {
      var f = " " + fold(v);
      if (t.length >= f.length && t.slice(-f.length) === f && v.length > best.length) best = v;
    });
    return best;
  }
  /* a market the share button covers ("Th...ade", "Three Po"): the one
     market of its kind the readable letters fit, or none */
  function covered(s, line) {
    var parts = norm(s).split(" ").map(function (x) { return x.replace(/[^A-Za-z+]/g, ""); }).filter(Boolean);
    if (!parts.length || !/^[A-Z]/.test(parts[0])) return "";
    var list = line ? COUNTED : PLAIN;
    var fit = function (ps) {
      var re = new RegExp("^" + ps.map(function (x) { return x.toLowerCase().replace(/\+/g, "\\+"); }).join(".*") + ".*$");
      var fits = list.filter(function (v) { return re.test(v.toLowerCase()); });
      /* "ALT Passing Touchdowns" and "Passing Touchdowns" are one market twice */
      return fits.filter(function (v) { return !fits.some(function (o) { return o !== v && ("alt " + o.toLowerCase()) === v.toLowerCase(); }); });
    };
    /* the letters at the button's two edges are half letters and its rim's
       marks: the front may lose its last letter and the back its first few.
       Every reading that fits anything must fit the same one market. */
    var n = parts.length, first = parts[0], last = parts[n - 1], got = [], seen = {};
    var fronts = n > 1 ? [first, first.slice(0, -1)] : [first];
    var backs = n > 1 ? [last, last.slice(1), last.slice(2), last.slice(3), last.slice(0, -1), last.slice(0, -2)] : [last, last.slice(0, -1)];
    /* the two ends as read settle it when they fit one market alone */
    if (n > 1 && last.length >= 2) { var asread = fit([first].concat(parts.slice(1, n - 1), [last])); if (asread.length === 1) return asread[0]; }
    fronts.forEach(function (f) {
      backs.forEach(function (k) {
        var ps = n > 1 ? [f].concat(parts.slice(1, n - 1), [k]) : [k];
        ps = ps.filter(Boolean);
        if (!ps.length || ps.join("").length < 2 || (n > 1 && (!f || !k || (k.length < 2 && last.indexOf(k) !== 0)))) return;
        fit(ps).forEach(function (v) { if (!seen[v]) { seen[v] = 1; got.push(v); } });
      });
    });
    /* nothing fits with the back as read: the back is the button's rim, and the front alone must do */
    if (!got.length && n > 1 && first.length >= 3) got = fit([first]);
    return got.length === 1 ? got[0] : "";
  }
  /* a leg on the game, no man's: "Over 2.5 +105" over "Total Field Goals 2.5".
     The market is the whole row, so a half's or one club's total is not it. The
     line is on both rows and they must agree; a point the reader dropped from
     one of them ("Over 25") is the other's */
  var GAMELEG = [["Total Field Goals", /^(?:\W|\b[A-Za-z]{1,2}\b)*(?:Alt(?:ernat(?:iv)?e)? )?Total Field Goals(?: Made)?(?:\s+(\d{1,2}(?:\.\d)?))?\W*$/i]];
  function gameLeg(rest, nx) {
    for (var i = 0; i < GAMELEG.length; i++) {
      var m = GAMELEG[i][1].exec(nx || ""), k = m && /(?:^|\s)(Over|Under|O|U)\s?(\d{1,3}(?:\.\d)?)(?![\d.%])/i.exec(rest);
      if (!k) continue;
      var a = k[2], b = m[1] || a, bare = function (x) { return x.replace(".", ""); };
      if (a !== b) { if (bare(a) !== bare(b)) return null; if (a.indexOf(".") < 0) a = b; }
      var line = (/^o/i.test(k[1]) ? "Over " : "Under ") + a;
      return { t: "leg", who: line, market: GAMELEG[i][0], line: line };
    }
    return null;
  }
  function money(s) { var v = parseFloat(String(s).replace(/[$,]/g, "")); return isFinite(v) && v > 0 ? v : null; }

  /* ---- one screen, as the things it shows, in order ---- */
  function items(text, dk) {
    var out = [], rows = String(text || "").split(/\n+/).map(norm).filter(Boolean), i, m;
    /* the book's own page around the card: its tabs above and its floating
       bar below. A row under the bar can be whole (Dec 25: the fifth leg
       was read there), so only the bar's own line goes */
    rows = rows.filter(function (x) { return !/\bLive\s+My ?Bets\s+Rewards\b/i.test(x); });
    for (i = 0; i < rows.length; i++) if (/\bOpen\b.*\bSettled\b.*\bWon\b/i.test(rows[i])) { rows = rows.slice(i + 1); break; }
    /* a leg the book has voided says so where its price was, after it, or on
       a line of its own: the word is taken off the row, the row is read as
       any leg's, and the leg it gives is marked (Dec 27, 2026) */
    var vd = null;
    var voided = function () {
      if (!vd) return;
      for (var k = vd.at; k < out.length; k++) if (out[k].t === "leg" || out[k].t === "cut") { out[k].void = true; if (vd.bare) out[k].odds = ""; }
      vd = null;
    };
    for (i = 0; i < rows.length; i++) {
      voided();
      var r = rows[i], vm = /^(.*?)\s*\b(?:VOID(?:ED)?|PUSH(?:ED)?|REFUNDED)\b\W*$/i.exec(r);
      if (vm && !/[A-Za-z0-9]/.test(vm[1])) { for (var b0 = out.length - 1; b0 >= 0; b0--) if (out[b0].t === "leg") { out[b0].void = true; break; } continue; }
      if (vm) { vd = { at: out.length, bare: !PRICE.test(vm[1]) }; r = rows[i] = vd.bare ? vm[1] + " +100" : vm[1]; }
      if (/^\W*cash ?out\b/i.test(r)) continue;
      if (/fanatics\s+sportsbook/i.test(r)) { out.push({ t: "card" }); continue; }
      if (/\bbetslip\b/i.test(r) && /remove all/i.test(r) || /^enter a wager/i.test(r) || /^\W*\(?\d*\)?\W*betslip\b/i.test(r)) { out.push({ t: "slip" }); continue; }
      if ((m = /Bet\s*ID:?\s*(?:DK)?\s*(\d{10,})/i.exec(r) || /\b(?:ID:?\s*)?DK(\d{12,})/.exec(r))) {
        var p = /Placed:?\s*(.+)$/i.exec(r) || /((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2},? \d{4}.*|\d{1,2}\/\d{1,2}\/\d{2,4}.*)$/.exec(r.slice(m.index + m[0].length));
        out.push({ t: "id", id: m[1], dk: /DK\s*\d{10,}/.test(r), placed: p ? p[1].trim() : "" });
        continue;
      }
      /* DraftKings writes the money beside its label: "Wager: $10.00  To Pay: $55.00" */
      if (dk && /\$\d/.test(r) && /wager|stake|to pay|paid|payout/i.test(r)) {
        var w1 = /(?:Wager|Stake):?\s*\$([\d,]+\.\d{2})/i.exec(r), w2 = /(?:To Pay|Paid|Total Payout|Payout):?\s*\$([\d,]+\.\d{2})/i.exec(r);
        if (w1 || w2) { out.push({ t: "amt", wager: w1 ? money(w1[1]) : null, topay: w2 ? money(w2[1]) : null, part: true }); continue; }
      }
      if (dk && /^(\W*(SGPx?|Parlay|Same Game Parlay\+?))+\W*$/i.test(r)) continue;
      if ((m = /^\W*(?:(?:SGPx?|Parlay|Same Game Parlay\+?)\W+)*(\d{1,2})\s*[lI|]?\s*(?:Legs?|Picks?)\b(.*)$/i.exec(r)) ||
          (m = /^\W*([A-Za-z|!\d]{0,3})\s?(?:Legs?)\b(.*[+\-]\d{3,6}\s*)$/.exec(r))) {
        /* a count the reader could not make out ("TLeg +4464" for 11 Leg) is no count: 0 */
        var pr = PRICE.exec(m[2]);
        out.push({ t: "head", n: /^\d+$/.test(m[1]) ? +m[1] : 0, odds: pr ? pr[1] : "", raw: r });
        continue;
      }
      if ((m = GAME.exec(r))) {
        out.push({ t: "game", league: m[1].toUpperCase().replace("NCAA FOOTBALL", "NCAAF"), game: name(m[2]) + " vs " + name(m[3]), when: m[4].replace(/[\s|]+$/, "") });
        continue;
      }
      /* the score box under a placed leg: its two clubs are the leg's game */
      if (/Q[1lI]\s+Q2\s+\S{1,3}\s+\S{1,3}\s+T\s*$/i.test(r)) {
        var two = [];
        while (two.length < 2 && i + 1 < rows.length && (m = /^(.*?)((?:\s+\d{1,3}){3,7})\s*$/.exec(rows[i + 1]))) { two.push(name(m[1])); i++; }
        out.push({ t: "box", over: /^\W*Final\b/i.test(r), game: two.length === 2 && two[0] && two[1] ? two[0] + " vs " + two[1] : "" });
        continue;
      }
      /* the money under the head, by where it sits whatever its label says:
         the first amount is the wager, the payout the last one that is more
         than it (a struck one before it is the unboosted payout, a small
         reward chip at the right end is neither) */
      var ams = /^\W*\$[\d,]+\.\d{2}\b/.test(r) ? r.match(/\$[\d,]+\.\d{2}/g) : null;
      var lastT = out.length ? out[out.length - 1].t : "", last2 = out.length > 1 ? out[out.length - 2].t : "";
      if (ams && ams.length >= 2 && i > 0 && (/wager|fancash|fan cash|bonus|stake|payout/i.test(rows[i - 1]) || lastT === "head" || (lastT === "bad" && last2 === "head"))) {
        var wg = money(ams[0]), pays = ams.slice(1).map(money).filter(function (v) { return v && v > wg; });
        if (lastT === "bad") out.pop();
        out.push({ t: "amt", wager: wg, topay: pays.length ? pays[pays.length - 1] : null });
        continue;
      }
      /* the folded card's legs, each a picture over its market: "Money Money
         Pass TDs" over "Line Line 2+" */
      if (/^(\W*(Money|Pass\s?TDs|Rush\s?TDs|Rec\s?TDs|3PM|PTS|REB|AST|Any\s?TD|Spread|Total)\b)+/i.test(r) && !PRICE.test(r) && r.indexOf(" - ") < 0) {
        var lab = r.match(/Money|Pass\s?TDs|Rush\s?TDs|Rec\s?TDs|3PM|PTS|REB|AST|Any\s?TD|Spread|Total/gi) || [];
        out.push({ t: "labels", labels: lab.map(function (x) { return /money/i.test(x) ? "Money Line" : x.replace(/^(Pass|Rush|Rec|Any)\s?(TDs?)$/i, "$1 $2"); }) });
        continue;
      }
      if (NOISE.test(r)) continue;
      var pm = PRICE.exec(r);
      /* DraftKings prices the parlay, not each leg: a pick ("2+", "Josh Allen
         2+", "BUF Bills") over its market ("Josh Allen Passing Touchdowns",
         "Moneyline") */
      if (dk && !pm && i + 1 < rows.length && !/\$/.test(r) && !PRICE.test(rows[i + 1])) {
        var dg = gameLeg(r, rows[i + 1]);
        if (dg) { dg.odds = ""; out.push(dg); i++; continue; }
        var n2 = rows[i + 1], l2 = LINE.exec(r), w2n = name(l2 ? r.slice(0, l2.index) : r), mk = MARKET.exec(n2);
        if (mk && (l2 || w2n) && !/ (?:@|vs\.?|v|at) /i.test(r)) {
          var before = name(n2.slice(0, mk.index)), mtxt = market(n2.slice(mk.index));
          if (w2n && w2n.length >= 3 && market(n2)) { out.push({ t: "leg", who: w2n, market: before && fold(before) === fold(w2n) ? mtxt : market(n2), line: l2 ? l2[1] : "", odds: "" }); i++; continue; }
          if (l2 && before && before.length >= 3 && mtxt) { out.push({ t: "leg", who: before, market: mtxt, line: l2[1], odds: "" }); i++; continue; }
          if (l2) { out.push({ t: "bad", raw: r + " / " + n2 }); i++; continue; }
        }
      }
      if (dk && !pm && (m = /^(.{3,40}?)\s+(?:@|vs\.?|at)\s+(.{3,40}?)(?:\s+((?:Today|Tomorrow|Mon|Tue|Wed|Thu|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2}[\/:]\d{2})\b.*))?$/i.exec(r)) && name(m[1]) && name(m[2])) {
        out.push({ t: "game", league: "", game: name(m[1]) + " vs " + name(m[2]), when: m[3] || "", after: true });
        continue;
      }
      if (pm) {
        /* a stray mark between the line and its price ("2+ v -400") */
        var gl = gameLeg(r.slice(0, pm.index), rows[i + 1]);
        if (gl) { gl.odds = pm[1]; out.push(gl); i++; continue; }
        var rest = r.slice(0, pm.index).trim(), stray = /^(.*\S)\s+[A-Za-z|\d]$/.exec(rest);
        if (stray && LINE.test(stray[1])) rest = stray[1];
        /* the edge of the painted-out button between a count and its price ("2+ | h -120") */
        var edge = /^(\W{0,3}\d{1,3}\+)\s+[^A-Za-z0-9]*(?:[A-Za-z|0-9]{1,2}[^A-Za-z0-9]*){0,2}$/.exec(rest);
        if (edge && !LINE.test(rest)) rest = edge[1];
        var lm = LINE.exec(rest), line = lm ? lm[1].replace(/\s+/g, " ") : "";
        /* the bolt Fanatics draws beside a boosted price is read as a lone mark
           after the name ("Utah Utes 4 +109"); no club or man ends in one */
        if (!lm) rest = rest.replace(/(\S{3,})(?:\s+(?:\d|[a-z]|[^A-Za-z0-9\s]{1,2}\d?))+$/, "$1");
        var who = name(lm ? rest.slice(0, lm.index) : rest);
        if (!lm && !who) { out.push({ t: "bad", raw: r }); continue; }
        var nx = rows[i + 1] || "";
        if (!who || who.length < 3) {
          /* "2+ -375" over "Duncan Robinson - Three Pointers Made" */
          var cm = / [-\u2013\u2014]+ ?/.exec(nx), cut = cm ? cm.index : -1, aft = cm ? nx.slice(cut + cm[0].length) : "", mk2 = cut > 0 ? known(aft) || covered(aft, line) || market(aft) : "";
          if (cut > 0 && name(nx.slice(0, cut)) && mk2) {
            out.push({ t: "leg", who: name(nx.slice(0, cut)), market: mk2, line: line, odds: pm[1] }); i++;
          } else if (cut > 0 && name(nx.slice(0, cut)) && !PRICE.test(nx) && !GAME.test(nx)) {
            out.push({ t: "leg", who: name(nx.slice(0, cut)), market: "", line: line, odds: pm[1], raw: nx }); i++;
          } else out.push({ t: "cut", line: line, odds: pm[1], raw: r });
          continue;
        }
        /* "Chicago Bears -130" over "Money Line"; "Josh Allen 2+ -150" over its market */
        var mk3 = PRICE.test(nx) || GAME.test(nx) ? "" : market(nx) || (/^[A-Za-z .+]+$/.test(nx) ? covered(nx, line) : "");
        if (mk3) { out.push({ t: "leg", who: who, market: mk3, line: line, odds: pm[1] }); i++; }
        else out.push({ t: "leg", who: who, market: "", line: line, odds: pm[1], raw: r });
        continue;
      }
      /* a leg's name with its price off the top of the screen */
      var c2 = r.lastIndexOf(" - ");
      if (c2 > 0 && name(r.slice(0, c2)) && market(r.slice(c2 + 3))) { out.push({ t: "orphan", who: name(r.slice(0, c2)), market: market(r.slice(c2 + 3)), raw: r }); continue; }
    }
    voided();
    return out;
  }

  function key(l) { return fold(l.who) + "|" + fold(l.market) + "|" + fold(l.line); }
  function dec(o) { var n = parseInt(o, 10); return !n ? 0 : n > 0 ? 1 + n / 100 : 1 + 100 / -n; }

  /* ---- one screen, as the cards on it ---- */
  function cards(its) {
    var out = [], cur = null, grp = null, since = [];
    var fresh = function () { cur = { heads: [], legs: [], cuts: 0, loose: [], orphans: [], bad: [], labels: null, slip: false }; out.push(cur); grp = null; since = []; };
    fresh();
    its.forEach(function (x, i) {
      var prev = its[i - 1] || {};
      if (x.t === "card") { if (cur.legs.length || cur.heads.length || cur.id) fresh(); return; }
      if (x.t === "slip") { cur.slip = true; return; }
      if (x.t === "head") {
        /* the head over the wager is the bet's own: its leg count and its price */
        var j = i + 1;
        while (its[j] && its[j].t === "labels") j++;
        if (its[j] && its[j].t === "amt") { cur.own = { n: x.n, odds: x.odds }; grp = null; since = []; return; }
        grp = { n: x.n, odds: x.odds, game: "", league: "", when: "", k: "h" + cur.heads.length };
        cur.heads.push(grp); since = [];
        return;
      }
      if (x.t === "game" && x.after) {
        /* DraftKings names the game under the legs that came off it */
        since.forEach(function (l) { if (!l.game) { l.game = x.game; l.when = x.when; } });
        since = [];
        return;
      }
      if (x.t === "game") {
        if (prev.t === "head" && grp) { grp.game = x.game; grp.league = x.league; grp.when = x.when; grp.k = "g:" + fold(x.game); }
        else if (prev.t === "leg") {
          /* a leg on its own names its game under it, and ends the group above */
          var one = cur.legs[cur.legs.length - 1];
          one.game = x.game; one.league = x.league; one.when = x.when; one.grp = null; grp = null; since = [];
        }
        return;
      }
      if (x.t === "leg") {
        var l = { who: x.who, market: x.market, line: x.line, odds: x.odds, game: grp ? grp.game : "", league: grp ? grp.league : "", when: grp ? grp.when : "", grp: grp, raw: x.raw || "", top: !grp && !cur.heads.length, void: !!x.void };
        cur.legs.push(l); since.push(l);
        return;
      }
      if (x.t === "box") {
        since.forEach(function (l) { if (!l.game) l.game = x.game; if (x.over) l.over = true; });
        if (grp && !grp.game) { grp.game = x.game; }
        grp = null; since = [];
        return;
      }
      if (x.t === "cut") { cur.cuts += 1; if (!grp) cur.loose.push(x); return; }
      if (x.t === "orphan") { cur.orphans.push(x); return; }
      if (x.t === "bad") { cur.bad.push(x.raw); return; }
      if (x.t === "labels") { if (!cur.labels) cur.labels = x.labels; return; }
      /* a bet of one leg has no "N Leg" head: its leg, then its money under it,
         and the leg's price is the bet's (a parlay's money sits above its legs) */
      if (x.t === "amt" && x.wager && !cur.own && !cur.heads.length && !cur.cuts && cur.legs.length === 1 && cur.legs[0].odds) cur.own = { n: 1, odds: cur.legs[0].odds };
      if (x.t === "amt") { if (x.wager || !x.part) cur.wager = x.wager; if (x.topay || !x.part) cur.topay = x.topay; return; }
      if (x.t === "id") { cur.id = x.id; cur.dk = x.dk; cur.placed = x.placed; fresh(); }
    });
    return out.filter(function (c) { return c.legs.length || c.heads.length || c.id || c.orphans.length || c.own; });
  }

  function parse(texts) {
    var all = [], book = "", slip = false;
    (texts || []).forEach(function (t) {
      if (/fanatics|fancash|squads\b.*round robin|cashed out/i.test(t)) book = book || "Fanatics";
      if (/draftkings|Bet\s*ID:?\s*DK\d|\bDK\d{12,}/i.test(t)) book = book || "DraftKings";
      var cs = cards(items(t, book === "DraftKings"));
      if (cs.some(function (c) { return c.slip; })) { slip = true; cs.forEach(function (c) { c.slip = true; }); }
      all = all.concat(cs);
    });
    /* the cards with legs are the slip; a folded card (a price, a wager, a
       bet id, pictures for legs) only says what its own bet cost */
    var open = all.filter(function (c) { return c.legs.length || c.orphans.length; });
    var shut = all.filter(function (c) { return !c.legs.length && !c.orphans.length && (c.own || c.heads.length); });
    shut.forEach(function (c) { if (!c.own) c.own = { n: c.heads[0].n, odds: c.heads[0].odds }; });
    var ids = {}, order = [];
    open.forEach(function (c) { if (c.id && !ids[c.id]) { ids[c.id] = 1; order.push(c.id); } });
    /* one upload is one slip: screens with no bet id on them are the rest of
       the one that has it; two bet ids are two bets, and a screen with none
       cannot be given to either */
    var bets = [];
    var groupOf = function (c) { return c.id || (order.length === 1 ? order[0] : ""); };
    var by = {};
    open.forEach(function (c) { var g = groupOf(c); (by[g] = by[g] || []).push(c); });
    Object.keys(by).forEach(function (g) { bets.push(build(by[g], g, shut, slip)); });
    book = book || (slip || all.length ? "Fanatics" : "");
    bets = bets.filter(function (b) { return b.legs.length; });
    bets.forEach(function (b) { b.book = b.book || book; });
    return { book: book, bets: bets };
  }

  function build(cs, id, shut, slip) {
    var legs = [], seen = {}, groups = {}, gorder = [], notes = [], heads = [], head = null;
    var wager = null, topay = null, placed = "", labels = null, dk = false;
    cs.forEach(function (c) {
      if (c.wager) wager = c.wager;
      if (c.topay) topay = c.topay;
      if (c.placed) placed = c.placed;
      if (c.dk) dk = true;
      if (c.own && !head) head = c.own;
      c.heads.forEach(function (h) { heads.push(h); });
      c.bad.forEach(function (r) { notes.push("Could not read: " + r); });
      c.legs.forEach(function (l) {
        var k = key(l), was = seen[k];
        if (l.grp) {
          var gk = l.grp.k.charAt(0) === "g" ? l.grp.k : l.grp.k + ":" + l.grp.n + ":" + l.grp.odds;
          if (!groups[gk]) { groups[gk] = { n: l.grp.n, odds: l.grp.odds, game: l.grp.game, legs: 0 }; gorder.push(gk); }
          if (!groups[gk].odds && l.grp.odds) groups[gk].odds = l.grp.odds;
          l.gk = gk;
        }
        if (was) {
          /* the same leg on a second screen: what one screen cut off, the other has */
          if (!was.gk && l.gk) { was.gk = l.gk; was.game = l.game; was.league = l.league; was.when = l.when; }
          if (!was.game && l.game) { was.game = l.game; was.league = l.league; was.when = l.when; }
          if (l.over) was.over = true;
          if (l.void) was.void = true;
          if (!was.odds && l.odds) was.odds = l.odds;
          return;
        }
        seen[k] = l; legs.push(l);
      });
    });
    /* a leg whose market one screen cut off is the same leg read whole on another */
    legs = legs.filter(function (l) {
      if (l.market) return true;
      if (legs.some(function (o) { return o !== l && o.market && fold(o.who) === fold(l.who) && o.line === l.line; })) return false;
      /* a row the book's floating bar cut down to its count and price ("AN
         2+ -220", the name hidden) is the leg read whole on another screen:
         the same count and price in the same game's group */
      return !(l.line && l.gk && legs.some(function (o) { return o !== l && o.market && o.gk === l.gk && o.line === l.line && o.odds === l.odds; }));
    });
    cs.forEach(function (c) {
      c.orphans.forEach(function (o) {
        if (!legs.some(function (l) { return fold(l.who) === fold(o.who) && fold(l.market) === fold(o.market); })) notes.push("Could not read: " + o.raw);
      });
    });
    legs.forEach(function (l) { if (l.gk) groups[l.gk].legs += 1; });
    /* a group whose legs are all off the screens still counts them, when its
       game was read; a head with no game and no legs says nothing */
    heads.forEach(function (h) {
      if (h.k.charAt(0) !== "g" || groups[h.k]) return;
      groups[h.k] = { n: h.n, odds: h.odds, game: h.game, legs: 0 }; gorder.push(h.k);
    });
    /* a leg on its own with its name off the screen, and on no other screen */
    cs.forEach(function (c) {
      c.loose.forEach(function (x) {
        if (!legs.some(function (l) { return !l.gk && l.line === x.line && l.odds === x.odds; })) notes.push("Could not read: " + x.raw);
      });
    });
    /* the folded card of the same bet: by its bet id, else the one card whose
       leg count and markets are this slip's */
    var mlN = legs.filter(function (l) { return /money\s*line/i.test(l.market); }).length;
    var mine = id ? shut.filter(function (c) { return c.id === id; }) : [];
    var fits = mine.length ? mine : shut.filter(function (c) {
      if (id && c.id) return false;
      if (c.own.n !== legs.length) return false;
      if (c.labels && c.labels.length === c.own.n) {
        var kn = legs.filter(function (l) { return l.market; });
        return c.labels.filter(function (x) { return x === "Money Line"; }).length >= mlN &&
          kn.length - mlN <= c.labels.filter(function (x) { return x !== "Money Line"; }).length;
      }
      return true;
    });
    var card = fits.length === 1 ? fits[0] : null;
    if (card) {
      if (!head) head = card.own;
      if (card.wager) { wager = card.wager; topay = card.topay; }
      if (card.id) id = card.id;
      if (card.placed) placed = card.placed;
      if (card.dk) dk = true;
      labels = card.labels && card.labels.length === legs.length ? card.labels : null;
    }
    /* one same-game parlay and nothing else: its head is the bet's */
    if (!head && heads.length === 1 && gorder.length === 1 && groups[gorder[0]].legs === legs.length && !slip) head = { n: heads[0].n, odds: heads[0].odds };
    /* a market the opened card cut off, read off the folded card's own label for that leg */
    legs.forEach(function (l, i) {
      if (l.market) return;
      if (labels && labels[i] && (labels[i] === "Money Line") === !l.line) l.market = labels[i];
      else notes.push("Could not read: " + (l.raw || l.who));
    });
    legs = legs.filter(function (l) { return l.market; });
    var gnum = {};
    gorder.forEach(function (gk, i) { gnum[gk] = String(i + 1); });
    var lone = legs.some(function (l) { return !gnum[l.gk]; });
    var type = legs.length < 2 ? "Single" : !gorder.length ? "Parlay" : gorder.length === 1 && !lone ? "SGP" : "SGP+";
    return {
      bet_id: id || "", book: dk ? "DraftKings" : "", type: type, legs_said: head ? head.n : 0, odds: head ? head.odds : "", was: "", boost: "",
      wager: slip ? null : wager, topay: slip ? null : topay, placed: "", placed_text: placed, result: "open", unplaced: !!slip && !id,
      /* what the slip itself says it holds, for the count to be checked against once the legs are matched */
      head: head ? { n: head.n, odds: head.odds } : null,
      groups: gorder.map(function (gk) { return { id: gnum[gk], n: groups[gk].n, odds: groups[gk].odds, game: groups[gk].game || "" }; }),
      legs: legs.map(function (l) {
        return { who: l.who, team: "", market: l.market, line: l.line, odds: l.odds, game: l.game || "", league: l.league || "", group: gnum[l.gk] || "", when: l.when || "", status: l.void ? "void" : "open", over: !!l.over };
      }),
      notes: notes
    };
  }

  var api = { parse: parse, items: items };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.SlipRead = api;
})(typeof self !== "undefined" ? self : this);
