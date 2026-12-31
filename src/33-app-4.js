  function clubRecOf(r) {
    var rec = clubRec();
    return rec[String((r && r.club) || "")] || [0, 0];
  }
  function renderForm() {
    if (midBlank()) return;
    if (formWeek === "clips") { renderMoney(); return; }
    /* a week on Stacked is its games' clips now (Jose, Sep 29, 2026: "since
       it's essentially the same, make it clips for that week"); the week
       card below stays for the day he wants it back */
    if (/^\d+$/.test(String(formWeek))) { clearBoard(); renderWeekClips(); return; }
    clearBoard();
    var rows = formRows();
    layLive(rows);
    /* rank on everything together: each passing touchdown, each rushing one,
       a head-to-head win and a club win all count one. Four passing scores
       with both losses (4) sits under two and two with both wins (6).
       Level on the total, the man who did it across more of the four columns
       is first: Allen's two and two with both wins beat Lawrence's four
       passing and no run, and it was the other way round. (Jose, Sep 17, 2026)
       Then: passing, rushing, the head to head. */
    /* One rule for the season and for every week: combined touchdowns, then
       the club's record, then its wins, then the head to heads, then the name.
       A week used to be scored differently -- a head-to-head and a club win
       counting a touchdown each, then how many of the four columns he showed
       up in -- so the same man read one way on the season and another on the
       week (Jose, Sep 22, 2026: "that's the way we rank them, season and all
       the weeks"). */
    var wins = function (r, k) { return r.agg ? r[k + "w"] : (r[k] === "W" ? 1 : 0); };
    rows.sort(function (a, b) {
      var ta = (a.ptd || 0) + (a.atd || 0), tb = (b.ptd || 0) + (b.atd || 0);
      if (tb !== ta) return tb - ta;
      var ra = clubRecOf(a), rb = clubRecOf(b);
      if ((rb[0] - rb[1]) !== (ra[0] - ra[1])) return (rb[0] - rb[1]) - (ra[0] - ra[1]);
      if (rb[0] !== ra[0]) return rb[0] - ra[0];
      if (wins(b, "h2h") !== wins(a, "h2h")) return wins(b, "h2h") - wins(a, "h2h");
      return a.name < b.name ? -1 : 1;
    });
    var BALL = '<i class="fmk fmk--ball">' + BALLSVG + "</i>", RUN = '<i class="fmk fmk--run">' + RUSHSVG + "</i>";
    var VS = '<i class="fmk fmk--vs"><svg viewBox="0 0 26 22" aria-hidden="true"><use href="#vs"/></svg></i>';
    var MLP = '<img class="fmk--ml" src="ico/moneyline.svg?v=3" alt="Moneyline" width="34" height="13">';
    var W = function (lab) {
      if (lab === "H2H") return '<b class="wl wl--w wl--vs">' + VS + '</b>';
      if (lab === "ML") return '<b class="wl wl--w wl--ml">' + MLP + '</b>';
      return '<b class="wl wl--w">' + lab + '</b>';
    };
    var box = document.createElement("div");
    box.className = "form";
    if (!rows.length) {
      box.innerHTML = '<p class="formnote">Nothing settled yet.</p>';
      BOARD.appendChild(box); return;
    }
    if (formWeek !== "season") {
      /* the week: one container a game, the two passers either side with
         their ranks, then a line each for the moneyline, the head to head
         (yards and the gap), the footballs and the runners, down the middle
         (Jose, Sep 16, 2026) */
      /* the week is ranked on what the card paid, capped at two a prop, so the
         cards read in the same order the money page does (Jose, Sep 17, 2026) */
      var toD = function (o) {
        var n = parseInt(String(o).replace(/\u2212/g, "-").replace("+", ""), 10);
        return n > 0 ? 1 + n / 100 : 1 + 100 / -n;
      };
      var payDec = function (r) {
        var dec = 1, any = false;
        var pick = function (list, hit) {
          var at = null;
          for (var k = 0; k < Math.min(hit, 2); k++) {
            var o = list && list[k];
            if (o && (at === null || toD(o) > toD(at))) at = o;
          }
          return at;
        };
        var a = pick(r.odds[0], r.ptd); if (a) { dec *= toD(a); any = true; }
        var b = pick(r.odds[1], r.atd); if (b) { dec *= toD(b); any = true; }
        if (r.h2h === "W" && r.odds[2]) { dec *= toD(r.odds[2]); any = true; }
        if (r.ml === "W" && r.odds[3]) { dec *= toD(r.odds[3]); any = true; }
        return any ? dec : 0;
      };
      /* the same rule the season uses: combined touchdowns, the club's record,
         its wins, the head to heads, the name. It used to rank on what the
         legs would have paid, so the card's number one was whoever priced
         longest rather than whoever did the most
         (Jose, Sep 22, 2026: "that's the way we rank them, season and all
         the weeks") */
      var hw = function (r) { return r.h2hw === undefined ? (r.h2h === "W" ? 1 : 0) : r.h2hw; };
      rows.sort(function (a, b) {
        var ta = (a.ptd || 0) + (a.atd || 0), tb = (b.ptd || 0) + (b.atd || 0);
        if (tb !== ta) return tb - ta;
        var ra = clubRecOf(a), rb = clubRecOf(b);
        if ((rb[0] - rb[1]) !== (ra[0] - ra[1])) return (rb[0] - rb[1]) - (ra[0] - ra[1]);
        if (rb[0] !== ra[0]) return rb[0] - ra[0];
        if (hw(b) !== hw(a)) return hw(b) - hw(a);
        return a.name < b.name ? -1 : 1;
      });
      rows.forEach(function (r, i) { r.rank = i + 1; });
      var games = {};
      rows.forEach(function (r) { (games[r.game] = games[r.game] || []).push(r); });
      var order = Object.keys(games).sort(function (a, b) {
        return Math.min.apply(null, games[a].map(function (r) { return r.rank; })) - Math.min.apply(null, games[b].map(function (r) { return r.rank; }));
      });
      var faceOf = function (r) {
        return ledgerFace(r);
      };
      /* STATSCORE's own marks, from their icon font: the house by the home
         man's club, the plane by the man who travelled (Jose, Sep 16, 2026) */
      var HOUSE = '<svg class="fhome" aria-hidden="true"><use href="#schome"/></svg>';
      var PLANE = '<svg class="fhome" aria-hidden="true"><use href="#scaway"/></svg>';
      var who = function (r, right) {
        var club = esc(r.club);   /* the house and plane sit by the score now (Jose, Sep 17, 2026) */
        var name = '<span class="fname">' + nameMark(r) + '<small>' + club + '</small></span>';
        var rank = '<span class="frank">' + r.rank + '</span>';
        return right ? '<span class="fwho fwho--r">' + name + faceOf(r) + rank + '</span>'
                     : '<span class="fwho">' + rank + faceOf(r) + name + '</span>';
      };
      /* a mark we hold a price for wears a border; only the rungs DraftKings
         prices (1+ and 2+) can have one (Jose, Sep 16, 2026) */
      /* the ring goes on the one rung that counts, not on every priced one */
      var marks = function (mark, n, prices, left, use) {
        var out = [];
        for (var k = 0; k < n; k++) {
          var pr = prices && prices[k];
          out.push(k === use && pr ? '<span class="fpz" title="' + esc(pr) + '">' + mark + '</span>' : mark);
        }
        if (!out.length) return '<i class="fmk fmk--none">none</i>';
        /* both sides count outward from the middle, so the priced rungs meet
           in the centre (Jose, Sep 16, 2026) */
        return (left ? out.reverse() : out).join("");
      };
      /* everything counted that carries a price, multiplied out */
      /* a card carries one leg a market: 1+ and 2+ are the same market, so the
         better-paying rung he cleared is the one that counts (Jose, Sep 16,
         2026). A passing leg, a rushing leg and the head to head can ride
         together. */
      var toDec = function (o) {
        var n = parseInt(String(o).replace(/\u2212/g, "-").replace("+", ""), 10);
        return n > 0 ? 1 + n / 100 : 1 + 100 / -n;
      };
      var bestAt = function (prices, hit) {
        var at = -1;
        for (var k = 0; k < Math.min(hit, 2); k++) {
          var o = prices && prices[k];
          if (o && (at < 0 || toDec(o) > toDec(prices[at]))) at = k;
        }
        return at;
      };
      var best = function (prices, hit) {
        var at = bestAt(prices, hit);
        return at < 0 ? null : prices[at];
      };
      var paid = function (r) {
        var legs = [];
        /* touchdowns as they land, the club and the head to head at the
           whistle -- see cardFor */
        var a = best(r.odds[0], r.ptd); if (a) legs.push(a);
        var b2 = best(r.odds[1], r.atd); if (b2) legs.push(b2);
        if (r.h2h === "W" && r.odds[2]) legs.push(r.odds[2]);
        if (r.ml === "W" && r.odds[3]) legs.push(r.odds[3]);   /* the club he won with */
        if (!legs.length) return "";
        var dec = 1;
        legs.forEach(function (o) { dec *= toDec(o); });
        var a = dec >= 2 ? Math.round((dec - 1) * 100) : -Math.round(100 / (dec - 1));
        /* beside what the week paid, what it could have paid: every market the
           board priced that week, at its top rung, whether he cleared it or not.
           So the number reads as a share of the week, not on its own
           (Jose, Sep 18, 2026) */
        var top = function (prices) {
          for (var i = (prices || []).length - 1; i >= 0; i--) if (prices[i]) return prices[i];
          return null;
        };
        var could = [];
        var ta = top(r.odds[0]); if (ta) could.push(ta);
        var tb = top(r.odds[1]); if (tb) could.push(tb);
        if (r.odds[2]) could.push(r.odds[2]);
        if (r.odds[3]) could.push(r.odds[3]);
        var mdec = 1;
        could.forEach(function (o) { mdec *= toDec(o); });
        var m = could.length ? (mdec >= 2 ? Math.round((mdec - 1) * 100) : -Math.round(100 / (mdec - 1))) : 0;
        var outof = (m && Math.abs(m) > Math.abs(a))
          ? '<i class="fof">/ ' + (m > 0 ? "+" : "\u2212") + Math.abs(m) + '</i>' : '';
        /* the price and its ceiling are one thing, so flipping the left side
           swaps the legs against the pair, not against the slash */
        return '<span class="fpaid"><b class="fnum">' + (a > 0 ? "+" : "\u2212") + Math.abs(a) + outof +
               '</b><em>' + legs.length + " leg" + (legs.length > 1 ? "s" : "") + '</em></span>';
      };
      var wl = function (v) { return v === "W" || v === "L" ? '<b class="wl wl--' + v.toLowerCase() + '">' + v + '</b>' : '<b class="wl wl--none">\u2013</b>'; };
      box.innerHTML = order.map(function (gid) {
        /* the better rank stands on the left (Jose, Sep 16, 2026) */
        /* the card shows the man the board priced on each side; anybody else
           who threw is named underneath (Jose, Sep 16, 2026) */
        var all = games[gid].slice().sort(function (a, b) { return a.rank - b.rank; });
        var pair = all.filter(function (r) { return r.carded; });
        var extra = all.filter(function (r) { return !r.carded; });
        if (pair.length < 2) pair = all.slice(0, 2);
        var L = pair[0], R = pair[1] || { name: "", club: "", id: "", ptd: 0, atd: 0, h2h: "", ml: "", yds: 0, rank: "", odds: [[null, null], [null, null], null, null] };
        var gap = Math.abs(L.yds - R.yds);
        /* The week's card, Sep 21, 2026: the two passers on the outside on
           their club's own colour with the club mark behind them, and
           everything counted down the middle -- the score, the yards under
           the VS mark, the passing touchdowns, the rushing ones. The travel
           mark sits in the outer corner, his rank before his name, and a man
           he has ringed takes the gold around the outside of his own half. */
        var hueOfClub = function (club) { return cardHue(String(club || "")); };
        var side = function (m, which) {
          var face = /^\d+$/.test(m.id)
            ? '<img class="qbface mface" data-ring="' + m.id + '" alt="" loading="lazy" src="face/nfl/' +
              m.id + '.png" onerror="this.onerror=null;this.src=NOFACE">'
            : '<img class="qbface mface" alt="" src="' + NOFACE + '">';
          return '<div class="mside mside--' + which +
            (RINGED[String(m.id)] ? " mside--gold" : "") +
            '" style="--hue:' + hueOfClub(m.club) + ';--mark:url(logos/nfl/' +
            String(m.club || "").toLowerCase() + '.png)">' + face +
            '<span class="mname"><em>' + (m.rank || "") + "</em>" +
            esc(famName(m.name)) + hurtMark(m.id) + coldMark(m.id) + "</span>" +
            '<i class="mtrav">' + (m.side === 1 ? HOUSE : PLANE) + "</i></div>";
        };
        var line = function (mark, a, b, big) {
          var cls = function (mine, his) { return mine > his ? " mv--on" : ""; };
          return '<div class="wrow' + (big ? " wrow--big" : "") + '">' +
            '<b class="mv' + cls(a, b) + '">' + a + "</b>" +
            '<i class="mmk">' + mark + "</i>" +
            '<b class="mv' + cls(b, a) + '">' + b + "</b></div>";
        };
        var shown = (L.score === undefined || L.score === null ||
                     R.score === undefined || R.score === null);
        return '<div class="mcard">' + side(L, "l") +
          '<div class="mmid">' +
            '<div class="wrow wrow--score"><b class="msc' +
              ((L.score || 0) > (R.score || 0) ? " msc--won" : "") + '">' +
              (shown ? "\u2013" : L.score) + "</b>" +
              '<i class="mmk"><span class="myd">' + (shown ? "" : "FINAL") + "</span></i>" +
              '<b class="msc' + ((R.score || 0) > (L.score || 0) ? " msc--won" : "") + '">' +
              (shown ? "\u2013" : R.score) + "</b></div>" +
            line(VSMARK, L.yds, R.yds, true) +
            line(BALLSVG, L.ptd, R.ptd) +
            line(RUSHSVG, L.atd, R.atd) +
          "</div>" + side(R, "r") + "</div>";
      }).join("");
      BOARD.appendChild(box); return;
    }
    /* a week: one football per passing touchdown, one runner per rushing one,
       a W tile for the head to head and one for the club -- only when won;
       nothing is written for what did not happen. The season: each mark once
       with a count, and the tiles with how many won. (Jose, Sep 16, 2026) */
    /* the season writes all four, x0 included, so the rows read as four even columns */
    var times = function (mark, n) { return '<span class="fgrp' + (n ? "" : " fgrp--zero") + '">' + mark + '<em>\u00d7' + n + '</em></span>'; };
    box.innerHTML = rows.map(function (r, i) {
      var face = ledgerFace(r);
      var marks;
      if (r.agg) {
        marks = times(BALL, r.ptd) + times(RUN, r.atd) + times(W("H2H"), r.h2hw) + times(W("ML"), r.mlw);
      } else {
        marks = "";
        for (var k = 0; k < r.ptd; k++) marks += BALL;
        for (var k2 = 0; k2 < r.atd; k2++) marks += RUN;
        if (r.h2h === "W") marks += W("H2H");
        if (r.ml === "W") marks += W("ML");
      }
      return '<div class="frow' + (r.agg ? " frow--agg" : "") + '"><span class="frank">' + (i + 1) + '</span>' +
        '<span class="fwho">' + face + '<span class="fname">' + nameMark(r) + '<small>' + esc(r.club) + '</small></span></span>' +
        '<span class="fmks">' + (marks || '<i class="fmk fmk--none">\u2013</i>') + '</span></div>';
    }).join("");
    BOARD.appendChild(box);
  }
  /* what each fighter has done: wins-losses, and the draws only where there
     are any. ESPN keeps it on the athlete, records_mma.py asks once a man
     and writes site/fighters.json (Jose, Sep 19, 2026) */
  var FIGHTREC = {};
  function fightRec(card) {
    if (!card || !card.dataset.bout) return;
    var sides = card.querySelectorAll(".ghead--fight .gteam");
    var ids = [card.dataset.lfid, card.dataset.rfid];
    for (var i = 0; i < sides.length && i < 2; i++) {
      var nm = sides[i].querySelector(".fname");
      if (!nm) continue;
      /* the record's place is the top of the card, inside, across from the
         rank: the slot seatRecord made. Written beside the name instead, it
         left that slot empty on every bout drawn before the file came in --
         the whole DWCS card (Jose, Sep 29, 2026) */
      var head = card.querySelector(".ghead--fight");
      var slot = head && head.querySelector(":scope > .frec--" + (i === 0 ? "l" : "r"));
      var old = slot || nm.querySelector(".frec");
      if (slot) nm.querySelectorAll(".frec").forEach(function (x) { x.remove(); });
      var rec = FIGHTREC[ids[i]];
      if (!rec) { if (old && !slot) old.remove(); else if (old) old.textContent = ""; continue; }
      var bits = String(rec).split("-");
      var say = bits.length > 2 && bits[2] !== "0"
              ? bits[0] + "-" + bits[1] + "-" + bits[2]
              : bits[0] + "-" + bits[1];
      if (!old) { old = document.createElement("i"); old.className = "frec"; nm.appendChild(old); }
      old.textContent = say;
    }
    fightFlags(card);
  }
  /* his flag between his rank and his record, faint, so it reads as a mark
     and not a picture (Jose, Oct 6, 2026). The flags are our own copies,
     written by records_mma.py, so the page never asks ESPN for one */
  var FIGHTFLAG = {};
  /* beside his name now, on the UFC and Contender Series cards alike
     (Jose, Oct 7, 2026: "put the flag next to their name") */
  function fightFlags(card) {
    var head = card && card.querySelector(".ghead--fight");
    if (!head) return;
    head.querySelectorAll(":scope > .fflag").forEach(function (x) { x.remove(); });
    var sides = head.querySelectorAll(".gteam");
    [card.dataset.lfid, card.dataset.rfid].forEach(function (id, i) {
      var nm = sides[i] && sides[i].querySelector(".fname");
      if (!nm) return;
      /* a boxer has no ESPN id: his flag is kept under his name, from The
         Ring (ring.py --flags; Jose, Oct 18, 2026) */
      var who = String((i ? card.dataset.rf : card.dataset.lf) || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
        .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
      var code = (id && FIGHTFLAG[id]) || (who && FIGHTFLAG["box:" + who]), el = nm.querySelector(".fflag");
      if (!code) { if (el) el.remove(); return; }
      if (!el) { el = document.createElement("img"); el.className = "fflag"; el.alt = ""; nm.insertBefore(el, nm.firstChild); }
      var src = "ico/flags/" + code + ".png";
      if (el.getAttribute("src") !== src) el.setAttribute("src", src);
    });
  }
  fetch("flags.json").then(function (r) { return r.json(); }).then(function (j) {
    FIGHTFLAG = j;
    document.querySelectorAll(".gcard[data-bout]").forEach(fightFlags);
  }).catch(function () {});
  fetch("fighters.json").then(function (r) { return r.json(); }).then(function (j) {
    FIGHTREC = j;
    document.querySelectorAll(".gcard[data-bout]").forEach(fightRec);
  }).catch(function () {});
  fetch("records.json").then(function (r) { return r.json(); }).then(function (j) {
    RECORDS = j;
    document.querySelectorAll(".gcard[data-lg=nfl], .gcard[data-lg=college-football]").forEach(dressRecords);
  }).catch(function () {});
  fetch("networks.json").then(function (r) { return r.json(); }).then(function (j) {
    NETWORKS = j;
    document.querySelectorAll(".gcard[data-espn] a.gwatch--yt").forEach(function (a) {
      var card = cardOf(a), fresh = watchMark(card.dataset.espn);
      a.outerHTML = fresh;
    });
  }).catch(function () {});
  var LIVEROWS = {};          /* game id -> { espn id: {ptd, atd, yds} } */
  var LIVEASK = {};
  var LIVEKICK = null;
  function liveWeek(rows, after) {
    var want = {};
    rows.forEach(function (r) {
      /* a game is still open until its club result is settled: a score alone
         means nothing, because the ledger stamps one the moment it is rebuilt
         mid-game, and reading that as final stopped the page asking ESPN about
         a game being played (Jose, Sep 17, 2026) */
      if (r.game && (r.score === undefined || r.score === null || r.ml === "")) want[r.game] = 1;
    });
    /* a fixture that has not kicked has nothing to read: the ledger writes a
       row for every game in the week, so without this the form page asked
       ESPN about Sunday's games all through Friday (Jose, Sep 18, 2026) */
    if (!LIVEKICK) {
      LIVEKICK = {};
      (typeof SCHED !== "undefined" ? SCHED : []).forEach(function (g) {
        LIVEKICK[String(g[1])] = Date.parse(g[2]) || 0;
      });
    }
    var ids = Object.keys(want).filter(function (g) {
      var k = LIVEKICK[String(g)];
      if (k && k > Date.now() + 20 * 60000) return false;
      return !LIVEASK[g] || Date.now() - LIVEASK[g] > 20000;
    });
    if (!ids.length) return;
    ids.forEach(function (g) { LIVEASK[g] = Date.now(); });
    Promise.all(ids.map(function (g) {
      return gameFeed(g, "nfl")
        .then(function (d) {
          var st = ((((d.header || {}).competitions || [{}])[0].status || {}).type || {});
          /* and a game that is over, not only one being played. It stopped
             reading at the whistle, which is the one moment everything the
             money page wants is finally true, so the page sat on the last
             live figures until a rebuild came round hours later
             (Jose, Sep 20, 2026: "once we get a stat on the page from the
             NFL card it can take it there... it's not that hard to connect
             them") */
          if (st.state !== "in" && st.state !== "post") return;
          var by = {};
          ((d.boxscore || {}).players || []).forEach(function (t) {
            (t.statistics || []).forEach(function (c) {
              if (c.name !== "passing" && c.name !== "rushing") return;
              (c.athletes || []).forEach(function (a) {
                var id = String(((a.athlete || {}).id) || "");
                if (!id) return;
                var line = {};
                (c.labels || []).forEach(function (L, i) { line[L] = (a.stats || [])[i]; });
                by[id] = by[id] || {};
                if (c.name === "passing") {
                  by[id].ptd = parseInt(line.TD, 10);
                  by[id].yds = parseInt(line.YDS, 10);
                } else {
                  by[id].atd = parseInt(line.TD, 10);
                }
              });
            });
          });
          /* the score on the card comes with the same read, so it moves with
             the numbers instead of sitting at whatever the last rebuild saw */
          var sc = {};
          ((((d.header || {}).competitions || [{}])[0]).competitors || []).forEach(function (x) {
            var ab = ((x.team || {}).abbreviation) || "";
            if (ab) sc[ab] = parseInt(x.score, 10);
          });
          by._sc = sc;
          /* who won, and whether it is over: the two things the head to head
             and the moneyline wait for */
          var won = {};
          ((((d.header || {}).competitions || [{}])[0]).competitors || []).forEach(function (x) {
            var ab = ((x.team || {}).abbreviation) || "";
            if (ab) won[ab] = !!x.winner;
          });
          by._won = won;
          by._fin = st.state === "post";
          LIVEROWS[g] = by;
        }).catch(function () {});
    })).then(after);
  }
  /* The same read, wherever it comes from: the week's poll or a card that has
     just settled. A card's refresh already holds the whole summary the moment
     the game goes final, so the ledger settles off that read rather than
     waiting for the next minute to come round (Jose, Sep 20, 2026: "as soon
     as it settles on the card it can settle in the ledger immediately"). */
  function takeBox(gid, d) {
    var st = ((((d.header || {}).competitions || [{}])[0].status || {}).type || {});
    if (st.state !== "in" && st.state !== "post") return false;
    var by = {};
    ((d.boxscore || {}).players || []).forEach(function (t) {
      (t.statistics || []).forEach(function (c) {
        if (c.name !== "passing" && c.name !== "rushing") return;
        (c.athletes || []).forEach(function (a) {
          var id = String(((a.athlete || {}).id) || "");
          if (!id) return;
          var line = {};
          (c.labels || []).forEach(function (L, i) { line[L] = (a.stats || [])[i]; });
          by[id] = by[id] || {};
          if (c.name === "passing") {
            by[id].ptd = parseInt(line.TD, 10);
            by[id].yds = parseInt(line.YDS, 10);
          } else {
            by[id].atd = parseInt(line.TD, 10);
          }
        });
      });
    });
    var sc = {}, won = {};
    ((((d.header || {}).competitions || [{}])[0]).competitors || []).forEach(function (x) {
      var ab = ((x.team || {}).abbreviation) || "";
      if (!ab) return;
      sc[ab] = parseInt(x.score, 10);
      won[ab] = !!x.winner;
    });
    by._sc = sc; by._won = won; by._fin = st.state === "post";
    LIVEROWS[String(gid)] = by;
    return true;
  }
  /* and the money page is redrawn there and then if he is looking at it */
  function ledgerNow(gid, d) {
    if (!takeBox(gid, d)) return;
    if (sport !== "form" || !LEDGER) return;
    var at = window.scrollY;
    if (formWeek === "season") renderMoney(); else renderForm();
    window.scrollTo(0, at);
  }
  window.ledgerNow = ledgerNow;
  function layLive(rows) {
    rows.forEach(function (r) {
      var by = LIVEROWS[r.game];
      if (by && by._sc && r.club && !isNaN(by._sc[r.club])) r.score = by._sc[r.club];
      var mine = by && by[String(r.id)];
      if (!mine) return;
      if (!isNaN(mine.ptd)) r.ptd = mine.ptd;
      if (!isNaN(mine.atd)) r.atd = mine.atd;
      if (!isNaN(mine.yds)) r.yds = mine.yds;
      /* and at the whistle the rest of it settles here, off the same read,
         rather than waiting for the ledger to be built again: the club result
         from who ESPN says won, the head to head from the two men's yards.
         The prices were already on the row before the game (Jose, Sep 20,
         2026) */
      if (!by._fin) return;
      r.fin = true;
      if (by._won && r.club && (r.club in by._won)) r.ml = by._won[r.club] ? "W" : "L";
      var him = rows.filter(function (o) {
        return o.game === r.game && String(o.id) !== String(r.id);
      })[0];
      var his = him && LIVEROWS[r.game] && LIVEROWS[r.game][String(him.id)];
      if (his && !isNaN(his.yds) && !isNaN(mine.yds) && his.yds !== mine.yds) {
        r.h2h = mine.yds > his.yds ? "W" : "L";
      }
    });
  }
  function loadLedger(then) {
    /* the wire is asked for the first time the ledger is, so the marks are
       on the page the moment it draws rather than a minute later */
    if (!WIREAT) { WIREAT = 1; pullWire(); }
    if (LEDGER) return then();
    fetch("ledger.json").then(function (r) { return r.json(); }).then(function (j) { LEDGER = j; then(); })
      .catch(function () { LEDGER = {}; then(); });
  }
  /* the wire rides with the ledger: it is read once on the way in and
     again on the ledger's own beat, and a read that fails leaves it empty
     rather than leaving yesterday's marks on the page */
  function pullWire() {
    fetch("wire.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || JSON.stringify(j) === JSON.stringify(WIRE)) return;
        WIRE = j;
        /* the cards wear the mark too, so an arrival re-seats them rather than
           only redrawing the Form tab (Jose, Sep 22, 2026) */
        if (sport === "form") { var at = window.scrollY; render(); window.scrollTo(0, at); return; }
        if (typeof seatHurt === "function") document.querySelectorAll(".gcard").forEach(seatHurt);
      })
      .catch(function () {});
    fetch("cold.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        var c = (j && j.cold) || {};
        if (JSON.stringify(c) === JSON.stringify(COLD)) return;
        COLD = c;
        if (sport === "form") { var at = window.scrollY; render(); window.scrollTo(0, at); }
      })
      .catch(function () {});
    /* the birthdays ride along too: the file is keyed by game and the border
       is seated the same way the mark is */
    fetch("birthdays.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || JSON.stringify(j) === JSON.stringify(BIRTHDAYS)) return;
        BIRTHDAYS = j;
        if (typeof seatBday === "function") document.querySelectorAll(".gcard").forEach(seatBday);
      })
      .catch(function () {});
    /* the chart rides with the wire, since neither answers alone: the wire
       says he is hurt, the chart says whether he still plays */
    fetch("depth.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || JSON.stringify(j) === JSON.stringify(DEPTH)) return;
        DEPTH = j;
        if (sport === "form") { var at = window.scrollY; render(); window.scrollTo(0, at); return; }
        if (typeof seatHurt === "function") document.querySelectorAll(".gcard").forEach(seatHurt);
      })
      .catch(function () {});
  }
  /* The ledger was read once, when the tab was opened, and never again -- so
     the cards moved with the games and the money page sat at whatever it said
     an hour ago. It is asked for on the same beat as the prices now, and the
     page is drawn again only when a digit of it has actually changed, so
     nothing moves under him for nothing (Jose, Sep 20, 2026: "when one
     updates they all should"). */
  var LEDGERAT = "";
  /* The record in a card's top corner is read out of the ledger, and the
     ledger was only ever fetched for the Form tab -- so a game card drawn
     before its beat had nothing to read and no reason to look again. That is
     why the corners showed on some week 3 cards and not others, and why a
     headless test never caught it: the test was slow enough that the fetch
     always won (Jose, Sep 22, 2026: "it didnt appear for all the teams").
     Every arrival re-seats the corners now. */
  function ledgerLanded() {
    if (sport === "form") { var at = window.scrollY; render(); window.scrollTo(0, at); return; }
    if (typeof seatClubRec !== "function") return;
    document.querySelectorAll(".gcard").forEach(seatClubRec);
  }
  function pullLedger() {
    if (document.hidden) return;
    fetch("ledger.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.text() : null; })
      .then(function (t) {
        if (!t || t === LEDGERAT) return;
        var j;
        try { j = JSON.parse(t); } catch (e) { return; }
        LEDGERAT = t;
        LEDGER = j;
        ledgerLanded();
      })
      .catch(function () {});
    pullWire();
  }
  /* when the board last finished drawing: a double tap on a sport icon is
     timed from here, since the first tap's drawing holds the second one up */
  window._render = function () { var y = window.scrollY; render(); window.scrollTo(0, y); };
  /* ---- the NBA ----
     The day's games off ESPN's NBA scoreboard, read straight from the
     browser (ESPN sends CORS; nothing goes through a function). A card is the
     football card's own head -- the price, the club, the clock, the club, the
     price -- and nothing under it yet: the props are still being designed.
     The moneyline is DraftKings' own, which ESPN's scoreboard carries with
     DraftKings' selection id, so a price here is the same kind of button as
     on every other card; a game with none shows the empty slot, never a
     made-up number. The days are the season's own calendar from the same
     read (Jose, Dec 16, 2026). */
  var NBA = { days: null, ymd: {}, rows: {}, at: {}, ask: {} };
  var NBAURL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=";
  function nbaYmdNow() { return new Date().toLocaleDateString("en-CA", ET).replace(/-/g, ""); }
  function nbaDays() {
    /* a day stepped to past the rail's edge moves the rail with it */
    if (NBA.days && NBA.cal && !NBA.days.some(function (d) { return d[0] === day; })) {
      var at = NBA.cal.filter(function (d) { return d[0] === day; })[0];
      if (at) nbaWindow(Date.parse(at[1]));
    }
    return NBA.days || [[today, new Date().toISOString()]];
  }
  function nbaYmdOf(k) { return NBA.ymd[k] || (k === today ? nbaYmdNow() : ""); }
  /* the day page's day as the NBA files it: the rail's own date, in ET */
  function nbaYmdAll() {
    var y = nbaYmdOf(day);
    if (y) return y;
    var d = (DAYS.filter(function (x) { return x[0] === day; })[0] || [])[1];
    return d ? new Date(d).toLocaleDateString("en-CA", ET).replace(/-/g, "") : "";
  }
  function nbaOdds(o) {
    var t = String(o == null ? "" : o).trim().toUpperCase();
    if (t === "EVEN" || t === "EV") return "+100";
    return /^[+\-]\d+$/.test(t) ? t : "";
  }
  /* the season the sweep keeps (build/nba.py): every game with its
     DraftKings moneyline, the finished ones at DraftKings' close -- ESPN's
     scoreboard drops the price the moment a game is over (Jose, Dec 16,
     2026). Read once, by the NBA page alone. */
  function nbaStore(done) {
    if (NBA.store || NBA.storeAsk) return;
    NBA.storeAsk = 1;
    fetch("nba.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      if (!j || !j.days) { NBA.storeAsk = 0; return; }
      NBA.store = j; NBA.byId = {};
      Object.keys(j.days).forEach(function (y) { j.days[y].forEach(function (r) { NBA.byId[r[0]] = r; }); });
      /* ESPN not answering yet: the season's own days stand in for its calendar */
      if (!NBA.cal) { NBA.cal = []; nbaMerge(); nbaWindow(Date.now()); }
      nbaMerge();
      if (done) done();
    }).catch(function () { NBA.storeAsk = 0; });
  }
  function nbaKeyOf(ymd) {
    var at = Date.parse(ymd.slice(0, 4) + "-" + ymd.slice(4, 6) + "-" + ymd.slice(6, 8) + "T23:00:00Z");
    return [dayKeyOf(new Date(at).toISOString()), new Date(at).toISOString()];
  }
  /* a day the store holds and ESPN's calendar does not (the Play-In, the
     playoffs as they are filed) joins the rail */
  function nbaMerge() {
    if (!NBA.store || !NBA.cal) return;
    var have = {};
    NBA.cal.forEach(function (d) { have[d[0]] = 1; });
    var add = 0;
    Object.keys(NBA.store.days).forEach(function (y) {
      var kd = nbaKeyOf(y);
      NBA.ymd[kd[0]] = y;
      if (!have[kd[0]]) { NBA.cal.push(kd); have[kd[0]] = 1; add = 1; }
    });
    if (add) NBA.cal.sort(function (a, b) { return Date.parse(a[1]) - Date.parse(b[1]); });
  }
  function nbaStoreRow(r) {
    var tl = (NBA.store && NBA.store.teams) || {};
    var side = function (x) {
      return { ab: x[0], name: "", logo: tl[x[0]] || "", rec: x[1], score: x[2], win: !!x[3], ml: x[4], oid: x[5] };
    };
    return { id: r[0], kick: r[1], away: side(r[5]), home: side(r[6]), state: r[3], detail: r[4], net: r[7] };
  }
  function nbaRow(e) {
    var c = ((e.competitions || [])[0]) || {}, st = ((c.status || e.status || {}).type) || {};
    var odds = ((c.odds || [])[0]) || {}, ml = odds.moneyline || {};
    var side = function (ha) {
      var t = (c.competitors || []).filter(function (x) { return x.homeAway === ha; })[0] || {};
      var tm = t.team || {}, m = ml[ha] || {}, now = m.close || m.open || {};
      var href = decodeURIComponent((now.link || {}).href || "");
      var oid = (/outcomes=([0-9A-Za-z_]+)/.exec(href) || [])[1] || "";
      return { ab: tm.abbreviation || "", name: tm.displayName || "", logo: tm.logo || "",
               rec: ((t.records || [])[0] || {}).summary || "", score: t.score, win: !!t.winner,
               ml: nbaOdds(now.odds), oid: oid };
    };
    var nat = (c.broadcasts || []).filter(function (b) { return b.market === "national"; })[0];
    /* an 11 PM tip is 04:00Z in the winter, the instant etParts reads as a
       college TBD: written out in full, the NBA's real clock stays a clock */
    var kick = e.date && !isNaN(Date.parse(e.date)) ? new Date(e.date).toISOString() : e.date;
    return { id: String(e.id), kick: kick, away: side("away"), home: side("home"),
             state: st.state || "pre", detail: st.shortDetail || "", net: nat && nat.names ? nat.names[0] : "" };
  }
  /* DraftKings' score and clock over ESPN's, while its reader has sent one in
     the last minute and a half: the football cards' rule (dkPatch), on the
     row every NBA card and the tracker read. ESPN keeps the box score and
     the final word (Jose, Dec 23, 2026: "the DK clock") */
  function nbaDkOf(id) {
    var dk = (window.DKLIVE || {})[String(id)];
    return dk && dk.sc && Date.now() - dk.at < (dk.final ? 30 * 60000 : 90000) ? dk : null;
  }
  function nbaDk(r) {
    var dk = r && r.state !== "post" ? nbaDkOf(r.id) : null;
    if (!dk) return r;
    r.state = dk.final ? "post" : "in";
    r.detail = dk.final ? "Final" : dk.clock === "Half" ? "Halftime" : (dk.clock || r.detail);
    r.away.score = String(dk.sc[0]); r.home.score = String(dk.sc[1]);
    return r;
  }
  /* the live line brought a game's state: its row and its card take it now */
  window._nbaDkIn = function (ids) {
    var hit = false;
    Object.keys(NBA.rows).forEach(function (y) {
      (NBA.rows[y] || []).forEach(function (r) { if (ids.indexOf(String(r.id)) >= 0 && nbaDkOf(r.id)) { nbaDk(r); hit = true; } });
    });
    if (hit && (sport === "nba" || sport === "all")) nbaPaint();
    return hit;
  };
  function nbaLoad(ymd, done) {
    if (!ymd || NBA.ask[ymd]) return;
    NBA.ask[ymd] = 1;
    fetch(NBAURL + ymd, { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      NBA.ask[ymd] = 0;
      if (!j) return;
      NBA.rows[ymd] = (j.events || []).map(nbaRow).map(nbaDk);
      /* a game over, or one DraftKings took down at the tip: the price the
         sweep kept, shown as a closing line (no selection id) */
      NBA.rows[ymd].forEach(function (r) {
        var k = NBA.byId && NBA.byId[r.id];
        if (!k) return;
        if (!r.away.ml && k[5][4]) { r.away.ml = k[5][4]; r.away.oid = ""; }
        if (!r.home.ml && k[6][4]) { r.home.ml = k[6][4]; r.home.oid = ""; }
      });
      NBA.at[ymd] = Date.now();
      NBA.rows[ymd].forEach(function (r) { if (r.net && !NETWORKS[r.id]) NETWORKS[r.id] = r.net; });
      var first = !NBA.days, cal = (((j.leagues || [])[0] || {}).calendar) || [];
      if (first && cal.length) { nbaCal(cal); nbaWindow(Date.now()); }
      if (done) done(first);
    }).catch(function () { NBA.ask[ymd] = 0; });
  }
  /* the season's game days, as ESPN's calendar lists them */
  function nbaCal(cal) {
    if (NBA.cal) return;
    NBA.cal = [];
    cal.forEach(function (iso) {
      var d = String(iso).slice(0, 10), at = Date.parse(d + "T23:00:00Z");
      if (!at) return;
      var k = dayKeyOf(new Date(at).toISOString());
      NBA.ymd[k] = d.replace(/-/g, "");
      NBA.cal.push([k, new Date(at).toISOString()]);
    });
    nbaMerge();
  }
  /* the rail: three weeks back and a month ahead of the day asked for (the
     season is 177 days); a month picked on the Leagues page moves it there */
  function nbaWindow(at) {
    if (!NBA.cal) return;
    var lo = at - 21 * 86400000, hi = at + 31 * 86400000;
    var out = NBA.cal.filter(function (d) { var t = Date.parse(d[1]); return t >= lo && t <= hi; });
    if (out.length) NBA.days = out;
  }
  function nbaClub(t) {
    var src = t.logo ? "https://a.espncdn.com/combiner/i?img=" + t.logo.replace(/^https?:\/\/[^/]+/, "") + "&w=96&h=96" : "";
    return '<span class="gclub">' + (src ? '<img class="glogo" alt="' + t.ab + '" src="' + src + '">' : "") +
      '<span class="gabbr">' + t.ab + '</span>' + (t.rec ? '<small class="grec">' + t.rec + '</small>' : "") + '</span>';
  }
  function nbaClock(r) {
    var a = r.away.score, h = r.home.score, sc = a != null && h != null ? a + "–" + h : "";
    if (r.state === "post") return "FINAL<br>" + sc;
    if (r.state === "in") return r.detail + "<br>" + sc +
      '<span class="glivebar"><img class="glive" src="ico/live-white.svg" alt="Live" width="34" height="34"></span>';
    return etParts(r.kick).time;
  }
  /* ---- the NBA player card (Jose, Dec 16, 2026, the v9 mock) ----
     The passer card, one player a side: his picture over his club's colour,
     the record and the plane or the house in the top corners, his name and
     "TEAM · POS" under him. The middle column: the moneyline, then 20+ PTS,
     2+ threes, 10+ REB and 10+ AST, each DraftKings' own price with its own
     selection id (build/nba_cards.py writes site/nba_cards.json on the
     sweep); a market DraftKings has not posted is the empty slot. The men a
     side can show are the ones DraftKings prices and ESPN does not have out:
     a swipe on the picture steps through them, a hold on the name opens the
     whole room on an endless wheel, a hold on the face his last ten games.
     The pill: the play mark, the green trend (DraftKings' ladders for the two
     men on the card), the bar chart (the game's numbers) and the ticket (the
     game page). Once it tips the middle column is the score and each man's
     live points, threes, rebounds and assists off ESPN; a final settles each
     price by the count it needed. */
  var NBAC = null, NBACAT = 0;
  function nbacLoad() {
    if (NBACAT && Date.now() - NBACAT < 240000) return;
    NBACAT = Date.now();
    fetch("nba_cards.json?t=" + Math.floor(Date.now() / 60000), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || !j.games) return;
        var fresh = !NBAC || NBAC.at !== j.at;
        NBAC = j;
        if (fresh) { SWMV++; if (typeof dkGold === "function") dkGold(); swEach(function (c) { if (c.dataset.nba) swDress(c); }); }
        if (fresh && typeof slip === "function") slip();
      }).catch(function () { NBACAT = 0; });
  }
  nbacLoad();
  setInterval(function () { if ((sport === "nba" || sport === "all") && !document.hidden) nbacLoad(); }, 300000);
  /* for the NBA icon's double tap (_askWeek): the games on the cards, the
     stamp of the copy in hand, and a read past the four-minute hold */
  window._nbac = {
    games: function () { return (NBAC && NBAC.games) || {}; },
    at: function () { return NBAC ? NBAC.at : ""; },
    reload: function () { NBACAT = 0; nbacLoad(); }
  };
  function nbG(id) { return (NBAC && NBAC.games && NBAC.games[String(id)]) || nbFinG(String(id)); }
  /* a past game: the card it carried and its box score, kept in
     site/final/nbacard-<id>.json by build/nba_final.py once nba_cards.json
     lets it go. With no prices kept, each side shows the men who played,
     the night's top scorer first, with his own numbers in every row
     (Jose, Dec 16, 2026: "old NBA finals are blank"). */
  var NBFIN = {};
  function nbFinLoad(card, id) {
    if (NBFIN[id]) return;
    NBFIN[id] = { d: null, g: null };
    fetch("final/nbacard-" + id + ".json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        NBFIN[id].d = j || {};
        if (j && j.box) { NBBOX[id] = { at: Date.now(), done: true, box: j.box }; card._nbBox = j.box; }
        NBFIN[id].g = null;
        swDress(card);
      }).catch(function () { NBFIN[id].d = {}; });
  }
  function nbFinG(id) {
    var k = NBFIN[id];
    if (!k) return null;
    if (k.g) return k.g;
    var d = k.d || {}, box = d.box || (NBBOX[id] && NBBOX[id].box) || null;
    /* how it stood at the tip (nba_final.py's "pre"): the clubs' records,
       splits and last five, each man's season line -- what the stats sheet
       reads for a past game, under whatever the card itself kept */
    var pre = d.pre || {}, preMen = pre.men || {};
    var club = function (c, s) { return Object.assign({}, pre[s] || {}, c || {}); };
    var line = function (p) {
      var s = preMen[p.id];
      return s ? Object.assign({}, s, p.gp != null ? { gp: p.gp, pts: p.pts, reb: p.reb, ast: p.ast, tpm: p.tpm, dd: p.dd } : {}, p) : p;
    };
    if (d.card && (d.card.players.away.length || d.card.players.home.length)) {
      var c = d.card;
      return (k.g = Object.assign({}, c, { away: club(c.away, "away"), home: club(c.home, "home"),
        players: { away: c.players.away.map(line), home: c.players.home.map(line) },
        bench: { away: ((c.bench || {}).away || []).map(line), home: ((c.bench || {}).home || []).map(line) } }));
    }
    if (!box || !Object.keys(box).some(function (pid) { return box[pid].s; })) return null;
    var cl = d.clubs || {}, men = { away: [], home: [] };
    Object.keys(box).forEach(function (pid) {
      var b = box[pid], nm = String(b.n || "");
      if (!b.s || !men[b.s] || !(b.min > 0 || b.pts > 0)) return;
      men[b.s].push(line({ id: pid, name: nm, last: nm.split(" ").slice(1).join(" ") || nm, pos: b.p || "", dk: {}, _b: b }));
    });
    ["away", "home"].forEach(function (s) {
      men[s].sort(function (a, b) { return b._b.pts - a._b.pts || b._b.min - a._b.min; });
    });
    return (k.g = { away: club(cl.away, "away"), home: club(cl.home, "home"), ml: (d.card && d.card.ml) || {}, players: men, boxOnly: 1 });
  }
  var NBHS = "https://a.espncdn.com/i/headshots/nba/players/full/";
  /* each face placed by its own eyes, measured once per headshot in the
     sweep (data/nba_faces.json), so a man with tall hair sits where everyone
     else does */
  function nbFF(p) { return (p && p.f) || { ey: 0.38, ex: 0.5, ed: 0.115 }; }
  function nbFit(p, W, H, eyY, eyD) {
    var f = nbFF(p), AR = 600 / 436, Wi = eyD * W / f.ed, Hi = Wi / AR, top = eyY * H - f.ey * Hi;
    if (top + Hi < H) { Hi = (H - eyY * H) / (1 - f.ey); Wi = Hi * AR; top = eyY * H - f.ey * Hi; }
    if (top > 0) { Hi = eyY * H / f.ey; Wi = Hi * AR; top = 0; }
    return "position:absolute;max-width:none;max-height:none;object-fit:fill;transform:none;width:" + Wi.toFixed(1) +
      "px;height:" + Hi.toFixed(1) + "px;left:" + (W / 2 - f.ex * Wi).toFixed(1) + "px;top:" + top.toFixed(1) + "px";
  }
  /* the side's picture, framed the way the passer card frames its man */
  function nbSideFit(p, W, H) {
    var f = nbFF(p), B = Math.max(W, H), S = B * Math.min(1.5, Math.max(0.85, 0.116 / f.ed)),
        cx = (f.ex * 600 - 82) / 436, top = 0.38 * B - f.ey * S;
    if (top + S < H) { S = (H - 0.38 * B) / (1 - f.ey); top = 0.38 * B - f.ey * S; }
    /* the headshot is 600x436: keep its shape, never squeeze it into a square */
    var Wi = S * 600 / 436;
    return "position:absolute;inset:auto;max-width:none;max-height:none;object-fit:fill;transform:none;width:" + Wi.toFixed(1) +
      "px;height:" + S.toFixed(1) + "px;left:" + (W / 2 - f.ex * Wi).toFixed(1) + "px;top:" + top.toFixed(1) + "px";
  }
  function nbThumb(p, S, cls) {
    return '<span class="' + (cls || "nbfx") + '" style="position:relative;overflow:hidden;display:inline-block;flex:none;width:' + S + "px;height:" + S +
      'px"><img alt="" draggable="false" data-id="' + p.id + '" data-lg="nba" onerror="nfFaceErr(this)" src="' + NBHS + p.id + '.png" style="' + nbFit(p, S, S, 0.44, 0.34) + '"></span>';
  }
  function nbLast(p) { return String(p.last || p.name || "").replace(/ (Jr|Sr)\.?$|\s+(II|III|IV)$/, ""); }
  function nbEsc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  /* a man's injury status beside his club and position, on every card's face */
  function injTag(t) { return t ? " · " + (t === "Day-To-Day" ? "DTD" : nbEsc(String(t).toUpperCase())) : ""; }
  /* a club's own colour; one all but black is lifted so the picture has a ground */
  function nbHue(hex) {
    var h = /^[0-9a-f]{6}$/i.test(String(hex || "")) ? "#" + hex : "#1a1d22";
    var n = parseInt(h.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    if (0.2126 * r + 0.7152 * g + 0.0722 * b < 24) return "#26282d";
    return h;
  }
  var NBICO = {
    pts: '<img class="nbico" src="ico/nba/points.svg?v=4" alt="">',
    tpm: '<img class="nbico" src="ico/nba/threes.svg?v=4" alt="">',
    reb: '<img class="nbico" src="ico/nba/rebounds.svg?v=4" alt="">',
    ast: '<img class="nbico" src="ico/nba/assist.svg?v=4" alt="">',
    dd: '<img class="nbico nbico--dd" src="ico/nba/dd.png?v=1" alt="">',
    td: '<img class="nbico nbico--dd" src="ico/nba/td.png?v=1" alt="">'
  };
  /* the card's own rows, in Jose's order */
  var NBROWS = [["pts", 20, "PTS"], ["tpm", 2, "3PM"], ["reb", 10, "REB"], ["ast", 10, "AST"]];
  /* the card's face mirrors the football card's 1+ / 2+ passing rows: the
     moneyline, 20+ points, then 1+ and 2+ threes, each with its numbered
     mark; rebounds and assists live inside the ticket (Jose, Dec 16, 2026,
     5:13 PM) */
  var NBFACE = [["pts", 20, "PTS"], ["tpm", 1, "3PM"], ["tpm", 2, "3PM"]];
  var NBSTATS = '<svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true" fill="none" stroke="#ffffff" stroke-width="1.9" stroke-linejoin="round">' +
    '<rect x="5" y="18" width="5.2" height="9" rx="1.2"/><rect x="13.4" y="12" width="5.2" height="15" rx="1.2"/><rect x="21.8" y="5" width="5.2" height="22" rx="1.2"/></svg>';
  function nbWhen(kick) {
    var d = new Date(kick), o = { timeZone: "America/New_York" };
    return {
      wd: d.toLocaleDateString("en-US", Object.assign({ weekday: "short" }, o)).toUpperCase(),
      md: d.toLocaleDateString("en-US", Object.assign({ month: "numeric", day: "numeric" }, o)),
      hm: d.toLocaleTimeString("en-US", Object.assign({ hour: "numeric", minute: "2-digit" }, o))
    };
  }
  function nbSide(w, t) {
    var logo = t.logo ? "https://a.espncdn.com/combiner/i?img=" + t.logo.replace(/^https?:\/\/[^/]+/, "") + "&w=96&h=96" : "";
    return '<span class="gteam' + (w === "l" ? " gteam--flip" : "") + ' gside gside--' + w + '" style="--hue:' + nbHue(t.color) +
      ";--mark:" + (logo ? "url(" + logo + ")" : "none") + '">' +
      '<span class="gclub"><img class="glogo" alt="' + t.ab + '" src="' + logo + '"><span class="gabbr">' + t.ab + "</span></span>" +
      '<span class="h2hside h2hside--' + w + '"><span class="h2hnm"><span class="h2hnmtx">' + t.ab + "</span></span></span>" +
      '<i class="gtrav"><svg viewBox="0 0 1024 1024" aria-hidden="true"><use href="#' + (w === "l" ? "scaway" : "schome") + '"/></svg></i></span>';
  }
  function nbaFrame(r) {
    var G = nbG(r.id), w = nbWhen(r.kick);
    /* the national network ESPN names for the game, into the one map the
       play mark reads for every sport */
    if (r.net && !NETWORKS[r.id]) NETWORKS[r.id] = r.net;
    if (G) { if (G.away && G.away.color) r.away.color = G.away.color; if (G.home && G.home.color) r.home.color = G.home.color; }
    var ml = function (s) {
      var d = G && G.ml && G.ml[s];
      return d ? priceSlot(d[0], d[1]) : priceSlot(r[s].ml, r[s].oid);
    };
    return '<div class="gcard gcard--v3 gcard--nba" data-v3="1" data-nba="' + r.id + '" data-lg="nba" data-lhome="0" data-kick="' + r.kick + '">' +
      '<div class="ghead">' + nbSide("l", r.away) +
      '<div class="gmid gmid--titled"><span class="gwhen gtop"><span class="gtime" hidden>' + nbaClock(r) + "</span>" + watchMark(r.id) +
      '<button class="gtrend" type="button" aria-label="DraftKings">' + TREND_SVG + "</button>" +
      '<button class="gtrend gstatsbtn" type="button" aria-label="Game stats">' + NBSTATS + "</button>" +
      '<button class="gtix" type="button" aria-label="The game"><img src="ico/ticket.svg" alt=""></button></span>' +
      '<div class="gtitle nbtitle">' + w.wd + " " + w.md + " " + w.hm + "</div>" +
      '<div class="gstack"><div class="gline nbml"><span class="gh2h"><span class="gml">' + ml("away") + '</span><b class="nbn nbn--sc"></b></span>' +
      '<i class="gmk"><img src="ico/moneyline.svg?v=3" alt="" width="21" height="9"><em class="nbper"></em></i>' +
      '<span class="gh2h"><span class="gml">' + ml("home") + '</span><b class="nbn nbn--sc"></b></span></div></div></div>' +
      nbSide("r", r.home) +
      '<small class="grec grec--top grec--l">' + (r.away.rec || "") + '</small><small class="grec grec--top grec--r">' + (r.home.rec || "") + "</small>" +
      "</div></div>";
  }
  /* ---- the player card, every sport's ----
     One path for the men behind a face (Dec 27, 2026: "it is all universal,
     100%, all sports"): the list a side swipes through, the swipe, the slide,
     the wheel under a held name, the page a held face opens, opening on a man
     he has a leg on, the man he picked by hand, the middle rows, their boxes,
     tags, voids and counts, what paid at the end, and the green arrow's two
     men and placed legs. A sport hands in only what is its own (SW, below):
     its men, its rows, its icons and the words of its legs. A bout has one
     man a side, so it answers the held face and nothing else, and nothing is
     drawn on it. A new sport writes one entry in SW and has the lot. */
  function swOf(card) {
    var d = card && card.dataset;
    return !d ? null : d.nba ? SW.nba : nfFoot(card) ? SW.foot : d.bout ? SW.bout : null;
  }
  function swSp(p) { return p && p._lg === "nba" ? SW.nba : SW.foot; }
  function swMen(card, w) { return swOf(card).men(card, w); }
  /* the man on show on a side is kept by who he is, so a list that grows or
     loses a man never moves the face. "" is the first of the list, whoever he
     is: where a side has a lead (a football side's passer) his place is what
     is remembered, since the passer can change under it */
  function swAt(card, w, L) {
    L = L || swMen(card, w);
    var id = (card._on || {})[w];
    for (var i = 0; id && i < L.length; i++) if (String(L[i].id) === id) return i;
    return 0;
  }
  function swMan(card, w) { var L = swMen(card, w); return L[swAt(card, w, L)] || null; }
  function swShow(card) { return { l: swMan(card, "l"), r: swMan(card, "r") }; }
  function swSet(card, w, L, i) { (card._on = card._on || {})[w] = L[i] && (i || !swOf(card).lead) ? String(L[i].id) : ""; }
  /* the man he picked by hand stands until he picks another: through every
     repaint, a day away and back, and the page reloading itself */
  var SWPICK = null, SWPICKKEY = "arena.face";
  function swGid(card) { return card.dataset.nba || card.dataset.espn || ""; }
  function swHand(card) {
    if (card._hand) return card._hand;
    if (!SWPICK) try { SWPICK = JSON.parse(sessionStorage.getItem(SWPICKKEY) || "{}") || {}; } catch (e) { SWPICK = {}; }
    var was = SWPICK[swGid(card)] || {};
    card._hand = {}; card._on = card._on || {};
    ["l", "r"].forEach(function (w) { if (w in was) { card._hand[w] = 1; card._on[w] = was[w]; } });
    return card._hand;
  }
  function swPut(card, w, i) {
    swHand(card)[w] = 1;
    swSet(card, w, swMen(card, w), i);
    var g = swGid(card);
    (SWPICK[g] = SWPICK[g] || {})[w] = card._on[w];
    try { sessionStorage.setItem(SWPICKKEY, JSON.stringify(SWPICK)); } catch (e) {}
    swPaint(card);
  }
  /* ---- his legs on a man ----
     by the man's id and the game: a leg read off the book carries an id of
     the board's own making ("dk-..."), which is no price's id, so the
     selection id cannot find it. SWMV moves whenever the tickets or a
     sport's file do */
  var SWMV = 0, SWMINE = { of: null, n: -1, by: {}, sel: {} };
  function swLegs(p) {
    var B = (typeof DKB === "object" && DKB && DKB.bets) || [];
    if (SWMINE.of !== B || SWMINE.n !== B.length) {
      SWMINE = { of: B, n: B.length, by: {}, sel: {} };
      SWMV++;
      B.forEach(function (bet) {
        (bet.legs || []).concat(bet.voidLegs || []).forEach(function (lg) {
          if (!lg.sel) return;
          SWMINE.sel[lg.sel] = 1;
          if (lg.pid && lg.g) (SWMINE.by[lg.g + "|" + lg.pid] = SWMINE.by[lg.g + "|" + lg.pid] || []).push(lg);
        });
      });
    }
    return p ? SWMINE.by[p._g + "|" + p.id] || [] : [];
  }
  function swHas(oid) { swLegs(null); return !!(oid && (SWMINE.sel[oid] || (window.LEGAKA || {})[oid] || (window.isPlaced && window.isPlaced(oid)))); }
  /* the board's own price for a leg read off a book's slip: the man, the
     market and the rung are the leg's own, so his box and every ticket's tag
     hang on that price, and the price keeps the book's id for the next slip
     (dkGold) */
  window.swPriceId = function (lg) { return !lg || !lg.pid ? "" : (nbG(lg.g) ? SW.nba : SW.foot).priceId(lg); };
  /* a man's prices for one stat, rung by rung, and the ones on his own tickets
     with them: a rung he placed that the board holds no price for stands as
     his leg (Dec 26, 2026: "Where's the tag on the toppin one"). A market
     with no rungs (a double-double) comes back as its one price */
  function swLad(p, k) {
    if (!p) return null;
    var S = swSp(p), d = S.lad(p, k), add = null;
    if (Array.isArray(d)) return d;
    swLegs(p).forEach(function (lg) {
      var a = S.legAt(lg);
      if (a && a[0] === k && !(d && d[a[1]])) (add = add || {})[a[1]] = [String(lg.odds || "").replace("\u2212", "-"), lg.sel];
    });
    return add ? Object.assign({}, d || {}, add) : d;
  }
  /* one price of his as the board draws it: what priceHidden leaves out is
     left out of the card, the sheets and the ticket alike */
  function swSlot(p, k, n) {
    var d = swLad(p, k), s = d && !Array.isArray(d) && d[String(n)];
    return s && s[0] && !priceHidden(p._lg || "nfl", k, +n, s) ? s : null;
  }
  /* the rungs of one stat he has placed on a man, lowest first, each with the
     id it is under: every rung the book posts, not only the ones drawn */
  function swMineAll(p, k) {
    if (!p) return [];
    var S = swSp(p), out = {}, d = swLad(p, k) || {};
    swLegs(p).forEach(function (lg) { var a = S.legAt(lg); if (a && a[0] === k) out[a[1]] = window.swPriceId(lg) || lg.sel; });
    if (Array.isArray(d)) d = { 1: d };
    Object.keys(d).forEach(function (n) { var o = d[n] && d[n][1]; if (swHas(o)) out[n] = o; });
    return Object.keys(out).map(Number).sort(function (a, b) { return a - b; }).map(function (n) { return [n, out[n]]; });
  }
  function swMineAt(p, k) { return swMineAll(p, k).pop() || null; }
  /* has he a leg on this man, of any kind (live: one still in play, not one
     the book gave back) */
  function swMine(p, live) {
    if (!p) return false;
    var ok = function (oid) { return !(live && (window.LEGVOID || {})[oid]); };
    if (swLegs(p).some(function (lg) { return !(live && /^void$/i.test(String(lg.status || ""))) && ok(lg.sel); })) return true;
    var S = swSp(p);
    if (S.keys(p).some(function (k) { return swMineAll(p, k).some(function (a) { return ok(a[1]); }); })) return true;
    var h = S.pair && S.pair(p);
    return !!(h && swHas(h[1]) && ok(h[1]));
  }
  /* the face follows the leg he placed, before the game and once it is on,
     each side by itself, until he swipes that side himself (Dec 18, 2026: "I
     didn't take McCain"). A man whose leg is still in play comes before one
     whose leg was given back. A sport may answer for the side with none */
  function swFollow(card) {
    var S = swOf(card), H = swHand(card), L = {}, hit = {};
    ["l", "r"].forEach(function (w) {
      L[w] = swMen(card, w); hit[w] = -1;
      if (H[w] && !S.across) return;
      [true, false].some(function (live) {
        var i = swAt(card, w, L[w]);
        if (!swMine(L[w][i], live)) for (i = 0; i < L[w].length && !swMine(L[w][i], live); i++) {}
        if (i < L[w].length) hit[w] = i;
        return hit[w] >= 0;
      });
    });
    ["l", "r"].forEach(function (w) {
      if (H[w] || !L[w].length) return;
      var i = hit[w], o = w === "l" ? "r" : "l";
      if (i < 0 && !S.across) return;
      if (i < 0) i = hit[o] < 0 ? 0 : S.across(L[w], L[o][hit[o]]);
      swSet(card, w, L[w], i);
    });
  }
  /* ---- the pictures ----
     every man a side can show, side by side, the one on show in the middle; a
     drag moves them under the finger. A roster is a dozen men: each picture
     is made when he is next to come, never all of them at once */
  function swCars(card) {
    var S = swOf(card);
    ["l", "r"].forEach(function (w) {
      var side = card.querySelector(".gside--" + w), L = swMen(card, w), car = side && side.querySelector(".nbacar");
      if (!side || L.length < (S.lead ? 2 : 1)) return;
      var ids = L.map(function (p) { return p.id; }).join();
      if (!car || car._ids !== ids) {
        if (car) car.remove();
        car = document.createElement("div");
        car.className = "nbacar"; car._ids = ids; car._dx = 0;
        car.innerHTML = L.map(function (p, k) { return '<div class="nbasl" data-k="' + k + '"></div>'; }).join("");
        side.insertBefore(car, side.firstChild);
      }
      swPlace(card, w);
    });
  }
  function swPlace(card, w) {
    var side = card.querySelector(".gside--" + w), car = side && side.querySelector(".nbacar");
    if (!car) return;
    var S = swOf(card), L = swMen(card, w), sl = car.children, n = sl.length, cur = swAt(card, w, L), W = car.offsetWidth, H = car.offsetHeight;
    for (var k = 0; k < n; k++) {
      var o = k - cur;
      if (o > n / 2) o -= n;
      if (o < -n / 2) o += n;
      var e = sl[k];
      e.classList.toggle("far", Math.abs(o) > 1);
      e.style.transform = "translateX(" + (o * W + (car._dx || 0)) + "px)";
      e.style.visibility = Math.abs(o) > 1 ? "hidden" : "";
      if (!e.firstChild) {
        if (Math.abs(o) > 1 || !L[k]) continue;
        e.innerHTML = S.pic(card, w, L[k]);
      }
      var im = e.firstChild, fk = W + "x" + H;
      if (W && S.fit && im.dataset.fit !== fk) { im.dataset.fit = fk; im.style.cssText = S.fit(L[k], W, H); }
      im.classList.toggle("qbface", o === 0);
    }
  }
  /* a card whose own picture stands at rest (the passer face) shows the slide
     only while a side is moving, and lets go of it once it has come to rest */
  function swMove(side, rest) {
    clearTimeout(side._mv);
    side.classList.add("nfmove");
    if (rest) side._mv = setTimeout(function () { side.classList.remove("nfmove"); }, 340);
  }
  /* a side's touches: the name held opens the wheel, and that is the one way
     to another man, in every sport. The picture does not swipe any more: a
     finger across a card turns the page, and the two were taken for each
     other (Dec 27, 2026: "it sometimes mess up and swipes the page ... We will
     just do the name"). The held picture is the card's one hold (holdSwipe,
     faceAt) */
  function swWire(card, w) {
    var side = card.querySelector(".gside--" + w);
    if (!side) return;
    var dragged = 0;
    side.addEventListener("contextmenu", function (e) { e.preventDefault(); });
    /* the tap a held name would otherwise end in */
    side.addEventListener("click", function (e) { if (Date.now() - dragged < 350) { e.preventDefault(); e.stopPropagation(); } }, true);
    /* the name: a hold opens the room */
    var on = null, nh = null, sel = null, nx = null, ny = null;
    side.addEventListener("pointerdown", function (e) {
      on = e.target.closest(".h2hnm, .nfnm");
      if (!on || e.target.closest("button, a") || swMen(card, w).length < 2 || (window.boardLocked && window.boardLocked())) { on = null; return; }
      nx = e.clientX; ny = e.clientY;
      try { on.setPointerCapture(e.pointerId); } catch (er) {}
      clearTimeout(nh);
      nh = setTimeout(function () { nh = null; sel = swSel(card, w); dragged = Date.now() + 1e5; try { navigator.vibrate && navigator.vibrate(12); } catch (er) {} }, 450);
    });
    side.addEventListener("pointermove", function (e) {
      if (nx == null) return;
      if (sel) { sel.drag(e.clientY); return; }
      if (nh && (Math.abs(e.clientX - nx) > 12 || Math.abs(e.clientY - ny) > 12)) { clearTimeout(nh); nh = null; }
    });
    var nend = function () { clearTimeout(nh); nh = null; nx = null; if (sel) { sel.release(); sel = null; dragged = Date.now(); } };
    side.addEventListener("pointerup", nend);
    side.addEventListener("pointercancel", nend);
  }
  /* the room: the day selector stood on its end, endless, last to first */
  var NBROWH = 46;
  function swSel(card, w) {
    var side = card.querySelector(".gside--" + w), S = swOf(card), L = swMen(card, w), n = L.length;
    var old = side.querySelector(".nbasel");
    if (old) old.remove();
    var ov = document.createElement("div");
    ov.className = "nbasel";
    ov.innerHTML = '<div class="nbasel-tile"></div><div class="nbasel-rows"></div>';
    side.appendChild(ov);
    var hd = side.parentElement;
    hd.classList.add("selopen-" + w);
    var rows = ov.querySelector(".nbasel-rows"), H = ov.clientHeight, pos = swAt(card, w), vel = 0, raf = null, lastY = null, lastT = 0, moved = false;
    var SLOTS = Math.ceil(H / NBROWH / 2) + 2, els = [];
    for (var i = -SLOTS; i <= SLOTS; i++) { var r = document.createElement("button"); r.type = "button"; r.className = "nbasel-row"; rows.appendChild(r); els.push(r); }
    var mod = function (k) { return ((k % n) + n) % n; };
    function draw() {
      var base = Math.round(pos);
      els.forEach(function (r, j) {
        var k = base + j - SLOTS, idx = mod(k), p = L[idx], d = k - pos;
        if (r.dataset.i !== String(idx)) {
          r.dataset.i = idx;
          r.innerHTML = S.thumb(card, w, p, 27, "nbasel-face") +
            '<span class="nbasel-nm"><b>' + nbEsc(S.last(p).toUpperCase()) + (S.on ? S.on(card, p) : "") + "</b><small>" + nbEsc(p.pos || p.p) + (S.mark ? S.mark(card, p) : "") + "</small></span>";
        }
        r.dataset.k = k;
        r.style.transform = "translateY(" + (H / 2 - NBROWH / 2 + d * NBROWH) + "px)";
        var a = Math.abs(d);
        r.style.opacity = String(Math.max(0.12, 1 - a * 0.28));
        r.classList.toggle("on", a < 0.5);
      });
    }
    function anim(to, done) {
      cancelAnimationFrame(raf);
      var from = pos, t0 = performance.now();
      (function f(now) {
        var q = Math.min(1, (now - t0) / 220), e = 1 - Math.pow(1 - q, 3);
        pos = from + (to - from) * e; draw();
        if (q < 1) raf = requestAnimationFrame(f); else { pos = to; draw(); if (done) done(); }
      })(t0);
    }
    function close() {
      cancelAnimationFrame(raf); ov.classList.add("out");
      setTimeout(function () { ov.remove(); hd.classList.remove("selopen-" + w); }, 160);
      document.removeEventListener("pointerdown", outside, true);
    }
    function choose() { swPut(card, w, mod(Math.round(pos))); setTimeout(close, 140); }
    function outside(e) { if (!ov.contains(e.target)) { e.stopPropagation(); close(); } }
    function fling() {
      cancelAnimationFrame(raf);
      (function f() { pos -= vel; vel *= 0.92; draw(); if (Math.abs(vel) > 0.01) raf = requestAnimationFrame(f); else anim(Math.round(pos), choose); })();
    }
    setTimeout(function () { document.addEventListener("pointerdown", outside, true); }, 0);
    var api = {
      drag: function (y) {
        var now = performance.now();
        if (lastY == null) { lastY = y; lastT = now; return; }
        var dy = y - lastY;
        if (Math.abs(dy) > 0) moved = true;
        pos -= dy / NBROWH;
        vel = Math.max(-0.6, Math.min(0.6, (dy / NBROWH) / Math.max(1, (now - lastT) / 16)));
        lastY = y; lastT = now; draw();
      },
      release: function () { if (performance.now() - lastT > 90) vel = 0; lastY = null; if (moved) fling(); }
    };
    var py = null;
    ov.addEventListener("pointerdown", function (e) { e.stopPropagation(); cancelAnimationFrame(raf); py = e.clientY; moved = false; lastY = null; try { ov.setPointerCapture(e.pointerId); } catch (er) {} api.drag(e.clientY); });
    ov.addEventListener("pointermove", function (e) { if (py == null) return; api.drag(e.clientY); });
    ov.addEventListener("pointerup", function (e) {
      if (py == null) return;
      py = null; lastY = null;
      if (moved) { if (performance.now() - lastT > 90) vel = 0; fling(); return; }
      var r = document.elementsFromPoint(e.clientX, e.clientY).filter(function (x) { return x.classList && x.classList.contains("nbasel-row"); })[0];
      if (r) anim(+r.dataset.k, choose);
    });
    ov.addEventListener("wheel", function (e) {
      e.preventDefault(); cancelAnimationFrame(raf); pos += e.deltaY / NBROWH; draw();
      clearTimeout(ov._w); ov._w = setTimeout(function () { anim(Math.round(pos), choose); }, 160);
    }, { passive: false });
    draw();
    return api;
  }
  /* what a held face opens: the page of the man on show, never the one behind
     him. Handed back as the opener, or null where there is nobody (faceAt) */
  window.swPage = function (card, w) {
    var S = swOf(card), p = S && swMan(card, w), go = p && S.page(card, w, p);
    return !go ? null : function () {
      var car = card.querySelector(".gside--" + w + " .nbacar");
      if (car) { car._dx = 0; swPlace(card, w); }
      go();
    };
  };
  /* who a side shows, by his id: the birthday border is that man's */
  window.swShowId = function (card, w) { var p = swOf(card) && swMan(card, w); return p ? String(p.id || "") : ""; };
  /* the two men on show where the card's own face is not what stands, or null */
  function swMixed(card) { var S = swOf(card); return S && !(S.own && S.own(card)) ? swShow(card) : null; }
  window.swMixed = swMixed;
  /* ---- dressing a card ---- */
  function swDress(card) {
    var S = swOf(card);
    if (!S || S.one) return;
    if (S.before) S.before(card);
    var many = swMen(card, "l").length > 1 || swMen(card, "r").length > 1;
    if (S.lead && !many && !card._swWired) return;     /* a passer a side and no more: the card is his own */
    if (many && !card._swWired) {
      card._swWired = 1;
      swWire(card, "l"); swWire(card, "r");
      if (window.ResizeObserver) new ResizeObserver(function () { swPlace(card, "l"); swPlace(card, "r"); }).observe(card);
    }
    swFollow(card);
    swPaint(card);
  }
  /* a card as it is seated on the board (paintCard) */
  window.swDressCard = function (c) { var S = swOf(c); if (S && S.seat) S.seat(c); else swDress(c); };
  window.swDress = swDress;
  /* every player card there is, on the board or put by */
  function swEach(fn) {
    var seen = [], one = function (c) { var S = swOf(c); if (S && !S.one && seen.indexOf(c) < 0) { seen.push(c); fn(c); } };
    Object.keys(MADE).forEach(function (id) { one(MADE[id]); });
    document.querySelectorAll(".gcard[data-espn], .gcard[data-nba]").forEach(one);
  }
  /* the marks moved (a slip or a placed leg read from the site): every card
     standing is painted again, which is nothing where what it draws did not
     change */
  window.swRemark = function () { swEach(function (c) { if (c._swWired) swDress(c); }); };
  /* the names, the pictures and the middle rows of the two men on show. Each
     row is {k: the stat, n: the rungs whose prices it holds (left out: his
     main line, or the one he placed), count: a count and never a price, ico} */
  function swPaint(card) {
    var S = swOf(card), st = S.state(card), on = st !== "pre", over = st === "post", pl = swShow(card), own = !!(S.own && S.own(card));
    S.skin(card, st, pl, own);
    if (!own || card.querySelector(".nbacar")) swCars(card);
    ["l", "r"].forEach(function (w) { var side = card.querySelector(".gside--" + w); if (side) S.name(card, side, pl[w], own); });
    if (typeof seatBday === "function") seatBday(card);
    swSheet(card);
    var stack = card.querySelector(".gmid > .gstack");
    if (!stack) return;
    var clear = function () { [].slice.call(stack.querySelectorAll("." + S.row)).forEach(function (x) { x.remove(); }); };
    if (own) { if (stack._key) { stack._key = ""; clear(); } return; }
    var rows = S.rows(pl, on);
    var cells = rows.map(function (R) {
      return ["l", "r"].map(function (w) {
        var p = pl[w], mine = p && !R.count ? swMineAt(p, R.k) : null;
        var ns = !p || R.count ? [] : R.n || [mine ? mine[0] : (p.ml || {})[R.k]];
        return { p: p, mine: mine, v: p && on ? S.count(card, p, R.k) : null,
                 rungs: ns.map(function (n) { return [n, n == null ? null : swSlot(p, R.k, n)]; }).filter(function (x) { return x[1]; }) };
      });
    });
    var key = [st, JSON.stringify(cells.map(function (c, i) {
      return [rows[i].k, c.map(function (x) { return [x.p && x.p.id, x.mine, x.rungs]; })];
    }))].join("|");
    if (stack._key !== key) {
      stack._key = key;
      clear();
      rows.forEach(function (R, i) {
        var cell = function (x) {
          var b = x.rungs.map(function (r) { return S.btn(r[1], x.p, R.k, r[0]).replace("<button ", '<button data-rung="' + r[0] + '" '); }).join("");
          return '<span class="gh2h">' + (on ? b : !b ? GHOST : S.wrap ? S.wrap + b + "</span>" : b) + "</span>";
        };
        stack.insertAdjacentHTML("beforeend", '<div class="gline ' + S.row + (on ? " " + S.row + "--box" : "") + '" data-k="' + R.k + '">' + cell(cells[i][0]) +
          '<i class="gmk">' + R.ico + "</i>" + cell(cells[i][1]) + "</div>");
      });
      if (typeof markSaved === "function") markSaved(card);
      if (on) lockOne(card);
    }
    if (!on) return;
    if (S.score && window.stateV3) window.stateV3(card);
    /* the counts, each in the chip every count on the board wears (numChip):
       white for the man in front, boxed and tagged where he has a leg, green
       the moment it clears his rung, red once it is over without it. The
       prices ride hidden under them; over, each that paid is marked paid */
    stack.querySelectorAll("." + S.row).forEach(function (row, i) {
      var ends = row.querySelectorAll(":scope > .gh2h"), k = rows[i].k;
      [0, 1].forEach(function (j) {
        var c = ends[j], x = cells[i][j], v = x.v;
        if (!x.p) return;
        var at = x.mine ? x.mine[0] : 0, oid = x.mine ? x.mine[1] : "", placed = !!x.mine;
        c.querySelectorAll("button.price[data-rung]").forEach(function (b) {
          if (legMine(b)) { placed = true; if (+b.dataset.rung > at) { at = +b.dataset.rung; oid = b.dataset.oid || ""; } }
          if (over && v != null) swPaid(b, v >= +b.dataset.rung);
        });
        var won = placed && v != null ? (v >= at ? true : over ? false : null) : null;
        var ch = numChip(v, v > cells[i][1 - j].v, placed, won, placed ? oid : "");
        var html = S.html && !ch.classList.contains("pnum--void") ? S.html(card, x.p, k, v) : "";
        if (html) {
          var tn = [].filter.call(ch.childNodes, function (y) { return y.nodeType === 3; }).pop();
          if (tn) { var sp = document.createElement("span"); sp.className = "nval"; sp.innerHTML = html; ch.replaceChild(sp, tn); }
        }
        /* a touchdown with a clip plays from its count, the man on show's own */
        if (S.clip && S.clip[k] && v > 0 && !ch.classList.contains("pnum--void") && window.tdPlay) {
          var play = window.tdPlay(card, j ? "r" : "l", x.p.n, S.clip[k]);
          if (play) { ch.appendChild(play); ch.classList.add("has-clip"); }
        }
        seatChip(c, ch);
      });
    });
    if (over && S.settle) S.settle(card);
  }
  /* a price once its game is over: green where it paid; one he placed that
     missed keeps its red edge */
  function swPaid(b, hit) {
    if (!b) return;
    b.classList.toggle("paid", hit); b.classList.toggle("won", hit);
    b.classList.toggle("lost", !hit && b.classList.contains("placed"));
  }
  /* ---- the green arrow's two men and what he placed on them ----
     over the win-probability curve: the two men on show, then every leg he
     has on the card, each in the count's own chip */
  function swSheet(card, opening) {
    var S = swOf(card), dl = S && S.sheet && S.sheet(card);
    if (!dl || !(opening || dl.open)) return;
    var sc = dl.querySelector(".sheet__scroll"), hb = dl.querySelector(".nbhits"), pl = swShow(card);
    if (!sc || !dl.querySelector(".wpx")) return;
    if (!hb) {
      var was = sc.querySelector(".hits"), h = '<div class="hits nbhits" hidden></div><div class="nbwho"></div>';
      if (was) was.insertAdjacentHTML("afterend", h); else sc.insertAdjacentHTML("afterbegin", h);
      hb = dl.querySelector(".nbhits");
    }
    var cols = [].map.call(dl.querySelectorAll(".wpteam"), function (x) { return x.style.color; });
    var who = function (w, c) {
      var p = pl[w];
      if (!p || !(p.name || p.n)) return "<span></span>";
      var nm = '<b style="color:' + c + '">' + nbEsc(S.last(p).toUpperCase()) + "</b>", f = S.thumb(card, w, p, 24, "nbwf");
      return "<span>" + (w === "r" ? nm + f : f + nm) + "</span>";
    };
    var wh = who("l", cols[0]) + who("r", cols[1]), box = dl.querySelector(".nbwho");
    putHTML(box, wh);
    var legs = swPlacedOn(card, pl);
    hb.hidden = !legs.length;
    putHTML(hb, !legs.length ? "" : '<div class="hitrow">' + legs.map(function (l) {
      return '<div class="hitleg">' + numChip(l[0], true, true, l[2], l[3]).outerHTML + '<span class="mkt">' + nbEsc(String(l[1]).toUpperCase()) + "</span></div>";
    }).join("") + "</div>");
    if (S.marks) S.marks(card);
  }
  window.swSheet = swSheet;
  /* where a card's win-probability chart stands: its sheet, open or put back */
  window.swChart = function (card) { var S = swOf(card); return (S && S.sheet && S.sheet(card)) || card; };
  /* [price, words, won, id] for each: the clubs' moneylines, each man's rungs
     stat by stat, then whatever else the sport has between two men */
  function swPlacedOn(card, pl) {
    var S = swOf(card), st = S.state(card), over = st === "post", out = [], seen = {};
    var abs = [].map.call(card.querySelectorAll(".gside .gabbr"), function (x) { return x.textContent; });
    var add = function (slot, words, won) {
      if (seen[slot[1]]) return;
      seen[slot[1]] = 1;
      var t = document.createElement("span"); t.innerHTML = priceSlot(String(slot[0]), slot[1]);
      out.push([t.textContent.trim(), words, won, slot[1]]);
    };
    var sc = [parseInt(card.dataset.ls, 10), parseInt(card.dataset.rs, 10)];
    [].slice.call(card.querySelectorAll(".gmid > .gstack .gml button.price"), 0, 2).forEach(function (b, i) {
      if (legMine(b)) add([b.dataset.odds || b.textContent, b.dataset.oid || ""], (abs[i] || "") + " ML", over && sc[0] !== sc[1] ? sc[i] > sc[1 - i] : null);
    });
    S.stats.forEach(function (k) {
      ["l", "r"].forEach(function (w) {
        var p = pl[w], v = p && st !== "pre" ? S.count(card, p, k) : null, d = swLad(p, k);
        swMineAll(p, k).forEach(function (a) {
          var slot = Array.isArray(d) ? d : (d || {})[a[0]];
          if (slot && slot[0]) add([slot[0], a[1]], S.leg(p, k, a[0]), v != null && v >= a[0] ? true : over && v != null ? false : null);
        });
      });
    });
    if (S.pairs) S.pairs(card, pl, over).forEach(function (x) { add(x[0], x[1], x[2]); });
    return out;
  }
  /* ---- the basketball card's own: its men, rows and numbers ---- */
  /* everyone a side's wheel holds: the starters, then every other man
     DraftKings prices, in the order that lines the two clubs up best
     (nba_cards.py's "bench"), then the rest of the club. A man who is out is
     on it only while he has a leg on him, last and marked; once it is over a
     man who never played is off it, on the same terms
     (Dec 27, 2026: "it should be the roster"). Kept until what it is made
     from changes: a paint asks for it a dozen times */
  function nbList(card, w) {
    var id = String(card.dataset.nba || ""), G = nbG(id), s = w === "l" ? "away" : "home";
    if (!G) return [];
    swLegs(null);
    var post = nbState(card) === "post", box = nbBox(card), K = (card._nbL = card._nbL || {})[w];
    if (K && K.G === G && K.n === SWMV && K.post === post && (!post || K.box === box)) return K.L;
    var P = (G.players || {})[s] || [], B = (G.bench || {})[s] || [], held = {}, tag = function (p) { p._g = id; p._lg = "nba"; return p; };
    var L = P.filter(function (p) { return !p.b; });
    B.forEach(function (p) { p.b = 1; });
    L.forEach(function (p) { held[p.id] = 1; });
    B.forEach(function (p) {
      if (held[p.id] || (post && !box[p.id] && !swMine(tag(p)))) return;
      held[p.id] = 1; L.push(p);
    });
    P.forEach(function (p) { if (!held[p.id]) { held[p.id] = 1; L.push(p); } });
    ["rest", "out"].forEach(function (part) {
      ((G[part] || {})[s] || []).forEach(function (o, i, all) {
        var p = o.id ? o : (all[i] = { id: o[0], name: o[1], last: o[2], pos: o[3], inj: o[4], dk: {}, b: 1 });
        if (!held[p.id] && ((part === "rest" && (!post || box[p.id])) || swMine(tag(p)))) { held[p.id] = 1; L.push(p); }
      });
    });
    L.forEach(tag);
    card._nbL[w] = { G: G, n: SWMV, post: post, box: box, L: L };
    return L;
  }
  /* every man on either club the card can hold, its starters first */
  function nbMen(G) {
    var out = [], seen = {};
    [G.players, G.bench].forEach(function (x) { ["away", "home"].forEach(function (s) { ((x || {})[s] || []).forEach(function (p) { if (!seen[p.id]) { seen[p.id] = 1; out.push(p); } }); }); });
    return out;
  }
  var NBLEGK = { tpm: "3PM", pts: "PTS", reb: "REB", ast: "AST", pra: "PRA", pr: "PR", pa: "PA" };
  /* which market and rung a leg is, read off the words it carries */
  function nbLegAt(lg) {
    var m = / (\d+)\+ ([A-Z0-9]+)$/.exec(String((lg && lg.label) || "")), k = m && Object.keys(NBLEGK).filter(function (x) { return NBLEGK[x] === m[2]; })[0];
    return k ? [k, +m[1]] : null;
  }
  /* a man's price, or his ladder, as the board draws it: the one way to every
     NBA player price in the sheets and the ticket. A ladder comes back without
     its hidden rungs (it starts at the first one drawn); one with none left is
     no market */
  function nbDk(p, k, v) {
    var d = swLad(p, k);
    if (!d) return null;
    if (Array.isArray(d)) return priceHidden("nba", k, null, d) ? null : d;
    if (v != null) return swSlot(p, k, v);
    var o = {}, any = false;
    Object.keys(d).forEach(function (n) { if (d[n] && !priceHidden("nba", k, +n, d[n])) { o[n] = d[n]; any = true; } });
    return any ? o : null;
  }
  function nbBtn(slot, leg, sub) {
    if (!slot || !slot[0]) return GHOST;
    var h = priceSlot(String(slot[0]), slot[1]);
    h = h.replace("<button ", '<button data-leg="' + nbEsc(leg) + '" ');
    if (sub != null) h = h.replace(/class="price([^"]*)"/, 'class="price$1 nbl2"').replace(/>([^<]*)<\/button>$/, "><small>" + sub + "</small><b>$1</b></button>");
    return h;
  }
  function nbBox(card) { return card._nbBox || {}; }
  function nbState(card) { return card._nbSt || "pre"; }
  /* a club's last five as dots under its record, the record's own length,
     newest on the right (Jose, Dec 31, 2026). Every finished game the season
     file and ESPN's scoreboard hold before this one, and this one the moment
     it is final; the record beside them then counts it too. A finished game
     the season file has not caught up with is read once off its own day. */
  var NBFORM = {};
  function nbL5(ab, id, kick, over) {
    var seen = {}, all = [], me = String(id), t = Date.parse(kick);
    var take = function (r) {
      var i = String(r.id), at = Date.parse(r.kick), mine = r.away.ab === ab ? r.away : r.home.ab === ab ? r.home : null;
      if (!mine || seen[i] || (i === me ? !over : !(at < t))) return;
      if (r.state !== "post") return;
      if (!r.away.win && !r.home.win) {
        var a = parseInt(r.away.score, 10), h = parseInt(r.home.score, 10);
        if (isNaN(a) || isNaN(h) || a === h) return;
        r = { away: { ab: r.away.ab, win: a > h }, home: { ab: r.home.ab, win: h > a } };
        mine = r.away.ab === ab ? r.away : r.home;
      }
      seen[i] = 1;
      all.push([at, mine.win ? "W" : "L"]);
    };
    Object.keys(NBA.rows).forEach(function (y) { (NBA.rows[y] || []).forEach(take); });
    var days = (NBA.store && NBA.store.days) || {};
    Object.keys(days).forEach(function (y) {
      days[y].forEach(function (r) {
        if (r[5][0] !== ab && r[6][0] !== ab) return;
        take(nbaStoreRow(r));
        var at = Date.parse(r[1]);
        if (!seen[r[0]] && String(r[0]) !== me && at < t && at < Date.now() - 3 * 3600000 && !NBA.at[y] && !NBFORM[y]) {
          NBFORM[y] = 1;
          nbaLoad(y, function () { document.querySelectorAll(".gcard--nba").forEach(nbForm); });
        }
      });
    });
    return all.sort(function (a, b) { return a[0] - b[0]; }).slice(-5).map(function (x) { return x[1]; });
  }
  function nbForm(card) {
    var G = nbG(card.dataset.nba) || {}, r = card._nbRow || {}, over = r.state === "post";
    ["l", "r"].forEach(function (w) {
      var el = card.querySelector(".grec--" + w), s = w === "l" ? "away" : "home", T = G[s] || {}, R = r[s] || {};
      if (!el) return;
      var rec = (over && R.rec) || T.rec || R.rec || "", ab = R.ab || T.ab, f = NBA.store && ab ? nbL5(ab, card.dataset.nba, card.dataset.kick, over) : [];
      if (!f.length && !over) f = (T.l5 || []).map(function (g) { return g.r; });
      var k = (rec || el.textContent) + "|" + f.join("");
      if (el._k === k) return;
      el._k = k;
      el.innerHTML = nbEsc(rec || el.textContent) + (f.length ? '<span class="gl5" role="img" aria-label="Last ' + f.length + ": " + f.join(" ") + '">' +
        f.map(function (x) { return '<i class="' + (x === "W" ? "w" : "l") + '"></i>'; }).join("") + "</span>" : "");
    });
  }
  /* a game's file came, or a newer one: its clubs' records, colors and the
     two moneylines; and once, the row of buttons over the middle */
  function nbSeatG(card) {
    var G = nbG(card.dataset.nba);
    if (G && card._nbG !== G) {
      card._nbG = G;
      ["l", "r"].forEach(function (w) {
        var side = card.querySelector(".gside--" + w), car = side && side.querySelector(".nbacar");
        if (car) car.remove();
        var T = G[w === "l" ? "away" : "home"] || {};
        if (T.color && side) side.style.setProperty("--hue", nbHue(T.color));
      });
      var ml = card.querySelectorAll(".nbml .gml");
      ["away", "home"].forEach(function (s, i) {
        var d = G.ml && G.ml[s];
        if (d && ml[i] && !ml[i].querySelector("button.price[data-oid='" + d[1] + "']")) ml[i].innerHTML = priceSlot(d[0], d[1]);
      });
    }
    nbForm(card);
    if (card._nbTop) return;
    card._nbTop = 1;
    var top = card.querySelector(".gtop");
    top.querySelector(".gtrend:not(.gstatsbtn)").addEventListener("click", function (e) { e.stopPropagation(); nbMore(card); });
    top.querySelector(".gstatsbtn").addEventListener("click", function (e) { e.stopPropagation(); nbStats(card); });
    top.querySelector(".gtix").addEventListener("click", function (e) { e.stopPropagation(); nbGame(card); });
  }
  /* a count as the board writes it: threes read made/attempted off ESPN's
     3PT ("2-6"), the attempts the made number's own size, dimmed; one too
     wide for the chip (10/14) shrinks whole (Jose, Dec 19, 2026); every
     other count, and a kept file with no attempts, is the number alone
     (Dec 18, 2026). One path for the card row and the sheet; the
     gold/green/red still read the made number. */
  function nbCount(b, k, v) {
    var n = v != null ? v : b ? +b[k] || 0 : null;
    if (n == null) return "";
    var a = k === "tpm" && b ? parseInt(b.tpa, 10) : NaN;
    if (isNaN(a)) return String(n);
    return '<span class="nma' + ((String(n) + a).length >= 4 ? " nma--long" : "") + '">' + n + '<small class="natt">/' + a + "</small></span>";
  }
  window.nbCount = nbCount;
  /* the bar chart: the game's numbers -- the clubs, then the two men on the card */
  function nbStats(card) {
    var G = nbG(card.dataset.nba);
    if (!G) return;
    var A = G.away || {}, H = G.home || {}, pl = { l: swMan(card, "l"), r: swMan(card, "r") }, wn = nbWhen(card.dataset.kick);
    var logo = function (t) { var im = card.querySelector(".gside--" + (t === A ? "l" : "r") + " img.glogo"); return im ? im.getAttribute("src") : ""; };
    var row = function (lbl, a, b) { return '<div class="sr"><span class="sv">' + a + '</span><span class="sl">' + lbl + '</span><span class="sv">' + b + "</span></div>"; };
    var f1 = function (p, k) { return p && typeof p[k] === "number" ? p[k].toFixed(1) : "—"; };
    var dd = function (p) { return p && typeof p.dd === "number" && typeof p.gp === "number" && p.gp ? p.dd + " of " + p.gp : "—"; };
    /* the same frosted sheet every other one on the board opens (nbSheet) */
    var title = nbEsc(String(A.name || A.ab).toUpperCase()) + " @ " + nbEsc(String(H.name || H.ab).toUpperCase());
    var body = '<div class="nbstats">' +
      '<div class="sh-head"><img src="' + logo(A) + '" alt=""><div><small>' + wn.wd + " " + wn.md + " · " + wn.hm + '</small></div><img src="' + logo(H) + '" alt=""></div>' +
      '<div class="sh-sec">TEAMS</div>' + row("RECORD", A.rec || "—", H.rec || "—") +
      row(nbEsc(A.ab) + " ROAD · " + nbEsc(H.ab) + " HOME", A.road || "—", H.home || "—") +
      (pl.l || pl.r ? '<div class="sh-sec">SEASON AVERAGES</div>' +
        '<div class="sr sr--p"><span class="sp">' + (pl.l ? nbThumb(pl.l, 32, "sf") + "<b>" + nbEsc(nbLast(pl.l).toUpperCase()) + "</b>" : "") + '</span><span class="sl"></span><span class="sp sp--r">' +
        (pl.r ? "<b>" + nbEsc(nbLast(pl.r).toUpperCase()) + "</b>" + nbThumb(pl.r, 32, "sf") : "") + "</span></div>" +
        row("PTS", f1(pl.l, "pts"), f1(pl.r, "pts")) + row("REB", f1(pl.l, "reb"), f1(pl.r, "reb")) + row("AST", f1(pl.l, "ast"), f1(pl.r, "ast")) +
        row("3PM", f1(pl.l, "tpm"), f1(pl.r, "tpm")) +
        row("DOUBLE-DOUBLES", dd(pl.l), dd(pl.r)) : "") +
      "</div>";
    nbSheet(card, "nbstatsheet", title, body);
  }
  /* a sheet hung on the card, so a price in it is the card's own leg */
  function nbSheet(card, cls, title, body) {
    var dl = card._nbSheets && card._nbSheets[cls];
    if (!dl) {
      dl = document.createElement("dialog");
      dl.className = "sheet gsheet " + cls;
      card._nbSheets = card._nbSheets || {};
      card._nbSheets[cls] = dl;
      card.appendChild(dl);
    }
    dl.innerHTML = '<div class="sheet__head"><button class="sheet__x" type="button" data-shut aria-label="Back"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">' +
      '<path d="M14.5 5.5L8 12l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' +
      '<h2 class="sheet__title">' + title + '</h2><span aria-hidden="true"></span></div><div class="sheet__scroll">' + body + "</div>";
    dl._card = card;
    if (typeof markSaved === "function") markSaved(dl);
    if (typeof openSheet === "function") openSheet(dl); else dl.showModal();
  }
  /* the green trend: DraftKings' own sheet for the two men on the card, the
     way a fight's opens (fightSheet's tabs, through tabSheet): H2H, each
     stat's ladder, then COMBOS, the NBA's DBL CHANCE -- two or three stats
     together, the double- and triple-double and the two men's points added
     up, each row wearing its stats' marks side by side. A tab with no price
     is not drawn. Once the game is over every price that paid turns green,
     the card's own .paid; a game whose prices were not kept shows each
     tab's numbers off the box score instead (Jose, Dec 16, 2026) */
  var NBSTATN = { pts: "POINTS", reb: "REBOUNDS", ast: "ASSISTS", tpm: "THREES", pr: "PTS + REB", pa: "PTS + AST", ra: "REB + AST", pra: "PTS + REB + AST" };
  var NBSTATL = { pts: "PTS", reb: "REB", ast: "AST", tpm: "3PM", pr: "PTS+REB", pa: "PTS+AST", ra: "REB+AST", pra: "PRA" };
  var NBPART = { pts: ["pts"], reb: ["reb"], ast: ["ast"], tpm: ["tpm"], pr: ["pts", "reb"], pa: ["pts", "ast"], ra: ["reb", "ast"], pra: ["pts", "reb", "ast"] };
  function nbAvg(p, k) {
    var parts = NBPART[k] || [k], s = 0;
    for (var i = 0; i < parts.length; i++) { if (!p || typeof p[parts[i]] !== "number") return null; s += p[parts[i]]; }
    return s;
  }
  /* his count in this game for a market, off the box score: null before
     the tip or when the box does not have him */
  function nbGot(card, p, k) {
    var b = p && nbBox(card)[p.id];
    if (!b) return null;
    if (k === "dd" || k === "td") {
      var n = ["pts", "reb", "ast"].filter(function (x) { return (+b[x] || 0) >= 10; }).length;
      return n >= (k === "dd" ? 2 : 3) ? 1 : 0;
    }
    return (NBPART[k] || [k]).reduce(function (s, x) { return s + (+b[x] || 0); }, 0);
  }
  function nbRungs(p, k) {
    var d = nbDk(p, k);
    if (!p || !d) return [];
    /* every rung DraftKings posted, not three around his average (Jose,
       Dec 16, 2026, 5:04 PM) */
    return Object.keys(d).map(Number).filter(function (v) { return d[String(v)] && d[String(v)][0]; }).sort(function (a, b) { return a - b; });
  }
  function nbIcons(k) { return (NBPART[k] || [k]).map(function (x) { return NBICO[x]; }).join(""); }
  var NBVS = '<svg viewBox="0 0 26 22" aria-hidden="true" style="width:22px;height:18px;color:#fff"><use href="#vs"></use></svg>';
  /* the market tabs, built once for the ticket (gamePage), which holds
     every NBA price now; the green arrow is the win probability (Jose,
     Dec 16, 2026, 3:33 PM) */
  function nbPanes(card) {
    var L = swMan(card, "l"), R = swMan(card, "r"), G = nbG(card.dataset.nba) || {};
    if (!L && !R) return [];
    var over = nbState(card) === "post";
    var ln = function (p) { return p ? nbEsc(nbLast(p).toUpperCase()) : ""; };
    var head = function (a, b, mid) { return '<div class="mktrow mktrow--head"><span>' + a + "</span><span>" + (mid || "") + "</span><span>" + b + "</span></div>"; };
    var lab = function (t, ic) { return '<span class="mktlab">' + (ic ? '<span class="mktmk">' + ic + "</span>" : "") + t + "</span>"; };
    var row = function (x, mid, y) { return '<div class="mktrow">' + x + mid + y + "</div>"; };
    var faces = head((L ? nbThumb(L, 30, "nbmface") : "") + ln(L), ln(R) + (R ? nbThumb(R, 30, "nbmface") : ""));
    /* a price, and once it is over whether it paid */
    var btn = function (slot, leg, sub, hit) {
      var h = nbBtn(slot, leg, sub);
      return over && hit != null && h !== GHOST ? h.replace(/class="price/, 'class="price' + (hit ? " paid won" : "")) : h;
    };
    /* a number off the box score, where no price was kept */
    var num = function (v, win) { return '<span class="nbres' + (win ? " nbres--hit" : "") + '">' + (v == null ? "—" : v) + "</span>"; };
    var gL = function (k) { return nbGot(card, L, k); }, gR = function (k) { return nbGot(card, R, k); };
    var panes = [], m = "";
    /* H2H: every head to head DraftKings posts for the pair. A pair with a side the board does not draw
       (priceHidden) is left out whole: one man of a head to head is not a row */
    var h2hHid = function (a, b) { return priceHidden("nba", "h2h", null, [a.odds, a.sel]) || priceHidden("nba", "h2h", null, [b.odds, b.sel]); };
    var by = {};
    (G.h2h || []).forEach(function (h) { (by[h.m] = by[h.m] || []).push(h); });
    var H2HK = { "POINTS": "pts", "REBOUNDS": "reb", "ASSISTS": "ast", "THREE POINTERS": "tpm", "THREES": "tpm" };
    Object.keys(by).forEach(function (id) {
      var g = by[id], a = L && g.filter(function (h) { return h.pid === L.id; })[0], b = R && g.filter(function (h) { return h.pid === R.id; })[0];
      /* no spreads, ever: H2H only (Jose, Dec 16, 2026) */
      if (!a || !b || /Spread/i.test(a.type) || h2hHid(a, b)) return;
      var what = a.type.replace(/^Most /, "").replace(/ H2H.*$/, "").toUpperCase(), k = H2HK[what];
      var x = k ? gL(k) : null, y = k ? gR(k) : null;
      m += row(btn([a.odds, a.sel], nbLast(L) + " " + what + " H2H", null, x != null && y != null ? x > y : null), lab(what, NBVS),
               btn([b.odds, b.sel], nbLast(R) + " " + what + " H2H", null, x != null && y != null ? y > x : null));
    });
    /* and every other pair the book posts in this game, under its own two names, so the tab is there
       whichever two men the card shows (Dec 22, 2026: the tab was drawn only when the two faces up had
       a head to head with each other, and a game with H2H prices showed no H2H tab) */
    var all = {}, oth = {}, ord = [];
    ((G.players || {}).away || []).concat(L || []).forEach(function (p) { all[p.id] = [p, 0]; });
    ((G.players || {}).home || []).concat(R || []).forEach(function (p) { all[p.id] = [p, 1]; });
    Object.keys(by).forEach(function (id) {
      var g = by[id].filter(function (h) { return all[h.pid]; });
      var a = g.filter(function (h) { return all[h.pid][1] === 0; })[0], b = g.filter(function (h) { return all[h.pid][1] === 1; })[0];
      if (!a || !b) { a = g[0]; b = g[1]; }
      if (!a || !b || /Spread/i.test(a.type) || (L && R && a.pid === L.id && b.pid === R.id) || h2hHid(a, b)) return;
      var A = all[a.pid][0], B = all[b.pid][0], pk = a.pid + "|" + b.pid;
      if (!oth[pk]) { oth[pk] = { A: A, B: B, m: "" }; ord.push(pk); }
      var what = a.type.replace(/^Most /, "").replace(/ H2H.*$/, "").toUpperCase(), k = H2HK[what];
      var x = k ? nbGot(card, A, k) : null, y = k ? nbGot(card, B, k) : null;
      oth[pk].m += row(btn([a.odds, a.sel], nbLast(A) + " " + what + " H2H", null, x != null && y != null ? x > y : null), lab(what, NBVS),
                       btn([b.odds, b.sel], nbLast(B) + " " + what + " H2H", null, x != null && y != null ? y > x : null));
    });
    var om = ord.map(function (pk) {
      var o = oth[pk];
      return head(nbThumb(o.A, 30, "nbmface") + ln(o.A), ln(o.B) + nbThumb(o.B, 30, "nbmface")) + o.m;
    }).join("");
    if (m || om) panes.push(["H2H", '<div class="mkt">' + (m ? faces + m : "") + om + "</div>"]);
    /* a ladder, three rungs around his own average */
    var ladder = function (k, icon) {
      var A = nbRungs(L, k), B = nbRungs(R, k), out = "";
      if (!A.length && !B.length) return "";
      var av = function (p, has) { var v = has ? nbAvg(p, k) : null; return v == null ? "" : v.toFixed(1) + " AVG"; };
      out += head(av(L, A.length), av(R, B.length), NBSTATN[k]);
      /* one row a rung: the two men's rungs lined up by the number, so every
         row's mark carries its number the way the card's rows do, and a man
         the book has no price for at that rung gets the empty slot (Jose,
         Dec 16, 2026, 5:03 PM: "13+ vs 15+" left bare basketballs) */
      var at = {};
      A.concat(B).forEach(function (v) { at[v] = 1; });
      Object.keys(at).map(Number).sort(function (a, b) { return a - b; }).forEach(function (v) {
        var a = A.indexOf(v) >= 0, b = B.indexOf(v) >= 0;
        out += row(a ? btn(nbDk(L, k, v), nbLast(L) + " " + v + "+ " + NBSTATL[k], v + "+", gL(k) == null ? null : gL(k) >= v) : GHOST,
                   icon ? lab(v + "+", icon) : lab("", window.rungIco(k, v)),
                   b ? btn(nbDk(R, k, v), nbLast(R) + " " + v + "+ " + NBSTATL[k], v + "+", gR(k) == null ? null : gR(k) >= v) : GHOST);
      });
      return out;
    };
    var NBTAB = { pts: "POINTS", reb: "REBOUNDS", ast: "ASSISTS", tpm: "THREES" };
    ["pts", "reb", "ast", "tpm"].forEach(function (k) {
      var ms = ladder(k);
      if (ms) panes.push([NBTAB[k], '<div class="mkt nbms">' + ms + "</div>"]);
    });
    /* COMBOS: PTS+REB, PTS+AST, REB+AST, PTS+REB+AST, the double- and
       triple-double, and the two men's points together */
    var cm = "";
    ["pr", "pa", "ra", "pra"].forEach(function (k) { cm += ladder(k, nbIcons(k)); });
    var dt = "";
    ["dd", "td"].forEach(function (k) {
      var nm = k === "dd" ? "DOUBLE-DOUBLE" : "TRIPLE-DOUBLE";
      if (nbDk(L, k) || nbDk(R, k)) dt += row(btn(nbDk(L, k), L && nbLast(L) + " " + nm, null, gL(k) == null ? null : gL(k) === 1), lab(nm, NBICO[k]),
                                               btn(nbDk(R, k), R && nbLast(R) + " " + nm, null, gR(k) == null ? null : gR(k) === 1));
    });
    if (dt) cm += head("", "", "DOUBLE &amp; TRIPLE") + dt;
    var both = L && R && (G.combo || []).filter(function (c) { return c.k === "pts" && ((c.a === L.id && c.b === R.id) || (c.a === R.id && c.b === L.id)); })[0];
    if (both) {
      var sum = nbAvg(L, "pts") != null && nbAvg(R, "pts") != null ? nbAvg(L, "pts") + nbAvg(R, "pts") : null;
      var lines = Object.keys(both.ln).map(Number).filter(function (v) { return !priceHidden("nba", "tog", v, both.ln[String(v)]); }).sort(function (a, b) { return a - b; }), at = 0;
      if (sum != null) for (var j = 0; j < lines.length; j++) if (lines[j] < sum) at = j;
      var got = gL("pts") != null && gR("pts") != null ? gL("pts") + gR("pts") : null;
      cm += head("", sum == null ? "" : sum.toFixed(1) + " AVG", ln(L) + " + " + ln(R) + " POINTS");
      lines.slice(at, at + 3).forEach(function (v) {
        /* drawn like every other rung: the mark and the line in the middle,
           the one combined price on the right at its normal size, nothing on
           the left (Jose, Dec 16, 2026, 7:01 PM: "40+ TOGETHER" ran into a
           wide off-center box) */
        cm += row('<span class="mktnone"></span>', lab(v + "+", NBICO.pts + NBICO.pts),
          btn(both.ln[String(v)], nbLast(L) + " + " + nbLast(R) + " " + v + "+ PTS", v + "+", got == null ? null : got >= v));
      });
    }
    if (cm) panes.push(["COMBOS", '<div class="mkt nbms">' + cm + "</div>"]);
    /* over, and no price kept: each tab's numbers off the box score */
    if (!panes.length && over && (gL("pts") != null || gR("pts") != null)) {
      var res = function (k, mk, nm) {
        var x = gL(k), y = gR(k), bx = nbBox(card);
        var sh = function (p, v) { return v == null || k !== "tpm" ? v : nbCount(bx[p.id], k, v); };
        return row(num(sh(L, x), x != null && y != null && x > y), lab(nm || "", mk), num(sh(R, y), x != null && y != null && y > x));
      };
      panes.push(["H2H", '<div class="mkt">' + faces + ["pts", "reb", "ast", "tpm"].map(function (k) { return res(k, NBVS, NBSTATN[k]); }).join("") + "</div>"]);
      ["pts", "reb", "ast", "tpm"].forEach(function (k) {
        panes.push([NBTAB[k], '<div class="mkt nbms">' + faces + res(k, NBICO[k], NBSTATL[k]) + "</div>"]);
      });
      var yn = function (k) { var x = gL(k), y = gR(k); return row(num(x == null ? null : x ? "YES" : "NO", x === 1), lab(k === "dd" ? "DOUBLE-DOUBLE" : "TRIPLE-DOUBLE", NBICO[k]), num(y == null ? null : y ? "YES" : "NO", y === 1)); };
      var tog = gL("pts") != null && gR("pts") != null ? gL("pts") + gR("pts") : null;
      panes.push(["COMBOS", '<div class="mkt nbms">' + faces + ["pr", "pa", "ra", "pra"].map(function (k) { return res(k, nbIcons(k), NBSTATL[k]); }).join("") +
        yn("dd") + yn("td") + '<div class="mktrow mktrow--one">' + lab("POINTS TOGETHER", NBICO.pts + NBICO.pts) + num(tog) + "</div></div>"]);
    }
    return panes;
  }
  window.nbPanes = nbPanes;
  /* the green arrow: ESPN's win probability, drawn by the chart the football
     sheets use (chartFor, then wpShow -- the curve once the ball is up,
     ESPN's pregame projection before -- and wireRead for the finger), read
     again every thirty seconds while the game is on and the sheet is open
     (Jose, Dec 16, 2026, 4:35 PM). The curve is placed by the game clock, so
     a game at the half fills half the chart; the two men on the card ride it
     (nbMarks) and whatever he placed on the card sits on top (swSheet), the
     football sheet's own chip (Jose, Dec 16, 2026, 8:46 PM; nba-mock-v11) */
  /* a play's place in the game, in seconds from the tip: four quarters of
     twelve minutes, then five-minute overtimes. ESPN writes the clock "4:05"
     and, under a minute, "45.3" */
  function nbSec(p) {
    var per = +((p.period || {}).number) || 1, cl = String((p.clock || {}).displayValue || "");
    var m = /^(\d+):(\d\d)/.exec(cl), left = m ? +m[1] * 60 + +m[2] : (parseFloat(cl) || 0);
    var len = per <= 4 ? 720 : 300;
    return (per <= 4 ? (per - 1) * 720 : 2880 + (per - 5) * 300) + Math.max(0, len - left);
  }
  /* each stat's lane, from the line outward */
  var NBLANE = ["pts", "tpm", "reb", "ast"], NBTIER = 20, NBGAP = 16;
  /* the two men's plays on the chart: the left man's above the line, the
     right man's mirrored below it, each stat in its own lane (points nearest
     the line, then threes, rebounds, assists). Plays seconds apart stack
     like an exponent, each one a step up and to the right, never a count
     (Jose, Dec 16, 2026, 8:47 PM). Free throws are left to the curve. */
  function nbMarks(dl, d, at, total, men, cols) {
    var svg = dl.querySelector(".wpx > svg"), W = (svg && svg.getBoundingClientRect().width) || 300;
    var top = dl.querySelector(".nbmarks.wpmarks--top"), bot = dl.querySelector(".nbmarks.wpmarks--bot");
    if (!svg || !top || !bot) return;
    var ev = [];
    (d.plays || []).forEach(function (p) {
      var s = at[p.id], ty = (p.type || {}).text || "";
      var who = (p.participants || []).map(function (x) { return String((x.athlete || {}).id || ""); });
      if (s == null || !who[0]) return;
      if (p.scoringPlay && !/free throw/i.test(ty)) {
        ev.push({ a: who[0], k: +p.scoreValue === 3 ? "tpm" : "pts", s: s, p: p });
        if (who[1] && /assist/i.test(p.text || "")) ev.push({ a: who[1], k: "ast", s: s, p: p });
      } else if (/rebound/i.test(ty)) ev.push({ a: who[0], k: "reb", s: s, p: p });
    });
    [[men.l, top, cols[0], true], [men.r, bot, cols[1], false]].forEach(function (S) {
      var host = S[1];
      host.innerHTML = "";
      host.style.height = (NBLANE.length * NBTIER) + "px";
      if (!S[0]) return;
      var groups = [];
      NBLANE.forEach(function (k, t) {
        var last = null;
        ev.filter(function (e) { return e.a === String(S[0].id) && e.k === k; })
          .sort(function (x, y) { return x.s - y.s; })
          .forEach(function (e) {
            var px = e.s / total * W;
            if (last && px - last.px < NBGAP) last.e.push(e);
            else groups.push(last = { t: t, k: k, px: px, x: e.s / total * 300, e: [e] });
          });
      });
      groups.forEach(function (g) {
        var m = document.createElement("i"), row = S[3] ? NBLANE.length - 1 - g.t : g.t;
        m.className = "nbmk nbmk--" + g.k;
        m.style.left = (g.x / 3) + "%";
        m.style.top = (row * NBTIER + 3) + "px";
        m.style.color = S[2];
        var ex = "";
        for (var j = 1; j < g.e.length; j++) ex += '<b class="nbx" style="left:' + (j * 7) + "px;top:" + (-j * 6) + 'px"><i class="nbg nbg--' + g.k + '"></i></b>';
        m.innerHTML = '<i class="nbg nbg--' + g.k + '"></i>' + ex + '<u style="height:' + (g.t * NBTIER + 3) + 'px"></u>';
        m.title = g.e.map(function (e) { return "Q" + ((e.p.period || {}).number || "") + " " + ((e.p.clock || {}).displayValue || "") + " " + (e.p.text || ""); }).join("\n");
        host.appendChild(m);
      });
    });
  }
  function nbMore(card) {
    var G = nbG(card.dataset.nba) || {}, A = G.away || {}, H = G.home || {};
    var id = card.dataset.nba;
    var a = A.ab || "", h = H.ab || "";
    nbSheet(card, "nbawp", nbEsc(a) + " v " + nbEsc(h),
      chartFor(nbEsc(a), nbEsc(h), "nba"));
    var dl = card._nbSheets.nbawp, wpx = dl.querySelector(".wpx");
    wpx.insertAdjacentHTML("afterbegin", '<div class="wpmarks wpmarks--top nbmarks"></div>');
    wpx.insertAdjacentHTML("beforeend", '<div class="wpmarks wpmarks--bot nbmarks"></div>');
    wpx.insertAdjacentHTML("afterend", '<div class="wpqs">' + [1, 2, 3, 4].map(function (q) { return '<span style="left:' + (q * 25 - 12.5) + '%">Q' + q + "</span>"; }).join("") + "</div>");
    var cols = [].map.call(dl.querySelectorAll(".wpteam"), function (x) { return x.style.color; });
    dl.style.setProperty("--lc", cols[0] || "#8e8e93"); dl.style.setProperty("--rc", cols[1] || "#8e8e93");
    swSheet(card, true);
    var look = function () {
      if (!dl.open && dl._wpAt) return;
      dl._wpAt = Date.now();
      gameFeed(id, "nba").then(function (d) {
        if (!d) return;
        var at = {}, per = 4, prev = 0;
        (d.plays || []).forEach(function (p) { at[p.id] = nbSec(p); per = Math.max(per, +((p.period || {}).number) || 0); });
        var total = 2880 + (per - 4) * 300;
        var xAt = function (p) { var s = at[p.playId]; if (s != null) prev = s; return prev / total * 300; };
        /* the quarter lines where the quarters end, overtime or not */
        [].forEach.call(dl.querySelectorAll(".wpx line.wpq"), function (ln, k) { var x = ((k + 1) * 720 / total * 300).toFixed(1); ln.setAttribute("x1", x); ln.setAttribute("x2", x); });
        [].forEach.call(dl.querySelectorAll(".wpqs span"), function (sp, k) { sp.style.left = ((k * 720 + 360) / total * 100) + "%"; });
        var pct = wpShow(dl, d, false, xAt);
        if (pct != null) dl._last = pct;
        var byId = {};
        (d.plays || []).forEach(function (p) { byId[p.id] = p; });
        prev = 0;
        dl._wp = (d.winprobability || []).map(function (w) {
          var p = byId[w.playId] || {}, l = (1 - w.homeWinPercentage) * 100;
          return { x: xAt(w), y: 110 - l * 1.1, l: l, q: (p.period || {}).number, c: (p.clock || {}).displayValue || "",
                   d: p.awayScore != null ? a + " " + p.awayScore + "–" + p.homeScore + " " + h : "", t: (p.text || "").slice(0, 120) };
        });
        if (dl._wp.length > 1) {
          wireRead(dl);
          var pp = dl.querySelector(".wpplay");
          if (pp && pp.parentNode.lastElementChild !== pp) pp.parentNode.appendChild(pp);
        }
        nbMarks(dl, d, at, total, swShow(card), cols);
        swSheet(card);
        var st = (((((d.header || {}).competitions) || [{}])[0] || {}).status || {}).type || {};
        if (st.state === "in") { clearTimeout(dl._wpT); dl._wpT = setTimeout(look, 30000); }
      }).catch(function () {});
    };
    dl._wpAt = 0;
    look();
  }
  /* the ticket: the shared game page (gamePage), the same one every sport opens */
  function nbGame(card) { gamePage(card); }
  /* every man the book prices on either club, each with the card's four
     lines: the ticket's lower half */
  function nbMenRows(card) {
    var G = nbG(card.dataset.nba) || {}, A = G.away || {}, H = G.home || {};
    var men = function (s, T) {
      return ((G.players || {})[s] || []).map(function (p) {
        return '<div class="mktrow nbgrow"><span class="nbgman">' + nbThumb(p, 30, "nbmface") + "<b>" + nbEsc(nbLast(p).toUpperCase()) + "</b><small>" + nbEsc(T.ab) + " · " + nbEsc(p.pos) + "</small></span>" +
          '<span class="nbgcells">' + NBROWS.map(function (R) {
            var got = nbGot(card, p, R[0]), h = nbBtn(nbDk(p, R[0], R[1]), nbLast(p) + " " + R[1] + "+ " + R[2], R[1] + "+ " + R[2]);
            if (nbState(card) === "post" && got != null && got >= R[1]) h = h.replace(/class="price/, 'class="price paid won');
            return '<span class="nbgc">' + h + "</span>";
          }).join("") + "</span></div>";
      }).join("");
    };
    var a = men("away", A), h = men("home", H);
    return (a ? '<div class="xphd">' + nbEsc(String(A.full || A.ab).toUpperCase()) + "</div>" + a : "") +
      (h ? '<div class="xphd">' + nbEsc(String(H.full || H.ab).toUpperCase()) + "</div>" + h : "");
  }
  window.nbMenRows = nbMenRows;
  window.nbMlBtn = function (card, i, ab) {
    var b = card.querySelectorAll(".nbml .gml button.price")[i];
    return b ? '<button class="price" type="button" data-oid="' + (b.dataset.oid || "") + '" data-odds="' + (b.dataset.odds || "") + '" data-leg="' + nbEsc(ab) + ' ML">' + b.textContent + "</button>" : GHOST;
  };
  window.nbClubs = function (card) { var G = nbG(card.dataset.nba) || {}; return [G.away || {}, G.home || {}]; };
  /* live and final: each man's points, threes, rebounds and assists off
     ESPN's box score, read with the scoreboard while it is on and once
     after it is over */
  var NBBOX = {};
  /* a dot beside his name while he is on the floor: the box score's own word,
     and only while the game is on (Jose, Dec 29, 2026) */
  function nbOn(card, p) {
    var b = p && card._nbSt === "in" && (nbBox(card) || {})[p.id];
    return b && b.on ? '<i class="nbon" aria-label="On the court"></i>' : "";
  }
  function nbBoxRead(card, r) {
    var id = r.id, k = NBBOX[id] || (NBBOX[id] = { at: 0, done: false });
    if (k.busy || k.done || Date.now() - k.at < 25000) return;
    k.busy = true; k.at = Date.now();
    fetch("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=" + id, { cache: "no-store" })
      .then(function (x) { return x.ok ? x.json() : null; })
      .then(function (j) {
        k.busy = false;
        if (!j) return;
        var out = {}, ha = {};
        ((((j.header || {}).competitions || [])[0] || {}).competitors || []).forEach(function (c) { ha[String((c.team || {}).id)] = c.homeAway; });
        ((j.boxscore || {}).players || []).forEach(function (t) {
          var sd = ha[String((t.team || {}).id)] || "";
          ((t.statistics || [])[0] || {}).athletes && t.statistics[0].athletes.forEach(function (a) {
            var L = t.statistics[0].labels || t.statistics[0].names || [], s = a.stats || [];
            var g = function (n) { var i = L.indexOf(n); return i < 0 ? 0 : s[i]; };
            if (!s.length) return;
            out[String((a.athlete || {}).id)] = { pts: +g("PTS") || 0, reb: +g("REB") || 0, ast: +g("AST") || 0, tpm: parseInt(String(g("3PT")).split("-")[0], 10) || 0, tpa: parseInt(String(g("3PT")).split("-")[1], 10),
              s: sd, st: a.starter ? 1 : 0, on: a.active ? 1 : 0, n: (a.athlete || {}).displayName || "", p: (((a.athlete || {}).position) || {}).abbreviation || "", min: parseInt(g("MIN"), 10) || 0 };
          });
        });
        if (k.done) return;        /* the kept file answered first */
        k.box = out;
        if (r.state === "post") k.done = true;
        if (NBFIN[id]) NBFIN[id].g = null;
        card._nbBox = out;
        swPaint(card);
      }).catch(function () { k.busy = false; });
  }
  function nbLive(card, r) {
    card._nbSt = r.state;
    card._nbRow = r;
    nbForm(card);
    var sc = card.querySelectorAll(".nbml .nbn--sc"), per = card.querySelector(".nbml .nbper");
    if (sc.length === 2) { sc[0].textContent = r.away.score != null ? r.away.score : ""; sc[1].textContent = r.home.score != null ? r.home.score : ""; }
    if (per) per.textContent = r.state === "post" ? "FINAL" : r.state === "in" ? String(r.detail || "").replace(/ - /, " ").replace(/^Halftime$/i, "HALF").toUpperCase() : "";
    /* what the football card's score row reads (stateV3) */
    if (r.away.score != null) card.dataset.ls = r.away.score;
    if (r.home.score != null) card.dataset.rs = r.home.score;
    card.dataset.clk = r.state === "in" ? String(r.detail || "") : (r.state === "post" ? "FINAL" : "");
    if (r.state === "post") { card.classList.add("done"); card.dataset.settled = "1"; }
    if (r.state === "post") nbFinLoad(card, String(r.id));
    var top = card.querySelector(".gtop"), lv = top && top.querySelector(".glive");
    if (top && r.state === "in" && !lv) top.insertAdjacentHTML("afterbegin", '<img class="glive" src="ico/live-white.svg" alt="Live" width="34" height="34">');
    if (lv && r.state !== "in") lv.remove();
    if (top) { var wt = card.querySelector(".gwatch"); if (wt && wt.parentNode !== top) top.insertBefore(wt, top.firstChild); }
    if (r.state !== "pre") {
      var tl = card.querySelector(".nbtitle");
      /* live and final, the score and the clock between it stand in the
         moneyline's row, the football card's own score row (stateV3) */
      if (tl) tl.hidden = true;
      if (NBBOX[r.id] && NBBOX[r.id].box) card._nbBox = NBBOX[r.id].box;
      nbBoxRead(card, r);
    }
    swDress(card);
  }
  /* a card built late (scrolled into view after the day was painted) is
     dressed as it is added, by paintCard */
  /* ---- the football card's other men (Jose, Dec 27, 2026) ----
     The card opens on the two passers, exactly as it always has. Each side
     swipes on its own, the way the NBA card does: the passer, then every
     back, every receiver, every tight end the book prices, and round again;
     the other side does not move. The men and DraftKings' prices on them are
     site/nfl_cards.json (build/nfl_cards.py, with the prices on the sweep).
     The two passers together are the passer face, untouched. Any other two
     get the rows their positions need between them, in one order (nfRows):
     PTD, passing yards, carries, rushing yards, receptions, receiving yards,
     the touchdown. Each price is the man's own main line, the rung nearest
     even money (a passer's PTD is 2+), or the one he has placed; the mark
     carries no number, the slip says the line. Carries and passing yards are
     counts only, never a price, and have no row before the game. A stat a
     man cannot have is a dash; once it is on, one he could have and has not
     is 0. The card opens on the man he has a leg on, each side by itself, a
     side with none showing the other man's position. College runs the same
     path when its file has the game. Nothing is built for a card until it is
     swiped or followed. */
  var NFC = null, NFCAT = 0;
  function nfFoot(card) { return !!card && !!card.dataset && !!card.dataset.espn && (card.dataset.lg === "nfl" || card.dataset.lg === "college-football"); }
  function nfcLoad() {
    if (NFCAT && Date.now() - NFCAT < 240000) return;
    NFCAT = Date.now();
    fetch("nfl_cards.json?t=" + Math.floor(Date.now() / 60000), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || !j.games) return;
        var fresh = !NFC || NFC.at !== j.at;
        NFC = j;
        if (fresh) { SWMV++; if (typeof dkGold === "function") dkGold(); swEach(function (c) { if (c.dataset.espn) swDress(c); }); }
      }).catch(function () { NFCAT = 0; });
  }
  nfcLoad();
  /* read again only while a game it holds is still to kick: a price cannot
     move after that */
  setInterval(function () {
    if (document.hidden || !(sport === "nfl" || sport === "all" || sport === "cfb")) return;
    var g = (NFC && NFC.games) || {};
    if (!NFC || Object.keys(g).some(function (id) { return Date.parse(g[id].k) > Date.now(); })) nfcLoad();
  }, 300000);
  /* a game's row in the schedule, by its ESPN id. The rows are changed where
     they stand, so the index is made again only when a schedule is */
  var NFROW = { a: null, b: null, n: 0, by: {} };
  function nfRowOf(id) {
    if (NFROW.a !== SCHED || NFROW.b !== CFB || NFROW.n !== SCHED.length + CFB.length) {
      NFROW = { a: SCHED, b: CFB, n: SCHED.length + CFB.length, by: {} };
      SCHED.concat(CFB).forEach(function (x) { if (!NFROW.by[x[1]]) NFROW.by[x[1]] = x; });
    }
    return NFROW.by[String(id)] || null;
  }
  function nfG(id) {
    var g = NFC && NFC.games && NFC.games[String(id)];
    if (!g || !g.men) return null;
    if (!g._k) {
      g._k = 1;
      var row = nfRowOf(id), lg = row && CFB.indexOf(row) >= 0 ? "cfb" : "nfl";
      Object.keys(g.men).forEach(function (k) { var p = g.men[k]; p.id = k; p._g = String(id); p._lg = lg; p._c = (row || [])[3 + p.s] || ""; });
    }
    return g;
  }
  window.nfGame = nfG;
  function nfLast(p) {
    if (p && p.p === "DST") return (p._c || String(p.n).split(" ")[0]) + " D/ST";
    var bits = String((p && p.n) || "").replace(/ (Jr|Sr)\.?$|\s+(II|III|IV|V)$/, "").split(" ");
    return bits.length > 1 ? bits.slice(1).join(" ") : bits[0];
  }
  window.nfLast = nfLast;
  /* where a man plays, as the card groups him */
  function nfPos(p) { return p && (p.p === "FB" || p.p === "HB") ? "RB" : (p && p.p) || ""; }
  /* the side of the game a side of the card is: 0 away, 1 home */
  function nfSd(card, w) { return (w === "l") === (card.dataset.lhome === "1") ? 1 : 0; }
  /* the board's own price for a card's passer: his passing touchdowns and
     his own touchdown are PROPS', the ones every other part of the page
     reads. Nothing where the game is another passer's */
  function nfQbSlot(gid, pid, k, n) {
    var pr = (typeof PROPS === "object" && PROPS && PROPS[gid]) || {}, g = nfRowOf(gid);
    var s = !g ? -1 : String(g[6]) === String(pid) ? 0 : String(g[8]) === String(pid) ? 1 : -1;
    var d = s < 0 ? null : k === "h2h" ? (pr.h2h || [])[s] : ((pr[k] || [])[s] || [])[n - 1];
    return d && d[0] ? d : null;
  }
  /* the passer on a side now (qbNow can move him), as one of its men */
  function nfQb(card, w) {
    var gid = String(card.dataset.espn), G = nfG(gid), id = String(card.dataset[w + "qbid"] || ""), s = nfSd(card, w), m = (G && G.men[id]) || {};
    var q = Object.assign({}, m, { id: id, n: card.dataset[w + "qb"] || m.n || "", p: "QB", s: s, _g: gid, _lg: card.dataset.lg === "nfl" ? "nfl" : "cfb", ptd: {} });
    if (!q._c) q._c = ((card.querySelector(".gside--" + w + " .gabbr") || {}).textContent || "").trim();
    [1, 2, 3, 4].forEach(function (n) { var d = nfQbSlot(gid, id, "ptd", n); if (d) q.ptd[n] = d; });
    q.atd = nfQbSlot(gid, id, "atd", 1) || m.atd;
    q.ml = Object.assign({}, m.ml, { ptd: 2 });
    return q;
  }
  /* the men a side swipes through, its passer first. A man ruled out since is
     among them only while he has a leg on him, after his position's others,
     marked OUT, so the leg still has a card to stand on */
  function nfMen(card, w) {
    var G = nfG(card.dataset.espn);
    if (!G) return [nfQb(card, w)];
    swLegs(null);
    var s = nfSd(card, w), K = (card._nfS = card._nfS || {})[w];
    if (!K || K.g !== G || K.n !== SWMV) {
      var L = (G.sl || []).map(function (x) { return G.men[x[1 + s]]; }).filter(Boolean), held = {};
      L.forEach(function (p) { held[p.id] = 1; });
      Object.keys(G.men).forEach(function (k) {
        var p = G.men[k], pos = nfPos(p);
        if (held[k] || p.s !== s || !/^(RB|WR|TE)$/.test(pos) || !swMine(p)) return;
        for (var i = L.length; i > 0 && nfPos(L[i - 1]) !== pos; i--) {}
        L.splice(i || L.length, 0, p);
      });
      K = card._nfS[w] = { g: G, n: SWMV, L: L };
    }
    var q = nfQb(card, w);
    return [q].concat(K.L.filter(function (p) { return p.id !== q.id; }));
  }
  var NFLEGK = { ptd: "PTD", rush: "RUSH YDS", rec: "REC", recy: "REC YDS" };
  var NFMKT = { ptd: / Passing Touchdowns$/i, rush: /[^+] Rushing Yards$/i, rec: / Receptions$/i, recy: /[^+] Receiving Yards$/i };
  /* which market and rung a leg of his is, read off the words it carries */
  function nfLegAt(lg) {
    var lab = String(lg.label || ""), mk = String(lg.market || "");
    if (/ ATD$/.test(lab) || /Anytime Touchdown/i.test(mk)) return / [2-9]\+ ATD$/.test(lab) ? null : ["atd", 1];
    var m = / (\d+)\+ ([A-Z ]+)$/.exec(lab), k = null;
    Object.keys(NFLEGK).forEach(function (x) { if ((m && m[2] === NFLEGK[x]) || (!m && NFMKT[x].test(mk))) k = x; });
    var n = m ? +m[1] : parseInt(lg.pick, 10);
    return k && !isNaN(n) ? [k, n] : null;
  }
  /* the board's own price for one of his legs (swPriceId) */
  function nfPriceId(lg) {
    var G = lg && lg.pid && nfG(lg.g), p = G && G.men[String(lg.pid)], a = p && nfLegAt(lg);
    if (lg && lg.pid && !a) { a = nfLegAt(lg); if (!a || !/^(ptd|atd)$/.test(a[0])) a = null; }
    var q = a && /^(ptd|atd)$/.test(a[0]) && nfQbSlot(String(lg.g), String(lg.pid), a[0], a[1]);
    if (q) return q[1] || "";
    if (a) return p ? ((a[0] === "atd" ? p.atd : (p[a[0]] || {})[a[1]]) || [])[1] || "" : "";
    var k = p && / - (Passing|Rushing|Receiving) Yards Moneyline$/i.exec(String(lg.market || ""));
    if (!k) return "";
    k = { passing: "pass", rushing: "rush", receiving: "recy" }[k[1].toLowerCase()];
    var h = (G.h2h || []).filter(function (x) { return x[0] === k && (x[1] === p.id || x[2] === p.id); })[0];
    return h ? h[h[1] === p.id ? 3 : 4][1] : "";
  }
  window.swSlot = swSlot;
  /* what a price of his is, in the book's own words, written on the button
     so the slip keeps it: the market, the pick, his ESPN id, his club, and
     in a head to head the other man (o). Everything that settles or tracks
     a leg reads those words */
  var NFMK = { atd: "Anytime Touchdown Scorer", rush: "Rushing Yards", rec: "Receptions", recy: "Receiving Yards", ptd: "Passing Touchdowns", pass: "Passing Yards" };
  function nfMeta(h, p, k, n, o) {
    if (!p || !p.n || h.indexOf("<button ") < 0) return h;
    var id = function (x) { return /^\d+$/.test(String(x.id || "")) ? x.id : ""; };
    /* the book names the home man first */
    var mk = o ? (p.s ? p.n + " v " + o.n : o.n + " v " + p.n) + " - " + NFMK[k] + " Moneyline" : p.n + " " + NFMK[k];
    return h.replace("<button ", '<button data-mk="' + nbEsc(mk) + '" data-pk="' + nbEsc(o ? p.n : n + "+") + '" data-pid="' + id(p) + '"' +
      (o ? ' data-opp="' + id(o) + '"' : "") + (p._c ? ' data-tm="' + nbEsc(p._c) + '"' : "") + (p.p ? ' data-tp="' + nbEsc(p.p) + '"' : "") + " ");
  }
  window.nfMeta = nfMeta;
  function nfBtn(slot, p, k, n) {
    if (!slot || !slot[0]) return GHOST;
    return nfMeta(priceSlot(String(slot[0]), slot[1]).replace("<button ", '<button data-leg="' + nbEsc(nfLeg(p, k, n)) + '" '), p, k, n);
  }
  function nfLeg(p, k, n) { return nfLast(p) + (k === "atd" ? (p.p === "QB" ? " 1+ ATD" : " ATD") : " " + n + "+ " + NFLEGK[k]); }
  window.nfLeg = nfLeg;
  /* a picture: ours first, then ESPN's own headshot, then the silhouette */
  window.nfFaceErr = function (img) {
    var id = img.dataset.id || "", lg = img.dataset.lg || "nfl";
    if (!img.dataset.fb && /^\d+$/.test(id)) {
      img.dataset.fb = "1";
      img.src = "https://a.espncdn.com/combiner/i?img=/i/headshots/" + lg + "/players/full/" + id + ".png&w=336&h=336&scale=crop";
    } else { img.onerror = null; img.src = NOFACE; }
  };
  function nfFaceTag(p, lg, cls) {
    var ok = /^\d+$/.test(String(p.id));
    return '<img class="' + cls + '" alt="" draggable="false" decoding="sync" data-id="' + nbEsc(p.id) + '" data-lg="' + lg + '" src="' +
      (ok ? "face/" + lg + "/" + p.id + ".png" : NOFACE) + '" onerror="nfFaceErr(this)">';
  }
  window.nfThumb = function (p, lg, attr) { return '<span class="tkfc"' + (attr || "") + ">" + nfFaceTag(p, lg, "") + "</span>"; };
  /* the marks: the runner for the ground, the raised hands for a catch, the
     thrown ball for passing yards, a small white word under each; the
     touchdown arms alone, or with PTD and ATD under them where a passer is on
     the card and there are two kinds */
  var NFRUN = '<svg class="nfic-r" viewBox="12 8 52 47" aria-hidden="true"><use href="#rush" x="12" y="8" width="52" height="47"/></svg>';
  var NFHND = '<svg class="nfic-h" viewBox="0 0 2389 2100" aria-hidden="true"><use href="#hands" width="2389" height="2100"/></svg>';
  var NFTD = '<svg class="rico nfic-td" viewBox="0 0 50 50" aria-hidden="true"><use href="#fb"/></svg>';
  var NFBAL = '<svg class="nfic-b" viewBox="0 0 64 64" aria-hidden="true"><use href="#passyd"/></svg>';
  var NFICO = {
    ptd: '<span class="nfic">' + NFTD + "<b>PTD</b></span>", atdq: '<span class="nfic">' + NFTD + "<b>ATD</b></span>", py: '<span class="nfic">' + NFBAL + "<b>YDS</b></span>",
    car: '<span class="nfic">' + NFRUN + "<b>CAR</b></span>", rush: '<span class="nfic">' + NFRUN + "<b>YDS</b></span>",
    rec: '<span class="nfic">' + NFHND + "<b>REC</b></span>", recy: '<span class="nfic">' + NFHND + "<b>YDS</b></span>", atd: NFTD
  };
  /* the rows two men need between them, in the one order */
  function nfRows(pl, on) {
    var has = function (x) { return nfPos(pl.l) === x || nfPos(pl.r) === x; };
    var ks = (has("QB") ? on ? ["ptd", "py"] : ["ptd"] : []).concat(has("RB") ? on ? ["car", "rush"] : ["rush"] : [], ["rec", "recy", "atd"]);
    return ks.map(function (k) { return { k: k, n: k === "atd" ? [1] : null, count: k === "car" || k === "py", ico: NFICO[k === "atd" && ks[0] === "ptd" ? "atdq" : k] }; });
  }
  var NFSTAT = { ptd: ["passing", "TD"], py: ["passing", "YDS"], car: ["rushing", "CAR"], rush: ["rushing", "YDS"], rec: ["receiving", "REC"], recy: ["receiving", "YDS"] };
  function nfCount(card, p, k) {
    var box = card._nfBox || [];
    if (!p || ((k === "ptd" || k === "py") && p.p !== "QB")) return null;
    var v = k === "atd" ? tdCount(box, p.id, p.n, card._scoring) : statLine(box, p.id, NFSTAT[k][0], NFSTAT[k][1]);
    if (v != null && !isNaN(v)) return v;
    /* a man with no line has none of it -- unless the game is over and its
       file was kept before every man was (settle.py, Dec 27, 2026): then
       nobody but a passer has a catch, and it is not known */
    var known = box.some(function (t) { return (t.statistics || []).some(function (c) { return c.name === "receiving" && (c.athletes || []).some(function (a) {
      return statLine(box, (a.athlete || {}).id, "passing", "C/ATT") === null; }); }); });
    return isOver(card) && !known ? null : 0;
  }
  /* the head to heads he has on the two men on show, whoever each is against:
     [price, words, won] */
  function nfPairs(card, pl, over) {
    var G = nfG(card.dataset.espn) || {}, C = { pass: "py", rush: "rush", recy: "recy" }, W = { pass: "", rush: " RUSH YDS", recy: " REC YDS" }, out = [];
    ["l", "r"].forEach(function (w) {
      var p = pl[w], own = p && p.p === "QB" && nfQbSlot(p._g, p.id, "h2h");
      if (!p) return;
      var L = (G.h2h || []).filter(function (h) { return h[1] === p.id || h[2] === p.id; }).map(function (h) { var i = h[1] === p.id ? 0 : 1; return [h[0], h[3 + i], G.men[h[2 - i]]]; });
      if (own) L.unshift(["pass", own, nfQb(card, w === "l" ? "r" : "l")]);
      L.forEach(function (x) {
        if (!x[1] || !swHas(x[1][1])) return;
        var a = over ? nfCount(card, p, C[x[0]]) : null, b = over ? nfCount(card, x[2], C[x[0]]) : null;
        out.push([x[1], nfLast(p) + W[x[0]] + " H2H", a != null && b != null && a !== b ? a > b : null]);
      });
      /* one the board no longer holds a price for stands as his leg */
      swLegs(p).forEach(function (lg) {
        if (/ H2H$/.test(String(lg.label || "")) && !window.swPriceId(lg)) out.push([[lg.odds, lg.sel], lg.label, lg.status === "won" ? true : lg.status === "lost" ? false : null]);
      });
    });
    return out;
  }
  /* ---- what each sport hands the player card ----
     men(card, w) the side's men in order, lead where the first is a place and
     not a person; state; stats, the order its legs are read in; last, leg,
     btn a price in its own words; lad, legAt, priceId, keys his prices and his
     legs; rows, count, html the middle; pic, thumb, fit, name, skin the look;
     own whether the card's own face stands; page what a held face opens;
     sheet the green arrow's dialog, marks its plays */
  var SW = {
    nba: {
      row: "nbarow", men: nbList, state: nbState, last: nbLast, score: 1,
      pos: function (p) { return p.pos || ""; },
      /* starter or bench, on every man in the wheel: the box score's own word
         once the game has one, the card's file before it */
      mark: function (card, p) {
        var box = nbBox(card), said = Object.keys(box).some(function (id) { return box[id].st; });
        return p.inj === "Out" ? injTag(p.inj) : (said && box[p.id] ? !box[p.id].st : p.b) ? " · BENCH" : "";
      },
      on: function (card, p) { return nbOn(card, p); },
      stats: ["pts", "tpm", "reb", "ast", "pr", "pa", "ra", "pra", "dd", "td"],
      keys: function (p) { return Object.keys(Object.assign({}, NBLEGK, p.dk || {})); },
      lad: function (p, k) { return p.dk && p.dk[k]; }, legAt: nbLegAt,
      priceId: function (lg) {
        var a = nbLegAt(lg), p = a && nbMen(nbG(lg.g) || {}).filter(function (x) { return String(x.id) === String(lg.pid); })[0];
        return p ? (((p.dk || {})[a[0]] || {})[a[1]] || [])[1] || "" : "";
      },
      leg: function (p, k, n) { return nbLast(p) + (k === "dd" ? " DOUBLE-DOUBLE" : k === "td" ? " TRIPLE-DOUBLE" : " " + n + "+ " + NBSTATL[k]); },
      btn: function (slot, p, k, n) { return nbBtn(slot, SW.nba.leg(p, k, n)); },
      /* before the tip the price rows; once it tips the face turns into the
         box score, points, threes, rebounds, assists, and the prices he could
         have placed ride hidden under the counts. The marks carry their rung
         only while there is no count beside them to answer it (Dec 22, 2026) */
      rows: function (pl, on) {
        if (!on) return NBFACE.map(function (R) { return { k: R[0], n: [R[1]], ico: window.rungIco(R[0], R[1]) }; });
        return NBROWS.map(function (R) {
          var n = NBFACE.filter(function (x) { return x[0] === R[0]; }).map(function (x) { return x[1]; });
          return { k: R[0], n: n.indexOf(R[1]) < 0 ? n.concat(R[1]) : n, ico: window.rungIco(R[0], null) };
        });
      },
      count: function (card, p, k) { return nbGot(card, p, k) || 0; },
      html: function (card, p, k, v) { return k === "tpm" ? nbCount(nbBox(card)[p.id], k, v) : ""; },
      pic: function (card, w, p) { return '<img alt="" draggable="false" data-id="' + p.id + '" data-lg="nba" src="' + NBHS + p.id + '.png" onerror="nfFaceErr(this)">'; },
      fit: nbSideFit,
      thumb: function (card, w, p, S, cls) { return nbThumb(p, S, cls); },
      skin: function (card, st, pl) {
        card.classList.toggle("gcard--nbalive", st !== "pre");
        card.classList.toggle("gcard--nbafinal", st === "post");
        ["l", "r"].forEach(function (w) { var s = card.querySelector(".gside--" + w); if (s) s.classList.toggle("nba--man", !!pl[w]); });
      },
      name: function (card, side, p) {
        var nm = side.querySelector(".h2hnm"), ab = (side.querySelector(".gabbr") || {}).textContent || "";
        var html = p ? '<span class="h2hnmtx">' + nbEsc(nbLast(p).toUpperCase()) + nbOn(card, p) + '</span><small class="gschool">' + ab + (p.pos ? " · " + p.pos : "") +
          injTag(p.inj) + "</small>"
          : '<span class="h2hnmtx">' + ab + "</span>";
        if (nm && nm.innerHTML !== html) { nm.innerHTML = html; requestAnimationFrame(function () { fitName(nm); }); }
      },
      settle: function (card) {
        var ml = card.querySelectorAll(".nbml .gml button.price"), a = +card.dataset.ls, h = +card.dataset.rs;
        if (a !== h && ml.length === 2) { swPaid(ml[0], a > h); swPaid(ml[1], h > a); }
      },
      page: function (card, w, p) { return p.id && window._favOpen ? function () { window._favOpen({ k: "p", lg: "nba", id: String(p.id) }); } : null; },
      sheet: function (card) { return (card._nbSheets || {}).nbawp; },
      before: nbSeatG,
      seat: function (c) {
        var r = null;
        Object.keys(NBA.rows).forEach(function (y) { NBA.rows[y].forEach(function (x) { if (x.id === c.dataset.nba) r = x; }); });
        if (r) nbLive(c, r); else swDress(c);
      }
    },
    /* the NFL and college alike: the passer leads each side, and the two
       passers together are the card's own face, untouched. A side with no leg
       shows the position of the man across from it */
    foot: {
      row: "nfrow", wrap: '<span class="nfpx">', men: nfMen, lead: 1, last: nfLast, pos: nfPos,
      state: function (card) { return isOver(card) ? "post" : started(card) ? "in" : "pre"; },
      stats: ["ptd", "rush", "rec", "recy", "atd"],
      keys: function () { return ["ptd", "atd", "rush", "rec", "recy"]; },
      lad: function (p, k) { return k === "atd" ? (p.atd ? { 1: p.atd } : null) : p[k]; }, legAt: nfLegAt, priceId: nfPriceId,
      pair: function (p) { return p.p === "QB" ? nfQbSlot(p._g, p.id, "h2h") : null; },
      pairs: nfPairs, leg: nfLeg, btn: nfBtn, rows: nfRows, count: nfCount,
      clip: { ptd: "PTD", atd: "ATD" },
      across: function (L, him) {
        for (var i = 0, pos = nfPos(him); i < L.length; i++) if (nfPos(L[i]) === pos) return i;
        return 0;
      },
      own: function (card) { return !swAt(card, "l") && !swAt(card, "r"); },
      pic: function (card, w, p) {
        /* the passer wears the picture his own face has */
        var own = p.p === "QB" && card.querySelector(".gside--" + w + " .h2hqb"), src = own && own.getAttribute("src");
        var h = nfFaceTag(p, card.dataset.lg, "");
        return src ? h.replace(/ src="[^"]*"/, ' src="' + nbEsc(src) + '"') : h;
      },
      thumb: function (card, w, p, S, cls) { return '<span class="' + cls + '">' + SW.foot.pic(card, w, p) + "</span>"; },
      skin: function (card, st, pl, own) {
        card.classList.toggle("gcard--nfp", !own);
        ["l", "r"].forEach(function (w) { var s = card.querySelector(".gside--" + w); if (s) s.classList.toggle("nfswipe", swMen(card, w).length > 1); });
      },
      name: function (card, side, p, own) {
        var hs = side.querySelector(".h2hside"), nm = hs && hs.querySelector(".nfnm");
        if (!hs) return;
        if (own) { if (nm) nm.remove(); return; }
        var ab = ((side.querySelector(".gabbr") || {}).textContent || "").trim();
        var html = !p ? '<span class="nfnmtx">' + nbEsc(ab) + "</span>" : '<span class="nfnmtx">' + nbEsc(nfLast(p)) + '</span><small class="nfsub' + (p.i ? " nfsub--inj" : "") + '">' +
          nbEsc(ab) + (p.p ? " \u00b7 " + nbEsc(p.p) : "") + injTag(p.i) + "</small>";
        if (!nm) { nm = document.createElement("span"); nm.className = "nfnm"; hs.appendChild(nm); }
        if (nm._h !== html) { nm._h = html; nm.innerHTML = html; }
      },
      page: function (card, w, p) {
        var lg = card.dataset.lg === "college-football" ? "cfb" : "nfl";
        if (!p.id) return null;
        /* a passer keeps his own sheet, any other man his page */
        if (p.p === "QB") return window._qbLog ? function () { window._qbLog(String(p.id), null, lg); } : null;
        return window._favOpen ? function () { window._favOpen({ k: "p", lg: lg, id: String(p.id) }); } : null;
      },
      sheet: function (card) { var b = card.querySelector(".gmorebtn"); return b && (b._sheet || b.nextElementSibling); },
      marks: function (card) { if (card._ms) markScores.apply(null, [card].concat(card._ms)); }
    },
    /* UFC and boxing: one man a side */
    bout: {
      one: 1,
      men: function (card, w) { return [{ id: card.dataset[w + "fid"] || "", n: card.dataset[w + "f"] || "" }]; },
      /* a UFC man opens his favorite page; a boxer, who has no ESPN id, keeps
         the career card */
      page: function (card, w, p) {
        if (/^\d+$/.test(p.id) && window._favOpen) return function () { window._favOpen({ k: "p", lg: "ufc", id: p.id }); };
        return window._rhOpen ? function () { window._rhOpen(card, w); } : null;
      }
    }
  };
  /* a card is kept and handed back (nodeFor), so the clock and the score
     are written onto the one already standing */
  function nbaPaint() {
    Object.keys(NBA.rows).forEach(function (y) {
      NBA.rows[y].forEach(function (r) {
        var card = MADE[r.id];
        if (!card || card.dataset.lg !== "nba") return;
        /* the player card keeps its clock in its own rows (nbLive) */
        var when = card.classList.contains("gcard--nba") ? null : card.querySelector(".gtime"), html = nbaClock(r);
        if (when && when.innerHTML !== html) when.innerHTML = html;
        if (r.away.score != null) card.dataset.ls = r.away.score;
        if (r.home.score != null) card.dataset.rs = r.home.score;
        card.dataset.clk = r.state === "in" ? r.detail : (r.state === "post" ? "FINAL" : "");
        if (r.state === "post" && !card.classList.contains("done")) {
          card.classList.add("done"); card.dataset.settled = "1";
          var w = card.querySelector(".gwatch"); if (w) w.remove();
        }
        if (r.state !== "pre") lockOne(card);
        seatEye(card);
        nbLive(card, r);
      });
    });
  }
  function nbaItems(all) {
    /* all: the day page, every sport by its own clock (Jose, Dec 16, 2026) */
    var mine = function () { return sport === (all ? "all" : "nba"); };
    var ymd = function () { return all ? nbaYmdAll() : nbaYmdOf(day); };
    var y = ymd(), rows = NBA.rows[y];
    if (!NBA.store) nbaStore(function () {
      if (!mine()) return;
      if (!all) buildDays();
      var sy = window.scrollY; render(); window.scrollTo(0, sy);
    });
    /* the sweep's copy draws the day at once; a day played out is that
       copy alone and ESPN is not asked, any other day is read fresh behind it */
    var kept = NBA.store && NBA.store.days[y];
    if (!rows && kept && kept.length) {
      rows = NBA.rows[y] = kept.map(nbaStoreRow);
      NBA.at[y] = kept.every(function (r) { return r[3] === "post"; }) ? 9e15 : 0;
    }
    if (y && (!rows || Date.now() - (NBA.at[y] || 0) > 60000)) {
      nbaLoad(y, function (first) {
        if (!mine()) return;
        if (first && !all) buildDays();
        if (ymd() === y) { var sy = window.scrollY; render(); window.scrollTo(0, sy); }
        if (window._swipePrime) window._swipePrime();
      });
    }
    return (rows || []).filter(function (r) { return !all || dayKeyOf(r.kick) === day; })
      .map(function (r) { return ["nba", r.id, r.kick, nbaFrame(r)]; });
  }
  /* a game on: its day is read again every thirty seconds, straight from
     ESPN, and only while the NBA page is open */
  setInterval(function () {
    if ((sport !== "nba" && sport !== "all") || document.hidden) return;
    var y = sport === "all" ? nbaYmdAll() : nbaYmdOf(day), rows = NBA.rows[y] || [], now = Date.now();
    if (!rows.some(function (r) { return r.state === "in" || (r.state === "pre" && Date.parse(r.kick) < now + 300000); })) return;
    nbaLoad(y, function () { nbaPaint(); });
  }, 30000);
  function render() {
    try { return render0.apply(this, arguments); } finally { window._drawnAt = performance.now(); }
  }
  function render0() {
    /* HOT's field, scoreboard and scroll lock belong to HOT alone: any other
       board drawn -- a week's cards on Form, another sport -- takes them down,
       or the field and the black scoreboard showed through behind a week's
       cards (Jose, Sep 28, 2026: "there's a leak") */
    if (BOARD === MAINBOARD && (sport !== "form" || formWeek !== "season"))
      document.documentElement.classList.remove("hotlock");
    if (sport === "form") {
      loadLedger(function () {
        if (BOARD === MAINBOARD) formTabs();
        /* the season is what the weeks paid; a week is its own cards */
        if (formWeek === "season") renderMoney(); else renderForm();
      });
      if (BOARD === MAINBOARD) formLive();
      return;
    }
    var items = [], kind = railKind(), byWeek = kind === "week";
    var on = function (iso) {
      if (kind === "week") return weekKeyOf(iso) === day;
      if (kind === "month") return monthKeyOf(iso) === day;
      return dayKeyOf(iso) === day;
    };
    /* the rail's week already says which dates are wanted, and a college week
       number is not an NFL one, so the league's own week is only asked about
       when the rail is still on a day (Jose, Sep 18, 2026) */
    if (sport === "all" || sport === "nfl") {
      items = items.concat(nflItems(SCHED.filter(function (g) {
        return on(g[2]) && (byWeek || sport !== "nfl" || g[0] === week);
      })));
    }
    if (sport === "all" || sport === "college-football") {
      items = items.concat(cfbItems(CFB.filter(function (g) {
        /* a college week is the rows filed under it: the bowl weeks run
           into one another and a span cut by kickoff can file a Monday bowl
           a week late (Dec 16, 2026) */
        if (byWeek && sport === "college-football") return "W" + cfbGrp(g) === day;
        return on(g[2]) && (byWeek || sport !== "college-football" || g[0] === cfbWeek);
      })));
    }
    if (sport === "mma") {
      /* one card at a time: the poster the row is stopped on */
      var ev = ufcCard();
      items = items.concat(fightItems(FIGHTS.filter(function (f) { return f[0] === ev; })));
    } else if (sport === "all") {
      items = items.concat(fightItems(FIGHTS.filter(function (f) { return on(f[2]); })));
    }
    if (sport === "nba") items = nbaItems();
    else if (sport === "all") items = items.concat(nbaItems(true));
    build(items, sport === "all");
    if (sport === "all") nbaPaint();
    if (sport === "nba") {
      nbaPaint();
      /* the day not read yet says so, rather than that it is empty */
      var nbe = !NBA.rows[nbaYmdOf(day)] && BOARD.querySelector(".wkempty");
      if (nbe) nbe.textContent = "Reading the NBA…";
    }
    if (BOARD === MAINBOARD) weekHead();
    if (sport === "mma" && BOARD === MAINBOARD) {
      posterRow();
      /* one card under its poster: it opens by itself */
      var hb = BOARD.querySelector(".slot-h--bill");
      if (hb && hb.getAttribute("aria-expanded") !== "true") hb.click();
    }
  }
  /* ---- the posters (build/posters.py keeps them, from Wikipedia) ---- */
  var UFCEV = null, POSTERS = null, PCAR = null;
  /* the month the rail is on, its cards only (Jose, Sep 25, 2026: "sorting
     by the month") */
  /* a card on the board: one with bouts drawn, or a UFC card still to come
     that ESPN has set with no bout signed yet -- it opens, and says so,
     rather than sitting dim in the Leagues list (Jose, Dec 16, 2026) */
  function cardOn(c, has) {
    if (has[c[1]]) return true;
    if (FIGHTKIND === "box" || BOXIDS[c[1]]) return false;
    return Date.parse(c[2]) >= Date.now() - 12 * 3600e3;
  }
  function allCards() {
    var has = {};
    fightRows().forEach(function (f) { has[f[0]] = 1; });
    return FIGHTCARDS.filter(function (c) { return cardOn(c, has); })
      .sort(function (a, b) { return Date.parse(a[2]) - Date.parse(b[2]); });
  }
  function ufcCards() {
    var has = {}, mo = /^\d{4}-\d{2}$/.test(day) ? day : "";
    fightRows().forEach(function (f) { has[f[0]] = 1; });
    return FIGHTCARDS.filter(function (c) { return cardOn(c, has) && (!mo || monthKeyOf(c[2]) === mo); })
      .sort(function (a, b) { return Date.parse(a[2]) - Date.parse(b[2]); });
  }
  /* the card on show: the one picked, kept while the rail's month holds it;
     a new month opens on its next card to come, else its first */
  function ufcCard() {
    var cs = ufcCards(), mo = /^\d{4}-\d{2}$/.test(day) ? day : "";
    var cur = cs.filter(function (c) { return c[1] === UFCEV; })[0];
    if (cur && (!mo || monthKeyOf(cur[2]) === mo)) return UFCEV;
    var soon = Date.now() - 12 * 3600e3;
    var pool = mo ? cs.filter(function (c) { return monthKeyOf(c[2]) === mo; }) : cs;
    if (!pool.length) pool = cs;
    /* nothing left to come in the month: the card just gone, not the
       month's first (Jose, Dec 16, 2026: it opens on the current card) */
    var pick = pool.filter(function (c) { return Date.parse(c[2]) >= soon; })[0] || pool[pool.length - 1];
    UFCEV = pick ? pick[1] : null;
    return UFCEV;
  }
  function posterRow() {
    var cs = ufcCards();
    if (!cs.length) return;
    if (!PCAR) {
      PCAR = document.createElement("div");
      PCAR.className = "pcar";
      var settle = 0;
      PCAR.addEventListener("scroll", function () {
        clearTimeout(settle);
        settle = setTimeout(function () {
          var mid = PCAR.scrollLeft + PCAR.clientWidth / 2, best = null, gap = Infinity;
          PCAR.querySelectorAll(".pc").forEach(function (el) {
            var d = Math.abs(el.offsetLeft + el.offsetWidth / 2 - mid);
            if (d < gap) { gap = d; best = el; }
          });
          if (!best || best.dataset.ev === UFCEV) return;
          UFCEV = best.dataset.ev;
          PCAR.querySelectorAll(".pc").forEach(function (el) { el.classList.toggle("on", el === best); });
          /* the rail follows the poster to its month */
          var mk = monthKeyOf(best.dataset.at);
          if (mk !== day) {
            day = mk;
            dbar.querySelectorAll(".dtab").forEach(function (x) {
              x.setAttribute("aria-selected", x.dataset.day === day ? "true" : "false");
            });
          }
          var keep = PCAR.scrollLeft;
          render();
          PCAR.scrollLeft = keep;
        }, 140);
      });
      PCAR.addEventListener("click", function (e) {
        var el = e.target.closest(".pc");
        if (el) PCAR.scrollTo({ left: el.offsetLeft + el.offsetWidth / 2 - PCAR.clientWidth / 2, behavior: "smooth" });
      });
    }
    var draw = function () {
      putHTML(PCAR, cs.map(function (c) {
        var src = POSTERS && POSTERS[c[1]];
        var nm = String(c[3] || ""), when = new Date(c[2]).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" }).toUpperCase();
        var face, wk = /Contender Series.*Week (\d+)/i.exec(nm), zb = /^Zuffa Boxing (\d+)/i.exec(nm);
        /* the Contender Series wears its own art, the week on it (Jose, Sep 25, 2026) */
        if (wk) face = '<img src="img/posters/dwcs.jpg" alt="Contender Series week ' + wk[1] + '" loading="lazy">' +
                       '<span class="pcwk">WEEK ' + wk[1] + '</span>';
        /* a numbered Zuffa show has no poster of its own: the Zuffa art, its number on it */
        else if (zb && !src) face = '<img src="img/posters/zuffa.jpg" alt="Zuffa Boxing ' + zb[1] + '" loading="lazy">' +
                       '<span class="pcwk pcwk--zb">' + zb[1] + '</span>';
        else if (src) face = '<img src="' + src + '" alt="' + nm.replace(/"/g, "&quot;") + '" loading="lazy">';
        else {
          /* no poster yet: the card's own name, drawn */
          var dw = /Contender Series.*Week (\d+)/i.exec(nm), num = /^(UFC \d+|Noche UFC|UFC Freedom 250)/.exec(nm);
          var top = dw ? "DWCS" : num ? num[1].toUpperCase() : "UFC FIGHT NIGHT";
          var sub = dw ? "WEEK " + dw[1] : (nm.split(": ")[1] || "");
          face = '<div class="pcx"><b>' + top + '</b><i>' + sub + '</i><u>' + when + '</u></div>';
        }
        return '<div class="pc' + (c[1] === UFCEV ? " on" : "") + '" data-ev="' + c[1] + '" data-at="' + c[2] + '">' + face + '</div>';
      }).join(""));
    };
    draw();
    /* the posters' file answers late: it redraws the row the board holds
       then, not the one it held when it was asked for. A card opened from
       the Leagues list before it answered had its month's posters swapped
       back for the opening month's, and the row settled on one of those --
       a February card opened January's (Dec 16, 2026) */
    PCAR._draw = draw;
    if (BOARD.firstChild !== PCAR) BOARD.insertBefore(PCAR, BOARD.firstChild);
    var seat = function (smooth) {
      var el = PCAR.querySelector('.pc[data-ev="' + UFCEV + '"]');
      if (el) PCAR.scrollTo({ left: el.offsetLeft + el.offsetWidth / 2 - PCAR.clientWidth / 2, behavior: smooth ? "smooth" : "auto" });
    };
    requestAnimationFrame(function () { seat(false); });
    if (!POSTERS) {
      POSTERS = {};
      fetch("posters.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
        .then(function (j) { POSTERS = j || {}; var keep = PCAR.scrollLeft; PCAR._draw(); PCAR.scrollLeft = keep; })
        .catch(function () {});
    }
  }

  function dayKeyOf(iso) {
    var p = etParts(iso);
    return p.day + " " + p.date;
  }

  /* ---- the day rail ---- */
  var DAYS = (function () {
    var seen = {}, all = [], now = Date.now();
    function add(iso) {
      var k = dayKeyOf(iso);
      if (seen[k]) return;
      var t = Date.parse(iso);
      if (t < now - 4 * 86400000 || t > now + 22 * 86400000) return;
      seen[k] = 1;
      all.push([k, iso]);
    }
    SCHED.forEach(function (g) { add(g[2]); });
    CFB.forEach(function (g) { add(g[2]); });
    FIGHTS.forEach(function (f) { add(f[2]); });
    all.sort(function (a, b) { return Date.parse(a[1]) - Date.parse(b[1]); });
    return all;
  })();

  var dbar = document.getElementById("daybar");
  var wbar = document.getElementById("weekbar");
  var today = dayKeyOf(new Date().toISOString());

  /* Which days the rail offers depends on what is selected: the whole run
     when there is no week, and only that week's days when there is one. */
  /* ---- the rail lists weeks ----
     The day used to be the rail and the board showed one day at a time. The
     day now rides the slot line instead -- "CFB FRI 9/18 7:30 PM" -- so the
     rail carries the week and the board shows every day in it, in clock order
     (Jose, Sep 18, 2026).

     A week is the NFL's: it begins a day and a half before that week's first
     kickoff, which puts the Tuesday and Wednesday college games in the week
     they belong to, and runs until the next one begins. */
  /* A week is a span of dates, and the two leagues do not share one. College
     week 3 runs Sep 17 to 20, which falls inside the NFL's week 2, so college
     games were being filed a week early -- the rail said WEEK 2 and drew week
     3's fixtures (Jose, Sep 22, 2026). Each league gets its own table, built
     from its own schedule, and nothing reads the other's.
     NFL is NFL; anything that is not NFL is college (Jose, Sep 22, 2026:
     "nfl is NFL and if not NFL its CFB"). */
  function spansOf(rows) {
    var first = {};
    rows.forEach(function (g) {
      var t = Date.parse(g[2]), w = +g[0];
      if (!first[w] || t < first[w]) first[w] = t;
    });
    var ws = Object.keys(first).map(Number).sort(function (a, b) { return a - b; });
    return ws.map(function (w, i) {
      return { w: w, at: first[w],
               from: first[w] - 36 * 3600000,
               to: i + 1 < ws.length ? first[ws[i + 1]] - 36 * 3600000
                                     : first[w] + 14 * 86400000 };
    });
  }
  var WEEKSPAN = spansOf(SCHED);
  /* the college postseason is read as Jose reads it, not by ESPN's calendar
     weeks: every bowl is one group, BOWLS, and the playoff is its rounds --
     CFP FIRST ROUND, QUARTERFINALS, SEMIFINALS, TITLE -- each game filed by
     the title cfb_post.py gave it (a quarterfinal played in the Rose Bowl is
     the playoff, not a bowl). The rows keep their own week numbers for the
     scripts; this is the page's view of them (Jose, Dec 16, 2026). */
  var CFBGRPNAME = { 14: "CONF CHAMPS", 16: "BOWLS", 17: "CFP FIRST ROUND", 18: "QUARTERFINALS", 19: "SEMIFINALS", 20: "TITLE" };
  function cfbGrp(g) {
    if (+g[0] < 16) return +g[0];
    var t = (typeof GAME_TITLES === "object" && GAME_TITLES[String(g[1])]) || "";
    if (/FIRST ROUND/.test(t)) return 17;
    if (/QUARTERFINAL/.test(t)) return 18;
    if (/SEMIFINAL/.test(t)) return 19;
    if (/NATIONAL CHAMPIONSHIP/.test(t)) return 20;
    return 16;
  }
  var CFBV = CFB.map(function (g) { return [cfbGrp(g), g[1], g[2]]; });
  var CFBSPAN = spansOf(CFBV);
  /* whichever league the rail is counting for */
  function spans() { return sport === "college-football" ? CFBSPAN : WEEKSPAN; }
  /* a college postseason week says what it holds -- BOWLS 1, CFP SEMIS --
     where a regular week says its number (build/cfb_post.py, Dec 16, 2026) */
  /* the NFL's playoff rounds run on from week 18 (build/nfl_post.py) */
  var NFLGRPNAME = { 19: "WILD CARD", 20: "DIVISIONAL", 21: "CONF CHAMPS", 22: "SUPER BOWL" };
  function weekName(w) {
    var nm = sport === "college-football" ? CFBGRPNAME[w] : sport === "nfl" && NFLGRPNAME[w];
    return nm || "WEEK " + w;
  }
  function weekKeyOf(iso) {
    var t = Date.parse(iso), sp = spans();
    for (var i = 0; i < sp.length; i++) {
      if (t >= sp[i].from && t < sp[i].to) return "W" + sp[i].w;
    }
    return "";
  }
  function weeksNow() {
    var now = Date.now();
    /* every week the season has had, and a month ahead. There used to be a
       nine-day look back, which was fine while both leagues counted on the
       NFL's calendar -- but college starts a fortnight earlier, so its week
       one ended on Sep 9 and fell straight off the rail the moment it began
       counting its own (Jose, Sep 22, 2026: "you dont have week 1"). The rail
       scrolls and opens on the current week, so carrying the earlier ones
       costs nothing. */
    /* and every week still to come, not only a month ahead: the long-press
       picker runs to Week 18 (Jose, Sep 23, 2026: "why aren't you doing all
       the weeks that are available") */
    return spans().map(function (x) { return ["W" + x.w, new Date(x.at).toISOString()]; });
  }

  /* what the rail carries, per sport: the calendar keeps its days, the two
     football leagues run on weeks, and the fights run on months -- a card is
     an evening, not a week (Jose, Sep 18, 2026) */
  function railKind() {
    if (sport === "nfl" || sport === "college-football") return "week";
    if (sport === "mma") return "month";
    return "day";
  }
  function daysNow() {
    var k = railKind();
    if (k === "week") return weeksNow();
    if (k === "month") return monthsNow();
    if (sport === "nba") return nbaDays();
    return DAYS;
  }
  /* the fights' rows, and a [card, "", date] stand-in for each card still to
     come that has no bout signed yet, so its month is on the rails too */
  function fightDates() {
    var has = {}, rows = fightRows();
    rows.forEach(function (f) { has[f[0]] = 1; });
    return rows.concat(FIGHTCARDS.filter(function (c) { return !has[c[1]] && cardOn(c, has); })
      .map(function (c) { return [c[1], "", c[2]]; }));
  }
  function monthsNow() {
    var seen = {}, out = [];
    fightDates().slice().sort(function (a, b) { return Date.parse(a[2]) - Date.parse(b[2]); })
      .forEach(function (f) {
        var k = monthKeyOf(f[2]);
        if (seen[k]) return;
        seen[k] = 1; out.push([k, f[2]]);
      });
    return out;
  }
  function daysOld() {
    if (sport === "nfl") return daysOf(SCHED, week);
    if (sport === "college-football") return daysOf(CFB, cfbWeek);
    return DAYS;
  }
  function mmaDays() {
    {
      var seen = {}, out = [];
      FIGHTS.forEach(function (f) {
        var k = dayKeyOf(f[2]);
        if (seen[k] || monthKeyOf(f[2]) !== mmaMonth) return;
        seen[k] = 1; out.push([k, f[2]]);
      });
      out.sort(function (a, b) { return Date.parse(a[1]) - Date.parse(b[1]); });
      return out;
    }
    return DAYS;
  }
  function daysOf(list, w) {
    var seen = {}, out = [];
    list.forEach(function (g) {
      if (g[0] !== w) return;
      var k = dayKeyOf(g[2]);
      if (!seen[k]) { seen[k] = 1; out.push([k, g[2]]); }
    });
    out.sort(function (a, b) { return Date.parse(a[1]) - Date.parse(b[1]); });
    return out;
  }
  function buildDays() {
    var list = daysNow();
    putHTML(dbar, list.map(function (d) {
      var t;
      if (/^W\d+$/.test(d[0])) {
        t = "<b>" + weekName(+d[0].slice(1)) + "</b>";
      } else if (/^\d{4}-\d{2}$/.test(d[0])) {
        /* the month alone: "SEP 26" was read as the twenty-sixth, not 2026,
           and every card on the board is this year anyway (Jose, Sep 18, 2026) */
        var mn = ["JAN","FEB","MAR","APR","MAY","JUN",
                  "JUL","AUG","SEP","OCT","NOV","DEC"][+d[0].slice(5) - 1];
        t = "<b>" + mn + "</b>";
      } else {
        var bits = d[0].split(" ");
        t = "<b>" + (d[0] === today ? "Today" : bits[0]) + "</b><i>" + bits[1] + "</i>";
      }
      return '<button class="dtab" type="button" role="tab" data-day="' + d[0] + '">' + t + "</button>";
    }).join(""));
    if (!list.some(function (d) { return d[0] === day; })) {
      var pick = openingDay(list);
      day = pick ? pick[0] : day;
    }
    markDay();
  }

  function markDay(scroll) {
    dbar.querySelectorAll(".dtab").forEach(function (t) {
      var on = t.dataset.day === day;
      t.setAttribute("aria-selected", on ? "true" : "false");
      if (on && scroll !== false) {
        t.scrollIntoView({block: "nearest", inline: "center"});
      }
    });
  }
  /* two taps on a day -- or a week, on the football rails -- ask DraftKings
     for every price its cards are still short of, there and then: the job
     the Stacked mark's double tap did, on the tab it is about (Jose, Oct 1,
     2026). Timed by when the finger tapped, since the first tap redraws */
  var dayTapAt = 0, dayTapOn = null, nflTapAt = 0;
  /* heard on the page before the tab change's crossfade takes the tap and
     replays it; the replay is not a second tap */
  var tapFreeAt = 0, tapStamp = {}, tapsAt = {}, downs = {};
  /* the moment each finger touched an icon, by the phone's own clock: a touch
     is stamped when it lands, even while the board is busy drawing, so two
     touches a moment apart are a double tap however late their clicks come */
  document.addEventListener("pointerdown", function (e) {
    var hit = null;
    sbar.querySelectorAll(".sptab").forEach(function (x) {
      var r = x.getBoundingClientRect();
      if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) hit = x;
    });
    if (!hit) return;
    var k = hit.dataset.sp, L = downs[k] || (downs[k] = []);
    L.push(e.timeStamp); if (L.length > 2) L.shift();
    /* the second touch is the double tap: acted on as the finger lands, so a
       phone that never sends the second click still gets it */
    if (L.length === 2 && L[1] - L[0] >= 0 && L[1] - L[0] < 420) runTap(hit);
  }, true);
  var firedAt = {};
  function runTap(sp) {
    var key = sp.dataset.sp, job = { "nfl": "nfl", "college-football": "cfb", "mma": "mma", "nba": "nba", "all": "day" }[key];
    if (!job) return false;
    var t = performance.now();
    if (firedAt[key] && t - firedAt[key] < 800) return true;      /* once per double tap */
    firedAt[key] = t; tapsAt[key] = 0; downs[key] = [];
    setTimeout(function () {
      if (job === "day") { if (typeof window._askDay === "function") window._askDay(sp); }
      else if (typeof window._askWeek === "function") window._askWeek(sp, job);
    }, 60);
    return true;
  }
  /* heard last, once the tab's own handlers have drawn the board */
  document.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest(".sptab")) tapFreeAt = performance.now();
  });
  document.addEventListener("click", function (e) {
    var sp = e.target.closest && e.target.closest(".sptab");
    /* the first tap starts the tab change's crossfade, and on the phone the
       second lands on the fade's picture, not on the icon: the tab is found
       by where the finger is instead (Jose, Oct 1, 2026: "it's not filling
       up like it did for the stacked logo") */
    if (!sp && e.clientX != null) {
      sbar.querySelectorAll(".sptab").forEach(function (x) {
        var r = x.getBoundingClientRect();
        if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) sp = x;
      });
    }
    if (window._vtNow || !sp) return;
    /* the first tap redraws the board, and the second waits behind the
       drawing: the gap is counted from when the drawing was done */
    /* one clock for both: Safari stamps events on its own, not on
       performance.now(), so a tap is timed when it is heard */
    var heard = performance.now();
    var since = function (at) { return heard - Math.max(at, tapFreeAt, window._drawnAt || 0); };
    /* and by the finger's own clock: a phone stamps each tap when it is made,
       so two taps a moment apart read as a moment apart however long the
       board took to draw between them */
    var near = function (sp0) {
      var L = downs[sp0] || [];
      if (L.length === 2 && L[1] - L[0] >= 0 && L[1] - L[0] < 420) return true;
      var t0 = tapStamp[sp0]; return e.isTrusted && t0 != null && e.timeStamp - t0 >= 0 && e.timeStamp - t0 < 420;
    };
    /* each icon's double tap: the NFL shield, the college playoff mark and
       the ROUND card ask for their own league's week (the fights: the next
       card); the calendar asks for the day open (Jose, Oct 3, 2026); the NBA
       ball asks for the day's NBA cards read again (Jose, Dec 16, 2026) */
    var JOB = { "nfl": "nfl", "college-football": "cfb", "mma": "mma", "nba": "nba", "all": "day" };
    var key = sp.dataset.sp, job = JOB[key];
    if (!job) return;
    if (firedAt[key] && heard - firedAt[key] < 800) return;   /* the touch already ran it */
    if (tapsAt[key] && (since(tapsAt[key]) < 420 || near(key))) {
      runTap(sp);
      return;
    }
    tapsAt[key] = heard; if (e.isTrusted) tapStamp[key] = e.timeStamp;
  }, true);
  dbar.addEventListener("click", function (e) {
    var t = e.target.closest(".dtab");
    if (!t) return;
    if (dayTapOn === t.dataset.day && e.timeStamp - dayTapAt < 420) {
      dayTapAt = 0; dayTapOn = null;
      if (typeof window._askDay === "function") window._askDay(t);
      return;
    }
    dayTapAt = e.timeStamp; dayTapOn = t.dataset.day;
    day = t.dataset.day;
    markDay();
    render();
  });

  /* ---- a swipe slides a day ----
     The neighbouring days are drawn into the side panes as the finger starts
     to move, and the track follows it; on release it glides to the neighbour
     and that day becomes the day, or glides back. A carousel row that can
     scroll keeps its own sideways movement; the rails, the sport bar and an
     open sheet keep theirs. Past the last day of a week the next pane is the
     next week's first day, and back the same way; for the fights it is the
     month. (Jose, Sep 16, 2026: "I should be able to see the previous page
     and the next page") */
  var TRACK = document.getElementById("track");
  var PANES = { "-1": document.getElementById("paneprev"), "1": document.getElementById("panenext") };
  function stateNow() { return { day: day, week: week, cfbWeek: cfbWeek, mmaMonth: mmaMonth, formWeek: formWeek, ev: UFCEV }; }
  function applyState(st) { day = st.day; week = st.week; cfbWeek = st.cfbWeek; mmaMonth = st.mmaMonth; formWeek = st.formWeek; UFCEV = st.ev; }
  function neighborState(dir) {
    if (sport === "form") {
      /* the form page swipes along its own rail: season, then the weeks */
      var lws = [].slice.call(wbar.querySelectorAll(".wktab")).map(function (t) { return t.dataset.lw; });
      var k = lws.indexOf(formWeek) + dir;
      if (k < 0 || k >= lws.length) return null;
      var sf = stateNow(); sf.formWeek = lws[k]; return sf;
    }
    /* the fights step a card at a time, not a month: one evening is one
       step of the header and one swipe (Jose, Dec 16, 2026) */
    if (sport === "mma") {
      var cs = allCards(), ci = -1, cur = ufcCard();
      cs.forEach(function (c, k) { if (c[1] === cur) ci = k; });
      var nc = ci < 0 ? null : cs[ci + dir];
      if (!nc) return null;
      var sm = stateNow(); sm.ev = nc[1]; sm.day = sm.mmaMonth = monthKeyOf(nc[2]); return sm;
    }
    var list = daysNow(), i = -1;
    /* the NBA steps through the whole season, the rail following it */
    if (sport === "nba" && NBA.cal) list = NBA.cal;
    list.forEach(function (d, k) { if (d[0] === day) i = k; });
    var j = i + dir;
    if (j >= 0 && j < list.length) { var st0 = stateNow(); st0.day = list[j][0]; return st0; }
    if (wbar.hidden) return null;
    var tabs = [].slice.call(wbar.querySelectorAll(".wktab"));
    var on = -1;
    tabs.forEach(function (t, k) { if (t.getAttribute("aria-selected") === "true") on = k; });
    var next = tabs[on + dir];
    if (!next) return null;
    var st = stateNow();
    if (sport === "mma") st.mmaMonth = next.dataset.mo;
    else if (sport === "nfl") st.week = Number(next.dataset.wk);
    else st.cfbWeek = Number(next.dataset.wk);
    var keep = stateNow(); applyState(st); var fresh = daysNow(); applyState(keep);
    if (!fresh.length) return null;
    st.day = (dir > 0 ? fresh[0] : fresh[fresh.length - 1])[0];
    return st;
  }
  /* ---- the < ... > header: one component for every page that steps ----
     Two rounded arrows and the name between them, the way MY BETS and TODAY
     read; the league pages use it for the week (WEEK 16, BOWLS, CFP FIRST
     ROUND) and the fights for the card (UFC 335, or the date when the name
     is long). The arrows step the same way the swipe does, and the hold on
     the nav icon still picks any week (Jose, Dec 16, 2026). */
  function stepHead(lessLabel, moreLabel) {
    var chev = function (d) {
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + (d < 0 ? "M14.5 5.5L8 12l6.5 6.5" : "M9.5 5.5L16 12l-6.5 6.5") +
        '" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    };
    var head = document.createElement("div");
    head.className = "betday";
    /* three seats, the label centered between them; the right one also
       holds the parlay builder's gold button on TODAY (Jose, Dec 16, 2026) */
    head.innerHTML = '<span class="bdl"><button type="button" data-bd="-1" aria-label="' + lessLabel + '">' + chev(-1) + '</button></span><span class="bdc"><b></b></span>' +
      '<span class="bdr"><button type="button" data-bd="1" aria-label="' + moreLabel + '">' + chev(1) + '</button></span>';
    return head;
  }
  function cardLabel(c) {
    var nm = String(c[3] || "").split(":")[0].trim();
    if (nm && nm.length <= 10) return nm.toUpperCase();
    var p = etParts(c[2]);
    return p.day.toUpperCase() + " " + p.date;
  }
  var WKHEAD = null;
  function weekHead() {
    var on = sport === "nfl" || sport === "college-football" || sport === "mma" || sport === "nba";
    if (!WKHEAD) {
      if (!on) return;
      WKHEAD = stepHead("Earlier", "Later");
      WKHEAD.id = "wkhead";
      WKHEAD.addEventListener("click", function (e) {
        var b = e.target.closest("button[data-bd]");
        if (!b || b.disabled) return;
        var st = neighborState(+b.dataset.bd);
        if (st) commit(st);
      });
      var hd = document.querySelector(".sheet > header");
      if (hd) hd.appendChild(WKHEAD); else return;
    }
    WKHEAD.hidden = !on;
    if (!on) return;
    var lab = "";
    if (sport === "mma") {
      var id = ufcCard(), c = allCards().filter(function (x) { return x[1] === id; })[0];
      lab = c ? cardLabel(c) : "";
    } else if (/^W\d+$/.test(day)) lab = weekName(+day.slice(1));
    else if (sport === "nba") lab = day === today ? "Today" : day;
    WKHEAD.querySelector("b").textContent = lab;
    WKHEAD.querySelector('[data-bd="-1"]').disabled = !neighborState(-1);
    WKHEAD.querySelector('[data-bd="1"]').disabled = !neighborState(1);
    if (window._headSeat) window._headSeat();
  }
  function clearPane(pane) {
    emptyBoard(pane);
  }
  function renderInto(pane, st) {
    var keep = stateNow(), keepBoard = BOARD;
    applyState(st); BOARD = pane;
    try { render(); } finally { applyState(keep); BOARD = keepBoard; }
  }
  function commit(st) {
    applyState(st);
    if (sport === "form") { formTabs(); render(); window.scrollTo(0, 0); return; }
    wbar.querySelectorAll(".wktab").forEach(function (x) {
      var on = sport === "mma" ? x.dataset.mo === mmaMonth
             : Number(x.dataset.wk) === (sport === "nfl" ? week : cfbWeek);
      x.setAttribute("aria-selected", on ? "true" : "false");
      if (on) x.scrollIntoView({ block: "nearest", inline: "center" });
    });
    buildDays();
    markDay(true);
    render();
    window.scrollTo(0, 0);
  }
  /* every piece that is dragged for its own sake: the wallet, the eye's
     track, a hide corner, the live graph, the slip, the pick ghost, the
     field, the search. A finger that starts on one of them belongs to it --
     never to the board's swipe and never to the pull-down search (Jose, Sep
     28, 2026: "I hold the wallet and swipe down and it thinks I'm swiping
     down for the search"). One list, read by both. */
  /* the clips rows slide on their own, and a swipe down on a story leaves it
     (Jose, Sep 29, 2026: the row took him to the next week, and the swipe
     down out of a clip opened the search) */
  var OWNDRAG = window.OWNDRAG = ".fturf, .fslots, .pickghost, dialog, .slipbar, .drvg, .cashfab, .cashsheet, #qsearch, input, textarea, .cliprow, .gamerow, #clipstory, #clipshow, html.pickmode .gcard button.price, #pbsheet, #favpage";
  (function () {
    var x0 = 0, y0 = 0, t0 = 0, ok = false, drag = false, dx = 0, sides = {}, primed = "", raf = 0;
    function width() { return TRACK.getBoundingClientRect().width; }
    /* the days either side are drawn while nothing moves, not on the first
       frame of the swipe: drawing two boards under the thumb froze it, and
       the swipe stuck (Jose, Oct 17, 2026: "sometimes it gets stuck") */
    /* what the panes hold is named by the two days they hold, worked out
       fresh at every swipe: a key of the board's own state let a swipe back
       from Sunday land on Friday */
    function sidesNow() { return { "-1": neighborState(-1), "1": neighborState(1) }; }
    function keyOf(sd) { return sport + "|" + JSON.stringify(sd); }
    function prime(sd) {
      sides = sd || sidesNow();
      [-1, 1].forEach(function (d) {
        var pane = PANES[String(d)];
        if (sides[String(d)]) renderInto(pane, sides[String(d)]); else clearPane(pane);
      });
      primed = keyOf(sides);
    }
    var idle = window.requestIdleCallback || function (f) { return setTimeout(f, 200); };
    window._swipePrime = function () { primed = ""; idle(function () { if (!drag && !primed) prime(); }); };
    setTimeout(window._swipePrime, 3000);
    document.addEventListener("touchstart", function (e) {
      var t = e.touches[0], caro = e.target.closest(".caro, .form.qcards");
      /* .drvg is the live graph, read by holding
         a finger on it and dragging along it, which is the same argument.The
         dollar button is dragged the same way (Jose, Sep 25, 2026). */
      ok = !e.target.closest(".pcar, .daybar, .weekbar, .tabbar, .fview, " + OWNDRAG) &&
           !(caro && caro.scrollWidth > caro.clientWidth + 2) &&   /* a row that scrolls keeps the gesture */
           !e.target.closest(".slavs, #cashsheet, #slipsheet");      /* so do the slip's and the wallet's faces */
      /* the search sits over the board: while it is open nothing under it is
         swiped (Jose, Sep 28, 2026: its row of quarterbacks swiped the page) */
      if (document.querySelector("#qsearch.open")) ok = false;
      /* nor anything under an open sheet or a man's season card */
      if (window.boardLocked && window.boardLocked()) ok = false;
      /* the player wheel keeps its own finger; the faces have no swipe of
         their own any more, so a finger across one turns the page (Dec 27, 2026) */
      if (e.target.closest(".nbasel")) ok = false;
      x0 = t.clientX; y0 = t.clientY; t0 = Date.now(); drag = false; dx = 0;
    }, { passive: true });
    document.addEventListener("touchmove", function (e) {
      if (!ok) return;
      if (!drag && document.querySelector(".nbasel")) { ok = false; return; }   /* a name held open */
      /* a held card owns the finger: the board never moves under it */
      if (window.__holdArmed) {
        ok = false;
        if (drag) { drag = false; if (raf) { cancelAnimationFrame(raf); raf = 0; } dx = 0; TRACK.style.transform = "translateX(0)"; }
        return;
      }
      var t = e.touches[0], mx = t.clientX - x0, my = t.clientY - y0;
      if (!drag) {
        /* the first 10 points of travel decide it: more across than down is
           a swipe, so a thumb drifting on the diagonal still swipes */
        if (Math.abs(mx) < 10 && Math.abs(my) < 10) return;
        if (Math.abs(mx) <= Math.abs(my)) { ok = false; return; }   /* a scroll, not a swipe */
        drag = true;
        var sd = sidesNow();
        if (primed !== keyOf(sd)) prime(sd); else sides = sd;
        TRACK.classList.remove("gliding");
      }
      if (e.cancelable) e.preventDefault();
      dx = mx;
      if (!raf) raf = requestAnimationFrame(function () {
        raf = 0;
        var short = (dx < 0 && !sides["1"]) || (dx > 0 && !sides["-1"]);   /* nothing that way: a tug */
        TRACK.style.transform = "translateX(" + (short ? dx / 3 : dx) + "px)";
      });
    }, { passive: false });
    function end() {
      if (!drag) return;
      drag = false;
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
      var dir = dx < 0 ? 1 : -1, st = sides[String(dir)];
      var go = !!st && (Math.abs(dx) > width() / 4 || (Math.abs(dx) > 40 && Date.now() - t0 < 300));
      var settled = false;
      var done = function () {
        if (settled) return;
        settled = true;
        TRACK.removeEventListener("transitionend", done);
        TRACK.classList.remove("gliding");
        if (go) commit(st);
        TRACK.style.transform = "translateX(0)";
        if (go) { clearPane(PANES["-1"]); clearPane(PANES["1"]); window._swipePrime(); }
      };
      TRACK.classList.add("gliding");
      TRACK.addEventListener("transitionend", done);
      TRACK.style.transform = go ? "translateX(" + (-dir * width()) + "px)" : "translateX(0)";
      setTimeout(done, 400);
    }
    document.addEventListener("touchend", end, { passive: true });
    /* a touch the phone takes away (a call, a banner) ends the swipe too,
       never leaving the board stuck halfway */
    document.addEventListener("touchcancel", end, { passive: true });
  })();

  /* ---- months, for the fights: the year's events, a month at a time ---- */
  var MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  function monthKeyOf(iso) {
    var d = new Date(iso);
    var et = new Date(d.toLocaleString("en-US", { timeZone: "America/New_York" }));
    return et.getFullYear() + "-" + ("0" + (et.getMonth() + 1)).slice(-2);
  }
  var mmaMonth = monthKeyOf(new Date().toISOString());
  function monthTabs() {
    wbar.innerHTML = "";
    var seen = {}, keys = [];
    fightDates().forEach(function (f) { var k = monthKeyOf(f[2]); if (!seen[k]) { seen[k] = 1; keys.push(k); } });
    keys.sort();
    if (keys.length && keys.indexOf(mmaMonth) < 0) {
      /* no event this month: the nearest month that has one */
      mmaMonth = keys.filter(function (k) { return k >= mmaMonth; })[0] || keys[keys.length - 1];
    }
    keys.forEach(function (k) {
      var t = document.createElement("button");
      t.className = "wktab";
      t.type = "button";
      t.setAttribute("role", "tab");
      t.dataset.mo = k;
      t.textContent = MONTHS[Number(k.slice(5)) - 1];
      t.setAttribute("aria-selected", k === mmaMonth ? "true" : "false");
      wbar.appendChild(t);
    });
    var on = wbar.querySelector('[aria-selected="true"]');
    if (on) on.scrollIntoView({block: "nearest", inline: "center"});
  }

  /* ---- the week rail, whichever league is asking ---- */
  function weekTabs(n, current) {
    wbar.innerHTML = "";
    for (var w = 1; w <= n; w++) {
      var t = document.createElement("button");
      t.className = "wktab";
      t.type = "button";
      t.setAttribute("role", "tab");
      t.dataset.wk = w;
      t.textContent = weekName(w);
      t.setAttribute("aria-selected", w === current ? "true" : "false");
      wbar.appendChild(t);
    }
    var on = wbar.querySelector('[aria-selected="true"]');
    if (on) on.scrollIntoView({block: "nearest", inline: "center"});
  }
  wbar.addEventListener("click", function (e) {
    var t = e.target.closest(".wktab");
    if (!t) return;
    if (sport === "form") {
      formWeek = t.dataset.lw;
      wbar.querySelectorAll(".wktab").forEach(function (x) {
        x.setAttribute("aria-selected", x.dataset.lw === formWeek ? "true" : "false");
      });
      render();
      return;
    }
    if (sport === "mma") {
      mmaMonth = t.dataset.mo;
      wbar.querySelectorAll(".wktab").forEach(function (x) {
        x.setAttribute("aria-selected", x.dataset.mo === mmaMonth ? "true" : "false");
      });
      day = "";
      buildDays();
      render();
      return;
    }
    var w = Number(t.dataset.wk);
    if (sport === "nfl") { week = w; } else { cfbWeek = w; }
    wbar.querySelectorAll(".wktab").forEach(function (x) {
      x.setAttribute("aria-selected", Number(x.dataset.wk) === w ? "true" : "false");
    });
    day = "";            /* the week decides which days exist */
    buildDays();
    render();
  });

  function weekOf(list, n) {
    var now = Date.now(), pick = 1;
    for (var w = 1; w <= n; w++) {
      var of = list.filter(function (g) { return g[0] === w; });
      if (!of.length) continue;
      var hi = Math.max.apply(null, of.map(function (g) { return Date.parse(g[2]); }));
      if (now <= hi + 6 * 3600000) return w;
      pick = Math.min(n, w + 1);
    }
    return pick;
  }
  /* the playoffs are weeks 19 on (build/nfl_post.py): the NFL count is
     however many weeks the rows hold, never fewer than eighteen */
  SCHED.forEach(function (g) { if (+g[0] > WEEKS) WEEKS = +g[0]; });
  week = weekOf(SCHED, WEEKS);
  /* the bowls and the playoff are weeks 16 on (build/cfb_post.py), so the
     college count is however many weeks the rows hold, never fewer than the
     regular season's fifteen (Jose, Dec 16, 2026) */
  CFBV.forEach(function (g) { if (+g[0] > CFB_WEEKS) CFB_WEEKS = +g[0]; });
  /* in the postseason the groups run over one another -- the bowls go on
     past the first round -- so the group on now is the next game's */
  function cfbNow() {
    var w = weekOf(CFBV, CFB_WEEKS);
    if (w < 16) return w;
    var now = Date.now(), next = CFBV.slice().sort(function (a, b) { return Date.parse(a[2]) - Date.parse(b[2]); })
      .filter(function (g) { return Date.parse(g[2]) + 4 * 3600000 > now; })[0];
    return next ? next[0] : w;
  }
  cfbWeek = cfbNow();

  /* ---- the sport pills ---- */
  var sbar = document.getElementById("sportbar");
  SPORTS.forEach(function (sp) {
    var t = document.createElement("button");
    t.className = "sptab";
    t.type = "button";
    t.setAttribute("role", "tab");
    t.dataset.sp = sp.key;
    t.dataset.lg = sp.lg || sp.key;
    if (sp.fk) t.dataset.fk = sp.fk;
    /* a flat picture with nothing to recolour: its alpha is the mask and the
       colour comes from the stylesheet, the way the boost mark does it */
    /* the day tab carries the month we are actually in, drawn rather than
       fetched, so it reads 09 in September and 10 in October without anybody
       redrawing a file (Jose, Sep 21, 2026) */
    t.innerHTML = sp.mask ? '<i class="spmask" style="--m:url(\'' + sp.ico + '\')"></i>'
                          : '<img src="' + sp.ico + '" alt="">';
    t.setAttribute("aria-label", sp.label);
    t.setAttribute("aria-selected", sp.key === sport ? "true" : "false");
    sbar.appendChild(t);
  });
  /* ---- the mark that says which sport is open ----------------------------
     One element that slides between the pills rather than a border on each,
     so it can travel with a finger. Press the bar and it follows; the board
     does not change until the finger comes off, and a tap is just a press
     that did not move (Jose, Sep 22, 2026, mocked in notes/mocks/mock_nav.html).
  */
  var spmark = document.createElement("span");
  spmark.className = "spmark";
  sbar.appendChild(spmark);

  /* seatMark, not markOver: markOver(id) already existed and is what marks a
     finished game as settled. This one overwrote it, so every result -- NFL,
     college and every bout -- stopped being drawn the moment the nav shipped
     (Jose, Sep 22, 2026: "why are you breaking it?"). */
  /* the mark wears the picture's own size rather than one square for all
     of them. Every mark used to be 39 in a 39 box, so a single 57 square
     fitted every pill; the form mark is landscape and 65 across, and sat in
     that square with room to spare above and below and none at the sides
     (Jose, Sep 23, 2026: "make the indication grow to the size of the icon").
     Eight pixels of glass all round, and it stays centered in the bar however
     tall the picture is. */
  /* the mark is the tab's own height, eight wider than its picture, and it
     answers with the size it is heading for -- read back off the element
     mid-glide it was still the old width, and the mark settled eight pixels
     off center (Jose, Sep 23, 2026: "it needs to snap to the center... it
     needs to be exact and it needs to be the height") */
  function markSize(t) {
    var mk = t && t.querySelector("img, .spmask, .allmk, .daycal");
    if (!mk) return null;
    var r = mk.getBoundingClientRect(), tr = t.getBoundingClientRect();
    if (!r.width || !r.height) return null;   /* a picture that has not loaded yet */
    var inner = sbar.clientHeight;
    var w = Math.round(r.width + 8), h = Math.round(tr.height);
    spmark.style.width = w + "px";
    spmark.style.height = h + "px";
    spmark.style.top = Math.max(0, Math.round((inner - h) / 2)) + "px";
    return { w: w, h: h };
  }
  function seatMark(t) {
    if (!t) return;
    var size = markSize(t);
    var r = t.getBoundingClientRect(), b = sbar.getBoundingClientRect();
    var w = size ? size.w : (spmark.offsetWidth || 57);
    spmark.style.transform =
      "translateX(" + (r.left - b.left - sbar.clientLeft + (r.width - w) / 2) + "px)";
  }
  function markNow() {
    var on = sbar.querySelector('.sptab[aria-selected="true"]');
    /* a league opened from the Leagues page without a star has no button */
    spmark.style.opacity = on && on.hidden ? "0" : "";
    if (on && on.hidden) return;
    seatMark(on || sbar.querySelector(".sptab:not([hidden])"));
  }
  window._markNow = markNow;
  sbar.querySelectorAll("img").forEach(function (im) { if (!im.complete) im.addEventListener("load", function () { requestAnimationFrame(markNow); }); });
  markNow();
  requestAnimationFrame(markNow);          /* once the pictures have laid out */
  window.addEventListener("resize", markNow);
  /* whatever changed the sport, the mark follows it: this listener is added
     after the one that does the switching, so it runs on the far side of it
     even when that one returns early */
  sbar.addEventListener("click", function () { requestAnimationFrame(markNow); });

  /* ---- Leagues: his leagues, starred into the nav ----
     The nav is the X&O in the middle and Leagues on the right, always; up
     to three starred leagues fill the rest in his order -- the left first,
     then the seat between the X&O and Leagues. Two buttons, three, four or
     five, the group sits centered. The Leagues page lists Boxing, UFC, the
     NFL and college; a star puts one in the nav or takes it out at once,
     and a row held and dragged sets the order. The stars and the order are
     his marks, kept on the site so every device shows one nav (Jose,
     Dec 16, 2026, from theScore's My Leagues). */
  (function () {
    var LEAGUES = ["ufc", "box", "nfl", "cfb", "nba"];
    var NAMES = { ufc: "UFC", box: "Boxing", nfl: "NFL", cfb: "College Football", nba: "NBA" };
    var MAXSTAR = 3, KEY = "arena.nav";
    /* the first visit: the leagues the nav carried, in its order */
    var NAV = { order: ["ufc", "cfb", "nfl", "box", "nba"], star: { ufc: 1, cfb: 1, nfl: 1 }, at: 0 };
    function clean(n) {
      if (!n || !Array.isArray(n.order) || typeof n.star !== "object") return null;
      var order = n.order.filter(function (k, i) { return LEAGUES.indexOf(k) >= 0 && n.order.indexOf(k) === i; });
      LEAGUES.forEach(function (k) { if (order.indexOf(k) < 0) order.push(k); });
      var star = {}, c = 0;
      order.forEach(function (k) { if (n.star[k] && c < MAXSTAR) { star[k] = 1; c++; } });
      /* no stars that he did not take off himself is the first visit's set:
         the phone came up with only the X&O and the trophy (Jose, Dec 16,
         2026). A save made by his own tap carries v: 2 */
      if (!c && n.v !== 2) { star = { ufc: 1, cfb: 1, nfl: 1 }; }
      var out = { order: order, star: star, at: +n.at || 0, v: n.v === 2 ? 2 : 0 };
      if (n.none === 1 && !c) out.none = 1;
      return out;
    }
    try { var got = clean(JSON.parse(localStorage.getItem(KEY) || "null")); if (got) NAV = got; } catch (e) {}
    function tab(lg) { return sbar.querySelector('.sptab[data-lg="' + lg + '"]'); }
    function starred() { return NAV.order.filter(function (k) { return NAV.star[k]; }).slice(0, MAXSTAR); }
    function layout() {
      var s = starred(), seq;
      if (s.length === 0) seq = ["xo", "lg"];
      else if (s.length === 1) seq = [s[0], "xo", "lg"];
      else if (s.length === 2) seq = [s[0], "xo", s[1], "lg"];
      else seq = [s[0], s[1], "xo", s[2], "lg"];
      sbar.querySelectorAll(".sptab").forEach(function (t) { t.hidden = seq.indexOf(t.dataset.lg) < 0; });
      seq.forEach(function (k) { var t = tab(k); if (t) sbar.insertBefore(t, spmark); });
      sbar.style.setProperty("--n", seq.length);
      sbar.dataset.n = seq.length;
      markNow();
      requestAnimationFrame(markNow);
      setTimeout(markNow, 360);
    }
    /* the only write: his own star tap or row drag (a trusted event). A
       load, a migration, a fallback or a render never writes the nav; with
       no star left it says so (none: 1), or the site refuses it (Dec 16,
       2026: his stars went twice) */
    function save(e) {
      if (!e || !e.isTrusted) return;
      NAV.at = Date.now(); NAV.v = 2;
      if (starred().length) delete NAV.none; else NAV.none = 1;
      try { localStorage.setItem(KEY, JSON.stringify(NAV)); } catch (e) {}
      try {
        fetch(ARENAQ(), { method: "POST", headers: { "content-type": "application/json" },
                          body: JSON.stringify({ nav: NAV }) }).catch(function () {});
      } catch (e) {}
    }
    /* the store's copy, when it is newer than this device's */
    try {
      fetch(ARENAQ(), { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
        var n = clean(j && j.nav);
        if (n && n.at > NAV.at) { NAV = n; try { localStorage.setItem(KEY, JSON.stringify(NAV)); } catch (e) {} layout(); draw(); }
      }).catch(function () {});
    } catch (e) {}

    var STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.75 5.6 6.15.9-4.45 4.33 1.05 6.12L12 16.87l-5.5 2.88 1.05-6.12L3.1 9.3l6.15-.9z" stroke-linejoin="round"/></svg>';
    var page = document.createElement("div");
    page.id = "lgpage"; page.className = "lgpage"; page.hidden = true;
    page.setAttribute("role", "region"); page.setAttribute("aria-label", "Leagues");
    page.innerHTML = '<div class="lgwrap"><div class="lghead"><h2>Leagues</h2><span class="lgsay" id="lgsay"></span></div>' +
      '<div class="favstrip" id="lgfavs"></div><div class="lglist" id="lglist"></div><div class="lglist lgbooks" id="lgbooks"></div>' +
      '<div class="lglist lghist" id="lghist"><div class="lgrow" role="button" tabindex="0"><span class="lgname">Bet History</span>' +
      '<span class="lgchev" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M9.5 6.5L15 12l-5.5 5.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></span></div></div></div>';
    document.body.appendChild(page);
    /* a finger on the page is the page's: the board's day swipe never sees it */
    ["touchstart", "touchmove", "touchend"].forEach(function (k) {
      page.addEventListener(k, function (e) { e.stopPropagation(); }, { passive: true });
    });
    var list = page.querySelector("#lglist"), say = page.querySelector("#lgsay"), sayT = null;
    function logo(k) {
      var t = tab(k), im = t && t.querySelector("img");
      return im ? '<img alt="" src="' + im.getAttribute("src") + '">' : "";
    }
    var CHEV = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 9.5L12 15l5.5-5.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    var OPEN = {};
    function draw() {
      var full = starred().length >= MAXSTAR;
      list.innerHTML = NAV.order.map(function (k) {
        var on = !!NAV.star[k], op = !!OPEN[k];
        return '<div class="lgrow' + (op ? " open" : "") + '" data-k="' + k + '"><span class="lglogo">' + logo(k) + '</span><span class="lgname">' + NAMES[k] +
          '</span><button type="button" class="lgchev" aria-expanded="' + op + '" aria-label="' + NAMES[k] + ' season">' + CHEV + '</button>' +
          '<button type="button" class="lgstar' + (on ? " on" : "") + (!on && full ? " full" : "") + '" aria-pressed="' + on +
          '" aria-label="' + (on ? "Take " + NAMES[k] + " out of the nav" : "Put " + NAMES[k] + " in the nav") + '">' + STAR + '</button></div>' +
          (op ? season(k) : "");
      }).join("");
      seatCur();
    }
    /* ---- each league drops down to its own season ----
       The football runs on weeks and its postseason rounds, college on its
       weeks, CONF CHAMPS, BOWLS and the playoff rounds as the page groups
       them, the fights on months with their cards under each, and the NBA on
       months and then its play-in and playoff rounds. The periods come from
       ESPN's own league calendars and the board's rows, never from a date
       written here; a period the board holds no games for yet is shown dim
       and does nothing. A tap opens the league on that period (Jose, Dec 16,
       2026: "add a drop down so we can see the month for some and the others
       who use weeks including playoffs, bowl season"). */
    var CAL = {}, CALASK = {};
    var ESPNSB = "https://site.api.espn.com/apis/site/v2/sports/";
    function ymdNow() { return new Date().toLocaleDateString("en-CA", ET).replace(/-/g, ""); }
    function getJ(u) { return fetch(u, { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }); }
    function calOf(j) { return (((j && j.leagues) || [])[0] || {}); }
    function readCals() {
      if (!CALASK.nfl) {
        CALASK.nfl = 1;
        getJ(ESPNSB + "football/nfl/scoreboard?limit=1&dates=" + ymdNow()).then(function (j) {
          var c = calOf(j).calendar; if (Array.isArray(c) && c.length) { CAL.nfl = c; if (OPEN.nfl) draw(); }
        }).catch(function () { CALASK.nfl = 0; });
      }
      if (!CALASK.ufc) {
        CALASK.ufc = 1;
        /* the next season's cards, the ones not on the board yet */
        getJ(ESPNSB + "mma/ufc/scoreboard?limit=1").then(function (j) {
          var c = calOf(j).calendar; if (Array.isArray(c)) { CAL.ufc = c; if (OPEN.ufc) draw(); }
        }).catch(function () { CALASK.ufc = 0; });
      }
      if (!CALASK.nba) {
        CALASK.nba = 1;
        getJ(ESPNSB + "basketball/nba/scoreboard?limit=1&dates=" + ymdNow()).then(function (j) {
          var L = calOf(j), c = L.calendar, yr = L.season && L.season.year;
          if (!Array.isArray(c) || !c.length) { CALASK.nba = 0; return; }
          nbaCal(c);
          nbaStore(function () { if (OPEN.nba) draw(); });
          CAL.nba = { types: {} };
          if (OPEN.nba) draw();
          /* the season's parts and their dates: regular, play-in, postseason */
          var core = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/" + yr + "/types/";
          [2, 5, 3].forEach(function (t) {
            getJ(core + t + "?lang=en").then(function (y) {
              if (y && y.startDate) { CAL.nba.types[t] = { from: Date.parse(y.startDate), to: Date.parse(y.endDate) }; if (OPEN.nba) draw(); }
            }).catch(function () {});
          });
        }).catch(function () { CALASK.nba = 0; });
      }
    }
    var MO = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
    function etMD(t) { var p = new Date(t).toLocaleDateString("en-US", { timeZone: "America/New_York", month: "numeric", day: "numeric" }).split("/"); return [+p[0], +p[1]]; }
    /* SEP 6–15, NOV 30–DEC 6, JAN 13 */
    function span(a, b) {
      var x = etMD(a), y = etMD(b == null ? a : b);
      if (x[0] === y[0] && x[1] === y[1]) return MO[x[0] - 1] + " " + x[1];
      return MO[x[0] - 1] + " " + x[1] + "–" + (x[0] === y[0] ? "" : MO[y[0] - 1] + " ") + y[1];
    }
    function moName(mk) { return MO[+mk.slice(5) - 1] + " " + mk.slice(0, 4); }
    /* the kickoffs of each week's rows: [first, last] */
    function weekRange(rows) {
      var r = {};
      rows.forEach(function (g) {
        var w = +g[0], t = Date.parse(g[2]);
        if (!r[w]) r[w] = [t, t]; else { r[w][0] = Math.min(r[w][0], t); r[w][1] = Math.max(r[w][1], t); }
      });
      return r;
    }
    /* the cards of one kind (FIGHTKIND names it), oldest first */
    function cardsOf(fk) {
      var keep = FIGHTKIND; FIGHTKIND = fk;
      try { return allCards(); } finally { FIGHTKIND = keep; }
    }
    function periods(k) {
      var out = [];
      if (k === "nfl") {
        var rg = weekRange(SCHED), cur = weekOf(SCHED, WEEKS);
        if (CAL.nfl) {
          CAL.nfl.forEach(function (sec) {
            var reg = /^Regular/i.test(sec.label || ""), post = /^Post/i.test(sec.label || "");
            if (!reg && !post) return;
            if (post) out.push({ head: "PLAYOFFS" });
            (sec.entries || []).forEach(function (e) {
              /* ESPN's own "Jan 13-19"; its end instant is the next morning */
              var from = Date.parse(e.startDate), to = Date.parse(e.endDate) - 8 * 3600e3;
              var said = e.detail ? String(e.detail).replace(/-/g, "–").toUpperCase() : span(from, to);
              if (reg) {
                var w = +e.value;
                out.push({ label: "WEEK " + w, sub: rg[w] ? span(rg[w][0], rg[w][1]) : said, w: w, cur: w === cur, off: !rg[w] });
              } else {
                var nm = String(e.label || "").replace(/ Round$/i, "").replace(/^Conference Championships?$/i, "Conf Champs").toUpperCase();
                /* the round's week on the board, by its name (build/nfl_post.py) */
                var pw = +Object.keys(NFLGRPNAME).filter(function (k) { return NFLGRPNAME[k] === nm; })[0] || 0;
                out.push({ label: nm, sub: pw && rg[pw] ? span(rg[pw][0], rg[pw][1]) : said, w: pw, cur: !!pw && pw === cur, off: !rg[pw] });
              }
            });
          });
        }
        if (!out.length) Object.keys(rg).forEach(function (w) { w = +w; if (w === 19) out.push({ head: "PLAYOFFS" }); out.push({ label: NFLGRPNAME[w] || "WEEK " + w, sub: span(rg[w][0], rg[w][1]), w: w, cur: w === cur }); });
      } else if (k === "cfb") {
        var cr = weekRange(CFBV), cc = cfbNow();
        Object.keys(cr).map(Number).sort(function (a, b) { return a - b; }).forEach(function (w) {
          if (w === 16) out.push({ head: "POSTSEASON" });
          out.push({ label: CFBGRPNAME[w] || "WEEK " + w, sub: span(cr[w][0], cr[w][1]), w: w, cur: w === cc });
        });
      } else if (k === "ufc" || k === "box") {
        var cs = cardsOf(k === "box" ? "box" : "ufc"), soon = Date.now() - 12 * 3600e3, items = [];
        var pick = cs.filter(function (c) { return Date.parse(c[2]) >= soon; })[0] || cs[cs.length - 1];
        var has = {};
        cs.forEach(function (c) {
          has[c[1]] = 1; has[dayKeyOf(c[2])] = 1;
          items.push({ label: String(c[3] || ""), at: c[2], ev: c[1], cur: !!pick && c[1] === pick[1] });
        });
        /* the cards ESPN has set that the board has not drawn yet */
        if (k === "ufc" && CAL.ufc) CAL.ufc.forEach(function (e) {
          var id = (/events\/(\d+)/.exec((e.event && e.event.$ref) || "") || [])[1];
          var at = e.startDate;
          if (!at || (id && has[id]) || has[dayKeyOf(at)] || Date.parse(at) < soon) return;
          items.push({ label: String(e.label || ""), at: at, off: true });
        });
        items.sort(function (a, b) { return Date.parse(a.at) - Date.parse(b.at); });
        var mo = "";
        items.forEach(function (it) {
          var mk = monthKeyOf(it.at);
          if (mk !== mo) { mo = mk; out.push({ head: moName(mk) }); }
          var p = etParts(it.at);
          it.sub = p.day.toUpperCase() + " " + p.date;
          it.card = 1;
          out.push(it);
        });
      } else if (k === "nba") {
        if (!CAL.nba || !NBA.cal) return null;
        var ty = CAL.nba.types, reg2 = ty[2], nowMk = monthKeyOf(new Date().toISOString()), mos = {}, keys = [];
        NBA.cal.forEach(function (d) {
          var t = Date.parse(d[1]);
          if (reg2 && (t < reg2.from || t >= reg2.to)) return;
          var mk = monthKeyOf(d[1]);
          if (!mos[mk]) { mos[mk] = []; keys.push(mk); }
          mos[mk].push(d);
        });
        keys.forEach(function (mk) {
          var ds = mos[mk], t0 = Date.parse(ds[0][1]), t1 = Date.parse(ds[ds.length - 1][1]);
          out.push({ label: moName(mk), sub: span(t0, t1), nba: ds, cur: mk === nowMk });
        });
        /* the Play-In and the playoffs open the moment ESPN files a game in
           them (build/nba.py keeps them in site/nba.json) */
        var within = function (w) { return NBA.cal.filter(function (d) { var t = Date.parse(d[1]); return t >= w.from && t < w.to; }); };
        if (ty[5]) {
          var pin = within(ty[5]);
          out.push({ head: "POSTSEASON" }, pin.length
            ? { label: "PLAY-IN", sub: span(Date.parse(pin[0][1]), Date.parse(pin[pin.length - 1][1])), nba: pin }
            : { label: "PLAY-IN", sub: span(ty[5].from, ty[5].to - 8 * 3600e3), off: true });
        }
        if (ty[3]) {
          if (!ty[5]) out.push({ head: "POSTSEASON" });
          var po = within(ty[3]);
          if (po.length) {
            var pm = {}, pk = [];
            po.forEach(function (d) { var mk = monthKeyOf(d[1]); if (!pm[mk]) { pm[mk] = []; pk.push(mk); } pm[mk].push(d); });
            pk.forEach(function (mk) {
              var ds = pm[mk];
              out.push({ label: moName(mk), sub: span(Date.parse(ds[0][1]), Date.parse(ds[ds.length - 1][1])), nba: ds, cur: mk === nowMk });
            });
          } else {
            ["FIRST ROUND", "CONF SEMIS", "CONF FINALS", "FINALS"].forEach(function (nm, i) {
              out.push({ label: nm, sub: i === 0 ? "FROM " + span(ty[3].from) : (i === 3 ? "BY " + span(ty[3].to - 8 * 3600e3) : "TBD"), off: true });
            });
          }
        }
      }
      return out;
    }
    var PER = {};
    function season(k) {
      var ps = periods(k);
      PER[k] = ps || [];
      if (!ps) return '<div class="lgdrop" data-k="' + k + '"><p class="lgwait">Reading ESPN&hellip;</p></div>';
      if (!ps.length) return '<div class="lgdrop" data-k="' + k + '"><p class="lgwait">Nothing on the board yet</p></div>';
      var card = ps.some(function (p) { return p.card; });
      return '<div class="lgdrop' + (card ? " lgdrop--cards" : "") + '" data-k="' + k + '"><div class="lggrid">' + ps.map(function (p, i) {
        if (p.head) return '<div class="lghd">' + p.head + '</div>';
        /* a long single word (QUARTERFINALS) is set a size down to fit its square */
        return '<button type="button" class="lgper' + (p.cur ? " cur" : "") + (!p.card && /\S{12,}/.test(p.label) ? " long" : "") + (p.off ? " off" : "") + '" data-i="' + i + '"' +
          (p.off ? ' aria-disabled="true"' : "") + '><b>' + p.label.replace(/&/g, "&amp;").replace(/</g, "&lt;") + '</b><small>' + p.sub + '</small></button>';
      }).join("") + '</div></div>';
    }
    /* an opened list shows its current period, not the season's first */
    function seatCur() {
      list.querySelectorAll(".lgdrop").forEach(function (d) {
        var c = d.querySelector(".lgper.cur");
        if (!c) return;
        /* the fights keep the month's name in sight above the card */
        var at = c, h = c;
        while ((h = h.previousElementSibling)) { if (h.classList.contains("lghd")) { at = h; break; } if (!d.classList.contains("lgdrop--cards")) break; }
        d.scrollTop = Math.max(0, at.offsetTop - 8);
      });
    }
    function openAt(k, p) {
      var t = tab(k);
      if (!t || !p || p.off) return;
      t.click();
      var st = stateNow();
      if (k === "nfl") { st.week = p.w; st.day = "W" + p.w; }
      else if (k === "cfb") { st.cfbWeek = p.w; st.day = "W" + p.w; }
      else if (k === "ufc" || k === "box") { st.ev = p.ev; st.day = st.mmaMonth = monthKeyOf(p.at); }
      else if (k === "nba") {
        /* the month's next game day, or its first when the month is past */
        var now = Date.now() - 6 * 3600e3, d = p.nba.filter(function (x) { return Date.parse(x[1]) >= now; })[0] || p.nba[0];
        nbaWindow(Date.parse(d[1])); st.day = d[0];
      }
      commit(st);
    }
    function hint(s) {
      say.textContent = s; say.classList.add("on");
      clearTimeout(sayT); sayT = setTimeout(function () { say.classList.remove("on"); }, 2400);
    }
    /* one star a second: a brush of the thumb tapped two stars 330 ms apart
       on his phone and changed his nav (Jose, Dec 16, 2026) */
    var starAt = 0;
    function toggle(k, e) {
      if (Date.now() - starAt < 1000) return;
      if (NAV.star[k]) { delete NAV.star[k]; starAt = Date.now(); }
      else if (starred().length >= MAXSTAR) { hint("The nav is full: unstar one first"); return; }
      else { NAV.star[k] = 1; starAt = Date.now(); }
      save(e); draw(); layout();
    }
    /* a tap opens the league; held, the row lifts and follows the finger */
    var drag = null, holdT = null, down = null;
    list.addEventListener("pointerdown", function (e) {
      var row = e.target.closest(".lgrow");
      if (!row || e.button > 0) return;
      if (e.target.closest(".lgstar")) return;
      down = { row: row, x: e.clientX, y: e.clientY, id: e.pointerId, moved: false, real: e.isTrusted };
      clearTimeout(holdT);
      holdT = setTimeout(function () {
        if (!down || down.moved) return;
        /* a row is dragged with every list folded, so the rows are all the list holds */
        OPEN = {};
        list.querySelectorAll(".lgdrop").forEach(function (d) { d.remove(); });
        list.querySelectorAll(".lgrow.open").forEach(function (x) {
          x.classList.remove("open"); var c = x.querySelector(".lgchev"); if (c) c.setAttribute("aria-expanded", "false");
        });
        var r = row.getBoundingClientRect();
        drag = { row: row, y0: down.y, top0: r.top, h: r.height, real: down.real };
        try { row.setPointerCapture(down.id); } catch (e2) {}
        row.classList.add("lift"); list.classList.add("dragging");
        if (navigator.vibrate) navigator.vibrate(10);
      }, 280);
    });
    list.addEventListener("pointermove", function (e) {
      if (down && !drag && Math.abs(e.clientY - down.y) + Math.abs(e.clientX - down.x) > 8) { down.moved = true; clearTimeout(holdT); }
      if (!drag) return;
      var dy = e.clientY - drag.y0;
      drag.row.style.transform = "translateY(" + dy + "px)";
      /* past a neighbor's middle, the two trade places */
      var rows = [].slice.call(list.children), i = rows.indexOf(drag.row);
      var mid = drag.top0 + drag.h / 2 + dy;
      var prev = rows[i - 1], next = rows[i + 1];
      if (prev && mid < prev.getBoundingClientRect().top + prev.offsetHeight / 2) {
        list.insertBefore(drag.row, prev);
        drag.y0 -= prev.offsetHeight; drag.top0 -= prev.offsetHeight;
        drag.row.style.transform = "translateY(" + (e.clientY - drag.y0) + "px)";
      } else if (next && mid > next.getBoundingClientRect().top + next.offsetHeight / 2) {
        list.insertBefore(next, drag.row);
        drag.y0 += next.offsetHeight; drag.top0 += next.offsetHeight;
        drag.row.style.transform = "translateY(" + (e.clientY - drag.y0) + "px)";
      }
      /* the nav follows the list while the row is still held (Jose, Dec 16,
         2026: "when they are starred they should switch too") */
      var live = [].map.call(list.children, function (r) { return r.dataset.k; });
      if (live.join() !== NAV.order.join()) { NAV.order = live; drag.row._moved = true; layout(); }
    });
    function end(e) {
      clearTimeout(holdT);
      if (drag) {
        var row = drag.row, real = drag.real;
        drag = null;
        row.classList.remove("lift"); list.classList.remove("dragging");
        row.style.transform = "";
        var order = [].map.call(list.children, function (r) { return r.dataset.k; });
        var moved = row._moved || order.join() !== NAV.order.join();
        row._moved = false;
        if (moved) { NAV.order = order; save({ isTrusted: real }); layout(); }
        down = null;
        if (e) { list._noTap = true; setTimeout(function () { list._noTap = false; }, 50); }
        return;
      }
      down = null;
    }
    list.addEventListener("pointerup", end);
    list.addEventListener("pointercancel", function () { end(null); });
    list.addEventListener("contextmenu", function (e) { e.preventDefault(); });
    list.addEventListener("click", function (e) {
      if (list._noTap) return;
      var per = e.target.closest(".lgper");
      if (per) {
        var dk = per.closest(".lgdrop").dataset.k;
        openAt(dk, (PER[dk] || [])[+per.dataset.i]);
        return;
      }
      var st = e.target.closest(".lgstar"), row = e.target.closest(".lgrow");
      if (!row) return;
      if (st) { toggle(row.dataset.k, e); return; }
      /* the row, or its chevron, folds the season open or shut */
      var k = row.dataset.k;
      if (OPEN[k]) delete OPEN[k]; else OPEN[k] = 1;
      draw();
    });
    /* Sportsbooks, under the leagues in a card of its own, folded until he
       opens it: DraftKings, Fanatics and Caesars, each with its refresh and
       its switch (36-app-7.js keeps both: window._bkOn/_bkSet/_bkRefresh) */
    var bkList = page.querySelector("#lgbooks"), BKOPEN = false;
    var BKS = [["dk", "DraftKings", "draftkings.svg"], ["fan", "Fanatics", "fanatics.svg"], ["czr", "Caesars", "caesars.webp"]];
    var RFI = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/></svg>';
    function bkDraw() {
      var on = window._bkOn || function () { return true; }, busy = window._bkBusy || function () { return false; };
      bkList.innerHTML = '<div class="lgrow lgbkhd' + (BKOPEN ? " open" : "") + '"><span class="lgname">Sportsbooks</span>' +
        '<button type="button" class="lgchev" aria-expanded="' + BKOPEN + '" aria-label="Sportsbooks">' + CHEV + '</button></div>' +
        (BKOPEN ? BKS.map(function (b) {
          var k = b[0], o = on(k);
          return '<div class="lgrow lgbk" data-bk="' + k + '"><span class="lglogo lglogo--' + k + '"><img alt="" src="/ico/books/' + b[2] + '"></span>' +
            '<span class="lgname">' + b[1] + '</span>' +
            '<button type="button" class="lgrf' + (busy(k) ? " busy" : "") + '" aria-label="Refresh ' + b[1] + '"' + (o ? "" : " disabled") + '>' + RFI + '</button>' +
            '<button type="button" class="lgtg' + (o ? " on" : "") + '" role="switch" aria-checked="' + o + '" aria-label="' + b[1] + '"></button></div>';
        }).join("") : "");
    }
    bkList.addEventListener("click", function (e) {
      var bk = e.target.closest(".lgbk");
      if (e.target.closest(".lgbkhd")) { BKOPEN = !BKOPEN; bkDraw(); return; }
      if (!bk) return;
      var k = bk.dataset.bk;
      if (e.target.closest(".lgtg") && window._bkSet) { window._bkSet(k, !window._bkOn(k), e); return; }
      if (e.target.closest(".lgrf") && window._bkRefresh) { window._bkRefresh(k); bkDraw(); }
    });
    /* Bet History, a card of its own under Sportsbooks: every settled
       ticket, by a range of days (Dec 25, 2026; the sheet is the tracker's,
       36-app-7.js: window._betHistory) */
    page.querySelector("#lghist").addEventListener("click", function () { if (window._betHistory) window._betHistory(); });
    window._lgBooks = function () { if (!page.hidden) bkDraw(); };
    window._lgSync = function () {
      var on = sport === "leagues";
      if (on) bkDraw();
      if (on) readCals();
      if (on && page.hidden) draw();
      page.hidden = !on;
      document.documentElement.classList.toggle("lgon", on);
    };
    window._navLayout = layout;
    window._navState = function () { return JSON.parse(JSON.stringify(NAV)); };
    /* this device only: never a write to the site */
    window._navSet = function (n) { var c = clean(n); if (c) { NAV = c; try { localStorage.setItem(KEY, JSON.stringify(NAV)); } catch (e) {} draw(); layout(); } };
    layout();
    window._lgSync();
  })();

  var spHold = false, spOver = null, spMoved = false;
  function spNearest(x) {
    var best = null, gap = Infinity;
    sbar.querySelectorAll(".sptab:not([hidden])").forEach(function (t) {
      var r = t.getBoundingClientRect(), d = Math.abs(x - (r.left + r.width / 2));
      if (d < gap) { gap = d; best = t; }
    });
    return best;
  }
  function spShow(t) {
    sbar.querySelectorAll(".sptab").forEach(function (x) {
      x.setAttribute("aria-selected", x === t ? "true" : "false");
    });
    seatMark(t);
  }
  /* the mark under the finger, wherever the finger is -- not snapped to a
     pill. It may not leave the bar, so it is held between its two ends. */
  function markAt(x) {
    var b = sbar.getBoundingClientRect(), w = spmark.offsetWidth || 57;
    var lo = 5, hi = b.width - w - 5;
    var at = x - b.left - w / 2;
    spmark.style.transform =
      "translateX(" + Math.max(lo, Math.min(hi, at)) + "px)";
  }
  sbar.addEventListener("pointerdown", function (e) {
    if (!e.target.closest(".sptab") && e.target !== sbar) return;
    spHold = true; spMoved = false;
    spOver = spNearest(e.clientX);
    /* held only. The ease is left on, so a tap glides across rather than
       snapping (Jose, Sep 22, 2026: "it's not smooth from one tab to the
       other") */
    spmark.classList.add("spmark--held");
    spShow(spOver);
  });
  window.addEventListener("pointermove", function (e) {
    if (!spHold) return;
    if (!spMoved) { spMoved = true; spmark.classList.add("spmark--scrub"); }
    var t = spNearest(e.clientX);            /* the picture under it lights up */
    if (t !== spOver) {
      spOver = t;
      markSize(t);                           /* and the glass grows to it */
      sbar.querySelectorAll(".sptab").forEach(function (x) {
        x.setAttribute("aria-selected", x === t ? "true" : "false");
      });
    }
    markAt(e.clientX);                       /* it rides the finger */
  });
  window.addEventListener("pointerup", function () {
    if (!spHold) return;
    spHold = false;
    /* the ease comes back first, so the mark snaps to the nearest pill
       rather than jumping to it */
    spmark.classList.remove("spmark--scrub");
    spmark.classList.remove("spmark--held");
    seatMark(spOver);
    /* and it commits, on release. A tap that never moved is left to its own
       click; a drag has to be told, because the click lands where it started. */
    if (spMoved && spOver && !isCur(spOver)) { spOver.click(); }
  });
  window.addEventListener("pointercancel", function () {
    if (!spHold) return;
    spHold = false;
    spmark.classList.remove("spmark--held", "spmark--scrub");
    requestAnimationFrame(markNow);
  });

  /* ---- double tap the mark: go and get what the day is missing ----------
     A price is missing when the board holds no moneyline for an event and
     nothing under it either. An event already over is never asked about --
     its price is the one it closed at. If the open day has nothing to ask
     for, the next day that does is taken (Jose, Sep 23, 2026: "it nothing on
     the day it takes the next day"), and it is the same job for football and
     for fights, which is all three sports the board carries.

     The tap is caught on the way down and held for a moment, because a single
     tap on this pill opens the form and a double tap must not: the first tap
     only becomes a sport change once the moment has passed without a second
     (Jose, Sep 23, 2026: "workds on the double tab"). */
  var formTab = sbar.querySelector('.sptab[data-sp="form"]');
  /* the form tab left the nav (Dec 16, 2026); the fills and the asking below
     belong to every icon, so they run without it */
  {
    /* each icon keeps its own fill, so the day, the NFL week and the wallet
       can all be asking at once and each shows its own (Jose, Oct 1, 2026:
       "why? it's so different asks") */
    function fillFor(tab) {
      if (tab._fill) return tab._fill;
      var el = document.createElement("span");
      el.className = "spfill";
      el.innerHTML = "<i></i>";
      tab.appendChild(el);
      tab._fill = { el: el, bar: el.querySelector("i"), tab: tab };
      return tab._fill;
    }
    /* the fill is the picture's own shape, in the picture's own place */
    function fillSeat(u) {
      var img = u.tab.querySelector("img, svg") || u.tab;
      var r = img.getBoundingClientRect(), t = u.tab.getBoundingClientRect();
      /* the picture's own box, not its padding and ring: measured with them,
         the fill came out a quarter bigger than the logo on every icon
         (Jose, Oct 6, 2026: "why the fill is larger than the logo?") */
      var cs = getComputedStyle(img), px = function (v) { return parseFloat(v) || 0; };
      var w = r.width - px(cs.paddingLeft) - px(cs.paddingRight) - px(cs.borderLeftWidth) - px(cs.borderRightWidth);
      var h = r.height - px(cs.paddingTop) - px(cs.paddingBottom) - px(cs.borderTopWidth) - px(cs.borderBottomWidth);
      u.el.style.width = w + "px";
      u.el.style.height = h + "px";
      /* in shares of the tab, not pixels: the tabs change width when one is
         picked, and a pixel seat left the fill beside its icon -- a green
         block by the CFP shield and a grey keypad off the bar's end (Jose,
         Oct 24, 2026: "this is a joke right?") */
      u.el.style.left = t.width ? (100 * (r.left - t.left + r.width / 2) / t.width) + "%" : "50%";
      u.el.style.top = t.height ? (100 * (r.top - t.top + r.height / 2) / t.height) + "%" : "50%";
      var m = "none";
      if (img.tagName === "IMG") m = "url('" + img.getAttribute("src") + "')";
      else if (img.tagName.toLowerCase() === "svg") {
        /* the day page's calendar is drawn inline: its own shape, as a picture,
           is the mask, so the fill stays inside the icon */
        var c = img.cloneNode(true);
        c.setAttribute("xmlns", "http://www.w3.org/2000/svg");
        c.setAttribute("width", w); c.setAttribute("height", h);
        m = "url(\"data:image/svg+xml;utf8," + encodeURIComponent(new XMLSerializer().serializeToString(c)) + "\")";
      }
      u.el.style.setProperty("--m", m);
    }
    function fillAt(u, pc, how) {
      u.el.classList.remove("spfill--ok", "spfill--none", "spfill--bad");
      if (how) u.el.classList.add("spfill--" + how);
      u.bar.style.height = pc + "%";
    }
    /* the colour stays: it is the day's standing until the next asking, not
       a flash (Jose, Sep 23, 2026: "does it stay?") */
    function fillDone(u, how) {
      u.done = true;
      fillAt(u, 100, how);
      /* complete: the icon stays green until the last game it asked about is
         over, through reloads, so he knows it is up to date and need not tap
         again (Jose, Oct 3, 2026) */
      var key = u.tab && u.tab.dataset && u.tab.dataset.sp;
      if (!key) return;
      var G = greens();
      /* green (complete) and grey (something still outstanding) are both kept,
         each with its colour, until the games are over; red is not */
      if ((how === "ok" || how === "none") && u.until > Date.now()) G[key] = { until: u.until, how: how }; else delete G[key];
      try { localStorage.setItem("arena.greens", JSON.stringify(G)); } catch (e) {}
    }
    function greens() {
      var G = {};
      try { G = JSON.parse(localStorage.getItem("arena.greens") || "{}") || {}; } catch (e) {}
      Object.keys(G).forEach(function (k) {
        if (typeof G[k] === "number") G[k] = { until: G[k], how: "ok" };
        if (!G[k] || G[k].until < Date.now()) delete G[k];
      });
      return G;
    }
    /* the icons that are still green from an earlier tap, as the page opens
       and every minute after (each goes when its games are over) */
    function greensDraw() {
      var G = greens();
      sbar.querySelectorAll(".sptab").forEach(function (t) {
        var k = t.dataset.sp;
        if (G[k]) {
          var u = fillFor(t);
          if (u.done === false) return;          /* a tap is running */
          fillSeat(u); u.el.classList.add("spfill--on"); u.done = true; u.until = G[k].until;
          fillAt(u, 100, G[k].how);
        }
      });
    }
    setTimeout(greensDraw, 600);
    (window.GAMEBEAT = window.GAMEBEAT || []).push(greensDraw);   /* with each live reading, not every minute */
    function fillStart(tab) {
      var u = fillFor(tab);
      u.done = false;
      fillSeat(u);
      u.el.classList.add("spfill--on");
      fillAt(u, 0);
      /* a fetch that has nothing to ask finishes before the next frame: the
         opening rise must not pull a finished fill back down (Oct 3, 2026:
         the ROUND card's fill sat at the bottom) */
      requestAnimationFrame(function () { if (!u.done) fillAt(u, 14); });
      return u;
    }

    /* what the board already holds for one event */
    function heldFor(id) {
      var ml = false;
      [[SCHED, 9], [CFB, 10], [FIGHTS, 8]].forEach(function (pair) {
        (pair[0] || []).forEach(function (row) {
          if (String(row[1]) !== String(id)) return;
          for (var k = 0; k < 4; k++) if (row[pair[1] + k]) ml = true;
        });
      });
      return { ml: ml, props: !!(PROPS[id] || FPROPS[id]) };
    }
    /* every card on the open day that is still short of a price */
    /* every price a card carries. A game is whole only when each one is on
       the card, or DraftKings itself has been asked and does not offer it
       (Jose, Sep 23, 2026: "for each card what do we get?" and "some can be
       not offered, how will that be determined?").
         NFL and college, both sides: moneyline, 1+ and 2+ passing TD,
           1+ rushing TD, head-to-head -- fourteen.
         UFC, both fighters: moneyline, KO/TKO, submission, decision on the
           card, and every market on the fight sheet. */
    var BOUTKEYS = ["ko", "sub", "dec", "koonly", "subonly", "deconly", "finishonly", "rd1only",
      "ud", "sdmd", "kosub", "finish", "kodec", "subdec", "cards", "rd1", "kord1", "subrd1",
      "anykord1", "anysubrd1", "rd2", "kord2", "subrd2", "anykord2", "anysubrd2", "rd3", "kord3",
      "subrd3", "anykord3", "anysubrd3", "rd12", "rdlastdec", "anyko", "anysub", "anydec", "dist",
      "nodist", "anyud", "anysdmd", "first60", "last10"];
    var ASKED = {};                 /* events DraftKings has answered for this visit */
    function mlRow(id) {
      var got = null;
      [[SCHED, 9], [CFB, 10], [FIGHTS, 8]].forEach(function (pair) {
        (pair[0] || []).forEach(function (row) {
          if (String(row[1]) === String(id)) got = [row[pair[1]], row[pair[1] + 2]];
        });
      });
      return got || [null, null];
    }
    function isWhole(c, id) {
      var has = function (x) { return !!(x && (typeof x === "string" ? x : x[0])); };
      var ml = mlRow(id);
      if (!ml[0] || !ml[1]) return false;
      if (c.dataset.bout) {
        var f = FPROPS[id];
        if (!f) return false;
        for (var k = 0; k < BOUTKEYS.length; k++) {
          var v = f[BOUTKEYS[k]];
          if (!v) return false;
          for (var m = 0; m < v.length; m++) if (!has(v[m])) return false;
        }
        return true;
      }
      var p = PROPS[id];
      if (!p) return false;
      var at = function (rows, side, n) { return has(rows && rows[side] && rows[side][n]); };
      return at(p.ptd, 0, 0) && at(p.ptd, 1, 0) && at(p.ptd, 0, 1) && at(p.ptd, 1, 1) &&
             at(p.atd, 0, 0) && at(p.atd, 1, 0) &&
             has(p.h2h && p.h2h[0]) && has(p.h2h && p.h2h[1]);
    }
    function shortOfPrice() {
      var out = [], seen = {};
      document.querySelectorAll(".gcard[data-espn], .gcard[data-bout]").forEach(function (c) {
        var id = c.dataset.espn || c.dataset.bout;
        if (!id || seen[id]) return;
        if (c.dataset.settled === "1" || c.dataset.settledBout === "1" ||
            c.classList.contains("done")) return;
        if (ASKED[id] || isWhole(c, id)) return;
        seen[id] = 1;
        out.push(c);
      });
      return out;
    }
    /* every card on the open day whose game is not over: a double tap reads
       all of them again, so a price that has moved since the sweep is
       brought up to date, not only one that was never there
       (Jose, Sep 25, 2026: "if there are changes re seed those changes") */
    function stillOpen() {
      var out = [], seen = {};
      document.querySelectorAll(".gcard[data-espn], .gcard[data-bout]").forEach(function (c) {
        var id = c.dataset.espn || c.dataset.bout;
        if (!id || seen[id]) return;
        if (c.dataset.settled === "1" || c.dataset.settledBout === "1" ||
            c.classList.contains("done")) return;
        seen[id] = 1;
        out.push(c);
      });
      return out;
    }
    /* the next slot on the rail, whatever the rail is counting in */
    function stepDay() {
      var tabs = [].slice.call(dbar.querySelectorAll(".dtab"));
      for (var i = 0; i < tabs.length - 1; i++) {
        if (tabs[i].dataset.day !== day) continue;
        day = tabs[i + 1].dataset.day;
        markDay();
        render();
        return true;
      }
      return false;
    }

    /* what the files did not hold is asked of DraftKings itself: /ask starts
       a run on GitHub for just these events, and the page watches for its
       answer. The bar climbs green while it waits; it only finishes green
       when every one came back priced, grey when the run finished short,
       red when the asking or the run failed (Jose, Sep 23, 2026: "while
       fetching it doesn't turn all the way green until it gets the status
       back") */
    function askDK(cards, u) {
      var ids = [], seen = {};
      cards.forEach(function (c) {
        var id = c.dataset.espn || c.dataset.bout;
        if (id && !seen[id]) { seen[id] = 1; ids.push(id); }
      });
      var t0 = Date.now(), LIMIT = 240000;   /* the store can lag a minute behind a finished run: red only if it truly failed */
      var climb = function () {
        var p = Math.min(1, (Date.now() - t0) / 60000);
        fillAt(u, Math.round(40 + 52 * (1 - Math.pow(1 - p, 2))), "ok");
      };
      fillAt(u, 40, "ok");
      fetch("ask", { method: "POST", headers: { "content-type": "application/json" },
                     body: JSON.stringify({ games: ids.slice(0, 40) }) })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (run) {
          if (!run || !run.key) { fillDone(u, "bad"); return; }
          var look = function () {
            climb();
            fetch("ask?key=" + encodeURIComponent(run.key), { cache: "no-store" })
              .then(function (r) { return r.ok ? r.json() : null; })
              .then(function (st) {
                if (st && st.prices) Object.keys(st.prices).forEach(function (id) { window._seatAsked(id, st.prices[id]); });
                if (st && st.state === "done" && st.prices) Object.keys(st.prices).forEach(function (id) { ASKED[id] = 1; });
                /* green: read, and every price on every card it asked about is
                   there; grey: read, with something still missing; red: the
                   read failed (Jose, Sep 28, 2026: "green is both -- all prices
                   present and updated -- if not, then gray") */
                if (st && st.state === "done") {
                  var whole = cards.every(function (c) { return isWhole(c, c.dataset.espn || c.dataset.bout); });
                  fillDone(u, whole ? "ok" : "none"); return;
                }
                if (st && st.state === "failed") { fillDone(u, "bad"); return; }
                if (Date.now() - t0 > LIMIT) { fillDone(u, "bad"); return; }
                setTimeout(look, 3000);
              })
              .catch(function () {
                if (Date.now() - t0 > LIMIT) { fillDone(u, "bad"); return; }
                setTimeout(look, 3000);
              });
          };
          setTimeout(look, 2500);
        })
        .catch(function () { fillDone(u, "bad"); });
    }

    window._askDay = function (tab) { askDay(tab); };
    /* the NFL shield, double tapped: every game of the week we are on that is
       still short of a price, asked of DraftKings there and then, whatever day
       is open; the fill rides the shield (Jose, Oct 1, 2026) */
    window._askWeek = function (tab, league) {
      var u = fillStart(tab);
      if (navigator.onLine === false) { fillDone(u, "none"); return; }
      var now = Date.now(), short = [];
      if (league === "nba") { askNba(u); return; }
      if (league === "mma") {
        /* the next card: every bout on it still to start and short of a price */
        var bouts = (typeof FIGHTS === "object" ? FIGHTS : []).filter(function (f) { return Date.parse(f[2]) > now; });
        if (!bouts.length) { fillDone(u, "none"); return; }
        var first = bouts.reduce(function (a, f) { return Date.parse(f[2]) < Date.parse(a[2]) ? f : a; });
        u.until = Math.max.apply(null, bouts.filter(function (f) { return f[0] === first[0]; }).map(function (f) { return Date.parse(f[2]); })) + 4 * 3600000;
        short = bouts.filter(function (f) { return f[0] === first[0] && !isWhole({ dataset: { bout: String(f[1]) } }, String(f[1])); })
          .map(function (f) { return { dataset: { bout: String(f[1]) } }; });
      } else {
        var src = league === "cfb" ? (typeof CFB === "object" ? CFB : []) : (typeof SCHED === "object" ? SCHED : []);
        var rows = src.filter(function (r) { return Date.parse(r[2]) > now; });
        if (!rows.length) { fillDone(u, "none"); return; }
        var wk = Math.min.apply(null, rows.map(function (r) { return r[0]; }));
        u.until = Math.max.apply(null, rows.filter(function (r) { return r[0] === wk; }).map(function (r) { return Date.parse(r[2]); })) + 4 * 3600000;
        short = rows.filter(function (r) {
          return r[0] === wk && !isWhole({ dataset: { espn: String(r[1]) } }, String(r[1]));
        }).map(function (r) { return { dataset: { espn: String(r[1]) } }; });
      }
      /* every game of the week goes too, short ones first, so the tap's run
         checks each card's quarterback against the one DraftKings prices
         (Jose, Oct 3, 2026: "remember the Bagent thing") */
      if (league !== "mma") {
        var have = {}; short.forEach(function (c) { have[c.dataset.espn] = 1; });
        rows.filter(function (r) { return r[0] === wk && !have[String(r[1])]; })
          .forEach(function (r) { short.push({ dataset: { espn: String(r[1]) } }); });
        short = short.slice(0, 40);
      }
      if (!short.length) { fillDone(u, "ok"); return; }
      fillAt(u, 28);
      askDK(short, u);
    };
    /* the NBA ball, double tapped: every game on the NBA cards not yet
       started goes to /ask like the other leagues' games; the run's save job
       reads the NBA cards again (nba_cards.py, nba_reads.py, ticket.py) and
       deploys, and the fill finishes green when a newer nba_cards.json is
       here -- grey if none came within six minutes, red if the run failed */
    function askNba(u) {
      var G = window._nbac ? window._nbac.games() : {}, now = Date.now(), ids = [];
      Object.keys(G).forEach(function (id) { if (Date.parse(G[id].when) > now - 3 * 3600000) ids.push(id); });
      ids.sort(function (a, b) { return Date.parse(G[a].when) - Date.parse(G[b].when); });
      if (!ids.length) { fillDone(u, "none"); return; }
      u.until = Math.max.apply(null, ids.map(function (id) { return Date.parse(G[id].when); })) + 4 * 3600000;
      var was = window._nbac.at(), t0 = Date.now(), LIMIT = 360000;
      fillAt(u, 28);
      fetch("ask", { method: "POST", headers: { "content-type": "application/json" },
                     body: JSON.stringify({ games: ids.slice(0, 40) }) })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (run) {
          if (!run || !run.key) { fillDone(u, "bad"); return; }
          var look = function () {
            var p = Math.min(1, (Date.now() - t0) / 150000);
            fillAt(u, Math.round(40 + 52 * (1 - Math.pow(1 - p, 2))), "ok");
            fetch("ask?key=" + encodeURIComponent(run.key), { cache: "no-store" })
              .then(function (r) { return r.ok ? r.json() : null; })
              .then(function (st) {
                if (st && st.state === "failed") { fillDone(u, "bad"); return; }
                return fetch("nba_cards.json?t=" + Date.now(), { cache: "no-store" })
                  .then(function (r) { return r.ok ? r.json() : null; })
                  .then(function (j) {
                    if (j && j.at && j.at !== was && Date.parse(j.at) >= t0 - 120000) {
                      window._nbac.reload(); fillDone(u, "ok"); return;
                    }
                    if (Date.now() - t0 > LIMIT) { fillDone(u, "none"); return; }
                    setTimeout(look, 8000);
                  });
              })
              .catch(function () {
                if (Date.now() - t0 > LIMIT) { fillDone(u, "bad"); return; }
                setTimeout(look, 8000);
              });
          };
          setTimeout(look, 5000);
        })
        .catch(function () { fillDone(u, "bad"); });
    }
    function askDay(tab) {
      /* the first of the two taps lit this pill on the way down; the board
         never changed, so the light goes back to the sport that is open */
      sbar.querySelectorAll(".sptab").forEach(function (x) {
        x.setAttribute("aria-selected", isCur(x) ? "true" : "false");
      });
      /* quick out to the goggles on the press, slow and smooth on the way
         back (Jose, Sep 23, 2026: "responsive to get there... slow on the
         way back... smoother and slower") */
      spmark.classList.add("spmark--back");
      markNow();
      spmark.addEventListener("transitionend", function off() {
        spmark.classList.remove("spmark--back");
        spmark.removeEventListener("transitionend", off);
      });
      var u = fillStart(tab || dbar.querySelector('.dtab[aria-selected="true"]') || formTab);
      /* the day: until its last start, plus four hours */
      u.until = 0;
      document.querySelectorAll(".gcard[data-kick]").forEach(function (c) {
        var k0 = Date.parse(c.dataset.kick) + 4 * 3600000;
        if (k0 > u.until) u.until = k0;
      });
      /* nothing to ask with: grey, and no red, because nothing failed
         (Jose, Sep 23, 2026: "if offiline grey") */
      if (navigator.onLine === false) { fillDone(u, "none"); return; }
      var cards = stillOpen(), hops = 0;
      while (!cards.length && hops < 6 && stepDay()) { cards = stillOpen(); hops++; }
      /* nothing short of a price: the day is complete, and that is green */
      if (!cards.length) {
        fillDone(u, document.querySelector(".gcard[data-espn], .gcard[data-bout]") ? "ok" : "none");
        return;
      }
      var done = 0, got = 0, bad = 0;
      fillAt(u, 28);
      Promise.all(cards.map(function (c) {
        var id = c.dataset.espn || c.dataset.bout;
        var was = heldFor(id);
        delete CARDDONE[id];             /* ask again: that is what this is for */
        return pullCard(c).then(function (how) {
          if (how === "bad") { bad++; return; }
          var now = heldFor(id);
          if ((now.ml && !was.ml) || (now.props && !was.props)) got++;
        }).then(function () {
          done++;
          fillAt(u, 28 + Math.round(done / cards.length * 68));
        });
      })).then(function () {
        /* green is the day complete -- 128 of 128 -- grey is some still
           missing after the asking, red is a fetch that failed
           (Jose, Sep 23, 2026: "once we get 128 out of 128... if not grey,
           if failing red") */
        askDK(stillOpen(), u);
      });
    }

    if (formTab) {
    var tapWait = 0, tapPass = false;
    /* ---- long press the mark: ALL / HOT / NOT / OUT rise above the nav ----
       Held, the four come up in their own glass bar just over the floating
       nav; the finger slides up onto one and lets go to open it, or lets go
       anywhere else and the bar sinks back (Jose, Sep 23, 2026). */
    var pop = document.createElement("div");
    pop.className = "fview fpop";
    /* HOT wears the flame from the reactions set, not the word
       (Jose, Sep 25, 2026) */
    pop.innerHTML = [["all", "All"], ["hot", "Hot"], ["not", "Not"], ["out", "Out"]].map(function (v) {
      /* NOT the worried face he sent; OUT the board's own band-aid */
      var face = v[0] === "hot" ? '<img class="fpopico" src="data:image/png;base64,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" alt="Hot">'
               : v[0] === "not" ? '<img class="fpopico" src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAFoAAABaCAYAAAA4qEECAAABdWlDQ1BrQ0dDb2xvclNwYWNlRGlzcGxheVAzAAAokXWQvUvDUBTFT6tS0DqIDh0cMolD1NIKdnFoKxRFMFQFq1OafgltfCQpUnETVyn4H1jBWXCwiFRwcXAQRAcR3Zw6KbhoeN6XVNoi3sfl/Ticc7lcwBtQGSv2AijplpFMxKS11Lrke4OHnlOqZrKooiwK/v276/PR9d5PiFlNu3YQ2U9cl84ul3aeAlN//V3Vn8maGv3f1EGNGRbgkYmVbYsJ3iUeMWgp4qrgvMvHgtMunzuelWSc+JZY0gpqhrhJLKc79HwHl4plrbWD2N6f1VeXxRzqUcxhEyYYilBRgQQF4X/8044/ji1yV2BQLo8CLMpESRETssTz0KFhEjJxCEHqkLhz634PrfvJbW3vFZhtcM4v2tpCAzidoZPV29p4BBgaAG7qTDVUR+qh9uZywPsJMJgChu8os2HmwiF3e38M6Hvh/GMM8B0CdpXzryPO7RqFn4Er/QcXKWq8UwZBywAAADhlWElmTU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAAqACAAQAAAABAAAAWqADAAQAAAABAAAAWgAAAABqtKmNAAA16ElEQVR4AdWdB7xfxXXnz7+XV/Sk99TLU29IYDXUESAMBkQxNrjExllvEq8/WWeTzQfHm8RZbCc4iZOY2MnGxmE3sePFQbENmI5tBBbNSCABEuoV9fr6v//3+zv3f5+ehARIyGXn6f7vvXNnzpz5zZkzZ87MvYrY/z8hCavR07CbO03cr11U5NeMo2TdmDH9m0cPH1GKRSd1dXeOKZerI6vlcqZaKI61arUX6GjVOY9EE8mdsVisLRqxo+l0ZlMyEt+WTKW2bHzllTY7cKDr16V+v3qgR43qP3bC2IWFQv6SZGPjzAmTJ40fNW7s8ERjQ7wYM4sn45YA30hFkFX5MwuZ1jVPeEZ8pWKRKjHlSjXX3XNgx65d2zdt2ri2mOt6rpqP/Hj3E08cIHmZ41cSQp5/uYUPGjR4xOSJS0vJ2PtGTxx/yaTp04fXtfSPx+syFk+lLZZKWCKdsUgsauWqAIS9SMCqX/LTK9uAjKRbNBK1mNKUK1YqlqzQk7d8kaO7s5pr6ziw4/WNLx3atef+VHvPirUPP7zpl1vhE8LxSym3bubMC1ua+39i4PChN067ePbYgaNHGWBbpD5jlkxYCXktg1sFsFAZvQBWAbviIh21ShTRrqBBQL8q2eaMTOvKwZZukZTHasBXpWNKZat291iip2hdbxw8uGXdq090HO24+4Vvf/tZkud/GZUPxOQXW1J0xJwZi6NDBn5mxNSpl108f+6Auub+VohFrJqKW144AEYBySwBcAyY4jF0RhWwJK2ECJIaKo1qDWCdJScVnfkngBUjFSINonuakJ8IjVe2ONeZRNKq+bwlKad4rD2/fvXLzx/evfcbux945EcHfsH6/BcKdN20aRe2jhv1Z6MmTbzugiuWJKvZtCUyKcuVS5aXXo1KNQgVgIWTqgOKdCqOI16JIKV6IAiDAP4mda2zgqfVWclERKFXyiM0Xski8ZhVoKGeEo9HoFu1DBlixbKVj3fY5pdfee7Q7n1fev6fvvUYuX00cDrn8afG2XmkKFItLUNHzZ/z2ZFTp9x68dJLBkQb662IiJXp/iUBLHkDZPVqCaQzwbkE3iUeBdKLMIJmnGpHOAtqcO8FWMVEiY0xvCHXuvXnQRqpEkohn0Y/NaAaQtonBqEKqkiFxuBBuGZicevZf7i0de26h9q27/38c3fd9aronc9A1c5vGL5gweUTF879zsJlV984ZeG8TC6VtDylFKhlGVQlxYb+DBATAII5AELqoFdCiRXQtafOJLcOkG50GZh4ohmAXKYcqW8HW4nUiCqLoLS68jyUWcUeLHJfAOgSxJLZdHRk66jJLc3N1w+cOCm3+WcrX+Zx0IJcvNsgfs9XaLjwAzd8vnX6lP/6niWLM+X6rLUXiw6sdLAAUM0jbi5I3gIpFXgOAl075ioCRIh0NRJy5wgHbApEdQOdSOlIhOCW/Zk/No2Z6g0BzEEZTk6ZlI8b5YvS8EWskzTjQqxQsKZknRXbOm3z+nXLj2zd/tkVd35jh2d4lz/nR6LHjJk047qr/nXxsqs/Pm72jERX3Kyrgv7TgBfHUnDRUmXRi7KJxXRNkh1DIqRCXOJ4Gj6XhEravOsrC4fSxCRn3AjYMhHCTnQ8Pzd6rmulD4Oeh2UpT98Qw4ys0sglVEoRZVPFEho2tvWCuoFNVzdNn7hh209Wbuub/lyu3zXQLYvnL7loyYJ7F950/axM6xDrpEI5qlima2oQKlQYjLj2ygsRngV/ARTBbyChgaoIpFkgFslX4gglOARPZ5GSRDp4UFTeBJlSHAnENSqRdRURpAl6iKwU9SQ4UENDpIxAJOMJq2ACOuDE5xGNbnpjY8uAlsbGpptaZ806uv7RH68W9+ca3hXQLQvmfhg18d051145tNLcaMcBtQjz0USstzIVAQ7zcQdZlVZFkSA/wzb1VY1DaQsrovtAnwdJokickgYHv+GNMtToJ5BkDXZhgzgN0jntoCBhG2T1CxqFgbBcwoLHbo8jGEwsMYKABd1eKBasoaEp2a+xcVnrnNmp1x55/Cmyqz+ddRC75xTGXnPFR6fNX/CtyUsWZrvq4kgygx1V0HRZNqtsYM3qZOdKKBM++WUA4qbqA1RQNKkoX+CHUg1QroiDRlF+fwZ9qRcdMURZuYlx9eG6lvs4pAS0WxYkKHJUGAAc8Fot1cAKIS3deQwNGUfVlcqoDv5kVmpgdsuHxPFSxTp2vvHXRz76W3+8nI7gRM7i55wkuhWQZ1265FtTlyzIdiQi1iPpBDwxnIjGrYSERGCa2QP3mHGSEp5WqbHSeUUctKolIti4TDIkhoqXdEaomICoigYNoxz+VAVwyNzTABoXPdUAHSuTrUQmHxM4lzUAE08KT6ussscVo4YI7omj7FgCngVw2Ahu9lG06MOapo7ldMKamgcsjF55RWbVvT/8qahxvONw1kCPu3rphy66dPHdkxfPz3Yw6JVgMk73YyRBkjWoINcwqsFFM7MYFREgYO0mldvPTBxSTFIimhpzaPamKbbsYVke6g0R8klPS6eGasMHPuIEllsqVFONU0TPylyLqutAw+Mi5cDSgZ6cTsoT18TIGYEZzrpX5ypRVoRrn3VKaETXQYcm50qcHku98rRQXWPdwtmXXZrMHml/aseOHe9YjZwV0EPeu3jJpHnzvnfhkgV13WBbliQUyhYFK9yTblJRHw+1kwMnxstYHy6xLlVIFBIkqY1KGqlAGU9HmkplQbcxlrD6JM4lgPPeIaBUYVVeR60QWYrS/5p4JGjofvSOAcmsZaBbBfwijGlAllLSNDyqHkKQYMh/4qSU1i9ENnjumotL8a0GrKKzpbcLZWwSmB7U1LyobsTw4y/e9+DzovdOwjsHeuzYiRMvmb989pWXD65mkxj6sI+aqBZhGI5cWgDRg5jkENuSRl3IepCfSNIrL1sVqVZ8JEk8f4KjAWUbPd5lq370mK2+/0cWxxZvHjLIayzR0eAYgiL6kngfaCGkvPvXrLOn7v5XO7p7vw0cOthSjVkr0qC0gaeTzSx/ilsc0HOVJZEWHdHXjwJnsap0Jc7qI6H/RY/Vs+obGhZOmDn79TWPPLZBcW8X3inQddNuvu478268ZlZiQD/cjxSPOFWoQTqTdaZKtLZUhjOt7krJzrx0JSC7NHKWzi3gf0hlMzQWUsc1wm794knr2rbHnvruD2zVfY/YvvVbbM+mzTZx6lTrP2SI9WBuSe3UEOAETW4FVhbz7Ojrm+2Rv/kH2/bCGtu7ebsd3LfHhre22oABOLAKRUvQ+yqMHSpfqkINF0UliEcJg/SxX3MvkBUkzaBN76DHkVepE0i2/DPRdDKZrcsuGDHzgkfWP/rkkSDHmX/fEdBTPnTDXyx5//UfTyEl3bI3+ZP/V925jMSohQWmujL/nGExrQu5KV0aXYLVDYMJjPJF6b4ZwJOqOLhxiz3+r9+zbc+ssgyYpjL11nZon02cN8daRo+2bhrSK+51gY4KoPwKDdWYzdqB9Rvsxe8/YE39B1oSYPfv2Gl7d++yUaNG28hhI61InKsLgJI7NsqCggCDEnxQl4Bdp66fkL56q/R5kt6boM5l6i91l0PY0k0N/ZoGDJwwfPqs769/7DEJ/xnD2wI94Zor3ztr6ZI7R06bEu9AH0cARZ4wMVLFEwb7rrdkIUhOZBLJanB9wjPxKUzirhwkTWVLIElJzKX+lrD+gLru8RX2yP+62w5v3I6OJj217ix226gr5tvEKxZZlAUBdf8yFZTqkNUQHCpLODDg8qyrq9v20gu0uFiXTNnRvXtt60uvWX263kaPbHXhKIl3yveB1nkTdwG7Alv1csHhrHsNugmu4jBVQTjUa93jWBOybCY7Ph2Ptb9wz/JnROdM4a2BnjZm8MQ5F3971hWXjuiQRCENzohkVF2QCkrvycku6QZ3OBXTQUMEhfKcOFQxlkbUQcigBgbFUrZ/7ev2g6/dZa8+9TPrOXjU6mOCqGKdlYJNv2apLfrELZYc2kzjCGAqKPoEVV40vT1pRuwLq2uos1GjR1u+s8Pe2LKVATJmGRq361iHbdu01Ta/us4GtbTY8CFDGR9kK2N6MihqIhWV1eGiWxMM6qKi4tQxwTmmwYUeGQyM8OFWCuBTRj7fYw312bnD5l38s3UPPLJb/J0uvCXQU65935cWXXftjdWGeitQqOtamrmEKSagNajFkPIMFkeSjhNnWpiQ9UEFvAHQnTG6XIwGSZbzlsr12AC63oG16+y+r/+TvfTYj23/65vcnIvhlFfD5QFh5geWAfJHLA0wJY0FqjZlafLhAGAW6Eykx0dkJtATGpv62ejJky1XytvuDa/TZhFLp1NWLuTsKKpk96uv24afv2gjmltsCLqbqR8TLJmhCAK8yjzUIRURdXCRYDWI4rmvyq+NH0R+bTddxVOpaJlsJtXc0DAxVk3cs2PNmtOqkIBf8XxKGHftldMuuuaKlePnzu3XRQvmq0xCaHXVSS2rjClAaOA4vnuf/fyplZhsVRs9bqz1axlgSbp7hAGou7vbjh7cZ3u2bLRDm7ZYed8hy3XlrGv/EcvQvaNUsItVjyIVSNfV2bxly2wJknwEUSvIdORPM0yV6asplBuDCUm1gnOibgbS0rdpRtZ4T48994Mf2aofPmSljm4kskx80irQkycx3dJkyYa0xYcPseZRI23MhAk2oGWQZREo6a0cPB8+eMg2btpkFUR64eLFNgTVc5QGK6aTroJQ+G45AbvPFRqR7tz+Ix+784YPf9cZO+XnTEBHZ//OJ+5d+rEPf0D+5B7vWlSZCuN5wT5FGyMNjQm4ONZpT9z9bVv39LPo3oSleO6mEI0ifao1viIDRzFX8C6qHhDD3s1EEyygdlsBKYnUJW3YjAts8U3vtxETx1snYHTDWQRVoh7tjct9CLRAFuMCXJJOnd3GjQJyBBXXkEziWCrbvtc22PMA/sbqtVbpKbi6ibI2WaRXaZDWcprWKpM0uPSweh9N6KpFujyPpVFCYsfNnWVXffLjlsXUbIeueyUFpCQdGiozzYCZzVc2bnr1tUt++OnbDp6CM2PUacKE669cNO3iWcvUTTTYaQCQzouhFvJaGoKZBCCrgvv37LE9W7eadXRYjMlCjOc+k/MZYq0H0D7xOAOa9CyNVcbvW05GLTO42ZoHDrCFNy2zSfMvtm4BnELv0TCSLOrhlQnUJ9YBt8JWh8D2mZwkC7ATSJoyVAu4aAE1CZ0B0yfZzWNbbctzL9rKhx6zzsNHrPNIm0UBL5bOou6oC9Iez7EHJ1/y+kUEJLzHETCKsHKuaLs277C9+/fZ1NYRFmXAjSBMgQuXxpLZJ0bJk61PT2LrxMfJ9rccJ4XT6ej46CWLvnLR0kun9zC6ubsTkAswpJEfccVZE0xzNX1uqm+wjv0H7Pj+vW7cY0e55FcoWLM6WQRlgChgrUTr662ehdm6flkbNuc9dt1n/ovNWvZeaxwzyoqsJfYgHTnxTMPKfHR1QXUFqpz4Lsac1Et8cVYtQHrxpFBkkE2hPeUmLdALi/hhSiwAN40YZhcsXkhjzrOO420WoaHjmYwDWaIO6p3yx1RYAJALocxIm6eO5VTKUkj7xLkzbMrli1hq05QdZaHGVYGcfbUdft3agv+UxVv7jxz/vU0rVnQrSRjE5klh8g3XTJ997ZVPt0yf3JST8keKZehLokXcPXKIlgx3LXImWeCstrXb9pdfta2vrLXju96wMjoy4iYI3QowKujHhiHDbdzUC4wNMtZ/2CArYMfmYUxribQDzJv10JjVBJYJaiUiujyvqAzMDf3JUaQ1xZJ7/gPw1auqqCIPpK2DX/HVUy1ajtaRtIuVNINtFKlN50qWLVTt0M7dtnvLNtu8YYMd27fXB2RaytutQoZqOmb9ho+0ydMusjEzL7JyS711SXojCXonWyMkeBwRTEVqiDCgEhGqRhkDR7o/+pdXX39PX2DfBPSsT3zoby7/5K1/mGvMoJuxkTmkv3Ro2oyguXkj0GVZSPeomnIQRd0xJHABSEzQpXRdRLpkAyu9BkyN7DLVfCVc+SlDplIOlgtUMq3y6D5aLY8zoMZJLCfVyUBjO2P2yZMnq0TbDKIAnuQ+Ap9KW0Ayqy6BAK7hBV5SPJeZKX6lEr1OlJMgv8YXSVOORipSMTV0md5RQSjQSF6OluLc3IOeT+WhWcZQkPZQr2ukFySK1Z99/yv/cMW65cuVzcNJQI9ZunTwwuuuem7ogjljDkM6Iq8cBcvckTfNrTohDGh6IP0kZ4sAVGdyM8zB5V7di0P2tdIGk1444Z9mhVIrSdRFGV+JJBBDEMuD9Tt6gEBO4//M44GjBfAFQwNashi0kq4R0n3FDjQkpc/hSQOYpuRxylSpuvYJCvfsz1N3DOohHhlj9ExpVRv5yyNIpYImLFpMrmL5aAXGhQN+ZMvDKpzCkxpYmKh+NIjqn1BdVFY83pM/cvx9/3jVDU87QX5OGgxTDdnLW8aMaq1ohQSvueb/QOzSIr0UoaIqKGCIJ6gW2HB1oi6qwmTPSsb0C2fgo0rDAM+kTnrQg/gILJXqJ+w4sLGpQK47Z7mKFpHo6jRwmW5eZUDTGFFGJ4sKpETFJxnu+hQv/GnyghB7LympsaCSKFSYACUsg4TJ38wg41ZFvpC3jhzmpICEnoxe5e9lWZfQqiA8FWavIOnASu9LbeleQwOKLRAw4tQ7FacxJU9PSTZkM40jBt1A6tMCHRk4esTVVpeO5jFXJKnSy5JkB5lc4Ey1gsqKNx0qQbAq6Jl4kXyLc1kHHsNZPoIUHWlYot4ObXvD3tixC+tDPYIcPB84aoSxi9SO042r6opqRCqKEHqvUEWCQGJaSOUoSB0IimCjDI3AkzKoD0xlrXTgqG165VkGOuDkn3RrZmCzDZsy2ToiJeuBzyo6VQKiBnWqkOefgy/fuCZpqrcObxCehby4YBGv9ApiUeomh1VT7u6++jf+7Wtf+O7Hfq9dz3olevSll/abMPWCxen+/e0ICQWSLIaIDrqPbN+o3GUEEQyWiEIwFRlImhz9YsrBp7eWKFgikqaXJNn7tuvF1bb60Z/Y5pW4cr170Ah02WEzp9slH7rRhlw41fLSWEqPPhRokpRAmoNKij6R/PBcBZFfej9FfAlzrAnbuG3jNlv5b/9hG5551qpdmJ7Y5BKY5gsm2ZxrrrRpV1/OancUZxU7O5BeFwh+VTkBGiy9cRtIi5cvgPVMTVJL6lcaJ/xeJ2jJfK1PJceOHjPpPcQ8rWe9QKfrM4sbBjYPq9Btq9ixrncBWTiJmncz+AmK4My1WluOcDGgibJaWMnFiAZIJRaWAkJdbz8+h/v+4RtWOniMyU4KhIMBU76KA1gtDx45bNd++j9b64JZdrhUYOrLZAKJk29BbRz2HC+FgpwXJFoXcv5HsBr60xPbNu2wB7/2DTvw0jqrZxyIY1Zqyow2sSNbNttDd+20LlwCF111Oaol2P8XrE1CSxWAnvSxglSigrS3ylMjhxKtFIrToSCMxKPUWjKdSmVjqSu5fVrPAmpc1A9pXlzFx5rDDpZdKqM8hM2tCIjIee8OfHJJa0r/irqfoOFL+QFfXrgzRKGa/pYwAVf+4H7LMWlIQadSZpIQpT9H8DcgVS10625Mrqf/4z47gImYwEchv7UcQOHyVrhlQZWXba7y1ABqdA2ukpoU5tvqBx+zvavWWAu+8gRqo4qaKOH/iDO41rMtOIrKenb5Dy3W1m1NOLdi9GCZZxpLXFphvExhDn6tLC0qe5kqL6h2UEeQDSZoJ1SoGlV+m46ezrkX3HyzPGUB0OOvvjo1/qILZ2UaGujlajISaoaEJGmwilKwG+Q8UteRXZvCEkj7gSnGMB3VqMwhd0vZ9Z50n3RADCOe6fbhNtv3yms+KrutxWAUEdBYN1Ef7PArZ9K25+W17vCnzQMTUTqcSkLohDSpplRG7MOdN74WETL4V2QXr3vpZUs1NeAI0+RDHUeMkxY9E8nLB86srzNvezZssUqengPPGvh9bwg9T2cN1CpDK/K+KKB7itTAVwQEHQWskiKHrCHfjcUzJfNBkd7FpOfCxbcuGyhK1AJjvqnQNGTMyLEJRmgNQLKg1EXkN5Y0ByohkG/ZitJf2kOR1JlDdq6YUQoB3ffQ8BTheQVHUrBNgFRUvgqjJaRI5pO4kJ5WWaIQhUn5VXTPU69c4OcIeHCI4c+XyUDELQAsC/XCjqNHrOfAfiwcrA8BIQmU3lQxCIDXjW5QxNO4dvXL7uDCHPPe6avrArYGrrA5UZbu1GvVs3VI6jmrIbnWmBUGXWlAjKaSzeOmTx+leNfRHZXscCYPI+Qzlqb1AU1NQA5lKsOoqiipVkGyM8WAnrlwcda9pF1XJ1aT1SMCc8hnlih8TSa0hCTnlCwFDWIiJDVTUWNRlngQ+vL+FSVa6lFqBDUoDKgsBYGvmacsD/mUhaaEA/OCCYnsWuhRThGVoepoQiN+vbnU2eTLcasnoKj6hSEsI0hPLBHi0WHxZPBBuSHvYb7wLBs7mkjFSvnSDOKeUz72LGSnlKLRuFqJvi2okFLY0WAl/olBvpyGCta7JQUOndW6NWMkSEGGAGgyehbOABxnQVdT+YgqK5ruxQMQqRrK0tyzDCgKUdSGZpUV8UBlBIzrf84iKTZVadXSJ0SYg1UkSKvmGbYIpwawWCBzDqVFR4EGEwxoa9nL9Tk1ko951uKFlmQBV9vWfB4A8aA0SgR0FSHB0qEQli3VogON57wET2qJgqRUGUGhB7W1tV+gKAd6UMuA1hTrbqG9rAcCNMzqdVLkOQQ1ujYOJvDStc6f5dNiTX1xZDIDRH/jO0DErYA515XrsnEL5tmISRPp0j2+jy6NFGsWpqBtCZJiH6RAO1hyEurAg6o41tVu46ZNtTlLFuDL7rJcCpVBWTGkQZsr40xgpLfkEkjg+G9m0dcnXSIhKNQKHMGOV0Ej2M81MM5JX1VtKBTUb8wGDWhpjTPKh9NVxfUtQNUMQdezswqA0IOpVu1fb3Pff50lW/ozUdCuTXkm0aFULAcYx5DK5JCB9p6r32uDR7fiBGSlnAaIS9VIX4shDmGuQ1KmKOlwqRtVRVsgqpmkzbriMhu7YI61l7qxyTVYanoesW4A1i7XGCbflR/9sGVY0e/G5lXDK6iOfevtkef4Ix6LmihFIkMu/c3fRIwIC2/98E31QwbPyFMhVxGAo0IVgooFwyFtHUSe5a9Ui3wHjVg148ZPtONdnXYMm1kO9JJcmTwfvXCeXfWpT9rgKePxS2PzUmN1TZXo6gmkxZV6iIL4Qthdn8u085ksoObwHNY1NtrkmTNZ4C3Yke3b0CEMfqgjCVLTuNF2w+/8tk1dNM/a4SkHAt5Q0HaVJOLQDeqtm3MLajCpv2Skun9offnbYjv1qX//lx/XT2hd1KYZIbossCJUHgCTolTzNYQzoLMtWjS05SuD3qpHlLsOHLZ8WwcDpZRcYJ9m8VNnBzVbF3NlbWmI49aMYRm4rqQhJALiSNaNgutOzjKltM+vBKiaKGSZA8hOrkNN5FnG6jrA64XQ05iQJC5RX2dNw4ZZO6Zfl9QPjaAgG12DuXqOQHL7nHNQmlKcXXCzGL4aS9XDpf3758vqiNTV1zEUyu+szldrTc5q4dqgf+4lqgDoSO/l6EoV/Cf1o0fg9MH3CyMahDTgFZHKo6woayuAFmq1sUZWdhLgBEIkHHGJEzPiTRC5oaBr7HW/oRyVIRURZ6Brapnk0YErlndVcCgd0xwBVSMTUL4cVTrsPbqR7nfLivjAkvJCz+pH0uytROXqolq+JiR4gVLT6TBIWlwnhhHn4SwdJd8wcmeHurvcJNMA5BtSAFpdP8IMUlxUseV9ixkWkFZ2Ekix6zg98wQnGHI+lV6uA1DRign40HjS2TRgocd3JiUoO47URzlLn2tAlFWjWZwaTfRFy3U/Zaj/BLJ+oqyzuZKy9Z2zIoK3wYGWw0iE9fAXFYQPSiuQHM6+F4SRjPUKSpUI9SmdGkurVOWP9nwa9CT9ARCKEjiCQuCoLu5cosHcDufsgCE8FUQzpl5BHRXcjFM34J+sGW8oQA9fKgp86NDlgWaS4vmcA2W4ra0FLhHR8pRCKCwOisecnx/Rk+mo+rnrFWjKqA5uXXIFccCBGAvKDOxYdDT37lPh7ODxWEkEukDStQ4npnvpbCL0XM0kh783hBZ8ufIJktKrB6O6goKDhnHQRYNDPUraqJcx5TmrQKPXGhSBDoCuFrE2nWkKJqgg3fPvvATREdBCxAc1gY5aEAja2+w7PJkFujSRNgCQNAE7ZFNTBDwJ7IBXzkiiQHSAOIdpBA7kHUvFyjEFA6inIDLY0kUUGWPE+aSI1vGZodoDSdZylcoPeSD2rIO4Vq1B13V0gbn+doCYd9aU3mEG+PXlMIEksZb0CvC8uqxsWHVx5C/spCFwwQKC0qrCsEytA9BFiFsQr3XG4F5xShE89gbQ3FMr6kJe8T6JIJ3A1TTZS4WINjr6VF6DpPhy5xqYa8B26mf3o0aLM9jiw99jR7sOS3VUcrl8m97R0LTS6feh7EzDoKJq/J9dicpHZnclIinyCsbwMUi68nLJgr5LFettPiBRSi/Q5FP5Mjjk94YKR8CJrsSrzmF6LtWOHq9UYriKsa1Kq4nUuCrDB04aqQg/0VoDyFMpXtTweu462stySqJ2VkF8xBkXaM+OIz/brzcCzQ4fPni8eVCTD1BKcGpQ1GmiT0122nvlk+QkKLGe5SVJjWTaxxh29QtJSW5MHi0SqzEFi4Lsdl2piwdAB0/9IT+u3oKkYZSfe1PpgtlnoGpULuXIjOUsa0ZL1F1s85LUSndrNQevB7Hwx++51pmsHrQYwSJKRz7/WsWBPnDs2IYmpqJR/MHadB1UL0gcFBsAUMv/lqeQOa8/rSbzqR976oq83L517RorsYFFFke1ghMI0B1mbGavmX6Ik4oRF+rOqq2W01xsRTwg3MtDWJ5HSLwJzI1qQT0U0KQOSOhbEpBWbZqXI79+0CAbyk6mZFO9dTBZ6yajINbbXJJoBXLWaJ04Keakck886nNFAwM0+7J33nXXXdq9YHb82JFtpVxPJVWfjWqHj+8Swu2llvcJBWkEWG8X7S1bMhLcqG4a5eXckeJMoYrq4SbBRGTTymftjfWb7fUXX7Ku3XtIRR6AFqiBbiCndHWNlqurvuX1djNVjzy9jHB7xlCjLfeddDnpZJHIlkdnYNsmrW7IYJuBB2/wxDE2/uJZeA1jvBSkOjPpIbvUzKmIBr0jiJYLIBg7As659RoIB+XXhCxVn94mMg700X07t+PxOIzLcVBFK+D4HzS1FRBuZlG4Bg+XFFFzrml74l36eBbYr4ANJxFMKe0Yih1rsxcffNieZtmo2pGzLNuw6qhEXP5ibEttG5P96s3FWUGknVudaxfq9GcKp3siFhV0dncvIuAr3myE8eWvGA4sekuJd11W/st3cXT1s8Ufusnes+x9VleXxkcCBkzX1d+k8NXwGngFsoJwkIxInXl9idfM0ret8dxXdchXwRDv36/xJeVxoLP5zmP96xu3FaNRfzNH72topub7K9Stkc4qKdWTxbwOBZ1VuKTZR2qAT5MoRd8r4GNYyasOqx5+xCuVRX1ogtCDTmxn/VC53c4Ux64aQsp9oQtLCuNOdx8+g6RzdPK91hvVlNqDo2m10shdmomnLMtqeYZXODo78vbkd75nPbhmF9x0o8X4Ik4OMppjOnvkVR1F/tTO5OMIaQMxUaIgSE4rxUJHJWmbFeNAv/Kdx7tu+K3fX1PN2rwEhetjXGX5GmRTEoLvWpAxpAbhBIf8APyjfMkcK78AWYfbrR4uH/73B+zlhx6xFO7XOGohzxhwFP3MlgZbvHgxm7frXHdqCUvbZZXfa6IC/VJKKaDrzizVUKJ1ylldt6+zy+9FQ4F6aPFC404MSe1m84x8Hp1Hj9lTjz5uh/bts/p+/fzLNFInzy9/gJWZqC392C0IVokNl5SHfneJ5lJ8iTXdK/jyHRESNh19WUuxEyqViK/L7yn7Fl4HWpn2vL7puaap438nkk2pF9CSWvnAHNKITLfWNi5tRVBRWqwNSlRCFawcAI3+G4DoP3XPv9u6R5+0pgTfSiK0d7TZgIFD7A8/98c27cILbc6C+VbHW1kyqXymBn2XGNLW6uD5TgCtMlQRgHdgdR8AHMQrOTypYfoQEJuSDenMIqDJo4brn5eQjtl1y66ztS+9ZN/852/iWs2xR5rFavwkz3//h5bBd37xLdfzQgDeTFfWrkSCKkNfvIqu+HGHl8rhUNHiQj9JVterXV0v3z7nEt9V2gv05g07nrh4wtiDvBQzRAuLCRw8LsAwp+UiLbXXyIiUhyAGqqJO4gi94NCOPfbyT5+2NG7JNLO9zkK3DRkx3L74pTvslptv9kp3kLxHXVrmD9cCPHS+i7DonghUkgilC87hfXgO4sNcShcGp+O84w8Py+C+/5AWu45FiGuuu8aGj2+1z/3RH1mVr4o11tXbMYRi9ZMrbNyi2ZYcOFDWoUuqaKoRHeQ+hQjg8FlwRTpv0Eixqb7fo2GcY6mbn92552BdIrk6Iw8aoqDNhC5ttKhGYd8kSDox78QpVZsLg71xxGuExb254qGHrau9nY3cvDKR62Y/dJN99c6v2s2AfBgJOcxAWUTna0ouD5r4FOD0aBgMDl0H95LCYCVc9z6an+GsZ+HzML+sAmbSfqgh5ZjSx7LyFLSH1zmOE/ORW2+1L//1X/tAXeZLYo2ZBmvnVZFVj/7YGuihvtIO7UBc4YcLH1DhyxtSzwiQ9UZQB9A2t2qxuD+dSP/cH/LTC7TZ8nLH0aMPGysUCbxdcjRJkt2QBxDt91BiEQ8LUOuKsB/M+JIUcHzPXqt08gFFRgNtQmlo7mdzZ8/xvcVwgH9ZLxMFTPrkRej2oek34Y8ehYfigqSnP/dN1yc/+AazQeI0J5IPREOPNj4WeKZltauWLrUMb+kWGKgFbLW909q37zamV0F9oR3WWaRDNnStIBwU5zhwjqOGaI6f3jb+okPceugDtNmuV9c/Ybn8Qb28KPEKXHxSXZIFsCPOp9JQVTfSElOgUrR7I2pH9u2H2bwPcvJK+oyOETWH9KiVNR3QXmLtqncdS0NqQlHS2pqz600nJv1AF1FDl9OTnvdN+7bXCIB2IcWpQ4JDLw7FKC9SG1c0Y83lcz6JcRcqAhLTWMRu1lJHjzeSy7FYqwVhofqrVwpcmXi+v0OagLL47FspHY3fr2RhnpOA/v7n/3xzQzz94xQoyRQr4coUyHpfJZRCqY3e1oMpp0SBeuFxz9bt1nHoKJLNng0A9Zc9YTjHex/amqtPoPGuFtZJaLWw+ZG4FM/kSjzpII02LZ4Ud2qat71ngIbDFPyl+x7kS0NbQ7UaYfvuHb7XW5Mtbfkt0ns7kOp9u99wi0lmqMA9CSzufVyBTtBAnEkgnCo9+c2D64b8hCS9oXcwDGOQym9lU8NvZCjMSiK1fVZT0vBdaHUitaZMQJ0FNRuCACRinceOsl7HQErr62X8LJ+9PLzvgH32ttvszr//ujX2b3JZJTln/Yp5UQiMuyDGo3sHoOBOlQmvzvYcUJcSCAYu9Zeg/CR6RS8B3f7Hf+qvvOlTndoIz3ve9Eym5LwGV4cwufCTR/w5G1zo3DsPkESr56Bis9rxX6ne9XsTJvh2XZJ5eBPQe5596YXpI0esrotFFnfxioG/SUX31yvAPkJ5cTWQqb32S/iHTyhZdjV8+Vkv1WgDuTTki2zR/eAHb7EUb7emmPrKo+T+aec8ANpVle5rgfqeFM4VaN+uBVLyTMZlV3OWU8s1AeC0HTpke3bvDtQkz1SuqzaeBS6IE42sZwJYkq1Gk7MMkQ8agAf6gk02Etvfvy79wEnMc/MmoJd/9as9o5fM/8fU4JZF7LeIYCCwqwcNTBevsvPTR10yquK+oKnCuRHjaTbhiBX/RIT6EQqMVV/r7Oqy11bz7SeNTNAJOBO7nrz2oxp6TO9PLYVHn/KoN83bXggRoRP8BIyjCnw2itpATHjFuN5ntkkma9pSlmORWAITYTeGv9UhtkUmZELZoajdTyw3U1+9TGVIc8aSlcg9/2PinG2n8vUmoJVg/+adD04YNPD5eDI1X+8V+ieDhSTUtW1A5o14FxBeD260m3Mw7+HV9e9nHbsOMiOUnmZGBrgjxo727QPugiRO9QztZpce7tWQxHIEIayUKuQyf+JRmOSdnUVAQb1I6OmeAdgDQGstscyr011HjrngaOOO3llRPQYMbvF6yVzUTNhJ8RMIgN95A6kLCxF8PIfYBPxPAfGTf08L9Hduu63rjx657wv4Dx9A9yR9ERNEfR+Gqg2/0lthV1KReZhuAWi9mqzXxyI4cHLdHTZ85Chbvvz71sAWLNkPqquqGbof/XU6COglm6AmAjYIOou2yjuXoGwSBAEju8mlMyQKZVk8GoiPYS194KabrI39JlEN/GTIsFdwwLDBtkdeRnqltIQvIJA/lG7/4Cw3qkuSfPFI/M7PT7/EfRun8ntaoJXor15Y88SfLrv84WoycaO+TaG1PfmRBYNecpc+FiIh89pLoS/SJHmfmg3tgTRjJhUx7do7220S740ckVmlTIKPUyDFoqlGDKSCG3/m59qPeoDXri/iNTIhub7pw2slkZDIJ+FbbLlXOSJHf9ePNfNWwbaNG93CUu/TB6/KSHm0P/urISBQHVDGmgomq7jUC/jy1MnSUm+T6yFWqrLZunyXSJ8uuMv1dA9sxYrq/GuuXl/f2HBDlxUbxKgvMVKA5vfaJ6FBpUBTFRkEZF+nUehN8bRtXbPWTboUs8x8e4e99PIau3DGDD5QMtwZ1XRYH4PVoW25WixVQ2oqrq/DFJA0mViK0+xRu+fD9Hru12FceA7j+5xFQztVMYDwxkHTy0Gngl4akOoBdvXzP7ff/8x/8w8HoCpxDWDODh1gCz52s2UHtvj47xYWXbFIT9UuWm0vltBp7iDQ07F4sS4a+/2/nHXpC6fFksgzA83DZ763/OB7P3lrN/7Ea3sKtC8F+HoaFfARmcFAPlm1uFscADNy2Ajbu2WL7d+5y5nRS5K7d++ylatWWevIkT5SjxjIlwSI1yFpSHPU0xv01Vs/uM4Sl/Wzrmv3tTyeV891H577PutzncIqSABQGklNA2wDZ9kJu7ZstVW8SPTf/+AP/A3aFMtqetE/j606ZfE8m//+662dyZcG8wTv22g+QXu5epeTLQEdra7X8fpGrFD6P3fMvvTL9oUzwYz0n/lR8GTXmk13N88c/96GePKmbhxFPqNDglUwHSbY/U8DaPtrDsCP8rrEot/8qB08csQO8+qCFgQS+KI30z0/dsuHbObC+faRj/AtDr1LIr2MpMjUc5v0DMyo+7q1cobnbxUdzCsBGWtCe6hV5BHeCnjgvvts1cpnKJ6tw1hLHUh8D6pt8NQpdsktH2QtkRVFQNZinLx4UlHytcuk0/xCEzLaU716fTqV+J+uQ96CEbK/ffjcIz8cnRja/OiRYnFSAddpCqZlefjUHOn2F9EZHfUJNFaDLE2anS+8bD/59j12fOsOQOWlHcCSemHFnQrXtmZxH4bg6sS914xq6Cw9eK7BZ201GtpCIKC9cYnTezIxbYYkrosV+UHTpiDJy2zy3NnWw9BR1RgjYClfCyH6yID0fYRKqiezENUVr1Suv3PW0p++HX/vCGgR+Yu1zy7tjkXuO9R2vF6ePAGtJhVWCIN3R3n9EBCUGJ9UoHtt5zsZax543LY/84IvCmimqL12Mu3cj0JmOZZCh1UAbshyALJkJmDyHMAmo6wN+R8km0m2HkkByPaVb111yPMJCX3PbtJll9j8W95vg/heiJa9kBVnx9cPXSDgg7Mc+kXe8IrwjiIfSfzc373nsr8KOX6r8zsGWkT+bPXTv52PVO/qLPJ6PIzqXXBJs7+fQsv7dB2mq25dMDAmM9a9fZ+teehR27thk+16fWPwyQZaBuEiPeuKVFaLCoGo9WXnBNBvVYG3eyYbw+duIOfaWeAjCJpml5HoYZMm8NWFKTaD9cIUG+HbNW9AZfjqCWAHzSxPpjbE6PWMIi5grCurfmtCsfF3PzV7Nnrl7UPfmr19alJ88ZWVX+6slD7XhpGvUVpfafFBEtAEvAALVk1kneD8Z/2rmcHkEEC/xveMSph7/vERRuscbkl/eUg9pCa3J5gIgVbMOUhzSAgpVHmaxelLDdrwmOb/GpBlE21sssmzZ9qIyRPsUE8Xn7WQf510NHyaVz4qOLQ18CEKSDPCwVQ4wmcu6uPx++st/snbL1hwNCzm7c5nDfTN994cmzbhd7/MCH1bmzafwIikU65F6TM58WX66DMS0inaLKgPkTRQUb1M6bqGCuljJHn0teauYsLtaHXXMPThDLVIODewfdEYnrRuKZ7kh06k074AIBdnJx8B6GKw0wJGDHNUy3fiSJ8RkgvYV8NpqArqItGgXaGVB6upzG98fcK8k5xGIdtnOvepzpmSvDn+3nvvja2fOPSODit+tg1fLq95ueUgqYQ18GVtDlxkVfjWdrqdFkVdmYOaLBdVxjdrO376Ud4+Qflrtxrl9XcuQTT75vTtE/CiQVKLzZpoaaWIIoJJiNJzrefykiuvJjJJbWOLlH8ULVVvvXPGZceJPqvwlnb0mSgtX768eumQ1hXJyeN5uSq2qBup0Kis/cSadEiKZcz74qWISHSojL8rwjPNcX2TNpVxHahnwHzSoWfqGQLEjzDP2Z0rjM56qd57ngDFXPNxhTNMM1ACJLGa5Wm2F/NRkElObe6OCR70gmjkvuzxjv/0N3OvOmuQBcE5Aa2MK1asqESGtD418cLJx2Px6KJCSZ81UUVknPOL5PpufmaL6raKF5A661eN4Edw525Mpep7kNSf8uP0PF8t/Tu91pjhvUwNpyvK9TdjIamyJLHqOZpQCFuJtn+5AZXGXAfLgg9jVSv/XOnp/vTfLby2jRTnFFSFdx3u2Pzi9ce6Ov6xGIuPyPMqclABYHcJEsCYS5TSVwWHhVJvD+q61PtE6Huv63cVaHRESuU7qDCjPqQgPazX1GQta8AEV6QcPY3YsArTxSTli3X3P/13t99+uzTJOYe+VTtnIsp4x+svTGSh8+9ZAnqfJEfv9bkDR2DDfejM8ep5qaHW5cZRhkiIul9Cpc+9S5sKOtsAeTVz8OGToLrhBwpFUxsg5Rjzb/kBsDyUfAGChiivTxRLv/e1mVf+5GyLPF36oOTTPTmHuNufvLc+MmDEp3PV6p90Vsr9tD9EsiJR1SKoqqzQB78gKuSCx0EKEtWSByrCs531j0ig4flFXmlwXYm+bzrnRv4ZDdwRHP55bwxURTxWYV/e/672lL/w9XmXvUHy8xLCKp4XYiGRL657YXFXpXRHd6m4KIe0FjDv/JultQQOZq8UE9mrN0IpDykJKP6CDB75Vgx7sj5lKK1/fRICoZ2uvR4ONIkd6JrJV5FCjlY3ZpOpL3xlyoJ7TnBwfq7eiu93VcJnHn441X9s/w/yKZ0/xZUzuZBj6ptnT7RmV1AWpHpJ3tcOuQ9edQg8ZK7beSaAw8UGDWAKb8XwSUCTWSaadqvKsgy2TgA403HRl6mpE/vjGPCiBzCgv1Ypdtz1t7OvO+wFneeft+L7vBR1x+anB3b0RD7eky9+KpltmNil75FqsyHrceEER2D4tjC40WAlO1b2rq4l0dKv6vOhnn4T066WlC/oEXICqUUEpGZ3sjqYRbnnDZUMISwKuU8r1X3JWOT/4uD+5ldmLDntysh5AcHrcb4ovQ2d27c8M6hcSV1RyOc/xfbZOTn+H1k5c+TcF7D+0RLAkb3pH1DBwNXyvSTe3xkHKEn4m0AWqCKgUAM8uNEvAyoWhuxkrZYk2VFa1vfyS6UNmWj87v6JxP1Mo7ecSP+Lu3oz37+4spzyk9Vq/Kfrn5nPVwXejxfwfbgox+DGSWvioK/yagU9ihTqo4YCSOAVEGW5JQOYTzkTr0ehdndXaC0f9r08bNpmwHaNygE+avt4pVz40ZC6hic/N272OdvE5wLRLx3ovkx+bfPmxs7SsRmd+c6lpURqHg6q6fgaBvKVRbZh0NVBP3h7lbMWSQPFggUhKgHgcmC591DS643DI9auyN7GQuu6SnfH2n6ZuoczlnjxT6bPO6Ccv4rwKwW6b4W/uWpV4lBDYRAf02jNFUoz2rs6prCWODKTrW+JlgopnEMjQdtnsrVxETB9ZrcXO72DjtDB9+Z2prKprYlEdk06Fd1YSlcO3T5s9klfve1b5i/z+tcG6DNV+vYnn0x3t7cnGuoTg7AMovrvlMLA1J7/DbzrsP8vCjt3Fpi9yaD5tQz/D7q1B5IykGUmAAAAAElFTkSuQmCC" alt="Not">'
               : v[0] === "out" ? '<svg class="fpopico fpopico--out" viewBox="0 0 26 26" aria-hidden="true"><use href="#hurt"/></svg>'
               : v[1];
      return '<button type="button" data-pv="' + v[0] + '"' + (v[0] === "all" ? " hidden" : "") + ' aria-label="' + v[1] + '">' + face + '</button>';
    }).join("") + '<span class="spmark"></span>';
    document.body.appendChild(pop);
    var popMark = pop.querySelector(".spmark"), popOn = false, longT = null, longFired = false, popPick = null;
    function popSeat(b0) {
      if (!b0) return;
      popMark.style.transform = "translateX(" + (b0.offsetLeft + (b0.offsetWidth - (popMark.offsetWidth || 57)) / 2) + "px)";
    }
    function popShow() {
      var cur = "hot";
      try { cur = localStorage.getItem("arena.fview") || "hot"; } catch (e0) {}
      if (cur === "all") cur = "hot";      /* ALL is parked */
      popPick = null;
      pop.querySelectorAll("button").forEach(function (b0) {
        b0.setAttribute("aria-selected", b0.dataset.pv === cur ? "true" : "false");
        if (b0.dataset.pv === cur) requestAnimationFrame(function () { popSeat(b0); });
      });
      pop.classList.add("fpop--on"); popOn = true;
      /* the nav's own drag stands down while the four are up */
      spHold = false; spmark.classList.remove("spmark--held", "spmark--scrub"); markNow();
    }
    function popHide() { pop.classList.remove("fpop--on"); popOn = false; }
    formTab.addEventListener("pointerdown", function () {
      longFired = false;
      clearTimeout(longT);
      /* the four and the weeks are one strip now, in the picker below; this
         only marks the hold so its tap is not read as a tap */
      longT = setTimeout(function () { longFired = true; }, 380);
    });
    window.addEventListener("pointermove", function (e) {
      if (!popOn) {
        /* a finger that has moved off before the hold is a drag of the nav */
        if (longT && !longFired) {
          var r0 = formTab.getBoundingClientRect();
          if (e.clientY < r0.top - 12 || Math.abs(e.clientX - (r0.left + r0.width / 2)) > r0.width) { clearTimeout(longT); longT = null; }
        }
        return;
      }
      var pr = pop.getBoundingClientRect(), best = null, gap = Infinity;
      if (e.clientY <= pr.bottom + 30) {
        pop.querySelectorAll("button").forEach(function (b0) {
          var r1 = b0.getBoundingClientRect(), d = Math.abs(e.clientX - (r1.left + r1.width / 2));
          if (d < gap) { gap = d; best = b0; }
        });
      }
      popPick = best;
      pop.querySelectorAll("button").forEach(function (b0) { b0.setAttribute("aria-selected", b0 === best ? "true" : "false"); });
      if (best) popSeat(best);
    }, { passive: true });
    window.addEventListener("pointerup", function () {
      clearTimeout(longT); longT = null;
      if (!popOn) return;
      var v = popPick && popPick.dataset.pv;
      popHide();
      if (!v) return;
      try { localStorage.setItem("arena.fview", v); } catch (e1) {}
      /* on the form's season already: press the matching square; anywhere
         else, open the form first and it reads the choice on the way in */
      var here = document.querySelector('.fview:not(.fpop) button[data-fview="' + v + '"]');
      if (here && sport === "form") { here.click(); return; }
      /* the form reads the choice on the way in; the hunt for a SEASON tab
         that is no longer drawn is gone (Oct 12, 2026) */
      longFired = false; tapPass = true; formTab.click();
    });
    window._openForm = function () { longFired = false; tapPass = true; formTab.click(); };
    formTab.addEventListener("click", function (e) {
      if (longFired) { longFired = false; e.stopPropagation(); if (e.cancelable) e.preventDefault(); return; }
      if (tapPass) { tapPass = false; return; }   /* the held tap, let through */
      e.stopPropagation();
      if (e.cancelable) e.preventDefault();
      /* the second tap reads the wallet now: the odds' double tap moved to
         the day tab and the NFL shield, and the wallet gave up its own
         (Jose, Oct 1, 2026: "the logo of the stack now does the wallet") */
      /* the first tap opens the form at once, and a second inside 420 ms
         opens the wallet over it: the first used to wait the 420 ms out to
         see whether a second came (Oct 12, 2026). 260 read two mouse clicks
         as two singles (Jose, Sep 23, 2026) */
      if (Date.now() - tapWait < 420) {
        tapWait = 0;
        if (typeof window._walletOpen === "function") window._walletOpen();
        return;
      }
      tapWait = Date.now();
      /* a tap opens HOT, the season's field, not the last view it was on
         (Jose, Sep 25, 2026: "on click it loads the hot page"); the form
         reads it on the way in */
      try { localStorage.setItem("arena.fview", "hot"); } catch (e1) {}
      tapPass = true;
      formTab.click();
    }, true);
    }
  }

  /* ---- long press a sport: its weeks, months or days rise above the nav ----
     The same glass bar as ALL / HOT / NOT / OUT, the same width, three at a
     time. The finger slides along them; held at the left edge they run back
     to the first, at the right edge on to the last; let go on one and that
     is where the board goes. UFC is months, college and the NFL are weeks,
     the calendar is days (Jose, Sep 23, 2026). */
  (function () {
    var rail = document.createElement("div");
    rail.className = "fview fpop prail";
    rail.innerHTML = '<div class="prail__win"><div class="prail__strip"></div></div><span class="spmark"></span>';
    document.body.appendChild(rail);
    var strip = rail.querySelector(".prail__strip"), rmark = rail.querySelector(".spmark");
    var IW = 88, items = [], sel = 0, win = 0, on = false, fired = false, lt = null, tab = null, edgeT = null, lastX = 0, lastY = 0;
    function paint() {
      strip.style.transform = "translateX(" + (-win * IW) + "px)";
      rmark.style.transform = "translateX(" + (5 + (sel - win) * IW + (IW - 57) / 2) + "px)";
      strip.querySelectorAll("button").forEach(function (b0, k) { b0.setAttribute("aria-selected", k === sel ? "true" : "false"); });
    }
    function open(t) {
      tab = t;
      /* the rail belongs to the sport, so the sport is opened first */
      if (t.dataset.sp === "leagues") return;      /* Leagues has no days */
      var switched = !isCur(t);
      if (switched) {
        if (t.dataset.sp === "form" && window._openForm) window._openForm();
        else { t._pass = true; t.click(); }
      }
      /* a sport just opened redraws its rail; read it once that has happened --
         the form draws its weeks later than the others, so it is waited for */
      var tries = 0;
      (function ready() {
        var have = t.dataset.sp === "form" ? document.querySelector(".weekbar .wktab") : dbar.querySelector(".dtab");
        if ((!have || switched && tries < 2) && tries++ < 20) { setTimeout(ready, 60); return; }
        fill();
      })();
      function fill() {
        if (t.dataset.sp === "form") {
          /* the form: ALL (the season), HOT, NOT, OUT, then every week, one
             strip (Jose, Sep 23, 2026) */
          var wk = [].slice.call(document.querySelectorAll(".weekbar .wktab"));
          var seasonTab = wk.find(function (x) { return /SEASON/i.test(x.textContent); });
          var onSeason = !seasonTab || seasonTab.getAttribute("aria-selected") === "true" || seasonTab.classList.contains("on");
          var fv0 = "hot"; try { fv0 = localStorage.getItem("arena.fview") || "hot"; } catch (e2) {}
          if (fv0 === "all") fv0 = "hot";      /* ALL is parked; the field is the season's page */
          /* HOT, NOT and OUT live on the HOT page now; the hold is the
             weeks (Jose, Sep 25, 2026: "long press does weeks") */
          /* the field is parked (Oct 6, 2026): no FIELD in the menu unless it
             comes back (Jose, Oct 12, 2026: "why is this still named field?") */
          items = (window.HOTFIELD ? [["hot", "FIELD"]] : []).map(function (v) {
            return { key: v[0], label: v[1], view: v[0], season: seasonTab, cur: onSeason && fv0 === v[0] };
          }).concat(wk.filter(function (x) { return x !== seasonTab; }).map(function (x) {
            return { key: x.textContent, label: x.textContent.replace(/\s+/g, " ").trim(), el: x,
                     cur: x.getAttribute("aria-selected") === "true" || x.classList.contains("on") };
          }));
        } else {
          var tabs = [].slice.call(dbar.querySelectorAll(".dtab"));
          items = tabs.map(function (d) { return { key: d.dataset.day, label: d.textContent.replace(/\s+/g, " ").trim(), el: d,
                                                   cur: d.getAttribute("aria-selected") === "true" }; });
        }
        if (!items.length) return;
        strip.innerHTML = items.map(function (it) { return '<button type="button">' + it.label + '</button>'; }).join("");
        sel = Math.max(0, items.findIndex(function (it) { return it.cur; }));
        win = Math.max(0, Math.min(items.length - 3, sel - 1));
        paint();
        rail.classList.add("fpop--on"); on = true;
        spHold = false; spmark.classList.remove("spmark--held", "spmark--scrub"); markNow();
      }
    }
    function over(x, y) {
      var r = rail.getBoundingClientRect();
      if (y > r.bottom + 30) return null;
      return x - r.left;
    }
    /* a thumb held on an edge is never still -- it trembles, and every tremble
       is a move. The run keeps going while the finger stays in the edge
       zone, and only a move out of it stops it; restarting it on each move
       meant it never ticked at all on a phone (Jose, Sep 23, 2026) */
    var edgeDir = 0;
    function edgeRun() {
      var lx = over(lastX, lastY);
      var dir = lx === null ? 0 : lx < 40 ? -1 : lx > rail.offsetWidth - 40 ? 1 : 0;
      if (dir === edgeDir) return;
      clearInterval(edgeT); edgeT = null; edgeDir = dir;
      if (!dir) return;
      var step = function () {
        win = Math.max(0, Math.min(items.length - 3, win + dir));
        sel = dir < 0 ? win : Math.min(items.length - 1, win + 2);
        paint();
      };
      step();
      edgeT = setInterval(step, 250);
    }
    sbar.querySelectorAll(".sptab").forEach(function (t) {
      t.addEventListener("pointerdown", function () {
        fired = false; clearTimeout(lt);
        lt = setTimeout(function () { fired = true; open(t); }, 380);
      });
      if (t.dataset.sp !== "form") t.addEventListener("click", function (e) {
        if (t._pass) { t._pass = false; return; }
        if (fired) { fired = false; e.stopPropagation(); if (e.cancelable) e.preventDefault(); }
      }, true);
    });
    window.addEventListener("pointermove", function (e) {
      lastX = e.clientX; lastY = e.clientY;
      if (!on) {
        if (lt && !fired && tab === null) {}
        return;
      }
      var lx = over(e.clientX, e.clientY);
      if (lx === null || !items.length) { clearInterval(edgeT); edgeT = null; edgeDir = 0; return; }
      edgeRun();
      if (edgeDir) return;                     /* the run owns the choice while it goes */
      var k = Math.max(0, Math.min(2, Math.floor((lx - 5) / IW)));
      sel = Math.min(items.length - 1, win + k);
      paint();
    }, { passive: true });
    window.addEventListener("pointerup", function (e) {
      clearTimeout(lt); lt = null;
      clearInterval(edgeT); edgeT = null; edgeDir = 0;
      if (!on) { tab = null; return; }
      on = false; rail.classList.remove("fpop--on");
      var picked = over(e.clientX, e.clientY) !== null && items[sel];
      tab = null;
      if (!picked) return;
      if (picked.view) {
        /* a view is the season with that filter on it */
        try { localStorage.setItem("arena.fview", picked.view); } catch (e3) {}
        var toView = function () {
          var b1 = document.querySelector('.fview:not(.fpop) button[data-fview="' + picked.view + '"]');
          if (b1 && b1.getAttribute("aria-selected") !== "true") b1.click();
        };
        if (picked.season && picked.season.getAttribute("aria-selected") !== "true" && !picked.season.classList.contains("on")) {
          picked.season.click(); setTimeout(toView, 120);
        } else if (formWeek !== "season") {
          /* the field has no tab of its own now: from CLIPS or a week the
             season is drawn first, then the view put on it */
          formWeek = "season"; formTabs(); render(); setTimeout(toView, 120);
        } else toView();
        return;
      }
      if (picked.el && picked.el.getAttribute("aria-selected") !== "true") picked.el.click();
    });
  })();

  /* a tab change crossfades like an app's, not a jump (Jose, Sep 29, 2026):
     the browser keeps a picture of the old board and fades it into the new.
     The stack's own tab keeps its double tap untouched. */
  sbar.addEventListener("click", function (e) {
    var t = e.target.closest(".sptab");
    /* the NFL shield and the day page's calendar carry a double tap: their
       change is not faded, because on the phone the second tap landed on the
       fade's picture and never reached the icon (Jose, Oct 3, 2026: "it's not
       even loading anything, just the page") */
    if (!t || window._vtNow || t.dataset.sp === "form" || t.dataset.sp === "nfl" || t.dataset.sp === "all" || t.dataset.sp === "college-football" || t.dataset.sp === "mma" || t.dataset.sp === "nba" || !document.startViewTransition ||
        (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches)) return;
    e.stopImmediatePropagation(); e.preventDefault();
    var vt0 = document.startViewTransition(function () { window._vtNow = true; try { t.click(); } finally { window._vtNow = false; } });
    /* a transition cut short by the next tap is not an error */
    vt0.ready.catch(function () {}); vt0.finished.catch(function () {});
  }, true);
  var PAGEY = {};
  sbar.addEventListener("click", function (e) {
    var t = e.target.closest(".sptab");
    if (!t) return;
    /* each page keeps the place he left it at */
    var from = sport + FIGHTKIND, to = t.dataset.sp + (t.dataset.fk || "");
    if (from !== to) { PAGEY[from] = window.scrollY; Promise.resolve().then(function () { if (sport + FIGHTKIND === to) window.scrollTo(0, PAGEY[to] || 0); }); }
    sport = t.dataset.sp;
    FIGHTKIND = t.dataset.fk || "";
    if (window._midSync) setTimeout(window._midSync, 0);
    if (window._lgSync) setTimeout(window._lgSync, 0);
    sbar.querySelectorAll(".sptab").forEach(function (x) {
      x.setAttribute("aria-selected", isCur(x) ? "true" : "false");
    });
    var weekly = sport === "nfl" || sport === "college-football";
    /* the top rail carries the week itself now, so a league's own week picker
       would be the same row twice. The fights keep theirs -- a card is not a
       week -- and so does the form page (Jose, Sep 18, 2026). */
    wbar.hidden = sport !== "form";
    dbar.hidden = sport === "form";
    /* the Stacked button lands on the field every time; CLIPS and the weeks
       are reached from the bar under it (Jose, Sep 29, 2026) */
    /* the field is parked: the button lands on CLIPS, ranked (Jose, Oct 6, 2026) */
    if (sport === "form") { formWeek = window.HOTFIELD ? "season" : "clips"; formTabs(); render(); return; }
    /* the rail counts in days on the calendar, weeks on the football and
       months on the fights, so the key is translated when the sport changes
       rather than carried over (Jose, Sep 18, 2026) */
    var want = railKind(), was = day;
    var anchor = /^W\d+$/.test(was)
      ? (spans().filter(function (x) { return "W" + x.w === was; })[0] || {}).at
      : (/^\d{4}-\d{2}$/.test(was)
          ? Date.parse(was + "-15T18:00:00Z")
          : (DAYS.filter(function (d2) { return d2[0] === was; })[0] || [])[1]);
    anchor = anchor ? new Date(anchor).toISOString() : new Date().toISOString();
    /* a league tab opens on the week being played, not on the week holding
       whatever day he was last looking at: reading Sunday's cards and then
       tapping NFL was landing him back in week one (Jose, Sep 21, 2026) */
    if (want === "week") {
      day = "W" + (sport === "nfl" ? weekOf(SCHED, WEEKS) : cfbNow());
    }
    /* the fights open on the month of the next card -- or the one on now --
       never on the month of the week he was reading elsewhere: week 8 of the
       NFL was landing him in November's cards (Jose, Sep 28, 2026) */
    else if (want === "month") {
      var soon = Date.now() - 8 * 3600000, nextCard = null;
      (typeof FIGHTS === "object" ? fightRows() : []).forEach(function (f) {
        var t = Date.parse(f[2]);
        if (t >= soon && (nextCard === null || t < nextCard)) nextCard = t;
      });
      day = monthKeyOf(new Date(nextCard || Date.now()).toISOString());
    }
    /* the calendar opens on today, not on the first day of the week he was
       just looking at: coming off Week 2 it landed on Thursday 9/17, the
       week's first kickoff, three days behind (Jose, Sep 20, 2026: "it needs
       to take me to today, it's been taking me to 9/17") */
    else if (sport === "nba") { nbaWindow(Date.now()); day = (openingDay(nbaDays()) || [today])[0]; }
    else day = (openingDay(DAYS) || [dayKeyOf(anchor)])[0];
    if (sport === "mma") {
      mmaMonth = day;
      monthTabs();
    }
    if (weekly) {
      /* open on the week holding the day already chosen, if it holds one */
      if (sport === "nfl") week = weekOf(SCHED, WEEKS);
      else cfbWeek = cfbNow();
      weekTabs(sport === "nfl" ? WEEKS : CFB_WEEKS,
               sport === "nfl" ? week : cfbWeek);
    }
    buildDays();
    render();
  });

  (function ticking() {
    var face = document.getElementById("clock");
    if (!face) return;          /* the clock row came off the header */
    function show() {
      face.textContent = new Date().toLocaleString("en-US", {
        timeZone: "America/New_York", weekday: "short", month: "numeric",
        day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit"
      }).replace(",", "") + " ET";
    }
    show();
    setInterval(show, 1000);
  })();
  /* Lift each percentage out of its chip and stand it over the bar. Read at
     load, so a price rewritten by refresh.py brings its own number with it. */
  document.querySelectorAll(".ptdx--v2:not(.ptdx--balls) .ptdside").forEach(function (pane) {
    pane.querySelectorAll(".ptdbtn").forEach(function (chip) {
      var pct = chip.querySelector(".pct");
      var line = chip.querySelector(".ptdline");
      if (!pct || !line) return;
      var n = parseInt(line.textContent, 10);
      var out = document.createElement("span");
      out.className = "ptdpct ptdpct--n" + n;
      out.textContent = pct.textContent.trim();
      pane.appendChild(out);
    });
  });

  /* today when today has games; otherwise the next day that does, and only
     when the whole list is behind us, its last day. Opening on last Saturday
     on a Wednesday was the old rule (Jose, Sep 16, 2026). */
