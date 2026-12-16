    function load() {
      /* the lineup is asked again when the sweep has written a new one: a man
         on the injury report since it was read shows on the next open */
      if (!LU || LUAT !== (window.FILESTAMP || LUAT)) {
        var stamp = window.FILESTAMP;
        fetch("lineups.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; })
          .then(function (j) { LU = j || {}; LUAT = stamp; if (box.classList.contains("open")) draw(); }).catch(function () { LU = LU || {}; });
      }
      if (DATA) return Promise.resolve(DATA);
      return fetch("qbsearch.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
        .then(function (j) { DATA = j || { qbs: {} }; return DATA; }).catch(function () { DATA = { qbs: {} }; return DATA; });
    }
    function esc(t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
    /* the search holds every QB the board holds, always: each club's man for
       its next game and everyone on the season list, taken from the page's own
       data every time it opens, so it never waits on a rebuild of the file
       (Jose, Sep 28, 2026: "make it match once and for all") */
    /* the games that are over: the board's own settled cards, and the
       result the sweep writes to final/<id>.json within minutes of the end */
    var ENDED = {};
    function ended() {
      var now = Date.now(), ask = [];
      document.querySelectorAll('.gcard[data-settled="1"][data-espn]').forEach(function (c) { ENDED[c.dataset.espn] = 1; });
      (typeof SCHED === "object" ? SCHED : []).forEach(function (g) {
        var t = Date.parse(g[2]), id = String(g[1]);
        /* only a game old enough to be over: a younger one has no file yet (Oct 12, 2026) */
        if (t <= now - 2.5 * 3600000 && t > now - 6 * 3600000 && !ENDED[id]) ask.push(id);
      });
      return Promise.all(ask.map(function (id) {
        return fetch("final/" + id + ".json", { cache: "no-cache" }).then(function (r) {
          if (r.ok && /json/.test(r.headers.get("content-type") || "")) ENDED[id] = 1;
        }).catch(function () {});
      }));
    }
    function fromBoard() {
      var qs = DATA.qbs, now = Date.now(), next = {};
      (typeof SCHED === "object" ? SCHED : []).forEach(function (g) {
        var t = Date.parse(g[2]);
        /* a game is his next until it is final -- then next week's -- not
           until a clock runs out: four hours on, a game still being played
           had gone, and a finished one sat there for hours (Jose, Sep 28,
           2026: "says next week's game once it's done") */
        if (ENDED[String(g[1])] || t < now - 6 * 3600000) return;
        [[g[3], g[5], g[6], 0, g[4]], [g[4], g[7], g[8], 1, g[3]]].forEach(function (p) {
          if (!p[2]) return;
          if (!next[p[0]] || t < next[p[0]].t) next[p[0]] = { t: t, iso: g[2], gid: String(g[1]), n: p[1], id: String(p[2]), side: p[3], o: p[4] };
        });
      });
      var add = function (id, n, club) {
        var q = qs[id] || (qs[id] = { n: n, t: club, lg: "nfl", g: [], nx: null });
        if (club) q.t = club;
        return q;
      };
      try { if (typeof moneyRows === "function" && LEDGER) moneyRows().forEach(function (r) { add(String(r.id), r.name, qs[r.id] ? null : r.club); }); } catch (e) {}
      Object.keys(next).forEach(function (club) {
        var x = next[club], q = add(x.id, x.n, club);
        var lad = ((((typeof PROPS === "object" && PROPS[x.gid]) || {}).ptd) || [])[x.side] || [];
        /* the price is always the board's own, never the file's older copy */
        if (q.nx && q.nx.gid === x.gid) { q.nx.px = (lad[0] && lad[0][0]) || q.nx.px; return; }
        var et = new Date(new Date(x.iso).toLocaleString("en-US", { timeZone: "America/New_York" }));
        var w = (typeof WIRE === "object" && WIRE[x.id]) || {};
        q.nx = { d: x.iso, gid: x.gid, o: x.o, h: x.side === 1, px: (lad[0] && lad[0][0]) || "",
                 sl: et.getDay() !== 0 ? 0 : et.getHours() < 14 ? 1 : et.getHours() < 18 ? 4 : 0,
                 wx: ((typeof ALERTS === "object" && ALERTS[x.gid]) || {}).wx || {}, inj: w.status || "",
                 al: q.nx && q.nx.o === x.o ? q.nx.al : null };
      });
      fromBoard.next = next;
      /* a man another club now starts in his place has no next game of his own */
      Object.keys(qs).forEach(function (id) {
        var q = qs[id], x = q.nx && next[q.t];
        if (x && x.gid === q.nx.gid && x.id !== id) q.nx = null;
      });
    }
    /* the 32: each club's man for its next game, starred first (newest star
       first), then by club. A tap puts him in the search; the star keeps him
       at the front (Jose, Sep 28, 2026) */
    var row = document.getElementById("qsrow");
    var STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><polygon points="12,2.8 14.8,9 21.4,9.6 16.4,14 17.9,20.6 12,17.2 6.1,20.6 7.6,14 2.6,9.6 9.2,9"/></svg>';
    function qsRow() {
      if (!row || !DATA) return;
      var nx = fromBoard.next || {}, st = window.STARS || {};
      var men = Object.keys(nx).map(function (club) { return { club: club, id: nx[club].id, n: nx[club].n }; })
        .filter(function (m) { return m.id; });
      /* the QB Room's order first: its ranked men, 1 to N, the way the clips
         page numbers them; then the rest, starred first, then by club
         (Jose, Dec 16, 2026) */
      var ranked = window.qbRoom ? window.qbRoom.ranked() : [];
      men.sort(function (a, b) {
        var ra = ranked.indexOf(String(a.id)), rb = ranked.indexOf(String(b.id));
        if (ra >= 0 || rb >= 0) return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb);
        var sa = st[a.id] || 0, sb = st[b.id] || 0;
        if (sa || sb) return sb - sa;
        return a.club < b.club ? -1 : a.club > b.club ? 1 : 0;
      });
      row.innerHTML = men.map(function (m) {
        var tint = (typeof HUE === "object" && HUE[m.club]) || "#333";
        var last = typeof famName === "function" ? famName(m.n) : String(m.n).split(" ").pop();
        var rk = ranked.indexOf(String(m.id));
        return '<button type="button" class="qst' + (picked.indexOf(m.id) >= 0 ? " on" : "") + '" data-id="' + esc(m.id) + '">' +
          '<span class="qst-pic" style="--tint:' + tint + '">' + face(m.id, "nfl") +
          (rk >= 0 ? '<span class="qst-rank">' + (rk + 1) + "</span>" : "") +
          '<span class="qst-star' + (st[m.id] ? " on" : "") + '" role="button" aria-label="Star ' + esc(m.n) + '">' + STAR + "</span></span>" +
          "<b>" + esc(last) + "</b></button>";
      }).join("");
      row.hidden = CFBMODE || !!inp.value.trim();
    }
    window.qsRow = qsRow;
    if (row) row.addEventListener("click", function (e) {
      var t = e.target.closest(".qst");
      if (!t) return;
      var id = t.dataset.id;
      if (e.target.closest(".qst-star")) {
        e.stopPropagation();
        var st = window.STARS || {};
        if (st[id]) delete st[id]; else st[id] = Date.now();
        window.STARS = st;
        try { localStorage.setItem("arena.stars", JSON.stringify(st)); } catch (e2) {}
        if (typeof pushState === "function") pushState();
        qsRow();
        /* the same star on Clips (Jose, Sep 29, 2026: "so the fav button works together") */
        if (window.clipsDraw) window.clipsDraw();
        return;
      }
      /* a face plays his clips, the way it does in the QB Room (Jose, Dec 16,
         2026); a man with none goes into the search, as before */
      if (window.qbRoom && window.qbRoom.play(id)) return;
      /* in the search, the way picking his name there would: a second man
         makes it a parlay, a man already in comes out */
      var at = picked.indexOf(id);
      if (at >= 0) picked.splice(at, 1); else picked.push(id);
      inp.value = ""; draw();
    });
    /* the college page's own row (Jose, Oct 3, 2026): each team playing this
       week -- its quarterback's face, his last name, the school under it --
       with a star, in the order they play. Starred teams are the ones the
       board shows. */
    var CFBMODE = false, SCHOOLS = null, RANKS = null, crow = document.getElementById("qscfb");
    function tabNow() { var t = document.querySelector('.sptab[aria-selected="true"]'); return t ? t.dataset.sp : ""; }
    function cfbRow() {
      if (!crow) return;
      var st = window.STARS || {}, q = inp.value.trim().toLowerCase(), list = [], seen = {};
      var on = {};
      document.querySelectorAll('.gcard[data-lg="college-football"][data-espn]').forEach(function (c) { on[c.dataset.espn] = 1; });
      (typeof CFB === "object" ? CFB : []).forEach(function (g) {
        if (!on[String(g[1])]) return;
        [[g[3], g[5], g[6]], [g[4], g[7], g[8]]].forEach(function (p) {
          if (seen[p[0]]) return; seen[p[0]] = 1;
          list.push({ ab: p[0], n: p[1] || "", id: p[2] || "", gid: String(g[1]), t: Date.parse(g[2]) || 0,
                      school: (SCHOOLS && SCHOOLS[p[0]]) || p[0] });
        });
      });
      if (q) list = list.filter(function (m) { return (m.n + " " + m.school + " " + m.ab).toLowerCase().indexOf(q) >= 0; });
      /* in the order they play; a star marks a team, it does not move it
         (Jose, Oct 3, 2026) */
      /* starred first, by this week's rank (#1, #12, #14, then the unranked);
         the rest in the order they play (Jose, Oct 3, 2026) */
      var rk = RANKS || {};
      list.sort(function (a, b) {
        var sa = st["cfb:" + a.ab] ? 1 : 0, sb = st["cfb:" + b.ab] ? 1 : 0;
        if (sa !== sb) return sb - sa;
        if (sa) { var ra = rk[a.ab] || 99, rb = rk[b.ab] || 99; if (ra !== rb) return ra - rb; }
        return a.t - b.t;
      });
      crow.innerHTML = list.map(function (m) {
        var last = typeof famName === "function" ? famName(m.n) : String(m.n).split(" ").pop();
        return '<button type="button" class="qst qst--cfb" data-ab="' + esc(m.ab) + '" data-gid="' + esc(m.gid) + '">' +
          '<span class="qst-pic">' + (m.id ? face(m.id, "cfb") : "") +
          '<span class="qst-star' + (st["cfb:" + m.ab] ? " on" : "") + '" role="button" aria-label="Star ' + esc(m.school) + '">' + STAR + "</span></span>" +
          "<b>" + esc(last || m.ab) + "</b><i>" + ((RANKS || {})[m.ab] ? "<em>#" + RANKS[m.ab] + "</em> " : "") + esc(m.ab) + "</i></button>";
      }).join("") || '<div class="qsnone">No college games on this page</div>';
    }
    if (crow) crow.addEventListener("click", function (e) {
      var t = e.target.closest(".qst--cfb");
      if (!t) return;
      if (e.target.closest(".qst-star")) {
        e.stopPropagation();
        var st = window.STARS || {}, k = "cfb:" + t.dataset.ab;
        if (st[k]) delete st[k]; else st[k] = Date.now();
        window.STARS = st;
        try { localStorage.setItem("arena.stars", JSON.stringify(st)); } catch (e2) {}
        if (typeof pushState === "function") pushState();
        cfbRow();
        if (window._render) window._render();
        return;
      }
      /* a tap goes to the game */
      var card = document.querySelector('.gcard[data-espn="' + t.dataset.gid + '"]');
      close();
      if (card && !card.closest(".hidebox")) card.scrollIntoView({ block: "center", behavior: "smooth" });
    });
    /* the sheet's content for the page it is on: false where it has none */
    function prep() {
      var tab = tabNow();
      if (tab !== "nfl" && tab !== "college-football") return false;
      CFBMODE = tab === "college-football";
      box.classList.toggle("qs--cfb", CFBMODE);
      box.classList.toggle("qs--typing", CFBMODE);
      if (crow) crow.hidden = !CFBMODE;
      if (row) row.hidden = CFBMODE;
      inp.placeholder = CFBMODE ? "Search a QB or a school" : "Search a QB, or a few for a parlay";
      if (CFBMODE) fetch("ranks.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
        .then(function (j) { RANKS = j || {}; cfbRow(); refit(); }).catch(function () { RANKS = RANKS || {}; });
      if (CFBMODE && !SCHOOLS) fetch("cfb_schools.json").then(function (r) { return r.json(); })
        .then(function (j) { SCHOOLS = j || {}; cfbRow(); refit(); }).catch(function () { SCHOOLS = {}; });
      load().then(ended).then(function () { try { fromBoard(); } catch (e) {} draw(); });
      /* the QB Room is drawn into the sheet once, at the start: the peek shows
         its row, the full sheet shows the rest of it under the same row */
      /* drawn the moment the pull starts, and kept between pulls, so a short
         pull to the peek always has the row in it. It used to wait for the
         sheet to be open, and with the ledger already read that test ran
         before the pull had begun: the room was never drawn and the peek was
         blank on his phone (Jose, Dec 16, 2026: "How far must I drag for it
         to work?") */
      if (!CFBMODE && room && window.qbRoom) window.qbRoom.ready(function () {
        if (CFBMODE) return;
        if (!room.querySelector(".cliprow")) window.qbRoom.draw(room);
        if (window.qsRow) window.qsRow();
        refit();
      });
      var rw0 = room && room.querySelector(".cliprow");
      if (rw0) rw0.scrollLeft = 0;
      return true;
    }
    function live() { return box.classList.contains("open") || box.classList.contains("qs--drag"); }
    function open() {
      if (box.classList.contains("open") || !prep()) return;
      P = peekH(); place(-40);
      box.getBoundingClientRect();
      snapTo("peek");
      setTimeout(function () { try { inp.focus(); } catch (e) {} }, 60);
    }
    /* ---- the sheet, the bet slip's mirrored (Jose, Dec 16, 2026: "I pull it
       down and it should work like the bet slip just in reverse") ----
       Three rests: shut, the peek -- the box and the QB Room's row -- and the
       whole room down to the nav. Between them it follows the finger, eased
       and flicked the way the slip is. Only the sheet's height moves; what is
       in it is drawn once and never laid out again on the way. */
    var room = document.getElementById("qsroom"), scroller = document.getElementById("qsscroll"),
        grab = document.getElementById("qsgrab");
    var SNAP = "closed", H = 0, P = 0, F = 0, drag = null, cand = null, settleT = 0, eatClick = 0;
    function roomMode() { return !CFBMODE && !box.classList.contains("qs--typing") && !!(room && room.querySelector(".cliprow")); }
    /* full reaches down to the nav (and the slip bar over it), never under it */
    function fullH() {
      var t = window.innerHeight;
      ["sportbar", "slipbar"].forEach(function (id) {
        var el = document.getElementById(id), r = el && el.getBoundingClientRect();
        if (r && r.height > 0 && r.top > 120 && r.top < t && getComputedStyle(el).visibility !== "hidden") t = r.top;
      });
      return Math.round(t - 8);
    }
    /* the peek ends under the room's row; with no room (college, or a search
       being typed) it fits what is in the sheet */
    function peekH() {
      var sr = scroller.getBoundingClientRect(), end = 0;
      var rw = roomMode() && room.querySelector(".cliprow");
      if (rw) end = rw.getBoundingClientRect().bottom - sr.top + scroller.scrollTop + 8;
      else {
        [].forEach.call(scroller.children, function (c) {
          var r = c.getBoundingClientRect();
          if (r.height > 0) end = Math.max(end, r.bottom - sr.top + scroller.scrollTop);
        });
        end += 12;
      }
      return Math.min(fullH(), Math.ceil(end + grab.offsetHeight));
    }
    /* up to the peek the sheet slides down whole; past it, it grows */
    function place(h) {
      H = h;
      if (h <= P) { box.style.height = P + "px"; box.style.transform = "translateY(" + Math.round(h - P) + "px)"; }
      else { box.style.height = Math.round(h) + "px"; box.style.transform = "none"; }
    }
    function snapTo(s) {
      SNAP = s; P = peekH(); F = fullH();
      if (s === "full" && !roomMode()) s = SNAP = "peek";
      clearTimeout(settleT);
      box.classList.remove("qs--drag");
      box.classList.add("qs--settling");
      box.classList.toggle("qs--full", s === "full");
      if (s !== "closed") box.classList.add("open");
      if (s === "peek" && roomMode()) scroller.scrollTop = 0;
      place(s === "full" ? F : s === "peek" ? P : -40);
      settleT = setTimeout(function () {
        box.classList.remove("qs--settling");
        if (s === "closed") shut();
      }, 280);
    }
    /* a sheet resting at the peek fits again when what is in it changes */
    function refit() {
      if (drag || !box.classList.contains("open") || SNAP === "closed") return;
      if (SNAP === "full" && roomMode()) return;
      var p = peekH();
      if (Math.abs(p - H) > 1 || SNAP !== "peek") snapTo("peek");
    }
    function shut() {
      SNAP = "closed"; H = 0;
      box.classList.remove("open", "qs--full", "qs--drag", "qs--settling");
      box.style.height = ""; box.style.transform = "";
      scroller.scrollTop = 0;
      try { inp.blur(); } catch (e) {}
    }
    function close() {
      if (!box.classList.contains("open") && !drag) return;
      drag = null; cand = null;
      try { inp.blur(); } catch (e) {}
      snapTo("closed");
    }
    window.openSearch = open;
    function dragStart(y, t) {
      clearTimeout(settleT);
      box.classList.remove("qs--settling");
      box.classList.add("qs--drag");
      P = peekH(); F = fullH();
      drag = { y0: y, h0: Math.max(0, H), from: SNAP, s0: scroller.scrollTop, ly: y, lt: t, v: 0 };
      try { inp.blur(); } catch (e) {}
    }
    function dragMove(y, t) {
      if (!drag) return;
      P = peekH();
      var top = roomMode() ? F : P, h = drag.h0 + (y - drag.y0);
      if (h > top) h = top + (h - top) * 0.25;           /* past the last rest it gives, a little */
      if (h < 0) h = 0;
      var dt = Math.max(1, t - drag.lt);
      drag.v = 0.7 * ((y - drag.ly) / dt) + 0.3 * drag.v;
      drag.ly = y; drag.lt = t;
      /* a room read part-way down is rolled back to its top on the way up,
         so the row is where it belongs when it reaches the peek */
      if (drag.s0 > 0 && h < F) scroller.scrollTop = drag.s0 * Math.max(0, (h - P) / Math.max(1, F - P));
      place(h);
    }
    function dragEnd() {
      if (!drag) return;
      var v = drag.v, h = H, pts = [-40, P].concat(roomMode() ? [F] : []), names = ["closed", "peek", "full"];
      var from = Math.max(0, names.indexOf(drag.from)), moved = h - (from ? pts[from] : 0);
      drag = null;
      var at = from;
      /* past 60px, or a small flick, and it goes on to the next rest that
         way -- or the nearest of those it has passed (Jose, Dec 16, 2026: a
         short pull opens it) */
      if (Math.abs(moved) > 60 || Math.abs(v) > 0.3) {
        var dir = Math.abs(moved) > 8 ? (moved > 0 ? 1 : -1) : (v > 0 ? 1 : -1), best = -1;
        for (var i = from + dir; i >= 0 && i < pts.length; i += dir)
          if (best < 0 || Math.abs(pts[i] - h) < Math.abs(pts[best] - h)) best = i;
        if (best >= 0) at = best;
      }
      eatClick = Date.now();
      snapTo(names[at]);
    }
    /* a drag on the sheet: anywhere on the grabber strip, and on the peek's
       face too, since the peek does not scroll; at full the room scrolls and
       only the grabber moves the sheet */
    box.addEventListener("pointerdown", function (e) {
      if (!box.classList.contains("open") || drag) return;
      var onGrab = e.target === grab;
      if (!onGrab) {
        if (e.pointerType === "mouse" || e.target.closest("input, textarea, select")) return;
        if (SNAP === "full" || (box.classList.contains("qs--typing") && scroller.scrollHeight > scroller.clientHeight + 1)) return;
      }
      cand = { x: e.clientX, y: e.clientY, grab: onGrab, id: e.pointerId };
      if (onGrab) try { grab.setPointerCapture(e.pointerId); } catch (e2) {}
    });
    document.addEventListener("pointermove", function (e) {
      if (cand && !drag && e.pointerId === cand.id) {
        var dx = e.clientX - cand.x, dy = e.clientY - cand.y;
        if (Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(dy) && !cand.grab) { cand = null; return; }
        if (Math.abs(dy) > 6 && Math.abs(dy) >= Math.abs(dx)) dragStart(cand.y, e.timeStamp);
      }
      if (drag && cand && e.pointerId === cand.id) { dragMove(e.clientY, e.timeStamp); if (e.cancelable) e.preventDefault(); }
    }, { passive: false });
    document.addEventListener("pointerup", function (e) {
      if (!cand || e.pointerId !== cand.id) return;
      var wasGrab = cand.grab; cand = null;
      if (drag) dragEnd();
      else if (wasGrab) close();               /* a tap on the grabber puts it away */
    });
    document.addEventListener("pointercancel", function (e) {
      if (!cand || e.pointerId !== cand.id) return;
      cand = null;
      if (drag) dragEnd();
    });
    /* Safari honours only a touchmove's refusal */
    box.addEventListener("touchmove", function (e) { if (drag && e.cancelable) e.preventDefault(); }, { passive: false });
    /* a drag that ends on a face is not a tap on it */
    box.addEventListener("click", function (e) {
      if (Date.now() - eatClick < 350) { e.stopPropagation(); e.preventDefault(); }
    }, true);
    /* a wheel at the peek opens the room, the way a pull would */
    box.addEventListener("wheel", function (e) {
      if (SNAP === "peek" && e.deltaY > 0 && roomMode()) snapTo("full");
    }, { passive: true });
    addEventListener("resize", function () { if (box.classList.contains("open") && !drag && SNAP !== "closed") snapTo(SNAP); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") close();
      if (e.key === "/" && !box.classList.contains("open") && !/INPUT|TEXTAREA/.test((e.target || {}).tagName || "")) { e.preventDefault(); open(); }
    });
    /* a tap off the sheet -- the nav, the board -- puts it away; the clips
       it plays and their help sheet are its own */
    document.addEventListener("pointerdown", function (e) {
      if (!box.classList.contains("open") || box.contains(e.target)) return;
      if (e.target.closest && e.target.closest("#clipstory, #clipshow, #cliphowsheet")) return;
      close();
    });
    /* pull down at the very top of the page and the sheet comes with the
       finger; HOT and the sheets keep their own gestures */
    var y0 = null;
    addEventListener("touchstart", function (e) {
      y0 = null;
      if (box.classList.contains("open") || drag || window.scrollY > 2 || document.documentElement.classList.contains("hotlock")) return;
      if (tabNow() !== "nfl" && tabNow() !== "college-football") return;
      if (document.querySelector("dialog[open]") || (window.boardLocked && window.boardLocked())) return;
      /* a drag that starts on something with a drag of its own is that
         thing's, never the search (Jose, Sep 28, 2026) */
      if (e.target.closest && e.target.closest(window.OWNDRAG || "#qsearch")) return;
      /* nor while a sheet of the wallet's is up */
      if (document.querySelector(".cashsheet:not([hidden]), .cashfab.drag")) return;
      y0 = e.touches[0].clientY;
    }, { passive: true });
    addEventListener("touchmove", function (e) {
      if (y0 === null) return;
      var y = e.touches[0].clientY;
      if (!drag) {
        if (y - y0 < 10) { if (y - y0 < -10) y0 = null; return; }
        if (document.querySelector("html.holdarmed, .cashfab.drag") || !prep()) { y0 = null; return; }
        H = 0; dragStart(y0 + 10, e.timeStamp);
      }
      dragMove(y, e.timeStamp);
    }, { passive: true });
    addEventListener("touchend", function () {
      if (y0 === null) return;
      y0 = null;
      if (!drag) return;
      if (document.querySelector("html.holdarmed, .cashfab.drag")) { drag = null; snapTo("closed"); return; }
      dragEnd();
    }, { passive: true });
    addEventListener("touchcancel", function () { if (y0 !== null && drag) dragEnd(); y0 = null; }, { passive: true });

    function face(id, lg) { return '<img class="qsface" alt="" loading="lazy" src="face/' + (lg === "cfb" ? "college-football" : "nfl") + "/" + esc(id) + '.png" onerror="this.style.visibility=\'hidden\'">'; }
    function num(p) { var n = parseInt(String(p || "").replace(/[−]/g, "-"), 10); return isNaN(n) ? null : n; }
    function band(p) { var n = num(p); return n === null ? "pn" : n <= -600 ? "pr" : n <= -500 ? "py" : "pg"; }
    function show(p) { return p ? (window.shortOdds ? window.shortOdds(p) : String(p).replace("-", "−")) : "—"; }
    function dec(p) { var n = num(p); return n === null ? null : n > 0 ? 1 + n / 100 : 1 + 100 / -n; }
    function when(iso, sl) {
      var d = new Date(iso);
      return d.toLocaleDateString("en-US", { weekday: "short", timeZone: "America/New_York" }) + " " +
             d.toLocaleDateString("en-US", { month: "numeric", day: "numeric", timeZone: "America/New_York" }) + " " +
             d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
    }
    function wxSay(w) {
      if (!w || w.t === undefined) return "—";
      if (w.in) return "Indoors";
      var s2 = w.t + "°";
      if (w.g) s2 += ", gusts " + w.g + " mph";
      if ((w.p || 0) >= 20) s2 += ", " + w.p + "% rain";
      return s2;
    }
    function badWx(w) { return w && !w.in && ((w.g || 0) >= 15 || (w.p || 0) >= 50); }
    function slotSay(sl) { return sl === 1 ? "1:00" : sl === 4 ? "4:00" : "other"; }

    function match(q) {
      var qs = DATA ? DATA.qbs : {}, t = q.trim().toLowerCase();
      if (!t) return [];
      var parts = t.split(/[\s.'-]+/).filter(Boolean), hits = [];
      Object.keys(qs).forEach(function (id) {
        if (picked.indexOf(id) >= 0) return;
        var words = qs[id].n.toLowerCase().split(/[\s.'-]+/);
        var ok = parts.every(function (pt) { return words.some(function (w) { return w.indexOf(pt) === 0; }); });
        if (ok) hits.push(id);
      });
      hits.sort(function (a, b) {
        var A = qs[a], B = qs[b];
        return (A.lg === "nfl" ? 0 : 1) - (B.lg === "nfl" ? 0 : 1) || B.g.length - A.g.length || A.n.localeCompare(B.n);
      });
      return hits.slice(0, 8);
    }
    function draw() {
      if (CFBMODE) { cfbRow(); sug.innerHTML = ""; out.innerHTML = ""; refit(); return; }
      var qs = DATA ? DATA.qbs : {};
      [].slice.call(bar.querySelectorAll(".qschip")).forEach(function (c) { c.remove(); });
      picked.forEach(function (id) {
        var c = document.createElement("button"); c.type = "button"; c.className = "qschip";
        c.innerHTML = esc((qs[id] || {}).n || id) + " <i>×</i>";
        c.addEventListener("click", function () { picked = picked.filter(function (x) { return x !== id; }); draw(); });
        bar.insertBefore(c, inp);
      });
      inp.placeholder = picked.length ? "Add another" : "Search a QB, or a few for a parlay";
      var hits = match(inp.value);
      sug.innerHTML = hits.map(function (id) {
        var q = qs[id];
        return '<li data-id="' + esc(id) + '">' + face(id, q.lg) + '<div><b>' + esc(q.n) + '</b><br><span>' +
               esc(q.t) + " · " + (q.lg === "nfl" ? "NFL" : "CFB") + "</span></div></li>";
      }).join("");
      /* a name it cannot find says so, never a blank (Jose, Sep 28, 2026: "this is awkward") */
      if (!hits.length && DATA && inp.value.trim())
        sug.innerHTML = '<li class="qsnone"><div><b>No QB called “' + esc(inp.value.trim()) + '”</b><br><span>NFL starters and anyone who has played this season</span></div></li>';
      out.innerHTML = picked.length === 1 ? card(picked[0]) : picked.length > 1 ? parlay(picked) : "";
      qsRow();
      /* a search being typed sets the room aside; the sheet fits the answer */
      var typing = !!inp.value.trim() || picked.length > 0;
      box.classList.toggle("qs--typing", typing);
      if (room) room.hidden = typing;
      refit();
    }
    sug.addEventListener("click", function (e) {
      var li = e.target.closest("li[data-id]"); if (!li) return;
      picked.push(li.dataset.id); inp.value = ""; draw();
      try { inp.focus(); } catch (e2) {}
    });
    inp.addEventListener("input", draw);
    inp.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { var li = sug.querySelector("li[data-id]"); if (li) { picked.push(li.dataset.id); inp.value = ""; draw(); } }
      if (e.key === "Backspace" && !inp.value && picked.length) { picked.pop(); draw(); }
    });

    function wxShort(w) {
      if (!w || w.t === undefined) return "—";
      if (w.in) return "Indoors";
      return w.t + "°" + (w.g ? " · " + w.g + " mph" : "");
    }
    /* his club's last lineup on offense against tonight's opponent's on
       defense, off site/lineups.json (build/lineups.py) */
    /* the spot a man holds, as it is said: LT, DE, OLB, CB */
    function SPOTNAME(k, p) {
      var b = String(k || "").replace(/[0-9]/g, "");
      var n = { lde: "DE", rde: "DE", ldt: "DT", rdt: "DT", nt: "NT", lolb: "OLB", rolb: "OLB", lilb: "ILB", rilb: "ILB",
                wlb: "LB", mlb: "LB", slb: "LB", lcb: "CB", rcb: "CB" }[b];
      return n || (b ? b.toUpperCase() : String(p || ""));
    }
    /* hold a jersey and his name shows over it; lift the finger and it is
       gone. A tap does nothing (Jose, Sep 28, 2026: "tap and hold is the
       best and as soon as I take my finger off, it goes away") */
    (function () {
      var tip = null, hold = null, x0 = 0, y0 = 0;
      function hide() { clearTimeout(hold); hold = null; if (tip) { tip.remove(); tip = null; } }
      document.addEventListener("pointerdown", function (e) {
        var j = e.target.closest && e.target.closest("#qsearch .qsj[data-nm]");
        hide();
        if (!j || !j.dataset.nm) return;
        x0 = e.clientX; y0 = e.clientY;
        hold = setTimeout(function () {
          var r = j.getBoundingClientRect();
          tip = document.createElement("div");
          tip.className = "qstip";
          tip.innerHTML = "<b>" + esc(j.dataset.nm) + "</b> " + esc(j.dataset.pos || "") +
            (j.dataset.was ? "<span>in for " + esc(j.dataset.was) + "</span>" :
             j.classList.contains("q") ? '<span class="q">questionable</span>' : "");
          document.body.appendChild(tip);
          var w = tip.getBoundingClientRect().width;
          tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px";
          tip.style.top = (r.top - tip.getBoundingClientRect().height - 8) + "px";
        }, 220);
      });
      document.addEventListener("pointermove", function (e) {
        if (hold && !tip && Math.hypot(e.clientX - x0, e.clientY - y0) > 8) hide();
      });
      ["pointerup", "pointercancel", "scroll"].forEach(function (ev) { document.addEventListener(ev, hide, true); });
      document.addEventListener("contextmenu", function (e) {
        if (e.target.closest && e.target.closest("#qsearch .qsj")) e.preventDefault();
      });
    })();
    /* what can sink his legs this week, said in full on his card */
    function riskList(club, id) {
      var rs = typeof qbRisks === "function" ? qbRisks(club, id) : [];
      if (!rs.length) return "";
      return '<div class="qsrisk"><span>Consider</span>' + rs.map(function (x) {
        return "<p><b>" + esc(x.say) + "</b><small>" + esc(x.why) + "</small></p>"; }).join("") + "</div>";
    }
    /* both clubs' injury reports, his club first, each split offense and
       defense, the worst first (Jose, Sep 29, 2026) */
    function injList(gid, mine, theirs) {
      var all = ((typeof ALERTS === "object" && ALERTS && ALERTS[gid]) || {}).inj || [];
      var OFF = /^(QB|RB|FB|WR|TE|OT|OG|OL|G|T|C|LS|K|PK|P)$/;
      var RANK = { "Out": 0, "Injured Reserve": 1, "Suspension": 1, "Doubtful": 2, "Questionable": 3 };
      var TAG = { "Out": ["out", "OUT"], "Injured Reserve": ["ir", "IR"], "Suspension": ["ir", "SUSP"], "Doubtful": ["d", "D"], "Questionable": ["q", "Q"] };
      var side = function (club) {
        var men = all.filter(function (x) { return x.t === club; })
          .sort(function (a, b) { return (a.s in RANK ? RANK[a.s] : 9) - (b.s in RANK ? RANK[b.s] : 9); });
        var rows = function (list) {
          return list.length ? list.map(function (x) {
            var tg = TAG[x.s] || ["q", x.s];
            return "<p><i>" + esc(x.p) + "</i><span>" + esc(x.n) + '</span><b class="' + tg[0] + '">' + tg[1] + "</b></p>";
          }).join("") : '<div class="none">None</div>';
        };
        return "<div><h5>" + esc(club) + "</h5><h6>OFFENSE</h6>" + rows(men.filter(function (x) { return OFF.test(x.p); })) +
          "<h6>DEFENSE</h6>" + rows(men.filter(function (x) { return !OFF.test(x.p); })) + "</div>";
      };
      return '<div class="qsinj">' + side(mine) + side(theirs) + "</div>";
    }
    function formation(gid, mine, theirs) {
      var g = (LU || {})[gid] || {}, o = (g[mine] || {}).off, d = (g[theirs] || {}).def;
      if (!o || !o.length || !d || !d.length) return "";
      var cut = function (list, ps) { return list.filter(function (m) { return ps.indexOf(m.p) >= 0; }); };
      var spots = [], outs = 0, qs = 0;
      var put = function (m, x, y, club) {
        if (!m) return;
        if (m.s === "out") outs++; else if (m.s === "q") qs++;
        spots.push('<i class="qsj' + (m.s ? " " + m.s : "") + '" data-nm="' + esc(m.nm || "") + '" data-pos="' + esc(SPOTNAME(m.k, m.p)) +
          '" data-was="' + esc(m.was || "") + '" style="left:' + x + "%;top:" + y + "px;background-image:url(ico/jersey/" +
          esc(String(club).toLowerCase()) + '.png)"><em' + (m.n ? "" : ' class="pos"') + ">" +
          /* a man signed this week has no number yet: his spot is written instead */
          esc(m.n || SPOTNAME(m.k, m.p)) + "</em></i>");
      };
      // every man in his named spot off ESPN's chart (lt, lg, c ... lcb, fs);
      // the defense faces the offense, so its left is the offense's right
      /* the formations as they line up (Jose, Sep 28, 2026): on offense seven
         on the line -- five linemen, the tight end on the right, the X
         receiver split left -- the Z and the slot a step off it, the passer
         under the centre and the back behind him. On defense a 4-3 is four
         down, the strong-side backer over the tight end and the strong safety
         his side; a 3-4 is two ends and the nose with its outside backers up
         on the edges. The defense faces the offense, so its left is the
         offense's right. */
      var three4 = d.some(function (m) { return m.k === "nt" || m.k === "lilb"; });
      /* every defender squared up on an offensive spot, the same spacing as
         the line across from him (Jose, Sep 28, 2026: "why is defense
         randomly spaced") */
      /* the NFL's own diagrams (Jose, Sep 28, 2026, "Meet the defense"):
         a 4-3 is DE DT DT DE even across the line, three backers even behind
         them, then CB S S CB in one row; a 3-4 is DE DT DE, four backers in
         one row with the corners out wide on it, the two safeties deep */
      /* no fullback in the set: one back, offset to the two-receiver side;
         the tight end on the other side, next to the left tackle, with the X
         split outside him (Jose, Sep 28, 2026) */
      var OFFX = { lt: 30, lg: 38, c: 46, rg: 54, rt: 62, te: 22, wr1: 5, wr2: 95, wr3: 80, qb: 46, rb: 56, fb: 56 };
      var OFFY = { lt: 58, lg: 58, c: 58, rg: 58, rt: 58, te: 58, wr1: 58, wr2: 46, wr3: 46, qb: 32, rb: 6, fb: 6 };
      var DX = three4
        ? { rde: 30, nt: 46, lde: 62, slb: 22, rolb: 22, rilb: 38, lilb: 54, mlb: 46, wlb: 70, lolb: 70,
            rcb: 5, lcb: 95, ss: 34, fs: 58 }
        : { rde: 22, rdt: 38, ldt: 54, lde: 70, slb: 30, mlb: 46, wlb: 62,
            rcb: 5, ss: 32, fs: 60, lcb: 95 };
      var DY = three4
        ? { rde: 92, nt: 92, lde: 92, wlb: 122, rolb: 122, rilb: 122, lilb: 122, mlb: 122, slb: 122, lolb: 122,
            rcb: 122, lcb: 122, fs: 152, ss: 152 }
        : { rde: 92, rdt: 92, ldt: 92, lde: 92, wlb: 122, mlb: 122, slb: 122,
            rcb: 152, fs: 152, ss: 152, lcb: 152 };
      var X = {}, Y = {};
      [OFFX, DX].forEach(function (m) { Object.keys(m).forEach(function (k) { X[k] = m[k]; }); });
      [OFFY, DY].forEach(function (m) { Object.keys(m).forEach(function (k) { Y[k] = m[k]; }); });
      var place = function (list, club) {
        list.forEach(function (m) {
          var k = m.k || "";
          if (X[k] === undefined || Y[k] === undefined) return;
          put(m, X[k], Y[k], club);
        });
      };
      place(o, mine);
      place(d, theirs);
      var key = (outs ? '<i style="border-color:#ff3b30"></i>starter out, backup in' : "") +
                (qs ? '<i style="border-color:#ffd60a"></i>questionable' : "");
      var shut = false;
      try { shut = localStorage.getItem("arena.qsform") === "shut"; } catch (e) {}
      return '<div class="qsform' + (shut ? " shut" : "") + '"><span class="qshd" onclick="qsFold(this)">' + esc(mine) + " offense vs " + esc(theirs) +
        ' defense<button type="button" class="qsfold" aria-label="Fold the lineup"><svg viewBox="0 0 24 24" aria-hidden="true"><polygon points="5,9 12,16 19,9" fill="currentColor"/></svg></button></span>' +
        '<div class="qsfield"><div class="los"></div>' + spots.join("") + "</div>" + (key ? '<div class="qskey">' + key + "</div>" : "") +
        injList(gid, mine, theirs) + "</div>";
    }
    function card(id) {
      var q = DATA.qbs[id]; if (!q) return "";
      var yd = 0, p = 0, ru = 0, hit = 0, priced = 0, wins = 0, losses = 0;
      q.g.forEach(function (g) {
        yd += g.yd; p += g.p; ru += g.ru; if (g.p > 0) hit++;
        if (/^W/.test(g.r)) wins++; else if (/^L/.test(g.r)) losses++;
      });
      var h = '<div class="qscard"><div class="qswho">' + face(id, q.lg) + '<div><div class="qsnm">' + esc(q.n) +
        '</div><div class="qssub">' + esc(q.t) + " · QB" + (q.g.length ? " · " + wins + "–" + losses : "") + "</div></div></div>";
      h += '<div class="qssea"><div><b>' + yd + "</b><span>Pass yds</span></div><div><b>" + p + "</b><span>PTD</span></div><div><b>" +
           ru + "</b><span>RTD</span></div><div><b>" + hit + "/" + q.g.length + "</b><span>1+ PTD</span></div></div>";
      if (q.g.length) {
        h += '<div class="qsh">This season</div><table><tr><th>Date</th><th>Opp</th><th class="r">Yds</th><th class="r">PTD</th><th class="r">RTD</th><th class="r">1+ PTD</th></tr>';
        q.g.forEach(function (g) {
          var d = new Date(g.d).toLocaleDateString("en-US", { month: "numeric", day: "numeric", timeZone: "America/New_York" });
          h += "<tr><td>" + d + "</td><td>" + (g.h ? "vs " : "@ ") + esc(g.o) + (g.r ? " · " + esc(g.r.split(" ")[0]) : "") +
               '</td><td class="r">' + g.yd + '</td><td class="r">' + g.p + '</td><td class="r">' + g.ru + '</td><td class="r"><span class="qspx ' +
               band(g.px) + '">' + show(g.px) + "</span> " + (g.p > 0 ? '<span class="ok">✓</span>' : '<span class="no">✕</span>') + "</td></tr>";
        });
        h += "</table>";
      }
      var nx = q.nx;
      if (nx) {
        /* under way: it says so, and gives way to next week's once final */
        h += '<div class="qsh">' + (Date.parse(nx.d) <= Date.now() ? "Live · " : "Next · ") + (nx.h ? "vs " : "@ ") + esc(nx.o) + " · " + esc(when(nx.d)) + "</div><div class=\"qsnext\">" +
          '<div class="qstile"><span>1+ PTD</span><b class="' + band(nx.px) + '">' + (nx.px ? show(nx.px) : "not posted") + "</b></div>" +
          '<div class="qstile"><span>' + esc(nx.o) + " allows</span><b>" + (nx.al === null || nx.al === undefined ? "—" : nx.al + " PTD/g") + "</b></div>" +
          '<div class="qstile"><span>Weather</span><b>' + esc(wxShort(nx.wx)) + "</b></div></div>" +
          riskList(q.t, id) + formation(nx.gid, q.t, nx.o);
        var one = slipLegs([id]).length;
        h += '<button type="button" class="qsadd"' + (one ? "" : " disabled") + ">" +
          (one ? "Add 1+ PTD to betslip" : "No price posted yet") + "</button>";
      } else {
        h += '<div class="qsnote">No game on the board for him this week.</div>';
      }
      return h + "</div>";
    }
    function parlay(ids) {
      var d = 1, chance = 1, notes = [], priced = 0;
      var legs = ids.map(function (id) {
        var q = DATA.qbs[id]; if (!q) return "";
        var nx = q.nx, px = nx && nx.px ? nx.px : "", last = q.g[0];
        var hits = q.g.map(function (g) { return g.p > 0 ? "✓" : "✕"; }).reverse().join("");
        var hit = q.g.filter(function (g) { return g.p > 0; }).length;
        var dd = dec(px);
        if (dd) { d *= dd; chance *= 1 / dd; priced++; }
        var last2 = typeof famName === "function" ? famName(q.n) : q.n.split(" ").slice(-1)[0];
        if (!nx) notes.push(last2 + " has no game this week.");
        else {
          if (!px) notes.push(last2 + "’s price isn’t posted yet.");
          if (num(px) !== null && num(px) <= -600) notes.push(last2 + " is −600 or longer.");
          if (nx.inj) notes.push(last2 + " is " + nx.inj.toLowerCase() + ".");
          if (badWx(nx.wx)) notes.push(last2 + ": " + wxSay(nx.wx) + ".");
        }
        var slots = {};
        q.g.forEach(function (g) { slots[slotSay(g.sl)] = (slots[slotSay(g.sl)] || 0) + 1; });
        return '<div class="qsleg">' + face(id, q.lg) + '<div><div class="n2">' + esc(q.n) + '</div><div class="rec"><span class="ok">' +
          hits.replace(/✕/g, '</span><span class="no">✕</span><span class="ok">') + "</span> " + hit + "/" + q.g.length +
          (nx ? " · next " + (nx.h ? "vs " : "@ ") + esc(nx.o) + " " + esc(when(nx.d)) : "") + '</div></div><div class="qspx ' + band(px) + '">' +
          (px ? show(px) : "—") + "</div></div>";
      }).join("");
      var price = priced === ids.length && priced ? (d >= 2 ? "+" + Math.round((d - 1) * 100) : "−" + Math.round(100 / (d - 1))) : "—";
      var h = '<div class="qscard"><div class="qsh" style="margin-top:0">1+ PTD parlay · this week</div>' + legs +
        '<div class="qstot"><div><b>' + ids.length + '</b><span>Legs</span></div><div><b class="pg">' + show(price === "—" ? "" : price) + '</b><span>Parlay</span></div><div><b>' +
        (priced === ids.length && priced ? Math.round(chance * 100) + "%" : "—") + "</b><span>All hit</span></div></div>";
      if (notes.length) h += '<div class="qsnote">' + notes.map(esc).join("<br>") + "</div>";
      var n = slipLegs(ids).length;
      h += '<button type="button" class="qsadd"' + (n ? "" : " disabled") + ">" +
        (!n ? "No prices posted yet" : n === ids.length ? "Add to betslip" : "Add " + n + " of " + ids.length + " to betslip") + "</button>";
      return h + "</div>";
    }
    /* each man's 1+ PTD for his next game, price and id off the board itself;
       a man whose price is not posted is left off */
    function slipLegs(ids) {
      var out = [];
      ids.forEach(function (id) {
        var q = DATA.qbs[id], nx = q && q.nx;
        if (!nx || !nx.gid) return;
        /* the slip is for games still to come: one under way is never added,
           the same as the board locks its prices at kickoff (audit, Sep 28) */
        if (Date.parse(nx.d) <= Date.now()) return;
        var side = nx.h ? 1 : 0;
        var r0 = ((((typeof PROPS === "object" && PROPS[nx.gid]) || {}).ptd || [])[side] || [])[0];
        if (!r0 || !r0[0] || !r0[1]) return;
        var row = null;
        (typeof SCHED === "object" ? SCHED : []).forEach(function (g) { if (String(g[1]) === String(nx.gid)) row = g; });
        var t = new Date(nx.d).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" });
        out.push({ oid: r0[1], o: r0[0], g: nx.gid, gn: row ? row[3] + " @ " + row[4] : "",
                   l: (typeof famName === "function" ? famName(q.n) : q.n) + " 1+ PTD \u00b7 " + t });
      });
      return out;
    }
    out.addEventListener("click", function (e) {
      var b = e.target.closest(".qsadd");
      if (!b || b.disabled || !window.addLegs) return;
      var n = window.addLegs(slipLegs(picked));
      b.textContent = n ? "Added " + n + " to betslip" : "No prices posted yet";
      b.classList.add("qsadd--done");
    });

    /* ---- hold a QB's face: his season, game by game (Jose, Oct 3, 2026) ----
       Half a second on an NFL card's face lifts his season over the blurred
       board, the way theScore's long press does: the record, yards a game,
       touchdowns, then each game -- result, opponent, passing yards, the
       margin over the other passer, passing and rushing touchdowns. A finger
       that moves is a scroll or a swipe, and the hold lets it go. */
    /* the little tap a hold gives, where the phone allows it: Android does;
       an iPhone lets a page buzz only as a finger lands or lifts, never half
       a second into a hold (Jose, Oct 8, 2026) */
    function buzz() { if (navigator.vibrate) navigator.vibrate(10); }
    var pop = document.createElement("div");
    pop.className = "qblog"; pop.hidden = true;
    document.body.appendChild(pop);
    function etDay(iso) { return new Date(iso).toLocaleDateString("en-US", { month: "numeric", day: "numeric", timeZone: "America/New_York" }); }
    /* a college passer's season is its own file, so the NFL search stays the
       NFL's (Jose, Oct 8, 2026: "add the record to the face of CFB like nfl") */
    var CF = null;
    function cfLoad() {
      if (!CF) CF = fetch("qbsearch_cfb.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
        .then(function (j) { return (j && j.qbs) || {}; }).catch(function () { CF = null; return {}; });
      return CF;
    }
    /* the moneyline the club closed at, the spread under it: the line green
       when the club won, the spread green when it covered. A moneyline past
       three digits says nothing and is left out (Jose, Oct 28, 2026) */
    function mlCell(g) {
      var ml = g.ml, sp = g.sp, sc = /(\d+)-(\d+)/.exec(g.r || ""), w = /^W/.test(g.r || ""), l = /^L/.test(g.r || "");
      var mt = ml === undefined || ml === null || Math.abs(ml) >= 1000 ? '<span class="ql-dash">—</span>'
        : '<span class="' + (w ? "up" : l ? "dn" : "") + '">' + (ml > 0 ? "+" : "−") + Math.abs(ml) + '</span>';
      var st = "";
      if (sp !== undefined && sp !== null) {
        var cv = sc ? (+sc[1] - +sc[2]) + sp : 0;
        st = '<small class="ql-sp ' + (cv > 0 ? "up" : cv < 0 ? "dn" : "") + '">' + (sp > 0 ? "+" : sp < 0 ? "−" : "") + (sp ? Math.abs(sp) : "PK") + '</small>';
      }
      return '<td class="ql-n ql-ml">' + mt + st + '</td>';
    }
    function seasonOf(id, qs) {
      var q = qs[id];
      if (!q) return "";
      /* the club's whole season: a game another passer started is on his
         card too, with that man's face and name, so a lost job or a missed
         start shows (Jose, Oct 28, 2026: "we need to see the entire season") */
      var mine = {}, games = (q.g || []).map(function (g) { mine[g.d] = 1; return { g: g, by: id, bn: q.n }; });
      Object.keys(qs).forEach(function (k) {
        var x = qs[k];
        if (k === id || x.t !== q.t || x.lg !== q.lg) return;
        (x.g || []).forEach(function (g) { if (!mine[g.d]) { mine[g.d] = 1; games.push({ g: g, by: k, bn: x.n }); } });
      });
      games.sort(function (a, b) { return a.g.d < b.g.d ? -1 : 1; });
      var tot = { yd: 0, p: 0, ru: 0, w: 0, l: 0 }, own = 0;
      var rows = games.map(function (G) {
        var g = G.g, me = G.by === id;
        var oy = null, on = "";
        Object.keys(qs).forEach(function (k) {
          var x = qs[k];
          if (x.t !== g.o) return;
          (x.g || []).forEach(function (y) { if (y.d === g.d && y.o === q.t) { oy = y.yd; on = x.n; } });
        });
        var w = /^W/.test(g.r || ""), m = oy === null ? null : (g.yd || 0) - oy;
        if (me) { own++; tot.yd += g.yd || 0; tot.p += g.p || 0; tot.ru += g.ru || 0; if (w) tot.w++; else if (/^L/.test(g.r || "")) tot.l++; }
        var lastOn = on ? (typeof famName === "function" ? famName(on) : on.split(" ").pop()) : "";
        return '<tr' + (me ? "" : ' class="ql-other"') + '><td class="ql-d">' + etDay(g.d) + '</td>' +
          '<td><span class="ql-wl ' + (w ? "w" : "l") + '">' + esc((g.r || " ").charAt(0)) + '</span> <span class="ql-sc">' + esc(String(g.r || "").slice(2)) + '</span></td>' +
          '<td class="ql-o">' + (g.h ? "vs " : "@ ") + esc(g.o) + '</td>' +
          mlCell(g) +
          '<td class="ql-q">' + face(G.by, q.lg) + '</td>' +
          '<td class="ql-n">' + (g.yd || 0) + '</td>' +
          '<td class="ql-n ' + (m > 0 ? "up" : m < 0 ? "dn" : "") + '">' + (m === null ? "—" : (m > 0 ? "+" : m < 0 ? "−" : "") + Math.abs(m)) + (lastOn ? "<i>" + esc(lastOn) + "</i>" : "") + '</td>' +
          '<td class="ql-n"><b' + ((g.p || 0) > 0 ? ' class="hit"' : "") + '>' + (g.p || 0) + '</b></td>' +
          '<td class="ql-n"><b' + ((g.ru || 0) > 0 ? ' class="hit"' : "") + '>' + (g.ru || 0) + '</b></td></tr>';
      }).join("");
      var n = own || 1, nx = q.nx;
      var next = nx ? "next: " + (nx.h ? "vs " : "@ ") + esc(nx.o) + ", " + new Date(nx.d).toLocaleString("en-US", { weekday: "short", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }) : "";
      return '<div class="ql-card"><div class="ql-hd">' + face(id, q.lg) + '<div><b>' + esc(q.n) + '</b><i>' + esc(q.t || "") + (next ? " · " + next : "") + '</i></div></div>' +
        '<div class="ql-sum"><div><b>' + tot.w + "-" + tot.l + '</b><span>Record</span></div><div><b>' + Math.round(tot.yd / n) + '</b><span>Yds / game</span></div>' +
        '<div><b>' + tot.p + '</b><span>Pass TD</span></div><div><b>' + tot.ru + '</b><span>Rush TD</span></div></div>' +
        (games.length ? '<table class="ql-t"><tr><th>Date</th><th>Result</th><th>Opp</th><th>ML<br>Sprd</th><th>QB</th><th>Yds</th><th>H2H</th><th>PTD</th><th>RTD</th></tr>' + rows + '</table>'
                      : '<div class="ql-none">No games played yet</div>') + '</div>';
    }
    function popOpen(id, at, lg) {
      (lg === "cfb" ? cfLoad() : load().then(function () { return DATA.qbs; })).then(function (qs) {
        var html = seasonOf(id, qs);
        if (!html) return;
        pop.innerHTML = html; pop.hidden = false; openedAt = Date.now();
        /* over the card he is holding, not the top of the screen (Jose, Oct 3,
           2026: "I told you where I wanted it") */
        var cd = pop.querySelector(".ql-card");
        if (at && cd) {
          /* the card's own size: the face and name are already on it, so the
             season sits in its place, scrolling inside if it runs long */
          cd.classList.add("ql-card--in");
          cd.style.position = "fixed"; cd.style.left = at.left + "px"; cd.style.width = at.width + "px";
          cd.style.top = at.top + "px"; cd.style.height = at.height + "px"; cd.style.maxHeight = "none";
        }
        document.documentElement.classList.add("qblog-on");
      });
    }
    function popClose() { pop.hidden = true; document.documentElement.classList.remove("qblog-on"); }
    var openedAt = 0;
    /* the lift that ends the hold can land as a tap on the backdrop: taps in
       the first moment after it opens do not close it */
    pop.addEventListener("click", function (e) { if (Date.now() - openedAt > 600 && !e.target.closest(".ql-card")) popClose(); });
    var hold = null, hx = 0, hy = 0, held = false;
    /* pointer events, which an iPhone reports for a held finger the same as
       a mouse; a move of more than a few pixels, or the page taking the
       finger for a scroll (pointercancel), lets it go */
    document.addEventListener("pointerdown", function (e) {
      var SEL = '.gcard[data-lg="nfl"] img.qbface, .gcard[data-lg="college-football"] img.qbface';
      var im = e.target.closest && e.target.closest(SEL);
      /* the right man's face sits under the hide corner: look through it to
         the face (the corner keeps its own drag; a hold that never moves is
         not a drag) */
      if (!im && document.elementsFromPoint) {
        im = document.elementsFromPoint(e.clientX, e.clientY).filter(function (x) {
          return x.matches && x.matches(SEL);
        })[0] || null;
      }
      held = false;
      clearTimeout(hold); hold = null;
      /* a finger's hold is the card's one hold now (31-app-2, holdSwipe):
         lifted in place it opens this, slid left it hides. This timer is
         the mouse's alone, so the two never both fire (Dec 16, 2026) */
      if (!im || !e.isPrimary || e.pointerType !== "mouse") return;
      /* a college face may be a picture from anywhere: the man is the card's own
         passer on that side, never the picture's name */
      var card = im.closest(".gcard"), cfb = card.dataset.lg === "college-football";
      var cr = card.getBoundingClientRect();
      var m = cfb ? [0, e.clientX < cr.left + cr.width / 2 ? card.dataset.lqbid : card.dataset.rqbid]
                  : /face\/nfl\/(\d+)\.png/.exec(im.getAttribute("src") || "");
      if (!m || !m[1]) return;
      /* only the face's own section: not the strip with the travel mark and the
         record above it, not the name and price under it (Jose, Oct 3, 2026) */
      var r = im.getBoundingClientRect(), fy = (e.clientY - r.top) / (r.height || 1);
      if (fy < 0.17 || fy > 0.78) return;
      hx = e.clientX; hy = e.clientY;
      hold = setTimeout(function () { hold = null; held = true; buzz(); popOpen(m[1], null, cfb ? "cfb" : "nfl"); }, 450);
    }, true);
    document.addEventListener("pointermove", function (e) {
      if (hold && (Math.abs(e.clientX - hx) > 12 || Math.abs(e.clientY - hy) > 12)) { clearTimeout(hold); hold = null; }
    }, true);
    ["pointerup", "pointercancel"].forEach(function (k) {
      document.addEventListener(k, function () { clearTimeout(hold); hold = null; }, true);
    });
    /* the tap that ends a hold is not also a tap on the card */
    document.addEventListener("click", function (e) { if (held) { held = false; e.stopPropagation(); e.preventDefault(); } }, true);
    document.addEventListener("contextmenu", function (e) { if (e.target.closest && e.target.closest("img.qbface")) e.preventDefault(); });
    window._qbLog = popOpen;

    /* ---- hold a fighter's record: his whole career (Jose, Oct 8, 2026) ----
       Half a second on the record over a UFC face lifts his pro record over
       the blurred board: the path through the promotions, the streak and his
       UFC record with CUT RISK, every fight newest first with its odds. The
       career is ufc_records.json, written by build/ufc_records.py; the NEXT
       row is read off the card he is holding, so its price is the live one. */
    var RH = null, rhPop = document.createElement("div");
    rhPop.className = "rh-pop"; rhPop.hidden = true;
    document.body.appendChild(rhPop);
    function rhLoad() {
      if (!RH) RH = fetch("ufc_records.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).catch(function () { RH = null; return {}; });
      return RH;
    }
    var RHLB = { 115: "Strawweight", 125: "Flyweight", 135: "Bantamweight", 145: "Featherweight", 155: "Lightweight",
                 170: "Welterweight", 185: "Middleweight", 205: "Light Heavyweight", 265: "Heavyweight" };
    function rhOpen(card, side) {
      var mine = side === "l" ? "lf" : "rf", his = side === "l" ? "rf" : "lf";
      var id = card.dataset[mine + "id"];
      rhLoad().then(function (all) {
        var x = all && all[id];
        /* a man ufc_records.json does not hold -- every boxer (box:<slug>)
           and a UFC debutant -- still gets his card: his face, his name and
           the bout in front of him. The hold read only UFC records, so on a
           boxing night a held face did nothing at all (Jose, Dec 4, 2026) */
        if (!x) {
          if (!id) return;
          var nm = card.dataset[mine] || "";
          var src = /^box:/.test(id) ? "faces/box/" + id.slice(4) + ".jpg" : facePic(id);
          x = { head: '<h3><img class="rh-hf" src="' + src + '" alt="" onerror="var s=document.createElement(\'span\');s.className=this.className;this.replaceWith(s)">' +
                  esc(nm) + "</h3>", path: "", st: /^box:/.test(id) ? "Boxing" : "UFC debut", chips: "", loss: "", rows: "", uw: /^box:/.test(id) ? "1" : "" };
        }
        var kick = card.dataset.kick ? new Date(card.dataset.kick) : null;
        var tue = kick && kick.toLocaleDateString("en-US", { weekday: "short", timeZone: "America/New_York" }) === "Tue";
        var lbm = /(\d{3})/.exec(card.dataset.wt || ""), lb = lbm ? +lbm[1] : null;
        /* his price: the price on his own half of the card */
        var slots = card.querySelectorAll(".gml");
        var slot = slots[side === "l" ? 0 : slots.length - 1];
        var pm = slot && /[+−-]\d{3,}/.exec(slot.textContent || "");
        var price = pm ? pm[0].replace("−", "-") : "–";
        var opp = card.dataset[his] || "", oid = card.dataset[his + "id"];
        var tags = '<span class="rh-tg">' + (/^box:/.test(id) ? "BOX" : tue ? "DWCS" : "UFC") + "</span>";
        if (lb && x.lb && RHLB[lb] && Math.abs(lb - x.lb) >= 10) {
          tags += '<span class="rh-tg rh-wc">' + (lb > x.lb ? "&#8593; UP TO " : "&#8595; DOWN TO ") + lb + "</span>";
        }
        /* missed weight and short notice for this bout, off the event's page */
        if (kick && x.nx) {
          [0, -1, 1].forEach(function (k) {
            var d = new Date(kick.getTime() + k * 864e5).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
            if (x.nx[d] && tags.indexOf(x.nx[d]) < 0) tags += x.nx[d];
          });
        }
        var when = kick ? kick.toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" }) + " '" + String(kick.getFullYear()).slice(2) : "";
        /* a bout already over reads like every other fight on his list */
        var fw = card.dataset.fwin || "", wl = "";
        if (fw === "l" || fw === "r") wl = fw === side ? '<b class="rh-w">W</b>' : '<b class="rh-l">L</b>';
        else if (fw === "d") wl = '<b class="rh-d">D</b>';
        else if (fw === "nc") wl = '<b class="rh-nc">NC</b>';
        var res = wl && card.dataset.fres ? esc(card.dataset.fres) + " · " : "";
        var next = (wl ? '<div class="rh-r">' + wl : '<div class="rh-r rh-nx"><b class="rh-nxb"><svg width="8" height="9" viewBox="0 0 8 9"><path d="M1 .5 7.5 4.5 1 8.5Z" fill="#fff"/></svg></b>') +
          '<div class="rh-o"><div>' + (oid ? '<img class="rh-fc" src="' + (/^box:/.test(oid) ? "faces/box/" + oid.slice(4) + ".jpg" : facePic(oid)) + '" alt="" onerror="var s=document.createElement(\'span\');s.className=this.className;this.replaceWith(s)">' : '<span class="rh-fc"></span>') +
          esc(opp) + tags + "</div><small>" + (res || (lb && RHLB[lb] ? RHLB[lb] + " · " : "")) + when + "</small></div>" +
          '<div class="rh-od">' + esc(price === "–" || !window.shortOdds ? price : window.shortOdds(price)) + "</div></div>";
        /* once the bout is settled, ufc_records.py lists it with the rest;
           the card's own row would say it a second time */
        if (x.last && kick && opp) {
          var sn = function (s) {
            var w = String(s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
              .replace(/[.']/g, "").replace(/-/g, " ").split(/\s+/).filter(function (b) { return b && !/^(jr|sr|ii|iii)$/.test(b); });
            return w.length ? w[w.length - 1] : "";
          };
          var day = kick.toLocaleDateString("en-CA", { timeZone: "America/New_York" });
          var gap = Math.abs(new Date(x.last[1]) - new Date(day)) / 864e5;
          var dupe = x.last[0] === sn(opp) && gap <= 1;
          if (dupe) next = "";
        }
        var path = x.path, chips = x.chips, nowOdds = next ? "" : price;
        if (tue) {
          path += '<div class="rh-t rh-deb"><b>DWCS</b><span>Tue</span><small>' + when.replace(/ '\d+$/, "") + "</small></div>";
          chips = '<span class="rh-chip rh-dw">DWCS TUESDAY</span>' + chips;
        } else if (!x.uw && !x.ul) {
          path += '<div class="rh-t rh-deb"><b>0-0</b><span>UFC</span><small>debut</small></div>';
          chips = '<span class="rh-chip rh-debc">UFC DEBUT</span>' + chips;
        }
        rhPop.innerHTML = '<div class="rh-card">' + x.head + '<div class="rh-path">' + path + "</div>" +
          '<div class="rh-st">' + x.st + chips + "</div>" + x.loss +
          '<div class="rh-hd"><span></span><span>Opponent</span><span>Odds</span></div>' +
          '<div class="rh-list">' + next + x.rows + "</div></div>";
        /* his record's odds come written by ufc_records.py; the eye's form is the board's one formatter */
        /* the settled row carries no price of its own: the card's is his */
        var od0 = rhPop.querySelector(".rh-list .rh-od");
        if (nowOdds && nowOdds !== "–" && od0 && od0.textContent.trim() === "–") od0.textContent = nowOdds;
        if (window.shortOdds) rhPop.querySelectorAll(".rh-od").forEach(function (e) { var t = e.textContent.trim(); if (/^[+\-\u2212]?\d+$/.test(t)) e.textContent = window.shortOdds(t); });
        rhPop.hidden = false; rhAt = Date.now();
        document.documentElement.classList.add("qblog-on");
      });
    }
    function rhClose() { rhPop.hidden = true; document.documentElement.classList.remove("qblog-on"); }
    var rhAt = 0, rhHold = null, rhX = 0, rhY = 0, rhHeld = false;
    rhPop.addEventListener("click", function (e) { if (Date.now() - rhAt > 600 && !e.target.closest(".rh-card")) rhClose(); });
    /* his face, the same section the NFL card's hold uses (Jose, Oct 8,
       2026: "Is that where it is on the NFL?"): looked through whatever
       sits over it, and only the face itself -- not the strip above it or
       the name and price under it */
    function rhAtPoint(x, y) {
      var im = (document.elementsFromPoint ? document.elementsFromPoint(x, y) : []).filter(function (el) {
        return el.matches && el.matches('.gcard[data-sport="mma"] img.ffab');
      })[0];
      if (!im) return null;
      var r = im.getBoundingClientRect(), fy = (y - r.top) / (r.height || 1);
      return fy < 0.17 || fy > 0.78 ? null : im;
    }
    document.addEventListener("pointerdown", function (e) {
      rhHeld = false; clearTimeout(rhHold); rhHold = null;
      /* the mouse's alone: a finger's hold is the card's (holdSwipe) */
      if (!e.isPrimary || !rhPop.hidden || e.pointerType !== "mouse") return;
      var f = rhAtPoint(e.clientX, e.clientY);
      if (!f) return;
      /* his half of the card is his side: the left face is the left man */
      var card = f.closest(".gcard");
      if (!card) return;
      var cr = card.getBoundingClientRect(), fr = f.getBoundingClientRect();
      var side = (fr.left + fr.width / 2) < (cr.left + cr.width / 2) ? "l" : "r";
      rhLoad();
      rhX = e.clientX; rhY = e.clientY;
      rhHold = setTimeout(function () { rhHold = null; rhHeld = true; buzz(); rhOpen(card, side); }, 450);
    }, true);
    document.addEventListener("pointermove", function (e) {
      if (rhHold && (Math.abs(e.clientX - rhX) > 12 || Math.abs(e.clientY - rhY) > 12)) { clearTimeout(rhHold); rhHold = null; }
    }, true);
    ["pointerup", "pointercancel"].forEach(function (k) {
      document.addEventListener(k, function () { clearTimeout(rhHold); rhHold = null; }, true);
    });
    document.addEventListener("click", function (e) { if (rhHeld) { rhHeld = false; e.stopPropagation(); e.preventDefault(); } }, true);
    window._rhOpen = rhOpen;
    /* with a hold's card up, the board under it stays put: a finger moves only
       the card's own list, and the board never scrolls behind it (Jose, Oct 8,
       2026: "The scroll happened when the modal is open"). A list at its top
       or bottom is held there rather than handing the drag to the board. */
    var lockY = 0;
    document.addEventListener("touchstart", function (e) {
      if (e.touches && e.touches[0]) lockY = e.touches[0].clientY;
    }, { passive: true, capture: true });
    document.addEventListener("touchmove", function (e) {
      if (!document.documentElement.classList.contains("qblog-on")) return;
      var sc = e.target.closest && e.target.closest(".rh-list, .ql-card");
      var y = e.touches && e.touches[0] ? e.touches[0].clientY : lockY, dy = y - lockY;
      lockY = y;
      if (sc && sc.scrollHeight > sc.clientHeight + 1) {
        var atTop = sc.scrollTop <= 0, atEnd = sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 1;
        if (!((dy > 0 && atTop) || (dy < 0 && atEnd))) return;
      }
      if (e.cancelable) e.preventDefault();
    }, { passive: false, capture: true });
    document.addEventListener("wheel", function (e) {
      if (document.documentElement.classList.contains("qblog-on") && !(e.target.closest && e.target.closest(".rh-list, .ql-card"))) e.preventDefault();
    }, { passive: false, capture: true });
    /* the board never zooms (Jose, Oct 3, 2026: "I don't want it to zoom").
       iPhone Safari ignores user-scalable=no, so the pinch is refused, and a
       page that is zoomed anyway is snapped back to its own size by writing
       the viewport tag again */
    ["gesturestart", "gesturechange"].forEach(function (k) { document.addEventListener(k, function (e) { e.preventDefault(); }, { passive: false }); });
    document.addEventListener("touchmove", function (e) { if (e.touches && e.touches.length > 1) e.preventDefault(); }, { passive: false });
    function unzoom() {
      var vv = window.visualViewport, m = document.querySelector('meta[name="viewport"]');
      if (!vv || !m || vv.scale <= 1.01) return;
      var c = m.getAttribute("content");
      m.setAttribute("content", c.replace(/maximum-scale=[\d.]+/, "maximum-scale=1.0001"));
      setTimeout(function () { m.setAttribute("content", c); }, 50);
    }
    if (window.visualViewport) window.visualViewport.addEventListener("resize", unzoom);
    unzoom();
    /* the bars sit on the glass's bottom, not the page's: iOS can leave the
       layout viewport shorter than the screen (after a keyboard, or with a
       call running), and a fixed bar then floats halfway up the board
       (Jose, Oct 6, 2026: "what's up with the NAV?"). The gap between the two
       is measured and the bars are dropped by it. */
    /* and against the screen itself: the bar floated up again with no call
       on (Jose, Oct 6, 9:09 PM), so iOS had shrunk both viewports alike and
       the gap above read nothing. What the page loses against the screen,
       past what it lost when it opened, is put back under the bars -- never
       while he is typing, when the keyboard is meant to take that room */
    var GAP0 = null;
    function typing() {
      var a = document.activeElement;
      return !!a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.isContentEditable);
    }
    function keepBars() {
      var vv = window.visualViewport, drop = 0;
      if (vv) {
        var gap = Math.round(vv.offsetTop + vv.height - window.innerHeight);
        if (gap > 2) drop = gap;
      }
      var lost = (screen.height || 0) - window.innerHeight;
      if (GAP0 === null && !typing()) GAP0 = lost;
      if (!drop && !typing() && GAP0 !== null && lost - GAP0 > 40) drop = lost - GAP0;
      document.documentElement.style.setProperty("--vvdrop", drop + "px");
      /* never past the glass: the screen-loss guess pushed the nav half off
         the bottom edge (Jose, Oct 24, 2026: "why is the nav smushed at the
         bottom") -- whatever hangs below what is visible is taken back */
      var bar = document.getElementById("sportbar");
      if (bar && drop > 0) {
        var seen = vv ? vv.offsetTop + vv.height : window.innerHeight;
        var over = Math.ceil(bar.getBoundingClientRect().bottom - (seen - 6));
        if (over > 0) document.documentElement.style.setProperty("--vvdrop", Math.max(0, drop - over) + "px");
      }
    }
    /* the keyboard going away is when iOS leaves it short: ask it to settle */
    document.addEventListener("focusout", function () {
      setTimeout(function () { window.scrollTo(window.scrollX, window.scrollY); keepBars(); }, 120);
    });
    document.addEventListener("visibilitychange", function () { if (!document.hidden) setTimeout(keepBars, 120); });
    window.addEventListener("scroll", function () { if (!window._kbT) window._kbT = setTimeout(function () { window._kbT = 0; keepBars(); }, 250); }, { passive: true });
    /* (the floating-bar probe that wrote navdiag to /state is gone: the
       state threw it away unread, Oct 12, 2026) */
    if (window.visualViewport) {
      window.visualViewport.addEventListener("resize", keepBars);
      window.visualViewport.addEventListener("scroll", keepBars);
    }
    window.addEventListener("resize", keepBars);
    window.addEventListener("pageshow", keepBars);
    keepBars();
  })();

  /* ---- his do-not-bet list (Jose, Oct 10, 2026: "if I click the money line
     or any bets for them, say on the do not bet list") ----
     Any price for one of these clubs or men -- moneyline, touchdown rung,
     head to head, a fight's method -- turns red when picked. The price is
     still taken; the color only says so. The side is the half of the card
     the price sits on: left is the away club or the left fighter. */
  (function () {
    var CLUBS = { FLA: "Florida", DAL: "Cowboys", VT: "Virginia Tech", PSU: "Penn State", MICH: "Michigan", NO: "Saints", LAC: "Chargers",
                  CLEM: "Clemson", "TA&M": "Texas A&M", SMU: "SMU", FSU: "Florida State", GB: "Packers",
                  KSU: "Kansas State", TLSA: "Tulsa", PHI: "Eagles", PIT: "Steelers",
                  SC: "South Carolina" };   /* Nov 14, 2026: Woods started for Sellers at -310 */
    /* passers, by ESPN id: his touchdown rungs and head to heads, not his
       club's moneyline (Jose, Oct 18, 2026: "Winston is on the black list") */
    var QBS = { "2969939": "Jameis Winston" };
    var MEN = ["alden coria", "trevor peek", "dan hooker", "rafa garcia", "marwan rahiki", "joseph morales", "jose miguel delgado", "iwo baraniewski"];
    function sideOf(card, el) {
      var c = card.getBoundingClientRect(), r = el.getBoundingClientRect();
      return (r.left + r.right) / 2 < (c.left + c.right) / 2 ? "l" : "r";
    }
    function clubOn(card, s) {
      if (card.dataset[s + "ab"]) return card.dataset[s + "ab"];
      var lg = card.querySelector(".gside--" + s + " img.glogo");
      return lg ? String(lg.alt || "").toUpperCase() : "";
    }
    /* a price for one of them turns red, not white, when it is picked
       (Jose, Oct 10, 2026: "just make the button red ... instead of white it
       turns red"). Every price on his side of such a card is marked, each
       time the cards are drawn. */
    function isMine(card, s) {
      if (card.dataset.bout || card.dataset.sport === "mma") {
        var man = String(card.dataset[s === "l" ? "lf" : "rf"] || "").toLowerCase();
        return MEN.some(function (m) { return man.indexOf(m) >= 0; });
      }
      return !!CLUBS[clubOn(card, s)];
    }
    function mark() {
      [].forEach.call(document.querySelectorAll(".gcard"), function (card) {
        if (!card.offsetParent) return;
        var l = isMine(card, "l"), r = isMine(card, "r");
        var ql = !!QBS[card.dataset.lqbid], qr = !!QBS[card.dataset.rqbid];
        if (!l && !r && !ql && !qr) return;
        [].forEach.call(card.querySelectorAll("button.price"), function (b) {
          var s = sideOf(card, b), ml = /^0ML/.test(b.dataset.oid || "");
          b.classList.toggle("dnbp", (s === "l" ? l : r) || (!ml && (s === "l" ? ql : qr)));
        });
      });
    }
    var mt = null;
    new MutationObserver(function () { clearTimeout(mt); mt = setTimeout(mark, 300); })
      .observe(document.body, { childList: true, subtree: true });
    document.addEventListener("click", function () { setTimeout(mark, 0); }, true);
    setTimeout(mark, 1500);
  })();
</script>

<!-- a push from a phone lands on the board by itself (tested Sep 19, 2026) -->

<!-- the parlay builder: the day's cards up top, two parlays below; double tap a
     side, drag the game down, x sends it back (Jose, Nov 12, 2026, from his own
     sketch). It reads the day page itself, so a hidden game leaves it the
     moment it goes into the hidden box, and comes back when it comes out. -->
<style id="pbcss">
#pbbtn { position: absolute; z-index: 60; left: 50%; transform: translateX(-50%); top: calc(env(safe-area-inset-top) + 6px);
  width: 46px; height: 40px; display: grid; place-items: center; background: #1c1c1e; border: 2px solid #e3b341; border-radius: 12px; padding: 0; cursor: pointer; }
#pbbtn[hidden] { display: none; }
#pbbtn.on { background: #e3b341; }
#pbbtn.on svg rect { stroke: #1c1c1e; }
#pbbtn.on svg rect[fill] { fill: #1c1c1e; }
/* the trays, docked over the nav like a bet slip */
#pbsheet { position: fixed; left: 8px; right: 8px; z-index: 41; bottom: calc(100px + env(safe-area-inset-bottom));
  max-width: 560px; margin: 0 auto; padding: 8px; border-radius: 16px; color: #fff;
  background: rgba(20, 20, 22, 0.94); -webkit-backdrop-filter: blur(18px); backdrop-filter: blur(18px);
  border: 1px solid rgba(255,255,255,.14); box-shadow: 0 -10px 30px rgba(0,0,0,.6);
  font: 600 13px Barlow, "Helvetica Neue", Arial, sans-serif; }
html.pickmode body { padding-bottom: calc(340px + env(safe-area-inset-bottom)); }
/* a picked price: a white chip, never the gold placed edge */
html.pickmode #board .gcard button.price[data-oid] { touch-action: none; -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
html.pickmode #board .gcard button.price.pbpick { background: #fff !important; color: #000 !important; border-color: #fff !important;
  box-shadow: 0 0 0 2px #000, 0 0 0 4px #fff; position: relative; }
/* its parlay's number on the corner; a price in both wears 1 and 2 side by side */
html.pickmode #board .gcard button.price.pbpick::before, html.pickmode #board .gcard button.price.pbpick::after {
  position: absolute !important; top: -7px !important; right: -7px !important; left: auto !important; bottom: auto !important;
  width: 15px !important; height: 15px !important; border-radius: 5px !important; background: #000 !important; color: #fff !important;
  border: 1.5px solid #fff !important; font: 800 10px/13px "Barlow Condensed", sans-serif; text-align: center; box-sizing: border-box; z-index: 2; }
html.pickmode #board .gcard button.price.pbpick[data-pbp="1"]::after { content: "1"; }
html.pickmode #board .gcard button.price.pbpick[data-pbp="2"]::after { content: "2"; }
html.pickmode #board .gcard button.price.pbpick[data-pbp="12"]::after { content: "2"; }
html.pickmode #board .gcard button.price.pbpick[data-pbp="12"]::before { content: "1"; right: 10px !important; }
/* the side a swap took out, flashed once */
html.pickmode #board .gcard button.price.pbswap { animation: pbswap .9s ease-out; }
@keyframes pbswap { 0%, 40% { box-shadow: 0 0 0 2px #000, 0 0 0 4px #ff453a; background: #3a1210; } 100% { box-shadow: none; } }
.pbghost { position: fixed; z-index: 9100; pointer-events: none; background: #fff !important; color: #000 !important; border-radius: 10px;
  display: grid; place-items: center; font: 800 18px "Barlow Condensed", sans-serif; box-shadow: 0 10px 24px rgba(0,0,0,.7); transform: rotate(-4deg); }
.pb-hint { flex: 1; margin-left: 10px; color: #8e8e93; font: 600 12px Barlow, sans-serif; }
.pb-none { grid-column: 1 / -1; color: #5a5a5f; font: 600 12px Barlow, sans-serif; padding: 14px 0; text-align: center; }
.pb-col { cursor: pointer; }
.pb-col.act { border-color: #fff; }
.pb-tot { display: flex; justify-content: space-between; align-items: baseline; margin-top: 7px; padding-top: 6px; border-top: 1px solid #2c2c2e; }
.pb-tot b { font: 800 18px "Barlow Condensed", sans-serif; }
.pb-tot i { font: 800 16px "Barlow Condensed", sans-serif; font-style: normal; color: #17c257; }
#pbsheet .pb-pks { max-height: 150px; overflow-y: auto; }
#pbsheet .pb-col { min-height: 0; }
#pbsheet .pb-bk { gap: 4px; margin-top: 7px; }
#pbsheet .pb-top { margin-bottom: 8px; }
#pbsheet .pb-top b { font-size: 15px; }
#pbsheet[hidden] { display: none; }
.pb-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.pb-top b { font: 800 19px Barlow, sans-serif; letter-spacing: .02em; }
.pb-x { width: 36px; height: 36px; border-radius: 10px; background: #1c1c1e; border: 1px solid #2c2c2e; display: grid; place-items: center; padding: 0; cursor: pointer; }
.pb-mk { display: inline-flex; align-items: center; justify-content: center; gap: 1px; color: #fff; line-height: 1; pointer-events: none;
  --fb-skin: #fff; --fb-edge: #0c1a12; --fb-seam: #0c1a12; }
.pb-mk svg { width: 14px; height: 13px; }
.pb-mk img { width: 18px; height: auto; display: block; }
.pb-mk em { font: 700 8px "Barlow Condensed", sans-serif; font-style: normal; color: #8e8e93; }
.pb-pk em { display: flex; align-items: center; gap: 3px; }
.pb-cols { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; align-items: start; }
.pb-col { border-radius: 12px; padding: 8px; background: #141416; border: 1.5px solid #2c2c2e; min-height: 110px; }
.pb-col.over { border-color: #e3b341; }
.pb-ch { display: flex; justify-content: space-between; align-items: center; margin-bottom: 7px; }
.pb-ch b { font: 800 13px Barlow, sans-serif; }
.pb-amt { width: 58px; font: 800 14px "Barlow Condensed", sans-serif; color: #fff; background: #1c1c1e; border: 1px solid #3a3a3f; border-radius: 6px; padding: 2px 6px; text-align: center; }
.pb-pks { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
.pb-pk { position: relative; background: #211d12; border: 2px solid #e3b341; border-radius: 7px; padding: 5px 2px 4px; display: flex; flex-direction: column; align-items: center; gap: 2px; }
.pb-pk img { width: 28px; height: 28px; object-fit: contain; }
.pb-pk img.pb-fc { width: 32px; height: 32px; border-radius: 6px; background: #2c2c2e; }
.pb-pk em { font: 800 13px "Barlow Condensed", sans-serif; font-style: normal; }
.pb-pk button { position: absolute; top: 0; right: 0; width: 22px; height: 22px; background: none; border: 0; padding: 0; display: grid; place-items: center; cursor: pointer; }
</style><!-- pb -->
<script id="pbjs">
  (function () {
    var ICON = '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><rect x="1.5" y="1.5" width="8" height="19" rx="2.5" fill="none" stroke="#e3b341" stroke-width="2"/><rect x="12.5" y="1.5" width="8" height="19" rx="2.5" fill="none" stroke="#e3b341" stroke-width="2"/><rect x="3.5" y="4" width="4" height="4" rx="1" fill="#e3b341"/><rect x="3.5" y="10" width="4" height="4" rx="1" fill="#e3b341"/><rect x="14.5" y="4" width="4" height="4" rx="1" fill="#e3b341"/></svg>';
    var XS = '<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M1.5 1.5l7 7M8.5 1.5l-7 7" stroke="#8e8e93" stroke-width="1.8" stroke-linecap="round"/></svg>';
    var XB = '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2L2 12" stroke="#fff" stroke-width="2" stroke-linecap="round"/></svg>';
    var KEY = "arena.parlays";
    /* legs by selection id, the open tray, the stake per parlay */
    var S = { legs: {}, act: 1, amt: [50, 50] };
    try { var got = JSON.parse(localStorage.getItem(KEY) || "null"); if (got && (got.legs || got.picks)) S = got; } catch (e) {}
    if (!S.amt) S.amt = [50, 50];
    function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }

    var btn = document.createElement("button");
    btn.id = "pbbtn"; btn.type = "button"; btn.setAttribute("aria-label", "Parlays"); btn.innerHTML = ICON; btn.hidden = true;
    var sheet = document.createElement("div");
    sheet.id = "pbsheet"; sheet.hidden = true; sheet.setAttribute("role", "region"); sheet.setAttribute("aria-label", "Parlays");
    document.body.appendChild(btn); document.body.appendChild(sheet);
    /* the button sits in the < TODAY > header, snug to the right of the day */
    (function seat() {
      var r = document.querySelector("#betday .bdc");
      if (r) r.appendChild(btn); else setTimeout(seat, 200);
    })();
    ["touchstart", "touchmove", "touchend"].forEach(function (k) {
      sheet.addEventListener(k, function (e) { e.stopPropagation(); }, { passive: true });
    });

    function onDay() {
      var t = document.querySelector("#sportbar .sptab[aria-selected='true']");
      /* the middle button's TODAY tab only: not MY BETS, not a league page */
      if (document.documentElement.classList.contains("betsmode")) return false;
      return !!t && t.dataset.sp === "all";
    }
    function idOf(c) { return c ? c.dataset.espn || c.dataset.bout || c.dataset.fight || c.dataset.nba || "" : ""; }
    /* the market's own mark off the card: the middle column's icon for the
       row the price sits on */
    function mkOf(b) {
      var pb = b.closest(".ptdbtn");
      if (pb) {
        var n = +((/ptdbtn--n(\d)/.exec(pb.className) || [])[1] || 1);
        var mid = pb.closest(".ptdrow") && pb.closest(".ptdrow").querySelector(".gvmid");
        var mk = mid && mid.children[n - 1];
        if (mk) return mk.innerHTML;
        var ln = pb.querySelector(".ptdline");
        return ln ? "<em>" + ln.textContent + "</em>" : "";
      }
      var row = b.closest(".gline") || b.parentNode.parentNode;
      var g = row && row.querySelector(".gmk");
      return g ? g.innerHTML : "";
    }
    /* one price on a card, as a leg: its face (the club for a moneyline),
       its market's mark and its price */
    function legOf(b) {
      var c = b.closest(".gcard"), bout = !!(c && c.classList.contains("gcard--bout"));
      var cr = c.getBoundingClientRect(), r0 = b.getBoundingClientRect();
      var s = r0.left + r0.width / 2 < cr.left + cr.width / 2 ? "l" : "r";
      var side = c.querySelector(".gside--" + s);
      var face = side && side.querySelector(bout ? "img.ffab" : "img.qbface"), logo = side && side.querySelector(bout ? "img.ffab" : "img.glogo");
      var ml = /^0ML/.test(b.dataset.oid) || !!b.closest(".gml");
      var im = ml ? (logo || face) : (face || logo);
      /* the two sides of one game's moneyline, or of one VS, cannot ride
         one parlay together: both carry the same key */
      var g = idOf(c), x = b.closest(".gml") ? g + "|ml" : b.closest(".h2hodds") ? g + "|vs" : "";
      return { g: g, x: x, o: b.dataset.odds || b.textContent.trim(), mk: mkOf(b), ml: ml, bout: bout,
               img: im ? im.getAttribute("src") : "", fc: !!(im && im !== logo) || bout };
    }
    function priceBtn(oid) {
      var hit = null;
      document.querySelectorAll("#board .gcard button.price[data-oid]").forEach(function (b) { if (!hit && b.dataset.oid === oid && !b.closest("[hidden]")) hit = b; });
      return hit;
    }
    function dec(o) { var n = parseInt(String(o).replace("−", "-").replace("+", ""), 10); if (!n) return 1; return n > 0 ? 1 + n / 100 : 1 + 100 / -n; }
    function amer(d) { if (d <= 1) return "—"; var t = d >= 2 ? "+" + Math.round((d - 1) * 100) : "−" + Math.round(100 / (d - 1)); return window.shortOdds ? window.shortOdds(t) : t; }
    function money(n) { return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
    function so(o) { return window.shortOdds ? window.shortOdds(o) : o; }
    function q(x) { return String(x).replace(/&/g, "&amp;").replace(/"/g, "&quot;"); }
    /* the legs, by DraftKings' selection id: {p: 1|2, g, o, mk, img, fc, ml},
       kept here so a leg drawn off another day still shows; the open tray */
    S.legs = S.legs || {}; S.act = S.act === 2 ? 2 : 1;
    /* a leg is keyed "<parlay>|<selection id>", so one price can ride both
       parlays (Jose, Dec 16, 2026: Davenport rush 1+ in both); the first
       keys were the bare selection id */
    Object.keys(S.legs).forEach(function (k) {
      if (/^[12]\|/.test(k)) return;
      var L = S.legs[k]; delete S.legs[k]; S.legs[(L.p === 2 ? 2 : 1) + "|" + k] = L;
    });
    function oidOf(k) { return k.slice(k.indexOf("|") + 1); }
    delete S.picks;          /* the per-game picks of the first builder */

    /* ---- pick mode: the day's own cards, every price its own leg ----
       The gold button turns it on and off; a tap on a price picks it into
       the open tray (a white chip, so it never reads as his gold placed
       edge), a tap again lets it go; a price held and dragged onto a tray
       goes into that one. The trays sit over the nav like a bet slip
       (Jose, Dec 16, 2026: "it would be individual for each one") */
    var root = document.documentElement;
    function picking() { return root.classList.contains("pickmode"); }
    function setMode(on) {
      root.classList.toggle("pickmode", !!on);
      btn.classList.toggle("on", !!on); btn.setAttribute("aria-pressed", on ? "true" : "false");
      sheet.hidden = !on;
      if (on && window._buildRest) try { window._buildRest(); } catch (e) {}
      paint(); draw();
    }
    function paint() {
      document.querySelectorAll("#board .gcard button.price[data-oid]").forEach(function (b) {
        var o = b.dataset.oid, in1 = !!S.legs["1|" + o], in2 = !!S.legs["2|" + o];
        b.classList.toggle("pbpick", in1 || in2);
        if (in1 || in2) b.dataset.pbp = (in1 ? "1" : "") + (in2 ? "2" : ""); else delete b.dataset.pbp;
      });
    }
    function put(b, p) {
      var oid = b.dataset.oid, L = legOf(b);
      /* the other side of the same game in this parlay gives way to it
         (no book takes both moneylines, or both sides of a VS), and its
         price on the card flashes so the swap is seen */
      if (L.x) Object.keys(S.legs).forEach(function (k) {
        var o = S.legs[k];
        if (oidOf(k) === oid || o.p !== p) return;
        var ox = o.x, ob = priceBtn(oidOf(k));
        if (!ox && ob) ox = legOf(ob).x;
        if (ox !== L.x) return;
        delete S.legs[k];
        if (ob) { ob.classList.remove("pbswap"); void ob.offsetWidth; ob.classList.add("pbswap");
          setTimeout(function () { ob.classList.remove("pbswap"); }, 900); }
      });
      L.p = p; S.legs[p + "|" + oid] = L; save(); paint(); draw();
    }
    function toggle(b) {
      /* the open parlay only: it lets go of a price it holds and takes one
         it does not, whatever the other parlay holds */
      var k = S.act + "|" + b.dataset.oid;
      if (S.legs[k]) { delete S.legs[k]; save(); paint(); draw(); }
      else put(b, S.act);
    }
    /* a tap on a price in pick mode is the builder's alone */
    document.addEventListener("click", function (e) {
      if (!picking()) return;
      var b = e.target.closest && e.target.closest("#board .gcard button.price[data-oid]");
      if (!b) return;
      e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation();
      if (pdrag && pdrag.moved) return;
      var o = b.dataset.odds || b.textContent.trim();
      if (!o || o === "-") return;
      toggle(b);
    }, true);
    /* held and dragged onto a tray */
    var pdrag = null;
    document.addEventListener("pointerdown", function (e) {
      if (!picking()) return;
      var b = e.target.closest && e.target.closest("#board .gcard button.price[data-oid]");
      if (!b) { pdrag = null; return; }
      pdrag = { b: b, x: e.clientX, y: e.clientY, moved: false, ghost: null, t: Date.now() };
    }, true);
    window.addEventListener("pointermove", function (e) {
      if (!pdrag) return;
      if (!pdrag.ghost) {
        if (Math.abs(e.clientX - pdrag.x) + Math.abs(e.clientY - pdrag.y) < 10) return;
        pdrag.moved = true;
        var r = pdrag.b.getBoundingClientRect();
        var gh = pdrag.b.cloneNode(true); gh.className = "price pbghost";
        gh.style.width = r.width + "px"; gh.style.height = r.height + "px";
        document.body.appendChild(gh); pdrag.ghost = gh;
      }
      pdrag.ghost.style.left = (e.clientX - 28) + "px"; pdrag.ghost.style.top = (e.clientY - 22) + "px";
      sheet.querySelectorAll(".pb-col").forEach(function (c) {
        var r = c.getBoundingClientRect();
        c.classList.toggle("over", e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom);
      });
    });
    /* a finger on a price in pick mode drags rather than scrolls */
    document.addEventListener("touchmove", function (e) { if (pdrag && pdrag.ghost && e.cancelable) e.preventDefault(); }, { passive: false });
    function endP() {
      if (!pdrag) return;
      var d = pdrag;
      setTimeout(function () { if (pdrag === d) pdrag = null; }, 0);
      if (!d.ghost) return;
      d.ghost.remove();
      var col = sheet.querySelector(".pb-col.over");
      sheet.querySelectorAll(".pb-col.over").forEach(function (c) { c.classList.remove("over"); });
      if (col) put(d.b, +col.dataset.p);
    }
    window.addEventListener("pointerup", endP);
    window.addEventListener("pointercancel", function () { if (pdrag && pdrag.ghost) pdrag.ghost.remove(); pdrag = null; });

    /* ---- the trays: Parlay 1 and Parlay 2, docked over the nav ---- */
    var LASTH = "";
    function draw() {
      if (sheet.hidden) { LASTH = ""; return; }
      /* a leg whose card is on the board takes its price as it is now */
      Object.keys(S.legs).forEach(function (k) {
        var b = priceBtn(oidOf(k));
        if (b) { var L = legOf(b); L.p = S.legs[k].p; S.legs[k] = L; }
      });
      var tot = [];
      var h = '<div class="pb-top"><b>Parlays</b><span class="pb-hint">Tap a price to pick it</span><button class="pb-x" type="button" aria-label="Done">' + XB + '</button></div>';
      h += '<div class="pb-cols">' + [1, 2].map(function (p) {
        var d = 1, n = 0, pks = "", bl = [];
        Object.keys(S.legs).forEach(function (oid) {
          var x = S.legs[oid];
          if (x.p !== p) return;
          d *= dec(x.o); n++;
          var pb0 = priceBtn(oidOf(oid));
          bl.push({ id: oidOf(oid), o: x.o, l: pb0 && window._legLabel ? window._legLabel(pb0) : "" });
          pks += '<div class="pb-pk"><img' + (x.fc ? ' class="pb-fc"' : '') + ' alt="" src="' + q(x.img || "") + '"><em><span class="pb-mk">' + (x.mk || "") + '</span>' + so(x.o) + '</em>' +
            '<button type="button" data-x="' + q(oid) + '" aria-label="Remove">' + XS + '</button></div>';
        });
        tot.push(n ? { o: amer(d), pay: (S.amt[p - 1] || 0) * d } : null);
        var t = tot[tot.length - 1];
        return '<div class="pb-col' + (S.act === p ? " act" : "") + '" data-p="' + p + '"><div class="pb-ch"><b>Parlay ' + p + '</b>' +
          '<input class="pb-amt" data-p="' + p + '" inputmode="decimal" value="$' + (S.amt[p - 1] || 0) + '"></div>' +
          '<div class="pb-pks">' + (pks || '<span class="pb-none">' + (S.act === p ? "Picks land here" : "Tap to fill this one") + '</span>') + '</div>' +
          '<div class="pb-tot"><b>' + (t ? t.o : "—") + '</b>' + (t ? '<i>' + money(t.pay) + '</i>' : '') + '</div>' +
          /* the three books, the same buttons the slip has (Dec 16, 2026) */
          (n && window.booksRow ? '<div class="bkrow pb-bk">' + window.booksRow([bl], S.amt[p - 1] || 0, null, true) + '</div>' : '') + '</div>';
      }).join("") + '</div>';
      if (h === LASTH) return;
      LASTH = h; sheet.innerHTML = h;
    }
    window._pbRedraw = function () { LASTH = ""; draw(); };
    window._pbState = function () { return JSON.parse(JSON.stringify(S)); };

    function sync() {
      btn.hidden = !onDay();
      if (!onDay() && picking()) setMode(false);
    }
    btn.addEventListener("click", function () { setMode(!picking()); });
    sheet.addEventListener("click", function (e) {
      if (e.target.closest(".pb-x")) { setMode(false); return; }
      var x = e.target.closest("[data-x]");
      if (x) { delete S.legs[x.dataset.x]; save(); paint(); draw(); return; }
      if (e.target.closest(".pb-amt")) return;
      var col = e.target.closest(".pb-col");
      if (col && S.act !== +col.dataset.p) { S.act = +col.dataset.p; save(); draw(); }
    });
    sheet.addEventListener("change", function (e) {
      var a = e.target.closest(".pb-amt"); if (!a) return;
      var v = parseFloat(a.value.replace(/[^0-9.]/g, "")); S.amt[+a.dataset.p - 1] = isFinite(v) ? v : 0; save(); draw();
    });

    /* the board redraws #board as the day moves; the picks go back on */
    var mt = null;
    new MutationObserver(function (recs) {
      if (recs.every(function (r) { return sheet.contains(r.target) || r.target === btn || (r.target.classList && (r.target.classList.contains("pbghost") || r.target.classList.contains("price"))); })) return;
      clearTimeout(mt); mt = setTimeout(function () { sync(); paint(); draw(); }, 120);
    })
      .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-selected", "class"] });
    document.addEventListener("click", function () { setTimeout(sync, 0); }, true);
    setTimeout(function () { sync(); paint(); }, 800);
  })();
</script>
