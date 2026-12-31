  function inBout(card, sel) {
    var out = [].slice.call(card.querySelectorAll(sel));
    document.querySelectorAll("dialog.sheet").forEach(function (d) {
      if (d._card === card) out = out.concat([].slice.call(d.querySelectorAll(sel)));
    });
    return out;
  }
  function paidMethods(card, winner, how, round, clock) {
    /* kept on the card: the sheet is written again whenever it is opened, and
       the green on the prices that paid has to go back on with it
       (Jose, Sep 22, 2026: "highlight the buttons in there that won") */
    card._paid = [winner, how, round, clock];
    if (typeof markBoutWay === "function") markBoutWay(card);
    var k = (how || "").toLowerCase();
    var ko = k.indexOf("ko") >= 0 || k.indexOf("knockout") >= 0;
    var sub = k.indexOf("sub") >= 0;
    var dec = k.indexOf("dec") >= 0 || k === "ud" || k === "md" || k === "sd";
    var ud = dec && (k.indexOf("unanimous") >= 0 || k === "ud");
    var sdmd = dec && (k.indexOf("split") >= 0 || k.indexOf("majority") >= 0 || k === "sd" || k === "md");
    var rn = parseInt(round, 10) || 0;
    /* the clock reads as time elapsed in the round: 0:47 is inside the first
       minute, 4:55 is inside the last ten seconds */
    var secs = -1, mm = /^(\d+):(\d\d)$/.exec(String(clock || "").trim());
    if (mm) secs = parseInt(mm[1], 10) * 60 + parseInt(mm[2], 10);
    var fin = ko || sub;
    var w = surname(winner);
    var side = w && w === surname(card.dataset.lf) ? 0 : w && w === surname(card.dataset.rf) ? 1 : -1;
    var MAN = { ko: ko, sub: sub, dec: dec, kosub: fin, finish: fin, kodec: ko || dec,
                subdec: sub || dec, koonly: ko, subonly: sub, deconly: dec, finishonly: fin,
                cards: dec, ud: ud, sdmd: sdmd,
                rd1only: rn === 1 && fin, rd12: fin && rn > 0 && rn <= 2,
                rd34: fin && (rn === 3 || rn === 4) };
    var FIGHT = { dist: dec, nodist: fin, anyko: ko, anysub: sub, anydec: dec,
                  anyud: ud, anysdmd: sdmd,
                  first60: fin && rn === 1 && secs >= 0 && secs <= 60,
                  last10: fin && secs >= 290 };
    for (var n = 1; n <= 5; n++) {
      MAN["rd" + n] = fin && rn === n;
      MAN["kord" + n] = ko && rn === n;
      MAN["subrd" + n] = sub && rn === n;
      FIGHT["anykord" + n] = ko && rn === n;
      FIGHT["anysubrd" + n] = sub && rn === n;
    }
    /* the last round, or the cards: whichever way it went past the rest */
    var nr = (FPROPS[card.dataset.bout] || {}).rounds || 3;
    MAN.rdlastdec = dec || (fin && rn === nr);

    inBout(card, ".mkt .price.paid").forEach(function (b) { b.classList.remove("paid"); });
    inBout(card, ".mkt .mktrow[data-mkt]").forEach(function (row) {
      var m = row.dataset.mkt;
      if (m in FIGHT) {
        var b = row.querySelector(".mktcell .price") || row.querySelector(".price");
        if (b && FIGHT[m]) b.classList.add("paid");
      } else if (m in MAN && side >= 0 && MAN[m]) {
        var slot = row.children[side === 0 ? 0 : 2];
        if (slot && slot.classList.contains("price")) slot.classList.add("paid");
      }
    });
    /* the cells in an across-row are nobody's side -- any KO, goes the
       distance -- so the result alone decides them (Jose, Sep 18, 2026) */
    inBout(card, ".mkt .fs5cell[data-mkt]").forEach(function (cell) {
      var m = cell.dataset.mkt, b = cell.querySelector(".price");
      if (b && FIGHT[m]) b.classList.add("paid");
    });

    /* And his own. The marks above say which prices the fight paid; nothing
       said what HIS bets did, so a gold border sat on a leg for ever and
       settled nothing (Jose, Sep 22, 2026: "why would I want that without it
       settling?"). Every placed leg on the card turns green if it came in and
       red if it did not -- the round markets with the rest. */
    var settleLeg = function (b, m, side2) {
      if (!b || !b.classList.contains("placed")) return;
      var won = (m in FIGHT) ? !!FIGHT[m]
              : (m in MAN) ? (side2 >= 0 && side2 === side && !!MAN[m])
              : null;
      if (won === null) return;
      b.classList.toggle("won", !!won);
      b.classList.toggle("lost", !won);
    };
    inBout(card, ".mkt .mktrow[data-mkt]").forEach(function (row) {
      var m = row.dataset.mkt;
      if (m in FIGHT) {
        settleLeg(row.querySelector(".mktcell .price") || row.querySelector(".price"), m, -1);
        return;
      }
      [0, 2].forEach(function (i) {
        var slot = row.children[i];
        if (slot && slot.classList.contains("price")) settleLeg(slot, m, i === 0 ? 0 : 1);
      });
    });
    inBout(card, ".mkt .fs5cell[data-mkt]").forEach(function (cell) {
      settleLeg(cell.querySelector(".price"), cell.dataset.mkt, -1);
    });
    /* the card's own four rows: the club price and the way it ended */
    var rowKey = { KO: "ko", SUB: "sub", DEC: "dec" };
    card.querySelectorAll(".gstack .gline").forEach(function (ln) {
      var tag = ln.querySelector(".grn");
      var m = tag ? rowKey[tag.textContent.trim().toUpperCase()] : "ml";
      if (!m) return;
      ln.querySelectorAll(".gh2h").forEach(function (cell, i) {
        var b = cell.querySelector(".price");
        if (!b) return;
        var won = m === "ml" ? (i === side) : (i === side && !!MAN[m]);
        /* the price that paid is green on the card the way it is on the
           sheet -- only a leg he placed was ever marked here, so a finished
           bout sat with its four rows plain grey (Jose, Sep 23, 2026: "you
           know what we do in the modal?") */
        b.classList.toggle("paid", !!won);
        if (!b.classList.contains("placed")) return;
        b.classList.toggle("won", !!won);
        b.classList.toggle("lost", !won);
      });
    });
    if (window.oneLeftSoon) window.oneLeftSoon();
  }
  /* How a bout actually ended, from the one ESPN feed that says so.
     The scoreboard only writes "Unofficial Winner Decision", so every
     decision read DEC and the unanimous price was never marked -- and a
     decision has to be unanimous, split or majority, so one of those three
     paid every time (Jose, Sep 19, 2026: "if he won by dec he had to win by
     one of these"). The bout's own status carries "Decision - Unanimous",
     short "U Dec". It is asked once per bout, after it is settled. */
  /* ---- the fight, played back on the card ----
     Every strike ESPN logged, laid where it landed: red field for the man on
     the left, blue for the right, head at the top and legs at the bottom, a
     dot for the head, a square for the body, a diamond for the legs. A clinch
     slides the seam toward whoever has hold; a takedown turns the whole
     thing a quarter turn; a knockdown drops the downed man's field and only
     his. The clock runs down the middle, round bars across it, and the finish
     is one line from the clock to the mark. Drag to scrub; let go and it
     plays on; it plays once and REPLAY starts it over. The moments come from
     data/fight_plays.jsonl by way of site/anim/<bout>.json, so a card that
     has a file gets the rewind and one that does not gets nothing
     (Jose, Sep 20, 2026, built card by card through the night). */
  function fightAnim(svg, d, againBtn) {
    var NS = "http://www.w3.org/2000/svg";
    /* never fewer rounds than the bout was fought */
    d.rounds = Math.max(+d.rounds || 3, +d.fr || 1);
    var W = 400, FH = 292, CX = 200, CY = 146, TOTAL = d.rounds * 300, SPEED = 30;
    var FL = 46, FR = 354;
    var RED = "#e04e3c", BLUE = "#567ae0";
    var HIT = {a: {1: "#b5392a", 0: "#e09183"}, b: {1: "#2f57b5", 0: "#8fabe8"}};
    var BAND = {head: [12, 84], body: [108, 184], leg: [206, 282]};
    var NEAR = {g: [0.04, 0.20], c: [0.18, 0.44], d: [0.42, 0.96]};
    var CLIP = "clipF" + d.bout;
    var el = function (n, at) { var e = document.createElementNS(NS, n); for (var k in at) e.setAttribute(k, at[k]); return e; };
    var y = function (t) { return (t / TOTAL) * FH; };

    var spin, redF, blueF, marksA, marksB, ctrl, nowL, tally, tallyG = [], foot, voidA, voidB, GROW = [];
    var laid = [], lastSeam = -1;
    var count = {}, placed = {}, i = 0, seam = CX, wantSeam = CX, turn = 0, wantTurn = 0, ground = false;
    var t0 = performance.now(), held = false, heldT = 0, shownT = 0, over = false, dead = false;
    var shakeUntil = 0, shakeSide = 0, subUntil = 0, subSide = 0, pauseUntil = 0, pauseInk = "#39ff88";
    var kdUntil = 0, kdDown = "", dropA = 0, dropB = 0, momAt = 0;

    function build() {
      svg.innerHTML = "";
      var defs = el("defs", {}), cp = el("clipPath", {id: CLIP});
      cp.appendChild(el("rect", {x: FL, y: 0, width: FR - FL, height: FH})); defs.appendChild(cp); svg.appendChild(defs);
      var holder = el("g", {"clip-path": "url(#" + CLIP + ")"});
      spin = el("g", {transform: "rotate(0 " + CX + " " + CY + ")"});
      redF = el("rect", {x: FL, y: -260, width: CX - FL, height: 820, fill: RED, "fill-opacity": 0.16});
      blueF = el("rect", {x: CX, y: -260, width: FR - CX, height: 820, fill: BLUE, "fill-opacity": 0.16});
      marksA = el("g", {}); marksB = el("g", {});
      spin.appendChild(redF); spin.appendChild(blueF); spin.appendChild(marksA); spin.appendChild(marksB);
      holder.appendChild(spin); svg.appendChild(holder);
      voidA = el("rect", {x: 0, y: 0, width: 0, height: 0, fill: "#0d0d0d"});
      voidB = el("rect", {x: 0, y: 0, width: 0, height: 0, fill: "#0d0d0d"});
      holder.appendChild(voidA); holder.appendChild(voidB);
      ctrl = el("g", {}); svg.appendChild(ctrl);
      /* control, the orange bar: each hold the recorder saw, d.ctl, from
         the second he took it to the second it ended, on the clock that runs
         down the middle and on his own side of it (red left, blue right). It
         is not there until the clock reaches it, grows only while he holds,
         and stops where the hold stopped. It stays on the clock when the
         field turns for the ground: it marks WHEN, and the clock does not
         turn. A bout with no live readings has no bar -- a round's total
         spread over the round was a guess (Jose, Nov 7, Nov 8, Dec 5, 2026:
         "needs to be as it's happening, not guessing") */
      GROW = [];
      (d.ctl || []).forEach(function (c) {
        if (!(c.t1 > c.t0)) return;
        var r = el("rect", {x: c.w === "a" ? 189 : 205, y: y(c.t0), width: 6, height: 0, rx: 2, fill: "#f0913c", "fill-opacity": 0.9});
        ctrl.appendChild(r);
        GROW.push({r: r, t0: c.t0, t1: c.t1});
      });
      svg.appendChild(el("line", {x1: CX, y1: 0, x2: CX, y2: FH, stroke: "#fff", "stroke-width": 3}));
      for (var r = 0; r <= d.rounds; r++) {
        var yy = Math.max(4, Math.min(FH, y(r * 300))), w = (r === 0 || r === d.rounds) ? 24 : 16;
        svg.appendChild(el("line", {x1: CX - w, y1: yy, x2: CX + w, y2: yy, stroke: "#fff", "stroke-width": 4}));
        if (r < d.rounds)
          svg.appendChild(el("line", {x1: 190, y1: y(r * 300 + 150), x2: 210, y2: y(r * 300 + 150),
            stroke: "#fff", "stroke-opacity": 0.55, "stroke-width": 2.5}));
      }
      nowL = el("line", {x1: 148, y1: 0, x2: 252, y2: 0, stroke: "#fff", "stroke-opacity": 0.75, "stroke-width": 1.5});
      svg.appendChild(nowL);
      foot = el("text", {x: CX, y: 318, "text-anchor": "middle", fill: "#9a9a9a",
        "font-family": "Barlow Condensed, Arial Narrow, sans-serif", "font-size": 12, "font-weight": 700, "letter-spacing": 2.2});
      foot.textContent = "R1 5:00"; svg.appendChild(foot);
      tally = {}; tallyG = []; count = {ahead: 0, abody: 0, aleg: 0, bhead: 0, bbody: 0, bleg: 0};
      var R = 15;
      [["a", "head", 21, 32], ["a", "body", 21, 130], ["a", "leg", 21, 228],
       ["b", "head", 379, 32], ["b", "body", 379, 130], ["b", "leg", 379, 228]].forEach(function (q) {
        var wv = q[0], k = q[1], x = q[2], yy2 = q[3];
        var g = el("g", {});
        g.appendChild(el("circle", {cx: x, cy: yy2, r: R + 3, fill: "#0b0b0b", "fill-opacity": 0.72}));
        var shape;
        if (k === "head") shape = el("circle", {cx: x, cy: yy2, r: R, fill: "none", stroke: "#fff", "stroke-opacity": 0.30, "stroke-width": 1.5});
        else if (k === "body") shape = el("rect", {x: x - R, y: yy2 - R, width: R * 2, height: R * 2, rx: 2, fill: "none", stroke: "#fff", "stroke-opacity": 0.30, "stroke-width": 1.5});
        else shape = el("polygon", {points: x + "," + (yy2 - R * 1.25) + " " + (x + R) + "," + yy2 + " " + x + "," + (yy2 + R * 1.25) + " " + (x - R) + "," + yy2,
          fill: "none", stroke: "#fff", "stroke-opacity": 0.30, "stroke-width": 1.5});
        var e = el("text", {x: x, y: yy2 + 6, "text-anchor": "middle", fill: "#fff", "fill-opacity": 1,
          "font-family": "Barlow Condensed, Arial Narrow, sans-serif", "font-size": 18, "font-weight": 700, "letter-spacing": 0.5});
        e.textContent = "0";
        g.appendChild(shape); g.appendChild(e); svg.appendChild(g); tally[wv + k] = e; tallyG.push(g);
      });
    }

    function diamond(cx, cy, r) {
      return cx + "," + (cy - r * 1.25) + " " + (cx + r) + "," + cy + " " + cx + "," + (cy + r * 1.25) + " " + (cx - r) + "," + cy;
    }
    function addMark(e, live) {
      var onRed = (e.w === "b");
      var x, c;
      if (e.grey) {
        x = onRed ? FL + 8 + Math.random() * (seam - FL - 16) : seam + 8 + Math.random() * (FR - seam - 16);
        c = el("circle", {cx: x, cy: 10 + Math.random() * (FH - 20), r: 2.6, fill: "#9a9a9a", "fill-opacity": 0.34});
        (onRed ? marksA : marksB).appendChild(c);
        laid.push({el: c, side: onRed ? "a" : "b", kind: "head", r: 2.6, cy: +c.getAttribute("cy"),
                   frac: onRed ? (x - FL) / (CX - FL) : (x - CX) / (FR - CX)});
        return;
      }
      if (e.miss) {
        x = onRed ? FL + 8 + Math.random() * (seam - FL - 16) : seam + 8 + Math.random() * (FR - seam - 16);
        c = el("circle", {cx: x, cy: 10 + Math.random() * (FH - 20), r: 3.4, fill: "none",
                          stroke: "#9a9a9a", "stroke-opacity": 0.22, "stroke-width": 1.2});
        (onRed ? marksA : marksB).appendChild(c);
        laid.push({el: c, side: onRed ? "a" : "b", kind: "head", r: 3.4, cy: +c.getAttribute("cy"),
                   frac: onRed ? (x - FL) / (CX - FL) : (x - CX) / (FR - CX)});
        return;
      }
      var ink = HIT[e.w][e.sig ? 1 : 0], b = BAND[e.k];
      var zone = NEAR[e.p || "d"], reach = onRed ? CX - FL - 14 : FR - CX - 14;
      var key = (onRed ? "a" : "b") + e.k; placed[key] = placed[key] || [];
      var cx = 0, cy = 0, far = -1;
      for (var k = 0; k < 12; k++) {
        var off = (zone[0] + Math.random() * (zone[1] - zone[0])) * reach;
        var px = onRed ? CX - 10 - off : CX + 10 + off, py = b[0] + Math.random() * (b[1] - b[0]);
        var near = 1e9, seen = placed[key];
        for (var j = Math.max(0, seen.length - 70); j < seen.length; j++) {
          var dx = seen[j][0] - px, dy = seen[j][1] - py, dd = dx * dx + dy * dy;
          if (dd < near) near = dd;
        }
        if (near > far) { far = near; cx = px; cy = py; }
        if (far > 150) break;
      }
      placed[key].push([cx, cy]);
      var end = e.kd ? 12 : 4;
      if (e.k === "head") c = el("circle", {cx: cx, cy: cy, r: end, fill: ink});
      else if (e.k === "body") c = el("rect", {x: cx - end, y: cy - end, width: end * 2, height: end * 2, rx: 1, fill: ink});
      else c = el("polygon", {points: diamond(cx, cy, end), fill: ink});
      if (e.kd) {
        c.setAttribute("stroke", "#fff"); c.setAttribute("stroke-width", 2);
        var ended = Math.abs(e.t - d.stop) < 12 && (d.how === "TKO" || d.how === "KO");
        kdUntil = ended ? Infinity : performance.now() + 1100;
        kdDown = (e.w === "a") ? "b" : "a";
      }
      (onRed ? marksA : marksB).appendChild(c);
      laid.push({el: c, side: onRed ? "a" : "b", kind: e.k, r: end, cy: cy,
                 frac: onRed ? (cx - FL) / (CX - FL) : (cx - CX) / (FR - CX)});
      if (live) {
        var born = performance.now();
        (function pop(now) {
          var kk = Math.min(1, (now - born) / 300);
          var r = end * (0.25 + 0.75 * (1 - Math.pow(1 - kk, 3)) + 0.9 * kk * (1 - kk));
          if (e.k === "head") c.setAttribute("r", r);
          else if (e.k === "body") { c.setAttribute("x", cx - r); c.setAttribute("y", cy - r); c.setAttribute("width", r * 2); c.setAttribute("height", r * 2); }
          else c.setAttribute("points", diamond(cx, cy, r));
          if (kk < 1 && !dead) requestAnimationFrame(pop);
        })(born);
      }
      var side = e.w === "b" ? "a" : "b";
      count[side + e.k] += 1; tally[side + e.k].textContent = count[side + e.k];
    }

    function applyState(e) {
      var td = d.moments.some(function (m) { return m.what === "Takedown" && Math.abs(m.t - e.t) < 34; });
      var holding = (e.ac > 0 || e.bc > 0);
      if (e.gr > 0) ground = true;
      else if (e.cl > 0) ground = false;
      else if (holding && td) ground = true;
      else if (!holding) ground = false;
      var clinch = !ground && e.cl > 0;
      wantTurn = ground ? (e.ac >= e.bc ? 90 : -90) : 0;
      wantSeam = ground ? CX : (clinch ? (e.ac >= e.bc ? FL + (FR - FL) * 0.80 : FL + (FR - FL) * 0.20) : CX);
      /* the bars are grown by sayClock, stretch by stretch */
    }

    function paint() {
      var want = performance.now() < kdUntil ? FH * 0.20 : 0;
      var tA = (kdDown === "a") ? want : 0, tB = (kdDown === "b") ? want : 0;
      dropA += (tA - dropA) * 0.24;
      dropB += (tB - dropB) * 0.24;
      redF.setAttribute("width", Math.max(0, seam - FL));
      redF.setAttribute("y", -260 + dropA);
      blueF.setAttribute("x", seam);
      blueF.setAttribute("y", -260 + dropB);
      blueF.setAttribute("width", Math.max(0, FR - seam));
      marksA.setAttribute("transform", "translate(0 " + dropA.toFixed(1) + ")");
      marksB.setAttribute("transform", "translate(0 " + dropB.toFixed(1) + ")");
      voidA.setAttribute("x", FL); voidA.setAttribute("width", Math.max(0, seam - FL)); voidA.setAttribute("height", dropA);
      voidB.setAttribute("x", seam); voidB.setAttribute("width", Math.max(0, FR - seam)); voidB.setAttribute("height", dropB);
      spin.setAttribute("transform", "rotate(" + turn + " " + CX + " " + CY + ")");
      if (Math.abs(seam - lastSeam) > 0.3) {
        lastSeam = seam;
        for (var j = 0; j < laid.length; j++) {
          var m = laid[j];
          var x = m.side === "a" ? FL + m.frac * (seam - FL) : seam + m.frac * (FR - seam);
          if (m.kind === "head") m.el.setAttribute("cx", x.toFixed(1));
          else if (m.kind === "body") m.el.setAttribute("x", (x - m.r).toFixed(1));
          else m.el.setAttribute("points", diamond(x, m.cy, m.r));
        }
      }
    }
    function growControl(t) {
      for (var g = 0; g < GROW.length; g++) {
        var b = GROW[g];
        var h = t <= b.t0 ? 0 : Math.max(1.5, y(Math.min(t, b.t1)) - y(b.t0));
        b.r.setAttribute("height", h.toFixed(1));
        b.r.setAttribute("y", y(b.t0).toFixed(1));
      }
    }
    function sayClock(t) {
      growControl(t);
      var rd = Math.min(d.rounds, Math.floor(t / 300) + 1), left = 300 - (t - (rd - 1) * 300);
      foot.textContent = "R" + rd + " " + Math.floor(left / 60) + ":" + ("0" + Math.floor(left % 60)).slice(-2);
      foot.setAttribute("fill", "#9a9a9a");
      nowL.setAttribute("y1", y(t)); nowL.setAttribute("y2", y(t));
    }
    function drawFinish() {
      if (d.won === null || d.won === undefined) return;
      if (d.how === "UD" || d.how === "SD" || d.how === "MD") return;
      var loser = (d.won === 0) ? "b" : "a";
      var band = BAND[d.fb || "head"];
      var sx = loser === "a" ? FL + (seam - FL) * 0.55 : seam + (FR - seam) * 0.55;
      var sy = (band[0] + band[1]) / 2;
      var yy = y(d.stop);
      var g = el("g", {});
      g.appendChild(el("line", {x1: CX, y1: yy, x2: sx, y2: sy, stroke: "#fff", "stroke-opacity": 0.85, "stroke-width": 1.5}));
      var sym = (d.how === "SUB") ? "msub" : "mko", size = 40;
      var u = document.createElementNS(NS, "use");
      u.setAttribute("href", "#" + sym);
      u.setAttribute("x", sx - size / 2); u.setAttribute("y", sy - size / 2);
      u.setAttribute("width", size); u.setAttribute("height", size);
      g.appendChild(u);
      svg.appendChild(g);
      tallyG.forEach(function (t) { svg.appendChild(t); });
    }
    function sayDone() {
      growControl(d.stop + 1);
      foot.textContent = d.how + (d.fr ? " · R" + d.fr : "") + (d.fc ? " " + d.fc : "");
      foot.setAttribute("fill", "#ffffff");
      nowL.setAttribute("y1", y(d.stop)); nowL.setAttribute("y2", y(d.stop));
      nowL.setAttribute("stroke-opacity", 1); nowL.setAttribute("stroke-width", 3);
      drawFinish();
    }
    function reset() {
      build(); placed = {}; laid = []; lastSeam = -1; i = 0; momAt = 0;
      shakeUntil = subUntil = pauseUntil = kdUntil = 0; kdDown = ""; dropA = dropB = 0;
      svg.style.background = "";
      seam = wantSeam = CX; turn = wantTurn = 0;
      ground = false; shownT = 0; over = false;
    }
    function seek(target) {
      if (target < shownT) reset();
      runMoments(target);
      while (i < d.ev.length && d.ev[i].t <= target) {
        var e = d.ev[i++];
        if (e.state) applyState(e); else addMark(e, false);
      }
      seam = wantSeam; turn = wantTurn; paint();
      shownT = target; sayClock(target);
    }
    function runMoments(t) {
      while (momAt < d.moments.length && d.moments[momAt].t <= t) {
        var m = d.moments[momAt++], w = m.what;
        if (w === "Takedown Attempt") { shakeUntil = performance.now() + 900; shakeSide = (Math.random() < 0.5) ? -1 : 1; }
        else if (w === "Submission Attempt") { subUntil = performance.now() + 2600; subSide = ground ? (turn >= 0 ? 1 : -1) : 1; }
        else if (w === "Round Pause" || w.indexOf("Pause Reason") === 0) { pauseUntil = performance.now() + 2200; pauseInk = w.indexOf("Eye Poke") > -1 ? "#f0913c" : "#39ff88"; }
        else if (w === "Round Unpause") { pauseUntil = 0; }
        else if (w === "Reversal") { if (ground) wantTurn = -wantTurn; }
      }
    }
    function frame(now) {
      if (held || dead) return;
      var t = ((now - t0) / 1000) * SPEED;
      if (t > d.stop) { over = true; seam = wantSeam; turn = wantTurn; paint(); sayDone(); return; }
      sayClock(t);
      while (i < d.ev.length && d.ev[i].t <= t) {
        var e = d.ev[i++];
        if (e.state) applyState(e); else addMark(e, true);
      }
      runMoments(t);
      var now2 = performance.now();
      var seamWant = wantSeam, turnWant = wantTurn;
      if (now2 < subUntil) {
        seamWant = ground ? CX : (subSide > 0 ? FL + (FR - FL) * 0.80 : FL + (FR - FL) * 0.20);
        if (ground) turnWant = wantTurn;
      }
      if (now2 < shakeUntil) {
        var kk = (shakeUntil - now2) / 900;
        seamWant = CX + shakeSide * 52 * Math.sin(kk * Math.PI * 3) * kk;
      }
      seam += (seamWant - seam) * 0.12;
      turn += (turnWant - turn) * 0.035;
      svg.style.background = now2 < pauseUntil
        ? (pauseInk === "#f0913c" ? "rgba(240,145,60,0.13)" : "rgba(57,255,136,0.13)") : "";
      paint(); shownT = t;
      requestAnimationFrame(frame);
    }
    var atY = function (ev) {
      var r = svg.getBoundingClientRect();
      var vy = ((ev.clientY - r.top) / r.height) * 330;
      return Math.max(0, Math.min(d.stop, (vy / FH) * TOTAL));
    };
    svg.addEventListener("pointerdown", function (ev) {
      held = true; over = false;
      try { svg.setPointerCapture(ev.pointerId); } catch (x) {}
      heldT = atY(ev); seek(heldT);
    });
    svg.addEventListener("pointermove", function (ev) { if (held) { heldT = atY(ev); seek(heldT); } });
    function letGo() {
      if (!held) return;
      held = false;
      t0 = performance.now() - (heldT / SPEED) * 1000;
      requestAnimationFrame(frame);
    }
    ["pointerup", "pointercancel", "pointerleave"].forEach(function (k) { svg.addEventListener(k, letGo); });
    if (againBtn) againBtn.addEventListener("click", function () {
      if (dead) return;
      reset(); t0 = performance.now(); requestAnimationFrame(frame);
    });
    reset();
    requestAnimationFrame(frame);
    return { kill: function () { dead = true; held = false; } };
  }

  /* which bouts we hold the moments for, read once from the site */
  var ANIMS = null, ANIMWAIT = [];
  window.animPath = function (id) { var a = (window.ANIMS || {})[id]; return "anim/" + ((a && a.dir) || "") + id + ".json"; };
  function animList(then) {
    if (ANIMS) return then(ANIMS);
    ANIMWAIT.push(then);
    if (ANIMWAIT.length > 1) return;
    /* the card's own recorder only: the second one started mid-card on
       Oct 3, 2026 kept its rewinds in anim/live/, a one-off whose list was
       still asked for on every open (Oct 12, 2026) */
    fetch("anim/index.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
      .then(function (j) {
        ANIMS = j || {};
        window.ANIMS = ANIMS;
      })
      .catch(function () { ANIMS = {}; })
      .then(function () { var w = ANIMWAIT; ANIMWAIT = []; w.forEach(function (f) { f(ANIMS); }); });
  }
  var REWIND = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="6" width="2.6" height="12" rx="0.8" fill="currentColor"/>' +
               '<polygon points="19,6 9,12 19,18" fill="currentColor"/></svg>';
  /* the rewind, beside FINAL, on a bout that has a file; and what it opens */
  /* while a card is being fought, its rewinds land a bout at a time: the
     list is read again every two minutes and finished bouts get their button */
  /* read again on the fight beat only, while a card is being fought (Jose,
     Oct 12, 2026: "this should only be when fights are on") */
  (window.FIGHTBEAT = window.FIGHTBEAT || []).push(function () {
    ANIMS = null;
    document.querySelectorAll('.gcard[data-bout]').forEach(function (c) { armRewind(c); });
  });
  function armRewind(card) {
    if (!card || !card.dataset.bout) return;
    var gt = card.querySelector(".gtime");
    /* the button is looked for on the CARD, not inside the clock: on a bout
       card it rides the top line instead, so a guard that only searched the
       clock never saw the one already made and built a second every pass
       (Jose, Sep 22, 2026: "why are there two rewind buttons?") */
    if (!gt || !gt.querySelector(".fhow") || card.querySelector(".frewind")) return;
    animList(function (list) {
      if (!list[card.dataset.bout]) return;
      var fh = gt.querySelector(".fhow");
      if (!fh || card.querySelector(".frewind")) return;
      var b = document.createElement("button");
      b.className = "frewind"; b.type = "button";
      b.setAttribute("aria-label", "Play the fight back");
      b.setAttribute("aria-pressed", "false");
      b.innerHTML = REWIND;
      b.addEventListener("click", function (e) {
        e.preventDefault(); e.stopPropagation();
        var open = card.querySelector(":scope > .fanim");
        if (open) {
          if (open._anim) open._anim.kill();
          open.parentNode.removeChild(open);
          b.setAttribute("aria-pressed", "false");
          return;
        }
        b.setAttribute("aria-pressed", "true");
        var box = document.createElement("div");
        box.className = "fanim";
        box.innerHTML = '<svg viewBox="0 0 400 330"></svg><button class="again" type="button">REPLAY</button>';
        /* under FINAL, above the rail: the head is the first child and the
           rail is the next, so it goes between them */
        var head = card.querySelector(":scope > .ghead");
        if (head && head.nextSibling) head.parentNode.insertBefore(box, head.nextSibling); else card.appendChild(box);
        fetch(animPath(card.dataset.bout)).then(function (r) { return r.ok ? r.json() : null; })
          .then(function (d) {
            if (!d || !card.contains(box)) return;
            /* the card knows how many rounds the bout was for; the file may
               have been cut with the default */
            var nr = +(FPROPS[card.dataset.bout] || {}).rounds;
            if (nr) d.rounds = Math.max(nr, +d.fr || 1);
            box._anim = fightAnim(box.querySelector("svg"), d, box.querySelector(".again"));
          })
          .catch(function () {});
      });
      /* on a bout card the rewind rides the top line, between the eye and the
         play mark, the way the mock has it (mock-rewind.png). The clock it
         used to sit beside is not drawn there (Jose, Sep 22, 2026) */
      var topline = card.querySelector(".gcard--bout .gtop, .gtop");
      if (card.classList.contains("gcard--bout") && topline) {
        var watch = topline.querySelector(".gwatch");
        if (watch) topline.insertBefore(b, watch);
        else topline.appendChild(b);
      } else {
        fh.parentNode.insertBefore(b, fh.nextSibling);
      }
    });
  }
  window.armRewind = armRewind;
  var EXACT = { "u dec": "UD", "s dec": "SD", "m dec": "MD", "dec": "DEC",
                "ko/tko": "TKO", "ko": "KO", "tko": "TKO", "sub": "SUB",
                "submission": "SUB", "dq": "DQ", "nc": "NC", "draw": "DRAW",
                "t dec": "TD" };
  function exactMethod(card) {
    if (!card || card.dataset.exactMethod || !card.dataset.bout || !card.dataset.event) return;
    card.dataset.exactMethod = "1";
    var u = "https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/" +
            card.dataset.event + "/competitions/" + card.dataset.bout + "/status";
    fetch(espnUrl(u)).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      var res = d && d.result;
      if (!res) return;
      var lab = EXACT[String(res.shortDisplayName || "").toLowerCase().trim()] ||
                EXACT[String(res.displayName || "").toLowerCase().trim()];
      if (!lab) return;
      /* the method rides on the timeline, where a game card carries its down
         and distance. The clock row says FINAL, the same word a finished game
         says, instead of printing the method a second time an inch above it
         (Sep 19, 2026) */
      var gt = card.querySelector(".gtime");
      if (gt) {
        var fw = gt.querySelector(".fwt");
        gt.classList.remove("gtime--live");
        gt.innerHTML = '<span class="fhow">FINAL</span>' + (fw ? fw.outerHTML : "");
        armRewind(card);
      }
      var win = "";
      card.querySelectorAll(".ghead--fight .gteam").forEach(function (s) {
        if (s.querySelector(":scope > .mk.ok")) {
          var n = s.querySelector(".fname");
          if (n) { var cc = n.cloneNode(true), rr = cc.querySelector(".frec");
                   if (rr) rr.parentNode.removeChild(rr); win = cc.textContent.trim(); }
        }
      });
      paidMethods(card, win, lab, d.period, d.displayClock);
      /* the timeline stops where the bout stopped and says how it ended,
         which is the fight's answer to down and distance */
      drawTimeline(card, {format: card._fmt || {}}, d, d.period,
                   lab + (d.period ? " \u00b7 R" + d.period : "") +
                   (d.displayClock ? " " + d.displayClock : ""));
      showHits(card);
    }).catch(function () {});
  }
  /* How far through the bout we are, drawn once and written to after that.
     ESPN gives the round and the seconds elapsed inside it, and the format
     says how many rounds there are, so the whole fight is rounds x five
     minutes and the fill is simply where we have got to. A bout that is over
     stops at the moment it ended and says how. */
  /* The method arrives either shortened (UD, SUB, TKO) or as the words the
     source wrote ("Unanimous Decision", "Submission", "KO/TKO"), depending on
     which of the two settles the bout. Reading only the short form put the
     glove on forty-eight of fifty-four finishes, because everything it did
     not recognise fell through to it (Jose, Sep 22, 2026: "why did you do KO
     icon for all them?"). Both forms are read here, and a method neither
     names draws no mark at all rather than a wrong one. */
  function railMark(type) {
    var t = String(type || "").toUpperCase();
    if (!t) return null;
    /* a disqualification, a no contest and a draw say so in the same boxed
       letters as UD: DQ and NC where it was stopped, D at the end like a
       decision (Jose, Sep 27, 2026) -- a DQ used to wear the glove */
    if (t.indexOf("DQ") >= 0 || t.indexOf("DISQUALIF") >= 0) return { m: "mdq", dec: false };
    if (t === "NC" || t.indexOf("NO CONTEST") >= 0 || t.indexOf("NO-CONTEST") >= 0) return { m: "mnc", dec: false };
    if (t.indexOf("DRAW") >= 0 || t === "D" || t === "DREW") return { m: "mdraw", dec: true };
    if (t.indexOf("SUB") >= 0) return { m: "msub", dec: false };
    if (t.indexOf("DEC") >= 0 || t === "UD" || t === "SD" || t === "MD" || t === "TD") {
      return { m: t.indexOf("SPLIT") >= 0 || t === "SD" ? "msd"
                : t.indexOf("MAJORITY") >= 0 || t === "MD" ? "mmd" : "mud",
               dec: true };
    }
    if (t.indexOf("KO") >= 0 || t.indexOf("KNOCKOUT") >= 0) return { m: "mko", dec: false };
    return null;
  }
  /* The fight's own rail, filled to where it stands. A stoppage puts the
     glove or the submission mark on the line with the clock above it; a
     decision has no clock and its chip stands where the end cap would, so
     nothing straddles the last tick; a bout still on carries the round chip
     on the line with the clock above (Jose, Sep 21, 2026). */
  function fillRail(bar, c, state, rd, pct) {
    bar.querySelectorAll(".frail__fill, .fend").forEach(function (n) { n.remove(); });
    var card0 = cardOf(bar);
    var how = (c && c.how) || (card0 && card0._how) || {};
    if (card0 && c && c.how) card0._how = c.how;
    var got = railMark(how.type);
    var dec = !!(got && got.dec) && state === "post";
    var fill = document.createElement("i");
    fill.className = "frail__fill" + (state === "in" ? " frail__fill--live" : "");
    fill.style.width = (dec ? 100 : Math.max(0, Math.min(100, pct))).toFixed(2) + "%";
    bar.insertBefore(fill, bar.firstChild);
    bar.classList.toggle("frail__bar--dec", dec);

    var end = document.createElement("span");
    end.className = "fend" + (dec ? " fend--end" : "");
    if (!dec) end.style.left = Math.max(0, Math.min(97, pct)).toFixed(2) + "%";
    var mark = state === "post" ? (got && got.m) : ("r" + Math.max(1, rd));
    /* nothing to say, nothing drawn */
    if (!mark) { bar.classList.remove("frail__bar--dec"); return; }
    var clock = state === "post" ? (dec ? "" : (how.time || ""))
                                 : (c.status && c.status.displayClock) || "";
    if (clock) end.innerHTML = '<b class="fclock">' + clock + "</b>";
    end.innerHTML += '<i class="fmethod' + (state === "in" ? " fmethod--rnd" : "") +
      '"><svg viewBox="0 0 26 22" aria-hidden="true"><use href="#' + mark + '"/></svg></i>';
    bar.appendChild(end);
  }
  function drawTimeline(card, c, st, rd, label) {
    /* ESPN's own record first, then the rounds on the bout's card, never a
       guessed three: a five-round stoppage on a three-round rail lands in the
       wrong round (audit, Sep 28, 2026) */
    var rounds = (((c.format || {}).regulation || {}).periods) ||
      parseInt(((typeof FPROPS === "object" && FPROPS[card.dataset.bout]) || {}).rounds, 10) || 3;
    var each = (((c.format || {}).regulation || {}).clock) || 300;
    var state = ((st.type || {}).state) || "";
    var secs = typeof st.clock === "number" ? st.clock : 0;
    var on = (state === "in" && rd >= 1) || state === "post";
    var box = card.querySelector(".tline");
    if (!on) {
      card.classList.remove("has-tline");
      if (box) box.innerHTML = "";
      return;
    }
    if (!box) {
      var head = card.querySelector(".ghead");
      if (!head) return;
      box = document.createElement("div");
      box.className = "tline";
      head.parentNode.insertBefore(box, head.nextSibling);
    }
    /* ESPN's fight clock is time LEFT in the round, not time gone: the log
       shows it walking 4:07, 3:36, 3:04 inside one round and then starting
       again at the top of the next. Read as elapsed, the fill ran backwards
       through every round (Sep 19, 2026, caught in data/fight_log.jsonl). */
    var whole = rounds * each;
    var left = Math.max(0, Math.min(each, secs));
    /* Two different clocks wear the same name. While a bout is on, ESPN's is
       the time LEFT in the round. On a bout that is over, it is the official
       finish time -- how far INTO the round it ended, which is what the
       result reads: TKO R1 1:57 is one minute fifty-seven gone, not left.
       Read as time left, every finished bout was marked in the wrong place:
       a decision that went the full three rounds stopped two thirds along
       the rail, and a first-round knockout at 0:12 was marked a third of the
       way through the fight (Jose, Sep 20, 2026: "why is the settling as dec
       in the second round?"). */
    var into = state === "post" ? left : each - left;
    var gone = Math.max(0, Math.min(whole, (Math.max(1, rd) - 1) * each + into));
    var pct = whole ? (gone / whole) * 100 : 0;
    /* the bout card draws its own rail -- a stretch a round, the finish marked
       ON the line with the clock above it, a decision standing where the end
       cap would (notes/mocks/mock_mma.py). The old timeline stays for cards
       that have not been re-laid. */
    var fbar = card.querySelector(".frail__bar");
    var frail = card.querySelector(".frail");
    if (frail && +frail.dataset.n !== rounds && window.boutRail) {
      card._rounds = rounds;
      window.boutRail(card, frail.previousSibling);
      fbar = card.querySelector(".frail__bar");
    }
    if (fbar) {
      card._railPct = pct;
      if (c && c.how) card._how = c.how;
      fillRail(fbar, c, state, rd, pct);
      card.classList.remove("has-tline");
      if (box) box.innerHTML = "";
      return;
    }
    var wrap = box.querySelector(".tlwrap");
    if (!wrap) {
      /* the round line is marked once, by the tall tick under the rail. It
         used to be marked twice -- a cut on the rail and a tick beneath it at
         the same place, one directly over the other
         (Jose, Sep 19, 2026: "you have 2 ticks on top of each other") */
      var cuts = "";
      /* one tall mark where each round ends, one shorter at each round's
         half, and eight faint ones spread through every round */
      /* seven marks for a three round fight and nothing else: the two ends,
         the two round breaks, and the half of each round. The faint hairlines
         between them were the rail measuring itself, which is not something
         anybody reads (Jose, Sep 19, 2026: "drop em") */
      var ticks = '<i class="rnd" style="left:0"></i>';
      for (var r2 = 0; r2 < rounds; r2++) {
        var from = (r2 / rounds) * 100, span = (1 / rounds) * 100;
        ticks += '<i class="half" style="left:' + (from + span / 2) + '%"></i>';
        ticks += '<i class="rnd" style="left:' + (from + span) + '%"></i>';
      }
      box.innerHTML =
        '<div class="tlwrap">' +
          '<span class="tlat"></span>' +
          '<div class="tlbar"><i class="tlfill"></i>' + cuts +
            '<div class="tltick">' + ticks + "</div></div>" +
        "</div>";
      wrap = box.querySelector(".tlwrap");
    }
    card.classList.add("has-tline");
    /* ESPN's clock jumps: it sits still for fifteen or thirty seconds and
       then moves by that much at once, because it is written cageside when
       something is logged. So the card holds the last reading and walks it
       forward a second at a time, and every fresh reading resets it
       (Jose, Sep 19, 2026: "it should tick, no?"). The seconds between two
       readings are ours, not the cage's, and a correction can pull the clock
       back a little; it is never allowed past the end of the round it is in,
       which is where a guess would do real damage. */
    card._tl = {gone: gone, at: Date.now(), rd: rd, rounds: rounds,
                each: each, whole: whole, live: state === "in" && rd >= 1};
    card._tl.left = left;
    if (card._tl.live) clockOn();
    var fill = wrap.querySelector(".tlfill");
    if (fill) fill.style.width = pct + "%";
    /* the running clock rides over the head of the fill, kept off both ends
       so it never hangs off the card */
    var at = wrap.querySelector(".tlat");
    var said = state === "post"
      ? (label || "FINAL")
      : "R" + rd + (st.displayClock ? " " + st.displayClock : "");   /* as given: time left */
    if (at) {
      at.style.left = Math.max(10, Math.min(90, pct)) + "%";
      if (at.dataset.said !== said) {
        at.dataset.said = said;
        /* a finished bout wears the board's own marks: the glove for a
           knockout, the hold for a submission, UD / SD / MD for a decision,
           then the round's mark, then the official time. The words stay for
           anything the board has no mark for (Jose, Sep 20, 2026: "use the
           icon from the UD page, TKO is the KO icon, then R5") */
        var MK = {TKO: "mko", KO: "mko", SUB: "msub", UD: "mud", SD: "msd", MD: "mmd", DEC: "mdec"};
        var m = state === "post" ? /^([A-Z]+)(?:\s*·\s*R(\d))?(?:\s+(\d+:\d\d))?$/.exec(said) : null;
        if (m && MK[m[1]]) {
          var use = function (id, cls) {
            return '<svg class="' + (cls || "") + '" aria-hidden="true"><use href="#' + id + '"/></svg>';
          };
          at.innerHTML = use(MK[m[1]], MK[m[1]] === "mko" ? "mk--ko" : "") +
                         (m[2] && +m[2] >= 1 && +m[2] <= 5 ? use("r" + m[2]) : "") +
                         (m[3] ? "<span>" + m[3] + "</span>" : "");
          at.setAttribute("aria-label", said);
        } else {
          at.textContent = said;
          at.removeAttribute("aria-label");
        }
      }
    }
  }
  /* one clock for every bout on the board, a beat a second */
  /* a running football clock ticks down each second between readings, never
     further than the next reading can be (ten seconds) */
  /* the two clocks run only while a card has a running clock or a live
     bout, and stop by themselves when none has: they ticked every second
     all day, every day (Oct 12, 2026). clockOn() is called where a reading
     says a clock is running. */
  function clockOn() { if (!window._clockT) window._clockT = setInterval(clockBeat, 1000); }
  function clockBeat() {
    if (!(footBeat() + boutBeat())) { clearInterval(window._clockT); window._clockT = 0; }
  }
  window.clockOn = clockOn;
  function footBeat() {
    var n = 0;
    document.querySelectorAll(".gcard[data-espn]").forEach(function (card) {
      var k = card._clk;
      if (!k || !k.run) return;
      n++;
      var left = Math.max(0, k.sec - Math.min(12, (Date.now() - k.at) / 1000));
      var t = Math.floor(left / 60) + ":" + ("0" + Math.floor(left % 60)).slice(-2);
      card.querySelectorAll(".gclk--two b:first-child").forEach(function (b) { if (b.textContent !== t) b.textContent = t; });
    });
    return n;
  }
  function mmss(n) {
    n = Math.max(0, Math.round(n));
    var m = Math.floor(n / 60), s = n % 60;
    return m + ":" + (s < 10 ? "0" : "") + s;
  }
  function boutBeat() {
    var n = 0;
    document.querySelectorAll(".gcard[data-bout]").forEach(function (card) {
      var t = card._tl;
      if (!t || !t.live) return;
      n++;
      if (!card.classList.contains("live")) return;
      var on = t.gone + (Date.now() - t.at) / 1000;
      /* never past the end of the round we were told we are in */
      on = Math.min(on, t.rd * t.each);
      var wrap = card.querySelector(".tlwrap");
      if (!wrap) return;
      var at = wrap.querySelector(".tlat");
      var fill = wrap.querySelector(".tlfill");
      var pct = t.whole ? (on / t.whole) * 100 : 0;
      if (fill) fill.style.width = pct + "%";
      if (at) {
        at.style.left = Math.max(10, Math.min(90, pct)) + "%";
        /* the cage clock counts down, so that is what the card says */
        var say = "R" + t.rd + " " + mmss(t.each - (on - (t.rd - 1) * t.each));
        if (at.textContent !== say) at.textContent = say;
      }
      var gt = card.querySelector(".gtime .fhow");
      if (gt) {
        var g = "R" + t.rd + " " + mmss(t.each - (on - (t.rd - 1) * t.each));
        if (gt.textContent !== g) gt.textContent = g;
      }
    });
    return n;
  }
  function startedNow(card) {
    var k = Date.parse(card.dataset.kick || "");
    if (!k || k <= Date.now() + 60000) return;
    var at = new Date(Math.floor(Date.now() / 60000) * 60000).toISOString().slice(0, 16) + "Z";
    card.dataset.kick = at;
    FIGHTS.forEach(function (row) { if (String(row[1]) === card.dataset.bout) { row[2] = at; row._began = 1; } });
    var takeIt = function () {
      if (busy() || (!document.hidden && Date.now() - LASTTOUCH < 12000)) {
        clearTimeout(window._buildWait);
        window._buildWait = setTimeout(takeIt, 15000);
        return;
      }
      var wasY = window.scrollY;
      render();
      window.scrollTo(0, wasY);
    };
    clearTimeout(window._buildWait);
    window._buildWait = setTimeout(takeIt, 500);
  }
  function settleBoutCard(card, c) {
        var st = ((c.status || {}).type) || {};
        /* ESPN calls a bout "in" from the walkouts, with round 0 and the word
           Pre-fight on it. Locking on that killed every price on the card
           before a punch was thrown -- forty minutes before, in the Tuivasa
           bout (Jose, Sep 19, 2026: "why can't I bet Despaigne, buttons
           aren't working"). A bout is under way when it has a round. */
        var rd = parseInt((c.status || {}).period, 10) || 0;
        var going = st.state === "post" || (st.state === "in" && rd >= 1);
        card.classList.toggle("live", st.state === "in" && rd >= 1);
        /* a bout that has started started now, whatever the book's clock
           said: DraftKings had Onley v Bierley at 9:15 and it opened the card,
           so a LIVE bout sat under a 9:15 heading at the foot of the day
           (Jose, Oct 6, 2026: "why is it saying 9:15 but live?") */
        if (going) startedNow(card);
        if (going) {
          card.classList.add("locked");
          card.querySelectorAll("button.price").forEach(function (b) { shutPrice(b); });
        }
        /* the live mark goes into the clock that is already there. Writing a
           new one built a second line under the first (Jose, Sep 19, 2026:
           "you added a second one... it should just be on the original one"),
           so this only adds the badge, and only once, and takes it off again
           when the bout is over. */
        var gtl = card.querySelector(".gtime");
        if (gtl) {
          var onAir = st.state === "in" && rd >= 1;
          var bar = gtl.querySelector(".glivebar");
          gtl.classList.toggle("gtime--live", onAir);
          if (onAir) seatEye(card);
          if (onAir && !bar) {
            bar = document.createElement("span");
            bar.className = "glivebar";
            bar.innerHTML = '<img class="glive" src="ico/live-white.svg" alt="Live" ' +
                            'width="34" height="34">';
            gtl.appendChild(bar);
          } else if (!onAir) {
            if (bar) bar.parentNode.removeChild(bar);
            /* the badge is lifted into the top row while a fight is on, so it
               is no longer inside the bar and removing the bar left it behind
               -- a finished fight went on saying LIVE (Jose, Sep 22, 2026:
               "why is live still on a finished fight") */
            card.querySelectorAll(".glive").forEach(function (x) { x.remove(); });
          }
        }
        drawTimeline(card, c, c.status || {}, rd, "");
        if (st.state !== "post") return;
        var winner = "";
        (c.competitors || []).forEach(function (x) {
          if (x.winner) winner = ((x.athlete || {}).displayName || "");
        });
        var how = "";
        (c.details || []).forEach(function (dd) {
          var t = ((dd.type || {}).text || "");
          if (t.indexOf("Unofficial Winner") === 0) {
            how = t.replace("Unofficial Winner", "").trim();
          }
        });
        settleFight(card, winner, how);
        /* how it ended, in the clock's place: UD · R5 5:00, TKO · R2 3:41 */
        /* theScore's method where the names matched; ESPN's coarser word otherwise */
        var known = !!(c.how && c.how.type);
        if (!(c.how && c.how.type) && how) {
          var COARSE = { "Decision": "DEC", "Kotko": "TKO", "KO/TKO": "TKO", "Submission": "SUB", "Draw": "DRAW", "No Contest": "NC" };
          c.how = { type: COARSE[how] || how.toUpperCase(), round: (c.status || {}).period || "", time: (c.status || {}).displayClock || "" };
        }
        card._fmt = c.format || card._fmt;
        if (c.how && c.how.type) {
          var SHORT = { "Unanimous Decision": "UD", "Majority Decision": "MD", "Split Decision": "SD",
                        "Submission": "SUB", "KO/TKO": "TKO", "TKO": "TKO", "KO": "KO", "Knockout": "KO", "Technical Knockout": "TKO", "Technical Decision": "TD",
                        "Disqualification": "DQ", "DQ": "DQ", "Draw": "DRAW", "No Contest": "NC" };
          var lab = SHORT[c.how.type] || c.how.type;
          card.dataset.fres = (/^(UD|SD|MD|DEC|TD)$/.test(lab) ? "Dec" : lab === "SUB" ? "Sub" : /^(TKO|KO)$/.test(lab) ? "KO" : lab) +
            (c.how.round ? " R" + c.how.round : "") + (c.how.time && !/^(UD|SD|MD|DEC)$/.test(lab) ? " " + c.how.time : "");
          drawTimeline(card, c, c.status || {}, (c.how.round || rd),
                       lab + (c.how.round ? " \u00b7 R" + c.how.round : "") +
                       (c.how.time ? " " + c.how.time : ""));
          var gt = card.querySelector(".gtime");
          if (gt) {
            var fw = gt.querySelector(".fwt");
            gt.classList.remove("gtime--live");
            gt.innerHTML = '<span class="fhow">FINAL</span>' + (fw ? fw.outerHTML : "");
            armRewind(card);
          }
        }
        if (!card.dataset.toldPrices) {
          card.dataset.toldPrices = "1";
          if (Date.now() - (window._pricesAt || 0) > 60000) {
            window._pricesAt = Date.now();
            pullPrices();
          }
        }
        card.dataset.settledBout = "1";
        /* ESPN's core feed is asked only where the method is not already
           exact: theScore's own word (UD, SUB, TKO...) needs no second read,
           one call a finished bout (Oct 12, 2026). A bare decision still
           asks, for UD, SD or MD. */
        if (known && lab && !/^DEC/i.test(lab)) card.dataset.exactMethod = "1";
        else exactMethod(card);
        /* A bout that is over is over. Only football was ever marked done, so
           only football sank to the foot of the day, and a finished fight sat
           at the top of the board with its result on it (Jose, Sep 19, 2026:
           "why is this still on the top, it's over?"). Same word, same rule,
           both sports. */
        card.classList.add("done");
        markOver(card.dataset.bout);
        askSink();
        if (typeof sinkDone === "function") sinkDone();
        paidMethods(card, winner, (c.how && c.how.type) || how,
                    (c.how && c.how.round) || (c.status || {}).period,
                    (c.how && c.how.time) || (c.status || {}).displayClock);
        showHits(card);
  }
  function applyBoard(cards, d) {
    var bouts = {};
    (d.events || []).forEach(function (e) {
      (e.competitions || []).forEach(function (c) { bouts[String(c.id)] = c; });
    });
    cards.forEach(function (card) {
      var c = bouts[card.dataset.bout];
      if (c) settleBoutCard(card, c);
    });
  }
  function refreshFights() {
    /* the shelf is not a board, so a hidden bout was never in this list at
       all: three of tonight's fights sat on the UFC tab with a start time and
       no result, hours after they were over (Jose, Sep 19, 2026: "these are
       all done, what is going on?"). Hidden means out of sight, not struck
       off -- the same rule the football sweep already follows. */
    var cards = [].slice.call(document.querySelectorAll(
      ".board:not([hidden]) .gcard[data-bout], .hidewrap:not([hidden]) .gcard[data-bout], #favpage .gcard[data-bout]"));
    /* the readings are handed back, so the fight beat waits on them and not
       on a guessed 1.6 seconds (Oct 12, 2026) */
    if (!cards.length) return Promise.resolve();
    var now = Date.now(), live = [], byEvent = {}, jobs = [];
    cards.forEach(function (card) {
      if (card.dataset.settledBout) return;
      var t = card.dataset.kick ? Date.parse(card.dataset.kick) : 0;
      /* boxing has no live feed: its results are the file boxing.py writes */
      if (/^zb-/.test(card.dataset.event || "")) {
        (byEvent[card.dataset.event] = byEvent[card.dataset.event] || []).push(card);
      } else if (t && t < now - 8 * 3600000 && card.dataset.event) {
        (byEvent[card.dataset.event] = byEvent[card.dataset.event] || []).push(card);
      } else if (!t || t < now + 20 * 60000) {
        live.push(card);
      }
    });
    /* Putting them back in the live list was no use: the live list had
       already been read and sent by the time this answer came back, so a
       card whose results file is not written yet was asked about by nobody
       and sat there with a start time and no result on it -- Chikadze and
       O'Neill, nine hours after they fought (Jose, Sep 20, 2026: "what's
       missing with these"). They are asked about here instead. */
    Object.keys(byEvent).forEach(function (eid) {
      jobs.push(fetch("final/mma-" + eid + ".json").then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
        .then(function (d) {
          applyBoard(byEvent[eid], d);
          /* the file is written as each bout ends now, not once at the end of
             the night, so its being there does not mean the card is over. Only
             the bouts it calls post are settled; the rest are still asked
             about, and the night keeps its place in the order until the last
             one lands (Jose, Sep 22, 2026: "we are only on the second fight,
             why is it settled"). */
          var comps = ((((d || {}).events || [{}])[0] || {}).competitions) || [];
          var over = {};
          comps.forEach(function (c) {
            if ((((c.status || {}).type || {}).state) === "post") over[String(c.id)] = 1;
          });
          var waiting = [];
          byEvent[eid].forEach(function (c) {
            if (over[c.dataset.bout]) c.dataset.settledBout = "1";
            else waiting.push(c);
          });
          if (waiting.length && !/^zb-/.test(eid)) return askNight(waiting);
        })
        .catch(function () { if (!/^zb-/.test(eid)) return askNight(byEvent[eid]); }));
    });
    /* the rest of a night that is already under way rides along: it is the
       same one read, and the book's order is not the cage's -- Onley v
       Bierley opened the card while DraftKings had it at 9:15, so it was
       never asked about (Jose, Oct 6, 2026: "why is it saying 9:15 but live?") */
    var nights = {};
    live.forEach(function (c) {
      var t = c.dataset.kick ? Date.parse(c.dataset.kick) : 0;
      if (c.dataset.event && t && t < now) nights[c.dataset.event] = 1;
    });
    cards.forEach(function (card) {
      if (card.dataset.settledBout || live.indexOf(card) >= 0) return;
      var t = card.dataset.kick ? Date.parse(card.dataset.kick) : 0;
      if (nights[card.dataset.event] && t && t < now + 8 * 3600000) live.push(card);
    });
    jobs.push(askNight(live));
    return Promise.all(jobs);
  }
  /* the scoreboard for the night each bout was on, one read per night */
  function askNight(cards) {
    if (!cards || !cards.length) return Promise.resolve();
    /* The scoreboard answers for today, and only today. A bout that finished
       last night is neither today's nor eight hours old yet -- the window
       between the last bell and the results file being written -- so nothing
       carried it and every bout on that card sat at the top of the day with
       a start time and no result on it, which held the whole row up in the
       order (Jose, Sep 20, 2026: "it's actually annoying"). The scoreboard
       takes a date, so it is asked for the night the bout was on. */
    var byNight = {};
    cards.forEach(function (card) {
      var t = card.dataset.kick ? Date.parse(card.dataset.kick) : 0;
      var k = t ? new Date(t).toLocaleDateString("en-CA", { timeZone: "America/New_York" })
                    .replace(/-/g, "")
                : "";
      (byNight[k] = byNight[k] || []).push(card);
    });
    return Promise.all(Object.keys(byNight).map(function (k) {
      return fetch(espnUrl(MMA + (k ? "?dates=" + k : "")))
        .then(function (r) { return r.json(); })
        .then(function (d) { applyBoard(byNight[k], d); })
        .catch(function () {});
    }));
  }

  /* ---- what the card paid ----
     A leg counts as a winner where the settler has already marked it: a tick
     against the club, the count box lit on the head-to-head, the number on
     the bar gone green, a tick by the receiver's name. */
  function priceOf(btn) {
    if (!btn) return "";
    return btn.dataset.odds || (btn.childNodes[0].textContent || "").trim();
  }
  /* A leg nobody would take is not a leg the card paid. Minus 1000 is the
     same floor the board uses: risk ten to win one is a deposit, not a bet. */
  var PAIDFLOOR = -1000;
  function tooShort(odds) {
    var n = parseInt(String(odds).replace(/\u2212|\u2013|\u2014/g, "-")
              .replace(/[^\-0-9]/g, ""), 10);
    return !isNaN(n) && n <= PAIDFLOOR;
  }
  function toDec(a) {
    var n = parseInt(String(a).replace(/\u2212|\u2013|\u2014/g, "-").replace(/[^\-0-9]/g, ""), 10);
    if (isNaN(n) || n === 0) return null;
    return n > 0 ? 1 + n / 100 : 1 + 100 / -n;
  }
  /* a paid leg reads the way the slip does: the club as its logo, the man as
     his face, the market as its own marks -- ML and H2H stay as words, and
     the yards drop off the head to head (Jose, Sep 17, 2026) */
  function paidLabel(text, gid) {
    var m = /^(.*?)\s+(ML|H2H|H2H|(\d)\+ (PTD|ATD))$/.exec(String(text || "").trim());
    if (!m) return esc(text);
    /* the card this was read off says which man it is, the same as a slip leg */
    var who = m[1], what = m[2], pic = slipPic(who, sportOf(gid), gid), marks = markFor(what);
    return (pic || '<span class="hitwho">' + esc(who) + "</span>") +
           (marks ? '<span class="slmks" aria-label="' + esc(what) + '">' + marks + "</span>"
                  : '<span class="hitwhat">' + esc(what === "H2H" ? "H2H" : what) + "</span>") +
           (pic ? '<span class="hitalt">' + esc(who) + "</span>" : "");
  }
  /* What a finished bout paid, worked out from its OWN prices and its own
     result -- not by scanning the page for prices marked green, which picked
     up other cards' numbers: Van v Pantoja was headed +425, a price that
     belongs to three other fights and to no market in this one
     (Jose, Sep 22, 2026). One button: the price, his picture, and the marks
     for the market that paid it. */
  /* DraftKings' own name for each market, so the chip says what the bet was
     (Jose, Sep 22, 2026: "give me the right market... how DraftKings has it") */
  /* KO stands for KO, TKO and DQ, the way the book means it; the words
     are too long for the chip (Jose, Sep 25, 2026: "for the visual it can
     be KO") */
  var DKNAME = {
    ml: "$1 to Win", ko: "$1 to Win by KO", sub: "$1 to Win by Submission",
    dec: "$1 to Win by Decision", ud: "$1 to Win by Unanimous Decision",
    sdmd: "$1 to Win by Split or Majority Decision",
    kosub: "$1 to Win by Any Knockout, Submission or DQ",
    finish: "$1 to Win by Any Knockout, Submission or DQ",
    kodec: "$1 to Win by KO or Decision",
    subdec: "$1 to Win by Submission or Decision",
    koonly: "$1 to Win by KO Only", subonly: "$1 to Win by Submission Only",
    deconly: "$1 to Win by Decision Only", finishonly: "$1 to Win by Finish Only",
    cards: "$1 to Win by Decision", rd1only: "$1 to Win in Round 1 Only",
    rd12: "$1 to Win in Rounds 1-2", rd34: "$1 to Win in Rounds 3-4",
    rdlastdec: "$1 to Win in the Final Round or on Decision",
    anyko: "Fight to End by KO", anysub: "Fight to End by Submission",
    anydec: "Fight to Go to Decision", anyud: "Fight to Be Won by Unanimous Decision",
    anysdmd: "Fight to Be Won by Split or Majority Decision",
    dist: "Fight to Go the Distance", nodist: "Fight Not to Go the Distance",
    first60: "Fight to End in the 1st 60 Seconds of Round 1",
    last10: "Fight to End in the Last 10 Seconds of Any Round"
  };
  function dkName(key, who) {
    var t = DKNAME[key];
    if (!t) {
      var m = /^(ko|sub|)rd(\d+)$/.exec(key);
      if (m) {
        t = m[1] === "ko" ? "$1 to Win by KO in Round " + m[2]
          : m[1] === "sub" ? "$1 to Win by Submission in Round " + m[2]
          : "$1 to Win in Round " + m[2];
      }
      var a = /^any(ko|sub)rd(\d+)$/.exec(key);
      if (a) t = a[1] === "ko" ? "Fight to End by KO in Round " + a[2]
                               : "Fight to End by Submission in Round " + a[2];
    }
    if (!t) {
      var g = /^rg(\d+)-(\d+)$/.exec(key);
      if (g) t = "$1 to Win in Rounds " + g[1] + "-" + g[2];
      if (key === "draw") t = "Fight to End in a Draw";
    }
    if (!t) return key.toUpperCase();
    return t.replace("$1", who || "");
  }
  /* the words the marks are read from, so a market gets its own icons */
  var MKWORD = {
    ml: "ML", ko: "BY KO", sub: "BY SUB", dec: "BY DEC", ud: "BY UD",
    sdmd: "BY SD / MD", kosub: "BY KO OR SUB", finish: "BY FINISH",
    kodec: "BY KO OR DEC", subdec: "BY SUB OR DEC", koonly: "BY KO ONLY",
    subonly: "BY SUB ONLY", deconly: "BY DEC ONLY", finishonly: "BY FINISH ONLY",
    cards: "BY DEC", rd1only: "RD1", rd12: "RD1 RD2", rd34: "RD3 RD4",
    rdlastdec: "BY DEC", anyko: "ANY KO", anysub: "ANY SUB", anydec: "ANY DEC",
    anyud: "BY UD", anysdmd: "BY SD / MD", dist: "BY DEC", nodist: "BY FINISH",
    first60: "RD1", last10: "BY FINISH"
  };
  function mkWord(key) {
    if (MKWORD[key]) return MKWORD[key];
    var m = /^(ko|sub|)rd(\d)$/.exec(key);
    if (m) return (m[1] === "ko" ? "BY KO RD" : m[1] === "sub" ? "BY SUB RD" : "RD") + m[2];
    var a = /^any(ko|sub)rd(\d)$/.exec(key);
    if (a) return (a[1] === "ko" ? "ANY KO RD" : "ANY SUB RD") + a[2];
    return key.toUpperCase();
  }
  /* The best price this bout actually paid, out of EVERY market in its own
     file -- no hand-picked list (Jose, Sep 22, 2026). */
  function boutPaid(card) {
    if (!card._paid) return null;
    var res = boutWon(card, card._paid[0], card._paid[1], card._paid[2], card._paid[3]);
    if (res.side < 0) return null;
    var pr = FPROPS[card.dataset.bout] || {};
    var flip = card.dataset.flip === "1";
    var best = null;
    Object.keys(pr).forEach(function (key) {
      var v = pr[key];
      if (key === "rounds" || !v || !v.length) return;
      var mine = key in res.MAN, fight = key in res.FIGHT;
      if (!mine && !fight) return;
      if (mine && !res.MAN[key]) return;
      if (fight && !res.FIGHT[key]) return;
      var slot = mine ? v[flip ? 1 - res.side : res.side] : v[0];
      if (!slot || !slot[0]) return;
      var d = toDec(slot[0]);
      if (d === null) return;
      if (!best || d > best.d) best = { d: d, price: slot[0], key: key };
    });
    if (!best) return null;
    best.who = res.side === 0 ? card.dataset.lf : card.dataset.rf;
    best.word = mkWord(best.key);
    best.name = dkName(best.key, best.who);
    return best;
  }
  function showHitsLater(card) { setTimeout(function () { showHits(card); }, 0); }
  function showHits(card) {
    var box = card.querySelector(".hits");
    if (!box) return;
    var legs = [];

    card.querySelectorAll(".ghead .gteam").forEach(function (side) {
      var b = side.querySelector(".gml button.price");
      if (b && side.querySelector(":scope > .mk.ok")) {
        /* the club is a badge now, so its letters live in the alt text; the
           written name only survives on the cards that have no badge */
        var badge = side.querySelector(".glogo");
        /* a bout has no badge, and reading the whole side as text swallowed the
           W out of the result tile sitting inside it -- WILLIAMSW. The
           fighter's own name is in .fname (Jose, Sep 18, 2026) */
        var fname = side.querySelector(".fname");
        /* his record is drawn inside the name, so reading the name element
           whole put it in the leg: "SHAHBAZYAN17-6 ML" in the box that says
           what the card paid (Jose, Sep 19, 2026: "why the fuck is 17-6 still
           there?"). Read a copy with the record taken out. */
        var bareName = function (e) {
          var c = e.cloneNode(true), r = c.querySelector(".frec");
          if (r) r.parentNode.removeChild(r);
          return c.textContent.trim();
        };
        var club = badge ? (badge.getAttribute("alt") || "")
                 : fname ? bareName(fname)
                 : side.textContent.replace(/[^A-Za-z& ]/g, "").trim();
        legs.push([priceOf(b), (club + " ML").trim()]);
      }
    });

    /* the moneyline lives in the middle column now, not the heading, so the
       one above never found it and a club that won never counted: Clemson
       won at -130 and the box showed -219 (Jose, Sep 26, 2026: "and -219
       was the best?"). The winner is read off the final score. */
    var mlb = card.querySelectorAll(".gline .gml button.price");
    var fin = card.classList.contains("done") || card.dataset.clk === "FINAL";
    if (!card.dataset.bout && fin && mlb.length >= 2 && !legs.some(function (l) { return / ML$/.test(l[1]); })) {
      var sl = parseInt(card.dataset.ls, 10), sr = parseInt(card.dataset.rs, 10);
      if (!isNaN(sl) && !isNaN(sr) && sl !== sr) {
        var wi = sl > sr ? 0 : 1, sides0 = card.querySelectorAll(".ghead .gteam");
        var lg0 = sides0[wi] && sides0[wi].querySelector("img.glogo");
        legs.push([priceOf(mlb[wi]), ((lg0 && lg0.getAttribute("alt")) || "") + " ML"]);
      }
    }

    var lq = famName(card.dataset.lqb);
    var rq = famName(card.dataset.rqb);
    var ends = card.querySelectorAll(".h2hend"), slots = card.querySelectorAll(".h2hodds");
    ends.forEach(function (end, i) {
      var b = slots[i] ? slots[i].querySelector("button.price") : null;
      var n = end.querySelector(".trkbox");
      if (b && n && n.classList.contains("hit")) {
        legs.push([priceOf(b), ((i === 0 ? lq : rq) + " H2H").trim()]);
      }
    });

    card.querySelectorAll(".ptdx").forEach(function (sec) {
      var kind = sec.dataset.kind || "PTD";
      var heads = sec.querySelectorAll(".ptdhead > span");
      sec.querySelectorAll(".ptdside").forEach(function (pane, si) {
        /* whoever this half belongs to: the name over it, else the card's own */
        var who = (si === 0 ? lq : rq);
        var cell = heads[si === 0 ? 0 : heads.length - 1];
        if (cell && !cell.classList.contains("gmk")) {
          var t = cell.textContent.replace(/[\u2713\u2715\u2014]/g, "").trim();
          if (t) who = t;
        }
        /* only the longest line he cleared — 2+ already says he got 1 */
        var best = null;
        pane.querySelectorAll(".ptdbtn").forEach(function (chip) {
          var b = chip.querySelector("button.price");
          var line = chip.querySelector(".ptdline");
          if (!b || !line) return;
          var need = parseInt(line.textContent, 10);
          var tick = pane.querySelector(".ntick--n" + need);
          if (tick && tick.classList.contains("hit") && (!best || need > best[0])) {
            best = [need, priceOf(b)];
          }
        });
        if (best) legs.push([best[1], (who + " " + best[0] + "+ " + kind).trim()]);
      });
    });

    /* every price the game paid, worked out from the prices it was offered
       and his final line -- the card only draws 1+ and 2+, so a 3+ that paid
       +558 never counted and the box said the Raiders at +150 was the best
       (Jose, Sep 27, 2026: "you're saying this is the best bet that won?") */
    var gpr = !card.dataset.bout && fin && typeof PROPS === "object" ? PROPS[card.dataset.espn] : null;
    var qs = card._qbst || {};
    if (gpr) {
      [["l", 0, lq], ["r", 1, rq]].forEach(function (sd) {
        var st = qs[sd[0]] || {}, lad = (gpr.ptd || [])[sd[1]] || [], atd = (gpr.atd || [])[sd[1]] || [];
        lad.forEach(function (slot, k) {
          if (slot && slot[0] && st.ptd !== null && st.ptd !== undefined && st.ptd >= k + 1)
            legs.push([slot[0], (sd[2] + " " + (k + 1) + "+ PTD").trim()]);
        });
        atd.forEach(function (slot, k) {
          if (slot && slot[0] && st.td !== null && st.td !== undefined && st.td >= k + 1)
            legs.push([slot[0], (sd[2] + " " + (k + 1) + "+ ATD").trim()]);
        });
      });
      var ly = (qs.l || {}).pyds, ry = (qs.r || {}).pyds, hh = gpr.h2h || [];
      if (ly !== null && ly !== undefined && ry !== null && ry !== undefined && ly !== ry) {
        var hw = ly > ry ? 0 : 1;
        if (hh[hw] && hh[hw][0]) legs.push([hh[hw][0], ((hw ? rq : lq) + " H2H").trim()]);
      }
    }

    /* a bout's sheet: every method price the result paid. It reads the way an
       NFL leg reads -- the man's face, then the market as its own marks, the
       words only where the marks do not say it (RD2, ANY KO)
       (Jose, Sep 18, 2026). The marks are the row's own, so nothing is
       guessed at here. */
    var lf = lastName(card.dataset.lf || ""), rf = lastName(card.dataset.rf || "");
    function fightLeg(who, marks, word) {
      var pic = who ? slipPic(who, "mma", card.dataset.bout) : "";
      var say = fightSay(String(word).replace(/\s*\u00b7\s*OTHER NO ACTION/i, " ONLY")
                                     .replace(/^BY /i, ""));
      return (pic || (who ? '<span class="hitwho">' + esc(who) + "</span>" : "")) +
             (say.marks ? '<span class="slmks">' + say.marks + "</span>" : "") +
             (say.words ? '<span class="hitwhat">' + esc(say.words) + "</span>" : "") +
             (pic ? '<span class="hitalt">' + esc(who) + "</span>" : "");
    }
    card.querySelectorAll(".mkt .price.paid").forEach(function (b) {
      var cell = b.closest(".fs5cell");
      if (cell) {
        var i = cell.querySelector("i"), mk = i ? i.querySelector(".mktmk") : null;
        legs.push([priceOf(b), "", fightLeg(lf && rf ? lf + " vs " + rf : "",
                                            mk ? mk.innerHTML : "",
                                            i ? i.textContent.trim() : "")]);
        return;
      }
      var row = b.closest(".mktrow");
      if (!row) return;
      var lab = row.querySelector(".mktlab"), m = lab ? lab.querySelector(".mktmk") : null;
      legs.push([priceOf(b), "", fightLeg(row.classList.contains("mktrow--one")
                                            ? (lf && rf ? lf + " vs " + rf : "")
                                            : (row.children[0] === b ? lf : rf),
                                          m ? m.innerHTML : "",
                                          lab ? lab.textContent.trim() : "")]);
    });

    /* a bout works its own out, off its own prices and its own result */
    if (card.dataset.bout) {
      var own = boutPaid(card);
      legs = own ? [[own.price, "",
        fightLeg(own.who, "", own.word) +
        '<span class="hitmkt">' + esc(own.name) + "</span>"]] : [];
    }
    legs = legs.filter(function (l) { return !tooShort(l[0]); });
    if (!legs.length) { box.hidden = true; box.innerHTML = ""; return; }
    /* the best of them, not the run: a fight that paid four ways was read as
       a four leg parlay nobody took (Jose, Sep 22, 2026: "just place the
       highest paying one") */
    legs.sort(function (a, b2) {
      var da = toDec(a[0]), db = toDec(b2[0]);
      return (db === null ? -1 : db) - (da === null ? -1 : da);
    });
    legs = legs.slice(0, 1);

    /* the heading is the payout itself: "4 leg parlay +620" (Jose, Sep 17, 2026) */
    var dec = 1, ok = true;
    legs.forEach(function (l) { var d = toDec(l[0]); if (d === null) ok = false; else dec *= d; });
    /* one heading everywhere: how many legs and what they paid. "What this
       card paid" was the fallback and it only ever showed on a single-leg
       card, which is exactly where the number matters most
       (Jose, Sep 18, 2026) */
    /* no heading: the chip is the whole of it, and it is the one that paid
       most (Jose, Sep 22, 2026: "we don't need 1 LEG, don't include that") */
    var html = '<div class="hitrow">';
    legs.forEach(function (l) {
      html += '<div class="hitleg"><span class="odds">' + l[0] +
              '</span><span class="mkt">' +
              (l[2] || paidLabel(l[1], card.dataset.espn || card.dataset.bout)) + '</span></div>';
    });
    html += "</div>";
    box.innerHTML = html;
    box.hidden = false;
  }

  /* Only games worth asking about: anything already under way or finished,
     and anything inside the next eight days. A card in November has nothing
     to tell us and there are ninety-nine of them on a Saturday. */
  /* A game that is over is not what a reader came for. Once every card in a
     slot reads FINAL the slot sinks below the ones still to come, so what is
     being played and what is still ahead stay at the top, in clock order.
     When the whole board is finished there is nothing to sink past and it
     reads in plain clock order again. It goes by the card's own settled
     state -- the class refresh() sets when ESPN says the game is post -- not
     by a guess at how long a game lasts. Nothing is added to the card: FINAL
     stays where it already is (Jose, Sep 18, 2026). */
  function sinkDone(force) {
    if (!BOARD) return;
    /* A game that ends is moved to the foot of the day, and moving it while
       he is watching pulls the next card up under his eyes: he was on Georgia
       and the board handed him Carolina. It is done on a board he has just
       been given, or once he has left it alone, never mid-read
       (Jose, Sep 19, 2026) */
    if (typeof busy === "function" && busy()) {
      clearTimeout(window._sinkWait);
      window._sinkWait = setTimeout(sinkDone, 15000);
      return;
    }
    if (!force && !document.hidden && Date.now() - LASTTOUCH < 12000) {
      clearTimeout(window._sinkWait);
      window._sinkWait = setTimeout(sinkDone, 15000);
      return;
    }
    var slots = [].slice.call(BOARD.querySelectorAll(":scope > .board"));
    /* ---- what "over" means for a row ----
       Two questions, and either one settles it. Was it long enough ago that
       it cannot still be on -- four hours for football, eight for a fight
       card, the same reach the refreshes use. Or does every card drawn in it
       say FINAL.

       It used to be one question, asked of the cards, and the cards are the
       one thing that is not always there to ask: a row is drawn as it is
       scrolled to, a bill folds away undrawn, a bout that never settled sits
       there saying nothing. So a row with no cards could not be judged and a
       row holding one unsettled bout was judged still running -- eight hours
       after the card was over. Either way it stayed at the top of the day
       with the afternoon's results beneath it (Jose, Sep 20, 2026: "it's just
       an order, why are we struggling to keep order"). The clock never waits
       on a fetch, so it is asked first and nothing can hold a finished row up
       any more. */
    var done = function (sl) {
      var k = sl.dataset.kick ? Date.parse(sl.dataset.kick) : 0;
      var far = +sl.dataset.far || 4 * 3600000;
      if (k && Date.now() > k + far) return true;
      var cards = sl.querySelectorAll(".gcard");
      return cards.length > 0 &&
             [].every.call(cards, function (c) { return c.classList.contains("done"); });
    };
    /* A row only ever becomes over; it never goes back. This used to toggle,
       and a row the build had already marked FINAL was un-marked half a
       second later because its cards are drawn as they are scrolled to and
       were not in it yet -- so a finished 11:00 PM row jumped up beside the
       live 11:00 PM row and then went back down (Jose, Sep 20, 2026: "please
       tell me why MONT vs ORST is there"). Nothing that has finished can
       start again, so the mark is put on and left on. */
    slots.forEach(function (sl) {
      if (!done(sl)) return;
      sl.classList.add("done");
      /* and takes the name a finished row has, so the next drawing finds it */
      var cs = sl.querySelectorAll(".gcard"), key = sl.dataset.key || "", fin = key.replace(/\|0$/, "|1");
      if (key !== fin && sl.dataset.lg !== "mma" && cs.length && [].every.call(cs, function (c) { return c.classList.contains("done"); }) &&
          !(SLOTS[fin] && SLOTS[fin].isConnected && SLOTS[fin].parentNode !== POOL)) {
        delete SLOTS[key]; SLOTS[fin] = sl; sl.dataset.key = fin;
      }
    });
    /* a finished card leaves its row and goes to the foot of the day, with
       the games it kicked off alongside. A row is only a kickoff time, so
       Kansas State and Georgia sat at the top of the board, finished, because
       Clemson in the same row was not (Jose, Sep 19, 2026: "it should be at
       the bottom of the page") */
    /* A card that is over goes to the back of the line on its own, whatever
       else shares its kickoff: that is the rule for the whole board, not for
       whole rows (Jose, Sep 19, 2026: "it's like an order -- when it says
       final it goes to the back of the line").

       It was doing this before and the heading was the problem: the row at
       the foot copied the row at the top word for word, so 3:30 PM appeared
       twice and read as the board saying the same thing over. The seated row
       says FINAL now, the way the finished fight rows already do, so the two
       can never be mistaken for each other. */
    var tail = BOARD.querySelector(":scope > .hidewrap");
    slots.forEach(function (sl) {
      if (sl.dataset.overflow === "1") return;
      var row = sl.querySelector(":scope > .caro");
      if (!row) return;
      var cards = [].slice.call(row.children);
      var over = cards.filter(function (c) { return c.classList.contains("done"); });
      if (!over.length || over.length === cards.length) return;
      /* A bill is one night, not a kickoff time. Seating its finished bouts in
         a second row gave the board two DWCS S10 Wk 7 -- the same card listed
         twice, one of them saying FINAL with three fights still to come. A
         finished bout goes to the back of its own row instead, so five bouts
         read 1 2 3 4 5 and then 2 3 4 5 1 (Jose, Sep 22, 2026: "it needs to be
         within its own drop-down"). The row itself only says FINAL when every
         bout on it is done, which the rule above already does. */
      if (sl.dataset.lg === "mma") {
        if (cards.slice(-over.length).some(function (c) { return over.indexOf(c) < 0; })) over.forEach(function (c) { row.appendChild(c); });
        return;
      }
      var key = "done-" + (sl.dataset.ord || "0");
      var seat = BOARD.querySelector(':scope > .board[data-overflow="1"][data-of="' + key + '"]');
      if (!seat) {
        seat = document.createElement("div");
        seat.className = "board board--nfl done";
        seat.dataset.overflow = "1";
        seat.dataset.of = key;
        seat.dataset.ord = String(1000 + (+sl.dataset.ord || 0));
        seat.dataset.kick = sl.dataset.kick || "";
        seat.dataset.lg = sl.dataset.lg || "";
        seat.dataset.far = sl.dataset.far || "";
        var kf = (sl.dataset.key || "").replace(/\|0$/, "|1");
        if (kf && kf !== sl.dataset.key && !(SLOTS[kf] && SLOTS[kf].parentNode === BOARD)) {
          if (SLOTS[kf]) { delete SLOTS[kf].dataset.key; }
          SLOTS[kf] = seat; seat.dataset.key = kf;
        }
        var head = sl.querySelector(":scope > .slot-h");
        if (head) {
          var copy = head.cloneNode(true);
          /* the one thing that must differ from the row it came from */
          var sw = copy.querySelector(".swipe");
          if (sw) sw.parentNode.removeChild(sw);
          if (!copy.querySelector(".slotfin")) {
            var fin = document.createElement("span");
            fin.className = "slotfin";
            fin.textContent = "FINAL";
            copy.appendChild(fin);
          }
          seat.appendChild(copy);
          seat._line = copy.innerHTML;
        }
        var into = document.createElement("div");
        into.className = "caro";
        seat.appendChild(into);
        if (tail) BOARD.insertBefore(seat, tail); else BOARD.appendChild(seat);
      }
      var into2 = seat.querySelector(":scope > .caro");
      over.forEach(function (c) { into2.appendChild(c); });
    });
    /* The rows that were just seated are rows too. They were made after this
       list was taken, so they took no part in the ordering -- and since every
       other row is then moved in front of the shelf, the seated one ended up
       above all of them: a FINAL 11:00 PM at the very top with the live
       11:00 PM under it, which is what he was watching happen as he switched
       cards on and off (Jose, Sep 20, 2026). The list is taken again. */
    slots = [].slice.call(BOARD.querySelectorAll(":scope > .board"));
    /* one heading per kickoff: games of one slot that finished at different
       times were seated in separate rows, and the board read NFL SUN 9/27
       1:00 PM FINAL twice (Jose, Sep 27, 2026: "why do I have two"). Finished
       rows with the same heading are one row. */
    var byHead = {};
    slots.forEach(function (sl) {
      if (!sl.classList.contains("done") || sl.dataset.lg === "mma") return;
      var h = sl.querySelector(":scope > .slot-h"), row = sl.querySelector(":scope > .caro");
      if (!h || !row) return;
      var k = sl.dataset.lg + "|" + h.textContent.replace(/\s+/g, " ").trim();
      if (!byHead[k]) { byHead[k] = row; return; }
      [].slice.call(row.children).forEach(function (c) { byHead[k].appendChild(c); });
      sl.parentNode.removeChild(sl);
    });
    slots = [].slice.call(BOARD.querySelectorAll(":scope > .board"));
    var over = slots.filter(function (sl) { return sl.classList.contains("done"); });
    if (!over.length || over.length === slots.length) {
      // nothing settled, or everything is: the clock order stands
      over = [];
    }
    /* Both groups run by the clock. Sorting the back of the line by the order
       the rows were built in was right only while nothing moved between the
       groups -- and the whole point is that rows move. A row that finished
       while he watched was built near the front, so when it went to the back
       it went to the front of the back: 10:30 PM sat above 11:30 AM
       (Jose, Sep 20, 2026: "what, doesn't this make sense"). */
    var tick = function (sl) {
      var t = sl.dataset.kick ? Date.parse(sl.dataset.kick) : NaN;
      return isNaN(t) ? (+sl.dataset.ord || 0) : t;
    };
    var order = slots.slice().sort(function (a, b) {
      var ga = over.indexOf(a) >= 0 ? 1 : 0, gb = over.indexOf(b) >= 0 ? 1 : 0;
      if (ga !== gb) return ga - gb;
      var d = tick(a) - tick(b);
      if (d) return d;
      return (+a.dataset.ord || 0) - (+b.dataset.ord || 0);
    });
    var same = order.every(function (sl, i) { return sl === slots[i]; });
    if (same) return;
    /* only the rows that moved are moved; the posters stay over them and the
       hidden-cards drawer at the foot */
    var rest = [].slice.call(BOARD.children).filter(function (c) { return slots.indexOf(c) < 0; });
    place(BOARD, rest.filter(function (c) { return !c.classList.contains("hidewrap"); }).concat(order, rest.filter(function (c) { return c.classList.contains("hidewrap"); })));
  }

  /* The board was put in order once, when it was built, and again two and a
     half seconds later. Anything that finished after that stayed where it
     was: the cards said FINAL and the row above them did not move. A card
     that settles asks for the order now, and sinkDone stands down by itself
     while he is reading, so nothing moves under his eyes. */
  function askSink() {
    clearTimeout(window._sinkAsk);
    window._sinkAsk = setTimeout(function () { sinkDone(); }, 1200);
  }
  window.askSink = askSink;
  /* ---- when to look again ----
     Only while something on the board is on or about to be. Thirty seconds
     while any game or bout is live (five for a bout, below). Otherwise the
     next look waits for the next kickoff on the board -- twenty minutes
     before it -- and never comes sooner than a minute. Once the last thing
     on the board is over there is nothing left to ask about, and nothing is
     asked: 0 means stop. A college Saturday looks after college, a Sunday
     after the NFL, because the board is what is on the tab (Jose, Sep 20,
     2026: "no more polling for non-live events after they are done -- thin
     for CFB on CFB days and NFL on NFL days"). */
  /* ---- the game page (Jose, Sep 30, 2026) ----
     Off the ticket on a card: the two clubs with their moneylines, the two
     passers head to head, then the passing and the rushing ladders, a
     slider over the rungs the book holds. The moneyline and the head to
     head are one side or the other, and the side he taps gets its own
     case, said from the board's finals (site/suggest.json, build/suggest.py);
     the ladders can take both men, each with his own case for the rung. A
     price on the page is the same button the card has, so a tap puts the
     leg on the slip; what he picked is kept per game, so leaving and coming
     back finds it as he left it. */
  var SUGGEST = null, SUGGEST_ASK = null;
  /* one read in flight, whoever asks: every card painted before the file
     landed started its own, fifty-five reads of suggest.json on open
     (Oct 12, 2026) */
  function suggestLoad(cb) {
    if (SUGGEST) { cb(SUGGEST); return; }
    if (!SUGGEST_ASK) SUGGEST_ASK = fetch("suggest.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { SUGGEST = j || {}; return SUGGEST; })
      .catch(function () { SUGGEST = {}; return SUGGEST; });
    SUGGEST_ASK.then(cb);
  }
  /* the moneyline rank inside the NFL ticket's window, white on every game;
     two digits set smaller (Jose, Oct 7, 2026: "A, same ticket, smaller two
     digits ... they should be white") */
  function rankTicket(n) {
    var two = String(n).length > 1;
    return '<svg viewBox="0 0 24 40" width="15" height="25" aria-hidden="true" fill="none" stroke="#fff" stroke-width="1.8" stroke-linejoin="round">' +
      '<path d="M2 2H4A2 2 0 0 0 8 2H10A2 2 0 0 0 14 2H16A2 2 0 0 0 20 2H22V38H20A2 2 0 0 0 16 38H14A2 2 0 0 0 10 38H8A2 2 0 0 0 4 38H2Z"/>' +
      '<path d="M4.5 10H19.5" stroke-dasharray="2.2 1.6"/><rect x="' + (two ? 5 : 6) + '" y="14" width="' + (two ? 14 : 12) + '" height="18" rx="1"/>' +
      '<text x="12" y="' + (two ? 27.5 : 28) + '" text-anchor="middle" fill="#fff" stroke="none" font-family="Barlow Condensed, Barlow, sans-serif" font-weight="800" font-size="' + (two ? 11 : 14) + '"' + (two ? ' letter-spacing="-.4"' : "") + '>' + n + "</text></svg>";
  }
  window.rankTicket = rankTicket;
  /* ---- the ticket's calls (Jose, Dec 16, 2026) ----
     site/ticket.json, written by build/ticket.py from the board's own models:
     every price on the ticket with TAKE, LEAN, PASS or no read, the rank of
     the moneyline read within its sport, and once it is over which prices
     paid. The log (data/reads_log.csv) is written from the same file, so the
     call he sees is the call that is graded. */
  var TICKET_ASK = null;
  window.TICKET = null;
  function ticketLoad(cb) {
    if (window.TICKET) { cb(window.TICKET); return; }
    if (!TICKET_ASK) TICKET_ASK = fetch("ticket.json", { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (j) { window.TICKET = j || {}; return window.TICKET; })
      .catch(function () { window.TICKET = {}; return window.TICKET; });
    TICKET_ASK.then(cb);
  }
  function tkId(c) { return (c && (c.dataset.espn || c.dataset.nba || c.dataset.bout)) || ""; }
  /* the rank in every sport's ticket window, ranked within its own sport
     (Jose, Dec 16, 2026, 4:39 PM: "the way the NFL's does") */
  function rankTickets() {
    ticketLoad(function (TK) {
      document.querySelectorAll(".gcard[data-bout]").forEach(function (c) { seatPick(c); });
      document.querySelectorAll(".gcard .gtix").forEach(function (t) {
        var c = t.closest(".gcard");
        if (!c) return;
        var e = TK[tkId(c)];
        /* a game that started before the board wrote its ticket had no call
           made on it: there is nothing to open */
        if (!e && !c.dataset.bout && c.dataset.kick && Date.now() >= Date.parse(c.dataset.kick)) { t.remove(); return; }
        if (e && e.rank && t.dataset.rank !== String(e.rank)) { t.innerHTML = rankTicket(e.rank); t.dataset.rank = e.rank; }
      });
    });
  }
  window.rankTickets = rankTickets;   /* run when a card is painted; no timer */
  var TKW = { take: "TAKE", lean: "LEAN", pass: "PASS", none: "NO READ" };
  /* HEAVY is a price label, never a call: any price at -300 or worse keeps
     its TAKE, LEAN or PASS and the chip leads with HEAVY ("HEAVY \u00b7 TAKE"),
     in the call's own colour, every sport and every market (Dec 19, 2026;
     before it a TAKE at -1000 replaced its call with HEAVY, the NFL's rule
     since Oct 7 and the NBA's props since Dec 16). A cell with no call (NO
     READ) is left alone. */
  var heavy = function (x) { var n = parseInt(String((x && x.o) || "").replace("\u2212", "-"), 10); return !!x && (x.c === "take" || x.c === "lean" || x.c === "pass") && !isNaN(n) && n <= -300; };
  /* the rest of the price's words, beside a TAKE or a LEAN only (Dec 22,
     2026): FAVORITE -299 to -201, SHORT FAVORITE -200 to -101, SHORT PLUS
     even money to +200, MID PLUS +201 to +500, LONG SHOT +501 and up: the loop's own groups under
     the names his analysis page gives them (a LEAN at +150 wore no label). Context, never the call:
     the word is made first and the price only names where it sits. */
  var priceWord = function (x) {
    var n = parseInt(String((x && x.o) || "").replace("\u2212", "-"), 10);
    /* one rule for every row: a PASS wears its group too (Dec 22, 2026: only HEAVY did) */
    if (!x || isNaN(n) || (x.c !== "take" && x.c !== "lean" && x.c !== "pass" && x.c !== "price")) return "";
    return n <= -300 ? "HEAVY" : n <= -201 ? "FAVORITE" : n < 100 ? "SHORT FAVORITE" : n <= 200 ? "SHORT PLUS" : n <= 500 ? "MID PLUS" : "LONG SHOT";
  };
  /* each price group's own color, one map for every place a group is drawn: the analysis page's group
     tags (Favorites, Short plus, Mid plus, Long shots) and HEAVY's orange of Dec 16-19 (styles: .gpg--) */
  var PWC = { "HEAVY": "heavy", "FAVORITE": "fav", "SHORT FAVORITE": "fav", "SHORT PLUS": "splus", "MID PLUS": "mplus", "LONG SHOT": "long" };
  /* the call under a price, one drawing for every sport and every cell */
  var callChip = function (x, tap) {
    var hv = heavy(x), pw = hv ? "HEAVY" : priceWord(x);
    /* "price": a market the board has no model for. The group alone, no call */
    if (x.c === "price") return pw ? '<i class="gptw gptw--price gptw--g gptw--pw"><b class="gpg gpg--' + PWC[pw] + '">' + pw + "</b></i>" : "";
    /* the group in its own color at the left of the chip, the word in the call's color at the right */
    return '<i class="gptw gptw--' + x.c + (pw ? " gptw--g gptw--pw" + (pw.length > 9 ? " gptw--pw2" : "") : "") + '"' + (tap || "") + ">" +
      (pw ? '<b class="gpg gpg--' + PWC[pw] + '">' + pw + "</b><b class=\"gpw\">" + TKW[x.c] + "</b>" : TKW[x.c]) + "</i>";
  };
  /* ---- the ticket page: one design, every sport ----
     The two sides with their moneylines on top, each price with its call
     under it; a tap on a side opens the read behind the moneyline. Under
     that, the sport's own markets, every price with its call: football the
     passers head to head and the touchdowns (1+ and 2+ passing, 1+
     rushing), the NBA every market tab and every man the book prices, a
     fight how it ends. A price that paid goes green once it is over. A price
     on the page is the same button the card has, so a tap puts the leg on
     the slip; what he picked is kept per game (Jose, Sep 30 and Dec 16, 2026). */
  function gamePage(card) {
    var sp = card.dataset.bout ? "ufc" : card.dataset.nba ? "nba" : card.dataset.lg === "college-football" ? "cfb" : "nfl";
    var id = tkId(card), lg = card.dataset.lg || "nfl", foot = sp === "nfl" || sp === "cfb";
    var g = null;
    if (foot) {
      var rows = lg === "college-football" ? (typeof CFB !== "undefined" ? CFB : []) : SCHED;
      for (var i = 0; i < rows.length; i++) if (String(rows[i][1]) === String(id)) { g = rows[i]; break; }
    } else if (sp === "ufc") g = pkRow(id);
    if ((foot || sp === "ufc") && !g) return;
    var T = foot ? FOOTBALL[lg] : null, pr = foot ? (PROPS[id] || {}) : {};
    var KEY = "arena.gp." + id, st = { ml: null, h2h: null };
    try { st = Object.assign(st, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) {}
    var keep = function () { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} };
    var flip = sp === "ufc" && card.dataset.flip === "1";
    /* the ticket's own key for a side: away/home, or the fight's 0/1 in the
       card's original order (the card may show the two the other way round) */
    var kw = function (w) { return sp !== "ufc" ? w : String((w === "away") !== flip ? 0 : 1); };
    var side = {}, title = "";
    var withLeg = function (h, leg, sel) {
      return h.indexOf("<button ") < 0 ? h : h.replace("<button ", '<button data-leg="' + esc(leg) + '"' + (sel ? ' data-sel="1"' : "") + " ");
    };
    var price = function (slot, leg, sel) {
      if (!slot || !slot[0]) return '<span class="ghost" aria-hidden="true"></span>';
      return withLeg(priceSlot(slot[0], slot[1]), leg, sel);
    };
    if (foot) {
      var logos = card.querySelectorAll(".gteam img.glogo");
      side = { away: { club: g[3], qb: g[5], qid: g[6], ml: [g[T.ml[0]], g[T.ml[1]]], logo: logos[0] ? '<img src="' + logos[0].getAttribute("src") + '" alt="">' : "" },
               home: { club: g[4], qb: g[7], qid: g[8], ml: [g[T.ml[2]], g[T.ml[3]]], logo: logos[1] ? '<img src="' + logos[1].getAttribute("src") + '" alt="">' : "" } };
      ["away", "home"].forEach(function (w) { side[w].mlh = function () { return price(side[w].ml, side[w].club + " ML", st.ml === w); }; side[w].tag = w === "away" ? "AWAY" : "HOME"; });
      title = esc(g[3]) + " @ " + esc(g[4]);
    } else if (sp === "nba") {
      var cl = window.nbClubs(card), tl = (NBA.store && NBA.store.teams) || {};
      ["away", "home"].forEach(function (w, i) {
        var c = cl[i] || {}, src = tl[c.ab] || "";
        side[w] = { club: c.ab || "", logo: src ? '<img src="' + src + '" alt="">' : "", tag: w === "away" ? "AWAY" : "HOME",
                    mlh: function () { return window.nbMlBtn(card, i, c.ab || ""); } };
      });
      title = esc(side.away.club) + " @ " + esc(side.home.club);
    } else {
      var who = flip ? [[g[5], g[6], 1], [g[3], g[4], 0]] : [[g[3], g[4], 0], [g[5], g[6], 1]];
      ["away", "home"].forEach(function (w, i) {
        var m = who[i];
        side[w] = { club: lastName(m[0]), logo: mug(m[1]), tag: "", full: m[0],
                    mlh: function () { return withLeg(pkPrice(id, "ml", m[2]), m[0] + " ML", st.ml === w); } };
      });
      title = esc(side.away.club) + " v " + esc(side.home.club);
    }
    var faceDir = lg === "college-football" ? "face/college-football/" : "face/nfl/";
    var dlg = document.querySelector('dialog.gamepage[data-tk="' + id + '"]');
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.className = "sheet gsheet gamepage";
      dlg.dataset.tk = id;
      dlg.innerHTML = '<div class="sheet__head"><button class="sheet__x" type="button" data-shut aria-label="Back">' +
        '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M14.5 5.5L8 12l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>' +
        '<h2 class="sheet__title"></h2><span aria-hidden="true"></span></div><div class="sheet__scroll"><div class="gp"></div></div>';
      document.body.appendChild(dlg);
    }
    dlg.querySelector(".sheet__title").innerHTML = title;
    /* the NBA's tabs and men are drawn by the NBA sheet's own rules */
    /* and football's, where the book's men are held for the game */
    var nfg = function () { return foot && window.nfGame ? window.nfGame(id) : null; };
    dlg.classList.toggle("nbamore", sp === "nba" || !!nfg()); dlg.classList.toggle("nbagame", sp === "nba" || !!nfg());
    dlg._card = card;
    var root = dlg.querySelector(".gp");
    var has = function (slot) { return !!(slot && slot[0]); };
    var num = function (o) { return parseInt(String(o || "").replace(/−/g, "-"), 10); };
    var CK = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
    var list = function (hd, items, ok) {
      return (items || []).length ? '<div class="gpwhy"><div class="gpwhyhd">' + esc(hd) + "</div>" + items.map(function (t) {
        return '<div class="gpck' + (ok === false ? "" : " ok") + '">' + CK + "<span>" + esc(t) + "</span></div>";
      }).join("") + "</div>" : "";
    };
    var NONE = '<div class="gpbox gpbox--none">Odds not available yet.</div>';
    var draw = function (S) {
      var TK = window.TICKET || {}, E = TK[id] || null, tk = {};
      ((E || {}).rows || []).forEach(function (r) { tk[r[0] + ":" + r[1]] = { c: r[5], p: r[6], r: r[7], o: r[3] }; });
      var cellOf = function (m, w) { return tk[m + ":" + kw(w)] || { c: "none" }; };
      /* a price and the call under it; green once it paid */
      var chip = function (x, h, tap) {
        if (h.indexOf("ghost") >= 0) return '<i class="gptw"></i>';
        /* on an NFL ticket every price wears its label: the call where the
           board has one, else where the price sits (Dec 27, 2026) */
        if (sp === "nfl" && (!x || !TKW[x.c] || x.c === "none")) x = { c: "price", o: (/data-odds="([^"]*)"/.exec(h) || [])[1] };
        return callChip(x, tap);
      };
      var paid = function (h, x) { return x && x.r === "W" ? h.replace(/class="price/, 'class="price won') : h; };
      var sg = (S || {})[id] || {};
      var h = "";
      /* the two sides */
      if (sp === "nba") h += window.nbStats(card);
      h += '<div class="gpsides">';
      ["away", "home"].forEach(function (w) {
        var d = side[w], x = cellOf("ML", w), ph = d.mlh();
        h += '<div class="gpside' + (st.ml === w ? " on" : "") + (x.c === "take" || x.c === "lean" ? " lean" : "") + '" data-side="' + w + '"><div class="gpclub">' +
          d.logo + esc(d.club) + (d.tag ? "<small>" + d.tag + "</small>" : "") + "</div>" +
          '<div class="gpml">' + paid(ph, x) + chip(x, ph) + "</div></div>";
      });
      h += '<div class="gpvs"><svg><use href="#vs"/></svg></div></div>';
      /* the read behind the moneyline: both sides at once, our model and the
         book's no-vig number for each, the call on the model's side (Jose,
         Oct 7, 2026: "why arent you doing it for both teams") */
      if (st.ml) {
        var ps = cellOf("ML", "away").c === "take" || cellOf("ML", "away").c === "lean" ? "away" :
                 cellOf("ML", "home").c === "take" || cellOf("ML", "home").c === "lean" ? "home" : null;
        /* a model's side that is a PASS is still its side: the read is shown with its own word (Dec 22, 2026) */
        if (!ps && cellOf("ML", "away").p != null && cellOf("ML", "home").p != null && cellOf("ML", "away").p !== cellOf("ML", "home").p)
          ps = cellOf("ML", "away").p > cellOf("ML", "home").p ? "away" : "home";
        var book = function (w) {
          var pa = (function (b) { return b ? b : null; })(null);
          var o = function (s) { var r = ((E || {}).rows || []).filter(function (q) { return q[0] === "ML" && String(q[1]) === String(kw(s)); })[0]; return r && r[3]; };
          var imp = function (v) { var n = num(v); return isNaN(n) ? null : n < 0 ? -n / (-n + 100) : 100 / (n + 100); };
          var a = imp(o("away")), b = imp(o("home"));
          if (a == null || b == null) return "–";
          return Math.round(100 * (w === "away" ? a : b) / (a + b));
        };
        if (!ps) h += ((E && E.rows && E.rows[0] && E.rows[0][3]) || has(side.away.ml) || has(side.home.ml)) ? '<div class="gpbox gpbox--none">No read on this one yet.</div>' : NONE;
        else {
          var x0 = cellOf("ML", ps), mOf = function (w) { var v = cellOf("ML", w).p; return v == null ? "–" : Math.round(v); };
          var whyHd = "Why our model likes " + side[ps].club, why = [], extra = "";
          if (foot) {
            var mlr = sg.mlread || {};
            why = mlr.why || [];
          } else if (sp === "nba") {
            why = (E && E.why) || [];
          } else {
            var P = BOXPICKS[id] || {};
            /* the write-up argues for its own man: shown only when the model
               held against the close (build/ufc_model.py) picks the same one */
            var fd = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z]/ig, "").toLowerCase(); };
            var same = !P.pick || fd(P.pick) === fd(side[ps].full);
            whyHd = "Why"; why = same ? (P.why || []) : [];
            extra = (same ? list("Against", P.against, false) : "") + list("Fight week", P.week) +
              (P.style ? '<div class="gpwhy"><div class="gpwhyhd">Styles</div><div class="gpnote">' + esc(P.style) + "</div></div>" : "");
            if (P.sides) extra += '<button type="button" class="gpmore">Every market</button>';
          }
          var cell = function (w, v) { return '<td class="' + (w === ps ? "pk" : "") + '">' + v + "</td>"; };
          h += '<div class="gpbox gpml3"><div class="gpchd"><b class="gpc gpc--' + x0.c + '">' + TKW[x0.c] + "</b><span>" + esc(side[ps].full || side[ps].club) + "</span></div>" +
            '<table class="gpvs3"><tr><th></th><th>' + esc(side.away.club) + "</th><th>" + esc(side.home.club) + "</th></tr>" +
            "<tr><td>Our model</td>" + cell("away", mOf("away")) + cell("home", mOf("home")) + "</tr>" +
            "<tr><td>Book</td>" + cell("away", book("away")) + cell("home", book("home")) + "</tr></table>" +
            list(whyHd, why) + extra + "</div>";
        }
      }
      var NG = nfg(), tabs = NG ? footTabs(sg, cellOf, chip, paid, E, NG) : "";
      dlg.classList.toggle("nbamore", sp === "nba" || !!tabs); dlg.classList.toggle("nbagame", sp === "nba" || !!tabs);
      if (foot) h += tabs || footBody(sg, cellOf, chip, paid, E);
      else if (sp === "nba") {
        var panes = window.nbPanes(card) || [];
        /* the two men on the card and no list of the rest under them: a swipe
           on the card brings any other man here (Jose, Dec 31, 2026) */
        h += window.nbStats(card, true);
        if (panes.length) h += '<div class="gpsep"></div><div class="tkx">' + tabSheet(panes) + "</div>";
      } else {
        /* how it ends, each man in his own column as the card shows him */
        h += '<div class="gpsep"></div>' +
          '<div class="mkt">' + [["KO", "ko", "mko", "BY KO/TKO"], ["SUB", "sub", "msub", "BY SUB"], ["DEC", "dec", "mdec", "BY DEC"]].map(function (r) {
          var one = function (w) {
            var x = cellOf(r[0], w), i = +kw(w), ph = withLeg(pkPrice(id, r[1], i), side[w].full + " " + r[3], false);
            return '<div class="gptc">' + paid(ph, x) + chip(x, ph) + "</div>";
          };
          return '<div class="mktrow">' + one("away") + '<span class="mktlab"><span class="mktmk"><svg aria-hidden="true"><use href="#' + r[2] + '"/></svg></span>' + r[3] + "</span>" + one("home") + "</div>";
        }).join("") + "</div>";
      }
      h += '<div class="gpfoot"></div>';
      root.innerHTML = h;
      /* his placed prices wear their box and tag here from the first look (Dec 26, 2026) */
      if (typeof markSaved === "function") markSaved(root);
      /* the NBA's tabs and rows: each price wears the prop read's call,
         found by the price's own id (build/nba_props.py through ticket.py;
         TAKE and LEAN by the model's own blind hit bands). A price the
         ticket does not hold says NO READ */
      var byOid = {};
      ((E || {}).rows || []).forEach(function (r) { if (r[4]) byOid[r[4]] = { c: r[5], p: r[6], r: r[7], o: r[3] }; });
      root.querySelectorAll(".tkx button.price").forEach(function (b) {
        var x = byOid[b.dataset.oid] || { c: "none" };
        var w = document.createElement("div");
        w.className = "gptc";
        b.parentNode.insertBefore(w, b);
        w.appendChild(b);
        w.insertAdjacentHTML("beforeend", callChip(x));
      });
      /* the reason under a TAKE or a LEAN (build/nba_loop.py through
         ticket.py's "rsn"): a sentence or two for the man and the rungs it
         stands under, at the head of the tab it belongs to; the men change with the card,
         so it changes with them. A PASS says nothing. */
      /* off the page since Dec 22, 2026 ("it's not saying much now"): the reasons are still made and
         kept in ticket.json, and come back here only on his word */
      var RSN_ON = false;
      var RS = (RSN_ON && E && E.rsn) || {};
      root.querySelectorAll(".tkx .tpane").forEach(function (pane) {
        var seen = {}, order = [];
        pane.querySelectorAll("button.price[data-oid]").forEach(function (b) {
          var t = RS[b.dataset.oid], x = byOid[b.dataset.oid];
          if (!t || !x || (x.c !== "take" && x.c !== "lean")) return;
          var leg = String(b.dataset.leg || ""), m = /^(.*?)\s+(\d+\+)\s+(.*)$/.exec(leg);
          /* one rung, one reason: two rungs never share a title (Dec 22, 2026: "ROBINSON 15+ 16+ PTS+AST") */
          var k = b.dataset.oid;
          if (seen[k]) return;
          seen[k] = { c: x.c, pw: priceWord(x), who: m ? m[1] : leg.replace(/\s+(POINTS|REBOUNDS|ASSISTS|THREE POINTERS|THREES) H2H$/, ""), leg: leg, o: x.o, t: t, oid: k }; order.push(k);
          /* its word is the way to its reason */
          var chipEl = b.parentNode.querySelector(".gptw");
          if (chipEl) chipEl.dataset.rs = k;
        });
        /* one a man: the rung he tapped, else his TAKE, else his first LEAN; at the head of the
           tab, so it is read before the ladder is scrolled */
        var mine = {}, pick = [];
        order.forEach(function (k) {
          var r = seen[k], cur = mine[r.who];
          if (!cur || st.rs === k || (cur.oid !== st.rs && cur.c !== "take" && r.c === "take")) mine[r.who] = r;
        });
        order.forEach(function (k) { if (mine[seen[k].who] === seen[k]) pick.push(k); });
        pick.reverse().forEach(function (k) {
          var r = seen[k];
          pane.insertAdjacentHTML("afterbegin", '<div class="gpbox gprsn"><div class="gpchd"><b class="gpc gpc--' + r.c + '">' + TKW[r.c] + "</b>" +
            (r.pw ? '<b class="gpc gpg gpg--' + PWC[r.pw] + '">' + r.pw + "</b>" : "") + "<span>" + esc(r.leg.replace(/\s+/g, " ").trim().toUpperCase()) + "</span>" +
            (r.o ? '<em class="gprpx">' + esc(shortOdds(r.o)) + "</em>" : "") + "</div>" +
            '<div class="gpnote">' + esc(r.t) + "</div></div>");
        });
      });
      if (st.tab) {
        var tb = root.querySelector('.mtab[data-tab="' + st.tab + '"]');
        if (tb) {
          root.querySelectorAll(".mtab").forEach(function (x) { x.classList.toggle("on", x === tb); });
          root.querySelectorAll(".tpane").forEach(function (p) { p.classList.toggle("off", p.dataset.tab !== st.tab); });
        }
      }
      root.querySelectorAll("button.price").forEach(function (b) {
        if (window.slipHas && window.slipHas(b.dataset.oid)) b.classList.add("on");
      });
    };
    /* the read behind the passers' head to head, for whichever of the two is selected */
    var h2hRead = function (sg, cellOf, hHas, lean) {
      var h = "";
      /* the read's man, selected: the four checks as a list, a tick for each
         he passes (Jose, Oct 7, 2026); the two passers' last five under it */
      var CHK = ["Offense more efficient + receivers set 45+ yds higher", "Passing more efficient + receivers set 34+ yds higher",
                 "Line gives up less pressure + receivers set 34+ yds higher", "His efficiency vs this defense + his yardage line 2+ higher"];
      var rdx = sg.h2hread;
      var l5 = function () {
        var L = sg.last5 || {}, a = L.away || [], b = L.home || [];
        if (!a.length && !b.length) return "";
        var M = 1;
        a.concat(b).forEach(function (r) { if (r[2] > M) M = r[2]; });
        M = Math.max(M * 1.08, 300);
        var avg = function (g) {
          if (!g.length) return "";
          var n = g.length, s = function (i) { return Math.round(g.reduce(function (t, r) { return t + r[i]; }, 0) / n); };
          return "Avg <b>" + s(2) + "</b> · <b>" + s(3) + "/" + s(4) + "</b>";
        };
        var lab = function (r, rt) { return r ? '<div class="l5o' + (rt ? " rt" : "") + '">' + esc(r[0]) + "<small>" + esc(r[1]) + "</small></div>" : '<div class="l5o"></div>'; };
        var bar = function (r, w) {
          return '<div class="l5s ' + w + ((w === "l" ? "away" : "home") === st.h2h ? " on" : "") + '">' + (r ? '<div class="l5b" style="width:' + (r[2] / M * 100).toFixed(1) + '%"><span>' + r[2] + "<i>" + r[3] + "/" + r[4] + "</i></span></div>" : "") + "</div>";
        };
        var h5 = '<div class="l5"><div class="l5hd"><span>' + esc(famName(side.away.qb)).toUpperCase() + "</span><span>Last 5 · yds · comp/att</span><span>" +
          esc(famName(side.home.qb)).toUpperCase() + '</span></div><div class="l5rows">';
        for (var i = 0; i < Math.max(a.length, b.length); i++)
          h5 += '<div class="l5r">' + lab(a[i]) + bar(a[i], "l") + bar(b[i], "r") + lab(b[i], 1) + "</div>";
        return h5 + '</div><div class="l5ft"><span>' + avg(a) + "</span><span>" + avg(b) + "</span></div></div>";
      };
      if (st.h2h) {
        var hx = cellOf("H2H", st.h2h);
        var head = '<div class="gpchd"><b class="gpc gpc--' + hx.c + '">' + TKW[hx.c] + "</b><span>" + esc(famName(side[st.h2h].qb)) + " out-passes " +
          esc(famName(side[st.h2h === "away" ? "home" : "away"].qb)) + "</span></div>";
        if (rdx && (rdx.side || lean.h2h) === st.h2h) {
          var nOk = (rdx.checks || []).filter(Boolean).length;
          head = head.replace("</span></div>", " · " + nOk + " of 4 checks</span></div>");
          h += '<div class="gpbox gpchecks">' + head + CHK.map(function (t, i) {
            var ok = (rdx.checks || [])[i];
            return '<div class="gpck' + (ok ? " ok" : "") + '"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">' +
              (ok ? '<path d="M5 12.5l4.5 4.5L19 7.5"/>' : '<path d="M7 7l10 10M17 7L7 17"/>') + "</svg><span>" + t + "</span></div>";
          }).join("") + l5() + "</div>";
        } else if (hHas || (sg.h2h || {})[st.h2h]) {
          h += '<div class="gpbox gpchecks">' + head + ((sg.h2h || {})[st.h2h] ? '<div class="gpnote">' + esc(sg.h2h[st.h2h]) + "</div>" : "") + l5() + "</div>";
        } else h += NONE;
      }
      return h;
    };
    /* the rushing touchdown read's reasons, and the passing ones: each under its own word */
    var tdWhyR = function (cellOf, E) {
      var h = "";
      /* the rushing TD read's reasons, when its word is tapped: our model
         against the price's own %, and what it stands on */
      if (st.tdwhy && /^(away|home):RTD1$/.test(st.tdwhy)) {
        var rw = st.tdwhy.split(":")[0], rx = cellOf("RTD1", rw);
        if (rx.c === "take" || rx.c === "lean") {
          var rs = ((pr.atd || [])[rw === "away" ? 0 : 1] || [])[0], rn = num((rs || [])[0]);
          var rb = isNaN(rn) ? null : rn < 0 ? -rn / (-rn + 100) : 100 / (rn + 100), rname = famName(side[rw].qb);
          h += '<div class="gpbox gpml3"><div class="gpchd"><b class="gpc gpc--' + rx.c + '">' + TKW[rx.c] + "</b><span>" + esc(rname) + " 1+ rushing TD</span></div>" +
            '<table class="gpvs3"><tr><th></th><th>' + esc(rname).toUpperCase() + "</th></tr>" +
            (rx.p != null ? '<tr><td>Our model</td><td class="pk">' + Math.round(rx.p) + "</td></tr>" : "") +
            (rb != null ? '<tr><td>Book</td><td class="pk">' + Math.round(100 * rb) + "</td></tr>" : "") + "</table>" +
            list("Why", ((E && E.rwhy) || {})[rw] || []) + "</div>";
        }
      }
      return h;
    };
    var tdWhyP = function (sg, cellOf) {
      var h = "";
      /* the reason under a TAKE, when its word is tapped */
      if (st.tdwhy && /^(away|home):PTD[12]$/.test(st.tdwhy)) {
        var tw = st.tdwhy.split(":"), ws = tw[0], wm = tw[1], wn = wm === "PTD1" ? 1 : 2, rd = (sg.tdread || {})[ws] || {};
        if (cellOf(wm, ws).c === "take") {
          var wslot = ((pr.ptd || [])[ws === "away" ? 0 : 1] || [])[wn - 1], wn0 = num((wslot || [])[0]);
          var wp = isNaN(wn0) ? null : wn0 < 0 ? -wn0 / (-wn0 + 100) : 100 / (wn0 + 100), wname = famName(side[ws].qb);
          var lines = wn === 1 ? (rd.why1 || []) : ((rd.two || {}).why || []);
          h += '<div class="gpbox gpml3"><div class="gpchd"><b class="gpc gpc--take">TAKE</b><span>' + esc(wname) + " " + wn + "+ passing TD" + (wn > 1 ? "s" : "") + "</span></div>" +
            '<table class="gpvs3"><tr><th></th><th>' + esc(wname).toUpperCase() + "</th></tr>" +
            (wn === 1 && rd.p1 != null ? '<tr><td>Our model</td><td class="pk">' + Math.round(100 * rd.p1) + "</td></tr>" : "") +
            (wp != null ? '<tr><td>Book</td><td class="pk">' + Math.round(100 * wp) + "</td></tr>" : "") + "</table>" +
            list("Why", lines) + "</div>";
        }
      }
      return h;
    };
    /* football's markets where the book's men are held (nfl_cards.json,
       Dec 27, 2026): the NBA ticket's tabs. H2H every head to head the book
       posts for the game (the moneyline of each, never a spread); ATD every
       man in the book's own order; PTD the two passers' rungs; then each
       man's rungs for rushing yards, receptions and receiving yards. A call
       is drawn only under a price the board already reads: the passers'
       head to head, 1+ and 2+ passing and the passer's own touchdown; any
       other price wears where it sits (chip). */
    var footTabs = function (sg, cellOf, chip, paid, E, NG) {
      if (!(NG.atd || []).length) return "";       /* the swipe's men alone are held: no ladders to draw */
      var M = NG.men, WS = ["away", "home"], fl = lg === "college-football" ? "college-football" : "nfl";
      /* the card's own passer on that side, or null */
      var qOf = function (p) { return p && String(side[WS[p.s]].qid) === String(p.id) ? WS[p.s] : null; };
      var up = function (t) { return esc(t).toUpperCase(); };
      var called = function (ph, x, tap) { return ph.indexOf("ghost") < 0 ? '<div class="gptc">' + paid(ph, x) + chip(x, ph, tap) + "</div>" : ph; };
      var hd = function (a, an, b, bn, tap) {
        return '<div class="tkhd"><div>' + (a ? window.nfThumb(a, fl, tap ? ' data-h2h="away"' : "") + up(an) : "") + "</div><div>" +
          (b ? up(bn) + window.nfThumb(b, fl, tap ? ' data-h2h="home"' : "") : "") + "</div></div>";
      };
      var VS = '<svg viewBox="0 0 26 22" width="24" height="20" aria-hidden="true"><use href="#vs"></use></svg>';
      var panes = [], m = "";
      /* H2H: the passers first, then the pairs the card swipes through, then the rest as the book lists them */
      var KN = { pass: "PASSING YARDS", rush: "RUSHING YARDS", recy: "RECEIVING YARDS" }, KL = { pass: "PASS YDS", rush: "RUSH YDS", recy: "REC YDS" };
      var rank = function (h) {
        if (h[0] === "pass") return -1;
        for (var i = 0; i < (NG.sl || []).length; i++) if (NG.sl[i][1] && NG.sl[i][1] === h[1] && NG.sl[i][2] === h[2]) return i;
        return 99;
      };
      var hh = pr.h2h || [], hHas = has(hh[0]) || has(hh[1]), lean = {};
      WS.forEach(function (w) { var c = cellOf("H2H", w).c; if (c === "take" || c === "lean") lean.h2h = w; });
      /* the passers' own pair is the board's (PROPS), the price every other part of the page reads */
      var isQ = function (h) { return h[0] === "pass" && qOf(M[h[1]]) && qOf(M[h[2]]); };
      var HH = (NG.h2h || []).filter(function (h) { return !(hHas && isQ(h)); });
      var QM = [{ id: side.away.qid, n: side.away.qb, s: 0 }, { id: side.home.qid, n: side.home.qb, s: 1 }];
      if (hHas) HH.unshift(["pass", QM[0], QM[1], hh[0], hh[1]]);
      HH.map(function (h, i) { return [rank(h), i, h]; }).sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; }).forEach(function (r) {
        var h = r[2], a = M[h[1]] || h[1], b = M[h[2]] || h[2];
        if (!a.n || !b.n || !(has(h[3]) || has(h[4])) || priceHidden(sp, "h2h", null, h[3]) || priceHidden(sp, "h2h", null, h[4])) return;
        var qb = h[0] === "pass" && qOf(a) === "away" && qOf(b) === "home";
        var cell = function (p, slot, w) {
          var ph = price(slot, qb ? famName(side[w].qb) + " H2H" : window.nfLast(p) + " " + KL[h[0]] + " H2H", qb && st.h2h === w);
          ph = window.nfMeta(ph, p, h[0], 0, w === "away" ? b : a);
          return called(ph, qb ? cellOf("H2H", w) : null);
        };
        m += hd(a, window.nfLast(a), b, window.nfLast(b), qb) + '<div class="tkpr">' + cell(a, h[3], "away") + '<div class="m">' + VS +
          (h[0] === "rush" && a.p === "QB" && b.p === "QB" ? "QB " : "") + KN[h[0]] + "</div>" + cell(b, h[4], "home") + "</div>";
        if (qb) m += h2hRead(sg, cellOf, hHas, lean);
      });
      if (m) panes.push(["H2H", m]);
      /* ATD: every man the book lists, a column a club, in the book's order */
      var col = function (s) { return (NG.atd || []).map(function (k) { return M[k]; }).filter(function (p) { return p && p.s === s && window.swSlot(p, "atd", 1); }); };
      var A = col(0), B = col(1), at = "";
      var one = function (p, w, right) {
        if (!p) return '<div class="tkatc"></div>';
        var q = qOf(p), own = q && ((pr.atd || [])[p.s] || [])[0], ph = price(has(own) ? own : window.swSlot(p, "atd", 1), q ? famName(side[w].qb) + " 1+ ATD" : window.nfLeg(p, "atd", 1), false);
        ph = window.nfMeta(ph, p, "atd", 1);
        if (q) {
          var x = cellOf("RTD1", w);
          ph = called(ph, x, x.c === "take" || x.c === "lean" ? ' data-tdwhy="' + w + ':RTD1"' : "");
        } else ph = called(ph, null);
        /* a club's defense wears the club's logo where a man's face goes */
        var nm = '<span style="--n:' + Math.max.apply(null, window.nfLast(p).split(/[\s\-]/).map(function (x) { return x.length; })) + '">' + up(window.nfLast(p)) + "</span>", fc = p.p === "DST" ? '<span class="tkfc tkfc--logo">' + side[WS[p.s]].logo + "</span>" : window.nfThumb(p, fl);
        return '<div class="tkatc' + (right ? " r" : "") + '">' + (right ? ph + nm + fc : fc + nm + ph) + "</div>";
      };
      for (var i = 0; i < Math.max(A.length, B.length); i++) at += '<div class="tkatr">' + one(A[i], "away") + one(B[i], "home", true) + "</div>";
      if (at) panes.push(["ATD", at + tdWhyR(cellOf, E)]);
      /* PTD: the two passers, each rung the book posts through 4+ */
      var pt = "", pl = pr.ptd || [];
      for (var n = 1; n <= 4; n++) {
        if (!has((pl[0] || [])[n - 1]) && !has((pl[1] || [])[n - 1])) continue;
        var td = function (w, i) {
          var slot = (pl[i] || [])[n - 1], x = n <= 2 ? cellOf("PTD" + n, w) : { c: "none" };
          var ph = has(slot) ? price(slot, famName(side[w].qb) + " " + n + "+ PTD", false) : '<span class="ghost" aria-hidden="true"></span>';
          ph = window.nfMeta(ph, QM[i], "ptd", n);
          return called(ph, x, x.c === "take" ? ' data-tdwhy="' + w + ":PTD" + n + '"' : "");
        };
        pt += '<div class="tkpr">' + td("away", 0) + '<div class="m">' + n + "+</div>" + td("home", 1) + "</div>";
      }
      if (pt) {
        panes.push(["PTD", hd(QM[0], famName(QM[0].n), QM[1], famName(QM[1].n)) + pt + tdWhyP(sg, cellOf)]);
      }
      /* each man's rungs: the pairs the card swipes through, then the book's other pairs, then every
         other man the book prices, a club a column */
      var ladder = function (k, word) {
        var used = {}, pairs = [], out = "";
        var take = function (a, b) {
          a = a && a[k] && !used[a.id] ? a : null; b = b && b[k] && !used[b.id] ? b : null;
          if (!a && !b) return;
          if (a) used[a.id] = 1;
          if (b) used[b.id] = 1;
          pairs.push([a, b]);
        };
        (NG.sl || []).forEach(function (s) { if (s[1] && s[2]) take(M[s[1]], M[s[2]]); });
        (NG.h2h || []).forEach(function (h) { take(M[h[1]], M[h[2]]); });
        var rest = function (s) {
          var ks = (NG.atd || []).concat(Object.keys(M)), seen = {};
          return ks.filter(function (x) { if (seen[x]) return false; seen[x] = 1; return M[x] && M[x].s === s && M[x][k] && !used[x]; }).map(function (x) { return M[x]; });
        };
        var ra = rest(0), rb = rest(1);
        for (var j = 0; j < Math.max(ra.length, rb.length); j++) take(ra[j], rb[j]);
        pairs.forEach(function (pp) {
          var a = pp[0], b = pp[1], at2 = {}, rows = "";
          [a, b].forEach(function (p) { if (p) Object.keys(p[k]).forEach(function (v) { at2[v] = 1; }); });
          Object.keys(at2).map(Number).sort(function (x, y) { return x - y; }).forEach(function (v) {
            var sa = a && a[k][v] ? window.swSlot(a, k, v) : null, sb = b && b[k][v] ? window.swSlot(b, k, v) : null;
            if (!sa && !sb) return;
            rows += '<div class="mktrow">' + called(window.nfMeta(price(sa, a ? window.nfLeg(a, k, v) : "", false), a, k, v), null) + '<span class="mktlab">' + v + "+</span>" +
              called(window.nfMeta(price(sb, b ? window.nfLeg(b, k, v) : "", false), b, k, v), null) + "</div>";
          });
          if (rows) out += hd(a, a && window.nfLast(a), b, b && window.nfLast(b)) + rows;
        });
        if (out) panes.push([word, '<div class="mkt nbms">' + out + "</div>"]);
      };
      ladder("rush", "RUSH YDS"); ladder("rec", "REC"); ladder("recy", "REC YDS");
      return panes.length ? '<div class="gpsep"></div><div class="tkf">' + tabSheet(panes) + "</div>" : "";
    };
    /* football's markets: the two passers head to head, then the touchdowns */
    var footBody = function (sg, cellOf, chip, paid, E) {
      var h = '<div class="gpsep"></div>';
      var hh = pr.h2h || [], hHas = has(hh[0]) || has(hh[1]), lean = {};
      ["away", "home"].forEach(function (w) { var c = cellOf("H2H", w).c; if (c === "take" || c === "lean") lean.h2h = w; });
      var hp = function (w, i) {
        var x = cellOf("H2H", w), ph = price(hh[i], famName(side[w].qb) + " H2H", st.h2h === w);
        return '<div class="gpp">' + paid(ph, x) + chip(x, ph) + "<i>H2H</i></div>";
      };
      h += '<div class="gph2h">' + hp("away", 0) +
        '<img class="gpface' + (st.h2h === "away" ? " on" : "") + (lean.h2h === "away" ? " lean" : "") + '" data-h2h="away" src="' + faceDir + esc(side.away.qid) + '.png" alt="">' +
        '<div class="gpvs2"><svg><use href="#vs"/></svg></div>' +
        '<img class="gpface' + (st.h2h === "home" ? " on" : "") + (lean.h2h === "home" ? " lean" : "") + '" data-h2h="home" src="' + faceDir + esc(side.home.qid) + '.png" alt="">' +
        hp("home", 1) + "</div>" +
        '<div class="gpnames"><span>' + esc(famName(side.away.qb)).toUpperCase() + "</span><span>" + esc(famName(side.home.qb)).toUpperCase() + "</span></div>";
      h += h2hRead(sg, cellOf, hHas, lean);
      /* the touchdowns: one row a passer -- his face, 1+ and 2+ passing, then
         1+ rushing -- each a price that goes on the slip with its call under
         it; nothing under a rung the book has not priced (Jose, Oct 7, 2026;
         the markets per Dec 16: 1+ PTD, 2+ PTD, 1+ rushing TD) */
      h += '<div class="gpsep"></div><div class="gptd"><div class="gptdhd"><span>PASSING TD</span> · <span class="r">RUSHING TD</span></div>' +
        '<div class="gptrow gptcols"><span class="gptfc"></span><b>1+</b><b>2+</b><b class="r sp">1+</b></div>';
      ["away", "home"].forEach(function (w) {
        var d = side[w], who = famName(d.qb), pl = (pr.ptd || [])[w === "away" ? 0 : 1] || [], al = (pr.atd || [])[w === "away" ? 0 : 1] || [];
        var td = function (m, slot, leg, sp2) {
          var x = cellOf(m, w), ph = has(slot) ? price(slot, leg, false) : '<span class="ghost" aria-hidden="true"></span>';
          var tap = x.c === "take" || (m === "RTD1" && x.c === "lean") ? ' data-tdwhy="' + w + ":" + m + '"' : "";
          return '<div class="gptc' + (sp2 ? " sp" : "") + '">' + paid(ph, x) + chip(x, ph, tap) + "</div>";
        };
        h += '<div class="gptrow"><span class="gptfc"><img class="gpface" src="' + faceDir + esc(d.qid) + '.png" alt=""><small>' + esc(who).toUpperCase() + "</small></span>" +
          td("PTD1", pl[0], who + " 1+ PTD") + td("PTD2", pl[1], who + " 2+ PTD") + td("RTD1", al[0], who + " 1+ ATD", true) + "</div>";
      });
      h += "</div>";
      /* no model-test note under any tab: those stay internal (Jose, Dec 18, 2026) */
      h += tdWhyR(cellOf, E) + tdWhyP(sg, cellOf);
      return h;
    };
    var redraw = function () { draw(SUGGEST || {}); };
    if (!root._wired) {
      root._wired = true;
      root.addEventListener("click", function (e) {
        if (e.target.closest("button.price")) return;
        var tb = e.target.closest(".mtab[data-tab]");
        if (tb) { st.tab = tb.dataset.tab; keep(); return; }
        if (e.target.closest(".gpmore")) {
          var P = BOXPICKS[id];
          if (dlg.open && typeof dlg.close === "function") dlg.close();
          if (P) setTimeout(function () { window.seeMore(P, card); }, 260);
          return;
        }
        var sd = e.target.closest(".gpside");
        if (sd) { st.ml = st.ml === sd.dataset.side ? null : sd.dataset.side; keep(); root._draw(); return; }
        var rs = e.target.closest(".gptw[data-rs]");
        if (rs) { st.rs = st.rs === rs.dataset.rs ? null : rs.dataset.rs; keep(); root._draw(); return; }
        var tdw = e.target.closest("[data-tdwhy]");
        if (tdw) { st.tdwhy = st.tdwhy === tdw.dataset.tdwhy ? null : tdw.dataset.tdwhy; keep(); root._draw(); return; }
        var f = e.target.closest("img.gpface, .tkfc[data-h2h]");
        if (f && f.dataset.h2h) { st.h2h = st.h2h === f.dataset.h2h ? null : f.dataset.h2h; keep(); root._draw(); return; }
      });
    }
    root._draw = redraw;
    redraw();
    if (typeof openSheet === "function") openSheet(dlg); else dlg.show();
    ticketLoad(function () { if (dlg.open) redraw(); });
    if (foot) suggestLoad(function () { if (dlg.open) redraw(); });
  }
  window.gamePage = gamePage;
