  function started(card) {
    return !!card.dataset.kick && Date.now() >= Date.parse(card.dataset.kick);
  }

  /* Once the game is on, the card stops being prices and becomes what he has
     done -- exactly the rows the mock draws (notes/mocks/mock_game.py, the
     `under_way` half): the score with the clock between it, the passing yards
     over the VS, his passing touchdowns with the clip on the count, and his
     rushing touchdowns. The 2+ rung and the club price come off; one count
     answers both rungs. A leg he had double tapped keeps its gold box and
     turns green or red when it settles; a leg he never touched stays plain
     (Jose, Sep 21, 2026: "we marked the pregame live final").

     Every number is MIRRORED out of the node the live pass already writes --
     the .trkbox counts, the yard boxes -- so nothing upstream had to change
     and no count can go missing because this rewrote its seat. */
  /* one test for every leg on a card, whatever kind: marked on the board, kept
     in his marks by its id, or on a slip from the book. The head to head had
     all three and the moneyline and the touchdown rungs had only the first,
     so a moneyline he had on a DraftKings slip never turned green
     (Jose, Sep 28, 2026: "take your one edit and apply it to everything") */
  function legMine(btn, oid) {
    oid = oid || (btn && btn.dataset.oid) || "";
    if (btn && (btn.classList.contains("on") || btn.classList.contains("placed"))) return true;
    if (window.isPlaced && window.isPlaced(oid)) return true;
    if (oid && (window.LEGAKA || {})[oid]) return true;
    return !!(oid && typeof DKB === "object" && DKB && (DKB.bets || []).some(function (bt) {
      return (bt.legs || []).some(function (lg) { return lg.sel === oid; });
    }));
  }
  function mlOids(gid) {
    var got = ["", ""];
    [[typeof SCHED === "object" ? SCHED : [], 9], [typeof CFB === "object" ? CFB : [], 10]].forEach(function (pair) {
      pair[0].forEach(function (row) {
        if (String(row[1]) === String(gid)) got = [row[pair[1] + 1] || "", row[pair[1] + 3] || ""];
      });
    });
    return got;
  }
  /* which open slip a marked leg rides: 1 gold, 2 blue, 3 orange, and a
     leg on two of them first (Jose, Nov 1, 2026: "gold for 1st, blue for
     second, orange for 3rd") */
  function slipTier(oid) {
    return (window.SLIPMIX || {})[oid] ? 0 : (window.SLIP2 || {})[oid] ? 2 : (window.SLIP3 || {})[oid] ? 3 : 1;
  }
  function numChip(v, on, placed, won, oid) {
    var b = document.createElement("b");
    b.className = "pnum" + (on ? " on" : "") + (placed ? " placed" : "") +
      (won === true ? " won" : won === false ? " lost" : "");
    /* a leg the book gave back says VOID where the count was, gray, never
       green or red (LEGVOID, dkGold; Dec 27, 2026) */
    if (placed && oid && (window.LEGVOID || {})[oid]) { b.className = "pnum placed cashed pnum--void"; v = "VOID"; }
    /* the leg is kept on the number, so tickets that load after a finished
       card is drawn still hang their tag on it (Dec 25, 2026) */
    if (placed && oid) b.dataset.leg = oid;
    if (placed && oid && window.slipPaint) window.slipPaint(b, oid);
    b.appendChild(document.createTextNode(v === "" || v === null ? "\u2013" : String(v)));
    return b;
  }
  /* a live reading changes only what moved (Dec 27, 2026: he is upset that
     the page rebuilds and flashes). become: an element is made to read like a
     freshly drawn one where it stands, and left alone where it already does.
     seatChip: a count takes its seat the same way, its play mark with it */
  function become(old, next) {
    if (old.outerHTML === next.outerHTML) return old;
    var a = old.attributes, b = next.attributes, i;
    for (i = a.length - 1; i >= 0; i--) if (!next.hasAttribute(a[i].name)) old.removeAttribute(a[i].name);
    for (i = 0; i < b.length; i++) if (old.getAttribute(b[i].name) !== b[i].value) old.setAttribute(b[i].name, b[i].value);
    morph(old, next);
    return old;
  }
  function seatChip(seat, chip) {
    var had = seat.querySelectorAll(":scope > .pnum"), old = had[0];
    for (var i = had.length - 1; i > 0; i--) had[i].remove();
    if (!old) { seat.appendChild(chip); return chip; }
    /* a play mark carries its own tap, so one that comes or goes is a new chip */
    if (!old.querySelector(".ptdplay") !== !chip.querySelector(".ptdplay")) { old.replaceWith(chip); return chip; }
    return become(old, chip);
  }
  function stateV3(card) {
    if (!card || card.dataset.v3 !== "1") return;
    var on = isOver(card) || started(card);
    card.classList.toggle("gcard--on", on);
    var stack = card.querySelector(".gmid > .gstack");
    if (!stack) return;
    /* the clock is never read off the card itself: before kickoff the row's
       heading carries it, and once the game is on the score row does */
    var clk0 = card.querySelector(".gtime");
    if (clk0) clk0.hidden = true;
    if (!on) {
      card.querySelectorAll(".pnum, .gyds").forEach(function (n) {
        var keep0 = n.querySelector(".ptdplay");
        if (keep0) { var st = n.closest(".ptdbtn"); if (st) st.appendChild(keep0); }
        n.remove();
      });
      return;
    }
    var done = isOver(card);

    /* the eye, LIVE and the play mark stay one row at the top: the live pass
       rebuilds them inside the clock, so they are lifted back out before the
       clock itself goes down into the score row */
    var when = card.querySelector(".gwhen"), gt = card.querySelector(".gtime");
    var lbar = gt && gt.querySelector(".glivebar");
    if (lbar && when && lbar.parentNode !== when) {
      /* only ever one: the older bars go before the new one is seated */
      when.querySelectorAll(".glivebar").forEach(function (old0) { old0.remove(); });
      when.appendChild(lbar);
      /* the new bar brought its own badge; the old one had already been
         lifted beside the trend and outlived its bar, so the row wore two
         (Jose, Sep 25, 2026: "why is there 2 live icons again"). The badge
         is seated now, the older one dropped. */
      if (window.orderTop) window.orderTop(card);
    }

    /* the score, the clock or FINAL between the two of them */
    var line = stack.querySelector(".gline"), ends = line ? line.querySelectorAll(".gh2h") : [];
    if (line && ends.length === 2) {
      var mk = line.querySelector(".gmk");
      if (mk) {
        var clk = document.createElement("i");
        clk.className = "gclk" + (done ? " gclk--fin" : "");
        /* the time over the quarter, stacked, so "3:51 - 1ST" never runs
           into the score beside it (Jose, Sep 25, 2026) */
        var said = card.dataset.clk || (done ? "FINAL" : "");
        var two = said.split(/\s+-\s+/);
        /* "End of 1st" stacks the same way: END over 1ST (Jose, Sep 25, 2026) */
        var endOf = /^end of (.+)$/i.exec(said);
        if (endOf) two = ["End", endOf[1]];
        /* and Halftime: HALF over TIME (Jose, Sep 26, 2026) */
        if (/^half\s*time$/i.test(said)) two = ["Half", "Time"];
        if (two.length === 2) {
          clk.classList.add("gclk--two");
          two.forEach(function (x) { var b = document.createElement("b"); b.textContent = x; clk.appendChild(b); });
        } else clk.textContent = said;
        if (mk.childNodes.length === 1 && mk.firstChild.nodeName === "I" && mk.firstChild.classList.contains("gclk")) become(mk.firstChild, clk);
        else { mk.innerHTML = ""; mk.appendChild(clk); }
      }
      var ls = card.dataset.ls, rs = card.dataset.rs;
      if (ls !== undefined && rs !== undefined) {
        var l = parseInt(ls, 10), r = parseInt(rs, 10);
        /* a club price he had marked keeps its gold on the score that
           answered it (Jose, Sep 22, 2026: "where is the gold box around the
           stuff I checked off") */
        var mo = mlOids(card.dataset.espn);
        [[ends[0], l, r, 0], [ends[1], r, l, 1]].forEach(function (e) {
          var ml = e[0].querySelector(".gml button.price");
          var mlo = (ml && ml.dataset.oid) || mo[e[3]];
          var mk = legMine(ml, mlo);
          seatChip(e[0], numChip(e[1], e[1] > e[2], mk,
            mk && done ? e[1] > e[2] : null, mlo));
        });
      } else line.querySelectorAll(".pnum").forEach(function (n) { n.remove(); });
    }

    /* the passing yards, the VS mark between them, under the touchdown rows */
    var yb = card.querySelectorAll(".gbody .h2hrow .h2hend > .trkbox");
    var yrow = stack.querySelector(".gyds");
    if (yb.length === 2) {
      if (!yrow) {
        yrow = document.createElement("div");
        yrow.className = "gline gyds";
        yrow.innerHTML = '<span class="gh2h"></span><i class="gmk">' +
          '<svg viewBox="0 0 26 22" aria-hidden="true"><use href="#vs"/></svg>' +
          '</i><span class="gh2h"></span>';
      }
      /* the order down the middle: the score, the touchdowns, then the
         head to head on passing yards last (Jose, Sep 26, 2026: "PTD 1-2,
         RTD, then H2H") */
      var above = [].slice.call(stack.querySelectorAll(":scope > .ptdx, :scope > .gline:not(.gyds):not(.nfrow)")).pop();
      if (yrow.parentNode !== stack || (above && yrow.compareDocumentPosition(above) & 4)) stack.appendChild(yrow);
      var ye = yrow.querySelectorAll(".gh2h");
      var ly = parseInt(yb[0].textContent, 10) || 0, ry = parseInt(yb[1].textContent, 10) || 0;
      /* the head to head he marked wears the same box the moneyline does:
         gold while it is on, green or red once the game is over -- the price
         beside the name goes then, so the box is what says it (Jose, Sep 27,
         2026: "the box goes around the H2H section like ML does") */
      var hslots = card.querySelectorAll(".h2hodds");
      var hpr = ((typeof PROPS === "object" && PROPS[card.dataset.espn]) || {}).h2h || [];
      [[ye[0], ly, ry, 0], [ye[1], ry, ly, 1]].forEach(function (e) {
        var hb = hslots[e[3]] ? hslots[e[3]].querySelector("button.price") : null;
        /* once the game is over the button has gone, so the price is found
           by its own id: marked on the board, or on a slip from the book */
        var oid = (hb && hb.dataset.oid) || (hpr[e[3]] && hpr[e[3]][1]) || "";
        var mine = legMine(hb, oid);
        seatChip(e[0], numChip(e[1], e[1] > e[2], mine, mine && done ? e[1] > e[2] : null, oid));
      });
      /* the margin under the VS, in the room below the rows, leaning to the
         side that leads (Jose, Sep 26, 2026: "put the difference under the
         VS column") */
      var gap = stack.querySelector(".gydsgap");
      if (!gap) { gap = document.createElement("div"); gap.className = "gydsgap"; }
      if (yrow.nextElementSibling !== gap) yrow.insertAdjacentElement("afterend", gap);
      var dd = ly - ry;
      /* a chevron on the leader's side, pointing at him, in place of the
         plus (Jose, Sep 27, 2026: "make it an arrow < for who's winning") */
      var chev = function (pts) {
        return '<svg class="gydsarr" viewBox="0 0 10 12" aria-hidden="true"><polyline points="' + pts +
          '" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      };
      putHTML(gap, !dd ? "" : dd > 0 ? chev("7,1.5 2.5,6 7,10.5") + Math.abs(dd)
                                     : Math.abs(dd) + chev("3,1.5 7.5,6 3,10.5"));
      gap.classList.toggle("gydsgap--l", dd > 0);
      gap.classList.toggle("gydsgap--r", dd < 0);
    }

    /* his touchdowns, in the seat the price sat in, and the clip on the count */
    card.querySelectorAll(".ptdx").forEach(function (sec) {
      var prow = sec.querySelector(".ptdrow");
      if (!prow) return;
      var counts = sec.querySelectorAll(".ptdcount");
      [["l", 0], ["r", 1]].forEach(function (sd) {
        var side = prow.querySelector(".ptdside--" + sd[0]);
        var box = counts[sd[1]];
        if (!side || !box) return;
        var v = parseInt(box.textContent, 10);
        if (isNaN(v)) v = 0;
        /* the gold he put on the first rung carries over to the count */
        /* he may have marked the 2+ rung rather than the 1+, and that rung's
           chip is not drawn once the game is on -- so the count answers for
           any rung of his he had marked */
        var placed = false, wonAt = 0, tier = 9, toid = "";
        side.querySelectorAll(".ptdbtn button.price").forEach(function (b0, i0) {
          if (legMine(b0)) {
            placed = true;
            if (slipTier(b0.dataset.oid) < tier) { tier = slipTier(b0.dataset.oid); toid = b0.dataset.oid; }
            var ln0 = b0.closest(".ptdbtn").querySelector(".ptdline");
            var n0 = ln0 ? parseInt(ln0.textContent, 10) : i0 + 1;
            if (!isNaN(n0)) wonAt = Math.max(wonAt, n0);
          }
        });
        /* and every rung the card does not draw -- 3+, 4+ and up -- by its id */
        var lad0 = ((((typeof PROPS === "object" && PROPS[card.dataset.espn]) || {})[sec.dataset.kind === "ATD" ? "atd" : "ptd"]) || [])[sd[1]] || [];
        lad0.forEach(function (slot, k) {
          if (slot && slot[1] && legMine(null, slot[1])) { placed = true; if (slipTier(slot[1]) < tier) { tier = slipTier(slot[1]); toid = slot[1]; } wonAt = Math.max(wonAt, k + 1); }
        });
        var oth = counts[sd[1] ? 0 : 1];
        var ov = oth ? parseInt(oth.textContent, 10) : 0;
        if (isNaN(ov)) ov = 0;
        var chip = numChip(v, v > ov, placed,
          placed && done ? v >= (wonAt || 1) : null, toid);
        chip.classList.add("pnum--" + sd[0]);
        /* each count opens its own kind: the passing count every touchdown he
           threw, the rushing count every one he ran in
           (Jose, Sep 22, 2026: "if we hit rushing play button, it should be
           the rushing") */
        var play = side.querySelector(".ptdplay");
        chip.classList.toggle("has-clip", !!play);
        /* a count tapped while the game is on marks his price: the one he
           has picked, else the first */
        if (!done && side.querySelector(".ptdbtn button.price")) chip.classList.add("pnum--tap");
        /* the chip already in the seat is the one that changes, and it keeps
           the play mark it holds: that mark is the card's, not the chip's */
        var seat = side.querySelector(".ptdbtn:not([hidden])") || side, was = side.querySelector(".pnum");
        if (was) {
          var held = was.querySelector(".ptdplay");
          if (held) held.remove();
          become(was, chip);
          if (was.parentNode !== seat) seat.appendChild(was);
          chip = was;
        } else {
          seat.appendChild(chip);
          chip.addEventListener("click", function (ev) {
            if (!chip.classList.contains("pnum--tap") || ev.target.closest(".ptdplay")) return;
            ev.stopPropagation();
            var rungs0 = [].slice.call(side.querySelectorAll(".ptdbtn button.price"));
            var want0 = rungs0.filter(function (b1) { return b1.classList.contains("on"); })[0] || rungs0[0];
            if (want0) want0.click();
            stateV3(card);
          });
        }
        if (play) chip.appendChild(play);
      });
      /* one count answers every rung, so only the first mark is drawn */
      var marks = sec.querySelectorAll(".gvmid .gmk");
      marks.forEach(function (m, i) { m.hidden = i > 0; });
      sec.querySelectorAll(".grn").forEach(function (r) { r.hidden = true; });
    });

    /* The foot, the way the mock draws it: the bar grows OUT OF the VS toward
       whoever is up on passing yards, how far it reaches being the margin as a
       share of the two totals, and it wears that club's own colour. The margin
       is written under the bar, centred on his half. The old bar filled a whole
       half and hung the margin off the tick, which is not what we drew. */
    var bar = card.querySelector(".h2hbar");
    if (bar && yb.length === 2) {
      var a = parseInt(yb[0].textContent, 10) || 0, b2 = parseInt(yb[1].textContent, 10) || 0;
      var tot = a + b2, lead = a - b2;
      var fill = bar.querySelector(".h2hfill"), chip2 = bar.querySelector(".h2hchip");
      /* The whole bar is the two clubs, one color blending into the other,
         and whoever is up on passing yards fills more of it: the blend sits
         at his share of the two totals. His margin rides his own corner,
         "+45" (Jose, Sep 26, 2026, the red-to-blue bar he sent). */
      var teams = card.querySelectorAll(".gteam");
      var abL = teams[0] ? ((teams[0].querySelector("img.glogo") || {}).alt || "") : "";
      var abR = teams[1] ? ((teams[1].querySelector("img.glogo") || {}).alt || "") : "";
      var cL = driveHue(abL, lgOf(card)) || "#8e8e93", cR = driveHue(abR, lgOf(card)) || "#8e8e93";
      /* two blues read as one bar: the left club takes its second color,
         the rule the card's own lettering already follows */
      if (hueGap(cL, cR) < 30) {
        var alt0 = ALTCOLOR[abL], alt1 = ALTCOLOR[abR];
        if (alt0 && hueGap(alt0, cR) >= 30) cL = alt0;
        else if (alt1 && hueGap(cL, alt1) >= 30) cR = alt1;
      }
      var at = tot ? Math.max(12, Math.min(88, 100 * a / tot)) : 50;
      /* the VS stands where the two colors meet (Jose, Sep 26, 2026) */
      var vs0 = bar.querySelector(".gvs");
      if (vs0) vs0.style.left = at + "%";
      var G = "linear-gradient(90deg, " + cL + " 0%, " + cL + " " + Math.max(0, at - 18) + "%, " +
              cR + " " + Math.min(100, at + 18) + "%, " + cR + " 100%)";
      var yr = card.querySelector(".gyds");
      if (yr) {
        yr.classList.add("gyds--blend");
        yr.style.setProperty("--blend", G);
        var ymk = yr.querySelector(".gmk");
        /* the VS stays in the middle, in line with the marks above it; only
           the colors move (Jose, Sep 26, 2026) */
        if (ymk) ymk.style.left = "50%";
        /* each name and his price stand level with the glass row
           (Jose, Sep 26, 2026: "why isn't it in line with the name") */
        requestAnimationFrame(function () { levelNames(card, yr); });
      }
      bar.classList.add("h2hbar--blend");
      bar.style.background = "";
      bar.style.setProperty("--blend", "linear-gradient(90deg, " + cL + " 0%, " + cL + " " + Math.max(0, at - 18) + "%, " +
                             cR + " " + Math.min(100, at + 18) + "%, " + cR + " 100%)");
      if (fill) fill.style.width = "0";
      if (chip2) {
        chip2.classList.add("gyd");
        chip2.classList.remove("gjersey");
        chip2.removeAttribute("data-jersey");
        chip2.innerHTML = "";
        chip2.textContent = (tot && lead !== 0) ? "+" + Math.abs(lead) : "";
        chip2.classList.toggle("gyd--r", lead < 0);
        chip2.style.opacity = (tot && lead !== 0) ? "" : "0";
        chip2.style.left = chip2.style.right = chip2.style.transform = chip2.style.color = "";
      }
    }
  }
  window.stateV3 = stateV3;
  function levelNames(card, row) {
    if (!row || !row.offsetHeight) return;
    var rr = row.getBoundingClientRect(), mid = rr.top + rr.height / 2;
    card.querySelectorAll(".gside .h2hnm").forEach(function (nm) {
      /* the line that holds the name: the price if he has one, else the name */
      var ln = nm.querySelector(":scope > .h2hodds") || nm.querySelector(".h2hnmtx") || nm;
      var lr = ln.getBoundingClientRect();
      if (!lr.height) return;
      var now = parseFloat(getComputedStyle(nm).bottom) || 0;
      nm.style.bottom = Math.round(now + (lr.top + lr.height / 2 - mid)) + "px";
    });
  }
  /* the Kalshi shirt as two shading layers, dyed at runtime and kept */
  var DYED = {}, DYETPL = null;
  function dyeJersey(body, sleeve, done) {
    var key = body + sleeve;
    if (DYED[key]) { done(DYED[key]); return; }
    if (!DYETPL) DYETPL = Promise.all(["ico/jersey/_body.png", "ico/jersey/_sleeve.png"].map(function (u) {
      return new Promise(function (ok) { var im = new Image(); im.onload = function () { ok(im); }; im.onerror = function () { ok(null); }; im.src = u; });
    }));
    DYETPL.then(function (tpl) {
      if (!tpl[0] || !tpl[1]) { done(null); return; }
      var W = tpl[0].naturalWidth, H = tpl[0].naturalHeight;
      var out = document.createElement("canvas"); out.width = W; out.height = H;
      var ctx = out.getContext("2d");
      [[tpl[0], body], [tpl[1], sleeve]].forEach(function (p) {
        var c = document.createElement("canvas"); c.width = W; c.height = H;
        var x = c.getContext("2d");
        x.fillStyle = p[1]; x.fillRect(0, 0, W, H);
        x.globalCompositeOperation = "multiply"; x.drawImage(p[0], 0, 0);
        x.globalCompositeOperation = "destination-in"; x.drawImage(p[0], 0, 0);
        ctx.drawImage(c, 0, 0);
      });
      try { DYED[key] = out.toDataURL("image/png"); } catch (e) { DYED[key] = null; }
      done(DYED[key]);
    });
  }
  /* A college card carries two sections and each was repeating the same two
     names and a label. The names go up once, above both, and the labels come
     off -- the football says one thing and the bolt says the other. */
  function cfbOnce(card) {
    if (card.dataset.lg !== "college-football") return;
    var secs = card.querySelectorAll(".ptdx");
    if (!secs.length || card.querySelector(".cfbnames")) return;
    /* with a head to head on the card the names ride its bar, the way they do
       on an NFL card, so no separate name row is built (Jose, Sep 17, 2026) */
    if (card.querySelector(".h2hx")) {
      card.querySelectorAll(".ptdx .ptdhead").forEach(function (h) { h.remove(); });
      return;
    }
    var first = secs[0].querySelector(".ptdhead");
    var sides = first ? first.querySelectorAll("span:not(.gmk)") : [];
    if (sides.length === 2) {
      var row = document.createElement("div");
      row.className = "cfbnames";
      /* the row mirrors the ball row below it -- side, count, count, side --
         so each name stands centered over its own prices and balls */
      [0, 1].forEach(function (i) {
        var nm = document.createElement("span");
        nm.textContent = sides[i].textContent;
        nm.style.color = sides[i].style.color ||
                         (i ? "#ffffff" : "#ffffff");
        if (i === 1) {
          [0, 1].forEach(function () {
            var sp = document.createElement("i");
            sp.className = "cfbgap";
            sp.textContent = "0";
            row.appendChild(sp);
          });
        }
        row.appendChild(nm);
      });
      secs[0].parentNode.insertBefore(row, secs[0]);
    }
    card.querySelectorAll(".ptdx .ptdhead").forEach(function (h) { h.remove(); });
    dressFaces(card);
  }

  /* the play mark belongs beside the kickoff time, not in the card's bottom
     corner: it is built at the end of the card, so it is seated here once the
     node exists (Jose, Sep 17, 2026) */
  function seatWatch(card) {
    /* the seat may already be built: a card is kept between renders now, so
       the clock is inside it the second time round and looking for a clock
       that is a direct child of the head found nothing, which left the eye
       down in the corner instead of on the row */
    /* the clock's seat, wherever the card keeps it: the fixture card carries
       it in the strip between the two passers now (Sep 21, 2026) */
    var seat = card.querySelector(".gwhen");
    var when = seat ? seat.querySelector(":scope > .gtime") : card.querySelector(".gtime");
    var mark = card.querySelector(":scope > .gwatch");
    if (!when) return;
    if (!seat) {
      seat = document.createElement("span");
      seat.className = "gwhen";
      when.parentNode.insertBefore(seat, when);
      seat.appendChild(when);
    }
    /* the play mark on the right of the time, on one line (Jose, Sep 18, 2026) */
    if (mark) seat.appendChild(mark);
  }

  /* whether a card has nothing left to say */
  /* which ids have actually finished, however we came to know it */
  /* What has finished is remembered on the device, not for the session. The
     order is worked out from this before any card is drawn, so a fresh tab
     that had forgotten everything would hand him plain clock order and then
     move it once the results came in -- the jump he is not supposed to see
     (Jose, Sep 20, 2026: "it should not need to load"). An id is one game
     for ever, so remembering it is over can never be wrong later. */
  var OVER = {};
  try { OVER = JSON.parse(localStorage.getItem("arena.over") || "{}") || {}; } catch (e) { OVER = {}; }
  function markOver(id) {
    if (!id || OVER[id]) return;
    OVER[id] = 1;
    try { localStorage.setItem("arena.over", JSON.stringify(OVER)); } catch (e) {}
    /* A card settles after the board has already been drawn, so a hidden one
       that has just finished would sit in the shelf until something else
       caused a render. It asks for one -- once he has left the board alone,
       so nothing moves under him (Jose, Sep 20, 2026: "hidden things get
       added later, fall back into order"). */
    if (hid && hid[id]) {
      clearTimeout(window._freeWait);
      window._freeWait = setTimeout(function again() {
        if (!document.hidden && Date.now() - LASTTOUCH < 12000) {
          clearTimeout(window._freeWait);
          window._freeWait = setTimeout(again, 6000);
          return;
        }
        var at = window.scrollY;
        if (typeof render === "function") render();
        window.scrollTo(0, at);
      }, 1500);
    }
  }
  window.markOver = markOver;
  function isOver(card) {
    return !!card && (card.classList.contains("done") ||
                      card.dataset.settled === "1" ||
                      card.dataset.settledBout === "1");
  }
  window.isOver = isOver;
  /* The eye, the LIVE mark and the play button are one row, on every card,
     on the board and inside the shelf alike, and they stay there for as long
     as the thing can still change. When it is final all three go and the card
     is just a result. Three places used to seat the eye and each one only
     handled the card it knew about, so a card that went live while folded
     away came back without it (Jose, Sep 20, 2026: "the eye icon still needs
     to be on the hidden ones... eye, live, play button until final. That's
     standard across all pages"). This is the one rule; everything calls it. */
  /* There is no eye any more -- the corner swipe is the eye (Sep 23, 2026)
     -- but this is still what seats the play mark and builds the top row a
     bout card lifts into its capsule. It stopped at "no eye" and the bout
     card lost its whole top row (Jose, Sep 23, 2026: "check out MMA, look
     what you did to the card"). The eye, the track and the corner are all
     gone now -- a hold, then a swipe left, hides any card (Dec 16, 2026). */
  function seatEye(card) {
    if (!card) return;
    if (isOver(card)) return;
    /* a live card has a bar of its own -- football builds one inside the
       clock, a bout turns the clock itself into one -- and the play mark
       rides it */
    var bar = card.querySelector(".glivebar") ||
              card.querySelector(".gtime--live");
    if (bar) {
      var wat = card.querySelector(".gwatch");
      /* a bout's clock is not drawn, so its play mark stays in the top row
         beside LIVE (Jose, Oct 24, 2026: "where's the play button for MMA"),
         and so does an NBA game's (nbLive) */
      if (wat && wat.parentNode !== bar && !card.classList.contains("gcard--bout") && !card.dataset.nba) bar.appendChild(wat);
      return;
    }
    seatWatch(card);
  }
  window.seatEye = seatEye;
  /* the same monoline the home and away marks are drawn in -- an outline, in
     its own colour, rather than a solid shape (Jose, Sep 22, 2026, picking the
     middle of three) */
  var TREND_SVG =
    '<svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true" ' +
    'fill="none" stroke="#76CE4F" stroke-width="1.9" stroke-linejoin="miter">' +
    '<path d="M3 23 L11 14 L17 20 L25 11"/>' +
    '<path d="M19 6.6 H27.4 V15 Z"/></svg>';

  /* the mark that opens the sheet, in the top row. It took the chevron's job
     so the chevron's seat at the foot could become the eye's track
     (Jose, Sep 22, 2026). The bouts are not touched. */
  function seatTrend(card) {
    if (!card) return;
    var top = card.querySelector(".gtop");
    if (!top || top.querySelector(".gtrend")) return;
    var b = document.createElement("button");
    b.className = "gtrend";
    b.type = "button";
    b.setAttribute("aria-label", "Matchup");
    b.innerHTML = TREND_SVG;
    b.addEventListener("click", function (e) {
      e.stopPropagation();
      var more = card.querySelector(".gmorebtn");
      if (more) more.click();
    });
    /* the trend always sits last, so it is in the same place whatever else is
       in the row: play + trend before, play + LIVE + trend during, rewind +
       trend after (Jose, Sep 22, 2026: "make sure that the trend is always in
       the same spot") */
    top.appendChild(b);
  }
  /* the ticket, beside the trend: it opens the game's own page, the two
     clubs and the two passers with every price and the case for each
     (Jose, Sep 30, 2026: "when I click that it opens this for the specific
     game and has the odds there") */
  /* every football card wears it, college as well as the NFL, before the
     game and again once it is over, when the prices that paid go green; it
     steps aside while the game is on (CSS). The page behind it is the same
     on every sport (Jose, Dec 16, 2026: "one design on NFL, CFB, NBA and
     UFC ... college gets its ticket back"). A card that started before the
     board wrote its ticket has no calls to show, so rankTickets takes the
     ticket off it once ticket.json is read. */
  function ticketDue(card) {
    return (card.dataset.lg === "nfl" || card.dataset.lg === "college-football") && !!card.dataset.kick;
  }
  function seatTicket(card) {
    if (!card || card.dataset.bout || !ticketDue(card)) return;
    var top = card.querySelector(".gtop");
    if (!top || top.querySelector(".gtix")) return;
    var b = document.createElement("button");
    b.className = "gtix";
    b.type = "button";
    b.setAttribute("aria-label", "The game");
    b.innerHTML = '<img src="ico/ticket.svg" alt="">';
    b.addEventListener("click", function (e) {
      e.stopPropagation();
      if (typeof gamePage === "function") gamePage(card);
    });
    var t = top.querySelector(".gtrend");
    if (t) top.insertBefore(b, t); else top.appendChild(b);
  }
  window.seatTicket = seatTicket;
  /* the box pick's ticket on a fight card: the card's ranked pick (1 is the
     strongest) from site/boxpicks.json, beside the trend; a tap opens the
     boxes behind it. Only the ranked fights wear one (Jose, Oct 7, 2026:
     "give me the top 4 add a ticket next to the play button and the trend
     ... add the rank 1-4, others dont get it") */
  var BOXPICKS = {}, BOXALL = {};
  fetch("boxpicks.json?t=" + Date.now()).then(function (r) { return r.ok ? r.json() : {}; }).then(function (j) {
    BOXPICKS = (j && j.picks) || {};
    BOXALL = (j && j.all) || {};
    document.querySelectorAll(".gcard[data-bout]").forEach(seatPick);
  }).catch(function () {});
  /* The fight's ticket: men's bouts only, a women's bout gets none. (Mock B
     of Dec 12 wrote the pick beside it; the pick moved inside, Dec 16.) */
  var PK_TARGET = '<svg viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="#000" stroke-width="1.6"><circle cx="6" cy="6" r="4.4"/><circle cx="6" cy="6" r="1.4" fill="#000" stroke="none"/></svg>';
  function pkEsc(t) {
    return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  }
  function pkMen(card, p) {
    var id = card && card.dataset.bout;
    if (!p || !p.ticket || !p.ticket.ml || !p.ticket.finish) return false;
    if (card.dataset.wf === "1") return false;
    if (BOXALL[id] && BOXALL[id].women) return false;
    return true;
  }
  /* a fight's ticket is the same ticket as a game's: the rank in its
     window and nothing on the card's face -- the calls live inside it (Jose,
     Dec 16, 2026, 5:10 PM: the pick's name and chances came off the pill).
     A tap opens the shared ticket page (gamePage). Before the bout and once
     it is decided; not while it is on (CSS). */
  function seatPick(card) {
    var p = card && card.dataset.bout && BOXPICKS[card.dataset.bout];
    var tk = card && card.dataset.bout && window.TICKET && window.TICKET[card.dataset.bout];
    if (!p && !tk) return;
    if (p && !pkMen(card, p)) return;
    var top = card.querySelector(".gtop");
    if (!top || top.querySelector(".gpick")) return;
    var rank = (p && p.rank) || (tk && tk.rank) || "";
    var b = document.createElement("button");
    b.className = "gtix gpick";
    b.type = "button";
    b.setAttribute("aria-label", "The fight" + (rank ? ", rank " + rank : ""));
    b.dataset.rank = rank;
    b.innerHTML = rank && window.rankTicket ? window.rankTicket(rank) : '<img src="ico/ticket.svg" alt="">';
    b.addEventListener("click", function (e) { e.stopPropagation(); if (typeof gamePage === "function") gamePage(card); });
    var tr = top.querySelector(".gtrend");
    if (tr) top.insertBefore(b, tr); else top.appendChild(b);
  }
  window.seatPick = seatPick;
  /* the bout's row and its prices, in FPROPS order (sides[0] is f[3]) */
  function pkRow(id) {
    for (var i = 0; i < FIGHTS.length; i++) if (String(FIGHTS[i][1]) === String(id)) return FIGHTS[i];
    return null;
  }
  function pkPrice(id, key, i) {
    if (key === "ml") {
      var f = pkRow(id);
      return f ? priceSlot(i ? f[10] : f[8], i ? f[11] : f[9]) : GHOST;
    }
    var slot = ((FPROPS[id] || {})[key] || [])[i];
    return slot && slot[0] ? priceSlot(slot[0], slot[1]) : GHOST;
  }
  /* See more: the fight's own odds sheet, every pane in one scroll, the
     card's four lines on top as THE FIGHT, our answer under every market and
     each market we expect marked with a green corner tab and a target on a
     tinted row. Never gold: gold is a placed price. */
  window.seeMore = function (p, card) { seeMore(p, card); };
  function seeMore(p, card) {
    var btn = card.querySelector(".gmorebtn");
    if (!btn) return;
    btn.click();
    var dlg = btn._sheet || (btn.nextElementSibling && btn.nextElementSibling.tagName === "DIALOG" ? btn.nextElementSibling : null);
    var scroll = dlg && dlg.querySelector(".sheet__scroll");
    if (!scroll) return;
    var id = card.dataset.bout, flip = card.dataset.flip === "1", sides = p.sides || [];
    var col = function (i) { return flip ? 1 - i : i; };
    var expect = p.expect || [];
    var M = p.markets || {};
    /* THE FIGHT: ML, KO, SUB, DEC, each man in his own column as the card shows him */
    var lab = function (mk, t) {
      return '<span class="mktlab"><span class="mktmk">' + (mk ? '<svg aria-hidden="true"><use href="#' + mk + '"/></svg>' : "") + "</span>" + t + "</span>";
    };
    var disp = flip ? [sides[1], sides[0]] : [sides[0], sides[1]];
    var fight = '<div class="xpfight"><div class="xphd">THE FIGHT</div><div class="mkt">' +
      '<div class="mktrow mktrow--head"><span>' + pkEsc(lastName(disp[0])) + "</span><span></span><span>" + pkEsc(lastName(disp[1])) + "</span></div>" +
      [["ml", "", "MONEYLINE"], ["ko", "mko", "BY KO/TKO"], ["sub", "msub", "BY SUB"], ["dec", "mdec", "BY DEC"]].map(function (r) {
        return '<div class="mktrow" data-mkt="' + r[0] + '">' + pkPrice(id, r[0], col(0)) + lab(r[1], r[2]) + pkPrice(id, r[0], col(1)) + "</div>";
      }).join("") + "</div></div>";
    var tabs = scroll.querySelector(".mtabs");
    var leg = '<div class="xpleg"><span class="xpf">' + PK_TARGET + "</span><span>What we expect. Every market carries our answer, its chance and how often reads like it hit.</span></div>";
    if (tabs) tabs.insertAdjacentHTML("beforebegin", leg + fight); else scroll.insertAdjacentHTML("afterbegin", leg + fight);
    scroll.classList.add("xpall");
    scroll.querySelectorAll(".tpane").forEach(function (pn) {
      pn.classList.remove("off");
      pn.insertAdjacentHTML("afterbegin", '<div class="xphd">' + pkEsc(pn.dataset.tab) + "</div>");
    });
    var flag = function (el) {
      if (!el) return;
      el.classList.add("xphost");
      el.insertAdjacentHTML("beforeend", '<span class="xpf" aria-label="We expect this">' + PK_TARGET + "</span>");
    };
    scroll.querySelectorAll(".mktrow[data-mkt], .fs5cell[data-mkt]").forEach(function (el) {
      var k = el.dataset.mkt, m = M[k];
      if (!m || !m.length) return;
      var cell = el.classList.contains("fs5cell");
      var txt, x, hit = false, side = -1;
      if (m.length === 2) {
        var y = m[0].ans === "yes" ? 0 : (m[1].ans === "yes" ? 1 : -1);
        if (y >= 0) { x = m[y]; txt = lastName(sides[y]) + " <b>" + x.p + "%</b>"; side = y; hit = expect.indexOf(k + ":" + y) >= 0; }
        else { x = m[0].p >= m[1].p ? m[0] : m[1]; txt = "NO <b>" + Math.max(0, 100 - m[0].p - m[1].p) + "%</b>"; }
      } else {
        x = m[0];
        txt = x.ans === "yes" ? "YES <b>" + x.p + "%</b>" : "NO <b>" + (100 - x.p) + "%</b>";
        hit = x.ans === "yes" && expect.indexOf(k) >= 0;
      }
      var a = document.createElement("span");
      a.className = "ans" + (hit ? " yes" : "");
      a.innerHTML = txt + (x.won != null ? ' <s>HIT ' + x.won + "%</s>" : "");
      if (cell) { var ii = el.querySelector("i"); if (ii) ii.insertAdjacentElement("afterend", a); }
      else { var lb = el.querySelector(".mktlab"); if (lb) lb.appendChild(a); }
      if (!hit) return;
      el.classList.add("xprow");
      var ps = el.querySelectorAll(":scope > button.price, :scope > .price, :scope > .ghost");
      if (cell || ps.length < 2) flag(ps[ps.length - 1]);
      else flag(ps[col(side)]);
    });
    /* put the sheet back as it was when it closes, for an open off the arrow */
    if (dlg && !dlg._xpWired) {
      dlg._xpWired = true;
      dlg.addEventListener("close", function () {
        var sc = dlg.querySelector(".sheet__scroll");
        if (!sc || !sc.classList.contains("xpall")) return;
        sc.classList.remove("xpall");
        sc.querySelectorAll(".xpfight, .xpleg, .xphd, .ans, .xpf").forEach(function (n) { n.remove(); });
        sc.querySelectorAll(".xprow, .xphost").forEach(function (n) { n.classList.remove("xprow", "xphost"); });
        sc.querySelectorAll(".tpane").forEach(function (pn, i) { pn.classList.toggle("off", i > 0); });
        sc.querySelectorAll(".mtab").forEach(function (tb, i) { tb.classList.toggle("on", i === 0); });
      });
    }
  }
  /* the rewind and the live badge are built after the first paint, so the
     trend is sent to the back again once they exist */
  function orderTop(card) {
    var top = card && card.querySelector(".gtop");
    if (!top) return;
    var b = top.querySelector(".gtrend");
    if (!b) return;
    /* while it is on, the LIVE badge stands in the row immediately to the
       trend's left -- play, LIVE, trend -- rather than under the score where
       it was built (Jose, Sep 22, 2026: "for MMA and live, add a live icon
       next to the left side of the trend"). It is the same badge moved, not a
       second one, so nothing has to keep two in step. */
    /* and nothing that is over wears it, wherever it got to */
    if (card.classList.contains("done") || card.dataset.settledBout === "1" ||
        card.dataset.settled === "1") {
      card.querySelectorAll(".glive").forEach(function (x) { x.remove(); });
    }
    /* one badge only: every live refresh builds a new one under the clock,
       and the one already lifted into the top row was left there, so a game
       wore two (Jose, Sep 25, 2026: "why am I getting two live icons") */
    var all = [].slice.call(card.querySelectorAll(".glive"));
    var fresh = all.filter(function (x) { return x.parentNode !== top; })[0];
    all.forEach(function (x) { if (x.parentNode === top && fresh) x.remove(); });
    all.filter(function (x) { return x.parentNode === top; }).slice(1).forEach(function (x) { x.remove(); });
    var lit = fresh || card.querySelector(".glive");
    if (lit && lit.parentNode !== top) {
      lit.style.margin = "0";
      top.insertBefore(lit, b);
    }
    if (b !== top.lastElementChild) top.appendChild(b);
    /* the play mark first, LIVE in the middle, the trend last
       (Jose, Sep 25, 2026: "play button then live then trend") */
    var pw = card.querySelector(".gwatch");
    if (card.classList.contains("gcard--bout") && pw && pw.parentNode !== top) {
      top.insertBefore(pw, top.querySelector(":scope > .glive") || b);
    }
    var pbar = top.querySelector(":scope > .glivebar");
    var badge = top.querySelector(":scope > .glive");
    if (pbar && badge && pbar.nextElementSibling !== badge) top.insertBefore(pbar, badge);
  }
  window.orderTop = orderTop;

  /* Hiding touches the one card: it leaves its row for the shelf and the
     rest of the board stays exactly where it is. Redrawing the whole board
     for it made the page jump under him (Jose, Sep 28, 2026: "it's rebuilding
     it every time I hide something"). Bringing one back, or the first hide
     of the day when there is no shelf yet, still needs the board drawn --
     and then whatever he was looking at is put back on the same spot. */
  function flipHide(card, id) {
    var hiding = !(hid[id] || card.closest(".hidebox"));
    if (hiding) hid[id] = 1; else delete hid[id];
    if (card.dataset.lg === "college-football" && cfbStarred()) {
      cfbStar(id, !hiding);
      if (!hiding) { var y0 = window.scrollY; saveHidden(); render(); window.scrollTo(0, y0); return; }
    }
    saveHidden();
    var box = BOARD.querySelector(".hidebox"), label = BOARD.querySelector(".hidebar span");
    var row = card.closest(".caro, .bill"), slot = card.closest(".board");
    if (hiding && box && label && row && slot && !card.closest(".hidebox")) {
      card.style.opacity = "";
      box.appendChild(card);
      if (!row.querySelector(".gcard")) slot.remove();
      var n = parseInt(String(label.textContent).replace(/\D+/g, ""), 10) || 0;
      label.textContent = "Hidden \u00B7 " + (n + 1);
      return;
    }
    var ref = null, top = 0;
    [].some.call(BOARD.querySelectorAll(".gcard"), function (c) {
      if (c === card || c.closest(".hidebox")) return false;
      var r = c.getBoundingClientRect();
      if (!r.height || r.top < 0) return false;
      ref = c; top = r.top; return true;
    });
    var y = window.scrollY;
    render();
    if (ref && ref.isConnected && ref.getBoundingClientRect().height) window.scrollBy(0, ref.getBoundingClientRect().top - top);
    else window.scrollTo(0, y);
  }

  /* Hold, then swipe left to hide -- the Fanatics betslip's delete. A finger
     that holds still on a card for HOLD_MS lifts it; only then does a drag
     left slide the card off a red square, and letting go past HOLD_GO of its
     width hides it through flipHide, the one door hiding has. Any
     travel before the lift is a plain swipe and is left alone, so rows and
     days still swipe exactly as before (Jose, Dec 16, 2026). On the shelf
     the same gesture brings a card back. One listener set for every card,
     whatever the league. */
  var HOLD_MS = 350, HOLD_SLOP = 8, HOLD_GO = 0.4;
  var HOLD_NOT = ".fturf, .fslots, .pickghost, dialog, .slipbar, .drvg, .cashfab, .cashsheet, " +
                 "#qsearch, input, textarea, .cliprow, .gamerow, #clipstory, #clipshow, #pbsheet, " +
                 /* a price is held in pick mode to drag it onto a tray, and
                    an NBA name has its own hold (the room's wheel): the
                    card's hold never starts on them */
                 ".gcard button.price, .gcard--nba .h2hnm, .nfswipe .h2hnm, .nfnm, .nbasel";
  var BIN_HIDE = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" fill="none" ' +
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M4 7h16"/><path d="M9.5 7V4.8h5V7"/><path d="M6.2 7l.9 12.2a1.6 1.6 0 0 0 1.6 1.5h6.6a1.6 1.6 0 0 0 1.6-1.5L17.8 7"/>' +
    '<path d="M10 11v6M14 11v6"/></svg>';
  var BIN_SHOW = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" fill="none" ' +
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  (function holdSwipe() {
    var H = null, mute = 0;
    /* every card, every sport, before, during and after -- the hold is the
       only way to hide now. In pick mode the card holds as well; only its
       prices do not, because a price held there is dragged onto a parlay
       tray (HOLD_NOT) */
    function holdable(card) {
      return !!card && !!idOf(card);
    }
    /* Hold a man's face and lift without sliding: his season. The same hold
       slid left hides the card -- one hold, and what the finger does next
       decides (Jose, Dec 16, 2026). The face's own section only, as the
       old face holds had it: not the strip above it, not the name and price
       under it. Returns the opener, or null when the finger is not on a face. */
    function faceAt(card, x, y) {
      var under = document.elementsFromPoint ? document.elementsFromPoint(x, y) : [];
      var inFace = function (el, lo, hi) {
        var r = el.getBoundingClientRect(), fy = (y - r.top) / (r.height || 1);
        return fy >= lo && fy <= hi;
      };
      var pick = function (sel) {
        return under.filter(function (el) { return el.matches && el.matches(sel) && card.contains(el); })[0] || null;
      };
      /* a passer's picture, a fighter's, or a side of a carousel: the page of
         the man on show there, whatever the sport (swPage) */
      var el = pick("img.qbface, img.ffab, .nbacar"), car = el && el.matches(".nbacar");
      if (!el || !window.swPage || !inFace(el, car ? 0.12 : 0.17, car ? 0.8 : 0.78)) return null;
      var c0 = card.getBoundingClientRect(), r0 = el.getBoundingClientRect();
      return window.swPage(card, (el.closest(".gside--l") ? "l" : el.closest(".gside--r") ? "r" : r0.left + r0.width / 2 < c0.left + c0.width / 2 ? "l" : "r"));
    }
    /* the mouse's hold on a face: the same ask, the same page */
    var M = null, held = false;
    function mouseOff() { if (M) { clearTimeout(M.t); M = null; } }
    addEventListener("pointerdown", function (e) {
      held = false; mouseOff();
      if (!e.isPrimary || e.pointerType !== "mouse" || (window.boardLocked && window.boardLocked())) return;
      var card = e.target.closest && e.target.closest(".gcard"), tg = e.target;
      var open = card && !tg.closest(HOLD_NOT) && faceAt(card, e.clientX, e.clientY);
      if (!open) return;
      M = { x: e.clientX, y: e.clientY, t: setTimeout(function () {
        M = null; held = true;
        /* the swipe that began under it is told the pointer went away */
        try { tg.dispatchEvent(new PointerEvent("pointercancel", { bubbles: true, pointerType: "mouse", isPrimary: true })); } catch (er) {}
        open();
      }, 450) };
    }, true);
    addEventListener("pointermove", function (e) {
      if (M && (Math.abs(e.clientX - M.x) > 10 || Math.abs(e.clientY - M.y) > 10)) mouseOff();
    }, true);
    ["pointerup", "pointercancel"].forEach(function (k) { addEventListener(k, mouseOff, true); });
    addEventListener("click", function (e) { if (held) { held = false; e.preventDefault(); e.stopPropagation(); } }, true);
    /* armed, the finger is the hide's alone: the day pager and the NBA
       carousel read this and stand still (Jose, Dec 16, 2026: a hold-swipe
       moved the page, the faces and the card all at once) */
    function own(on) {
      window.__holdArmed = !!on;
      document.documentElement.classList.toggle("holdarmed", !!on);
    }
    function drop() {
      if (!H) return;
      clearTimeout(H.t);
      if (H.armed) { mute = Date.now() + 450; own(false); }
      if (H.bin) H.bin.remove();
      H.card.classList.remove("gcard--lift", "gcard--sliding", "gcard--snap");
      H.card.style.transform = ""; H.card.style.zIndex = "";
      H = null;
    }
    function lift() {
      if (!H || !H.card.isConnected) { drop(); return; }
      H.armed = true;
      own(true);
      mute = Infinity;                          /* no tap fires out of a hold */
      /* whatever began under the finger on pointerdown -- the carousel's
         hold for his games -- is told the
         pointer went away, so nothing else fires or moves out of this hold */
      try {
        if (H.tg && H.tg.isConnected)
          H.tg.dispatchEvent(new PointerEvent("pointercancel", { bubbles: true, pointerType: "touch", isPrimary: true }));
      } catch (e) {}
      H.w = H.card.getBoundingClientRect().width || 1;
      H.card.classList.add("gcard--lift");
      H.card.style.zIndex = "8";
      try { if (navigator.vibrate) navigator.vibrate(8); } catch (e) {}
    }
    function paint() {
      var c = H.card, d = H.dx;
      c.style.transform = "translateX(" + d + "px) scale(1.02)";
      var r = c.getBoundingClientRect(), gap = Math.max(0, -d - 8);
      if (!H.bin) {
        H.bin = document.createElement("div");
        H.bin.className = "holdbin" + (H.back ? " holdbin--show" : "");
        H.bin.innerHTML = '<span class="holdbin-k">' + (H.back ? BIN_SHOW : BIN_HIDE) +
                          '<b>' + (H.back ? "SHOW" : "HIDE") + '</b></span>';
        document.body.appendChild(H.bin);
      }
      var s = H.bin.style, right = H.r0.right;
      s.top = r.top + "px"; s.height = r.height + "px";
      s.left = (right - gap) + "px"; s.width = gap + "px";
      H.bin.classList.toggle("holdbin--go", -d >= H.w * HOLD_GO);
    }
    addEventListener("touchstart", function (e) {
      drop();
      /* nothing on the board is held while a sheet is up over it */
      if (e.touches.length !== 1 || (window.boardLocked && window.boardLocked())) return;
      var card = e.target.closest && e.target.closest(".gcard");
      if (!holdable(card) || e.target.closest(HOLD_NOT)) return;
      var t = e.touches[0];
      H = { card: card, tg: e.target, x0: t.clientX, y0: t.clientY, dx: 0, far: 0, armed: false, bin: null,
            face: faceAt(card, t.clientX, t.clientY),
            back: !!(hid[idOf(card)] || card.closest(".hidebox")) };
      H.t = setTimeout(lift, HOLD_MS);
    }, { capture: true, passive: true });
    addEventListener("touchmove", function (e) {
      if (!H) return;
      var t = e.touches[0], mx = t.clientX - H.x0, my = t.clientY - H.y0;
      if (!H.armed) {
        /* moved before the lift: a plain swipe or scroll, never a hide */
        if (Math.abs(mx) > HOLD_SLOP || Math.abs(my) > HOLD_SLOP) drop();
        return;
      }
      /* armed: nothing under this listener hears the move -- not the day
         pager, not a carousel, not the pull-down */
      if (e.cancelable) e.preventDefault();
      e.stopImmediatePropagation();
      H.far = Math.max(H.far, Math.abs(mx), Math.abs(my));
      if (!H.r0) { H.r0 = H.card.getBoundingClientRect(); H.card.classList.add("gcard--sliding"); }
      H.dx = Math.min(0, mx);
      paint();
    }, { capture: true, passive: false });
    function letGo(e) {
      if (!H) return;
      if (!H.armed) { drop(); return; }
      if (e.cancelable) e.preventDefault();
      e.stopImmediatePropagation();
      own(false);
      mute = Date.now() + 450;
      var h = H, go = e.type === "touchend" && -h.dx >= h.w * HOLD_GO;
      /* lifted where it was held, on a face: that man's season */
      var open = e.type === "touchend" && !go && h.far <= HOLD_SLOP && h.face;
      H = null;
      clearTimeout(h.t);
      var c = h.card;
      c.classList.remove("gcard--sliding");
      c.classList.add("gcard--snap");
      c.style.transform = go ? "translateX(" + (-h.w - 24) + "px)" : "";
      if (h.bin) {
        h.bin.style.transition = "left .18s ease, width .18s ease";
        if (go) { h.bin.style.left = (h.r0.left) + "px"; h.bin.style.width = h.w + "px"; }
        else { h.bin.style.left = h.r0.right + "px"; h.bin.style.width = "0px"; }
      }
      setTimeout(function () {
        if (h.bin) h.bin.remove();
        c.classList.remove("gcard--lift", "gcard--snap");
        c.style.transform = ""; c.style.zIndex = "";
        if (go) flipHide(c, idOf(c));
      }, 190);
      if (open) { try { if (navigator.vibrate) navigator.vibrate(8); } catch (er) {} open(); }
    }
    addEventListener("touchend", letGo, { capture: true, passive: false });
    addEventListener("touchcancel", letGo, { capture: true, passive: false });
    /* pointer events run beside the touch ones (the NBA faces swipe on
       them): while armed, no pointer move reaches anything either */
    addEventListener("pointermove", function (e) {
      if (H && H.armed && e.pointerType !== "mouse") e.stopImmediatePropagation();
    }, true);
    /* Android's long-press menu, and the tap a hold would otherwise end in */
    addEventListener("contextmenu", function (e) {
      if (H || Date.now() < mute) { if (e.target.closest && e.target.closest(".gcard")) e.preventDefault(); }
    }, true);
    addEventListener("click", function (e) {
      if (H && H.armed || Date.now() < mute) { e.preventDefault(); e.stopPropagation(); }
    }, true);
    addEventListener("scroll", function () { if (H && !H.armed) drop(); }, { capture: true, passive: true });
  })();

  /* A row is rebuilt from scratch whenever anything changes, which used to
     throw away how far along it had been swiped -- hide the third card and
     the row snapped back to the first. The offsets are kept by the row's own
     heading and put back once the new row is standing. */
  var scrolled = {};
  function rowKey(row) {
    var board = row.parentElement;
    var head = board && board.querySelector(".slot-h");
    var day = board && board.previousElementSibling;
    return ((day && day.classList.contains("dayhead") ? day.textContent : "") +
            "|" + (head ? head.textContent : ""));
  }
  /* a row says when it is being swiped. A scroll on an element does not
     bubble and the capture listener on the document proved unreliable here,
     so each row is asked directly as it is built (Jose, Sep 19, 2026) */
  function watchRow(row) {
    if (!row || row.dataset.watched) return;
    row.dataset.watched = "1";
    row.addEventListener("scroll", function () { LASTTOUCH = Date.now(); }, {passive: true});
  }
  function rememberScroll() {
    BOARD.querySelectorAll(".caro").forEach(function (row) {
      /* every position, nought as well. Only a row swiped away from its first
         card used to be written down, so swiping back to the first left the
         old place on file and the next rebuild put him there: he was watching
         Georgia and the row handed him Carolina, three cards along
         (Jose, Sep 19, 2026) */
      if (row.clientWidth) scrolled[rowKey(row)] = row.scrollLeft;
    });
  }
  function restoreScroll() {
    BOARD.querySelectorAll(".caro").forEach(function (row) {
      watchRow(row);
      var was = scrolled[rowKey(row)];
      if (was !== undefined) row.scrollLeft = was;
    });
  }
  /* ---- the board's rows are kept ----
     He is on the page while it is drawn again, so a drawing touches only what
     differs (Dec 27, 2026: "he is upset that the page rebuilds and flashes").
     Every row -- a kickoff, a fight card, the hidden shelf -- is made once and
     kept under its name (SLOTS). build() works out the list first and then
     seats it: a row or a card already in its place is not touched, one that
     is new, gone or moved is. A row that leaves the board is put by whole,
     its cards still in it, so TODAY and a league page hand the same rows back
     and forth. */
  var SLOTS = {};
  /* children in this order, moving as few of them as can be */
  function place(host, want) {
    for (var i = 0; i < want.length; i++) {
      var at = host.children[i];
      if (at === want[i]) continue;
      /* one that has gone to the back leaves, rather than all the rest moving up */
      if (at && host.children[i + 1] === want[i] && want.indexOf(at) >= 0) { host.appendChild(at); continue; }
      host.insertBefore(want[i], at || null);
    }
  }
  function putBy(el) {
    if (el.dataset && el.dataset.key && SLOTS[el.dataset.key] === el) { el.hidden = true; POOL.appendChild(el); return; }
    if (el.classList && el.classList.contains("gcard")) { if (el.dataset.pooled) { POOL.appendChild(el); return; } }
    else if (el.querySelectorAll) el.querySelectorAll(".gcard").forEach(function (c) { if (c.dataset.pooled) POOL.appendChild(c); });
    el.remove();
  }
  /* the row kept under a name, or a new one. The board itself takes a row from
     wherever it stands; a pane drawn beside it takes only one put by */
  function keptRow(key, make) {
    var el = SLOTS[key], up = el && el.parentNode;
    if (!el || (up && up !== BOARD && up !== POOL && BOARD !== MAINBOARD)) {
      var free = !el;
      el = make();
      if (free) { el.dataset.key = key; SLOTS[key] = el; }
    }
    el.hidden = false;
    return el;
  }
  /* what is still waiting to be built for a board belongs to its last drawing */
  function newTurn(root) {
    if (root._watch) { root._watch.disconnect(); root._watch = null; }
    return (root._turn = (root._turn || 0) + 1);
  }
  function emptyBoard(root) {
    newTurn(root);
    [].slice.call(root.childNodes).forEach(putBy);
  }
  function clearBoard() {
    document.documentElement.classList.remove("clipsview");
    rememberScroll();
    emptyBoard(BOARD);
  }

  function lockOne(card) {
    if (!card.dataset.kick || Date.now() < Date.parse(card.dataset.kick)) return;
    card.classList.add("locked");
    card.querySelectorAll("button.price").forEach(function (b) {
      shutPrice(b);
      b.classList.remove("on");
    });
  }

  /* Every card the page draws is kept and handed back next time it is asked
     for. It used to be drawn fresh from its own HTML on every render, which
     threw away everything the settler had written -- the score, the FINAL,
     the class that says it is over -- so after each tab change the board knew
     nothing until the reads came back, and the order could not be right until
     they did (Jose, Sep 20, 2026: "it needs to be instant... if it has a
     FINAL badge it should not be above a live"). */
  var MADE = {};
  function nodeFor(id, html) {
    if (STATIC[id]) return STATIC[id];
    if (MADE[id]) return MADE[id];
    var box = document.createElement("div");
    box.innerHTML = html;
    var card = box.firstElementChild;
    MADE[id] = card;
    card.dataset.pooled = "1";
    card.querySelectorAll(".gmorebtn").forEach(function (b) {
      b.addEventListener("click", function () {
        var sheet = b._sheet || (b._sheet = b.nextElementSibling && b.nextElementSibling.tagName === "DIALOG" ? b.nextElementSibling : null) || b.nextElementSibling;
        /* whose sheet this is, taken off the card it hangs on */
        var own = cardOf(b);
        if (own && own.dataset.bout) {
          FS_BOUT = own.dataset.bout;
          /* The rows are written once, when the card is built, so a price
             landing after that never reaches them: the numbers in memory were
             right while the panel still showed what it was made with. They are
             written again on every open, off whatever the page holds now.
             And where the card was re-ordered to the promotion's own naming,
             the two columns and the prices under them follow it
             (Jose, Sep 22, 2026: "are you changing it in the modal?"). */
          var row = null;
          for (var i = 0; i < FIGHTS.length; i++) {
            if (String(FIGHTS[i][1]) === own.dataset.bout) { row = FIGHTS[i]; break; }
          }
          FS_FLIP = own.dataset.flip === "1";
          if (row && FS_FLIP) {
            row = row.slice();
            var sw = function (a, bi) { var t = row[a]; row[a] = row[bi]; row[bi] = t; };
            sw(3, 5); sw(4, 6); sw(8, 10); sw(9, 11); sw(12, 13);
          }
          var scroll = sheet && sheet.querySelector(".sheet__scroll");
          if (row && scroll) {
            var hits = scroll.querySelector(".hits");
            scroll.innerHTML = "";
            if (hits) scroll.appendChild(hits);
            scroll.insertAdjacentHTML("beforeend", fightSheet(row));
            if (typeof markSaved === "function") markSaved(scroll);
            if (typeof seatSheetWant === "function") seatSheetWant(scroll, own);
            if (own._paid && typeof paidMethods === "function") {
              paidMethods(own, own._paid[0], own._paid[1], own._paid[2], own._paid[3]);
            }
          }
        }
        if (own && window.swSheet) window.swSheet(own, true);
        if (sheet && sheet.tagName === "DIALOG") openSheet(sheet);
      });
    });
    return card;
  }

  /* ---- building a view ----
     An item is [league, id, kickoff, how to draw it if we have no card].
     They are grouped league, then day, then kickoff. */
  function head(cls, html) {
    var h = document.createElement("div");
    h.className = cls;
    h.innerHTML = html;
    return h;
  }

  var LEAGUE_MARK = {
    "nfl": '<img src="ico/nfl-shield.png" alt=""> NFL',
    "college-football": '<img src="ico/cfp-new.png" alt=""> CFB',
    "mma": '<img src="ico/octagon-2.svg" alt=""> UFC',
    "nba": '<img src="ico/nba.png?v=3" alt=""> NBA'
  };

  function build(all, showLeague) {
    var root = BOARD, turn = newTurn(root), plan = [], byKey = {};
    document.documentElement.classList.remove("clipsview");
    rememberScroll();
    var drawn = 0, later = [], slotN = 0;
    /* a folded card is off screen, so the watcher below never fires for it and
       its fights are never built. Opening one builds them then and there
       (Jose, Sep 18, 2026) */
    var flush = function (row) {
      /* a pair already built is skipped, and marked before it is built rather
         than after: three paths build these -- opening a row, scrolling one
         into view, and the idle pass that fills folded bills -- and each one
         made a fresh card, so the same bout was drawn twice in one row
         (Jose, Sep 19, 2026, two Menifield cards under one 9:15 PM) */
      later.filter(function (pair) { return pair[0] === row && !pair[2]; })
           .forEach(function (pair) { pair[2] = 1; pair[1](); });
      later = later.filter(function (pair) { return !pair[2]; });
    };
    var items = [], away = [], now = Date.now();
    /* A game you put away stays away while it is on: it was hidden because it
       is a blowout or a card you are not following, and having it walk back
       onto the board at kickoff is the opposite of what the eye is for. The
       whole day's marks are cleared at once, when the last game and the last
       bout are finished -- not at midnight, because a late kick and a main
       event are still running then. Football is done four hours after
       kickoff, a fight card eight hours after the first bell, which is the
       reach the fight refresh already uses (Jose, Sep 19, 2026). */
    /* Eight hours was the reach of a whole fight card, from the first bell.
       Every item here is one bout with its own start time, though, so it was
       holding a bout that finished at nine o'clock at the top of the day
       until five in the morning. A bout is twenty-five minutes at the most;
       two hours covers a delayed one and nothing longer. */
    var reach = function (it) { return it[0] === "mma" ? 2 * 3600000 : 4 * 3600000; };
    /* A thing is over when it says it is over. The clock was the only test,
       so six fights that had all finished sat in the shelf waiting out eight
       hours from the first bell (Jose, Sep 20, 2026: "why are these still in
       hidden, the others are over"). The cards mark themselves done as they
       settle, and OVER remembers which -- the clock is only the fallback for
       something we have never had a card for. */
    /* Over, in order of what we actually know: the card itself if we have
       drawn one, then what has finished on this device, then the clock. The
       card is read first because it is the thing he is looking at -- a row of
       FINAL badges can never sit above a live one again. */
    var finished = function (it) {
      var card = STATIC[it[1]] || MADE[it[1]];
      if (card) return card.classList.contains("done");
      if (OVER[String(it[1])]) return true;
      var off = Date.parse(it[2]);
      return !!off && now >= off + reach(it);
    };
    var dayOver = all.length > 0 && all.every(finished);
    all.forEach(function (it) {
      /* A card that has finished comes back out and takes its place in the
         order, on its own. Waiting for the whole list to be over never fired
         on the UFC tab, where the list is a month and there are always fights
         still to come (Jose, Sep 20, 2026: "they get placed back in the order
         of events"). */
      /* a college game that is over stays where it is: the star decides
         what is to come, not what has been played (Jose, Oct 3, 2026: Notre
         Dame "jumps above the Thursday and Friday games") */
      /* Hidden stays hidden through the final too. A hidden card that
         finished came back out and its mark was deleted, so Alabama (never
         starred) and a boxing bill he had put away landed back on the board
         with FINAL on them (Jose, Nov 14, 2026: "I didn't have Alabama up
         there nor did I have any boxing"). The marks all clear together once
         the whole day is over -- dayOver -- and not one by one. */
      var put = (hid[it[1]] || cfbOff(it)) && !dayOver;
      if (hid[it[1]] && !put) { delete hid[it[1]]; saveHidden(); }
      (put ? away : items).push(it);
    });
    /* the day runs in clock order across the leagues; the league mark is
       written wherever the league changes (Jose, Sep 16, 2026: "why is 7:30
       after 8:15") */
    /* on the UFC tab a card is one block at its first bell. On the day page
       every bout takes its own line at its own clock, among the kickoffs,
       the way a game does (Jose, Sep 18, 2026: "on the day page we don't
       need the UFC all in the same drop down") */
    var firstBell = {};
    items.forEach(function (it) {
      if (it[0] !== "mma") return;
      var k = it[4] || "Fight card", t = Date.parse(it[2]);
      if (!firstBell[k] || t < firstBell[k]) firstBell[k] = t;
    });
    var when = function (it) {
      return it[0] === "mma" && !showLeague ? firstBell[it[4] || "Fight card"] : Date.parse(it[2]);
    };
    /* ---- the order ----
       Whatever is still to come or on now leads, in clock order. Whatever is
       over follows, in clock order behind it. So the one being played sits at
       the top, and the moment it is over the next one takes its place and it
       goes to the back -- and when the last of them is over the two groups
       are one group and the list reads straight through by time.

       This is worked out from the list, here, before a single card is drawn.
       It used to be worked out from the cards after they had loaded, so the
       board he was handed was in plain clock order and then jumped under him
       (Jose, Sep 20, 2026: "it should not need to load... I see it jump from
       the original first event to the 5th"). The same rule runs on every
       tab and over both lists -- the day, the NFL week, the college week,
       the fight card, and the shelf under each. */
    var byOrder = function (a, b) {
      var fa = finished(a) ? 1 : 0, fb = finished(b) ? 1 : 0;
      if (fa !== fb) return fa - fb;
      var d = when(a) - when(b);
      if (d) return d;
      if (a[0] === "mma" && b[0] === "mma") {
        d = Date.parse(a[2]) - Date.parse(b[2]);
        if (d) return d;
      }
      var o = ["nfl", "college-football", "mma"];
      return o.indexOf(a[0]) - o.indexOf(b[0]);
    };
    items.sort(byOrder);
    /* a fight card is dated by its first bell: the bouts after midnight
       Eastern split UFC 332 into a 10/3 row and a 10/4 row (Jose, Sep 28, 2026) */
    var dateOf = function (it) {
      var at = it[0] === "mma" && !showLeague && firstBell[it[4] || "Fight card"]
        ? new Date(firstBell[it[4] || "Fight card"]).toISOString() : it[2];
      return etParts(at);
    };
    items.forEach(function (it) {
      var p = etParts(it[2]), pd = dateOf(it), key = pd.day + " " + pd.date;
      /* the league rides the clock now -- "CFB 7:30 PM" on one line, on every
         slot, rather than a heading of its own above them (Jose, Sep 17, 2026).
         No date heading: the rail names the day, and one under each league
         read as a repeat (Jose, Sep 16, 2026) */
      /* A fight card is one bill, in fight order -- it gets the event's name
         and no clock rows, because every fight already carries its own. */
      var slot = it[0] === "mma" && !showLeague ? (it[4] || "Fight card") : p.time;
      /* the same kickoff can stand in both groups -- one game of the 3:30s
         over, another still on -- so the row is keyed by the group as well as
         the clock, and the two never merge */
      var fin = finished(it);
      /* A bill is one row whatever state its bouts are in. Keying on finished
         as well as the clock is right for football -- one of the 3:30s over,
         another still on -- but it cut a fight card in two: the board showed
         DWCS S10 Wk 7 twice, once with the fights to come and once saying
         FINAL, with three still to happen (Jose, Sep 22, 2026: "it needs to be
         within its own drop-down"). The bill's own row says FINAL only when
         every bout on it is done, which the rule further down already works
         out, and a finished bout goes to the back of the row it is in. */
      var bill = it[0] === "mma" && !showLeague;
      /* one row a name: a bout that sorted away from its brothers joins the row
         it belongs to rather than starting a second DWCS S10 Wk 7 (Jose,
         Sep 22, 2026: "I shouldn't have two of the same events") */
      var name = [bill ? "bill" : "", it[0], key, slot, !bill && fin ? 1 : 0].join("|"), g = byKey[name];
      if (!g) {
        g = byKey[name] = { key: name, items: [], lg: it[0], kick: it[2] || "", ord: slotN++, fin: fin && !bill };
        plan.push(g);
        var isCard = it[0] === "mma";
        /* how long after its clock this row cannot still be running. One bout
           on the day page is its own row, so it is the bout's two hours; a
           whole bill on the UFC tab is one row at its first bell, so it is
           the card's eight. Written here because this is the only place that
           knows which of the two it is -- worked out again further down, it
           was got wrong, and the second guess turned off the marks the first
           had just put on. */
        g.far = isCard && !showLeague ? 8 * 3600000 : reach(it);
        /* on the day page a fight card's line is the game's line -- icon,
           UFC, day, clock -- and the bill opens open (Jose, Sep 18, 2026:
           "icon UFC SAT 9/19 then time"). On the UFC tab it is what it was:
           the mark alone, day, date, the bill's name, folded until opened. */
        var onDay = showLeague;
        var mk = LEAGUE_MARK[it[0]] || "";
        /* a Zuffa card is boxing, not the UFC: the glove and BOXING
           (Jose, Sep 26, 2026) */
        if (isCard && /^zb-/.test(String(it[1] || ""))) mk = '<img src="ico/boxing-b365.svg" alt=""> BOXING';
        /* on the UFC tab the tab itself says which sport it is, so the row
           carries no mark at all (Jose, Sep 19, 2026) */
        if (isCard && !onDay) mk = "";
        var line = (mk ? '<span class="slotlg">' + mk + "</span>" : "") +
          (isCard && !onDay
            /* the date alone: a month of evenings does not need the
               weekday said twice (Jose, Sep 19, 2026) */
            ? '<span class="slotdate">' + pd.date + '</span>' +
              '<span class="slotev">' + slot + '</span>'
            : '<span class="slotday">' + p.day.toUpperCase() + " " + p.date + "</span>" +
              (isCard ? p.time : slot)) +
          /* every row can say FINAL, not only a fight card's. It shows only
             on a row that is over -- the rule is on .board.done -- and it is
             what tells a seated row apart from the one it came from */
          '<span class="slotfin">FINAL</span>' +
          "" +
          (isCard && !onDay
            ? '<svg class="slotmore" viewBox="0 0 24 24" aria-hidden="true">' +
              '<polygon points="4,9 12,17 20,9" fill="currentColor"/></svg>' : "");
        g.line = line; g.card = isCard; g.fold = isCard && !onDay;
      }
      g.items.push(it);
    });
    /* over, the way sinkDone reads it: long enough ago, or every game in it.
       Rows over with one heading are one row, and they go behind the rest */
    plan.forEach(function (g) {
      var k = Date.parse(g.kick);
      g.done = g.fin || (!!k && now > k + g.far) || g.items.every(finished);
    });
    var heads = {};
    plan = plan.filter(function (g) {
      if (!g.done || g.card) return true;
      var k = g.lg + "|" + g.line, had = heads[k];
      if (!had) { heads[k] = g; return true; }
      had.items = had.items.concat(g.items);
      return false;
    });
    var some = plan.some(function (g) { return !g.done; });
    plan.sort(function (a, b) {
      return (some ? (a.done ? 1 : 0) - (b.done ? 1 : 0) : 0) || (Date.parse(a.kick) || a.ord) - (Date.parse(b.kick) || b.ord) || a.ord - b.ord;
    });
    var dress = function (card) {
      paintSides(card);
      card.hidden = false;
      lockOne(card);
      seatEye(card);
      fightRec(card);
      nameUnder(card);
      cfbOnce(card);
    };
    var after = function (card) {
      /* a card built as it scrolls in wears his marks too: only the first
         ten were marked, so Missouri's placed ML came back plain (Oct 31, 2026) */
      if (window.markSaved) markSaved(card);
      /* a card built late used to wait for the next 30-second tick before it
         read its result; it reads it the moment it is on the page */
      if (card.dataset.espn && typeof refresh === "function") refresh(card);
      if (card.dataset.bout) { clearTimeout(window._fightTick); window._fightTick = setTimeout(refreshFights, 150); }
    };
    var none = function (text) {
      var n = root._none = root._none || head("wkempty", "");
      if (n.textContent !== text) n.textContent = text;
      return n;
    };
    var rows = [], want = plan.map(function (g) {
      var board = keptRow(g.key, function () {
        var b = document.createElement("div"), h = head("slot-h" + (g.card ? " slot-h--card" + (g.fold ? " slot-h--bill" : "") : ""), g.line);
        b._line = g.line;
        if (g.fold) {
          h.setAttribute("role", "button");
          h.setAttribute("tabindex", "0");
          h.addEventListener("click", function () {
            var open = b.classList.toggle("open");
            h.setAttribute("aria-expanded", open ? "true" : "false");
            if (open && b._flush) b._flush();
          });
          h.setAttribute("aria-expanded", "false");
        }
        b.appendChild(h);
        var r = document.createElement("div");
        r.className = g.card ? "bill" : "caro";
        b.appendChild(r);
        return b;
      });
      board.className = "board board--nfl" + (g.done ? " done" : "") + (board.classList.contains("open") ? " open" : "");
      if (board._line !== g.line) { board._line = g.line; board.firstElementChild.innerHTML = g.line; }
      board.dataset.ord = String(g.ord); board.dataset.kick = g.kick; board.dataset.lg = g.lg;
      /* how long after its clock this row cannot still be running (sinkDone) */
      board.dataset.far = String(g.far);
      delete board.dataset.overflow; delete board.dataset.of;
      var row = board.lastElementChild, seated = [], fresh = [];
      board._flush = function () { flush(row); };
      /* A college Saturday is ninety-odd games. Building them all before the
         first one is on screen costs about a second, so only the rows near the
         viewport are built and the rest fill in as they come into view. One
         already made is seated at once. */
      g.items.forEach(function (it, n) {
        var card = STATIC[it[1]] || MADE[it[1]];
        if (!card && drawn >= 10) {
          later.push([row, function () {
            if (root._turn !== turn) return;
            var c = nodeFor(it[1], it[3]), next = null;
            dress(c);
            for (var k = n + 1; k < g.items.length && !next; k++) {
              var o = STATIC[g.items[k][1]] || MADE[g.items[k][1]];
              if (o && o.parentNode === row) next = o;
            }
            row.insertBefore(c, next);
            after(c);
          }]);
          return;
        }
        drawn++;
        card = card || nodeFor(it[1], it[3]);
        if (card.parentNode !== row) { dress(card); fresh.push(card); }
        seated.push(card);
      });
      place(row, seated);
      fresh.forEach(after);
      rows.push([row, seated]);
      if (g.fold && board.classList.contains("open")) flush(row);
      return board;
    });
    if (!items.length && !away.length) {
      want.push(none(sport === "mma" ? "No bouts announced yet." : "Nothing on the board."));
    } else if (!items.length) want.push(none("Everything here is hidden."));
    if (away.length) want.push(putAway(away, byOrder, (showLeague ? "all" : sport + FIGHTKIND) + "|" + day, turn, dress, rows));
    /* the posters stay over the fights' own page (posterRow) */
    if (PCAR && PCAR.parentNode === root && sport === "mma") want.unshift(PCAR);
    place(root, want);
    [].slice.call(root.childNodes, want.length).forEach(putBy);
    /* a card its row no longer asks for goes to the pool */
    rows.forEach(function (r) { [].slice.call(r[0].children).forEach(function (c) { if (r[1].indexOf(c) < 0) putBy(c); }); });
    /* A folded bill is put away, not struck off -- the same rule as a hidden
       game. Its bouts were built only when he tapped the row open, so on the
       UFC tab a whole card carried no records, no results and no method: there
       was nothing on the page for the refresh to write into
       (Jose, Sep 19, 2026: "why aren't the UFC fighters updating on the UFC
       tab?"). They are built on the browser's idle moments now, one at a time,
       and the row stays folded until he opens it. */
    (function fillBills() {
      var idle = function (fn) {
        if (window.requestIdleCallback) window.requestIdleCallback(fn, {timeout: 400});
        else window.setTimeout(fn, 24);
      };
      var step = function () {
        var pair = null;
        for (var i = 0; i < later.length; i++) {
          if (later[i][0] && later[i][0].classList &&
              later[i][0].classList.contains("bill") && !later[i][2]) { pair = later[i]; break; }
        }
        if (!pair) return;
        pair[2] = 1;
        pair[1]();
        idle(step);
      };
      idle(step);
    }());
    /* the parlay builder needs every card of the day, not just the first ten
       on screen: NDSU at 11 PM was never built until he scrolled to it
       (Jose, Nov 12, 2026: "why isn't NDSU on there") */
    window._buildRest = function () {
      later.forEach(function (pair) { if (!pair[2] && pair[0] && pair[0].isConnected) { pair[2] = 1; pair[1](); } });
      later = later.filter(function (pair) { return !pair[2]; });
    };
    /* the results land a moment after the cards, so the first sink waits for
       them rather than running on a board that is still all unsettled */
    sinkDone(true);
    setTimeout(function () { sinkDone(true); }, 2500);
    if (later.length) {
      var watch = root._watch = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (!e.isIntersecting) return;
          watch.unobserve(e.target);
          later.forEach(function (pair) {
            if (pair[0] !== e.target || pair[2]) return;
            pair[2] = 1;
            pair[1]();
          });
          /* a row filled in late had its offset put back while it was still
             empty, so it clamped to nought: hide the third of four and the
             row snapped to the first. Put back once the cards stand
             (Jose, Sep 18, 2026: "it should go to 4") */
          var was = scrolled[rowKey(e.target)];
          if (was) e.target.scrollLeft = was;
        });
      }, { rootMargin: "600px 0px" });
      later.forEach(function (pair) { watch.observe(pair[0]); });
    }
    /* one sweep over whatever ended up on the board, so a hand-built
       card and one the page drew itself get the same treatment */
    root.querySelectorAll(".gcard").forEach(paintSides);
    if (window.markSaved) markSaved(root);
    restoreScroll();
    refreshVisible();
  }

  /* the dashed line, the count, and the cards folded behind it */
  var hideOpen = false;
  function putAway(away, order, key, turn, dress, rows) {
    away.sort(order);
    var root = BOARD, wrap = keptRow("hide|" + key, function () {
      var w = document.createElement("div");
      w.className = "hidewrap";
      w.innerHTML = '<hr class="hiderule"><button type="button" class="hidebar"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">' +
        '<polygon points="4,9 12,17 20,9" fill="var(--amber)"/></svg><span></span></button><div class="hidebox"></div>';
      w.children[1].addEventListener("click", function () {
        w._fill();
        hideOpen = !hideOpen;
        w.children[2].hidden = !hideOpen;
        w.children[1].classList.toggle("open", hideOpen);
      });
      return w;
    });
    var bar = wrap.children[1], box = wrap.children[2], said = bar.querySelector("span"), n = "Hidden \u00B7 " + away.length;
    bar.classList.toggle("open", hideOpen);
    box.hidden = !hideOpen;
    if (said.textContent !== n) said.textContent = n;
    /* A hidden card used to be left unbuilt until the shelf was opened, which
       meant sixty-seven games were not on the page at all: nothing asked ESPN
       about them, they carried no score, and a placed mark on one never went
       green or red, because the settling reads counts off a card that was
       never there. Hidden means put out of sight, not struck off
       (Jose, Sep 19, 2026: "build the hidden in case I want to see it later").

       They are built now and the shelf is still shut. The building is spread
       over idle moments rather than done in the render, so opening the board
       is no slower than it was; the shelf opening before they are all done
       finishes the rest on the spot. */
    var had = function (it) { return STATIC[it[1]] || MADE[it[1]]; }, seated = [];
    away.forEach(function (it) {
      var card = had(it);
      if (!card) return;
      if (card.parentNode !== box) dress(card);
      seated.push(card);
    });
    place(box, seated);
    rows.push([box, seated]);
    var pending = away.filter(function (it) { return !had(it); });
    var one = function () {
      var it = pending.shift(), card = nodeFor(it[1], it[3]), next = null;
      dress(card);
      for (var k = away.indexOf(it) + 1; k < away.length && !next; k++) { var o = had(away[k]); if (o && o.parentNode === box) next = o; }
      box.insertBefore(card, next);
      return card;
    };
    wrap._fill = function () { while (root._turn === turn && pending.length) one(); };
    /* one card at a time, whenever the browser has nothing better to do.
       requestIdleCallback has to be called on window: handed round as a bare
       reference it throws "Illegal invocation" in Chrome, and that took the
       whole shelf down with it (Sep 19, 2026) */
    var idle = function (fn) {
      if (window.requestIdleCallback) window.requestIdleCallback(fn, {timeout: 300});
      else window.setTimeout(fn, 16);
    };
    var slowly = function () {
      if (root._turn !== turn || !pending.length) return;
      var card = one(), k = card.dataset.kick ? Date.parse(card.dataset.kick) : 0;
      if (card.dataset.espn && (!k || k < Date.now() + 8 * 86400000) && typeof refresh === "function") refresh(card);
      idle(slowly);
    };
    if (hideOpen) wrap._fill(); else idle(slowly);
    return wrap;
  }

  function nflItems(list) {
    return list.map(function (g) { return ["nfl", g[1], g[2], frame(g)]; });
  }
  /* the college board is the teams he has starred (Jose, Oct 3, 2026: "if I
     star it that means I wanna see it, if I don't that means I don't"). With
     no college star at all, everything shows, so the page is never empty. */
  function cfbStarred() {
    var st = window.STARS || {};
    for (var k in st) if (k.indexOf("cfb:") === 0) return st;
    return null;
  }
  function cfbOff(it) {
    if (it[0] !== "college-football") return false;
    /* a game with a leg on an open slip is on the board, starred or not
       (Jose, Oct 31, 2026: "I see only like 5 gold the rest are hidden") */
    if (window.slipGames && window.slipGames()[String(it[1])]) return false;
    var st = cfbStarred();
    if (!st) return false;
    for (var i = 0; i < CFB.length; i++) {
      var g = CFB[i];
      if (String(g[1]) === String(it[1])) return !st["cfb:" + g[3]] && !st["cfb:" + g[4]];
    }
    return false;
  }
  function cfbStar(gid, on) {
    var st = window.STARS || {};
    CFB.forEach(function (g) {
      if (String(g[1]) !== String(gid)) return;
      [g[3], g[4]].forEach(function (ab) { if (on) st["cfb:" + ab] = Date.now(); else delete st["cfb:" + ab]; });
    });
    window.STARS = st;
    try { STARS = st; } catch (e) {}
    try { localStorage.setItem("arena.stars", JSON.stringify(st)); } catch (e) {}
    if (typeof pushState === "function") pushState();
  }
  function cfbItems(list) {
    return list.map(function (g) {
      return ["college-football", g[1], g[2], cfbFrame(g)];
    });
  }
  function fightItems(list) {
    var named = {};
    FIGHTCARDS.forEach(function (e) { named[e[1]] = e[3]; });
    return list.map(function (f) {
      return ["mma", f[1], f[2], fightFrame(f), evShort(named[f[0]]) || "Fight card"];
    });
  }

  /* ---- the three views ---- */
  var day = "", week = 1, cfbWeek = 1, sport = "all";

  /* The day is always what is shown. A week, where one exists, only decides
     which days the rail offers. */
  /* ---- the passers' form: a leaderboard, the season or one week ----
     Counts only, no prices: passing touchdowns as footballs, rushing ones as
     runners, then W/L tiles for the passing-yards head to head and the club.
     Ranked by touchdowns, passing over rushing, then the head to head, then
     the moneyline. Read from site/ledger.json (ledger.py, on the sweep).
     (Jose, Sep 16, 2026) */
  var LEDGER = null, formWeek = window.HOTFIELD ? "season" : "clips";
  /* ---- the wire ----
     Who is hurt, by ESPN id, from site/wire.json (build/wire.py on the sweep).
     A man ESPN says nothing about is not in the file at all -- an absence is
     an absence, not a clean bill of health, so nothing is drawn for it.
     (Jose, Sep 21, 2026: the mark goes next to the name.) */
  var WIRE = {}, WIREAT = 0;
  /* who is cold, from site/cold.json (build/qb_search.py): one TD or fewer per
     full start, with two starts at least (Jose, Sep 28, 2026) */
  var COLD = {};
  /* the name and the plaster on one line: .fname is a column, so a bare
     mark beside the text became a row of its own under it */
  /* cold is worked out from his starts, not from the gold ring: it was every
     man he had not ringed, so QBs who were not cold wore it (Jose, Sep 28, 2026) */
  function coldMark(id) {
    /* a man on the wire is hurt, not cold: the plaster says everything the
       snowflake would and two marks on one name says neither clearly
       (Jose, Sep 21, 2026: "if you're injured you don't get it") */
    if (!COLD[String(id)] || hurtAt(id)) return "";
    return '<i class="cold" title="Cold" aria-label="Cold">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#cold"/></svg></i>';
  }
  function nameMark(r) {
    var m = hurtMark(r.id) + coldMark(r.id);
    return m ? '<span class="fnmrow">' + esc(famName(r.name)) + m + '</span>'
             : esc(famName(r.name));
  }
  /* What his club's chart says about him: his rung in the room, the letter
     beside his name and whether it stops him. ESPN's own legend, which is the
     only place these letters are defined (Jose, Sep 22, 2026). */
  var DEPTH = {};
  var MARKWORD = {P: "Probable", Q: "Questionable", D: "Doubtful", O: "Out",
                  IR: "Injured reserve", PUP: "Physically unable to perform",
                  SUS: "Suspended", SUSP: "Suspended", NFI: "Non-football injury"};
  var DEPTHAT = null, DEPTHBY = null;
  function depthSays(id) {
    /* one walk of the file, not one a man: the season card asks this for every
       passer it draws */
    if (DEPTHBY !== DEPTH) {
      DEPTHBY = DEPTH; DEPTHAT = {};
      for (var club in DEPTH) {
        var qbs = (DEPTH[club] || {}).qbs || [];
        for (var i = 0; i < qbs.length; i++) {
          DEPTHAT[String(qbs[i].id)] = {
            club: club, rank: qbs[i].rank, mark: qbs[i].mark,
            go: qbs[i].go === 1
              ? (String(DEPTH[club].starter) === String(qbs[i].id) ? "starts" : "a go")
              : "not a go"};
        }
      }
    }
    return DEPTHAT[String(id)] || null;
  }
  /* The one red cross, from either source. The wire is the only place that
     says what is wrong with him and when he is due back; the chart is the only
     place that carries a letter for men the wire has never heard of -- Tua
     Tagovailoa read O on Atlanta's chart with nothing on the wire at all. So a
     mark on either draws the icon, and where both speak both are said
     (Jose, Sep 22, 2026: "if you see they are injured put the injury icon next
     to them"). */
  /* Is anything against him at all -- either source. Whatever sinks a man to
     the foot of the ledger uses this, so the wire and the chart cannot put him
     in two different places. */
  function hurtAt(id) {
    var d = depthSays(id);
    return !!(WIRE[String(id)] || (d && d.mark));
  }
  function hurtMark(id) {
    var h = WIRE[String(id)], d = depthSays(id);
    var letter = (d && d.mark) || (h && h.abbr) || "";
    if (!h && !letter) return "";
    var status = (h && h.status) || MARKWORD[letter.toUpperCase()] || letter;
    var said = [status, h && h.type,
                h && h.side && h.side !== "Not Specified" ? h.side : ""]
      .filter(Boolean).join(" · ");
    if (d) said += " — QB" + d.rank + ", " + d.go;
    /* where the chart and the wire disagree, both are shown rather than one
       quietly chosen */
    if (h && h.abbr && d && d.mark && h.abbr !== d.mark) {
      said += " (chart " + d.mark + ", wire " + h.abbr + ")";
    }
    return '<i class="hurt hurt--' + String(status).toLowerCase().replace(/[^a-z]/g, "") +
      (d && d.go === "not a go" ? " hurt--nogo" : "") +
      '" data-mark="' + esc(letter) +
      '" title="' + esc(said) + '" aria-label="' + esc(said) + '">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#hurt"/></svg></i>';
  }
  /* Men wearing a gold ring on the ledger. Two taps on a face put it on, two
     more take it off -- the same two taps that place a price, so the board
     answers a double tap the same way wherever he makes it (Jose, Sep 20,
     2026: "allow a double click to turn it on and off"). Kept by ESPN id,
     never by the written name, since two men answer to J.Allen. */
  var RINGKEY = "arena.ring.v1";
  var RINGED = {};
  try { RINGED = JSON.parse(localStorage.getItem(RINGKEY) || "{}") || {}; } catch (e) { RINGED = {}; }
  function ringOn(id) { return RINGED[String(id)] ? " qbface--ring" : ""; }
  function toggleRing(id) {
    id = String(id);
    var on = !RINGED[id];
    if (on) RINGED[id] = 1; else delete RINGED[id];
    /* every copy of his face at once: he is one man on the season list and
       again on the week's rail, and ringing one and not the other would read
       as two answers to the same question */
    document.querySelectorAll('img.qbface[data-ring="' + id + '"]').forEach(function (im) {
      im.classList.toggle("qbface--ring", on);
    });
    try { localStorage.setItem(RINGKEY, JSON.stringify(RINGED)); } catch (e) {}
    if (typeof pushState === "function") pushState();
    /* the snowflake is drawn from the same store, so the row is drawn again
       rather than left saying cold about a man he has just marked */
    if (sport === "form") { var at = window.scrollY; render(); window.scrollTo(0, at); }
  }
  /* the id, not the element: the ledger redraws on its own beat, and a redraw
     between the two taps would otherwise lose the second one */
  var RINGAT = 0, RINGWHO = null;
  document.addEventListener("click", function (e) {
    var im = e.target.closest && e.target.closest("img.qbface[data-ring]");
    if (!im) return;
    var who = im.dataset.ring, now = Date.now();
    if (RINGWHO === who && now - RINGAT < 400) { RINGAT = 0; RINGWHO = null; toggleRing(who); }
    else { RINGAT = now; RINGWHO = who; }
  });
  /* one img, every ledger face, so the ring cannot be on one page and off
     another */
  function ledgerFace(r) {
    var cls = "qbface" + ringOn(r.id);
    return /^\d+$/.test(r.id)
      ? '<img class="' + cls + '" data-ring="' + r.id + '" alt="" loading="lazy" src="face/nfl/' + r.id +
        '.png" onerror="this.onerror=null;this.src=NOFACE">'
      : '<img class="' + cls + '" alt="" src="' + NOFACE + '">';
  }
  function formTabs() {
    var weeks = LEDGER ? Object.keys(LEDGER).sort(function (a, b) { return a - b; }) : [];
    wbar.innerHTML = "";
    /* the field has no tab: the Stacked button is its tab; the bar is CLIPS
       and the weeks (Jose, Sep 29, 2026) */
    [["clips", "CLIPS"]].concat(weeks.map(function (w) { return [w, "WEEK " + w]; })).forEach(function (pair) {
      var t = document.createElement("button");
      t.className = "wktab"; t.type = "button"; t.setAttribute("role", "tab");
      t.dataset.lw = pair[0]; t.textContent = pair[1];
      t.setAttribute("aria-selected", pair[0] === formWeek ? "true" : "false");
      wbar.appendChild(t);
    });
  }
  function formRows() {
    if (!LEDGER) return [];
    if (formWeek !== "season") return (LEDGER[formWeek] || []).map(function (r) {
      return { name: r[0], club: r[1], id: r[2], ptd: r[3], atd: r[4], h2h: r[5], ml: r[6], yds: r[7] || 0, game: r[8] || "", side: r[9] || 0, score: r[10], odds: r[11] || [[null, null], [null, null], null, null], carded: r[12] !== 0, games: 1, fin: r[14] === 1 };
    });
    var by = {};
    Object.keys(LEDGER).forEach(function (w) {
      LEDGER[w].forEach(function (r) {
        var m = by[r[2]] || (by[r[2]] = { name: r[0], club: r[1], id: r[2], ptd: 0, atd: 0, h2hw: 0, h2hl: 0, mlw: 0, mll: 0, games: 0, agg: true });
        m.club = r[1]; m.ptd += r[3]; m.atd += r[4]; m.games++;
        if (r[5] === "W") m.h2hw++; else if (r[5] === "L") m.h2hl++;
        if (r[6] === "W") m.mlw++; else if (r[6] === "L") m.mll++;
      });
    });
    return Object.keys(by).map(function (k) { return by[k]; });
  }
  function tile(v) {
    if (v === "W" || v === "L") return '<b class="wl wl--' + v.toLowerCase() + '">' + v + '</b>';
    if (v === "") return '<b class="wl wl--none">\u2013</b>';
    return v;   /* a record, already marked up */
  }
  function record(w, l) {
    return '<b class="wl wl--rec ' + (w > l ? "wl--w" : l > w ? "wl--l" : "wl--none") + '">' + w + "-" + l + "</b>";
  }
  /* ---- what the week was worth ----
     A man's card is the legs he actually cleared, each at the rung he reached:
     the passing rung comes from the ladder alt_ptd.py wrote (1+ through 5+),
     the rushing rung and the head to head and the club from the prices the
     board already holds. The legs are multiplied, which is what a card is.

     A week is one card and reads as a price: what a hundred dollars on him
     that week would have paid. A season is a run of cards, so it reads as
     units won -- a unit staked every week a book priced him, the winnings kept
     and the stake lost where the card missed, rounded down (Jose, Sep 18,
     2026). The season card is his whole production, uncapped: three passing
     touchdowns are priced at the 3+ rung, which is why a week can be worth
     more to the season than the week page shows. Multiplying the weeks instead
     would only ever grow, because we only ever multiply the legs he hit -- by
     December it would rank longevity, not quality.

     A man no book priced has no card and no number: Wentz threw three and Lock
     played the whole game, and neither was on a board before kickoff. They are
     shown for what they did and left at nothing. (Jose, Sep 17, 2026) */
