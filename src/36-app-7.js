  function nextLook() {
    var now = Date.now(), soonest = Infinity, live = false;
    document.querySelectorAll(".board:not([hidden]) .gcard, .hidewrap:not([hidden]) .gcard").forEach(function (c) {
      if (c.classList.contains("done") || c.dataset.settled === "1" ||
          c.dataset.settledBout === "1") return;
      var k = c.dataset.kick ? Date.parse(c.dataset.kick) : 0;
      if (c.classList.contains("live") || c.querySelector(".glivebar") || (k && k <= now)) { live = true; return; }
      if (k) soonest = Math.min(soonest, k);
    });
    /* ten seconds while something is being played, not thirty. A knockout
       lands on any second and the card should stop saying LIVE on the same
       breath ESPN says final -- the same beat watch.py keeps on the machine
       (Jose, Sep 22, 2026: "it shouldn't be taking 30 seconds") */
    /* the live line brings every change; the page looks for itself only
       when the line is down (Oct 18, 2026: one clock, DraftKings') */
    if (live) return LIVESOCK ? 0 : 30000;
    if (soonest === Infinity) return 0;
    return Math.max(60000, Math.min(soonest - 20 * 60000 - now, 5 * 60000));
  }
  /* live without asking: while the page is open, the clock sends the games
     whose score, clock or down just moved, and only those cards are read
     again. The ten-second look stays only as a two-minute backstop while the
     line is up (Jose, Sep 29, 2026) */
  var LIVESOCK = null;
  function liveLine() {
    if (LIVESOCK || document.hidden || !window.WebSocket) return;
    try { LIVESOCK = new WebSocket(location.origin.replace(/^http/, "ws") + "/live"); } catch (e) { LIVESOCK = null; return; }
    LIVESOCK.onmessage = function (e) {
      var j = {}; try { j = JSON.parse(e.data); } catch (err) {}
      var reads = [];
      /* DraftKings' live state, ahead of ESPN's: kept, and its cards drawn
         again now (Oct 17, 2026) */
      if (j.dk) Object.keys(j.dk).forEach(function (id) {
        /* the clock's own stamp where it sends one (the held board on
           opening), so a reading 80 seconds old is not taken as new */
        var at0 = +j.dk[id].at || 0;
        window.DKLIVE[id] = Object.assign({}, j.dk[id], { at: at0 && at0 < Date.now() ? at0 : Date.now() });
        if ((j.changed || []).indexOf(id) < 0) (j.changed = j.changed || []).push(id);
      });
      /* DraftKings' start for a game or bout, minute by minute: the card's
         clock takes it, and one shut on ESPN's slot opens until the real one */
      if (j.kicks) Object.keys(j.kicks).forEach(function (id) {
        var t = j.kicks[id];
        [typeof SCHED === "object" ? SCHED : [], typeof CFB === "object" ? CFB : [], typeof FIGHTS === "object" ? FIGHTS : []]
          .forEach(function (set) { set.forEach(function (row) { if (String(row[1]) === id && !row._began) row[2] = t; }); });
        document.querySelectorAll('.gcard[data-espn="' + id + '"], .gcard[data-bout="' + id + '"]').forEach(function (c) {
          c.dataset.kick = t;
          if (c.classList.contains("locked") && Date.now() < Date.parse(t) && !c.classList.contains("live") &&
              !c.classList.contains("done") && !c.classList.contains("gdone") && c.dataset.settledBout !== "1") {
            c.classList.remove("locked");
            c.querySelectorAll('button.price[data-shut="1"]').forEach(function (b) { delete b.dataset.shut; b.removeAttribute("aria-disabled"); });
          }
        });
      });
      (j.changed || []).forEach(function (id) {
        document.querySelectorAll('.gcard[data-espn="' + id + '"]').forEach(function (c) { reads.push(refresh(c)); });
      });
      /* an NBA game's: its card's clock and score, and the tracker's rows */
      if (j.dk && window._nbaDkIn && window._nbaDkIn(Object.keys(j.dk)) && window._btkSync) window._btkSync();
      /* on the readings themselves, not 1.2 and 1.4 seconds on (Oct 12, 2026) */
      if ((j.changed || []).length) {
        Promise.all(reads).then(function () { sinkDone(); placedState(); });
        if (typeof bankDraw === "function") bankDraw();
        if (typeof window.walletBeat === "function") window.walletBeat(j.changed.slice());
      }
      /* a bout moved: the fight cards read again at once */
      if ((j.bouts || []).length && typeof refreshFights === "function") { refreshFights(); if (typeof bankDraw === "function") bankDraw(); }
    };
    LIVESOCK.onclose = function () { LIVESOCK = null; if (window.lookAgain) window.lookAgain(); };
  }
  liveLine();
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { if (LIVESOCK) { try { LIVESOCK.close(); } catch (e) {} LIVESOCK = null; } }
    else liveLine();
  });
  function refreshVisible() {
    var now = Date.now(), soon = now + 8 * 86400000, reads = [];
    document.querySelectorAll(".board:not([hidden]) .gcard[data-espn], .hidewrap:not([hidden]) .gcard[data-espn]")
      .forEach(function (card) {
        var k = card.dataset.kick ? Date.parse(card.dataset.kick) : 0;
        if (k && k > soon) return;
        reads.push(refresh(card));
      });
    return Promise.all(reads);
  }
  refreshVisible();
  refreshFights();
  settleBoxing();
  /* what the other devices left (Jose, Sep 19, 2026) */
  if (typeof pullState === "function") pullState();
  /* One rule, one place. Whatever adds a card -- the first render, a week
     change, a sport change, a card coming back out of the hide shelf -- it
     is colored here, so no two paths can disagree about a club again. */
  function paintCard(c) {
    dressClub(c); dressFaces(c); paintSides(c); layoutV3(c); layoutBout(c);
    seatRecord(c);
    if (typeof markBoutWay === "function") markBoutWay(c);
    if (typeof seatClubRec === "function") seatClubRec(c);
    if (typeof seatHurt === "function") seatHurt(c);
    if (typeof seatBday === "function") seatBday(c);
    if (typeof seatWant === "function") seatWant(c);
    if (typeof seatTrend === "function") seatTrend(c);
    if (typeof seatTicket === "function") seatTicket(c);
    if (typeof seatPick === "function") seatPick(c);
    if (window.swDressCard) window.swDressCard(c);
    if (typeof orderTop === "function") orderTop(c);
    /* its prices from prices.json, already read, not a fetch of
       prices/<id>.json per card (Oct 12, 2026); pullCard stays for the
       double tap */
    if (typeof seatCard === "function") seatCard(c);
  }
  /* the tickets' ranks are set once a pass, not once a card (Oct 12, 2026) */
  function paintAll(root) {
    (root || document).querySelectorAll(".gcard").forEach(paintCard);
    if (typeof rankTickets === "function") rankTickets();
  }
  paintAll();
  /* asked for on the way in, whichever board is open, because every card's
     top corner needs it -- not just the Form tab's rows */
  if (sport !== "form") loadLedger(ledgerLanded);
  new MutationObserver(function (recs) {
    var touched = false;
    recs.forEach(function (r) {
      [].forEach.call(r.addedNodes, function (n) {
        if (n.nodeType !== 1) return;
        /* the same seven steps as paintAll, by calling it rather than by
           copying it: this branch was a hand-written copy that had fallen four
           steps behind, so a card added on its own got its layout and no
           record at all (Jose, Sep 22, 2026) */
        if (n.classList && n.classList.contains("gcard")) { paintCard(n); touched = true; }
        else if (n.querySelector && n.querySelector(".gcard")) { paintAll(n); touched = true; }
      });
    });
    if (touched && typeof rankTickets === "function") rankTickets();
    return touched;
  }).observe(document.body, { childList: true, subtree: true });
  /* the form and money pages keep step with the cards: every thirty seconds,
     the same as the board (Jose, Sep 17, 2026) */
  function formLive() {
    if (sport !== "form" || !LEDGER) return;
    var rows = [];
    Object.keys(LEDGER).forEach(function (w) {
      (LEDGER[w] || []).forEach(function (r) {
        rows.push({ game: r[8], id: r[2], score: r[10], ml: r[6] });
      });
    });
    liveWeek(rows, function () {
      if (sport === "form") { if (formWeek === "season") renderMoney(); else renderForm(); }
    });
  }
  (window.GAMEBEAT = window.GAMEBEAT || []).push(formLive);   /* with each live reading */
  /* the games' beat: as often as nextLook() says, and when it says stop, a
     look at the board every five minutes with no reading behind it, so a tab
     change or a new day picks the beat back up */
  (function gameTicking() {
    var at = 0;
    var beat = function () {
      var want = nextLook();
      clearTimeout(at);
      at = setTimeout(function () {
        if (nextLook()) refreshVisible().then(function () {
          sinkDone(); placedState();
          (window.GAMEBEAT || []).forEach(function (f) { try { f(); } catch (e) {} });
        });
        beat();
      }, want || 5 * 60000);
    };
    beat();
    window.lookAgain = beat;
  })();
  /* While a bout is actually being fought the board asks every five seconds
     instead of every thirty. ESPN's feed is entered cageside, so it runs
     ahead of a stream, which is half a minute or more behind; on a thirty
     second tick the board threw that lead away (Jose, Sep 19, 2026: "can we
     get the speed on the site?"). Nothing else changes: between fights, and
     on a tab he is not looking at, it goes back to thirty. */
  (function fightTicking() {
    var at = 0;
    var anyLive = function () {
      if (document.hidden) return false;
      return !![].slice.call(document.querySelectorAll(".gcard[data-bout]"))
        .filter(function (c) { return c.classList.contains("live"); }).length;
    };
    /* five seconds while a bout is on; otherwise the games' rule: wait for
       the next first bell, and once the last bout is over, nothing -- a look
       at the board every five minutes and no reading behind it */
    var beat = function () {
      var look = nextLook();
      var want = anyLive() ? 5000 : (look || 5 * 60000);
      clearTimeout(at);
      at = setTimeout(function () {
        if (anyLive() || nextLook()) refreshFights().then(function () {
          if (anyLive()) (window.FIGHTBEAT || []).forEach(function (f) { try { f(); } catch (e) {} });
        });
        beat();
      }, want);
    };
    beat();
    /* coming back: the beat is set again; the read itself is the one
       return handler's, further down (Oct 12, 2026) */
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) beat();
    });
  })();
  /* the scores looked after themselves but the prices did not: they were read
     once at load, so a board left open all afternoon still showed the morning's
     numbers and only a reload moved them. They are asked for every minute now,
     and again the moment the tab is looked at, which is when a phone comes back
     out of a pocket (Jose, Sep 19, 2026: "so I don't have to refresh my page") */
  /* a placed price goes green the moment the man reaches its rung, rather
     than waiting for the game to settle. The counts are already on the card:
     each touchdown row carries the live number for each man, and the button
     says which rung it is. Johnson ran one in and his price stayed gold
     (Jose, Sep 19, 2026) */
  function placedState(root) {
    (root || document).querySelectorAll(".ptdrow").forEach(function (row) {
      var boxes = row.querySelectorAll(".trkbox");
      if (boxes.length < 2) return;
      var n = [parseInt(boxes[0].textContent, 10), parseInt(boxes[1].textContent, 10)];
      row.querySelectorAll("button.price.placed").forEach(function (b) {
        var m = /ptdbtn--n(\d)/.exec((b.parentElement || {}).className || "");
        if (!m) return;
        var side = b.closest(".ptdside--r") ? 1 : 0;
        if (isNaN(n[side])) return;
        var got = n[side] >= +m[1];
        var over = !!b.closest(".gcard.done");
        b.classList.toggle("won", got);
        b.classList.toggle("lost", over && !got);
      });
    });
    if (window.oneLeftSoon) window.oneLeftSoon();
  }
  /* it ran every five seconds all day for something that only changes when a
     count does. It is called where the counts are written instead
     (Jose, Sep 22, 2026) */
  placedState();
  /* the build this page was served as. site/build.txt carries the same stamp,
     so a page left open can tell when a new one has been deployed and take
     it, rather than sitting on old code until somebody reloads by hand */
  var BUILT = "__BUILD__";
  /* the stamp of the data the page was built with: new prices alone never
     reload a page he is looking at (Sep 29, 2026) */
  var BUILTD = "__DATA__";
  var LASTTOUCH = Date.now();
  /* a swipe along a card row is him using the board as much as a scroll down
     the page is. A scroll on an element does not reach the window, so it is
     caught on the way down instead -- without this the board waited out its
     idle count while he was swiping and then moved the row under him
     (Jose, Sep 19, 2026: "it's still jumping to Clemson") */
  ["scroll", "wheel", "pointerdown", "touchstart", "touchmove", "keydown"].forEach(function (ev) {
    document.addEventListener(ev, function () { LASTTOUCH = Date.now(); },
                              {passive: true, capture: true});
  });
  /* Whether he is in the middle of something the board must not move under.
     An open sheet is the case that bit: a rebuild takes the card's own dialog
     out of the document with it, which closes the sheet he was reading, and
     the version check a moment later then sees no open dialog and reloads.
     He was in another browser tab, so both gates read the page as idle and
     both fired (Jose, Sep 19, 2026: "i was in a modal and it reloaded").
     Being in another tab is not permission to throw his place away. */
  function busy() {
    /* the wallet, the search and the betslip are not dialogs, and a reload
       closed each of them under him (Jose, Sep 29, 2026) */
    var cash = document.getElementById("cashsheet"), qs = document.getElementById("qsearch");
    return !!document.querySelector("dialog[open]") || !!(cash && !cash.hidden) ||
           !!(qs && qs.classList.contains("open")) || document.documentElement.classList.contains("cashlock");
           /* (the wallet's own refresh fill went with the DraftKings read, Oct 12, 2026) */
  }
  var AWAY = 0;        /* when the page went into the background, 0 while seen */
  /* Where he was reading, written on the way out. A phone throws away a tab
     it has not seen for a while and loads the page again by itself when he
     comes back -- nothing here asked for that and nothing here can stop it,
     and it is what actually put him back at the top of the home tab. So the
     place is kept whenever the page is put away, and taken up again by
     whatever loads next, whether that is this page's doing or the browser's
     (Jose, Sep 19, 2026: "i was in a modal and it reloaded"). */
  function keepPlace() {
    try {
      sessionStorage.setItem("arena.at", String(window.scrollY));
      sessionStorage.setItem("arena.sp", String(sport || "") + (FIGHTKIND ? ":" + FIGHTKIND : ""));
    } catch (e) {}
  }
  window.addEventListener("pagehide", keepPlace);
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) keepPlace();
  });
  window.busy = busy;
  /* the day the page was opened on: TODAY is worked out once, at load, so a
     page left open past midnight went on calling yesterday TODAY, finals and
     all, until something reloaded it. A new Eastern day reloads it the next
     time he comes back to it, or after two idle minutes, never while a sheet
     or the wallet is up (Dec 16, 2026: yesterday's SA @ CLE under TODAY) */
  var DAY0 = dayKeyOf(new Date().toISOString());
  function newDay() { return dayKeyOf(new Date().toISOString()) !== DAY0; }
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && newDay() && !busy()) location.reload();
  });
  setInterval(function () {
    if (newDay() && !busy() && Date.now() - LASTTOUCH > 120000) location.reload();
  }, 60000);
  /* a new version is read from the network, never from the copy the phone
     keeps (?v= tells the service worker so), and asked for once: if it comes
     back the same, it is not asked again this session */
  function freshPage(v) {
    var tried = "";
    try { tried = sessionStorage.getItem("arena.tried") || ""; sessionStorage.setItem("arena.tried", v); } catch (e) {}
    if (tried === v) return;
    location.replace(location.pathname + "?v=" + encodeURIComponent(v) + location.hash);
  }
  if (/[?&]v=/.test(location.search)) history.replaceState(null, "", location.pathname + location.hash);
  /* the data stamp the prices on the page were last read at: a stamp that
     has moved past it is what makes coming back read prices.json again
     (Oct 12, 2026) */
  var PRICED = BUILTD;
  /* hands back the data stamp it read ("" when it read none) */
  function watchBuild() {
    return fetch("build.txt", {cache: "no-cache"})
      .then(function (r) { return r.ok ? r.text() : null; })
      .then(function (v) {
        if (!v) return "";
        /* two stamps: the code's, then the data's */
        var two = v.trim().split(/\s+/);
        v = two[0];
        var seen = two[1] || "";
        /* the injury report and lineups, read again only when the sweep has
           written new ones */
        if (two[2] && two[2] !== watchBuild.files) {
          if (watchBuild.files && typeof window.alertsPull === "function") window.alertsPull();
          watchBuild.files = window.FILESTAMP = two[2];
        }
        /* the same code with new prices: taken only while the page is put
           away, so it is there when he comes back and never under his thumb */
        if (v === BUILT && two[1] && /^\d{14}$/.test(BUILTD) && two[1] !== BUILTD) {
          if (!document.hidden || busy()) return seen;
          keepPlace();
          try { sessionStorage.setItem("arena.quiet", "1"); } catch (e) {} freshPage(two.join("-"));
          return;
        }
        /* deployable() stamps the page by replacing every __BUILD__ in it,
           and this line used to compare against one of them -- so once built
           the test read BUILT === BUILT and the version check returned every
           single time. It never fired on any deployed build. A stamp is
           fourteen digits and the placeholder is not, so the shape decides
           it and nothing here can be rewritten out from under it. */
        if (!/^\d{14}$/.test(BUILT) || v === BUILT) return seen;
        /* A new version is never taken while he is reading. It waits for the
           page to be put away, or for five quiet minutes, because a reload in
           the middle of a scroll throws him back up the board -- ten deploys
           in an hour meant ten jumps (Jose, Sep 19, 2026: "the page is
           jumping, soooo annoying") */
        if (busy()) return seen;
        /* A page he is looking at never refreshes itself. No scores site or
           book does that, and it is not needed here: prices, marks, scores,
           clocks and finished games are all written onto the board where it
           stands. The only thing a reload buys is new code, which is a thing
           I ship, not a thing the board learns -- so it waits until the page
           is not the one in front of him (Jose, Sep 19, 2026: "a rebuild
           refreshes the page, that doesn't happen on stats sites").

           Five minutes in the background, and then it comes back on the tab
           and at the place he left, so returning to it looks like nothing
           happened. */
        /* A new build is taken the moment it lands, open or not. Holding it
           back meant he pushed a deploy and then looked at the old page --
           for hours, on a night of deploys every few minutes
           (Jose, Sep 22, 2026: "why am I pushing deployments if it takes so
           long to see it?"). He is put back exactly where he was reading, so
           the board does not jump; that was the worry the hold was for. */
        AWAY = 0;
        /* where he was, so the new version opens on it rather than at home */
        try {
          sessionStorage.setItem("arena.at", String(window.scrollY));
          sessionStorage.setItem("arena.sp", String(sport || "") + (FIGHTKIND ? ":" + FIGHTKIND : ""));
        } catch (e) {}
        try { sessionStorage.setItem("arena.quiet", "1"); } catch (e) {} freshPage(two.join("-"));
        return "";
      })
      .catch(function () { return ""; });
  }
  /* every ten minutes while it is open, and on coming back to it: the board
     changes no faster than the ten-minute tick that writes it, so asking any
     oftener only finds the same stamp (Jose, Sep 29, 2026: "why do we need to
     check so often") */
  (window.GAMEBEAT = window.GAMEBEAT || []).push(watchBuild);   /* on open/return (below) and with live readings */
  /* back to where he was reading, after a version change took the page */
  (function () {
    var at = 0, sp = "";
    try {
      at = parseInt(sessionStorage.getItem("arena.at") || "0", 10) || 0;
      sp = sessionStorage.getItem("arena.sp") || "";
    } catch (e) {}
    try {
      sessionStorage.removeItem("arena.at");
      sessionStorage.removeItem("arena.sp");
    } catch (e) {}
    /* the pill is pressed rather than the variable set, so the reload goes
       through the same switch a tap does and nothing is kept in two places */
    var fk0 = sp.split(":")[1] || "";
    sp = sp.split(":")[0];
    if (sp && (sp !== sport || fk0 !== FIGHTKIND)) {
      var pill = document.querySelector('#sportbar .sptab[data-sp="' + sp + '"]' + (fk0 ? '[data-fk="' + fk0 + '"]' : ""));
      if (pill) pill.click();
    }
    if (!at) return;
    /* the tab he was on is pressed first and that draws its own board, so the
       place is put back after that render rather than before it -- three
       tries inside a second and a half all landed while the old board was
       still up, and he came back to the top (Sep 19, 2026) */
    var mine = false;
    ["touchstart", "wheel", "keydown"].forEach(function (ev) {
      addEventListener(ev, function () { mine = true; }, { passive: true, capture: true, once: true });
    });
    var put = function () {
      /* the moment he scrolls himself, the page stops putting him anywhere
         (Jose, Sep 28, 2026: "if I'm scrolling it's cause I wanna scroll") */
      if (mine) return;
      if (Math.abs(window.scrollY - at) < 4) return;
      if (document.body.scrollHeight < at) return;   /* not drawn that far yet */
      window.scrollTo(0, at);
    };
    /* whenever the board's height changes -- a render, a row of pictures
       landing -- rather than at six guessed moments; for six seconds, or
       until he scrolls (Oct 12, 2026) */
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { if (mine) ro.disconnect(); else put(); });
      ro.observe(document.body);
      setTimeout(function () { ro.disconnect(); }, 6000);
    } else [300, 900, 1800, 3000, 4500, 6000].forEach(function (ms) { setTimeout(put, ms); });
  })();
  /* No timer. A card's prices are read once, when it is drawn, and that is
     the end of it -- the sweep is what moves them, and it is scheduled. The
     board was re-fetching every event on it every sixty seconds, nearly all of
     them finished and unable to change (Jose, Sep 22, 2026: "this one min
     shit is dumb"). */
  /* the ledger changes only with a sweep, and a sweep's deploy reloads the page */
  /* the marks were only read when the page loaded, so a bet marked from
     another device never arrived until he reloaded. They are asked for on the
     same beat as the prices, and the gold lands without a rebuild
     (Jose, Sep 19, 2026: "I don't see it, so I have to refresh?") */
  /* marks from another device: read on coming back to the app (Oct 12, 2026: no timer) */
  /* One handler for coming back, where there were three, each reading the
     state, the prices and the fights again on its own. The marks are always
     read (another device may have moved them); build.txt is read first, and
     the prices and the ledger only when its data stamp has moved, the scores
     and the fights only while something on the board is being played
     (Oct 12, 2026). Until those land the board may be rebuilt under him at
     once (LASTTOUCH 0), the way the old handler's second and a half did. */
  function boardLive() {
    var now = Date.now(), on = false;
    document.querySelectorAll(".board:not([hidden]) .gcard, .hidewrap:not([hidden]) .gcard").forEach(function (c) {
      if (on || c.classList.contains("done") || c.dataset.settled === "1" || c.dataset.settledBout === "1") return;
      var k = c.dataset.kick ? Date.parse(c.dataset.kick) : 0;
      if (c.classList.contains("live") || c.querySelector(".glivebar") || (k && k <= now)) on = true;
    });
    return on;
  }
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible") return;
    AWAY = 0;
    LASTTOUCH = 0;
    pullState();
    var live = boardLive();
    watchBuild().then(function (st) {
      var moved = !!st && st !== PRICED, reads = [];
      if (moved) PRICED = st;
      if (moved || live) reads.push(pullPrices());
      if (moved) pullLedger();
      if (live) { reads.push(refreshVisible()); reads.push(refreshFights()); }
      return Promise.all(reads);
    }).catch(function () {}).then(function () { if (!LASTTOUCH) LASTTOUCH = Date.now(); });
  });
  document.getElementById("weekbar").addEventListener("click", function () { setTimeout(refreshVisible, 50); });
  /* ---- the balance behind the dollar button ----
     It starts at $300, and the $100 unit comes out of it when the day's legs
     go gold, the way DraftKings keeps it. The legs are the prices wearing a gold
     edge, drawn as the slip draws its parlay card; each tile goes green as
     its leg lands and red if it cannot. When every leg has landed the whole
     return goes on -- the unit back and what it won -- and a miss changes
     nothing, the unit being gone already. Once per run of legs, kept in the
     store so every device agrees
     (Jose, Sep 25, 2026). */
  var BANKKEY = "arena.bank.v1", UNIT = 100;
  /* false until this device has read the store once: a new browser starts
     at $300 and must never push that over the real balance (Sep 25, 2026) */
  var BANKMET = false;
  var BANK = null;
  try { BANK = JSON.parse(localStorage.getItem(BANKKEY) || "null"); } catch (e) { BANK = null; }
  if (!BANK || BANK.bal == null) BANK = {bal: 300, legs: {}, paid: {}};
  BANK.legs = BANK.legs || {}; BANK.paid = BANK.paid || {};
  function bankKeep() { try { localStorage.setItem(BANKKEY, JSON.stringify(BANK)); } catch (e) {} }
  function money(n) { return "$" + (Math.round(n * 100) / 100).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  /* ---- the slips he tracked, and the balance he set ----
     The DraftKings read is retired (the extension and the double tap that
     read My Bets): /bets is read for two things only, the slips the board
     handed to DraftKings ("sent") and the balance he confirmed by hand
     ("wallet"). The book's old 'bets' and 'balance' are not merged any more
     (Oct 12, 2026). */
  /* the last read of the bets, kept on the phone, so the wallet opens on the
     settled slip and the right balance at once and not a moment later
     (Oct 3, 2026: "it's loading as this then loads settled") */
  var DKB = null, DKB_T = 0;
  /* the slips the board itself handed to DraftKings: kept by the site the
     moment "Add to betslip" is tapped, so the wallet tracks them with no
     DraftKings login at all (Jose, Oct 3, 2026: "the bets I build outside
     wouldn't be the bets we track") */
  function withSent(j) {
    var sent = (j && j.sent) || [], out = { sent: sent, wallet: (j && j.wallet) || null, bets: sent.slice(), at: 0 };
    sent.forEach(function (b) { var t = Date.parse(b.placed) || 0; if (t > out.at) out.at = t; });
    if (out.wallet && out.wallet.at > out.at) out.at = out.wallet.at;
    return out;
  }
  /* a copy kept from before the read was retired still carries the book's
     slips and balance: only its own sent and wallet are taken */
  try { var k0 = JSON.parse(localStorage.getItem("arena.bets") || "null"); if (k0) DKB = withSent(k0); } catch (e) {}
  /* every leg of an open slip is gold on its card, every time the panel
     draws -- not only when a sync lands, which a reload lost -- and saved so
     the other devices see it (Jose, Sep 26, 2026: "why isn't it
     highlighting") */
  /* the day a ticket was placed on: a day turns at 6 a.m. Eastern, so a
     late game does not split one */
  var BETDS = {};
  function betDay(bet) {
    var t = bet && bet.placed ? Date.parse(bet.placed) || 0 : Date.now();
    var k = Math.floor(t / 60000);
    if (BETDS[k]) return BETDS[k];
    try { return BETDS[k] = new Date(t - 6 * 3600000).toLocaleDateString("en-US", {timeZone: "America/New_York"}); } catch (e) { return ""; }
  }
  /* a finished football card draws its numbers once, often before his marks
     and his tickets have landed, and nothing draws it again: so when they
     change, the ones already drawn take their boxes and tags (Dec 25, 2026) */
  var FINSIG = "";
  window.finalMarks = function (now) {
    if (!window.stateV3) return;
    var sig = Object.keys(placed).filter(function (k) { return placed[k]; }).sort().join() + JSON.stringify(window.SLIPNUM || {}) + JSON.stringify(window.SLIPEND || {});
    if (sig === FINSIG && !now) return;
    FINSIG = sig;
    document.querySelectorAll('.gcard--on[data-v3="1"]').forEach(function (c) { window.stateV3(c); });
  };
  /* how a whole ticket stands: "l" the moment one leg is lost, "w" when it
     is paid or every leg is in, "" while it is open. A tag wears its
     ticket's answer, the box its own leg's (Dec 25, 2026: "The lost one
     should turn red. Won should turn green", open keeps the tag's color) */
  /* a ticket he cashed out: over the moment he took the money, whatever its
     legs go on to do. "c", and gray wherever a ticket has a color */
  function betCashed(bet) { return /^cash/i.test(String((bet && bet.status) || "")); }
  function betEnd(bet) {
    var L = (bet && bet.legs) || [];
    if (betCashed(bet) || bet.status === "void") return "c";
    if (bet.status === "lost" || L.some(function (l) { return l.status === "lost"; })) return "l";
    if (bet.status === "won" || (L.length && L.every(function (l) { return l.status === "won"; }))) return "w";
    return "";
  }
  function dkGold() {
    if (!DKB || !DKB.bets) return;
    var added = false;
    /* two slips open: the first one's legs are gold, the second one's blue,
       so the board tells them apart (Jose, Oct 31, 2026: "one should be gold
       the second should be blue"), and a third one's orange (Nov 1, 2026:
       "gold for 1st, blue for second, orange for 3rd") */
    var open = DKB.bets.filter(function (bet) { return bet.status === "open"; })
      .sort(function (x, y) { return (Date.parse(x.placed) || 0) - (Date.parse(y.placed) || 0); });
    var two = {}, three = {}, mix = {}, on = {}, aka = {}, voided = {};
    /* every id a leg's price stands under: its own, and the board's for a
       leg that was read off a slip (swPriceId) */
    var idsOf = function (lg) {
      var o = window.swPriceId ? window.swPriceId(lg) : "";
      return o && o !== lg.sel ? [lg.sel, o] : [lg.sel];
    };
    open.slice(0, 3).forEach(function (bet, i) {
      (bet.legs || []).forEach(function (lg) {
        if (!lg.sel) return;
        idsOf(lg).forEach(function (sel) {
          var t = on[sel] || (on[sel] = []);
          if (t.indexOf(i + 1) < 0) t.push(i + 1);
        });
      });
    });
    /* a leg on two of them wears half of each (Jose, Nov 1, 2026: "if two
       are the same half one and half the other color") */
    Object.keys(on).forEach(function (sel) {
      var t = on[sel];
      if (t.length > 1) mix[sel] = [t[0], t[1]];
      else if (t[0] === 2) two[sel] = 1;
      else if (t[0] === 3) three[sel] = 1;
    });
    /* each ticket's number, for the tag on its legs: its place among the
       tickets placed the same day (a day turns at 6 a.m. Eastern, so a late
       game does not split one), earliest first. It is read off the ticket
       alone, never off what is still open, so a ticket that settles does
       not renumber the others (Dec 25, 2026: "Bet 1 will be the bets I took
       that are one bet") */
    var dayOf = betDay;
    var seen = {}, num = {}, betn = {}, how = {};
    DKB.bets.slice().sort(function (x, y) { return (Date.parse(x.placed) || 0) - (Date.parse(y.placed) || 0); })
      .forEach(function (bet) {
        var d = dayOf(bet), n = seen[d] = (seen[d] || 0) + 1;
        if (bet.id) betn[bet.id] = n;
        var end = betEnd(bet);
        /* a void leg keeps its ticket's number, in gray, whatever the ticket does */
        (bet.voidLegs || []).forEach(function (lg) {
          if (!lg.sel) return;
          idsOf(lg).forEach(function (sel) {
            (how[sel] || (how[sel] = {}))[n] = "c";
            var t = num[sel] || (num[sel] = []);
            if (t.indexOf(n) < 0) t.push(n);
            voided[sel] = 1; if (placed[lg.sel] !== false) aka[sel] = 1;
          });
        });
        (bet.legs || []).forEach(function (lg) {
          if (!lg.sel) return;
          idsOf(lg).forEach(function (sel) {
            (how[sel] || (how[sel] = {}))[n] = end;
            var t = num[sel] || (num[sel] = []);
            if (t.indexOf(n) < 0) t.push(n);
            if (sel !== lg.sel && placed[lg.sel] !== false) aka[sel] = 1;
          });
        });
      });
    Object.keys(num).forEach(function (k) { num[k].sort(function (a, b) { return a - b; }); });
    window.SLIPNUM = num; window.BETNUM = betn; window.SLIPEND = how;
    window.SLIP2 = two; window.SLIP3 = three; window.SLIPMIX = mix; window.LEGAKA = aka; window.LEGVOID = voided;
    document.querySelectorAll("button.price[data-oid]").forEach(function (b) { window.slipPaint(b, b.dataset.oid); });
    document.querySelectorAll(".pnum[data-leg]").forEach(function (b) { window.slipPaint(b, b.dataset.leg); });
    var want = {}, any = 0;
    DKB.bets.forEach(function (bet) {
      (bet.legs || []).forEach(function (lg) {
        if (!lg.sel) return;
        if (!(lg.sel in placed)) { placed[lg.sel] = true; added = true; }
        if (placed[lg.sel]) want[lg.sel] = any = 1;  /* else taken off by hand */
      });
    });
    /* one walk over the prices, not one for every leg he ever placed */
    if (any) document.querySelectorAll("button.price[data-oid]").forEach(function (b) {
      if ((want[b.dataset.oid] || aka[b.dataset.oid]) && !b.classList.contains("placed")) b.classList.add("placed");
    });
    window.finalMarks();
    if (added) {
      try { localStorage.setItem(PLACEDKEY, JSON.stringify(placed)); } catch (e) {}
      if (typeof placedState === "function") placedState();
      if (typeof pushState === "function") pushState();
    }
  }
  /* the games an open slip rides on, by ESPN id, each leg still marked placed */
  window.slipGames = function () {
    var out = {};
    ((DKB && DKB.bets) || []).forEach(function (bet) {
      if (bet.status !== "open") return;
      (bet.legs || []).forEach(function (lg) { if (lg.g && placed[lg.sel] !== false) out[String(lg.g)] = 1; });
    });
    return out;
  };
  var bankFix = false;
  function dkApply() {
    /* the balance: the one he set, or else nothing -- and every slip tracked
       from the board since then moves it, its stake out and, once every leg
       has won, its payout in (Oct 3, 2026: $0.00 after an $810 win) */
    var wal = DKB && DKB.wallet;
    if (DKB) {
      var base = wal && typeof wal.bal === "number" ? [wal.bal, wal.at || 0] : [0, 0];
      var b0 = base[0];
      var startOf = {};
      [typeof SCHED === "object" ? SCHED : [], typeof CFB === "object" ? CFB : [], typeof FIGHTS === "object" ? FIGHTS : []]
        .forEach(function (set) { set.forEach(function (r) { startOf[String(r[1])] = Date.parse(r[2]) || 0; }); });
      (DKB.sent || []).forEach(function (bet) {
        var legs = bet.legs || [], before = (Date.parse(bet.placed) || 0) < base[1];
        /* a stake placed before the balance was set is already in it; its
           payout is not, unless its last game could have been settled by then
           -- the Sayin SGP, placed at 10:24 and won at 3:40, never reached a
           balance set at 12:21 (Jose, Oct 17, 2026) */
        if (!before) b0 -= bet.wager || 0;
        /* cashed out: what came back, and never the payout */
        if (betCashed(bet) || bet.status === "void") { if (!before || (+bet.cashedAt || +bet.settledAt || 0) > base[1]) b0 += +bet.returned || 0; return; }
        var won = bet.status === "won" || (legs.length && legs.every(function (lg) {
          return String(lg.status || "").toLowerCase() === "won" || (BANK.legs[lg.sel] || {}).st === "won" || (window.TRKST || {})[lg.sel] === "won"; }));
        if (!won) return;
        /* decided after the balance was set: the clock stamps the moment; a
           slip won before the stamp existed counts unless its last game
           started more than a day before the balance */
        var lastKick = Math.max.apply(null, legs.map(function (lg) { return startOf[String(lg.g || "")] || 0; }).concat([0]));
        var after = bet.settledAt ? bet.settledAt > base[1] : lastKick > base[1] - 86400000;
        if (!before || after) b0 += bet.topay || 0;
      });
      b0 = Math.round(b0 * 100) / 100;
      if (BANK.bal !== b0) { BANK.bal = b0; bankFix = true; }
    }
    if (!DKB || !DKB.at || (BANK.dkAt || 0) >= DKB.at) { var f0 = bankFix; bankFix = false; return f0; }
    BANK.out = BANK.out || {}; BANK.paid = BANK.paid || {};
    (DKB.bets || []).forEach(function (bet) {
      var d = /^\d{4}-\d\d-\d\dT/.test(bet.placed || "") ? dayKeyOf(bet.placed) : "";
      (bet.legs || []).forEach(function (lg) {
        var v = lg.sel && BANK.legs[lg.sel];
        if (v && lg.odds) v.o = String(lg.odds).replace("-", "\u2212");
      });
      if (!d) return;
      BANK.out[d] = 1;
      if (bet.status === "won" || bet.status === "lost") BANK.paid[d] = bet.status;
      /* each gold leg takes the price its slip filled at */
      (bet.legs || []).forEach(function (lg) {
        var pick = String(lg.pick || "").toLowerCase(), ml = /moneyline/i.test(lg.market || "");
        Object.keys(BANK.legs).forEach(function (id) {
          var v = BANK.legs[id], lab = String(v.l || "").split(" \u00b7 ")[0].toLowerCase();
          if (!lab || !pick || dayKeyOf(v.k || "") !== d) return;
          var mine = ml ? / ml$/.test(lab) && pick.indexOf(lab.replace(/ ml$/, "")) === 0 : false;
          if (mine && lg.odds) v.o = String(lg.odds).replace("-", "\u2212");
        });
      });
    });
    BANK.dkAt = DKB.at;
    return true;
  }
  /* "Add to wallet": the slip's legs, the price DraftKings filled it at and
     the stake, confirmed by him, kept by the site; from then on the wallet
     tracks it and the balance moves with it (Jose, Oct 3, 2026: "add to
     betslip and add to wallet, then I confirm the balance one time") */
  function money0(v) { var n = parseFloat(String(v).replace(/[^0-9.\-]/g, "")); return isNaN(n) ? null : n; }
  function decOf(o) {
    var n = parseInt(String(o || "").replace(/\u2212|\u2013/g, "-").replace(/[^\-0-9]/g, ""), 10);
    return isNaN(n) || !n ? null : (n > 0 ? 1 + n / 100 : 1 + 100 / -n);
  }
  var PROMOS = [], BOOST = null, PROMOT = 0;
  function promoLoad() {
    if (Date.now() - PROMOT < 300000) return Promise.resolve();
    PROMOT = Date.now();
    return fetch("promos.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : []; })
      .then(function (j) { PROMOS = j || []; }).catch(function () { PROMOS = []; });
  }
  function sportOf(gid) {
    if ((typeof SCHED === "object" ? SCHED : []).some(function (r) { return String(r[1]) === String(gid); })) return "nfl";
    if ((typeof CFB === "object" ? CFB : []).some(function (r) { return String(r[1]) === String(gid); })) return "college-football";
    return "";
  }
  /* a boost fits a slip when it is running now, every leg is in its league
     (or on its one game), the slip has its fewest legs, and the price is at
     its minimum odds or longer */
  function boostsFor(legs, odds) {
    var now = Date.now(), d = decOf(odds), gids = legs.map(function (b) { return String(b.g || ""); });
    return PROMOS.filter(function (p) {
      if (Date.parse(p.start) > now || Date.parse(p.end) < now) return false;
      if (legs.length < (p.minLegs || 1)) return false;
      if (p.minOdds && d && d < decOf(p.minOdds)) return false;
      if (p.gid) return gids.every(function (g) { return g === String(p.gid); });
      if (p.sport) return gids.every(function (g) { return sportOf(g) === p.sport; });
      return false;
    }).sort(function (a, b) { return (b.gid ? 1 : 0) - (a.gid ? 1 : 0) || b.pct - a.pct; });
  }
  /* the slip's foot, the way DraftKings' reads: the price, the stake chips
     and the amount (the keypad only when the amount is tapped), a boost only
     when one fits, then the four books' buttons, each opening its app with
     these legs and its own payout (Dec 16, 2026; it was one Place Bet for
     DraftKings), and under them Track bet, which keeps the bet on the wallet
     (Jose, Oct 3, 2026) */
  function slipBets() { return window._slipBets || []; }
  function stakeOf() { return money0(document.getElementById("swstake").value) || 0; }
  function cm2(n) { return "$" + (Math.round(n * 100) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function payOf() {
    var bets = slipBets(), stake = stakeOf();
    if (bets.length === 1) {
      var d = decOf(document.getElementById("swodds").value);
      if (!d) return null;
      var pay = stake * d;
      if (BOOST) pay += (d - 1) * Math.min(stake, BOOST.max || stake) * BOOST.pct / 100;
      return pay;
    }
    return bets.reduce(function (t, g) { return t + stake * (decOf(parlay(g)) || 1); }, 0);
  }
  function payDraw() {
    var bets = slipBets(), stake = stakeOf(), pay = payOf();
    /* the switch flipped after the check: the button follows */
    if (typeof CHK === "object" && CHK.phase === "ready") setTimeout(function () { if (CHK.phase === "ready") chkReady(false, true); }, 0);
    var amt = document.getElementById("nsamtv");
    if (amt && !NSPAD.typing) amt.textContent = stake ? stake.toFixed(2) : "0.00";
    var el = document.getElementById("swpay");
    if (el) el.dataset.pay = pay ? pay.toFixed(2) : "";
    var wasEl = document.getElementById("nswas"), upEl = document.getElementById("nsboosted");
    var d1 = bets.length === 1 ? decOf(document.getElementById("swodds").value) : null;
    if (wasEl && upEl) {
      var up = BOOST && d1 ? 1 + (d1 - 1) * (1 + BOOST.pct / 100) : 0;
      wasEl.textContent = "";
      upEl.textContent = up ? (up >= 2 ? "+" + Math.round((up - 1) * 100) : "\u2212" + Math.round(100 / (up - 1))) : "";
      document.getElementById("swodds").classList.toggle("nsodds--under", !!up);
    }
    booksDraw(pay);
  }
  /* Four books, one slip: Fanatics, Caesars, DraftKings, theScore Bet, each a button that
     opens that book's app with these legs on its slip and says what the slip
     pays at that book's own prices (Jose, Dec 16, 2026: "mapping needs to
     work to those three, not only DraftKings"). A leg is held by its
     DraftKings id; site/books.json, written by build/books.py each sweep,
     says what that leg is at the others. A book missing a leg cannot take
     the slip, so its button goes dark and names the leg.
       DraftKings  sportsbook.draftkings.com/?outcomes=a+b
       Caesars     sportsbook.caesars.com/us/<state>/bet/betslip?selectionIds=a,b&stake=n
                   (/us/<state>/bet/* opens the app; the web book fills the same
                   slip from it too, tried with three SF @ LAC legs Dec 16, 2026)
       Fanatics    fanatics.onelink.me/5kut/13o0f2is?deep_link_value={"bets":[{eventId,
                   marketId,selectionId},...]} -- its ids read off Oddschecker US
                   by build/books.py. Only "bets": promocode/destination
                   "/acquisition" empty the slip (his iPhone, Dec 19, 2026)
       theScore    sportsbook.thescore.bet/?market_selection_id[0]=..&odds_numerator[0]=..
                   &odds_denominator[0]=.., one index a leg; its own web page fills
                   a four-leg slip from it, and every path there opens the app
                   (build/books.py, Dec 31, 2026) */
  var BOOKS = { czr: {}, fan: {}, scr: {}, state: "md" };
  function booksLoad(now) {
    try {
      fetch("/books.json?t=" + (now ? Date.now() : Math.floor(Date.now() / 60000)), { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) { if (d && d.czr) { d.scr = d.scr || {}; BOOKS = d; payDraw(); if (window._pbRedraw) window._pbRedraw(); } })
        .catch(function () {});
    } catch (e) {}
  }
  booksLoad();
  setInterval(function () { booksLoad(); }, 5 * 60 * 1000);
  /* The Leagues page's Sportsbooks (Jose, Dec 19, 2026): each book has an
     on/off switch and a refresh. A book switched off leaves the slip's row
     and the others fill it. The switches are kept in his marks on the site
     (state.js "books"), so the phone, the iPad and the desktop agree; every
     one on until he says otherwise (a book added later starts on). */
  var BKKEY = "arena.books";
  var BKON = { fan: 1, czr: 1, dk: 1, scr: 1, at: 0 };
  try { var bk0 = JSON.parse(localStorage.getItem(BKKEY) || "null"); if (bk0 && typeof bk0 === "object") BKON = Object.assign(BKON, bk0); } catch (e) {}
  var bkHear = [];
  function bkTell() {
    bkHear.forEach(function (f) { try { f(); } catch (e) {} });
    if (window._lgBooks) window._lgBooks();
    payDraw(); if (window._pbRedraw) window._pbRedraw();
  }
  try {
    fetch(ARENAQ(), { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      var b = j && j.books;
      if (b && typeof b === "object" && (b.at || 0) > (BKON.at || 0)) {
        BKON = Object.assign({ fan: 1, czr: 1, dk: 1, scr: 1 }, b);
        try { localStorage.setItem(BKKEY, JSON.stringify(BKON)); } catch (e) {}
        bkTell();
      }
    }).catch(function () {});
  } catch (e) {}
  window._bkOn = function (k) { return BKON[k] !== 0; };
  window._bkHear = function (f) { bkHear.push(f); };
  window._bkSet = function (k, on, e) {
    if (!e || !e.isTrusted) return;
    BKON[k] = on ? 1 : 0; BKON.at = Date.now();
    try { localStorage.setItem(BKKEY, JSON.stringify(BKON)); } catch (e2) {}
    try {
      fetch(ARENAQ(), { method: "POST", headers: { "content-type": "application/json" },
                        body: JSON.stringify({ books: BKON }) }).catch(function () {});
    } catch (e2) {}
    bkTell();
  };
  /* A book's refresh reads that book again for only the slip's legs it is
     missing (site/functions/bookask.js -> books.yml -> build/books.py
     --book), and the slip's button fills in when books.json brings them.
     DraftKings' is the slip's own check: its games asked again (/ask). */
  var BKBUSY = {};
  window._bkBusy = function (k) { return !!BKBUSY[k]; };
  function bkDone(k) { delete BKBUSY[k]; bkTell(); }
  window._bkRefresh = function (k) {
    if (BKBUSY[k] || !window._bkOn(k)) return;
    var legs = [];
    slipBets().forEach(function (g) { g.forEach(function (b) { if (legs.indexOf(b.id) < 0) legs.push(b.id); }); });
    if (k === "dk") {
      if (!legs.length) return;
      BKBUSY.dk = 1; bkTell(); chkRun();
      var t0 = Date.now(), w = setInterval(function () {
        if (CHK.phase !== "checking" || Date.now() - t0 > 250000) { clearInterval(w); bkDone("dk"); }
      }, 500);
      return;
    }
    var want = legs.filter(function (id) { return !(BOOKS[k] || {})[id]; });
    if (!want.length) { booksLoad(true); return; }
    BKBUSY[k] = 1; bkTell();
    var t0 = Date.now(), LIMIT = 8 * 60000, ended = 0;
    var have = function () { return want.every(function (id) { return (BOOKS[k] || {})[id]; }); };
    fetch("bookask", { method: "POST", headers: { "content-type": "application/json" },
                       body: JSON.stringify({ book: k, legs: want.slice(0, 40) }) })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (a) {
        if (!a || !a.key) { bkDone(k); return; }
        var look = function () {
          booksLoad(true);
          if (have() || Date.now() - t0 > LIMIT || (ended && Date.now() - ended > 90000)) { bkDone(k); return; }
          if (ended) { setTimeout(look, 6000); return; }
          fetch("bookask?key=" + encodeURIComponent(a.key), { cache: "no-store" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (st) {
              if (st && (st.state === "done" || st.state === "failed")) ended = Date.now();
              setTimeout(look, 6000);
            })
            .catch(function () { setTimeout(look, 6000); });
        };
        setTimeout(look, 6000);
      })
      .catch(function () { bkDone(k); });
  };
  /* each book's own mark, from its own site (Dec 16, 2026): Fanatics' stacked
     Sportsbook logo (ctfassets, the white one inked black to match its app
     icon), Caesars' onDark wordmark (its web book's brand icons, 288x96, 3x),
     DraftKings' crown (its web book's header), theScore Bet's combination mark
     (its web page's header on a phone, 322x112) */
  var BKMARK = {
    fan: '<img class="bkm bkm--fan" src="/ico/books/fanatics.svg" alt="Fanatics">',
    czr: '<img class="bkm bkm--czr" src="/ico/books/caesars.webp" alt="Caesars">',
    dk: '<img class="bkm bkm--dk" src="/ico/books/draftkings.svg" alt="DraftKings">',
    scr: '<img class="bkm bkm--scr" src="/ico/books/thescore.png" alt="theScore Bet">'
  };
  function bkDec(o) { var n = parseInt(String(o || "").replace("−", "-").replace("+", ""), 10); if (!n) return 0; return n > 0 ? 1 + n / 100 : 1 + 100 / -n; }
  /* "PURDY 2+ PTD · 8:15 PM" -> "PURDY 2+ PTD": the leg, without its clock */
  function bkLeg(b) {
    var l = String(b.l || "").split(" · ")[0].replace(/\s*‖\s*/, " ").trim();
    return l || "leg";
  }
  /* bets: [[{id, o, l}]]; stake per bet; dkPay: DraftKings' payout as the
     slip works it (with a boost), or null to work it from the legs */
  window.booksRow = function (bets, stake, dkPay, small) {
    bets = (bets || []).filter(function (g) { return g && g.length; });
    var legs = [];
    bets.forEach(function (g) { g.forEach(function (b) { if (legs.every(function (x) { return x.id !== b.id; })) legs.push(b); }); });
    if (!legs.length) return "";
    var st = BOOKS.state || "md";
    function pay(key) {
      var t = 0;
      bets.forEach(function (g) {
        var d = 1;
        g.forEach(function (b) { d *= key ? bkDec((BOOKS[key][b.id] || [])[1]) : bkDec(b.o); });
        t += stake * d;
      });
      return t;
    }
    function miss(key) { return legs.filter(function (b) { return !(BOOKS[key] || {})[b.id]; }); }
    function btn(key, href, line, off, id) {
      return '<a class="bk bk--' + key + (off ? " bk--off" : "") + (small ? " bk--sm" : "") + '"' + (id ? ' id="' + id + '"' : "") +
        (off ? ' aria-disabled="true"' : ' href="' + href.replace(/"/g, "&quot;") + '" target="_blank" rel="noopener"') + '>' +
        BKMARK[key] + '<i>' + line + '</i></a>';
    }
    var h = "";
    /* Fanatics: its own ids, read off Oddschecker, in a OneLink carrying only
       {"bets":[...]} -- every leg in one link. Verified on his iPhone Dec 19,
       2026: promocode and destination:"/acquisition" (what Oddschecker's
       clickout adds) open the app with an empty slip. A board with no
       Fanatics ids at all (books.json not read yet) just opens the app. */
    var fm = miss("fan");
    var anyFan = Object.keys(BOOKS.fan || {}).length > 0;
    var fanUrl = "https://fanatics.onelink.me/5kut/13o0f2is?deep_link_value=" + encodeURIComponent(JSON.stringify({
      bets: legs.map(function (b) { var x = (BOOKS.fan[b.id] || [])[0] || []; return { eventId: +x[0], marketId: +x[1], selectionId: +x[2] }; })
    }));
    var on = window._bkOn || function () { return true; };
    if (!on("fan")) {}
    else if (!anyFan) h += btn("fan", "https://fanatics.onelink.me/5kut", "Open Fanatics", false);
    else h += btn("fan", fanUrl, fm.length ? "No " + bkLeg(fm[0]) + (fm.length > 1 ? " +" + (fm.length - 1) : "") : cm2(pay("fan")), !!fm.length);
    var cm = miss("czr");
    var czrUrl = "https://sportsbook.caesars.com/us/" + st + "/bet/betslip?selectionIds=" +
      legs.map(function (b) { return (BOOKS.czr[b.id] || [])[0]; }).join(",") + (bets.length === 1 && stake ? "&stake=" + stake : "");
    if (on("czr")) h += btn("czr", czrUrl, cm.length ? "No " + bkLeg(cm[0]) + (cm.length > 1 ? " +" + (cm.length - 1) : "") : cm2(pay("czr")), !!cm.length);
    var dkUrl = "https://sportsbook.draftkings.com/?outcomes=" + legs.map(function (b) { return String(b.id).replace(/#/g, "%23"); }).join("+");
    if (on("dk")) h += btn("dk", dkUrl, cm2(dkPay != null ? dkPay : pay(null)), false, small ? "" : "sliplink");
    /* theScore Bet: its own selections, off its own page, an index a leg. A
       board with none of its prices yet just opens the app, as Fanatics does. */
    var sm = miss("scr");
    var scrUrl = "https://sportsbook.thescore.bet/" + (sm.length ? "" : "?" + legs.map(function (b, i) {
      var x = BOOKS.scr[b.id][0];
      return [["market_selection_id", x[0]], ["odds_numerator", x[1]], ["odds_denominator", x[2]]].map(function (f) {
        return encodeURIComponent(f[0] + "[" + i + "]") + "=" + encodeURIComponent(f[1]);
      }).join("&");
    }).join("&"));
    if (!on("scr")) {}
    else if (!Object.keys(BOOKS.scr || {}).length) h += btn("scr", scrUrl, "Open theScore", false);
    else h += btn("scr", scrUrl, sm.length ? "No " + bkLeg(sm[0]) + (sm.length > 1 ? " +" + (sm.length - 1) : "") : cm2(pay("scr")), !!sm.length);
    return h;
  };
  function booksDraw(pay) {
    var row = document.getElementById("bkrow");
    if (!row) return;
    var html = window.booksRow(slipBets(), stakeOf(), pay);
    if (row.innerHTML !== html) row.innerHTML = html;
  }
  /* the boost's cap: DraftKings' public list says $25, his own account
     $100 (Jose, Oct 3, 2026), so his is the default */
  function boostMax(p) {
    var mine = 0; try { mine = money0(localStorage.getItem("arena.boostmax")) || 0; } catch (e) {}
    return mine || Math.max(100, p.maxWager || 0);
  }
  var BOOSTOFF = false;
  function boostDraw() {
    var box = document.getElementById("swboost");
    if (!box) return;
    var bets = slipBets();
    var fit = bets.length === 1 ? boostsFor(bets[0], document.getElementById("swodds").value) : [];
    if (BOOST && !fit.some(function (p) { return p.id === BOOST.id; })) BOOST = null;
    if (!BOOST && fit.length && !BOOSTOFF) BOOST = { id: fit[0].id, pct: fit[0].pct, max: boostMax(fit[0]), head: fit[0].head };
    var p = BOOST ? fit.filter(function (x) { return x.id === BOOST.id; })[0] : fit[0];
    /* no boost fits: nothing is offered at all */
    box.innerHTML = p ? '<button type="button" class="nsbst' + (BOOST ? " on" : "") + '" data-id="' + p.id + '">' +
      '<span><b>' + p.pct + '% ' + esc(p.head.replace(/\s*\d+%.*$/, "")) + ' Boost</b><i>Up to $' + boostMax(p) + ' wager · ' + p.pct + '% profit boost</i></span>' +
      '<u class="nstog" aria-hidden="true"></u></button>' : "";
    payDraw();
  }
  var NSKEY = "", NSPAD = { typing: false, buf: "" };
  window._slipFoot = function () {
    var bets = slipBets();
    var key = window._slipShown + ":" + bets.map(function (g) { return g.map(function (b) { return b.id; }).join("+"); }).join("|");
    var odds = document.getElementById("swodds"), lab = document.getElementById("nslab");
    if (key !== NSKEY) {
      NSKEY = key;
      odds.value = window._slipPrice || "";
      BOOST = null; BOOSTOFF = false;
      chkSet("idle");
    }
    if (!stakeOf()) {
      var last = ""; try { last = localStorage.getItem("arena.stake") || ""; } catch (e1) {}
      document.getElementById("swstake").value = money0(last) || 25;
    }
    /* one bet: its price, which a tap can set to what DraftKings shows; more
       than one: how many, each at its own price */
    odds.hidden = bets.length !== 1;
    /* the one parlay's price is the row below, not twice */
    document.getElementById("sliplist").dataset.tab = window._slipShown || "";
    lab.textContent = bets.length === 1 ? "Price" : bets.length + " bets · " + cm2(stakeOf()) + " each";
    boostDraw();
    promoLoad().then(boostDraw);
  };
  function padShow(on) {
    var pad = document.getElementById("nspad"), amt = document.getElementById("nsamt");
    pad.hidden = !on; amt.classList.toggle("on", on);
    /* the keypad takes the room the nav had, so Track bet stays whole */
    document.getElementById("slipsheet").classList.toggle("padon", on);
    NSPAD.typing = false; NSPAD.buf = "";
    payDraw();
  }
  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest(".nsbst, .nschip, #nsamt, #nspad button, #bkrow .bk, #swsave");
    if (!t) return;
    if (t.classList.contains("nsbst")) {
      var p = PROMOS.filter(function (x) { return x.id === t.dataset.id; })[0];
      BOOSTOFF = !!BOOST;
      BOOST = BOOSTOFF || !p ? null : { id: p.id, pct: p.pct, max: boostMax(p), head: p.head };
      boostDraw(); return;
    }
    if (t.classList.contains("nschip")) {
      document.getElementById("swstake").value = stakeOf() + (+t.dataset.add);
      NSPAD.typing = false; window._slipFoot(); return;
    }
    if (t.id === "nsamt") {
      padShow(document.getElementById("nspad").hidden);
      /* the keypad opens in view, under the amount */
      return;
    }
    if (t.dataset.k) {
      /* the first key starts the amount over, the way a book's pad does */
      var k = t.dataset.k, buf = NSPAD.typing ? NSPAD.buf : "";
      if (k === "back") buf = buf.slice(0, -1);
      else if (k === "." ? buf.indexOf(".") < 0 : !/\.\d\d$/.test(buf)) buf += k;
      NSPAD.typing = true; NSPAD.buf = buf;
      document.getElementById("nsamtv").textContent = buf || "0";
      document.getElementById("swstake").value = money0(buf) || 0;
      try { if (money0(buf)) localStorage.setItem("arena.stake", String(money0(buf))); } catch (e0) {}
      lab0(); payDraw(); return;
    }
    if (t.classList.contains("bk")) { padShow(false); return; }
    if (t.id === "swsave") {
      if (CHK.phase === "idle") chkRun();
      else if (CHK.phase === "ready") track(t);
    }
  });
  /* Track bet confirms the price first (Jose, Oct 3, 2026): the first tap
     asks DraftKings again for every game on the slip, the way a double tap
     does, and the button fills left to right while it does; then it reads
     "Track at +812" with the fresh price, and the second tap keeps the bet */
  var CHK = { phase: "idle", run: 0 };
  function chkSet(phase, pc, text) {
    var t = document.getElementById("swsave");
    if (!t) return;
    CHK.phase = phase;
    if (phase === "idle") CHK.run++;
    t.classList.toggle("chk", phase === "checking");
    t.classList.toggle("rdy", phase === "ready");
    t.style.setProperty("--p", (pc || 0) + "%");
    t.disabled = phase === "checking";
    t.textContent = text || (phase === "checking" ? "Checking prices" : "Track bet");
  }
  /* a leg's price in what DraftKings sent back: each price sits just before
     its own id, wherever it is in the answer */
  function chkFind(j, sel) {
    var out = "";
    (function walk(x) {
      if (out || !x || typeof x !== "object") return;
      if (Array.isArray(x)) {
        for (var i = 0; i + 1 < x.length; i++) {
          if (x[i + 1] === sel && typeof x[i] === "string" && /^[+\-\u2212]?\d/.test(x[i])) { out = x[i]; return; }
        }
        x.forEach(walk);
      } else Object.keys(x).forEach(function (k) { walk(x[k]); });
    })(j);
    return out.replace("-", "\u2212");
  }
  function chkReady(fresh, quiet) {
    var bets = slipBets();
    var odds = document.getElementById("swodds");
    if (fresh) { odds.value = window._slipPrice || odds.value; boostDraw(); }
    /* with a boost on, the price it pays at, the way DraftKings shows it */
    var up = document.getElementById("nsboosted").textContent;
    var say = bets.length === 1 ? "Track at " + ((BOOST && up) || odds.value || "") : "Track " + bets.length + " bets";
    if (quiet) { var t0 = document.getElementById("swsave"); if (t0) t0.textContent = say + (/last price/.test(t0.textContent) ? " \u00b7 last price" : ""); return; }
    chkSet("ready", 100, say + (fresh ? "" : " \u00b7 last price"));
  }
  function chkRun() {
    var bets = slipBets(), gids = [], seen = {};
    bets.forEach(function (g) { g.forEach(function (b) { if (b.g && !seen[b.g]) { seen[b.g] = 1; gids.push(String(b.g)); } }); });
    if (!gids.length || navigator.onLine === false) { chkReady(false); return; }
    var run = ++CHK.run, t0 = Date.now(), LIMIT = 240000;
    chkSet("checking", 6);
    var climb = function () {
      if (run !== CHK.run) return;
      var p = Math.min(1, (Date.now() - t0) / 60000);
      chkSet("checking", Math.round(6 + 86 * (1 - Math.pow(1 - p, 2))));
    };
    var tick = setInterval(function () { if (run !== CHK.run || CHK.phase !== "checking") { clearInterval(tick); return; } climb(); }, 500);
    var stop = function (fresh, st) {
      clearInterval(tick);
      if (run !== CHK.run) return;
      if (fresh && st && st.prices) {
        var moved = false;
        bets.forEach(function (g) { g.forEach(function (b) {
          var o = chkFind(st.prices[b.g], b.id);
          if (o && saved[b.id] && saved[b.id].o !== o) { saved[b.id].o = o; moved = true; }
        }); });
        if (moved) { try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {} slip(); }
      }
      chkReady(fresh);
    };
    fetch("ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ games: gids.slice(0, 40) }) })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (a) {
        if (!a || !a.key) { stop(false); return; }
        var look = function () {
          if (run !== CHK.run) return;
          fetch("ask?key=" + encodeURIComponent(a.key), { cache: "no-store" })
            .then(function (r) { return r.ok ? r.json() : null; })
            .then(function (st) {
              if (st && st.prices && window._seatAsked) Object.keys(st.prices).forEach(function (id) { window._seatAsked(id, st.prices[id]); });
              if (st && st.state === "done") { stop(true, st); return; }
              if ((st && st.state === "failed") || Date.now() - t0 > LIMIT) { stop(false); return; }
              setTimeout(look, 3000);
            })
            .catch(function () { if (Date.now() - t0 > LIMIT) stop(false); else setTimeout(look, 3000); });
        };
        setTimeout(look, 2500);
      })
      .catch(function () { stop(false); });
  }
  function lab0() {
    var bets = slipBets();
    if (bets.length !== 1) document.getElementById("nslab").textContent = bets.length + " bets · " + cm2(stakeOf()) + " each";
  }
  document.addEventListener("input", function (e) {
    if (!e.target || !e.target.id) return;
    if (e.target.id === "swmaxin" && BOOST) { BOOST.max = money0(e.target.value); payDraw(); }
    if (e.target.id === "swodds") boostDraw();
  });
  function trackSay(text) {
    var el = document.createElement("div");
    el.className = "nstoast";
    el.innerHTML = '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#17c257"/><path d="M7 12.5l3.2 3.2L17 9" stroke="#fff" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg><div>Bet tracked<i></i></div>';
    el.querySelector("i").textContent = text;
    document.body.appendChild(el);
    setTimeout(function () { el.classList.add("off"); }, 2400);
    setTimeout(function () { el.remove(); }, 2900);
  }
  /* Track bet: each bet the tab makes is kept by the site, the wallet tracks
     it from then on, and its legs leave the slip so it cannot be tracked twice */
  function track(t) {
    var bets = slipBets(), stake = stakeOf(), kind = window._slipShown;
    var one = bets.length === 1, odds1 = document.getElementById("swodds").value.trim().replace("-", "−");
    if (!stake || !bets.length || (one && !decOf(odds1))) {
      t.classList.add("bad"); setTimeout(function () { t.classList.remove("bad"); }, 600); return;
    }
    try { localStorage.setItem("arena.stake", String(stake)); } catch (e2) {}
    var now = Date.now();
    var list = bets.map(function (g, n) {
      var odds = one ? odds1 : String(parlay(g)).replace("-", "−"), d = decOf(odds);
      var legs = g.map(function (b) {
        var leg = { sel: b.id, pick: b.m ? b.pk : b.l, label: String(b.l || "").split(" · ")[0], market: b.m || "",
                 odds: b.o, g: b.g, evn: b.gn, status: "open", sgp: kind === "sgp" && g.length > 1 ? "1" : "" };
        if (b.pid) leg.pid = b.pid;
        if (b.opp) leg.opp = b.opp;
        return leg;
      });
      var pay = one ? payOf() : stake * d;
      return { id: "board-" + (now + n), type: legs.length < 2 ? "Single" : kind === "sgp" ? "SGP" : "Parlay",
               odds: odds, was: odds, wager: stake, topay: Math.round(pay * 100) / 100,
               boost: one && BOOST ? BOOST.pct + "% Profit Boost" : "", boosted: !!(one && BOOST),
               placed: new Date(now).toISOString(), status: "open", from: "board", legs: legs };
    });
    t.disabled = true;
    list.reduce(function (p, bet) {
      return p.then(function () {
        return fetch("bets?k=" + encodeURIComponent(ARENAKEY), { method: "POST",
          headers: { "content-type": "application/json" }, body: JSON.stringify({ sent: bet }) })
          .then(function (r) { if (!r.ok) throw 0; });
      });
    }, Promise.resolve()).then(function () {
      var total = list.reduce(function (s0, b) { return s0 + b.topay; }, 0);
      trackSay(cm2(stake * list.length) + (one ? " at " + list[0].odds : " on " + list.length + " bets") + " · pays " + cm2(total));
      padShow(false);
      bets.forEach(function (g) { g.forEach(function (b) { if (window._slipDrop) window._slipDrop(b.id); }); });
      return dkPull();
    }).catch(function () {
      t.classList.add("bad"); setTimeout(function () { t.classList.remove("bad"); }, 600);
    }).then(function () { t.disabled = false; chkSet("idle"); });
  }
  function dkPull() {
    DKB_T = Date.now();
    return fetch("bets?k=" + encodeURIComponent(ARENAKEY), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (j && ((j.sent && j.sent.length) || j.wallet)) {
          var sg0 = JSON.stringify(window.slipGames());
          DKB = withSent(j);
          try { localStorage.setItem("arena.bets", JSON.stringify(DKB)); } catch (e) {}
          bankDraw();
          /* a slip's games come out of the shelf the moment the slip is read */
          if (JSON.stringify(window.slipGames()) !== sg0 && window._render) window._render();
        }
      })
      .catch(function () {});
  }
  window._dkPull = dkPull;
  var CASHHIDE = false;
  try { CASHHIDE = localStorage.getItem("arena.cashhide") === "1"; } catch (e) {}
  /* ---- the slip, tracked ----
     A slip DraftKings holds, opened under its arrow, is drawn as the games
     it rides on: each game's line, the moneyline's score and win chance, the
     passers' head to head, and every touchdown leg with its count, live
     (Jose, Sep 29, 2026 -- the whole design is in the notes as
     wallet-slip-tracker). Every leg is tied to its game by DraftKings' own
     selection id, the same id each price on the board carries, never by a
     written name. */
  /* read once and kept two seconds: it walks every price on the board, and
     each ticket drawn asked for it again (Dec 27, 2026) */
  var LEGM = null, LEGMAT = 0;
  function legMap() {
    if (LEGM && Date.now() - LEGMAT < 2000) return LEGM;
    LEGM = legMap0(); LEGMAT = Date.now();
    return LEGM;
  }
  function legMap0() {
    var m = {};
    var put = function (oid, v) { if (oid && !m[oid]) m[oid] = v; };
    [[typeof SCHED === "object" ? SCHED : [], "nfl", 10], [typeof CFB === "object" ? CFB : [], "college-football", 11]]
      .forEach(function (set) {
        set[0].forEach(function (g) {
          put(g[set[2]], { g: String(g[1]), k: "ml", s: 0, lg: set[1] });
          put(g[set[2] + 2], { g: String(g[1]), k: "ml", s: 1, lg: set[1] });
        });
      });
    (typeof FIGHTS === "object" ? FIGHTS : []).forEach(function (f) {
      put(f[9], { g: String(f[1]), k: "fml", s: 0, fight: 1 });
      put(f[11], { g: String(f[1]), k: "fml", s: 1, fight: 1 });
    });
    /* the leg itself names its fight: by its own id first -- the book's ids
       for the bout move once it goes live, the bet's never does (Wardley,
       Oct 17, 2026: the slip lost his fight the moment the bell rang) */
    ((DKB && DKB.sent) || []).forEach(function (bet) {
      (bet.legs || []).forEach(function (lg) {
        var f = lg.frow; if (!f || !lg.sel) return;
        var who = String(lg.label || "").split(" \u2016 ")[0].toUpperCase();
        var s = String(f[3] || "").split(" ").pop().toUpperCase() === who ? 0 : String(f[5] || "").split(" ").pop().toUpperCase() === who ? 1 : -1;
        if (s >= 0) put(lg.sel, { g: String(f[1]), k: "fml", s: s, fight: 1 });
      });
    });
    var lf0 = legFights();
    Object.keys(lf0).forEach(function (bid) {
      var f = lf0[bid];
      put(f[9], { g: bid, k: "fml", s: 0, fight: 1 });
      put(f[11], { g: bid, k: "fml", s: 1, fight: 1 });
    });
    if (typeof FPROPS === "object") Object.keys(FPROPS).forEach(function (bid) {
      var fp = FPROPS[bid] || {};
      Object.keys(fp).forEach(function (key) {
        var v = fp[key];
        if (!Array.isArray(v)) return;
        var one = v.length === 1;
        v.forEach(function (c, s) { if (c && c[1]) put(c[1], { g: String(bid), k: "fm", key: key, s: one ? -1 : s, fight: 1 }); });
      });
    });
    if (typeof PROPS === "object") Object.keys(PROPS).forEach(function (gid) {
      var p = PROPS[gid] || {};
      (p.h2h || []).forEach(function (c, s) { if (c && c[1]) put(c[1], { g: gid, k: "h2h", s: s }); });
      ["ptd", "atd"].forEach(function (k) {
        (p[k] || []).forEach(function (side, s) {
          (side || []).forEach(function (c, i) { if (c && c[1]) put(c[1], { g: gid, k: k, s: s, n: i + 1 }); });
        });
      });
    });
    return m;
  }
  /* a game in a league the board does not draw (the NBA): the leg itself
     carries its game, its clubs and its start, and the wallet reads ESPN's
     own feed for that league (Jose, Nov 16, 2026: "We have all the sources
     to do NBA") */
  function xRow(gid) {
    var hit = null;
    ((DKB && DKB.sent) || []).some(function (bet) {
      return (bet.legs || []).some(function (lg) {
        if (lg.lgx && String(lg.g) === String(gid)) { hit = { g: [0, String(lg.g), lg.kick, lg.away, lg.home], lg: lg.lgx }; return true; }
        return false;
      });
    });
    return hit;
  }
  function trkRow(gid) {
    var x0 = xRow(gid);
    if (x0) return x0;
    var hit = null;
    [[typeof SCHED === "object" ? SCHED : [], "nfl"], [typeof CFB === "object" ? CFB : [], "college-football"]].some(function (set) {
      return set[0].some(function (g) { if (String(g[1]) === String(gid)) { hit = { g: g, lg: set[1] }; return true; } return false; });
    });
    return hit;
  }
  /* the club's own color that shows on black: its bright one, else its first */
  function trkHue(ab) {
    var dull = function (c) {
      if (!c) return true;
      var n = parseInt(c.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255, l = (r * 299 + g * 587 + b * 114) / 1000;
      return l < 45 || l > 235;
    };
    var a = (typeof ALTCOLOR === "object" && ALTCOLOR[ab]) || "", h = (typeof HUE === "object" && HUE[ab]) || (typeof CFBCOLOR === "object" && CFBCOLOR[ab]) || "";
    return !dull(a) ? a : !dull(h) ? h : "#8e8e93";
  }
  function trkImplied(p) {
    var n = parseInt(String(p || "").replace(/[−–]/g, "-"), 10);
    if (isNaN(n) || !n) return null;
    return n < 0 ? -n / (-n + 100) : 100 / (n + 100);
  }
  /* ---- the chance a prop leg on the wallet still lands, live ----
     The same corner the moneyline's ESPN chance sits in (Jose, Nov 29, 2026:
     "the same % on the prop legs"). In this order:
       1. already landed: 100. The game over short of it: 0.
       2. a passer whose club's last pass was thrown by another man is on the
          bench: 0, whatever any price said (Burrow 2+ with one, two minutes
          left, sitting).
       3. DraftKings' own live price for the leg, from the reader on GitHub
          (dk_live.py), as a chance: -300 is 75%, +300 is 25%.
       4. DraftKings lists nothing (it pulls a prop late, or once a man sits):
          our own count. The price he took says how often this man does it
          per drive over a whole game of 11.5 drives a club; the drives his
          club has left (one every 315 seconds of clock, the one he is on
          weighed by how near the goal it is, none for a club up late with the
          ball or out of time without it) say how many chances are left, and
          the rest is Poisson: the chance of at least the touchdowns he still
          needs. A head to head is the yards gap against what both passers
          can still add, about 19 a drive, give or take 22.
     L: {g, key, kind "ptd" | "td" | "h2h", n, have, odds, id, side "home" |
     "away", passer, gap, himId} -- returns 0..1, or null before kickoff */
  var DRIVES = 11.5, DRIVESECS = 315;
  /* a game read recently enough to draw a live chance off: one under way
     must have been read in the last minute and a half */
  function trkFresh(r) { return !!r && (r.state !== "in" || (r.at && Date.now() - r.at < 90000)); }
  function propChance(L) {
    var r = TRKD[L.g];
    if (!r || !r.state || r.state === "pre") return null;
    if (L.kind !== "h2h" && L.have >= L.n) return 1;
    if (r.state === "post") return L.kind === "h2h" ? (L.gap > 0 ? 1 : 0) : 0;
    var dk = (window.DKLIVE || {})[String(L.g)], fresh = !!(dk && Date.now() - dk.at < 90000);
    /* a live read older than a minute and a half draws nothing: the clock,
       the score and his count are all off it (Dec 6, 2026: Goff 2+ read 69%
       off a third-quarter read with 2:44 left in the fourth) */
    if (!trkFresh(r)) return fresh && dk.px && dk.px[L.key] ? trkImplied(dk.px[L.key]) : null;
    var tid = L.side && r.tid ? r.tid[L.side] : "", oth = L.side === "home" ? "away" : "home";
    var lp = (fresh && dk.lp) || r.lp || {};
    var sits = function (id, t) { return !!(id && t && lp[t] && String(lp[t]) !== String(id)); };
    if (L.passer && L.kind === "ptd" && sits(L.id, tid)) return 0;
    if (fresh && dk.px && dk.px[L.key]) { var q = trkImplied(dk.px[L.key]); if (q != null) return q; }
    /* the clock left in regulation, or in overtime */
    var per = parseInt(r.period, 10) || 1, cs = String(r.clock || "0:00").split(":"), secs = (parseInt(cs[0], 10) || 0) * 60 + (parseInt(cs[1], 10) || 0);
    if (/half/i.test(r.detail || "")) secs = 1800;
    else secs = per >= 5 ? secs : Math.max(0, 4 - per) * 900 + secs;
    var ab = L.side && TRKD[L.g] ? ((trkRow(L.g) || {}).g || [])[L.side === "home" ? 4 : 3] : "";
    var poss = fresh ? !!(ab && dk.poss === ab) : !!(tid && r.poss === tid);
    var toGoal = fresh && typeof dk.toGoal === "number" ? dk.toGoal : r.toGoal;
    var lead = (+((r.sc || {})[L.side]) || 0) - (+((r.sc || {})[oth]) || 0);
    var cur = poss ? (toGoal == null ? 1 : toGoal <= 20 ? 2.2 : toGoal <= 40 ? 1.5 : toGoal <= 60 ? 1 : 0.7) : 0;
    /* his club's drives still to come, plus the one he is on */
    var left = Math.max(0, secs / DRIVESECS - (poss ? 0.5 : 0));
    if (poss && lead > 0 && secs < 120) { cur = 0; left = 0; }
    if (!poss && secs < 30) left = 0;
    var mine = left + cur;
    if (L.kind === "h2h") {
      var oth0 = secs < 30 && poss ? 0 : Math.max(0, secs / DRIVESECS + (poss ? 0 : 0.5));
      var me = sits(L.id, tid) ? 0 : mine, him = sits(L.himId, r.tid ? r.tid[oth] : "") ? 0 : oth0;
      var mean = L.gap + 19 * (me - him), sd = 22 * Math.sqrt(me + him);
      if (sd < 1) return L.gap > 0 ? 1 : L.gap < 0 ? 0 : 0.5;
      var z = mean / sd / Math.SQRT2, t = 1 / (1 + 0.3275911 * Math.abs(z));
      var erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z);
      return 0.5 * (1 + (z < 0 ? -erf : erf));
    }
    var tail = function (mu, k) { var p = 0, term = Math.exp(-mu); for (var i = 0; i < k; i++) { p += term; term *= mu / (i + 1); } return 1 - p; };
    var p0 = Math.min(0.97, Math.max(0.03, trkImplied(L.odds) || 0.5)), lo = 0.001, hi = 12;
    for (var it = 0; it < 40; it++) { var mid = (lo + hi) / 2; if (tail(mid, L.n) < p0) lo = mid; else hi = mid; }
    /* he sat in an earlier drive and the leg is not a passing one: as is */
    return tail((lo + hi) / 2 / DRIVES * mine, L.n - L.have);
  }
  var TRKD = {}, OPENSLIP = {};
  /* ---- a man's yards and catches by quarter (Dec 31, 2026) ----
     ESPN's summary keeps them for the whole game only, so they are read off
     the words of each play, "J.Burrow pass short right to J.Chase for 13
     yards", college's "#8 D.Raiola pass complete short right to #1 D.Moore
     caught at ORE29, for 5 yards". The initial and surname are tied to the one
     man of the club with the ball who is written that way in this game's own
     box score; two who fit are no one. A play wiped out, and the first word
     of one that was reversed, are not counted, and a run brought back by a
     flag ends where the flag was enforced. What it counts is shown only
     where it adds up to his line in the box (byQuarter).
     {id: {pass|rush|rec|catch|ptd|rtd|td: {quarter: n}}} */
  function playQuarters(d, box) {
    var out = {}, seen = {}, men = [];
    var plain = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\u2019/g, "'"); };
    (box || []).forEach(function (t) {
      var tid = String((t.team || {}).id || "");
      (t.statistics || []).forEach(function (c) {
        var k = { passing: "pass", rushing: "rush", receiving: "rec" }[c.name];
        if (k) (c.athletes || []).forEach(function (a) {
          var id = String((a.athlete || {}).id || ""), nm = plain((a.athlete || {}).displayName);
          if (!id || !nm) return;
          var m = men.filter(function (x) { return x.id === id; })[0];
          if (!m) {
            var w = nm.replace(/,?\s+(jr|sr|ii|iii|iv|v)\.?$/i, "").split(" "), loose = function (n) { return n.replace(/[^a-z]/ig, "").split("").join("[^a-z]*"); }, last = loose(w.slice(1).join(""));
            m = { id: id, tid: tid, full: nm.toLowerCase(), first: w[0].toLowerCase().replace(/[^a-z]/g, ""), no: String((a.athlete || {}).jersey || ""), does: {},
                  re: last ? new RegExp("^(?:[A-Z]\\.\\s?)?(?:" + last + "|" + loose(w[w.length - 1]) + ")(?![a-z\\-])", "i") : null };
            men.push(m);
          }
          m.does[k] = 1;
        });
      });
    });
    /* who the words open with, of the men with a line of that kind */
    var who = function (words, kind, tid) {
      var m = /^(?:#(\d+)\s+)?([A-Za-z'\-]+)\.\s*(.*)$/.exec(words);
      if (!m) return "";
      var ini = m[2].toLowerCase().replace(/[^a-z]/g, "");
      var can = men.filter(function (x) { return x.does[kind] && (!tid || !x.tid || x.tid === tid); });
      var all = can.filter(function (x) { return x.re && x.re.test(m[3]); });
      var hit = all.filter(function (x) { return x.first.slice(0, ini.length) === ini; });
      if (hit.length > 1 && m[1]) hit = hit.filter(function (x) { return x.no === m[1]; });
      /* Bam Knight is written Z.Knight: the club's one man of that surname,
         else college's one man in that number */
      if (!hit.length) hit = all.length || !m[1] ? all : can.filter(function (x) { return x.no === m[1]; });
      return hit.length === 1 ? hit[0].id : "";
    };
    var whole = function (nm, kind, tid) {
      var k = nm.trim().toLowerCase(), hit = men.filter(function (x) { return x.does[kind] && (!tid || !x.tid || x.tid === tid) && x.full === k; });
      return hit.length === 1 ? hit[0].id : hit.length ? "" : who(nm.trim(), kind, tid);
    };
    var yards = function (x) {
      var m = /\bfor (?:(no gain)|((?:a )?loss of )?(-?\d+) (?:yards?|yds?)( loss)?)/i.exec(x);
      return !m ? null : m[1] ? 0 : m[2] || m[4] ? -m[3] : +m[3];
    };
    /* what a run or a catch is worth once a flag or a loose ball has its say:
       college writes it, "17 yards gain (2)"; else it ends where the flag was
       enforced, or where a ball lost to the other side was touched, when that
       is short of the spot he reached; his own side's recovery is ESPN's own
       count for the play */
    var worth = function (x, pl) {
      var y = yards(x), own = /\bfor \d+ yards? (?:gain|loss) \((-?\d+)\)/.exec(x);
      if (y == null || own) return own ? +own[1] : y;
      var loose = /FUMBLES/.test(x);
      if (loose && /\brecover(?:s|ed by)\b/.test(x)) return typeof pl.statYardage === "number" ? pl.statYardage : y;
      var end = /\b(?:to|at)(?: the)? (?:([A-Z]{2,5}) ?)?(\d+) for /.exec(x) || /\byards?(?: gain| loss)? to the ([A-Z]{2,5}?) ?(\d+)\b/.exec(x);
      var spot = loose ? /\b(?:touched|RECOVERED by \S+) at (?:([A-Z]{2,5}) )?(-?\d+)/.exec(x)
        : /PENALTY on .*?enforced at (?:([A-Z]{2,5}) )?(\d+)/.exec(x) || /PENALTY .*? yards? from ([A-Z]{2,5}?) ?(\d+) to/.exec(x);
      if (!end && spot && /TOUCHDOWN NULLIFIED/i.test(x)) return y - spot[2];
      if (!end || !spot) return y;
      var far = end[1] === spot[1] || !end[1] || !spot[1] ? Math.abs(end[2] - spot[2]) : 100 - end[2] - spot[2];
      /* which way he was going, from the yards to the end zone at the snap */
      var go = (pl.start || {}).yardsToEndzone, ab = end[1] || spot[1];
      if (loose && typeof go !== "number") return y;
      if (typeof go === "number" && ab) {
        var away = function (m) { return !m[1] ? 50 : m[1] === ab ? +m[2] : 100 - m[2]; };
        var e = go - y, theirs = end[1] ? Math.abs(away(end) - e) <= 1 : Math.abs(away(spot) - e) <= Math.abs(100 - away(spot) - e);
        far = (theirs ? away(spot) - away(end) : away(end) - away(spot));
      }
      return y - Math.max(0, far);
    };
    var RUN = /^(?:#\d+\s+)?[A-Za-z'\-]+\.\s*(?:(?!\bpass\b)[^(,]|, (?:Jr|Sr|I))*?\s(?:left|right|up the middle|scrambles|kneels|rush|sacked|to (?:[A-Z]{2,4} )?-?\d+ for)\b/;
    (((d.drives || {}).previous) || []).concat((d.drives || {}).current ? [(d.drives || {}).current] : []).forEach(function (dr) {
      var tid = String((dr.team || {}).id || "");
      (dr.plays || []).forEach(function (pl) {
        var q = (pl.period || {}).number, x = plain(pl.text), m, y;
        if (!pl.id || seen[pl.id] || !q || !x) return;
        seen[pl.id] = 1;
        x = x.split(/\bREVERSED\.\s*/).pop().split(/\s*The previous play is under/)[0]
          .split(/\s*TWO-POINT CONVERSION|\s#\d+ [^#]*? (?:kick|pass|rush) attempt/)[0];
        if (/\bno play\b/i.test(x)) return;
        var add = function (id, k, n) { if (!id) return; var s = out[id] = out[id] || {}; s = s[k] = s[k] || {}; s[q] = (s[q] || 0) + n; };
        var td = /\bTOUCHDOWN\b(?! nullified)|\bfor a TD\b|^.+? -?\d+ Yds? (?:pass from|run|rush)\b/i.test(x) ? 1 : 0;
        var caught = function (a, b, n) { add(a, "pass", n); add(b, "rec", n); add(b, "catch", 1); if (td) { add(a, "ptd", 1); add(b, "td", 1); } };
        var ran = function (a, n) { add(a, "rush", n); if (td) add(a, "rtd", 1); };
        /* a score already rewritten: "Harry Lodge 17 Yd pass from Madden Iamaleava" */
        if ((m = /^(.+?) (-?\d+) Yds? (?:(pass) from (.+?)|run|rush)\s*(?:\(|$)/i.exec(x))) {
          if (m[3]) caught(whole(m[4], "pass", tid), whole(m[1], "rec", tid), +m[2]);
          else ran(whole(m[1], "rush", tid), +m[2]);
          return;
        }
        /* and college's plain words: "EJ Crowell run for 9 yds to the ECU 3" */
        if ((m = /^([^#(]+?) pass (?:complete )?to (.+?) for /.exec(x)) && yards(x) != null) { caught(whole(m[1], "pass", tid), whole(m[2], "rec", tid), yards(x)); return; }
        if ((m = /^([^#(]+?) (?:run|sacked by .+?) for /.exec(x)) && yards(x) != null) { ran(whole(m[1], "rush", tid), yards(x)); return; }
        /* the formation, the clock and who reported in come first */
        x = x.replace(/^(?:\s*\([^)]*\)\s*|\s*(?:No Huddle-Shotgun|No Huddle|Shotgun)\s+|[^.]*\.?[^.]* reported in as eligible\.\s*|\s*Direct snap to [^ ]+?\.\s+)+/i, "").trim();
        /* thrown away on purpose is a sack in college */
        if (/^#\d+ .*pass incomplete.*Intentional Grounding(?! declined)/.test(x) && typeof pl.statYardage === "number") { add(who(x, "rush", tid), "rush", pl.statYardage); return; }
        y = worth(x, pl);
        if (y == null) return;
        if ((m = /\spass (?!incomplete|intercepted)(?:complete )?(?:(?:short|deep) )?(?:(?:left|right|middle) )?to /.exec(x)) && !/INTERCEPTED/.test(x)) {
          caught(who(x, "pass", tid), who(x.slice(m.index + m[0].length), "rec", tid), y);
        } else if (RUN.test(x) && !/\b(?:punts?|kicks|kickoff)\b/.test(x.split(/\bfor\b/)[0])) {
          /* a sack is a run backward in college and no run at all in the NFL,
             nor is a snap he dropped and then threw or was sacked on */
          if (/\bFUMBLES, and recovers at .*(?:\bpass\b|\bsacked\b)/.test(x)) return;
          if (/\bsacked\b/.test(x.split(/\bfor\b/)[0]) && !/^(?:#|[^ ]+ sacked for loss)/.test(x)) return;
          ran(who(x, "rush", tid), y);
        }
      });
    });
    return out;
  }
  /* what ESPN's summary says of one game: score, state, win chance, and each
     passer's yards, passing and rushing touchdowns, by his own ESPN id */
  function trkRead(d) {
    var comp = (((d.header || {}).competitions) || [{}])[0] || {};
    var st = (comp.status || {}).type || {}, out = { state: st.state || "pre", sc: {}, wp: null, qb: {} };
    out.detail = (st.state === "in") ? (st.shortDetail || "") : "";
    out.period = (comp.status || {}).period; out.clock = (comp.status || {}).displayClock;
    (comp.competitors || []).forEach(function (c) { out.sc[c.homeAway] = c.score; });
    /* each quarter's points, for a leg settled at the half (HT/FT) */
    out.ls = {}; out.dk = !!st.dk;
    (comp.competitors || []).forEach(function (c) {
      out.ls[c.homeAway] = (c.linescores || []).map(function (q) { return parseFloat(q.displayValue != null ? q.displayValue : q.value) || 0; });
    });
    var wp = d.winprobability || [];
    if (wp.length) out.wp = wp[wp.length - 1].homeWinPercentage;
    /* before kickoff there is no curve, only ESPN's projection: the slip's
       football legs show it till the first snap (Jose, Nov 14, 2026) */
    else { var hp0 = parseFloat((((d.predictor || {}).homeTeam) || {}).gameProjection); if (!isNaN(hp0)) out.wp = hp0 / 100; }
    out.men = {}; out.byId = {}; out.tid = {}; out.scoring = d.scoringPlays || [];
    (comp.competitors || []).forEach(function (c) { out.tid[c.homeAway] = String(c.id || (c.team || {}).id || ""); });
    ((d.boxscore || {}).players || []).forEach(function (t) {
      var tid0 = String((t.team || {}).id || "");
      (t.statistics || []).forEach(function (grp) {
        var lab = grp.labels || [], iy = lab.indexOf("YDS"), it = lab.indexOf("TD");
        (grp.athletes || []).forEach(function (a) {
          var nm = (a.athlete || {}).displayName || "", man = out.men[nm] = out.men[nm] || { id: String((a.athlete || {}).id || ""), st: {}, tm: tid0, nm: nm };
          out.byId[man.id] = man; man.plays = d.scoringPlays;
          var line = man.st[grp.name] = {};
          lab.forEach(function (l, i) { line[l] = (a.stats || [])[i]; });
          var id = String((a.athlete || {}).id || ""), s = a.stats || [], q = out.qb[id] = out.qb[id] || { yd: 0, ptd: 0, rtd: 0 };
          if (grp.name === "passing") { q.yd = parseInt(s[iy], 10) || 0; q.ptd = parseInt(s[it], 10) || 0; }
          if (grp.name === "rushing") q.rtd = parseInt(s[it], 10) || 0;
        });
      });
    });
    /* each man's touchdowns by quarter, off ESPN's scoring plays: thrown
       ("... pass from Sam Darnold") and scored (the name the line opens
       with). The line carries a full name and no id, so the name is tied to
       the one man in this game's own box score who is written that way;
       a name two men share is given to neither (Dec 25, 2026) */
    out.tdq = {};
    var named = function (nm) {
      var k = String(nm || "").trim(), hit = out.men[k] ? [out.men[k]] : [];
      if (!hit.length) {
        var f0 = k.toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, "").replace(/[^a-z]/g, "");
        hit = Object.keys(out.men).filter(function (n) { return n.toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, "").replace(/[^a-z]/g, "") === f0; }).map(function (n) { return out.men[n]; });
      }
      return hit.length === 1 && hit[0].id ? hit[0].id : "";
    };
    /* a settled game's file keeps a scoring play's words and id only: its
       quarter is the same play's in the drives */
    var perOf = {}, fg = out.fg = { box: 0, plays: 0, by: {}, over: false };
    (((d.drives || {}).previous) || []).concat((d.drives || {}).current ? [(d.drives || {}).current] : []).forEach(function (dr) {
      (dr.plays || []).forEach(function (pl) { if (pl.id) perOf[String(pl.id)] = (pl.period || {}).number || 0; if (pl.statYardage != null) out.whole = 1; });
    });
    /* the game's made field goals, both clubs': the kickers' lines and the
       scoring plays (fgCount in clock/watch.js, the same rule) */
    ((d.boxscore || {}).players || []).forEach(function (t) {
      (t.statistics || []).forEach(function (c) {
        if (c.name !== "kicking") return;
        var i = (c.labels || []).indexOf("FG");
        (c.athletes || []).forEach(function (a) { fg.box += parseInt(String((a.stats || [])[i] || ""), 10) || 0; });
      });
    });
    (d.scoringPlays || []).forEach(function (sp) {
      if (!FGMADE.test(String(sp.text || ""))) return;
      var q = (sp.period || {}).number || perOf[String(sp.id)] || 0;
      fg.plays++; if (q) fg.by[q] = (fg.by[q] || 0) + 1;
    });
    /* every touchdown of the game and each club's catches (tdCount, recCount
       in clock/watch.js, the same rules) */
    var td = out.td = { box: 0, plays: 0, by: {}, over: false }, rest = 0;
    out.rec = [0, 1].map(function () { return { box: 0, plays: 0, by: null, over: false }; });
    (d.scoringPlays || []).forEach(function (sp) {
      var k = String((sp.scoringType || {}).name || ""), tx = String(sp.text || ""), isFg = FGMADE.test(tx), bare = tx.replace(/\([^)]*\)/g, " ");
      if (!(k ? k === "touchdown" : !!bare.trim() && !isFg && !/\bsafety\b|\bdefensive (?:pat|2|two|extra)|conversion/i.test(bare))) { if (!isFg) rest++; return; }
      var q = (sp.period || {}).number || perOf[String(sp.id)] || 0;
      td.plays++; if (q) td.by[q] = (td.by[q] || 0) + 1;
    });
    ((d.boxscore || {}).players || []).forEach(function (t) {
      var tm = t.team || {}, x = (comp.competitors || []).filter(function (y) { return String((y.team || {}).id || y.id) === String(tm.id) || (y.team || {}).abbreviation === tm.abbreviation; })[0];
      if (!x) return;
      var o = out.rec[x.homeAway === "home" ? 1 : 0]; o.tid = String((x.team || {}).id || x.id || "");
      (t.statistics || []).forEach(function (c) {
        var k = c.name === "receiving" ? ["box", "REC"] : c.name === "passing" ? ["plays", "C/ATT"] : null;
        if (k) (c.athletes || []).forEach(function (a) { o[k[0]] += parseInt(String((a.stats || [])[(c.labels || []).indexOf(k[1])] || ""), 10) || 0; });
      });
    });
    var end0 = (d.scoringPlays || []).slice(-1)[0], pts0 = (+out.sc.away || 0) + (+out.sc.home || 0);
    /* DraftKings' word that it is over can come before ESPN's last kick */
    fg.over = st.state === "post" && !st.dk && ((d.boxscore || {}).players || []).length === 2 &&
      (end0 ? end0.homeScore == null || +end0.awayScore + +end0.homeScore === pts0 : pts0 === 0);
    td.box = Math.max(0, Math.min(td.plays, Math.floor((pts0 - 3 * fg.plays) / 6)));
    td.over = fg.over && pts0 <= 8 * td.plays + 3 * fg.plays + 2 * rest;
    out.rec.forEach(function (o) { o.over = fg.over; });
    (d.scoringPlays || []).forEach(function (sp) {
      var tx = String(sp.text || ""), n = (sp.period || {}).number || perOf[String(sp.id)] || 0, ty = String((sp.type || {}).text || "");
      if (!n || /field goal|safety/i.test(ty + " " + tx) || !(/touchdown/i.test(ty) || /^.+?\s+\d+\s+Yds?\b/i.test(tx))) return;
      var add = function (id, k) { if (!id) return; var m = out.tdq[id] = out.tdq[id] || {}, q = m[k] = m[k] || {}; q[n] = (q[n] || 0) + 1; };
      var thrown = /\bpass from (.+?)(?:\s*\(|$)/i.exec(tx), who = /^(.+?)\s+\d+\s+Yds?\b/i.exec(tx);
      if (thrown) add(named(thrown[1]), "ptd");
      if (who) add(named(who[1]), /rush|run/i.test(ty + " " + tx) && !thrown ? "rtd" : "td");
    });
    /* each play with its quarter and clock, for a leg that asks when; who
       threw each club's last pass; who has the ball and how far out */
    out.plays = []; out.lp = {};
    var pas = /(?:^|\)\s*)([A-Z])[A-Za-z'\-]*\.\s?([A-Z][A-Za-z'\-]+)(?:\s(?:Jr|Sr|II|III|IV)\.?)?\s+(?:pass|sacked|scrambles)\b/;
    var fold4 = function (x) { return String(x || "").toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, "").replace(/[^a-z]/g, ""); };
    (((d.drives || {}).previous) || []).concat((d.drives || {}).current ? [(d.drives || {}).current] : []).forEach(function (dr) {
      var dt0 = String((dr.team || {}).id || "");
      (dr.plays || []).forEach(function (pl) {
        out.plays.push({ q: (pl.period || {}).number, c: (pl.clock || {}).displayValue, t: pl.text || "" });
        var m = pas.exec(pl.text || "");
        if (m && dt0) {
          var hit = Object.keys(out.byId).filter(function (id) {
            var mn = out.byId[id], w = mn.nm.split(" ");
            return mn.tm === dt0 && mn.st.passing && w[0][0] === m[1] && fold4(w.slice(1).join(" ")) === fold4(m[2]);
          });
          if (hit.length === 1) out.lp[dt0] = hit[0];
        }
      });
    });
    /* what byQuarter reads, worked out the first time a leg asks */
    var box0 = d.box0 || (d.boxscore || {}).players || [], got0 = null;
    Object.keys(perOf).forEach(function (k) { if (out.state === "post" && !(out.period >= perOf[k])) out.period = perOf[k]; });
    out.quarters = function () {
      if (got0) return got0;
      got0 = { by: playQuarters(d, box0), men: {}, last: 0 };
      Object.keys(perOf).forEach(function (k) { got0.last = Math.max(got0.last, perOf[k]); });
      box0.forEach(function (t) {
        (t.statistics || []).forEach(function (grp) {
          (grp.athletes || []).forEach(function (a) {
            var id = String((a.athlete || {}).id || ""), m = got0.men[id] = got0.men[id] || { nm: (a.athlete || {}).displayName || "", st: {}, plays: d.scoringPlays }, line = m.st[grp.name] = {};
            (grp.labels || []).forEach(function (l, i) { line[l] = (a.stats || [])[i]; });
          });
        });
      });
      return got0;
    };
    var cur0 = (d.drives || {}).current, cp = cur0 && (cur0.plays || []).length ? cur0.plays[cur0.plays.length - 1] : null;
    if (cur0 && out.state === "in") {
      out.poss = String(((cp && cp.end && cp.end.team) || {}).id || (cur0.team || {}).id || "");
      out.toGoal = cp && cp.end && typeof cp.end.yardsToEndzone === "number" ? cp.end.yardsToEndzone : null;
    }
    return out;
  }
  /* ---- a leg the board holds no price for: the props ----
     Tackles, yards, catches, a yes or no on the first quarter -- found in
     the one game it is on, the man in that game's own box score (Jose,
     Sep 29, 2026: "8 tackles ... a receiver to get 40 yards ... a yes or no
     first-quarter reception"). The game is DraftKings' own event number,
     through site/dkevents.json, else the two clubs its event is written
     with; never a written name alone. */
  var DKEVENTS = {};
  fetch("dkevents.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; })
    .then(function (j) { DKEVENTS = j || {}; }).catch(function () {});
  function trkGameOf(lg) {
    if (lg.g) return String(lg.g);
    if (lg.ev && DKEVENTS[lg.ev]) return DKEVENTS[lg.ev];
    var m = /^([A-Z]{2,4})\s+\S.*?\s@\s([A-Z]{2,4})\s/.exec(String(lg.evn || "") + " ");
    if (!m) return "";
    var near = (typeof SCHED === "object" ? SCHED : []).filter(function (g) {
      return g[3] === m[1] && g[4] === m[2] && Math.abs(Date.parse(g[2]) - Date.now()) < 5 * 86400000;
    });
    return near.length === 1 ? String(near[0][1]) : "";
  }
  /* the stat a market names, where it is in ESPN's box score, how it is said */
  var PROPSTAT = [
    [/rush(ing)? \+ rec(eiving)? yards|rush \+ rec yds/i, [["rushing", "YDS"], ["receiving", "YDS"]], "RUSH+REC YDS"],
    [/receiving yards|rec yds/i, [["receiving", "YDS"]], "REC YDS"],
    [/longest reception/i, [["receiving", "LONG"]], "LONG REC"],
    [/receptions/i, [["receiving", "REC"]], "REC"],
    [/rushing yards|rush yds/i, [["rushing", "YDS"]], "RUSH YDS"],
    [/rushing attempts|carries/i, [["rushing", "CAR"]], "CAR"],
    /* a TD leg on a game the board drew no ladder for (Sayin 2+, Oct 17, 2026) */
    [/passing touchdowns|pass tds/i, [["passing", "TD"]], "PTD"],
    [/rushing touchdowns|rush tds/i, [["rushing", "TD"]], "RTD"],
    [/passing yards|pass yds/i, [["passing", "YDS"]], "PASS YDS"],
    [/completions/i, [["passing", "C/ATT", 0]], "COMP"],
    [/pass(ing)? attempts/i, [["passing", "C/ATT", 1]], "ATT"],
    [/interceptions thrown|interceptions/i, [["passing", "INT"]], "INT"],
    [/tackles \+ assists|tackles and assists|total tackles/i, [["defensive", "TOT"]], "TKL+AST"],
    [/solo tackles/i, [["defensive", "SOLO"]], "SOLO"],
    /* DraftKings' plain "Tackles" counts assists too (Oct 8, 2026: Trotter 4+) */
    [/\btackles\b/i, [["defensive", "TOT"]], "TKL+AST"],
    [/field goals? made|field goals?/i, [["kicking", "FG", 0]], "FG"],
    [/sacks/i, [["defensive", "SACKS"]], "SACKS"],
    [/\s*\b(anytime (touchdown|td)( scorer)?|touchdown scorer)\b/i, [["rushing", "TD"], ["receiving", "TD"]], "TD"]
  ];
  /* ---- a leg on the game itself, no man's (Dec 30, 2026) ----
     "Total Field Goals", Over 2.5, tied to its game by build/slip_track.py and
     settled by gameLeg in clock/watch.js: the same names, the same rule. The
     count shown is the newest of ESPN's two lists; it settles on what both
     hold. {line, need, under, n, by, what, st}, null for any other leg */
  var GAMELEG = [[/^total field goals(?: made)?$/i, "fg", "FG", "Field Goals"], [/^total touchdowns$/i, "td", "TD", "Touchdowns"], [/^team receptions$/i, "rec", "REC", "Receptions", 1]];
  var FGMADE = /\byds?\.?\s+(?:field goal\b(?!\s*(?:return|attempt|is\s+no|no\b|miss|block))|FG\s+GOOD\b(?![^(]*\breturn))/i;
  function gameLeg(lg, r) {
    var row = GAMELEG.filter(function (x) { return x[0].test(String(lg.market || "").trim()); })[0];
    /* "Over 5.5" on the game's count, "UGA 20+" on one club's */
    var k = /^(?:(\S+)\s+)?(?:(over|under)\s+(\d+(?:\.\d+)?)|(\d+)\+)$/i.exec(String(lg.pick || "").trim());
    if (!row || !k || !!row[4] !== !!k[1]) return null;
    var s = k[1] ? String(lg.evn || "").split("@").map(function (t) { return t.trim().toUpperCase(); }).indexOf(k[1].toUpperCase()) : -1;
    var c = (r && (row[4] ? (r[row[1]] || [])[s] : r[row[1]])) || { box: 0, plays: 0, by: {}, over: false }, both = Math.min(c.box, c.plays);
    var o = { s: s, ab: k[1] ? k[1].toUpperCase() : "", tid: c.tid, plus: !!k[4], line: k[4] ? +k[4] - 0.5 : +k[3], under: /^u/i.test(k[2] || ""), n: row[1] === "fg" || c.over ? Math.max(c.box, c.plays) : both, by: c.by, what: row[2], name: row[3], st: "", sure: c.over && c.box === c.plays };
    o.need = Math.floor(o.line) + 1;
    if (both > o.line) o.st = o.under ? "lost" : "won";
    else if (o.sure && both !== o.line) o.st = o.under ? "won" : "lost";
    return o;
  }
  /* the winning margin (Jan 1, 2027): "ND by 1-12", "UGA by 13+". His club's
     lead is the count, the final settles it, overtime counted; the same rule
     as marginLeg in clock/watch.js. {ab, s, lo, hi, by, say, st}, else null */
  function marginLeg(lg, r) {
    var k = /^winning margin$/i.test(String(lg.market || "").trim()) && /^(\S+) by (\d+)(?:-(\d+)|\+)$/i.exec(String(lg.pick || "").trim());
    if (!k) return null;
    var two = String(lg.evn || "").split("@").map(function (t) { return t.trim().toUpperCase(); }), ab = k[1].toUpperCase();
    var o = { ab: ab, s: two.length === 2 ? two.indexOf(ab) : -1, lo: +k[2], hi: k[3] ? +k[3] : Infinity, by: null, say: "", st: "" };
    o.want = k[3] ? k[2] + "\u2013" + k[3] : k[2] + "+";
    if (!r || r.state === "pre" || o.s < 0) return o;
    var a = +r.sc.away || 0, b = +r.sc.home || 0;
    o.by = o.s ? b - a : a - b;
    o.say = o.by > 0 ? "+" + o.by : o.by < 0 ? "\u2212" + -o.by : "0";
    if (r.state === "post" && (a || b)) o.st = o.by >= Math.max(1, o.lo) && o.by <= o.hi ? "won" : "lost";
    return o;
  }
  /* a club to win both halves (Jan 1, 2027): market "Win Both Halves", pick
     "UGA". Lost once the first half ends without a lead, won only at the
     final, a tied half not won, overtime in the second; the same rule as
     halvesLeg in clock/watch.js. ls: [[away, home], ...]. {ab, s, one, two:
     his points and theirs in each half, two null before it starts, st} */
  function halvesLeg(lg, ls, half, fin, sc) {
    if (!/^win both halves$/i.test(String(lg.market || "").trim())) return null;
    var ab = String(lg.pick || "").trim().toUpperCase(), s = String(lg.evn || "").split("@").map(function (t) { return t.trim().toUpperCase(); }).indexOf(ab);
    var o = { ab: ab, s: s, one: [0, 0], two: null, st: "" }, all = [0, 0], i0 = s < 0 ? 0 : s;
    (ls || []).forEach(function (x, i) {
      if (i > 1 && !o.two) o.two = [0, 0];
      var to = i < 2 ? o.one : o.two, a = [+x[i0] || 0, +x[1 - i0] || 0];
      to[0] += a[0]; to[1] += a[1]; all[0] += a[0]; all[1] += a[1];
    });
    if (s < 0 || !sc || (ls || []).length < 2 || all[0] !== (+sc[s] || 0) || all[1] !== (+sc[1 - s] || 0)) return o;
    if (half && o.one[0] <= o.one[1]) o.st = "lost";
    else if (fin) o.st = o.two && o.two[0] > o.two[1] ? "won" : "lost";
    return o;
  }
  /* the same, off a football game's read */
  function fbHalves(lg, r) {
    var a = ((r || {}).ls || {}).away || [], b = ((r || {}).ls || {}).home || [];
    var ls = a.map(function (x, i) { return [x, b[i] || 0]; }), on = r && r.state !== "pre";
    return halvesLeg(lg, ls, on && (r.state === "post" || +r.period > 2 || /half/i.test(r.detail || "")), on && r.state === "post" && !r.dk, on ? [r.sc.away, r.sc.home] : null);
  }
  /* a club's catches by quarter: every receiver's own, where each adds up */
  function clubCatches(r, tid) {
    var by = {}, ok = !!r;
    Object.keys((r || {}).byId || {}).forEach(function (id) {
      var m = r.byId[id], n = ok && m.tm === tid && m.st.receiving ? parseInt(m.st.receiving.REC, 10) || 0 : 0;
      if (!n) return;
      var q = byQuarter(r, id, "REC", n);
      if (!q) { ok = false; return; }
      Object.keys(q).forEach(function (k) { by[k] = (by[k] || 0) + q[k]; });
    });
    return ok ? by : null;
  }
  /* who and what a prop leg says: "DeVonta Smith to Have 40+ Receiving
     Yards", or a market "Zack Baun Tackles + Assists" picked "Over 7.5" */
  function propParse(lg) {
    var pick = String(lg.pick || ""), mk = String(lg.market || ""), m;
    var yn = /^(yes|no)$/i.exec(pick.trim());
    if ((m = /^(.+?) to (?:have|record|score) (\d+)\+ (.+)$/i.exec(pick))) return { who: m[1], n: +m[2], over: true, what: m[3], mk: mk };
    var who = mk.replace(/\s*(-|\u2013)?\s*(o\/u|over\/under|milestones?|alt(ernate)?)\s*$/i, "");
    var stat = PROPSTAT.filter(function (p) { return p[0].test(who); })[0];
    if (stat) who = who.replace(stat[0], "").replace(/\s+(\d(st|nd|rd|th) quarter|first quarter)$/i, "").trim();
    if (yn) {
      /* "DeVonta Smith 1st Quarter Reception": the man is what comes before
         the quarter or the event it asks about */
      var man0 = mk.replace(/\s+((1st|2nd|3rd|4th|first) (quarter|half)|to (score|record|have)|anytime|first|reception|touchdown|td)\b.*$/i, "").trim();
      return { who: man0 || who || pick, yes: /yes/i.test(yn[1]), what: mk, mk: mk };
    }
    if ((m = /^(over|under)\s+([\d.]+)$/i.exec(pick))) return { who: who, n: /over/i.test(m[1]) ? Math.floor(+m[2]) + 1 : Math.floor(+m[2]), over: /over/i.test(m[1]), line: +m[2], what: mk, mk: mk };
    if ((m = /^(\d+)\+$/.exec(pick.trim()))) return { who: who, n: +m[1], over: true, what: mk, mk: mk };
    return { who: who || pick, what: mk, mk: mk };
  }
  /* a head to head on two men's yards or catches ("Javonte Williams v
     Bhayshul Tuten - Rushing Yards Moneyline", the pick a man): his man
     first, both counts, each man found by his own id where the leg has it.
     null for any other market -- a spread or a total is not one. ya and yb
     are null for a man the box score does not hold */
  function vsLeg(lg, r) {
    var m = /^(.+?)\s+vs?\.?\s+(.+?)\s+-\s+(.+?)\s+moneyline$/i.exec(String(lg.market || "").trim());
    var stat = m && PROPSTAT.filter(function (p) { return p[0].test(m[3]); })[0];
    if (!stat) return null;
    var fold = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").replace(/\s+/g, " ").trim().toLowerCase(); };
    var pk = fold(String(lg.pick || "").split(" \u00b7 ")[0]), first = pk === fold(m[1]), second = pk === fold(m[2]);
    if (first === second) return null;
    var side = function (name, id) {
      var man = propMan(r, name, id);
      return { name: name, id: man && man.id ? man.id : String(id || ""), v: man ? statSum(man, stat) : null };
    };
    var a = side(first ? m[1] : m[2], lg.pid), b = side(first ? m[2] : m[1], lg.opp);
    /* decided at the final, the higher count. A tie is a push and a man who
       never played voids the leg (DraftKings' football rules), and the board
       keeps neither, so both are left open */
    var st = r && r.state === "post" && a.v != null && b.v != null && a.v !== b.v ? (a.v > b.v ? "won" : "lost") : "";
    return { a: a, b: b, what: stat[2], st: st };
  }
  function statSum(man, stat) {
    var n = 0;
    stat[1].forEach(function (src) {
      var v = ((man.st[src[0]] || {})[src[1]]);
      if (src[2] !== undefined && v) v = String(v).split("/")[src[2]];
      n += parseFloat(v) || 0;
    });
    /* an anytime touchdown is any he scored (otherTd) */
    return stat[2] === "TD" ? n + otherTd(man.st, man.nm, man.plays) : n;
  }
  /* a man's count by quarter, {quarter: n}, for the stats the plays give one
     for; have is the count his leg shows. Null where the plays do not add up
     to his line in the box they came with: nothing is shown before a wrong
     number. The live line can be a play ahead of them (dkPatch), and what it
     is ahead by is the quarter's being played, where the last play read is of
     that same quarter */
  var BYQ = { "REC YDS": ["rec"], "RUSH YDS": ["rush"], "PASS YDS": ["pass"], "RUSH+REC YDS": ["rush", "rec"], "REC": ["catch"], "PTD": ["ptd"], "RTD": ["rtd"], "TD": ["rtd", "td"] };
  function byQuarter(r, id, name, have) {
    var ks = BYQ[name], stat = PROPSTAT.filter(function (p) { return p[2] === name; })[0];
    if (!ks || !stat || !r || !r.quarters || !Object.keys(r.byId).length) return null;
    var Q = r.quarters(), key = String(id || ""), m = Q.men[key], had = m ? statSum(m, stat) : 0;
    /* a touchdown is in the scoring plays and in the play itself: either
       list that adds up will do */
    var sums = (/TD$/.test(name) ? [r.tdq, Q.by] : [Q.by]).map(function (src) {
      var o = { by: {}, n: 0 }, mine = src[key] || {};
      ks.forEach(function (k) { Object.keys(mine[k] || {}).forEach(function (q) { o.by[q] = (o.by[q] || 0) + mine[k][q]; o.n += mine[k][q]; }); });
      return o;
    });
    var fit = function (n) { return sums.filter(function (o) { return o.n === n; })[0]; };
    if (fit(have)) return fit(have).by;
    var was = fit(had), more = have - had;
    if (r.state !== "in" || !was || !r.period || Q.last !== r.period || (more < 0 && !/YDS$/.test(name))) return null;
    was.by[r.period] = (was.by[r.period] || 0) + more;
    return was.by;
  }
  /* the man in the game's own box score: the whole written name, else one
     man only whose surname and first initial fit -- two who fit is no one */
  function propMan(r, who, id) {
    if (!r || !r.men || !who) return null;
    /* his own ESPN id settles it where the leg carries one (Dec 27, 2026: two
       Williamses in one game) */
    if (id && r.byId && r.byId[String(id)]) return r.byId[String(id)];
    var fold = function (x) { return String(x).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").trim().toLowerCase(); };
    var w = fold(who), all = Object.keys(r.men);
    var hit = all.filter(function (n) { return fold(n) === w; });
    if (hit.length !== 1 && !id) {
      var parts = w.split(" "), last = parts[parts.length - 1], ini = parts[0][0];
      hit = all.filter(function (n) { var f = fold(n).split(" "); return f[f.length - 1] === last && f[0][0] === ini; });
    }
    return hit.length === 1 ? r.men[hit[0]] : null;
  }
  /* the touchdowns a club's defense and special teams have (dstPlay in
     clock/watch.js, the same rule): {ab, n, sure}; sure is false while a
     scoring play of theirs has words that do not say. null for any other leg */
  function dstLeg(lg, r) {
    var m = /^([A-Z]{2,4})\b.*\bD\/ST\b.*(anytime|touchdown scorer)/i.exec(String(lg.market || ""));
    if (!m) return null;
    var o = { ab: m[1], n: 0, sure: true };
    var fold = function (x) { return String(x || "").toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, "").replace(/[^a-z]/g, ""); };
    ((r && r.scoring) || []).forEach(function (p) {
      var x = String(p.text || "");
      if (String((p.team || {}).abbreviation || "") !== o.ab) return;
      if (/(Interception|Kickoff|Kick|Punt)\s+Return\b|Return of (a )?(Blocked|Missed)/i.test(x)) { o.n++; return; }
      var f = /^(.*?)\s+(?:-?\d+\s+Yds?\s+)?Fumble (?:Return|Recovery)\b/i.exec(x);
      if (f) {
        var man = Object.keys(r.men).filter(function (n) { return fold(n) === fold(f[1]); })[0];
        if (man && parseInt((r.men[man].st.defensive || {}).TD, 10) > 0) o.n++; else o.sure = false;
        return;
      }
      if (!/\bpass from\b|\bYds?\s+(Run|Rush)\b|field goal|\bFG\b|safety|two.?point|2.?pt/i.test(x)) o.sure = false;
    });
    return o;
  }
  function propRow(x, r) {
    var MG = marginLeg(x.lg, r);
    if (MG) {
      var mgs = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
      mgs = mgs === "won" || mgs === "lost" ? mgs : MG.st;
      if (mgs === "lost") TRKLOST[x.lg.sel] = 1;
      TRKST[x.lg.sel] = mgs;
      return '<div class="trkr"><div class="trkm"><div class="trkl"><b>' + esc(MG.ab) + "</b>WIN BY " + MG.want + '</div></div><span class="trkn' +
        (mgs === "won" ? " trkn--won" : mgs === "lost" ? " trkn--lost" : MG.by == null ? " trkn--pre" : "") + '">' + (MG.say || "0") + "</span></div>";
    }
    var HV = fbHalves(x.lg, r);
    if (HV) {
      var hvs = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
      hvs = hvs === "won" || hvs === "lost" ? hvs : HV.st;
      if (hvs === "lost") TRKLOST[x.lg.sel] = 1;
      TRKST[x.lg.sel] = hvs;
      return '<div class="trkr"><div class="trkm"><div class="trkl"><b>' + esc(HV.ab) + '</b>BOTH HALVES</div></div><span class="trkn' +
        (hvs === "won" ? " trkn--won" : hvs === "lost" ? " trkn--lost" : !r || r.state === "pre" ? " trkn--pre" : "") + '">' + (HV.two || HV.one).join("-") + "</span></div>";
    }
    var GL = gameLeg(x.lg, r);
    if (GL) {
      var gst = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
      gst = gst === "won" || gst === "lost" ? gst : GL.st;
      if (gst === "lost") TRKLOST[x.lg.sel] = 1;
      TRKST[x.lg.sel] = gst;
      return '<div class="trkr"><div class="trkm"><div class="trkl"><b>' + (GL.ab ? esc(GL.ab) + " " : "") + (GL.plus ? GL.need + "+ " : (GL.under ? "UNDER " : "OVER ") + GL.line) + "</b>" + GL.what + '</div><div class="trkbar trkbar--one"><i style="width:' +
        Math.min(100, Math.round(GL.n / GL.need * 100)) + "%;background:" + (gst === "won" ? "var(--green)" : gst === "lost" ? "#e2564d" : "#fff") + '"></i></div></div><span class="trkn' +
        (gst === "won" ? " trkn--won" : gst === "lost" ? " trkn--lost" : !r || r.state === "pre" ? " trkn--pre" : "") + '">' + GL.n + "</span></div>";
    }
    var DS = dstLeg(x.lg, r), P = propParse(x.lg), man = propMan(r, P.who, x.lg.pid);
    var stat = PROPSTAT.filter(function (p) { return p[0].test(P.what || "") || p[0].test(P.mk || ""); })[0];
    var st = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
    st = st === "won" ? "won" : st === "lost" ? "lost" : "";
    var over = r && r.state === "post", pre = !r || r.state === "pre";
    var mid = man && man.id ? man.id : x.lg.pid ? String(x.lg.pid) : "";
    var fl = sportOf(x.lg.g) || "nfl";
    var face = mid ? trkFace("face/" + fl + "/" + mid + ".png" + (fl === "mma" ? faceV(mid) : ""), "https://a.espncdn.com/i/headshots/" + fl + "/players/full/" + mid + ".png") : "";
    var name = esc(DS ? DS.ab + " D/ST" : famName(P.who || ""));
    if (DS) face = trkFace(clubPic("nfl", DS.ab.toLowerCase()), clubAway("nfl", DS.ab.toLowerCase()));
    /* a yes or no that asks when: the first quarter, read off the plays */
    var q1 = /1st quarter|first quarter/i.test(P.mk || "");
    if (P.yes !== undefined) {
      var what = q1 && /reception/i.test(P.mk) ? "1Q REC" : esc(String(P.what || "").replace(P.who, "").trim().toUpperCase() || "YES/NO");
      var when = "", happened = false, left = 0;
      if (q1 && r && r.plays && man) {
        var last = String(P.who).split(" ").pop().toLowerCase(), ini = String(P.who).trim()[0].toLowerCase();
        var re = new RegExp("\\bto " + ini + "\\.\\s?" + last + "\\b", "i");
        var got = r.plays.filter(function (p) { return p.q === 1 && re.test(p.t) && !/incomplete|no play|penalty/i.test(p.t); })[0];
        if (got) { happened = true; when = "caught at Q1 " + got.c; }
      }
      var q1over = r && (r.state === "post" || (r.period || 0) > 1);
      if (!st && q1) st = happened ? (P.yes ? "won" : "lost") : (q1over ? (P.yes ? "lost" : "won") : "");
      if (q1 && r && r.state === "in" && r.period === 1 && !happened) {
        var cl = String(r.clock || "15:00").split(":"); left = (+cl[0] * 60 + (+cl[1] || 0));
        when = "Q1 " + r.clock + " left";
      }
      var fill = st ? 100 : q1 && r && r.period === 1 ? Math.round((900 - left) / 900 * 100) : 0;
      if (st === "lost") TRKLOST[x.lg.sel] = 1;
      /* every kind of leg tells the faces how it stands, fights and props too */
      TRKST[x.lg.sel] = st || "";
      var box = st === "won" ? " trkn--won" : st === "lost" ? " trkn--lost" : pre ? " trkn--pre" : "";
      return '<div class="trkr"><span class="trkc">' + face + '</span><div class="trkm"><div class="trkl"><b>' + (P.yes ? "YES" : "NO") + "</b>" + name +
        ' <i>\u00b7 ' + what + '</i></div><div class="trkbar trkbar--one"><i style="width:' + fill + "%;background:" +
        (st === "won" ? "var(--green)" : st === "lost" ? "#e2564d" : "#fff") + '"></i></div>' + (when ? '<div class="trkq">' + esc(when) + "</div>" : "") +
        '</div><span class="trkn' + box + '">' + (st === "won" ? "\u2713" : st === "lost" ? "\u2717" : "\u2014") + "</span></div>";
    }
    /* a count against a line: the bar toward it, the count in the box */
    var have = DS ? DS.n : stat && man ? statSum(man, stat) : 0;
    var n = P.n || 1;
    if (!st && P.over && have >= n) st = "won";
    if (!st && P.over === false && have > (P.line || n)) st = "lost";
    /* a man with no line at all in a finished game may never have played, and
       the books void that leg: it is not called lost here (Dec 27, 2026) */
    if (!st && over && (DS ? DS.sure : man || !x.lg.pid)) st = P.over === false ? "won" : have >= n ? "won" : "lost";
    var pct = Math.min(100, Math.round(have / n * 100));
    if (st === "lost") TRKLOST[x.lg.sel] = 1;
      /* every kind of leg tells the faces how it stands, fights and props too */
      TRKST[x.lg.sel] = st || "";
    var bx = st === "won" ? " trkn--won" : st === "lost" ? " trkn--lost" : pre ? " trkn--pre" : "";
    var lab = (P.over === false ? "U" + (P.line || n) : n + "+");
    return '<div class="trkr"><span class="trkc">' + face + '</span><div class="trkm"><div class="trkl"><b>' + esc(lab) + "</b>" + name +
      ' <i>\u00b7 ' + esc(stat ? stat[2] : String(P.what || "").toUpperCase()) + '</i></div><div class="trkbar trkbar--one"><i style="width:' + pct +
      "%;background:" + (st === "won" ? "var(--green)" : st === "lost" ? "#e2564d" : "#fff") + '"></i></div></div><span class="trkn' + bx + '">' +
      (Math.round(have * 10) / 10) + "</span></div>";
  }
  function trkChip(r, kick) {
    if (!r || r.state === "pre") return '<span class="trkst trkst--pre">PRE</span>';
    if (r.state === "post") return '<span class="trkst trkst--fin">FINAL</span>';
    var q = r.period > 4 ? "OT" : "Q" + r.period;
    var said = /half/i.test(r.detail) ? "HALF" : q + " " + (r.clock || "");
    return '<span class="trkst">LIVE ' + esc(said) + "</span>";
  }
  function trkFace(src, alt) {
    return '<img src="' + src + '" alt="" loading="lazy"' + (alt ? ' data-next="' + alt + '"' : "") +
      ' onerror="if(this.dataset.next){this.src=this.dataset.next;this.dataset.next=\'\';}else{this.style.visibility=\'hidden\';}">';
  }
  function espnHead(id) { return "https://a.espncdn.com/i/headshots/nfl/players/full/" + id + ".png"; }
  /* one slip, drawn as its games */
  /* a fight's moneyline the board holds without DraftKings' id: the bout is
     the one another leg of the same DK event already found, or the one bout
     whose two men are the two DK names on the event ("Raul Rosas Jr. vs
     Raoni Barcelos", suffixes and accents out); the side is whichever of
     those two the pick names, and a pick that fits both takes neither */
  function trkFightOf(lg, byEv) {
    /* a moneyline tracked from the board carries its bout: when DraftKings
       moves the price and its id with it, the bout and the name still say
       which man it is (Oct 3, 2026: Silva drew as "PM" with no tracking) */
    if (lg.g && /\u2016\s*ML\b/.test(String(lg.label || lg.pick || ""))) {
      var fr0 = (typeof FIGHTS === "object" ? FIGHTS : []).filter(function (x) { return String(x[1]) === String(lg.g); })[0];
      if (fr0) {
        var who0 = String(lg.label || lg.pick).split("\u2016")[0].trim().toLowerCase();
        var la = String(fr0[3]).toLowerCase().split(" ").pop(), lb = String(fr0[5]).toLowerCase().split(" ").pop();
        var s0 = who0.indexOf(la) >= 0 && who0.indexOf(lb) < 0 ? 0 : who0.indexOf(lb) >= 0 && who0.indexOf(la) < 0 ? 1 : -1;
        if (s0 >= 0) return { g: String(fr0[1]), k: "fml", s: s0, fight: 1 };
      }
    }
    if (!/moneyline|fight winner|to win|bout odds/i.test(String(lg.market || "") + " " + String(lg.label || ""))) return null;
    var fold = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").replace(/\s+/g, " ").trim().toLowerCase(); };
    var last = function (x) { return fold(x).split(" ").pop(); };
    var f = null, all = typeof FIGHTS === "object" ? FIGHTS : [];
    if (lg.ev && byEv[lg.ev]) f = trkFightRow(byEv[lg.ev]).g;
    else {
      var two = String(lg.evn || "").split(/\s+vs\.?\s+/i);
      if (two.length !== 2) return null;
      var a = fold(two[0]), b = fold(two[1]);
      var near = all.filter(function (g) { return Math.abs(Date.parse(g[2]) - Date.now()) < 5 * 86400000; });
      var hit = near.filter(function (g) { var l = fold(g[3]), r = fold(g[5]); return (l === a && r === b) || (l === b && r === a); });
      if (!hit.length) hit = near.filter(function (g) { var l = last(g[3]), r = last(g[5]); return (l === last(a) && r === last(b)) || (l === last(b) && r === last(a)); });
      if (hit.length !== 1) return null;
      f = hit[0];
    }
    var p = fold(lg.pick), s = p === fold(f[3]) ? 0 : p === fold(f[5]) ? 1 : -1;
    if (s < 0) { var l0 = last(p) === last(f[3]), l1 = last(p) === last(f[5]); s = l0 && !l1 ? 0 : l1 && !l0 ? 1 : -1; }
    return s < 0 ? null : { g: String(f[1]), k: "fml", s: s, fight: 1 };
  }
  function slipTrack(bet) {
    var map = legMap(), games = {}, order = [], loose = [], byEv = {};
    (bet.legs || []).forEach(function (lg) { var v = map[lg.sel]; if (v && v.fight && lg.ev) byEv[lg.ev] = v.g; });
    (bet.legs || []).forEach(function (lg) {
      var v = map[lg.sel] || (lg.lgx && lg.g ? { g: String(lg.g), k: "ml", s: lg.side } : null) || trkFightOf(lg, byEv);
      if (!v) { var pg = trkGameOf(lg); if (pg) v = { g: pg, k: /half ?time ?\/ ?full ?time/i.test(String(lg.market || "") + " " + String(lg.label || "")) ? "htft" : "prop" }; }
      var row = v && (v.fight ? trkFightRow(v.g) : trkRow(v.g));
      if (!v || !row) { loose.push(lg); return; }
      if (!games[v.g]) { games[v.g] = { row: row, legs: [] }; order.push(v.g); }
      games[v.g].legs.push({ lg: lg, v: v });
    });
    if (!order.length) return "";
    order.sort(function (a, b) { return Date.parse(games[a].row.g[2]) - Date.parse(games[b].row.g[2]); });
    var html = order.map(function (gid) {
      if (games[gid].row.fight) return fightBlock(gid, games[gid]);
      var G = games[gid], g = G.row.g, lg = G.row.lg, r = TRKD[gid] || null;
      var away = g[3], home = g[4], kick = new Date(g[2]);
      var day = kick.toLocaleDateString("en-US", { weekday: "short", month: "numeric", day: "numeric", timeZone: "America/New_York" }).replace(",", "");
      var tm = kick.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
      var out = '<div class="trkg"><div class="trkh">' + esc(day) + " · " + esc(tm) + " · " + esc(away) + " @ " + esc(home) + " " + trkChip(r) + "</div>";
      var pic = function (who) { var h = gamePic(gid, who); return h ? h.src : ""; };
      var legSt = function (x) {
        var st = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
        return st === "won" ? "won" : st === "lost" ? "lost" : "";
      };
      /* the moneyline: both clubs, the score, each side's chance to win */
      G.legs.filter(function (x) { return x.v.k === "ml"; }).forEach(function (x) {
        var s = x.v.s, ph;
        if (r && r.wp != null) ph = r.wp;
        else {
          var pa = trkImplied(lg === "nfl" ? g[9] : g[10]), pb = trkImplied(lg === "nfl" ? g[11] : g[12]);
          ph = pa != null && pb != null ? pb / (pa + pb) : 0.5;
        }
        var wa = Math.round((1 - ph) * 100), wh = 100 - wa;
        var sa = r ? (r.sc.away || 0) : 0, sh = r ? (r.sc.home || 0) : 0;
        /* over, the score settles it: behind at FINAL, the slip is dead */
        var mst = legSt(x) || (r && r.state === "post" && +sa !== +sh ? ((s === 0 ? +sa > +sh : +sh > +sa) ? "won" : "lost") : "");
        if (mst === "lost") TRKLOST[x.lg.sel] = 1;
        TRKST[x.lg.sel] = mst;
        out += '<div class="trkr trkr--two' + (mst ? " trkr--" + mst : "") + '">' +
          '<span class="trkc trkc--logo' + (s === 0 ? " trkc--mine" : "") + '">' + trkFace(pic(away)) + "</span>" +
          '<div class="trkm"><div class="trkt"><small>(' + wa + "%)</small><b>" + esc(sa) + "</b><em>–</em><b>" + esc(sh) + "</b><small>(" + wh + "%)</small></div>" +
          '<div class="trkbar"><i style="width:' + wa + "%;background:" + trkHue(away) + '"></i><i style="flex:1;background:' + trkHue(home) + '"></i></div></div>' +
          '<span class="trkc trkc--logo' + (s === 1 ? " trkc--mine" : "") + '">' + trkFace(pic(home)) + "</span></div>";
      });
      /* the head to head: his man on the left, both counts and the gap. Two
         passers' yards, and any two men's (vsLeg), in the one row */
      var vsRow = function (x, me, him, ym, yh, hst, what) {
        var gap = ym - yh, share = ym + yh ? Math.round(ym / (ym + yh) * 100) : 50;
        if (hst === "lost") TRKLOST[x.lg.sel] = 1;
        TRKST[x.lg.sel] = hst;
        return '<div class="trkr trkr--two' + (hst ? " trkr--" + hst : "") + '">' +
          '<span class="trkc trkc--mine">' + me[1] + "</span>" +
          '<div class="trkm"><div class="trkt trkt--h2h"><span>' + esc(famName(me[0])) + "</span><b>" + ym + "</b>" +
          '<em class="' + (gap < 0 ? "dn" : "up") + '">' + (gap >= 0 ? "+" : "−") + Math.abs(gap) + "</em>" +
          '<b class="dim">' + yh + '</b><span class="dim">' + esc(famName(him[0])) + "</span></div>" +
          '<div class="trkbar"><i style="width:' + share + "%;background:" + trkHue(me[2]) + '"></i><i style="flex:1;background:' + trkHue(him[2]) + '"></i></div>' + (what ? '<div class="trkq">' + esc(what) + "</div>" : "") + "</div>" +
          '<span class="trkc">' + him[1] + "</span></div>";
      };
      G.legs.filter(function (x) { return x.v.k === "h2h"; }).forEach(function (x) {
        var s = x.v.s, me = s === 0 ? [g[5], g[6], away] : [g[7], g[8], home], him = s === 0 ? [g[7], g[8], home] : [g[5], g[6], away];
        var ym = r && r.qb[String(me[1])] ? r.qb[String(me[1])].yd : 0, yh = r && r.qb[String(him[1])] ? r.qb[String(him[1])].yd : 0;
        ym = +ym || 0; yh = +yh || 0;
        out += vsRow(x, [me[0], trkFace(pic(me[0])), me[2]], [him[0], trkFace(pic(him[0])), him[2]], ym, yh,
          legSt(x) || (r && r.state === "post" && ym !== yh ? (ym > yh ? "won" : "lost") : ""));
      });
      G.legs.filter(function (x) { return x.v.k === "prop" && vsLeg(x.lg, r); }).forEach(function (x) {
        var V = vsLeg(x.lg, r), fc = function (m) { return m.id ? trkFace("face/" + lg + "/" + m.id + ".png", "https://a.espncdn.com/i/headshots/" + lg + "/players/full/" + m.id + ".png") : ""; };
        /* the clubs by the men's own sides: his is the home man when the book names him first */
        var hm = String(x.lg.market || "").indexOf(V.a.name) === 0;
        out += vsRow(x, [V.a.name, fc(V.a), hm ? home : away], [V.b.name, fc(V.b), hm ? away : home], V.a.v || 0, V.b.v || 0, legSt(x) || V.st, V.what);
      });
      /* half time / full time (Jose, Oct 8, 2026): the game line with his club
         ringed, then a box for the half and one for the full -- each green the
         moment his club is ahead at that point, red when it is not. DraftKings
         settles the full at the end of regulation, so overtime does not count */
      G.legs.filter(function (x) { return x.v.k === "htft"; }).forEach(function (x) {
        var two = String(x.lg.pick || x.lg.label || "").split(" \u00b7 ")[0].split("/");
        var sideOf = function (t) { t = String(t || "").trim().toUpperCase(); return t.indexOf(away + " ") === 0 || t === away ? 0 : t.indexOf(home + " ") === 0 || t === home ? 1 : /^TIE|^DRAW/.test(t) ? 2 : -1; };
        var hs = sideOf(two[0]), fs = sideOf(two[1]);
        var sum = function (k, n) { return ((r && r.ls && r.ls[k]) || []).slice(0, n).reduce(function (a, b) { return a + b; }, 0); };
        var who = function (n) { var a = sum("away", n), h = sum("home", n); return a > h ? 0 : h > a ? 1 : 2; };
        var halfOver = r && (r.state === "post" || (r.period || 0) > 2 || /half/i.test(r.detail || ""));
        var fullOver = r && (r.state === "post" || (r.period || 0) > 4);
        var hst = halfOver ? (who(2) === hs ? "won" : "lost") : "";
        var fst = fullOver ? (who(4) === fs ? "won" : "lost") : "";
        var st = legSt(x) || (hst === "lost" || fst === "lost" ? "lost" : hst === "won" && fst === "won" ? "won" : "");
        if (st === "lost") TRKLOST[x.lg.sel] = 1;
        TRKST[x.lg.sel] = st;
        var ph;
        if (r && r.wp != null) ph = r.wp;
        else { var pa = trkImplied(lg === "nfl" ? g[9] : g[10]), pb = trkImplied(lg === "nfl" ? g[11] : g[12]); ph = pa != null && pb != null ? pb / (pa + pb) : 0.5; }
        var wa = Math.round((1 - ph) * 100), wh = 100 - wa, sa = r ? (r.sc.away || 0) : 0, sh = r ? (r.sc.home || 0) : 0;
        var ab = function (k) { return k === 0 ? away : k === 1 ? home : "TIE"; };
        var ck = function (lab, s2) { return '<span class="htck' + (s2 ? " htck--" + s2 : "") + '">' + lab + (s2 === "won" ? " \u2713" : s2 === "lost" ? " \u2717" : "") + "</span>"; };
        if (!G.legs.some(function (y) { return y.v.k === "ml"; })) out += '<div class="trkr trkr--two">' +
          '<span class="trkc trkc--logo' + (fs === 0 ? " trkc--mine" : "") + '">' + trkFace(pic(away)) + "</span>" +
          '<div class="trkm"><div class="trkt"><small>(' + wa + "%)</small><b>" + esc(sa) + "</b><em>–</em><b>" + esc(sh) + "</b><small>(" + wh + "%)</small></div>" +
          '<div class="trkbar"><i style="width:' + wa + "%;background:" + trkHue(away) + '"></i><i style="flex:1;background:' + trkHue(home) + '"></i></div></div>' +
          '<span class="trkc trkc--logo' + (fs === 1 ? " trkc--mine" : "") + '">' + trkFace(pic(home)) + "</span></div>";
        out += '<div class="htft"><span class="htl">HT/FT <b>' + esc(ab(hs)) + " / " + esc(ab(fs)) + "</b></span>" + ck("HALF", hst) + ck("FULL", fst) + "</div>";
      });
      /* the touchdown legs, by passer: both kinds on one man sit as a pair of
         short rows; one alone is the full row */
      [0, 1].forEach(function (s) {
        var mine = G.legs.filter(function (x) { return (x.v.k === "ptd" || x.v.k === "atd") && x.v.s === s; });
        if (!mine.length) return;
        var qb = s === 0 ? [g[5], g[6]] : [g[7], g[8]], q = (r && r.qb[String(qb[1])]) || { ptd: 0, rtd: 0 };
        var pair = mine.some(function (x) { return x.v.k === "ptd"; }) && mine.some(function (x) { return x.v.k === "atd"; });
        mine.sort(function (a, b) { return a.v.k < b.v.k ? 1 : -1; }).forEach(function (x) {
          var n = x.v.n || 1, have = x.v.k === "ptd" ? q.ptd : q.rtd;
          /* a final game settles every count: short of its rung it lost (the
             box went gold at FINAL -- Moore's 0 PTD, Sep 29, 2026) */
          var st = legSt(x) || (have >= n ? "won" : (r && r.state === "post") ? "lost" : "");
          if (st === "lost") TRKLOST[x.lg.sel] = 1;
          var box = st === "won" ? " trkn--won" : st === "lost" ? " trkn--lost" : (!r || r.state === "pre") ? " trkn--pre" : "";
          var mk = x.v.k === "ptd" ? '<svg class="trkmk" viewBox="0 0 20 21"><use href="#fb"/></svg>' : '<svg class="trkmk" viewBox="0 0 52 47"><use href="#rush"/></svg>';
          var what = x.v.k === "ptd" ? "PTD" : "RTD", pct = Math.min(100, Math.round(have / n * 100));
          TRKST[x.lg.sel] = st; TRKPC[x.lg.sel] = st === "won" ? 100 : pct;
          var bar = '<div class="trkbar trkbar--one"><i style="width:' + pct + "%;background:" + (st === "won" ? "var(--green)" : st === "lost" ? "#e2564d" : "#fff") + '"></i></div>';
          out += pair
            ? '<div class="trkr trkr--pair"><span class="trkc trkc--sm">' + trkFace(pic(qb[0])) + '</span><div class="trkl"><b>' + n + "+</b>" + what + mk + "</div>" + bar + '<span class="trkn' + box + '">' + have + "</span></div>"
            : '<div class="trkr"><span class="trkc">' + trkFace(pic(qb[0])) + '</span><div class="trkm"><div class="trkl"><b>' + n + "+</b>" + esc(famName(qb[0])) + ' <i>· ' + what + "</i>" + mk + "</div>" + bar + '</div><span class="trkn' + box + '">' + have + "</span></div>";
        });
      });
      G.legs.filter(function (x) { return x.v.k === "prop" && !vsLeg(x.lg, r); }).forEach(function (x) { out += propRow(x, r); });
      return out + "</div>";
    }).join("");
    /* a leg off no game the board carries keeps its plain line */
    if (loose.length) html += '<div class="trkg">' + loose.map(function (lg) {
      /* a fight the board doesn't carry: his face, the market, the matchup
         and the time, as a fight row reads -- never the bare words */
      if (lg.img || lg.evn) {
        var who0 = String(lg.label || "").split(" \u2016 "), when0 = String(lg.pick || "").split(" \u00b7 ")[1] || "";
        var opp0 = String(lg.evn || "").split(" vs ").filter(function (x) { return x.split(" ").pop().toUpperCase() !== who0[0]; })[0] || "";
        return '<div class="trkr trkloose--fight">' + (lg.img ? '<span class="trkc">' + trkFace(lg.img) + "</span>" : "") +
          '<div class="trkm"><div class="trkl"><b>' + esc(who0[1] || "") + "</b>" + esc(who0[0] || "") + "</div>" +
          '<div class="trkvs">' + (opp0 ? "vs " + esc(opp0.split(" ").pop().toUpperCase()) : "") + (when0 ? " \u00b7 " + esc(when0) : "") + "</div></div>" +
          '<span class="trkodds">' + esc(shortOdds(lg.odds || "")) + "</span></div>";
      }
      return '<div class="trkloose">' + esc(lg.label || lg.pick || "") + '<b>' + esc(shortOdds(lg.odds || "")) + "</b></div>";
    }).join("") + "</div>";
    return html;
  }
  /* the games on the slips that are open, read from ESPN once they are under
     way -- the same feed the live cards use, held five seconds -- and the
     open slips drawn again as each answer lands */
  function trkPull(only) {
    var map = legMap(), want = {};
    /* every slip on the wallet, open or not: a slip settles in the
       background, not only once its legs are looked at (Oct 3, 2026) */
    document.querySelectorAll("#cashlegs .slipcard[data-bet], #cashlegs .sl2col[data-bet]").forEach(function (c) {
      var bet = (DKB && DKB.bets || []).filter(function (b) { return String(b.id) === c.dataset.bet; })[0];
      (bet && bet.legs || []).forEach(function (lg) { var v = map[lg.sel]; var g0 = v ? v.g : trkGameOf(lg); if (g0) want[g0] = 1; });
    });
    /* and the open slips while the tracker's sheet is up */
    if (BTKON) btkOpenBets().concat(btkShownBets().filter(betCashed)).forEach(function (bet) {
      (bet.legs || []).forEach(function (lg) { var v = map[lg.sel]; var g0 = v ? v.g : trkGameOf(lg); if (g0) want[g0] = 1; });
    });
    Object.keys(want).forEach(function (gid) {
      if (only && only.indexOf(gid) < 0) return;
      var fr = trkFightRow(gid);
      if (fr) { if (Date.parse(fr.g[2]) <= Date.now() + 20 * 60000) fightPull(fr.g); return; }
      var row = trkRow(gid);
      /* a game not yet near kickoff is read once, for ESPN's pregame
         projection, and again at twenty minutes out */
      if (!row || (Date.parse(row.g[2]) > Date.now() + 20 * 60000 && TRKD[gid])) return;
      /* over, and read whole already (fullRead) */
      if ((TRKD[gid] || {}).full) return;
      gameFeed(gid, row.lg).then(function (d) {
        /* DraftKings' live score over ESPN's copy, as the cards do: while its
           reader is on a game ESPN is not asked again, and the slip sat on the
           pregame copy -- PRE, 0-0, 68% with the Broncos up 3-0 (Jose, Oct 25,
           2026: "why are these different") */
        TRKD[gid] = trkRead(typeof dkPatch === "function" ? dkPatch(gid, d) : d);
        /* when it was read: a live chance off an old read is not drawn */
        TRKD[gid].at = Date.now();
        if (TRKD[gid].state === "post" && window._btkFull) window._btkFull(gid);
        if (typeof bankDraw === "function") bankDraw(); else trkPaint();
      }).catch(function () {});
    });
  }
  function trkPaint() {
    document.querySelectorAll("#cashlegs .slipcard[data-bet] .sltrk").forEach(function (el) {
      var id = el.closest(".slipcard").dataset.bet;
      var bet = (DKB && DKB.bets || []).filter(function (b) { return String(b.id) === id; })[0];
      if (bet) el.innerHTML = slipTrack(bet);
    });
  }
  window.slipOpen = function (btn) {
    var c = btn.closest(".slipcard"), on = c.classList.toggle("slipcard--open");
    if (c.dataset.bet) { if (on) OPENSLIP[c.dataset.bet] = 1; else delete OPENSLIP[c.dataset.bet]; }
    if (on) trkPull();
    if (c.classList.contains("sl2col") && typeof bankDraw === "function") bankDraw();
  };
  var walletBeat = function (only) {
    var sh = document.getElementById("cashsheet");
    if (sh && !sh.hidden && document.visibilityState === "visible") trkPull(Array.isArray(only) ? only : null);
  };
  /* the live line's games, read again for the wallet as each one moves:
     while the line is up the games' beat never runs, so the slip kept the
     read from when it was opened and Goff 2+ read 69% with 2:44 left
     (Dec 6, 2026) */
  window.walletBeat = walletBeat;
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") walletBeat(); });
  /* and every thirty seconds while the wallet is open, for a game the line
     does not carry (a held copy costs nothing; ESPN is asked at most once
     in five seconds a game) */
  setInterval(function () { walletBeat(); }, 30000);
  (window.GAMEBEAT = window.GAMEBEAT || []).push(walletBeat);
  (window.FIGHTBEAT = window.FIGHTBEAT || []).push(walletBeat);
  /* ---- the slip, tracked: fights (Jose, Sep 29, 2026) ----
     Every fight leg is one row -- picture, name over the market, the
     market's own marks, the price -- and the legs that ask about a window of
     the fight carry a bar for just that window. The spec is in the notes as
     wallet-slip-tracker. */
  /* a fight the board doesn't carry rides on its own leg, in the board's
     bout shape (dk_share.py: "frow"), and is drawn exactly as a UFC bout is
     -- Wardley v Dubois on his slip, with no card on the Combat tab (Jose,
     Oct 17, 2026: "boxing is the same thing as MMA") */
  function legFights() {
    var out = {};
    ((DKB && DKB.sent) || []).forEach(function (bet) {
      (bet.legs || []).forEach(function (lg) {
        /* a fight leg with no fight on it still draws as a fight: built from
           the leg -- the matchup, his face, his price, the time (Jose, Oct 17,
           2026: "it should look just like MMA ... live or not") */
        if (!lg.frow && / \u2016 /.test(String(lg.label || "")) && / vs /.test(String(lg.evn || "")) && !lg.g) {
          var two = String(lg.evn).split(" vs "), me = String(lg.label).split(" \u2016 ")[0].toUpperCase();
          var mine = two[0].split(" ").pop().toUpperCase() === me ? 0 : 1, other = two[1 - mine];
          var sl = function (n) { return String(n || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); };
          var row = ["leg-" + lg.sel, "leg-" + lg.sel, lg.start || "", "", "", "", "", "", "", "", "", "", "", ""];
          row[3 + 2 * mine] = two[mine]; row[4 + 2 * mine] = "box:" + sl(two[mine]);
          row[5 - 2 * mine] = other; row[6 - 2 * mine] = "box:" + sl(other);
          row[8 + 2 * mine] = String(lg.odds || "").replace("\u2212", "-"); row[9 + 2 * mine] = lg.sel;
          lg.frow = row;
        }
        if (!lg.frow || !lg.frow[1]) return;
        out[String(lg.frow[1])] = lg.frow;
        if (typeof FPROPS === "object" && !FPROPS[lg.frow[1]]) FPROPS[lg.frow[1]] = { rounds: /^Boxing/.test(lg.frow[7] || "") ? 12 : 3 };
      });
    });
    return out;
  }
  function trkFightRow(bid) {
    var hit = null;
    (typeof FIGHTS === "object" ? FIGHTS : []).some(function (f) { if (String(f[1]) === String(bid)) { hit = { g: f, fight: 1 }; return true; } return false; });
    if (!hit) { var lf = legFights()[String(bid)]; if (lf) hit = { g: lf, fight: 1 }; }
    return hit;
  }
  /* each market: its words, its marks, and the stretch of the fight it asks
     about, in seconds ([from, to]; "last" is the final round and the cards) */
  function fightMarket(key, R) {
    var m, rs = function (n) { return [(n - 1) * 300, n * 300]; };
    var T = {
      ko: ["KO", ["mko"]], sub: ["SUB", ["msub"]], dec: ["DEC", ["mdec"]], ud: ["UD", ["mud"]], sdmd: ["SD/MD", ["msd"]],
      kosub: ["FINISH", ["mko", "msub"]], finish: ["FINISH", ["mko", "msub"]], kodec: ["KO OR DEC", ["mko", "mdec"]],
      subdec: ["SUB OR DEC", ["msub", "mdec"]], cards: ["CARDS", ["mdec"]], koonly: ["KO ONLY", ["mko"]], subonly: ["SUB ONLY", ["msub"]],
      deconly: ["DEC ONLY", ["mdec"]], finishonly: ["FINISH ONLY", ["mko", "msub"]], rd1only: ["R1 ONLY", ["r1"], rs(1)],
      anyko: ["ANY KO", ["mko"]], anysub: ["ANY SUB", ["msub"]], anydec: ["ANY DEC", ["mdec"]], anyud: ["ANY UD", ["mud"]],
      anysdmd: ["ANY SD/MD", ["msd"]], dist: ["GTD", ["gtd"], "all"], nodist: ["ITD", ["itd"], "all"],
      first60: ["FIRST 60 SEC", ["s60"], [0, 60]], last10: ["LAST 10 RD", ["s10"], "last10"],
      rd12: ["RD 1-2", ["mko", "msub", "r1", "r2"], [0, 600]], rdlastdec: ["R" + R + " OR DEC", ["r" + R, "mdec"], "last"]
    };
    if (T[key]) return T[key];
    if ((m = /^rd(\d)$/.exec(key))) return ["RD " + m[1], ["r" + m[1]], rs(+m[1])];
    if ((m = /^kord(\d)$/.exec(key))) return ["KO R" + m[1], ["mko", "r" + m[1]], rs(+m[1])];
    if ((m = /^subrd(\d)$/.exec(key))) return ["SUB R" + m[1], ["msub", "r" + m[1]], rs(+m[1])];
    if ((m = /^anykord(\d)$/.exec(key))) return ["ANY KO R" + m[1], ["mko", "r" + m[1]], rs(+m[1])];
    if ((m = /^anysubrd(\d)$/.exec(key))) return ["ANY SUB R" + m[1], ["msub", "r" + m[1]], rs(+m[1])];
    return [key.toUpperCase(), []];
  }
  /* the night's scoreboard, one read per night every five seconds at most */
  var FNIGHT = {};
  function fightPull(f) {
    var k = new Date(Date.parse(f[2])).toLocaleDateString("en-CA", { timeZone: "America/New_York" }).replace(/-/g, "");
    var box = FNIGHT[k];
    if (box && Date.now() - box.at < 5000) return;
    FNIGHT[k] = { at: Date.now() };
    if (/^Boxing/.test(f[7] || "") && !/^zb-/.test(String(f[0]))) boxFinal(f);
    /* the night's file first: it carries theScore's method (Knockout, Split
       Decision), where the scoreboard only ever says "Unofficial Winner" */
    var saved = fetch("final/mma-" + f[0] + ".json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; });
    var live = fetch(espnUrl(MMA + "?dates=" + k)).then(function (r) { return r.json(); }).catch(function () { return {}; });
    Promise.all([live, saved]).then(function (two) {
      var d = { events: [].concat(two[0].events || [], two[1].events || []) };
      (d.events || []).forEach(function (e) {
        (e.competitions || []).forEach(function (c) {
          var st = c.status || {}, ty = st.type || {}, per = st.period || 0, clk = String(st.displayClock || "0:00").split(":");
          var secs = (+clk[0] || 0) * 60 + (+clk[1] || 0), out = { state: ty.state || "pre", period: per, clock: st.displayClock };
          /* live, the clock is what is left of the round; over, it is when it ended */
          out.gone = ty.state === "in" ? (per - 1) * 300 + (300 - secs) : ty.state === "post" ? (per - 1) * 300 + (st.clock || secs) : 0;
          var said = "";
          (c.details || []).forEach(function (dd) { var t = (dd.type || {}).text || ""; if (t.indexOf("Unofficial Winner") === 0) said = t.slice(17); });
          out.result = String((c.how && c.how.type) || (st.result || {}).name || said).toLowerCase();
          var was = TRKD["f" + c.id];
          if (was && was.state === "post" && ty.state !== "post") return;
          if (was && was.result && !out.result && ty.state === "post") out.result = was.result;
          out.cards = (c.how && c.how.scorecard) || (was && was.cards) || "";
          out.winner = null;
          (c.competitors || []).forEach(function (m) { if (m.winner) out.winner = String(m.id); });
          TRKD["f" + c.id] = out;
          /* over with no method in either: UFC Stats' own word, off the
             rewind anim_rebuild.py cut from it */
          if (ty.state === "post" && !out.result && !out.asked) {
            out.asked = 1;
            fetch(animPath(c.id)).then(function (r) { return r.ok ? r.json() : {}; }).then(function (a) {
              if (a && a.how) { out.result = String(a.how).toLowerCase(); if (typeof bankDraw === "function") bankDraw(); }
            }).catch(function () {});
          }
        });
      });
      if (typeof bankDraw === "function") bankDraw();
    }).catch(function () {});
  }
  /* a boxing bout off a DraftKings slip carries DraftKings' number, not the
     board's: its result is the board's own card that night, the same day and
     both surnames (Jose, Oct 31, 2026: Alvarez sat open on the slip an hour
     after the board had Canelo by decision) */
  function boxFinal(f) {
    var day = function (t) { return new Date(Date.parse(t)).toLocaleDateString("en-CA", { timeZone: "America/New_York" }); };
    var sn = function (n) { return famName(n).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); };
    var two = [sn(f[3]), sn(f[5])].sort().join("|");
    var b = (typeof BOXFIGHTS === "object" ? BOXFIGHTS : []).filter(function (x) {
      return day(x[2]) === day(f[2]) && [sn(x[3]), sn(x[5])].sort().join("|") === two;
    });
    if (b.length !== 1) return;
    b = b[0];
    fetch("final/mma-" + b[0] + ".json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (d) {
      (d.events || []).forEach(function (e) {
        (e.competitions || []).forEach(function (c) {
          var ty = (c.status || {}).type || {};
          if (String(c.id) !== String(b[1]) || ty.state !== "post") return;
          var w = (c.competitors || []).filter(function (m) { return m.winner; })[0];
          var wn = w ? sn((w.athlete || {}).displayName) : "";
          var said = "";
          (c.details || []).forEach(function (dd) { var t = (dd.type || {}).text || ""; if (t.indexOf("Unofficial Winner") === 0) said = t.slice(17); });
          var per = (c.status || {}).period || 0;
          TRKD["f" + f[1]] = { state: "post", period: per, clock: "", gone: per * 180,
            result: String(said || (c.how && c.how.type) || "").toLowerCase(),
            winner: !wn ? null : wn === sn(f[3]) ? String(f[4] || "@0") : wn === sn(f[5]) ? String(f[6] || "@1") : null, cards: "" };
        });
      });
      if (typeof bankDraw === "function") bankDraw();
    }).catch(function () {});
  }
  /* did it land: the winner, the way, the round and the second */
  function fightSettle(key, s, f, r, R) {
    if (!r || r.state !== "post") return "";
    /* a side with no picture id still has a side */
    var side = s === 0 ? String(f[4] || "@0") : s === 1 ? String(f[6] || "@1") : null;
    var mine = side === null ? !!r.winner : r.winner === side;
    var how = /sub/.test(r.result) ? "sub" : /dec/.test(r.result) ? "dec" : /ko|knock/.test(r.result) ? "ko" : "";
    var dec = how === "dec", fin = how === "ko" || how === "sub", rd = r.period;
    var ud = /unan/.test(r.result), sm = /split|major/.test(r.result), m;
    var ok = {
      ko: mine && how === "ko", sub: mine && how === "sub", dec: mine && dec, ud: mine && ud, sdmd: mine && sm,
      kosub: mine && fin, finish: mine && fin, kodec: mine && (how === "ko" || dec), subdec: mine && (how === "sub" || dec),
      cards: mine && dec, koonly: mine && how === "ko", subonly: mine && how === "sub", deconly: mine && dec, finishonly: mine && fin,
      rd1only: mine && fin && rd === 1, anyko: how === "ko", anysub: how === "sub", anydec: dec, anyud: ud, anysdmd: sm,
      dist: dec, nodist: fin, first60: fin && r.gone <= 60, last10: fin && (r.gone % 300 >= 290 || r.gone % 300 === 0),
      rd12: mine && fin && rd <= 2, rdlastdec: mine && (dec || (fin && rd === R))
    }[key];
    if (ok === undefined) {
      if ((m = /^rd(\d)$/.exec(key))) ok = mine && fin && rd === +m[1];
      else if ((m = /^kord(\d)$/.exec(key))) ok = mine && how === "ko" && rd === +m[1];
      else if ((m = /^subrd(\d)$/.exec(key))) ok = mine && how === "sub" && rd === +m[1];
      else if ((m = /^anykord(\d)$/.exec(key))) ok = how === "ko" && rd === +m[1];
      else if ((m = /^anysubrd(\d)$/.exec(key))) ok = how === "sub" && rd === +m[1];
    }
    return ok === undefined ? "" : ok ? "won" : "lost";
  }
  /* a window the fight has run past with nothing to show: the leg is lost
     now, not at the final bell (Jose, Sep 29, 2026: "as soon as that 60
     seconds hits ... it should just be removed") */
  function fightPast(win, r, R) {
    if (!r || r.state !== "in" || !win || win === "all") return false;
    if (win === "last") return false;
    if (win === "last10") return false;
    return r.gone >= win[1];
  }
  var TRKLOST = {};
  /* each leg's state and how far along it is, as the tracker last saw it:
     the faces fill by it and the badge counts by it (Jose, Oct 3, 2026) */
  var TRKST = window.TRKST = {}, TRKPC = window.TRKPC = {};
  function fightBlock(bid, G) {
    var f = G.row.g, r = TRKD["f" + bid] || null, R = parseInt(((typeof FPROPS === "object" && FPROPS[bid]) || {}).rounds, 10) || 3;
    var L = f[3], Rn = f[5], kick = new Date(f[2]);
    var day = kick.toLocaleDateString("en-US", { weekday: "short", month: "numeric", day: "numeric", timeZone: "America/New_York" }).replace(",", "");
    var tm = kick.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
    var chip = !r || r.state === "pre" ? '<span class="trkst trkst--pre">PRE</span>' : r.state === "post" ? '<span class="trkst trkst--fin">FINAL</span>'
      /* ESPN puts the next bout "in" at period 0 while the fighters walk
         out ("Pre-fight"): it read LIVE R0 - (Jose, Nov 14, 2026) */
      : !r.period ? '<span class="trkst">UP NEXT</span>'
      : '<span class="trkst">LIVE R' + r.period + " " + esc(r.clock || "") + "</span>";
    var out = '<div class="trkg"><div class="trkh">' + esc(day) + " · " + esc(tm) + " · " + esc(f[7] || "") + " " + chip + "</div>";
    /* a boxer the board has no card for: his picture off BoxRec, kept in
       faces/box (Wardley, Oct 17, 2026) */
    var pic = function (who) {
      var h = gamePic(bid, who); if (h) return h.src;
      var id = String(who === L ? f[4] : who === Rn ? f[6] : "");
      /* a bet saved before his picture was kept carries no id: his name finds
         it (Jose, Oct 31, 2026: Canelo's side stayed blank on the slip) */
      if (!id && who && /^Boxing/.test(f[7] || "")) id = "box:" + String(who).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      return /^box:/.test(id) ? "faces/box/" + id.slice(4) + ".jpg" : "";
    };
    var sur = function (n) { return esc(lastName(n) || n); };
    var faceL = trkFace(pic(L)), faceR = trkFace(pic(Rn));
    G.legs.forEach(function (x) {
      var st0 = (BANK.legs[x.lg.sel] || {}).st || String(x.lg.status || "").toLowerCase();
      st0 = st0 === "won" ? "won" : st0 === "lost" ? "lost" : "";
      if (x.v.k === "fml") {
        var imp = function (p) { return trkImplied(p); }, pa = imp(f[8]), pb = imp(f[10]);
        var wa = pa != null && pb != null ? Math.round(pa / (pa + pb) * 100) : 50;
        var won = st0 || (r && r.state === "post" && r.winner ? (r.winner === String(x.v.s === 0 ? f[4] || "@0" : f[6] || "@1") ? "won" : "lost") : "");
        TRKST[x.lg.sel] = won || "";
        if (won === "lost") TRKLOST[x.lg.sel] = 1;
        out += '<div class="trkr trkr--two' + (won ? " trkr--" + won : "") + '"><span class="trkc' + (x.v.s === 0 ? " trkc--mine" : "") + '">' + faceL +
          '</span><div class="trkm"><div class="trkt trkt--fml"><small>(' + wa + "%)</small><b>" + esc(String(f[8] || "").replace("-", "−")) +
          '</b><em>–</em><b class="dim">' + esc(String(f[10] || "").replace("-", "−")) + "</b><small>(" + (100 - wa) + "%)</small></div>" +
          '<div class="trkbar"><i style="width:' + wa + '%;background:#d12a2a"></i><i style="flex:1;background:#2a6bd1"></i></div></div>' +
          '<span class="trkc' + (x.v.s === 1 ? " trkc--mine" : "") + '">' + faceR + "</span></div>";
        return;
      }
      var M = fightMarket(x.v.key, R), win = M[2], any = x.v.s === -1;
      var st = st0 || fightSettle(x.v.key, x.v.s, f, r, R);
      if (!st && fightPast(win, r, R)) st = "lost";
      if (st === "lost") TRKLOST[x.lg.sel] = 1;
      /* every kind of leg tells the faces how it stands, fights and props too */
      TRKST[x.lg.sel] = st || "";
      var img = any ? '<span class="trkc trkc--duo">' + faceL + faceR + "</span>" : '<span class="trkc">' + (x.v.s === 0 ? faceL : faceR) + "</span>";
      var name = any ? sur(L) + " / " + sur(Rn) : sur(x.v.s === 0 ? L : Rn);
      var n = M[1].length, grid = n <= 1 ? "ic1" : n === 2 ? "ic2" : "ic4";
      var icons = M[1].map(function (k0) { return '<span class="mic"><svg><use href="#' + k0 + '"/></svg></span>'; }).join("");
      var box = st === "won" ? " trkn--won" : st === "lost" ? " trkn--lost" : " trkn--pre";
      var bar = "";
      if (win) {
        var from = 0, to = R * 300, lab = "", ticks = [], goneNow = r ? r.gone : 0, zone = null;
        if (Array.isArray(win)) { from = win[0]; to = win[1]; }
        else if (win === "last") { from = (R - 1) * 300; to = R * 300; }
        else if (win === "last10") { var cur = r && r.period ? r.period : 1; from = (cur - 1) * 300; to = cur * 300; zone = 290; }
        var len = to - from;
        for (var t = from + 300; t < to; t += 300) ticks.push((t - from) / len * 100);
        var inWin = Math.max(0, Math.min(len, goneNow - from));
        var rdEnd = Math.ceil(to / 300), left = to - goneNow;
        var mmss = function (sec) { sec = Math.max(0, Math.round(sec)); return Math.floor(sec / 60) + ":" + ("0" + sec % 60).slice(-2); };
        if (win === "last10") lab = "R" + rdEnd + " · last 10 in " + mmss(to - 10 - goneNow);
        else if (goneNow < from) lab = (to === 60 ? "60 SEC" : "R" + rdEnd + (win === "last" ? " + cards" : "")) + " · starts in " + mmss(from - goneNow);
        else lab = (to === 60 ? "60 SEC" : "R" + rdEnd + (win === "last" ? " + cards" : "")) + " · " + mmss(left);
        if (st === "won") lab = lab.split(" · ")[0];
        bar = '<div class="tlr"><div class="tlb"><i style="width:' + (st === "won" ? 100 : inWin / len * 100).toFixed(1) + "%" +
          (st === "won" ? ";background:var(--green)" : "") + '"></i>' +
          ticks.map(function (p) { return '<s style="left:' + p.toFixed(2) + '%"></s>'; }).join("") +
          (zone ? '<b style="left:' + (zone / 300 * 100).toFixed(2) + '%"></b>' : "") + '</div><span class="tle">' + esc(lab) + "</span></div>";
      }
      /* gone the distance: the judges' three cards under the row */
      if (r && r.state === "post" && r.cards && /dec|ud|sdmd|cards|dist/.test(x.v.key) && x.v.key !== "nodist")
        bar = '<div class="tlr"><span class="tle">' + esc(String(r.cards).split(/,\s*/).join(" · ")) + "</span></div>";
      out += '<div class="mw"><div class="trkr mr"><span class="mwimg">' + img + '</span><div class="mt"><span>' + name + "</span><b>" + esc(M[0]) +
        '</b></div><div class="kob"><div class="icg ' + grid + '">' + icons + '</div><span class="trkn' + box + '">' +
        esc(shortOdds(x.lg.odds || "")) + "</span></div></div>" + bar + "</div>";
    });
    return out + "</div>";
  }
  /* the Eastern day a slip was placed on, as 2026-12-16; no argument is today */
  var BETDAY = "";
  /* a date's day never changes, so it is worked out once: the formatter is
     slow, and every ticket asked it on every draw */
  var BETKF = null, BETKS = {};
  function betKey(iso) {
    var d = iso ? new Date(iso) : new Date(), k = iso ? "i" + iso : "m" + Math.floor(d / 60000);
    if (isNaN(d)) return "";
    if (BETKS[k]) return BETKS[k];
    BETKF = BETKF || new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" });
    return BETKS[k] = BETKF.format(d);
  }
  var CASHDAY = 0;
  function cashDay(b) {
    CASHDAY = +b.dataset.d;
    [].forEach.call(b.parentNode.children, function (x) { x.classList.toggle("on", x === b); });
    var pill = document.getElementById("cashpill");
    if (pill) pill.textContent = ["Yesterday", "Today", "Tomorrow"][CASHDAY + 1];
    bankDraw();
  }
  /* the day is one button on the right of the balance: each tap goes
     today, tomorrow, yesterday and round again (Jose, Oct 3, 2026) */
  /* a boosted bet's price is the one it pays at: the profit boost on top */
  function boostedOdds(bet) {
    var o = String(bet.odds || "").replace("-", "\u2212"), m = /(\d+)%/.exec(bet.boost || "");
    var n = parseInt(o.replace("\u2212", "-"), 10);
    if (!m || !bet.boosted || isNaN(n) || !n) return o;
    /* what it pays says the price exactly; DraftKings rounds its own legs */
    if (bet.wager && bet.topay) { var r = bet.topay / bet.wager; if (r > 1) return r >= 2 ? "+" + Math.round((r - 1) * 100) : "\u2212" + Math.round(100 / (r - 1)); }
    var d = n > 0 ? 1 + n / 100 : 1 + 100 / -n, up = 1 + (d - 1) * (1 + m[1] / 100);
    return up >= 2 ? "+" + Math.round((up - 1) * 100) : "\u2212" + Math.round(100 / (up - 1));
  }
  function cashNext() {
    var d = CASHDAY === 0 ? 1 : CASHDAY === 1 ? -1 : 0;
    var b = document.querySelector('#cashdays button[data-d="' + d + '"]');
    if (b) cashDay(b);
  }
  window.cashNext = cashNext;
  /* -1, 0 or 1: yesterday or before, today, tomorrow or after, by the first
     kickoff or first bell among the slip's legs that the board can place */
  /* a same-game parlay inside a slip is one unit: its legs sit together at
     its kickoff, the moneyline first and then the men -- the Vikings split
     the Bills' SGP on the Caesars 11-leg (Jose, Dec 6, 2026). A tie goes to
     the game, so two legs off one game stay together with no marker too */
  function legGrp(lg, bet, g) {
    g = String(g || lg.g || "");
    return g ? "g:" + g : lg.sgp ? "s:" + (bet && bet.id || "") + ":" + lg.sgp : "";
  }
  function legIsMl(lg) {
    return /^0ML/.test(String(lg.sel || lg.id || "")) || / ML$/.test(String(lg.label || "")) || / \u2016 ML$/.test(String(lg.label || "")) ? 0 : 1;
  }
  function slipDay(bet, kickOf) {
    var map = legMap(), k = 9e15;
    (bet.legs || []).forEach(function (lg) {
      var t = kickOf(lg.sel), v = map[lg.sel] || trkFightOf(lg, {});
      if (t >= 9e15 && v) { var row = v.fight ? trkFightRow(v.g) : trkRow(v.g); if (row) t = Date.parse(row.g[2]); }
      if (t >= 9e15) { var pg = trkGameOf(lg), row2 = pg && trkRow(pg); if (row2) t = Date.parse(row2.g[2]); }
      if (t < k) k = t;
    });
    if (k >= 9e15) return 0;
    var day = function (ms) { return Date.parse(new Date(ms).toLocaleDateString("en-CA", { timeZone: "America/New_York" }) + "T00:00Z"); };
    var d = Math.round((day(k) - day(Date.now())) / 86400000);
    /* yesterday is yesterday: every older slip had been landing under it, so
       Saturday's parlay read as Yesterday on a Tuesday (Jose, Oct 6, 2026:
       "why is this listed as yesterday?") */
    return d < -1 ? -9 : d < 0 ? -1 : d > 0 ? 1 : 0;
  }
  /* ---- the alerts: service worker, the bell, the settings, the landing ---- */
  var ALERTKINDS = [["td", "Touchdowns and your next rung"], ["score", "Scores in your games"], ["turnover", "Turnovers"], ["redzone", "Red zone"], ["wp", "Win chance swings"],
                    ["final", "Finals"], ["leghit", "Each leg that hits"], ["step", "Threes as they drop"], ["shot", "Shots they miss"], ["sub", "Checks in and out"], ["tip", "Tip-off"], ["qtr", "End of a quarter"], ["half", "Halftime"], ["slip", "One leg left and you won"], ["pregame", "Before kickoff"],
                    ["change", "Changes after you bet"]];
  var SWREG = null;
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").then(function (r) { SWREG = r; alertBell(); }).catch(function () {});
    navigator.serviceWorker.addEventListener("message", function (e) { if (e.data && e.data.go) landOn(e.data.go); });
  }
  function b64key(s) {
    var raw = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  function alertBell() {
    var bell = document.getElementById("cashbell");
    if (!bell || !SWREG || !SWREG.pushManager) return;
    SWREG.pushManager.getSubscription().then(function (sub) {
      bell.classList.toggle("on", !!sub && typeof Notification !== "undefined" && Notification.permission === "granted");
    }).catch(function () {});
  }
  function alertPanel() {
    var box = document.getElementById("alertset");
    if (!box) return;
    if (!box.hidden) { box.hidden = true; return; }
    box.hidden = false;
    var standalone = window.navigator.standalone || (window.matchMedia && matchMedia("(display-mode: standalone)").matches);
    if (!SWREG || !SWREG.pushManager || typeof Notification === "undefined") {
      box.innerHTML = "<h4>Alerts</h4><div class='asay'>" + (standalone ? "This phone can't take alerts." :
        "Add Dpad to your home screen first (Share, then Add to Home Screen), and open it from there.") + "</div>";
      return;
    }
    box.innerHTML = "<h4>Alerts</h4><div class='asay'>Reading…</div>";
    fetch("push", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (st) {
      var draw = function (on) {
        box.innerHTML = "<h4>Alerts</h4>" + (on ? ALERTKINDS.map(function (k) {
          return '<label>' + esc(k[1]) + '<input type="checkbox" data-k="' + k[0] + '"' + (st.prefs && st.prefs[k[0]] === false ? "" : " checked") + '></label>';
        }).join("") + '<button type="button" class="atest">Send a test</button>' :
          "<div class='asay'>Get alerts on your slips with the app closed: touchdowns, red zone, finals, one leg left.</div>" +
          '<button type="button" class="atest" data-on="1">Turn on alerts</button>');
        box.querySelectorAll("input[data-k]").forEach(function (inp) {
          inp.addEventListener("change", function () {
            var p = {}; p[inp.dataset.k] = inp.checked;
            fetch("push", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ prefs: p }) });
          });
        });
        var b = box.querySelector(".atest");
        if (b) b.addEventListener("click", function () {
          if (b.dataset.on) {
            /* asked from his tap: the phone only allows it from one */
            Notification.requestPermission().then(function (perm) {
              if (perm !== "granted") { box.querySelector(".asay").textContent = "Alerts are off in the phone's settings for Dpad."; return; }
              return SWREG.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64key(st.key) }).then(function (sub) {
                return fetch("push", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ sub: sub.toJSON() }) });
              }).then(function () { alertBell(); draw(true); });
            }).catch(function () { box.querySelector(".asay").textContent = "Couldn't turn alerts on."; });
          } else {
            b.textContent = "Sent";
            fetch("push", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ test: true }) });
          }
        });
      };
      SWREG.pushManager.getSubscription().then(function (sub) { draw(!!sub && Notification.permission === "granted"); });
    }).catch(function () { box.innerHTML = "<h4>Alerts</h4><div class='asay'>Couldn't reach the alerts.</div>"; });
  }
  (function () {
    var bell = document.getElementById("cashbell");
    if (bell) bell.addEventListener("click", function (e) { e.stopPropagation(); alertPanel(); });
  })();
  /* a tapped alert lands on what it was about: the slip, open, in the
     wallet, or the game's card (Jose, Sep 29, 2026) */
  /* it lands the moment what it is about is drawn -- the slip when the
     wallet draws, the card when the board adds it -- rather than a second
     and a half on and then every 300 ms (Oct 12, 2026). Six seconds, as
     before, and then it gives up. */
  var LAND = null, LANDING = false;
  function landSlip() {
    if (!LAND || LANDING) return;
    if (Date.now() > LAND.until) { LAND = null; return; }
    LANDING = true;
    try {
      var sel = '#cashlegs .slipcard[data-bet="' + LAND.id + '"]';
      var card = document.querySelector(sel);
      if (!card && typeof cashDay === "function") {
        [-1, 0, 1].some(function (d) { var b = document.querySelector('#cashdays [data-d="' + d + '"]'); if (b) cashDay(b); return !!document.querySelector(sel); });
        card = document.querySelector(sel);
      }
      if (card) { LAND = null; var v = card.querySelector(".slview"); if (v && !card.classList.contains("slipcard--open")) slipOpen(v); card.scrollIntoView({ block: "start" }); }
    } finally { LANDING = false; }
  }
  function landOn(url) {
    var h = String(url || "").split("#")[1] || "", m;
    if ((m = /^slip=(.+)$/.exec(h))) {
      /* a ticket's alert opens MY BETS at that ticket. It still opened the
         old wallet, off the board since Dec (Dec 27, 2026: "That bet slip is
         dead we changed it") */
      var tkt = decodeURIComponent(m[1]), until = Date.now() + 12000, all = 0;
      (function seat() {
        var dlg = document.querySelector("dialog.btksheet"), btn = document.getElementById("trkbtn");
        if (btn && !(dlg && dlg.open)) btn.click();
        else if (!all && dlg && window._btkTab && Date.now() > until - 10500) { all = 1; if (![].some.call(dlg.querySelectorAll("[data-fold]"), function (x) { return x.dataset.fold === tkt; })) window._btkTab("all"); }
        var fold = [].filter.call(document.querySelectorAll("dialog.btksheet[open] .btkcard [data-fold]"), function (x) { return x.dataset.fold === tkt; })[0];
        if (fold) {
          if (fold.getAttribute("aria-expanded") === "false") fold.click();
          fold.closest(".btkcard").scrollIntoView({ block: "start" });
          return;
        }
        if (Date.now() < until) setTimeout(seat, 250);
      })();
    } else if ((m = /^(game|bout)=(.+)$/.exec(h))) {
      var attr = m[1] === "bout" ? "data-bout" : "data-espn", id2 = m[2];
      var find2 = function () {
        var c = document.querySelector('.gcard[' + attr + '="' + id2 + '"]');
        if (c) c.scrollIntoView({ block: "center", behavior: "smooth" });
        return !!c;
      };
      if (find2()) return;
      var mo = new MutationObserver(function () { if (find2()) mo.disconnect(); });
      mo.observe(document.body, { childList: true, subtree: true });
      setTimeout(function () { mo.disconnect(); }, 6000);
    }
  }
  if (/^#(slip|game|bout)=/.test(location.hash)) { landOn(location.href); history.replaceState(null, "", location.pathname); }

  /* ---- the slip in columns (Jose, Nov 14, 2026) ----
     Every open slip is a column, side by side. The top says how many legs
     and carries the arrow; the arrow opens the legs; the odds, the amount and
     the payout sit at the foot. Each leg is its picture behind, its price top
     left, its start (or a gold dot while live) top right, and its name with
     who it plays in a strip under the picture. Live legs lead, then the rest
     by start, and finished ones drop to the foot in green or red. A leg on
     two open slips sits on the same row of both, and as one block across
     them when the two are side by side. The old card is tagged
     betslip-backup-2026-11-14. */
  function sl2Html(BUILT, cm) {
    if (!BUILT.length) return "";
    /* whole dollars, no cents (Jose, Nov 14, 2026) */
    var cm0 = function (v) { return CASHHIDE ? "\u2022\u2022\u2022\u2022" : "$" + Math.round(v).toLocaleString("en-US"); };
    var isOpen = BUILT.map(function (x) { return !!OPENSLIP[x.bet.id]; });
    var stOf = function (b) {
      if (b.st === "won" || b.st === "lost") return b.st;
      var f = TRKD["f" + b.g], g = TRKD[b.g];
      if ((f && f.state === "in" && f.period) || (g && g.state === "in")) return "live";
      return "";
    };
    BUILT.forEach(function (x) { x.ls.forEach(function (b) { b.s2 = stOf(b); }); });
    var done = function (b) { return b.s2 === "won" || b.s2 === "lost"; };
    /* a finished leg leaves its same-game group and sinks with the other
       finished ones: Milton and Allen sat WON in the middle of the slip next
       to their live moneylines (Jose, Dec 6, 2026: "the won joints move to
       the bottom") */
    BUILT.forEach(function (x) { x.ls.forEach(function (b) { b.eg = done(b) ? "d:" + b.id : b.grp; }); });
    var CNT = {};
    BUILT.forEach(function (x, ci) { if (isOpen[ci]) x.ls.forEach(function (b) { CNT[b.id] = (CNT[b.id] || 0) + 1; }); });
    /* among the finished, the shared ones lead so they line up with no gaps */
    var rank = function (b) { return (b.s2 === "live" ? 0 : done(b) ? 2e13 + (CNT[b.id] > 1 ? 0 : 5e12) : 1e13) + (b.k < 9e15 ? b.k / 1000 : 9e12); };
    var first = {};
    BUILT.forEach(function (x, ci) { if (isOpen[ci]) x.ls.forEach(function (b) { if (!first[b.id]) first[b.id] = b; }); });
    var UR = {};
    BUILT.forEach(function (x, ci) { if (isOpen[ci]) x.ls.forEach(function (b) { UR[b.eg] = Math.min(UR[b.eg] == null ? Infinity : UR[b.eg], rank(b)); }); });
    var keys = Object.keys(first).sort(function (a, b) {
      var A = first[a], B = first[b];
      return UR[A.eg] - UR[B.eg] || (A.eg < B.eg ? -1 : A.eg > B.eg ? 1 : 0) || (A.ml || 0) - (B.ml || 0) || rank(A) - rank(B);
    });
    var cols = BUILT.map(function () { return []; }), used = BUILT.map(function () { return {}; });
    var legIn = function (ci, id) { return BUILT[ci].ls.filter(function (b) { return b.id === id; })[0]; };
    /* side by side, each row is one game: a new game starts on a fresh row
       in every open column, and a column with nothing on that game is
       hatched -- Goff sat level with the Bears (Jose, Dec 6, 2026: "Why is
       Goff on the same level as another player?") */
    var lastGrp = null;
    keys.forEach(function (id) {
      var cs = [];
      BUILT.forEach(function (x, ci) { if (isOpen[ci] && !used[ci][id] && legIn(ci, id)) cs.push(ci); });
      if (!cs.length) return;
      var gNow = first[id].eg;
      if (lastGrp !== null && gNow !== lastGrp) {
        var top = Math.max.apply(null, cols.map(function (c, ci) { return isOpen[ci] ? c.length : 0; }));
        cols.forEach(function (c, ci) { if (isOpen[ci]) while (c.length < top) c.push(null); });
      }
      lastGrp = gNow;
      /* finished legs line up too: Jaguars with Jaguars, Chiefs with Chiefs
         (Jose, Nov 15, 2026: "simple logic") */
      if (cs.length > 1) {
        var row = Math.max.apply(null, cs.map(function (ci) { return cols[ci].length; }));
        cs.forEach(function (ci) {
          /* a blank holds the row: a later leg pulled up to fill it put NDSU
             at 11:00 above Utah at 10:30 (Jose, Nov 14, 2026: "why isn't it
             in order in time") */
          while (cols[ci].length < row) cols[ci].push(null);
        });
      }
      cs.forEach(function (ci) { cols[ci].push(legIn(ci, id)); used[ci][id] = 1; });
    });
    /* a leg on neighbouring open slips at the same row is drawn once, across */
    var span = cols.map(function (c) { return c.map(function () { return 1; }); });
    var rows = Math.max.apply(null, cols.map(function (c) { return c.length; }).concat([0]));
    for (var r = 0; r < rows; r++) {
      for (var ci = 0; ci < cols.length; ci++) {
        var b0 = cols[ci][r];
        if (!b0 || !span[ci][r]) continue;
        var n = 1;
        while (ci + n < cols.length && isOpen[ci + n] && cols[ci + n][r] && cols[ci + n][r].id === b0.id) { span[ci + n][r] = 0; n++; }
        span[ci][r] = n;
      }
    }
    var tm = function (k) { return k < 9e15 ? new Date(k).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" }) : ""; };
    var picOf = function (b) {
      var h = slipAvatars([b]), m = /<img[^>]*>/.exec(h);
      if (!m) return { h: "", f: false };
      var f = /slpic--face|headshots|\/face\/|faces\//.test(m[0]);
      return { h: m[0].replace(/class="[^"]*"/, 'class="sl2img"').replace("<img ", '<img class="sl2img" ').replace(/(class="sl2img" )+class="sl2img"/, 'class="sl2img"'), f: f };
    };
    var legHtml = function (b, n) {
      if (b === undefined) return "";
      if (b === null) return '<div class="sl2leg sl2gap"></div>';
      if (n === 0) return '<div class="sl2leg sl2ph"></div>';
      var p = picOf(b), nm = b.nm || slipNames([b]);
      return '<div class="sl2leg' + (b.s2 ? " sl2--" + b.s2 : "") + (p.f ? " sl2face" : "") + (n > 1 ? " sl2span" : "") + '"' +
        (n > 1 ? ' style="width:calc(' + n + '00% + ' + (n - 1) * 6 + 'px)"' : "") + '>' +
        '<div class="sl2pic">' + p.h + '</div>' +
        '<b class="sl2o">' + esc(shortOdds(b.o || "")) + '</b>' +
        (b.s2 === "live" ? '<i class="sl2dot"></i>' : '<span class="sl2t">' + (b.s2 === "won" ? "WON" : b.s2 === "lost" ? "LOST" : esc(tm(b.k))) + '</span>') +
        '<div class="sl2txt"><b>' + esc(nm) + '</b>' + (b.opp ? '<span>' + esc(b.opp) + '</span>' : "") + '</div>' +
        (b.wp != null && b.s2 !== "won" && b.s2 !== "lost" ? '<span class="sl2wp">' + Math.round(b.wp * 100) + '%</span>' : "") + '</div>';
    };
    var arrow = '<button type="button" class="slview" aria-label="Show picks" onclick="slipOpen(this)">' +
      '<svg viewBox="0 0 24 24" aria-hidden="true"><polygon points="5,9 12,16 19,9" fill="currentColor"/></svg></button>';
    return '<div class="sl2" style="--n:' + BUILT.length + '">' + BUILT.map(function (x, ci) {
      var bet = x.bet, op = isOpen[ci];
      var st = x.ls.some(function (b) { return b.st === "lost"; }) ? "lost" : "";
      return '<div class="slipcard sl2col' + (op ? " slipcard--open" : "") + (st ? " slipcard--" + st : "") + '" data-bet="' + esc(String(bet.id || "")) + '">' +
        /* the price on top, then amount, the arrow, payout on one line; no
           legs count (Jose, Nov 14, 2026) */
        /* one line -- amount, odds, payout -- and the line itself opens the
           legs; no arrow (Jose, Nov 14, 2026) */
        '<div class="sl2head" onclick="if(!window._sl2held)slipOpen(this)"><div class="sl2kv"><span>Amount<b>' + (bet.wager ? cm0(bet.wager) : "\u2014") + '</b></span>' +
        '<b class="sl2price">' + esc(shortOdds(boostedOdds(bet))) + '</b>' +
        '<span>Payout<b class="cashpay">' + cm0(bet.topay || 0) + '</b></span></div></div>' +
        (op ? cols[ci].map(function (b, r) { return legHtml(b, span[ci][r]); }).join("") : "") +
        '</div>';
    }).join("") + '</div>';
  }
  var TRKSWEEP = 0;
  function iconCount() {
      /* the icon's badge while the app is open: slips still being played (the clock sets it while the app is closed) */
      try {
        var liveN = (DKB.bets || []).filter(function (b0) { return (!b0.status || b0.status === "open") && !(b0.legs || []).some(function (lg) { return String(lg.status || "").toLowerCase() === "lost" || (BANK.legs[lg.sel] || {}).st === "lost" || TRKLOST[lg.sel]; }); })
          .reduce(function (t, b0) { return t + ((b0.legs || []).some(function (lg) { var st = String(lg.status || "").toLowerCase(); return st !== "won" && st !== "lost" && TRKST[lg.sel] !== "won"; }) ? 1 : 0); }, 0);   /* one a slip, not one a leg (Jose, Oct 12, 2026) */
        if (navigator.setAppBadge) { if (liveN) navigator.setAppBadge(liveN); else navigator.clearAppBadge(); }
      } catch (e) {}
  }
  function bankDraw() {
    var box = document.getElementById("cashlegs"), amt = document.getElementById("cashamt");
    if (!box || !amt || !BANKMET) return;
    var moved = false;
    /* read once when the page opens; after that only on a double tap of the
       bag (Jose, Sep 26, 2026: "every min?") */
    if (!DKB_T) dkPull();
    /* what the page shows of each gold leg is kept, so a leg on another tab
       or a finished card is still drawn */
    document.querySelectorAll("button.price.placed[data-oid]").forEach(function (b) {
      var card = cardOf(b), id = b.dataset.oid;
      /* a moneyline settles on the final score: nothing else on a football
         card marks it, so a club that won stayed gold (Jose, Sep 25, 2026:
         Army won 21-17 and its leg never went green) */
      if (card && /^0ML/.test(id) && !b.classList.contains("won") && !b.classList.contains("lost") &&
          typeof isOver === "function" && isOver(card) && card.dataset.ls !== undefined) {
        var gid = card.dataset.espn, row = null;
        [[SCHED, 9], [CFB, 10]].forEach(function (pair) {
          (pair[0] || []).forEach(function (r) { if (String(r[1]) === String(gid)) row = [r, pair[1]]; });
        });
        if (row) {
          var ls = parseInt(card.dataset.ls, 10), rs = parseInt(card.dataset.rs, 10);
          var left = row[0][row[1] + 1] === id, right = row[0][row[1] + 3] === id;
          if ((left || right) && !isNaN(ls) && !isNaN(rs) && ls !== rs) {
            var won0 = left ? ls > rs : rs > ls;
            b.classList.add(won0 ? "won" : "lost");
          }
        }
      }
      var st = b.classList.contains("won") ? "won" : b.classList.contains("lost") ? "lost" : "live";
      var was = BANK.legs[id] || {};
      /* the leg keeps the price it was placed at and the slip's own label:
         read off a live card the label took the clock for its market, and
         the tiles wore "20:26" where ML belongs */
      var pick = saved[id] && saved[id].l ? saved[id] : null;
      var lab = was.l && !/ \u00b7 (\d+:\d\d|FINAL|LIVE)/.test(was.l) ? was.l
              : pick ? pick.l : labelFor(b).replace(/ \u00b7 .*$/, "") + " \u00b7 " +
                (card && card.dataset.kick ? new Date(card.dataset.kick).toLocaleTimeString("en-US",
                  {timeZone: "America/New_York", hour: "numeric", minute: "2-digit"}) : "");
      var now = {o: was.o || (pick && pick.o) || priceOf(b), l: lab,
                 g: card ? (card.dataset.espn || card.dataset.bout || card.dataset.nba || "") : (was.g || ""), st: st,
                 k: (card && card.dataset.kick) || was.k || ""};
      if (JSON.stringify(now) !== JSON.stringify(was)) { BANK.legs[id] = now; moved = true; }
    });
    Object.keys(BANK.legs).forEach(function (id) { if (!placed[id]) { delete BANK.legs[id]; moved = true; } });
    if (dkApply()) moved = true;
    dkGold();
    if (window._btkSync) window._btkSync();
    if (window.oneLeftSoon) window.oneLeftSoon();
    /* today's games only, by each game's own start on the Eastern clock:
       yesterday's gold is still on the board until the day's marks clear,
       and it is not part of today's run (Jose, Sep 25, 2026) */
    var today = dayKeyOf(new Date().toISOString());
    var legsOn = function (d) {
      return Object.keys(placed).filter(function (id) {
        var v = BANK.legs[id];
        return v && v.k && dayKeyOf(v.k) === d;
      });
    };
    /* the day's run is today's; a night game still going past midnight keeps
       its own day until it settles */
    var dayk = today;
    if (!legsOn(today).length) {
      Object.keys(placed).forEach(function (id) {
        var v = BANK.legs[id], d = v && v.k ? dayKeyOf(v.k) : "";
        if (d && d !== today && !BANK.paid[d] && Date.now() - Date.parse(v.k) < 20 * 3600000) dayk = d;
      });
    }
    var legs = legsOn(dayk).sort()
      .map(function (id) { var v = BANK.legs[id]; return {id: id, o: v.o, l: v.l, g: v.g, st: v.st, k: v.k ? Date.parse(v.k) : 9e15}; });
    (function () {
      var UK = {};
      legs.forEach(function (x) { var u = x.g ? "g:" + x.g : "i:" + x.id; x.u = u; UK[u] = Math.min(UK[u] == null ? 9e15 : UK[u], x.k || 9e15); });
      legs.sort(function (a, b) { return UK[a.u] - UK[b.u] || (a.u < b.u ? -1 : a.u > b.u ? 1 : 0) || legIsMl(a) - legIsMl(b) || (a.id < b.id ? -1 : 1); });
    })();
    var state = "";
    /* the unit comes off the balance the moment the day has gold on it, the
       way DraftKings takes it when the slip is placed, and goes back if every
       leg is taken off before anything settles (Jose, Sep 25, 2026) */
    BANK.out = BANK.out || {};
    /* never handed back on its own: a page drawn before its cards sees no
       gold at all, and read that as the legs taken off (Sep 25, 2026) */
    /* once the book has ever been read, the book keeps the balance: the page
       never takes a unit or pays one out itself again */
    if (legs.length && !BANK.out[dayk] && !(DKB && DKB.at) && !BANK.dkAt) {
      BANK.bal = Math.round((BANK.bal - UNIT) * 100) / 100; BANK.out[dayk] = 1; moved = true;
    }
    if (legs.length) {
      var lost = legs.some(function (b) { return b.st === "lost"; });
      var won = legs.every(function (b) { return b.st === "won"; });
      state = lost ? "lost" : won ? "won" : "";
      /* once a day: the whole payout on a cash, nothing on a miss */
      if (state && !BANK.paid[dayk] && !(DKB && DKB.at) && !BANK.dkAt) {
        var dec = 1;
        legs.forEach(function (b) { dec *= toDec(b.o) || 1; });
        BANK.bal = Math.round((BANK.bal + (won ? UNIT * dec : 0)) * 100) / 100;
        BANK.paid[dayk] = state;
        moved = true;
      }
    }
    /* held down, the balance hides every dollar figure in the panel, and
       held again shows them; this device remembers (Jose, Sep 26, 2026) */
    var cm = function (v) { return CASHHIDE ? "\u2022\u2022\u2022\u2022\u2022\u2022" : money(v); };
    amt.textContent = cm(BANK.bal);
    /* the book's open slips, each as its own card; none, and the balance
       stands alone (Jose, Sep 26, 2026) */
    /* the wallet is put away, off the board since December: nothing of it is
       drawn while it is hidden. It still took a third of the phone's time on
       every live reading (Dec 27, 2026). What the rest of the page needs from
       it is kept: each open leg settled by the tracker, and the icon's count */
    if (DKB && DKB.at && (document.getElementById("cashsheet") || {}).hidden) {
      if (Date.now() - TRKSWEEP > 20000) {
        TRKSWEEP = Date.now();
        (DKB.bets || []).forEach(function (bet) { if (bet.status === "open") try { slipTrack(bet); } catch (e) {} });
      }
      iconCount();
    } else if (DKB && DKB.at) {
      /* each leg's kickoff, off its card on the board: the legs in a slip run
         in the order they are played, and the slips by their first game --
         Texas at noon before Georgia at 3:30 (Jose, Sep 26, 2026) */
      var kickOf = function (sel) {
        var v = BANK.legs[sel];
        if (v && v.k) return Date.parse(v.k);
        var b0 = document.querySelector('button.price[data-oid="' + (window.CSS && CSS.escape ? CSS.escape(sel) : sel) + '"]');
        var c0 = b0 && b0.closest(".gcard");
        return c0 && c0.dataset.kick ? Date.parse(c0.dataset.kick) : 9e15;
      };
      /* a leg on more than one slip leads every slip it is on, in the same
         order on each, and the rest follow by kickoff: Texas first on both
         tickets it is on (Jose, Sep 26, 2026) */
      var onSlips = {};
      (DKB.bets || []).forEach(function (bet) {
        var once = {};
        (bet.legs || []).forEach(function (lg) { if (!once[lg.sel]) { once[lg.sel] = 1; onSlips[lg.sel] = (onSlips[lg.sel] || 0) + 1; } });
      });
      var open = (DKB.bets || []).map(function (bet) {
        var legs0 = (bet.legs || []).map(function (lg, i) { return { lg: lg, k: kickOf(lg.sel), n: onSlips[lg.sel] || 1, i: i, u: legGrp(lg, bet) || "i:" + i, m: legIsMl(lg) }; });
        /* each same-game unit leads or follows as one, at its own kickoff */
        var U0 = {};
        legs0.forEach(function (x) { var u = U0[x.u] || (U0[x.u] = { k: 9e15, s: 1 }); u.k = Math.min(u.k, x.k); if (x.n > 1) u.s = 0; });
        legs0.sort(function (a, b) {
          var ua = U0[a.u], ub = U0[b.u];
          return ua.s - ub.s || ua.k - ub.k || (a.u < b.u ? -1 : a.u > b.u ? 1 : 0) ||
            a.m - b.m || a.k - b.k || a.i - b.i;      /* a tie keeps the book's order */
        });
        return { bet: bet, legs: legs0.map(function (x) { return x.lg; }), k: legs0.length ? legs0[0].k : 9e15 };
      }).sort(function (a, b) { return a.k - b.k; })
        .map(function (x) { return Object.assign({}, x.bet, { legs: x.legs }); })
        /* a slip with a leg the board has seen lose is over: it leaves the bag
           on its own, without waiting on the next read of the book (Jose,
           Sep 26, 2026: "it should drop automatically") */
        .filter(function (bet) {
          /* MY BETS goes by the day a slip was placed: an earlier day shows
             every slip placed on it, won and lost too; today shows the open
             ones as before and everything placed today (Jose, Dec 16, 2026) */
          var pk = betKey(bet.placed), tk = betKey();
          if (BETDAY && BETDAY !== tk) return pk === BETDAY;
          if (pk === tk) return true;
          /* the result the clock writes onto the leg counts too: two fight
             slips sat in the bag red after Asher lost, because only the
             tracker's own word was read (Jose, Oct 13, 2026) */
          /* a slip that has won is done with too: kept in the record and in
             the balance, gone from the wallet (Jose, Oct 17, 2026: "once it's
             won ... we don't need it there anymore") */
          var legs0 = bet.legs || [];
          if (betCashed(bet)) return false;
          if (String(bet.status || "").toLowerCase() === "won" || (legs0.length && legs0.every(function (lg) {
            return String(lg.status || "").toLowerCase() === "won" || (BANK.legs[lg.sel] || {}).st === "won" || TRKST[lg.sel] === "won"; }))) return false;
          return String(bet.status || "").toLowerCase() !== "lost" && !(bet.legs || []).some(function (lg) {
            return String(lg.status || "").toLowerCase() === "lost" || (BANK.legs[lg.sel] || {}).st === "lost" || TRKLOST[lg.sel] || TRKST[lg.sel] === "lost"; });
        })
        /* the day picked under the balance: a slip is on the day its first
           game starts, Eastern; anything after tomorrow waits under Tomorrow */
        /* every open slip, whatever day it plays: the Today / Tomorrow button
           is gone (Jose, Oct 17, 2026) -- won and lost ones have left already */
        .sort(function (a, b) { return slipDay(a, kickOf) - slipDay(b, kickOf); });
      var LMAP = legMap();
      if (window._betDayDraw) window._betDayDraw();
      if (!open.length) putHTML(box, '<div class="cashnone">' + (BETDAY && BETDAY !== betKey() ? "No slips placed" : "No open slips") + '</div>');
      else { var BUILT = open.map(function (bet) {
        var ls = (bet.legs || []).map(function (lg) {
          /* a moneyline leg finds its game by the game id it carries when the
             board's row has lost the id -- the live line blanks it mid-game,
             and Texas and Utah lost their logos and names (Jose, Nov 14, 2026) */
          var LM = LMAP[lg.sel];
          if (!LM && lg.g && /^0ML/.test(lg.sel || "")) {
            var rr = trkRow(lg.g), ab = String(lg.label || "").split(" ")[0].toUpperCase();
            if (rr && (ab === rr.g[3] || ab === rr.g[4])) LM = { g: String(rr.g[1]), k: "ml", s: ab === rr.g[3] ? 0 : 1, lg: rr.lg };
          }
          if (!LM && lg.lgx && lg.g) LM = { g: String(lg.g), k: "ml", s: lg.side, lg: lg.lgx };
          var v = BANK.legs[lg.sel] || {};
          /* a result the clock wrote onto the slip settles the leg on every
             device at once (Oct 3, 2026) */
          var ls0 = String(lg.status || "").toLowerCase();
          if (v.st !== "won" && v.st !== "lost" && (ls0 === "won" || ls0 === "lost")) v = Object.assign({}, v, { st: ls0 });
          /* the leg's own game, off its card: the picture is settled by the
             game, not the first word of a name ("Kansas" for Kansas State --
             Jose, Sep 26, 2026) */
          var b2 = document.querySelector('button.price[data-oid="' + (window.CSS && CSS.escape ? CSS.escape(lg.sel) : lg.sel) + '"]');
          var c2 = b2 && b2.closest(".gcard");
          var gid = v.g || (c2 ? (c2.dataset.espn || c2.dataset.bout || "") : "") || (LM || {}).g || "";
          var lab = v.l || ((lg.label || lg.pick || "") + " \u00b7 ");
          var pic0 = "", fw = "", fmk = "", fimg = "";
          if (!LM) {
            var pg0 = trkGameOf(lg);
            if (pg0) {
              gid = gid || pg0;
              var MG0 = marginLeg(lg) || fbHalves(lg) || (gameLeg(lg) || {}).ab && gameLeg(lg), mr0 = MG0 && trkRow(pg0);
              if (MG0) { lab = lg.label + " \u00b7 "; if (mr0 && MG0.s >= 0) fw = mr0.g[3 + MG0.s]; }
              else if (gameLeg(lg)) lab = lg.label + " \u00b7 "; else {
              var P0 = propParse(lg), m0 = propMan(TRKD[pg0], P0.who, lg.pid);
              if (m0 && m0.id) pic0 = m0.id; else if (lg.pid) pic0 = String(lg.pid);
              if (/half ?time ?\/ ?full ?time/i.test(String(lg.market || ""))) {
                var hr0 = trkRow(pg0), hp0 = String(lg.pick || "").split("/").map(function (t) { return t.trim().split(" ")[0]; });
                lab = hp0.join("/") + " HT/FT \u00b7 ";
                if (hr0) { fw = hp0[1] === hr0.g[3] ? hr0.g[3] : hr0.g[4]; gid = String(hr0.g[1]); fmk = markFor("ML"); }
              } else if (lg.pid && legParts(String(lg.label || "") + " \u00b7 ") && !/ ATD$/.test(lg.label)) lab = lg.label + " \u00b7 ";
              else lab = (famName(P0.who || "") + " " + (P0.yes !== undefined ? (P0.yes ? "YES" : "NO") : P0.over === false ? "U" + (P0.line || "") : (P0.n || "") + "+")).trim() + " \u00b7 "; }
            }
            /* a leg that names its man keeps his face, found game or not */
            if (!pic0 && lg.pid) pic0 = String(lg.pid);
          }
          /* a fight leg wears its fighter, or both men for a leg on the fight,
             off the bout it was placed on, and the market's own mark */
          var fv = (LM && LM.fight) ? LM : trkFightOf(lg, {});
          var fr0 = fv && trkFightRow(fv.g), bv = LM, br0 = bv && !bv.fight && trkRow(bv.g);
          if (br0) {
            gid = String(bv.g);
            fw = bv.k === "ml" ? br0.g[bv.s === 0 ? 3 : 4] : br0.g[bv.s === 0 ? 5 : 7];
            fmk = markFor(bv.k === "ml" ? "ML" : bv.k === "h2h" ? "H2H" : (bv.n || 1) + "+ " + (bv.k === "ptd" ? "PTD" : "ATD"));
          }
          if (fr0) {
            gid = String(fv.g);
            fw = fv.s === 0 ? fr0.g[3] : fv.s === 1 ? fr0.g[5] : fr0.g[3] + " vs " + fr0.g[5];
            /* a boxer's face on the slip's row of faces, by his name when the
               bet carries no picture for him (Jose, Oct 31, 2026: "Can") */
            if (!lg.img && (fv.s === 0 || fv.s === 1) && /^Boxing/.test(fr0.g[7] || "")) {
              var bx0 = String(fr0.g[fv.s ? 6 : 4] || "") || "box:" + String(fw).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
              if (/^box:/.test(bx0)) fimg = "faces/box/" + bx0.slice(4) + ".jpg";
            }
            fmk = fv.k === "fml" ? markFor("ML") : (fightMarket(fv.key, parseInt(((typeof FPROPS === "object" && FPROPS[fv.g]) || {}).rounds, 10) || 3)[1] || []).slice(0, 1).map(function (k0) {
              return '<i class="slmk slmk--m"><svg aria-hidden="true"><use href="#' + k0 + '"/></svg></i>'; }).join("");
          }
          /* the new slip's words: the club or the man, and who he plays
             (Jose, Nov 14, 2026 -- the column slip) */
          var nm2 = "", opp2 = "";
          if (br0) {
            var aw = br0.g[3], hm = br0.g[4], mine2 = bv.s === 0 ? aw : hm;
            nm2 = bv.k === "ml" ? ((br0.lg === "college-football" && CFBNAME[mine2]) || mine2) : "";
            opp2 = bv.s === 0 ? "@ " + hm : "vs " + aw;
            /* a passer's TD leg says what it is and how many he has: the row
               read "Burrow vs PIT" with no PTD on it (Jose, Nov 15, 2026) */
            if (bv.k === "ptd" || bv.k === "atd") {
              var tk = bv.k === "ptd" ? "PTD" : "ATD", tn = 0, tm = null, td0 = TRKD[gid], fold3 = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").trim().toLowerCase(); };
              if (td0 && td0.men && td0.state && td0.state !== "pre") {
                var fwn = fold3(fw), hits3 = Object.keys(td0.men).filter(function (n) { return fold3(n) === fwn; });
                if (hits3.length === 1) { tm = td0.men[hits3[0]].st; tn = tk === "PTD" ? parseInt((tm.passing || {}).TD, 10) || 0 : (parseInt((tm.rushing || {}).TD, 10) || 0) + (parseInt((tm.receiving || {}).TD, 10) || 0); }
              }
              opp2 = (bv.n || 1) + "+ " + tk + (tm ? " \u00b7 has " + tn : "") + " \u00b7 " + opp2;
            }
          }
          if (fr0) {
            var oth = fv.s === 0 ? fr0.g[5] : fv.s === 1 ? fr0.g[3] : "";
            nm2 = (fv.s === 0 || fv.s === 1) ? (lastName(fw) || fw) : String(fw).split(" vs ").map(function (x) { return lastName(x) || x; }).join(" / ");
            opp2 = oth ? "vs " + (lastName(oth) || oth) : "";
            /* the bout card writes men in capitals; the slip reads them like a school */
            var tc2 = function (t) { return t === t.toUpperCase() ? t.toLowerCase().replace(/(^|[\s'\-\/])(\S)/g, function (_, q, ch) { return q + ch.toUpperCase(); }) : t; };
            nm2 = tc2(nm2); opp2 = opp2 ? "vs " + tc2(opp2.slice(3)) : "";
          }
          var mkt2 = /\u2016\s*([^\u00b7]+)/.exec(lab);
          mkt2 = mkt2 ? mkt2[1].trim() : "";
          if (mkt2 && mkt2 !== "ML") opp2 = mkt2 + (opp2 ? " \u00b7 " + opp2 : "");
          /* the start off the game's own row when no card on the board carries
             it: NDSU at Hawaii had no time (Jose, Nov 14, 2026) */
          var k2 = kickOf(lg.sel);
          if (!(k2 < 9e15)) { var rw2 = br0 ? br0.g : fr0 ? fr0.g : (trkRow(gid) || trkFightRow(gid) || {}).g; if (rw2 && Date.parse(rw2[2])) k2 = Date.parse(rw2[2]); }
          /* a bout keeps its own walkout time: DraftKings stamps every bout
             with the card's start, so Hokit read 9:00 PM (Jose, Nov 14, 2026) */
          /* the side's chance to win, live from ESPN or its pregame
             projection, on every football moneyline leg (Nov 14, 2026) */
          var wd2 = br0 && bv.k === "ml" && trkFresh(TRKD[gid]) && TRKD[gid], wp2 = wd2 && wd2.wp != null ? (bv.s === 0 ? 1 - wd2.wp : wd2.wp) : null;
          /* and on every touchdown and head-to-head leg, its chance to land
             now: DraftKings' live price, else our own count (propChance) */
          var id2 = lg.sel || ("p:" + (lg.g || "") + ":" + (lg.market || lg.label || "") + ":" + (lg.pick || ""));
          if (wp2 == null && gid && TRKD[gid]) {
            var r2 = TRKD[gid], L2 = null;
            if (br0 && (bv.k === "ptd" || bv.k === "atd" || bv.k === "h2h")) {
              var qid = String(br0.g[bv.s === 0 ? 6 : 8]), hid = String(br0.g[bv.s === 0 ? 8 : 6]), qm = r2.byId && r2.byId[qid];
              var yd = function (id) { return +(((r2.qb || {})[id] || {}).yd) || 0; };
              L2 = { kind: bv.k === "atd" ? "td" : bv.k, n: bv.n || 1, id: qid, himId: hid, side: bv.s === 0 ? "away" : "home", passer: true,
                     have: bv.k === "ptd" ? +(((r2.qb || {})[qid] || {}).ptd) || 0 : qm ? (parseInt((qm.st.rushing || {}).TD, 10) || 0) + (parseInt((qm.st.receiving || {}).TD, 10) || 0) : 0,
                     gap: yd(qid) - yd(hid) };
            } else if (!LM && /touchdown|\btd\b/i.test(String(lg.market || ""))) {
              var P2 = propParse(lg), m2 = propMan(r2, P2.who, lg.pid);
              var pass2 = /passing touchdowns|pass tds/i.test(String(lg.market || ""));
              L2 = { kind: pass2 ? "ptd" : "td", n: P2.n || 1, id: m2 ? m2.id : String(lg.pid || ""), passer: pass2,
                     side: m2 && r2.tid ? (m2.tm === r2.tid.home ? "home" : m2.tm === r2.tid.away ? "away" : "") : "",
                     have: m2 ? (pass2 ? parseInt((m2.st.passing || {}).TD, 10) || 0 : (parseInt((m2.st.rushing || {}).TD, 10) || 0) + (parseInt((m2.st.receiving || {}).TD, 10) || 0) + otherTd(m2.st, m2.nm, m2.plays)) : 0 };
            }
            if (L2) wp2 = propChance(Object.assign(L2, { g: gid, key: id2, odds: lg.odds }));
          }
          var fk2 = fr0 ? fr0.g : (trkFightRow(gid) || {}).g;
          if (fk2 && Date.parse(fk2[2])) k2 = Date.parse(fk2[2]);
          /* a leg with no board selection (a non-QB TD, a count prop) is known by
             its game and market, so two of them never share one row */
          return { id: id2, nm: nm2, opp: opp2, k: k2, wp: wp2, o: String(lg.odds || "").replace("-", "\u2212"), l: lab,
                   grp: legGrp(lg, bet, gid) || "i:" + id2, ml: (br0 && bv.k === "ml") || (fr0 && fv.k === "fml") ? 0 : legIsMl(lg),
                   /* what DraftKings said, or else what the tracker settled
                      it as: a slip tracked from the board has nobody else to
                      say (Oct 3, 2026: all six won and the card sat open) */
                   g: gid, st: v.st === "won" || v.st === "lost" ? v.st : (TRKST[lg.sel] || ""), pic: pic0, fw: fw,
                   /* a fighter the board carries no card for: his face from the
                      board's own boxing faces (Wardley, Oct 17, 2026) */
                   img: lg.img || fimg,
                   /* and its market's mark, as every fight leg wears */
                   fmk: fmk || (lg.img && / \u2016 ML$/.test(String(lg.label || "")) ? markFor("ML") : "") };
        });
        /* the old card's tracker still runs: it is what settles each leg */
        slipTrack(bet);
        return { bet: bet, ls: ls };
      });
      putHTML(box, sl2Html(BUILT, cm)); }
      /* a leg the tracker just saw lose is only known once its slip is drawn:
         draw again at once, and the dead slip is gone */
      if (open.some(function (bet) { return betKey(bet.placed) !== (BETDAY || betKey()) && (bet.legs || []).some(function (lg) { return TRKLOST[lg.sel] || TRKST[lg.sel] === "lost"; }); })) setTimeout(bankDraw, 0);
      iconCount();
      /* the day's totals stand still under the slips, which scroll between
         the balance and them (Jose, Sep 26, 2026) */
      var dayEl = document.getElementById("cashday");
      /* the day's totals under the slips are gone (Jose, Nov 14, 2026: "I don't need this") */
      if (dayEl) putHTML(dayEl, (false ? '<div class="slipcard slday"><div class="slgrid">' +
        '<b>' + open.length + '</b>' +
        '<b>' + cm(open.reduce(function (t, b0) { return t + (b0.wager || 0); }, 0)) + '</b>' +
        '<b class="cashpay">' + cm(open.reduce(function (t, b0) { return t + (b0.topay || 0); }, 0)) + '</b>' +
        '<span>Open slips</span><span>Wagered</span><span>Total payout</span></div></div>' : ""));
    } else if (!legs.length) {
      putHTML(box, "");
      var dayEl0 = document.getElementById("cashday"); if (dayEl0) putHTML(dayEl0, "");
    } else {
      box._html = null;
      box.innerHTML = '<div class="slipcard' + (state ? " slipcard--" + state : "") + '">' +
        slipAvatars(legs) + '<div class="slnames">' + esc(slipNames(legs)) + '</div>' +
        '<div class="slfoot"><b>' + legs.length + (legs.length > 1 ? " legs" : " leg") +
        '</b><span class="slpay">' + parlay(legs) + '</span></div></div>' +
        /* the foot of a receipt: what went in, and what comes back if every
           leg lands, the unit included (Jose, Sep 25, 2026) */
        '<div class="cashrcpt"><div><span>Amount</span><b>' + cm(UNIT) + '</b></div>' +
        '<div><span>Total payout</span><b class="cashpay">' +
        cm(UNIT * legs.reduce(function (d, b) { return d * (toDec(b.o) || 1); }, 1)) + '</b></div></div>';
    }
    if (moved) { bankKeep(); if (typeof pushState === "function") pushState(); }
    if (LAND) landSlip();
  }
  /* the wallet is written again only when what it shows has changed: the
     live line lands every few seconds now, and rewriting the same slips each
     time reloaded every logo and face -- the wallet flickered (Jose, Oct 17,
     2026) */
  function putHTML(el, html) {
    if (el._html === html) return;
    el._html = html;
    /* what changed is changed in place -- a score, a clock, a class -- and
       every node that is the same stays, so no picture is fetched again
       (the crawler caught every slip rebuilt on each score, Oct 17, 2026) */
    var next = document.createElement(el.tagName);
    next.innerHTML = html;
    morph(el, next);
  }
  function morph(a, b) {
    var ak = a.childNodes, bk = b.childNodes, i;
    var keyOf = function (n) { return n && n.nodeType === 1 ? n.getAttribute("data-mk") || "" : ""; };
    for (i = 0; i < bk.length; i++) {
      var x = ak[i], y = bk[i], yk = keyOf(y);
      /* a keyed row that moved is moved, never made again (a leg that hit
         sinks to the foot of its ticket) */
      if (yk && keyOf(x) !== yk) {
        for (var s = i + 1; s < ak.length && keyOf(ak[s]) !== yk; s++) {}
        if (s < ak.length) a.insertBefore(ak[s], x); else a.insertBefore(y.cloneNode(true), x || null);
        if (s >= ak.length) continue;
        x = ak[i];
      }
      if (!x) { a.appendChild(y.cloneNode(true)); continue; }
      if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName ||
          (x.nodeType === 1 && (x.getAttribute("data-bet") || "") !== (y.getAttribute("data-bet") || ""))) {
        a.replaceChild(y.cloneNode(true), x); continue;
      }
      if (x.nodeType === 3 || x.nodeType === 8) { if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue; continue; }
      var an = x.attributes, bn = y.attributes, j;
      /* a name fit() has sized keeps its size; a picture is only given a new
         source when the page asks for a new one, so a face that fell back to
         another host is not fetched and dropped again on every beat */
      var img = x.nodeName === "IMG", want = img ? y.getAttribute("src") : null, same = img && x._want === want;
      if (img) x._want = want;
      for (j = an.length - 1; j >= 0; j--) if (!y.hasAttribute(an[j].name) && !(x._fit && an[j].name === "style") && !same) x.removeAttribute(an[j].name);
      for (j = 0; j < bn.length; j++) if (x.getAttribute(bn[j].name) !== bn[j].value && !(same && !/^(class|alt)$/.test(bn[j].name))) x.setAttribute(bn[j].name, bn[j].value);
      morph(x, y);
    }
    while (ak.length > bk.length) a.removeChild(a.lastChild);
  }
  window.bankDraw = bankDraw;
  var bankBeat = function () { if (document.visibilityState === "visible") bankDraw(); };
  (window.GAMEBEAT = window.GAMEBEAT || []).push(bankBeat);   /* redrawn as live readings land, not every 15 seconds */
  (window.FIGHTBEAT = window.FIGHTBEAT || []).push(bankBeat);
  /* the dollar button: dragged, it follows the finger and settles on the
     nearer side; tapped, it opens the balance beside it. Where it rests is
     this device's own, kept in the browser. */
  (function () {
    var fab = document.getElementById("cashfab"), sheet = document.getElementById("cashsheet");
    if (!fab || !sheet) return;
    var KEY = "arena.cashfab.v1", M = 12;
    function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
    function place(x, y) {
      var w = fab.offsetWidth, h = fab.offsetHeight;
      fab.style.right = "auto"; fab.style.bottom = "auto";
      fab.style.left = clamp(x, M, innerWidth - w - M) + "px";
      fab.style.top = clamp(y, M + 40, floorY() - h) + "px";
      fab._want = y;
    }
    /* the lowest the wallet may sit: above the nav, and above the slip bar
       while it is up, so its figures are never under the wallet */
    function floorY() {
      var sb = document.getElementById("slipbar");
      if (sb && !sb.hidden) {
        var r = sb.getBoundingClientRect();
        if (r.height) return r.top - 8;
      }
      return innerHeight - 96;
    }
    var sbar = document.getElementById("slipbar");
    if (sbar) new MutationObserver(function () {
      if (fab.style.top) place(parseFloat(fab.style.left) || M, fab._want != null ? fab._want : parseFloat(fab.style.top));
    }).observe(sbar, { attributes: true, attributeFilter: ["hidden"] });
    function settle() {
      var r = fab.getBoundingClientRect();
      var left = r.left + r.width / 2 < innerWidth / 2;
      place(left ? M : innerWidth - r.width - M, r.top);
      try { localStorage.setItem(KEY, JSON.stringify({ side: left ? "l" : "r", y: r.top / innerHeight })); } catch (e) {}
      if (!sheet.hidden) openSheet();
    }
    try {
      var at = JSON.parse(localStorage.getItem(KEY) || "null");
      if (at) place(at.side === "l" ? M : innerWidth - 52 - M, at.y * innerHeight);
    } catch (e) {}
    function openSheet() { bankDraw(); sheet.hidden = false; if (window.walletBeat) window.walletBeat(); }
    /* the board stands still under the panel: only the slips scroll
       (Jose, Sep 26, 2026) */
    var lockBg = function () { document.documentElement.classList.toggle("cashlock", !sheet.hidden); };
    new MutationObserver(lockBg).observe(sheet, { attributes: true, attributeFilter: ["hidden"] });
    document.addEventListener("touchmove", function (e) {
      if (sheet.hidden) return;
      var list = document.getElementById("cashlegs");
      if (list && list.contains(e.target) && list.scrollHeight > list.clientHeight) return;
      /* a row of faces wider than its card swipes sideways (Jose, Oct 3, 2026) */
      var row = e.target.closest && e.target.closest(".slavs");
      if (row && row.scrollWidth > row.clientWidth + 2) return;
      if (e.cancelable) e.preventDefault();
    }, { passive: false });
    document.addEventListener("wheel", function (e) {
      if (sheet.hidden) return;
      var list = document.getElementById("cashlegs");
      if (list && list.contains(e.target) && list.scrollHeight > list.clientHeight) return;
      e.preventDefault();
    }, { passive: false });
    /* a shared bet link pasted in the wallet's box: the site reads the bet
       off it, GitHub ties the legs, and the wallet looks again until it lands
       (Jose, Oct 17, 2026) */
    var linkEl = document.getElementById("cashlink");
    if (linkEl) {
      /* the slip builds where it will live: five steps -- the link, the bet
         read, its legs, its payout, tracked -- the first two lit as they
         really happen, the rest on the real card the moment it lands (Jose,
         Oct 17, 2026: "I can see it being built ... in a smooth way") */
      var buildEl = document.getElementById("cashbuild");
      var STEPS = ["Link", "Bet", "Legs", "Payout", "Tracked"];
      var stepTo = function (n) {
        if (!buildEl) return;
        buildEl.querySelectorAll(".bst").forEach(function (e, i) { e.classList.toggle("on", i < n); });
      };
      var buildStart = function () {
        if (!buildEl) return;
        buildEl.innerHTML = '<div class="bsteps">' + STEPS.map(function (t) { return '<div class="bst"><i><u></u></i><span>' + t + "</span></div>"; }).join("") +
          '</div><div class="bskel"><div class="bsk bsk--chip"></div><div class="bskrow"><i></i><i></i><i></i><i></i></div><div class="bsk bsk--line"></div></div>';
        buildEl.hidden = false;
        setTimeout(function () { stepTo(1); }, 60);
      };
      var buildEnd = function () { if (buildEl) { buildEl.hidden = true; buildEl.innerHTML = ""; } };
      var fmt$ = function (v) { return "$" + (+v || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
      var buildLand = function (bet) {
        var sk = buildEl && buildEl.querySelector(".bskel");
        if (sk) sk.remove();
        if (typeof bankDraw === "function") bankDraw();
        var card = document.querySelector('#cashlegs .slipcard[data-bet="' + (window.CSS && CSS.escape ? CSS.escape(bet.id) : bet.id) + '"]');
        stepTo(3);
        if (!card) { stepTo(5); setTimeout(buildEnd, 1800); return; }
        card.scrollIntoView({ block: "nearest", behavior: "smooth" });
        card.classList.add("slbuild");
        var avs = card.querySelectorAll(".slav");
        avs.forEach(function (a, i) { a.style.animationDelay = (i * 0.3) + "s"; });
        var t1 = avs.length * 300 + 300;
        setTimeout(function () {
          stepTo(4);
          card.classList.add("slbuild--pay");
          var pay = card.querySelector(".slgrid .cashpay"), to = +bet.topay || 0, t0 = performance.now();
          var count = function (t) {
            var f = Math.min(1, (t - t0) / 900);
            if (pay) pay.textContent = fmt$(to * (1 - Math.pow(1 - f, 3)));
            if (f < 1) requestAnimationFrame(count);
          };
          if (pay && !CASHHIDE) requestAnimationFrame(count);
        }, t1);
        setTimeout(function () {
          stepTo(5);
          card.classList.add("slbuild--done");
          trackSay((bet.legs || []).length + " legs \u00b7 " + (bet.wager ? fmt$(bet.wager) : "\u2014") + " pays " + fmt$(bet.topay || 0));
        }, t1 + 1200);
        setTimeout(function () {
          card.classList.remove("slbuild", "slbuild--pay", "slbuild--done");
          avs.forEach(function (a) { a.style.animationDelay = ""; });
          buildEnd();
        }, t1 + 3600);
      };
      /* typed into the wallet's box, or handed over by ADD BET's panel
         (v0, with cb(landed, say) for its own word on how it went) */
      var linkGo = function (v0, cb) {
        var own = typeof v0 === "string";
        if (!own) cb = null;
        var v = (own ? v0 : linkEl.value || "").trim();
        if (!/draftkings\.com\/social\/post\//.test(v) || linkEl.classList.contains("busy")) { if (cb) cb(false, "That link didn't work"); return; }
        linkEl.classList.add("busy"); linkEl.blur();
        var had = {};
        ((DKB && DKB.sent) || []).forEach(function (b) { had[b.id] = 1; });
        buildStart();
        var done = function () { linkEl.value = ""; linkEl.classList.remove("busy"); };
        fetch("slip?k=" + encodeURIComponent(ARENAKEY), { method: "POST", headers: { "content-type": "application/json" },
              body: JSON.stringify({ link: v }) })
          .then(function (r) { return r.json(); })
          .then(function (j) {
            if (!j || !j.bets) { buildEnd(); done(); if (cb) cb(false, (j && j.say) || "That link didn't work"); else trackSay((j && j.say) || "That link didn't work"); return; }
            stepTo(2);
            var tries = 0;
            var look = function () {
              tries++;
              Promise.resolve(dkPull()).then(function () {
                var fresh = ((DKB && DKB.sent) || []).filter(function (b) { return !had[b.id]; })[0];
                if (fresh) { done(); buildLand(fresh); if (cb) cb(true); }
                else if (tries > 30) { done(); buildEnd(); if (cb) cb(false, "That link didn't work"); }
                else setTimeout(look, 4000);
              });
            };
            setTimeout(look, 15000);
          })
          .catch(function () { done(); buildEnd(); if (cb) cb(false, "That link didn't work"); });
      };
      window._linkGo = linkGo;
      linkEl.addEventListener("input", function () { setTimeout(linkGo, 50); });
      linkEl.addEventListener("paste", function () { setTimeout(linkGo, 50); });
    }
    /* press and hold the amount or the payout on a slip: every wager and
       payout figure hides, held again they come back; this device remembers
       (Jose, Nov 14, 2026 -- the balance it used to hang on is not shown) */
    var legsEl = document.getElementById("cashlegs"), kvT = null;
    if (legsEl) {
      legsEl.addEventListener("pointerdown", function (e) {
        if (!e.target.closest || !e.target.closest(".sl2kv span")) return;
        clearTimeout(kvT);
        kvT = setTimeout(function () {
          CASHHIDE = !CASHHIDE;
          /* the hold is not a tap: the line it ends on does not open */
          window._sl2held = 1; setTimeout(function () { window._sl2held = 0; }, 600);
          try { localStorage.setItem("arena.cashhide", CASHHIDE ? "1" : "0"); } catch (e2) {}
          if (navigator.vibrate) navigator.vibrate(12);
          bankDraw();
        }, 450);
      });
      ["pointerup", "pointerleave", "pointercancel", "pointermove"].forEach(function (ev) {
        legsEl.addEventListener(ev, function (e) { if (ev !== "pointermove" || Math.abs(e.movementY || 0) > 4) clearTimeout(kvT); });
      });
      legsEl.addEventListener("contextmenu", function (e) { if (e.target.closest && e.target.closest(".sl2kv")) e.preventDefault(); });
    }
    var amtEl = document.getElementById("cashamt"), holdT = null;
    if (amtEl) {
      amtEl.addEventListener("pointerdown", function () {
        clearTimeout(holdT);
        holdT = setTimeout(function () {
          CASHHIDE = !CASHHIDE;
          try { localStorage.setItem("arena.cashhide", CASHHIDE ? "1" : "0"); } catch (e) {}
          if (navigator.vibrate) navigator.vibrate(12);
          bankDraw();
        }, 450);
      });
      ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) {
        amtEl.addEventListener(ev, function () { clearTimeout(holdT); });
      });
      amtEl.addEventListener("contextmenu", function (e) { e.preventDefault(); });
      amtEl.addEventListener("click", function () {
        if (CASHHIDE || document.getElementById("cashset")) return;
        var f = document.createElement("div");
        f.id = "cashset"; f.className = "cashset";
        f.innerHTML = '<input type="text" inputmode="decimal" placeholder="Your DraftKings balance">' +
          '<button type="button">Set</button>';
        amtEl.insertAdjacentElement("afterend", f);
        var inp = f.querySelector("input"); inp.value = BANK.bal != null ? String(BANK.bal) : ""; inp.focus();
        f.querySelector("button").addEventListener("click", function () {
          var n = parseFloat(String(inp.value).replace(/[^0-9.]/g, ""));
          if (isNaN(n)) { f.remove(); return; }
          fetch("bets?k=" + encodeURIComponent(ARENAKEY), { method: "POST",
                headers: { "content-type": "application/json" }, body: JSON.stringify({ wallet: n }) })
            .then(function () { f.remove(); return dkPull(); }).catch(function () { f.remove(); });
        });
      });
      amtEl.style.webkitUserSelect = amtEl.style.userSelect = "none";
      amtEl.style.webkitTouchCallout = "none";
    }
    var sx = 0, sy = 0, ox = 0, oy = 0, moved = false, down = false;
    fab.addEventListener("pointerdown", function (e) {
      down = true; moved = false; sx = e.clientX; sy = e.clientY;
      var r = fab.getBoundingClientRect(); ox = r.left; oy = r.top;
      fab.setPointerCapture(e.pointerId);
    });
    fab.addEventListener("pointermove", function (e) {
      if (!down) return;
      var dx = e.clientX - sx, dy = e.clientY - sy;
      if (!moved && Math.abs(dx) + Math.abs(dy) < 6) return;
      moved = true; fab.classList.add("drag"); sheet.hidden = true;
      place(ox + dx, oy + dy);
    });
    /* the wallet opens off the Stacked mark's double tap; its floating button
       is gone (Jose, Oct 3, 2026: "move the fab to the stacked logo") */
    window._walletOpen = function () { if (sheet.hidden) openSheet(); else sheet.hidden = true; };
    window._walletShow = function () { openSheet(); };
    window._walletHide = function () { sheet.hidden = true; };
    if (fab) fab.style.display = "none";
    function up() {
      if (!down) return;
      down = false; fab.classList.remove("drag");
      if (moved) { settle(); return; }
      /* its read is the Stacked mark's double tap now, so a tap opens it at
         once (Jose, Oct 1, 2026: "now the wallet has no double tap") */
      if (sheet.hidden) openSheet(); else sheet.hidden = true;
    }
    fab.addEventListener("pointerup", up);
    fab.addEventListener("pointercancel", up);
    document.addEventListener("pointerdown", function (e) {
      if (document.documentElement.classList.contains("betsmode")) return;   /* a tab, not a panel */
      if (!sheet.hidden && !fab.contains(e.target) && !sheet.contains(e.target)) sheet.hidden = true;
    });
    addEventListener("resize", function () { if (fab.style.left) settle(); });
  })();
  /* ---- the tracker: the open slips, leg by leg, live ----
     The X and O beside TODAY (Jose, Dec 23, 2026: "put the x/o at the top
     to see ... the actual bet"), there only while a slip is open. One card a
     slip in its own color -- gold, blue, orange, dkGold's order -- and one
     flat row a leg, whatever the sport: the face, the leg, the count beside
     it, the bar toward the number, the game line. A three reads each
     quarter's made and tried off ESPN's plays, asked for only while the
     sheet is up; a hit leg turns green and sinks to the bottom. */
  var BTKON = false;
  function btkOpenBets() {
    return ((DKB && DKB.bets) || []).filter(function (b) { return b.status === "open"; })
      .sort(function (x, y) { return (Date.parse(x.placed) || 0) - (Date.parse(y.placed) || 0); });
  }
  /* what the tracker's sheet lists, by the day on the header: today, every
     open ticket and every one placed today; any other day, the tickets
     placed that day, as they settled (Dec 25, 2026: "if we go to the day we
     can see the bets placed there") */
  function btkShownBets() {
    var today = betDay(null), now = dayKeyOf(new Date().toISOString());
    var tab = document.querySelector('#daybar .dtab[aria-selected="true"]'), day = (tab && tab.dataset.day) || now;
    return ((DKB && DKB.bets) || []).filter(function (b) {
      if (day === now) return b.status === "open" || betDay(b) === today;
      return !!b.placed && dayKeyOf(new Date(Date.parse(b.placed) - 6 * 3600000).toISOString()) === day;
    })
      /* what is still alive on top, then what was won, the lost ones at the
         bottom (his words, Dec 26, 2026); in the order placed within each */
      .sort(function (x, y) {
        var r = function (b) { return { "": 0, w: 1, c: 2, l: 3 }[betEnd(b)] || 0; };
        return r(x) - r(y) || (Date.parse(x.placed) || 0) - (Date.parse(y.placed) || 0);
      });
  }
  (function () {
    var HUES = ["#e3b341", "#0A7CFF", "#FF8A1F"];
    var XO = '<svg width="24" height="22" viewBox="0 0 24 22" aria-hidden="true" fill="none" stroke="#e3b341" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      '<circle cx="6" cy="6" r="3.2"/><circle cx="18" cy="16" r="3.2"/><path d="M3 13l6 6M9 13l-6 6"/><path d="M13 9l6-6M14.5 3H19v4.5"/></svg>';
    var CHK = '<svg class="btkchk" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="10" fill="#17c257"/><path d="M5.5 10.4l3 3 6-6.4" fill="none" stroke="#04210f" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    var XMK = '<svg class="btkchk" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="10" fill="#ff453a"/><path d="M6.6 6.6l6.8 6.8M13.4 6.6l-6.8 6.8" fill="none" stroke="#2a0503" stroke-width="2.4" stroke-linecap="round"/></svg>';
    var h = function (t) { return String(t == null ? "" : t).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
    var hm = function (iso) {
      var t = Date.parse(iso);
      return isNaN(t) ? "" : new Date(t).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
    };
    var btn = document.createElement("button");
    btn.id = "trkbtn"; btn.type = "button"; btn.setAttribute("aria-label", "Track"); btn.innerHTML = XO;
    var dlg = null, timer = null, last = "";
    /* a ticket folded to its header, kept on the device by the bet's id so
       it stays folded through the sheet's redraws and its next opening
       (Dec 25, 2026: "drop down arrow under the odds to shrink the legs") */
    var FOLDKEY = "arena.btkfold", FOLD = {};
    try { FOLD = JSON.parse(localStorage.getItem(FOLDKEY) || "{}") || {}; } catch (e) { FOLD = {}; }
    var CHEV = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M9 5.5l6.5 6.5L9 18.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';

    /* ---- the NBA: every price on the cards, by DraftKings' own id ---- */
    var IDX = { at: null, m: {} };
    function idx() {
      if (!NBAC || !NBAC.games || IDX.at === NBAC.at) return IDX.m;
      var m = {};
      Object.keys(NBAC.games).forEach(function (gid) {
        var G = NBAC.games[gid];
        ["away", "home"].forEach(function (s, i) {
          var o = (G.ml || {})[s];
          if (o && o[1]) m[o[1]] = { g: gid, k: "ml", s: i };
          ((G.players || {})[s] || []).concat((G.bench || {})[s] || []).forEach(function (p) {
            Object.keys(p.dk || {}).forEach(function (k) {
              var v = p.dk[k];
              if (Array.isArray(v)) { if (v[1]) m[v[1]] = { g: gid, k: k, n: k === "td" ? 3 : 2, p: p }; }
              else Object.keys(v || {}).forEach(function (n) { if (v[n] && v[n][1]) m[v[n][1]] = { g: gid, k: k, n: +n, p: p }; });
            });
          });
        });
      });
      IDX = { at: NBAC.at, m: m };
      return m;
    }
    var STATK = { "3PM": "tpm", "PTS": "pts", "REB": "reb", "AST": "ast", "PRA": "pra", "PR": "pr", "PA": "pa" };
    var STATW = { tpm: "3PM", pts: "PTS", reb: "REB", ast: "AST", pra: "PRA", pr: "P+R", pa: "P+A" };
    /* a leg whose price has left the cards is still its game's: the one man
       in that game the leg names -- two who fit is no one */
    function nbLeg(lg) {
      var hit = idx()[lg.sel];
      if (hit) return hit;
      var gid = String(lg.g || ""), lab = String(lg.label || ""), m;
      if (lg.lgx === "nba" && gid) return { g: gid, k: "ml", s: +lg.side || 0, lg: lg };
      var G = gid && nbG(gid);
      if (!G || !G.away || !G.home) return gid ? nbPast(lg, gid) : null;
      if ((m = /^([A-Z]{2,4}) ML$/.exec(lab))) {
        var s = m[1] === G.away.ab ? 0 : m[1] === G.home.ab ? 1 : -1;
        return s < 0 ? null : { g: gid, k: "ml", s: s };
      }
      if ((m = /^([A-Z]{2,4}|TIE)\/([A-Z]{2,4}|TIE) HT\/FT$/.exec(lab))) return { g: gid, k: "htft", hb: m[1], ab: m[2] };
      if ((m = /^([A-Z]{2,4}) BOTH HALVES$/.exec(lab))) return { g: gid, k: "halves", ab: m[1] };
      var k = "", n = 0, who = "";
      if ((m = /^(.+?) (\d+)\+ (3PM|PTS|REB|AST|PRA|PR|PA)$/i.exec(lab))) { who = m[1]; n = +m[2]; k = STATK[m[3].toUpperCase()]; }
      else if ((m = /^(.+?) (DOUBLE|TRIPLE)-DOUBLE$/i.exec(lab))) { who = m[1]; k = /^t/i.test(m[2]) ? "td" : "dd"; n = k === "td" ? 3 : 2; }
      if (!k) return null;
      var men = nbMen(G);
      var fit = men.filter(function (p) { return lg.pid ? String(p.id) === String(lg.pid) : nbLast(p).toLowerCase() === who.toLowerCase(); });
      if (fit.length === 1) return { g: gid, k: k, n: n, p: fit[0] };
      /* a man the card does not draw (it holds the starting five before the
         tip) is still the leg's own man: his id is on the leg, and his name
         opens its market, "Corey Kispert Three Pointers Made" (Dec 26, 2026:
         two bench legs of nine drew as bare labels) */
      if (fit.length || !lg.pid) return null;
      var mk = String(lg.market || ""), at = foldN(mk).indexOf(foldN(who)), full = who;
      if (at > 0) full = mk.split(" ").slice(0, foldN(mk).slice(0, at + foldN(who).length).split(" ").length).join(" ");
      return { g: gid, k: k, n: n, p: { id: String(lg.pid), name: full, last: who } };
    }
    /* a past night's leg: the cards have let its game go, and the leg drew
       as its label alone ("SAC ML", Dec 23, 2026, two days on). Its own game
       id is still ESPN's, so the summary gives the clubs, the score, the
       quarters and each man's line. The club is the one written with the
       label's letters; the man is the leg's own id, else the one man in that
       box score with the surname -- two who fit is no one. Not a football
       game or a bout (those are on the page's own schedules), and nothing
       once ESPN has twice had no such game. */
    var foldN = function (x) { return String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\b(jr|sr|ii|iii|iv)\b\.?/ig, "").replace(/[^a-z ]/ig, "").replace(/\s+/g, " ").trim().toLowerCase(); };
    var lastN = function (x) { return foldN(x).split(" ").pop(); };
    function nbPast(lg, gid) {
      if (trkRow(gid) || trkFightRow(gid)) return null;
      var t = TB[gid] || {}, lab = String(lg.label || ""), m, k = "", n = 0, who = "";
      if (!t.state && t.fail >= 2) return null;
      if ((m = /^([A-Z]{2,4}) (?:\u2016 )?ML$/.exec(lab))) return t.state && t.ab.indexOf(m[1]) < 0 ? null : { g: gid, k: "ml", ab: m[1], past: 1 };
      if ((m = /^([A-Z]{2,4}|TIE)\/([A-Z]{2,4}|TIE) HT\/FT$/.exec(lab))) return t.state && m[2] !== "TIE" && t.ab.indexOf(m[2]) < 0 ? null : { g: gid, k: "htft", hb: m[1], ab: m[2], past: 1 };
      if ((m = /^([A-Z]{2,4}) BOTH HALVES$/.exec(lab))) return t.state && t.ab.indexOf(m[1]) < 0 ? null : { g: gid, k: "halves", ab: m[1], past: 1 };
      if ((m = /^(.+?) (\d+)\+ (3PM|PTS|REB|AST|PRA|PR|PA)$/i.exec(lab))) { who = m[1]; n = +m[2]; k = STATK[m[3].toUpperCase()]; }
      else if ((m = /^(.+?) (DOUBLE|TRIPLE)-DOUBLE$/i.exec(lab))) { who = m[1]; k = /^t/i.test(m[2]) ? "td" : "dd"; n = k === "td" ? 3 : 2; }
      if (!k) return null;
      var id = lg.pid ? String(lg.pid) : "";
      if (t.state) {
        var box = t.box || {};
        if (!id || !box[id]) {
          var fits = Object.keys(box).filter(function (x) { var nm = foldN(box[x].n); return nm === foldN(who) || nm.split(" ").slice(1).join(" ") === foldN(who) || lastN(box[x].n) === foldN(who); });
          if (fits.length !== 1) return id ? { g: gid, k: k, n: n, p: { id: id, name: who, last: who }, past: 1 } : null;
          id = fits[0];
        }
        return { g: gid, k: k, n: n, p: { id: id, name: box[id].n || who, last: who }, past: 1 };
      }
      return { g: gid, k: k, n: n, p: { id: id, name: who, last: who }, past: 1 };
    }
    /* one NBA game as ESPN's summary has it: the score, the clock, each
       man's line, and every three tried, by quarter */
    var TB = {};
    function nbRowOf(gid) {
      var r = null;
      Object.keys(NBA.rows || {}).forEach(function (y) { (NBA.rows[y] || []).forEach(function (x) { if (String(x.id) === String(gid)) r = x; }); });
      return r;
    }
    /* DraftKings' score, clock and quarters over ESPN's while its reader is
       sending (the cards' own rule, nbaDkOf); ESPN keeps the box score, the
       plays and the final word */
    function nbNow(gid, v) {
      var T = nbBase(gid, v), dk = T.state !== "post" ? nbaDkOf(gid) : null;
      if (!dk) return T;
      var o = Object.assign({}, T), m = /^(\d+:\d\d) - (\w+)/.exec(dk.clock || "");
      o.state = dk.final ? "post" : "in";
      o.sc = [String(dk.sc[0]), String(dk.sc[1])];
      if (dk.final) o.detail = "Final";
      else if (m) { o.clock = m[1]; o.per = { "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "OT": 5 }[m[2]] || T.per; o.detail = dk.clock;
        /* between quarters DraftKings already names the next one with no
           clock on it ("0:00 2nd" at the end of the 1st): it is the end of
           the one before, or every leg loses twelve minutes it still has */
        if (/^0?0:00/.test(m[1]) && o.per > 1 && T.per && T.per < o.per) { o.per -= 1; o.detail = "End of " + ["1st", "2nd", "3rd", "4th"][o.per - 1]; }
      }
      else if (dk.clock === "Half") { o.clock = "0:00"; o.per = 2; o.detail = "Halftime"; }
      if (dk.qs && dk.qs.length) o.ls = dk.qs;
      return o;
    }
    function nbBase(gid, v) {
      var t = TB[gid];
      if (t && t.state) return t;
      var r = nbRowOf(gid), G = nbG(gid) || {}, A = G.away || {}, H = G.home || {}, x = (v && v.lg) || {};
      var logo = function (ab) { return ab ? "https://a.espncdn.com/i/teamlogos/nba/500/" + String(ab).toLowerCase() + ".png" : ""; };
      var ab = r ? [r.away.ab, r.home.ab] : [A.ab || x.away || "", H.ab || x.home || ""];
      return { state: r ? r.state : "pre", detail: r ? r.detail : "", per: 0, kick: r ? r.kick : (G.when || x.kick || ""),
               sc: r ? [r.away.score, r.home.score] : ["", ""], ab: ab,
               logo: r && r.away.logo ? [r.away.logo, r.home.logo] : [logo(ab[0]), logo(ab[1])],
               name: [A.full || (r && r.away.name) || ab[0], H.full || (r && r.home.name) || ab[1]],
               box: (NBBOX[gid] && NBBOX[gid].box) || {}, q: null };
    }
    function nbRead(gid, v) {
      var t = TB[gid] || (TB[gid] = { at: 0 });
      if (t.busy || t.done || t.fail >= 2 || Date.now() - t.at < 20000) return;
      var now = nbBase(gid, v);
      /* not near the tip yet: nothing to read */
      if (now.state === "pre" && now.kick && Date.parse(now.kick) > Date.now() + 5 * 60000) return;
      t.busy = true; t.at = Date.now();
      fetch("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=" + gid, { cache: "no-store" })
        .then(function (x) { return x.ok ? x.json() : null; })
        .then(function (j) {
          t.busy = false;
          if (!j) { t.fail = (t.fail || 0) + 1; draw(); return; }
          var comp = (((j.header || {}).competitions) || [])[0] || {}, st = (comp.status || {}).type || {};
          var sc = ["", ""], ab = ["", ""], logo = ["", ""], name = ["", ""];
          (comp.competitors || []).forEach(function (c) {
            var i = c.homeAway === "home" ? 1 : 0, tm = c.team || {};
            sc[i] = c.score; ab[i] = tm.abbreviation || ""; name[i] = tm.displayName || "";
            logo[i] = ((tm.logos || [])[0] || {}).href || tm.logo || "";
          });
          var box = {};
          ((j.boxscore || {}).players || []).forEach(function (tm) {
            var S = (tm.statistics || [])[0] || {}, L = S.labels || S.names || [];
            (S.athletes || []).forEach(function (a) {
              var s = a.stats || [], g = function (n) { var i = L.indexOf(n); return i < 0 ? 0 : s[i]; };
              if (!s.length) return;
              var tp = String(g("3PT")).split("-");
              box[String((a.athlete || {}).id)] = { n: String((a.athlete || {}).displayName || ""), pts: +g("PTS") || 0, reb: +g("REB") || 0, ast: +g("AST") || 0, tpm: parseInt(tp[0], 10) || 0, tpa: parseInt(tp[1], 10) };
            });
          });
          /* each man's quarter off the plays: threes made and tried, points
             (the scorer's own score value), rebounds, and the assist named
             on another man's basket */
          var q = {};
          var at = function (a, n) { var m = q[a] = q[a] || {}; return m[n] = m[n] || { m: 0, a: 0, pts: 0, reb: 0, ast: 0 }; };
          (j.plays || []).forEach(function (pl) {
            var P = pl.participants || [], n = (pl.period || {}).number || 0, tx = String(pl.text || "");
            var a0 = String(((P[0] || {}).athlete || {}).id || ""), a1 = String(((P[1] || {}).athlete || {}).id || "");
            if (!n || !a0) return;
            /* a made three is the basket worth three -- ESPN writes some
               of them with no "three point" in the words (a step back) */
            var made3 = !!pl.scoringPlay && +pl.scoreValue === 3 && !/free throw/i.test(tx);
            if (made3 || +pl.pointsAttempted === 3 || /three point/i.test(tx)) { var r = at(a0, n); r.a += 1; if (made3) r.m += 1; }
            if (pl.scoringPlay) at(a0, n).pts += +pl.scoreValue || 0;
            if (/rebound/i.test(tx)) at(a0, n).reb += 1;
            if (pl.scoringPlay && a1 && /assists\)/i.test(tx)) at(a1, n).ast += 1;
          });
          /* each quarter's score, away first, and ESPN's chance for the
             home side */
          var ls = [];
          (comp.competitors || []).forEach(function (c) {
            (c.linescores || []).forEach(function (x, n) {
              (ls[n] = ls[n] || [0, 0])[c.homeAway === "home" ? 1 : 0] = parseInt(x.displayValue != null ? x.displayValue : x.value, 10) || 0;
            });
          });
          var wp = j.winprobability || [], hp = wp.length ? +wp[wp.length - 1].homeWinPercentage : NaN;
          t.ls = ls; t.wp = isNaN(hp) ? null : hp;
          t.clock = String((comp.status || {}).displayClock || "");
          t.state = st.state || "pre"; t.detail = st.shortDetail || ""; t.per = +(comp.status || {}).period || 0;
          t.kick = comp.date || ""; t.sc = sc; t.ab = ab; t.logo = logo; t.name = name; t.box = box; t.q = q;
          if (t.state === "post") t.done = true;
          draw();
        }).catch(function () { t.busy = false; t.fail = (t.fail || 0) + 1; draw(); });
    }
    /* the pieces of a row */
    function img(src, next) {
      /* no picture is no image at all, never one with nothing to load */
      if (!src && !next) return "";
      return '<img alt="" src="' + h(src || "") + '"' + (next ? ' data-next="' + h(next) + '"' : "") +
        ' onerror="if(this.dataset.next){this.src=this.dataset.next;this.dataset.next=\'\';}else{this.style.visibility=\'hidden\';}">';
    }
    /* the bar toward a number: the mark half a step short of it, the count
       in its square riding the bar */
    function bar(have, n) {
      var span = n + Math.max(0.5, n * 0.2), pct = Math.min(100, Math.round(100 * have / span)), mk = Math.round(100 * (n - 0.5) / span);
      return '<div class="btkbar"><u style="width:' + pct + '%"></u><s style="left:' + mk + '%"><i>' + (n - 0.5) + '</i></s><em style="left:' + pct + '%">' + (Math.round(have * 10) / 10) + "</em></div>";
    }
    /* the quarters as one line cut in four, filled through the ones played
       and as far into the one being played as its clock has run; each
       quarter's own count over its stretch, none over one not yet played;
       a fifth stretch only for a game that went to overtime */
    function secsOf(clock) {
      var cs = String(clock || "").split(":");
      return cs.length > 1 ? (+cs[0] || 0) * 60 + (parseFloat(cs[1]) || 0) : parseFloat(cs[0]) || 0;
    }
    /* say(n): what quarter n reads; n is 5 for the whole of overtime.
       len and otLen: a quarter's and an overtime's seconds */
    /* One line for every leg in every sport (Dec 25, 2026: "built for
       everything that's in season"). opt.pre: not started, every period
       empty with a dash over it; opt.n and opt.lab: a fight's rounds in
       place of four quarters; opt.end: the period a finished game stopped
       in (a fight ended early). A period not reached reads nothing, never
       0, and say() may answer null where there is no count by period */
    function qline(per, clock, fin, len, otLen, say, opt) {
      opt = opt || {};
      var left = secsOf(clock), N = opt.n || 4, lab = opt.lab || "Q", end = opt.end || 0;
      var ran = function (L) { return Math.max(0, Math.min(100, Math.round(100 * (L - left) / L))); };
      var seg = function (name, n, fill, played) {
        var t = opt.pre ? "\u2013" : played && say ? say(n) : "";
        return '<span><u style="width:' + fill + '%"></u><b>' + h(t == null ? "" : t) + "</b><small>" + name + "</small></span>";
      };
      var out = [];
      for (var n = 1; n <= N; n++) {
        var done = !opt.pre && (end ? n < end : fin || n < per), now = !opt.pre && (end ? n === end : !fin && n === per);
        out.push(seg(lab + n, n, done ? 100 : now ? (opt.fill != null ? opt.fill : ran(len)) : 0, done || now));
      }
      if (!opt.pre && !opt.n && per > 4) out.push(seg("OT", 5, fin ? 100 : ran(otLen), true));
      return '<div class="btkql' + (opt.pre ? " btkql--pre" : "") + '">' + out.join("") + "</div>";
    }
    /* the quarters must add up to the score beside them: when the line
       score trails the score, the running quarter takes the difference */
    function lsFix(ls, sc, per, fin) {
      var out = (ls || []).map(function (x) { return [+(x || [])[0] || 0, +(x || [])[1] || 0]; });
      var i = Math.max(0, fin || !per ? out.length - 1 : per - 1);
      while (out.length <= i) out.push([0, 0]);
      [0, 1].forEach(function (s) {
        var sum = out.reduce(function (a, x) { return a + x[s]; }, 0), d = (+sc[s] || 0) - sum;
        if (d > 0) out[i][s] += d;
      });
      return out;
    }
    /* a count by quarter that adds up to the count shown: by: {quarter: n} */
    function countLine(by, have, per, clock, fin, len, otLen) {
      by = by || {};
      var sum = 0; Object.keys(by).forEach(function (k) { sum += by[k]; });
      var extra = Math.max(0, have - sum), cur = fin || !per ? 0 : Math.min(per, 5);
      return qline(per, clock, fin, len, otLen, function (n) {
        var v = 0;
        Object.keys(by).forEach(function (k) { if (n < 5 ? +k === n : +k > 4) v += by[k]; });
        if (extra && (cur ? n === cur : n === Math.min(5, Math.max(4, per)))) v += extra;
        return String(v);
      });
    }
    function quarters(T, fin, pid, say) {
      if (!T.q) return qline(T.per || 0, T.clock, fin, 720, 300, null);
      var qq = T.q[String(pid)] || {}, none = { m: 0, a: 0, pts: 0, reb: 0, ast: 0 };
      return qline(T.per || 0, T.clock, fin, 720, 300, function (n) {
        if (n < 5) return say(qq[n] || none);
        var ot = { m: 0, a: 0, pts: 0, reb: 0, ast: 0 };
        Object.keys(qq).forEach(function (k) { if (+k > 4) Object.keys(ot).forEach(function (x) { ot[x] += qq[k][x]; }); });
        return say(ot);
      });
    }
    /* a club to win both halves: each half's score on its own, the one being
       played on the bar and at its end */
    function halvesRow(o, H, pre, per, clock, fin, len, otLen) {
      o.big = "BOTH HALVES"; o.logo = true;
      if (!H || pre) { o.bar = share(0, 0); o.mid = qline(0, "", false, len, otLen, null, { pre: true, n: 2, lab: "H" }); return; }
      per = per || 1;
      var h = fin || per > 2 ? 2 : 1, now = h === 2 ? H.two || [0, 0] : H.one, gone = per > 4 ? 2 * len : ((per - 1) % 2) * len + Math.max(0, len - secsOf(clock));
      o.bar = share(now[0], now[1]); o.cnt = now[0] + "-" + now[1];
      o.mid = qline(h, clock, fin, len, otLen, function (n) { return (n === 1 ? H.one : H.two || [0, 0]).join("-"); },
        { n: 2, lab: "H", fill: Math.max(0, Math.min(100, Math.round(50 * gone / len))) });
    }
    /* each quarter's score, his club first; ls: [[away, home], ...] */
    function scoreLine(ls, me, per, clock, fin, len, otLen) {
      if (!ls || !ls.length) return "";
      return qline(per || 0, clock, fin, len, otLen, function (n) {
        var a = 0, b = 0;
        ls.forEach(function (x, i) { if (x && (n < 5 ? i === n - 1 : i > 3)) { a += +x[me] || 0; b += +x[1 - me] || 0; } });
        return a + "-" + b;
      });
    }
    /* ---- the chance an open leg still lands ----
       A moneyline's is ESPN's own. A count's is ours: each man's pregame
       shape for the stat (site/livepct.json, build/live_pct.py), the share
       of the game left, and what he still needs. Threes, rebounds and
       assists are counts (Poisson); points and the sums are wider (a
       normal). What is left is trimmed as the game runs down -- late
       minutes are worth less than early ones. Read only while the sheet
       is up. */
    var LP = { at: 0, d: null, ask: false };
    function lpLoad() {
      if (LP.ask || Date.now() - LP.at < 300000) return;
      LP.ask = true;
      fetch("livepct.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { LP.ask = false; LP.at = Date.now(); if (j) { LP.d = j; draw(); } })
        .catch(function () { LP.ask = false; });
    }
    var LPK = { tpm: ["P", 1, 0], ast: ["P", 0.75, 0.3], reb: ["P", 0.7, 0.3], pts: ["N", 0.65, 0.5],
                pr: ["N", 0.75, 0.3], pa: ["N", 0.75, 0.3], pra: ["N", 0.75, 0.3] };
    function leftOf(T) {
      if (T.state === "pre") return 1;
      if (T.state === "post") return 0;
      if (/half/i.test(T.detail || "")) return 0.5;
      var per = T.per || 1, secs = secsOf(T.clock);
      return per <= 4 ? ((4 - per) * 720 + Math.min(720, secs)) / 2880 : Math.min(300, secs) / 2880;
    }
    function phi(z) {
      var x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.3275911 * x);
      var erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
      return 0.5 * (1 + (z < 0 ? -erf : erf));
    }
    /* the chance one count still gets `need` more with `f` of the game left */
    function statP(par, K, f, need, mm) {
      var c = f >= 1 ? 1 : Math.min(1, K[1] + K[2] * f);
      if (K[0] === "P") {
        var lam = par * f * c * (mm || 1), term = Math.exp(-lam), sum = 0;
        for (var i = 0; i < need; i++) { sum += term; term *= lam / (i + 1); }
        return 1 - sum;
      }
      return 1 - phi((need - 0.5 - par[0] * f * c) / (par[1] * Math.sqrt(f)));
    }
    /* a lopsided game takes the rest of a starter's night: from the half
       on, what the clock leaves him is cut by the lead (livepct.json
       "_lead", build/nba_quarters_live.py: each six-minute mark from the
       half has [base, at 15 apart, at 25 apart]; nothing at 5 or less, a
       straight line between, and between the marks). Only the stats the
       file names; a bench man keeps the clock's number */
    function leadMult(T, v) {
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
    function propPct(T, v, have) {
      var par = (((LP.d || {})[v.g] || {})[String(v.p.id)] || {})[v.k], K = LPK[v.k], need = v.n - have;
      if (par == null || !K || need <= 0) return null;
      var f = leftOf(T);
      if (f <= 0) return null;
      return Math.max(1, Math.min(99, Math.round(statP(par, K, f, need, leadMult(T, v)) * 100)));
    }
    /* a double-double: each of the three counts' chance of ten, then two of
       the three; before the tip, the board's own pregame chance */
    function ddPct(T, vals) {
      var m = ((LP.d || {})[T.gid] || {})[T.pid] || {}, f = leftOf(T);
      if (f <= 0 || m.pts == null || m.reb == null || m.ast == null) return null;
      if (f >= 1 && m.dd != null) return Math.max(1, Math.min(99, Math.round(m.dd * 100)));
      var q = ["pts", "reb", "ast"].map(function (k, i) { return vals[i] >= 10 ? 1 : statP(m[k], LPK[k], f, 10 - vals[i]); });
      var a = q[0], b = q[1], c = q[2], p = a * b * (1 - c) + a * c * (1 - b) + b * c * (1 - a) + a * b * c;
      if (f < 1) { p = Math.min(0.995, Math.max(0.005, p)); p = 1 / (1 + Math.exp(-(Math.log(p / (1 - p)) + 0.5))); }
      return Math.max(1, Math.min(99, Math.round(p * 100)));
    }
    /* two scores as one bar, the gap in the square */
    function share(me, him) {
      me = +me || 0; him = +him || 0;
      var d = me - him, pct = me + him ? Math.round(100 * me / (me + him)) : 50;
      return '<div class="btkbar btkbar--ml"><u style="width:' + pct + '%"></u><s style="left:50%"></s><em style="left:' + pct + '%">' + (d > 0 ? "+" : d < 0 ? "\u2212" : "") + Math.abs(d) + "</em></div>";
    }
    function line(ab, sc, pre, clock) {
      return h(ab[0]) + (pre ? "" : " " + h(sc[0])) + " @ " + h(ab[1]) + (pre ? "" : " " + h(sc[1])) + (clock ? " \u00b7 " + h(clock) : "");
    }
    function said(lg) {
      /* the settled word on the ticket's own leg first: the wallet's older
         mark for the price ("open") hid a leg the clock had already paid */
      var own = String(lg.status || "").toLowerCase();
      var st = own === "won" || own === "lost" ? own : (BANK.legs[lg.sel] || {}).st || own;
      return st === "won" ? "hit" : st === "lost" ? "lost" : "";
    }
    function nbRow(lg, v) {
      var T = nbNow(v.g, v), pre = T.state === "pre", fin = T.state === "post";
      var o = { state: pre ? "pre" : "live", big: "", cnt: "", sub: "", img: "", mid: "", logo: false };
      o.game = !T.ab[0] && !T.ab[1] ? "" : line(T.ab, T.sc, pre, pre ? hm(T.kick) : fin ? "Final" : String(T.detail || "").replace(" - ", " "));
      if (v.k === "ml") {
        /* a past night's leg names its club by its letters: its side is
           ESPN's, once the game is read */
        var me = v.ab ? T.ab.indexOf(v.ab) : v.s;
        if (me < 0) { o.big = "ML"; o.nm = ["", v.ab]; o.wait = true; o.bar = share(0, 0); o.mid = qline(0, "", false, 720, 300, null, { pre: true }); return o; }
        var d = (+T.sc[me] || 0) - (+T.sc[1 - me] || 0);
        o.big = "ML"; o.nm = club(T.name[me] || T.ab[me]); o.img = img(T.logo[me]); o.logo = true;
        if (!pre) {
          /* the lead on the bar, the score at its end with his club first,
             ESPN's chance under it, and each quarter's score */
          o.bar = share(T.sc[me], T.sc[1 - me]);
          o.cnt = (+T.sc[me] || 0) + "-" + (+T.sc[1 - me] || 0);
          if (T.wp != null) o.pct = Math.max(1, Math.min(99, Math.round(100 * (me === 1 ? T.wp : 1 - T.wp))));
          o.mid = T.ls && T.ls.length ? scoreLine(lsFix(T.ls, T.sc, T.per, fin), me, T.per, T.clock, fin, 720, 300) : qline(T.per || 0, T.clock, fin, 720, 300, null);
          if (fin && d) o.state = d > 0 ? "hit" : "lost";
        } else { o.bar = share(0, 0); o.mid = qline(0, "", false, 720, 300, null, { pre: true }); }
        return o;
      }
      if (v.k === "halves") {
        var bs = T.ab.indexOf(v.ab), b0 = bs < 0 ? 0 : bs;
        o.nm = bs < 0 ? ["", v.ab] : club(T.name[bs] || v.ab); o.logo = bs >= 0; if (bs >= 0) o.img = img(T.logo[bs]);
        var BH = halvesLeg(lg, T.ls, !pre && (fin || T.per > 2 || /half/i.test(T.detail || "")), fin, pre ? null : T.sc);
        halvesRow(o, halvesLeg(lg, pre ? [] : lsFix(T.ls, T.sc, T.per, fin)), pre, T.per, T.clock, fin, 720, 300);
        if (BH && BH.st) o.state = BH.st === "won" ? "hit" : "lost";
        return o;
      }
      if (v.k === "htft") {
        /* half time / full time: the row a moneyline wears. Lost once the half
           ends without them ahead, won only at the final, overtime counted
           (hoopState in clock/watch.js, the same rule) */
        var fs = T.ab.indexOf(v.ab), hs = T.ab.indexOf(v.hb), f0 = fs < 0 ? 0 : fs;
        var ahead = function (a, b) { return a > b ? 0 : b > a ? 1 : -1; };
        o.big = "HT/FT"; o.nm = fs < 0 ? ["", v.ab] : club(T.name[fs] || v.ab); o.logo = fs >= 0; if (fs >= 0) o.img = img(T.logo[fs]);
        if (pre) { o.bar = share(0, 0); o.mid = qline(0, "", false, 720, 300, null, { pre: true }); return o; }
        o.bar = share(T.sc[f0], T.sc[1 - f0]); o.cnt = (+T.sc[f0] || 0) + "-" + (+T.sc[1 - f0] || 0);
        o.mid = T.ls && T.ls.length ? scoreLine(lsFix(T.ls, T.sc, T.per, fin), f0, T.per, T.clock, fin, 720, 300) : qline(T.per || 0, T.clock, fin, 720, 300, null);
        var hq = T.ls && T.ls.length > 1 && (fin || T.per > 2 || /half/i.test(T.detail || ""));
        var at2 = hq ? ahead((+T.ls[0][0] || 0) + (+T.ls[1][0] || 0), (+T.ls[0][1] || 0) + (+T.ls[1][1] || 0)) : null;
        if (hq && at2 !== hs) o.state = "lost";
        else if (fin && ahead(+T.sc[0] || 0, +T.sc[1] || 0) !== fs) o.state = "lost";
        else if (fin && hq) o.state = "hit";
        return o;
      }
      var p = v.p, b = T.box[String(p.id)] || {};
      o.img = p.id ? img(NBHS + p.id + ".png") : ""; o.nm = whoNm(p.name || p.last || "", p.last);
      if (v.past && !T.ab[0]) o.wait = true;
      if (v.k === "dd" || v.k === "td") {
        o.big = v.k === "dd" ? "DD" : "TD";
        var vals = [+b.pts || 0, +b.reb || 0, +b.ast || 0], got = vals.filter(function (x) { return x >= 10; }).length;
        if (v.k === "dd") o.pct = ddPct({ state: T.state, detail: T.detail, per: T.per, clock: T.clock, gid: v.g, pid: String(p.id) }, pre ? [0, 0, 0] : vals);
        if (!pre) {
          /* three short bars beside the name, each toward ten, its count
             at its end; the quarters read points-rebounds-assists */
          o.side = '<div class="btkdd3">' + ["PTS", "REB", "AST"].map(function (w, i) {
            return '<div class="' + (vals[i] >= 10 ? "ok" : "") + '"><small>' + w + '</small><i><u style="width:' + Math.min(100, vals[i] * 10) + '%"></u></i><b>' + vals[i] + "</b></div>";
          }).join("") + "</div>";
          o.mid = quarters(T, fin, p.id, function (r) { return r.pts + "-" + r.reb + "-" + r.ast; });
          if (got >= v.n) o.state = "hit"; else if (fin) o.state = "lost";
          if (o.pct != null && o.state === "live") o.side = '<div class="btkddw">' + o.side + '<b class="btkpct">' + o.pct + "%</b></div>";
        } else o.mid = qline(0, "", false, 720, 300, null, { pre: true });
        return o;
      }
      o.big = v.n + "+ " + (STATW[v.k] || v.k.toUpperCase());
      if (pre) { o.pct = propPct(T, v, 0); o.bar = bar(0, v.n); o.mid = qline(0, "", false, 720, 300, null, { pre: true }); return o; }
      var have = v.k === "pra" ? (+b.pts || 0) + (+b.reb || 0) + (+b.ast || 0) : v.k === "pr" ? (+b.pts || 0) + (+b.reb || 0)
               : v.k === "pa" ? (+b.pts || 0) + (+b.ast || 0) : +b[v.k] || 0;
      if (have >= v.n) o.state = "hit"; else if (fin) o.state = "lost";
      o.bar = bar(have, v.n);
      o.cnt = String(have);
      o.pct = propPct(T, v, have);
      if (v.k === "tpm" && !isNaN(parseInt(b.tpa, 10))) o.cnt = have + "/" + parseInt(b.tpa, 10);
      o.mid = quarters(T, fin, p.id, function (r) {
        return v.k === "tpm" ? r.m + "/" + r.a : v.k === "pra" ? r.pts + r.reb + r.ast : v.k === "pr" ? r.pts + r.reb : v.k === "pa" ? r.pts + r.ast : r[v.k];
      });
      return o;
    }
    /* football, a fight, a prop: what the wallet's own tracker knows of the
       leg (legMap, TRKD, the box score), in the same row */
    /* A leg whose price has left the board is still its game's (Dec 25,
       2026: a past day's legs drew as their labels alone). The leg carries
       its game, and the label the board wrote says the rest: "BYU ML" is the
       club written with those letters; "Mariota 2+ PTD" and "Shough H2H"
       are the game's own passer by his id or his surname, and a passer the
       schedule does not name is found in the game's box score; a bout's leg
       is the man whose surname opens it. A name that fits both sides, or
       neither, is no one. */
    function pastV(lg) {
      var gid = String(lg.g || ""), lab = String(lg.label || ""), m, s;
      if (!gid) return null;
      var fr = trkFightRow(gid);
      if (fr) {
        var two = lab.split(" \u2016 ");
        if (two.length !== 2) return null;
        var w = foldN(two[0]), fa = lastN(fr.g[3]), fb = lastN(fr.g[5]), wl = w.split(" ").pop();
        s = wl === fa && wl !== fb ? 0 : wl === fb && wl !== fa ? 1 : -1;
        return { g: gid, k: "fm", s: s, fight: 1, past: 1 };
      }
      var row = trkRow(gid);
      if (!row) return null;
      var g = row.g;
      if ((m = /^(\S+) ML$/.exec(lab))) { s = m[1] === g[3] ? 0 : m[1] === g[4] ? 1 : -1; return s < 0 ? null : { g: gid, k: "ml", s: s, past: 1 }; }
      if ((m = /^(.+?) (\d+)\+ PTD$/.exec(lab)) || (m = /^(\S+) H2H$/.exec(lab))) {
        var h2h = !m[2], who = foldN(m[1]);
        var is = function (i) { return lg.pid ? String(g[6 + 2 * i]) === String(lg.pid) : !!g[5 + 2 * i] && (lastN(g[5 + 2 * i]) === who || foldN(famName(g[5 + 2 * i])) === who); };
        s = is(0) && !is(1) ? 0 : is(1) && !is(0) ? 1 : -1;
        if (s >= 0) return { g: gid, k: h2h ? "h2h" : "ptd", s: s, n: +m[2] || 0, past: 1 };
        return h2h ? null : { g: gid, k: "ptd", n: +m[2], who: m[1], past: 1 };
      }
      return null;
    }
    /* the passer a past leg names, in its game's own box score */
    function pastQb(r, who, pid) {
      var man = r && pid ? r.byId[String(pid)] : null;
      if (!man && r && r.men) {
        var fits = Object.keys(r.men).filter(function (n) { return r.men[n].st.passing && (lastN(n) === foldN(who) || foldN(n).split(" ").slice(1).join(" ") === foldN(who)); });
        if (fits.length === 1) man = r.men[fits[0]];
      }
      return man ? [man.nm, man.id] : [who, pid ? String(pid) : ""];
    }
    function legV(lg, map, byEv) {
      var v = map[lg.sel] || (lg.lgx && lg.g ? { g: String(lg.g), k: "ml", s: lg.side } : null) || trkFightOf(lg, byEv) || pastV(lg);
      if (!v) { var pg = trkGameOf(lg); if (pg) v = { g: pg, k: /half ?time ?\/ ?full ?time/i.test(String(lg.market || "") + " " + String(lg.label || "")) ? "htft" : "prop" }; }
      return v;
    }
    /* a game long over says its date where one to come says its hour */
    function whenOf(iso) {
      var t = Date.parse(iso);
      if (isNaN(t) || Date.now() - t < 86400000) return hm(iso);
      return new Date(t).toLocaleDateString("en-US", { month: "numeric", day: "numeric", timeZone: "America/New_York" });
    }
    /* a football touchdown leg's chance: what its own price said before the
       kickoff, less the book's cut, taken as a rate over sixty minutes, and
       then what is left of it by the clock and the scores already in
       (Dec 26, 2026: a ticket with one of these had no cash-out number) */
    function priceP(od, cut) {
      var n = parseInt(String(od || "").replace(/\u2212/g, "-").replace(/[^0-9\-]/g, ""), 10);
      if (!n || Math.abs(n) < 100) return null;
      return (n < 0 ? -n / (100 - n) : 100 / (100 + n)) / cut;
    }
    function atLeast(l, k) {
      var t = Math.exp(-l), sum = 0;
      for (var i = 0; i < k; i++) { sum += t; t *= l / (i + 1); }
      return 1 - sum;
    }
    function tdPct(od, n, have, per, clk, pre, fin) {
      var p = priceP(od, 1.06), need = n - have;
      if (p == null || need <= 0 || fin) return null;
      var lo = 0, hi = Math.max(12, 2 * n);
      for (var i = 0; i < 40; i++) { var m = (lo + hi) / 2; if (atLeast(m, n) < p) lo = m; else hi = m; }
      var f = pre || !per ? 1 : per > 4 ? secsOf(clk) / 3600 : ((4 - per) * 900 + Math.min(900, secsOf(clk))) / 3600;
      return Math.max(1, Math.min(99, Math.round(100 * atLeast(lo * f, need))));
    }
    function anyRow(lg, map, byEv) {
      var o = { state: "pre", big: "", cnt: "", nm: ["", String(lg.label || lg.pick || "")], img: lg.img ? img(lg.img) : "", mid: "", game: "", logo: false };
      var v = legV(lg, map, byEv);
      var row = v && (v.fight ? trkFightRow(v.g) : trkRow(v.g));
      if (!v || !row) return o;
      var g = row.g, pic = function (who) { var x = gamePic(v.g, who); return x ? x.src : ""; };
      if (row.fight) {
        var r0 = TRKD["f" + v.g] || null, two = [g[3], g[5]], words = String(lg.label || "").split(" \u2016 ");
        var pre0 = !r0 || r0.state === "pre", me0 = v.s === 0 || v.s === 1 ? two[v.s] : "";
        o.state = pre0 ? "pre" : "live";
        o.big = h(words[1] || "ML"); o.nm = me0 ? whoNm(me0) : ["", String((v.past && words.length > 1 && words[0]) || lg.evn || "")];
        var fid = String(v.s === 0 ? g[4] : v.s === 1 ? g[6] : "");
        o.img = img(pic(me0) || (/^box:/.test(fid) ? "faces/box/" + fid.slice(4) + ".jpg" : "") || lg.img || "");
        o.game = h(lastName(two[0]) || two[0]) + " v " + h(lastName(two[1]) || two[1]) + " \u00b7 " +
          h(pre0 ? whenOf(g[2]) : r0.state === "post" ? "Final" : !r0.period ? "Up next" : "R" + r0.period + " " + (r0.clock || ""));
        /* the rounds it is scheduled for, filled to the round and its
           clock; the board holds no count by round, so none is written */
        var rds = parseInt(((typeof FPROPS === "object" && FPROPS[v.g]) || {}).rounds, 10) || 3, rl = /^zb-/.test(String(v.g)) ? 180 : 300;
        var rp = pre0 ? 0 : +r0.period || 0, over = !pre0 && r0.state === "post";
        o.mid = qline(rp, "", over, rl, rl, null, pre0 ? { pre: true, n: rds, lab: "R" }
          : { n: Math.max(rds, rp), lab: "R", end: over ? Math.max(1, rp) : 0,
              fill: Math.max(0, Math.min(100, Math.round(100 * ((+r0.gone || 0) - (Math.max(1, rp) - 1) * rl) / rl))) });
        return o;
      }
      var r = TRKD[v.g] || null, pre = !r || r.state === "pre", fin = !!r && r.state === "post";
      var sc = r ? [r.sc.away || 0, r.sc.home || 0] : ["", ""];
      /* the quarter and its clock, and the empty line of a game not started */
      var fper = r ? +r.period || 0 : 0, fclk = r && /half/i.test(r.detail || "") ? "0:00" : r ? r.clock : "";
      var blank = function () { return qline(0, "", false, 900, 600, null, { pre: true }); };
      var plain = function () { return pre ? blank() : qline(fper, fclk, fin, 900, 600, null); };
      /* a man's count over each quarter, where the plays add up to it. The
         settled file keeps a play's first words only, and not every man's
         line (line: it holds his): noq asks for the whole game (fullRead) */
      var manLine = function (id, name, have, line) {
        var short = fin && !r.full && !r.whole, by = short && !line ? null : byQuarter(r, id, name, have);
        if (!by && short && BYQ[name]) o.noq = true;
        return by ? countLine(by, have, fper, fclk, fin, 900, 600) : plain();
      };
      o.state = pre ? "pre" : "live";
      o.game = line([g[3], g[4]], sc, pre, pre ? whenOf(g[2]) : fin ? "Final" : /half/i.test(r.detail || "") ? "Half" : String(r.detail || "").replace(" - ", " "));
      if (v.k === "ml") {
        o.big = "ML"; o.nm = fbClub(g[3 + v.s], row.lg); o.img = img(pic(g[3 + v.s])); o.logo = true;
        if (!pre) {
          o.bar = share(sc[v.s], sc[1 - v.s]); o.cnt = (+sc[v.s] || 0) + "-" + (+sc[1 - v.s] || 0);
          var fl = r.ls && r.ls.away ? r.ls.away.map(function (x, i) { return [x, (r.ls.home || [])[i] || 0]; }) : [];
          o.mid = fl.length ? scoreLine(lsFix(fl, sc, fper, fin), v.s, fper, fclk, fin, 900, 600) : plain();
        } else { o.bar = share(0, 0); o.mid = blank(); }
        /* ESPN's chance, and before kickoff its projection */
        if (r && r.wp != null && (pre || trkFresh(r))) o.pct = Math.max(1, Math.min(99, Math.round(100 * (v.s === 1 ? r.wp : 1 - r.wp))));
        /* before the kickoff the cash-out number goes by the leg's price */
        if (pre) o.val = priceP(lg.odds, 1.045);
      } else if (v.k === "h2h") {
        var me = v.s === 0 ? [g[5], g[6]] : [g[7], g[8]], him = v.s === 0 ? [g[7], g[8]] : [g[5], g[6]];
        var ym = r && r.qb[String(me[1])] ? +r.qb[String(me[1])].yd || 0 : 0, yh = r && r.qb[String(him[1])] ? +r.qb[String(him[1])].yd || 0 : 0;
        o.big = "H2H"; o.nm = [famName(me[0]), "v " + famName(him[0])]; o.img = img(pic(me[0]));
        if (!pre) { o.cnt = ym + "\u2013" + yh; o.bar = share(ym, yh); } else o.bar = share(0, 0);
        /* ESPN's summary gives no yards by quarter: the line and the clock, no numbers */
        o.mid = plain();
      } else if (v.k === "ptd" || v.k === "atd") {
        var qb = v.who ? pastQb(r, v.who, lg.pid) : v.s === 0 ? [g[5], g[6]] : [g[7], g[8]], q = (r && r.qb[String(qb[1])]) || { ptd: 0, rtd: 0 };
        var n = v.n || 1, have = v.k === "ptd" ? q.ptd : q.rtd;
        o.big = n + "+ " + (v.k === "ptd" ? "PTD" : "RTD"); o.nm = whoNm(qb[0]);
        o.img = v.who ? (qb[1] ? img("face/" + row.lg + "/" + qb[1] + ".png", "https://a.espncdn.com/i/headshots/" + row.lg + "/players/full/" + qb[1] + ".png") : "") : img(pic(qb[0]));
        if (!pre) {
          o.cnt = String(have); o.bar = bar(have, n);
          o.mid = manLine(qb[1], v.k === "ptd" ? "PTD" : "RTD", +have || 0, !!(r.qb || {})[String(qb[1])]);
        } else { o.bar = bar(0, n); o.mid = blank(); }
        o.pct = tdPct(lg.odds, n, pre ? 0 : +have || 0, fper, fclk, pre, fin);
      } else if (v.k === "prop" && vsLeg(lg, r)) {
        /* the same row the passers' head to head wears, on any two men */
        var V = vsLeg(lg, r), vl = row.lg;
        o.big = "H2H " + V.what; o.nm = [famName(V.a.name), "v " + famName(V.b.name)];
        if (V.a.id) o.img = img("face/" + vl + "/" + V.a.id + ".png", "https://a.espncdn.com/i/headshots/" + vl + "/players/full/" + V.a.id + ".png");
        /* over, and a man with no line: not known, never a nought */
        if (fin && (V.a.v == null || V.b.v == null)) { o.cnt = "\u2013"; o.bar = ""; }
        else if (!pre) { o.cnt = (V.a.v || 0) + "\u2013" + (V.b.v || 0); o.bar = share(V.a.v || 0, V.b.v || 0); } else o.bar = share(0, 0);
        o.mid = plain();
      } else if (v.k === "prop" && marginLeg(lg, r)) {
        /* the row a moneyline wears: his club's logo, the score and the
           quarters, his lead on the bar */
        var ML = marginLeg(lg, r), ms = ML.s < 0 ? 0 : ML.s;
        o.big = "BY " + ML.want; o.nm = fbClub(g[3 + ms], row.lg); o.img = img(pic(g[3 + ms])); o.logo = true;
        if (!pre) {
          o.bar = share(sc[ms], sc[1 - ms]); o.cnt = (+sc[ms] || 0) + "-" + (+sc[1 - ms] || 0);
          var mfl = r.ls && r.ls.away ? r.ls.away.map(function (x, i) { return [x, (r.ls.home || [])[i] || 0]; }) : [];
          o.mid = mfl.length ? scoreLine(lsFix(mfl, sc, fper, fin), ms, fper, fclk, fin, 900, 600) : plain();
        } else { o.bar = share(0, 0); o.mid = blank(); }
      } else if (v.k === "prop" && fbHalves(lg, r)) {
        var HL = halvesLeg(lg, pre || !r.ls || !r.ls.away ? [] : lsFix(r.ls.away.map(function (x, i) { return [x, (r.ls.home || [])[i] || 0]; }), sc, fper, fin)), hc = g[3 + (HL.s < 0 ? 0 : HL.s)];
        o.nm = fbClub(hc, row.lg); o.img = img(pic(hc));
        halvesRow(o, HL, pre, fper, fclk, fin, 900, 600);
      } else if (v.k === "prop" && gameLeg(lg, r)) {
        /* the row a threes leg wears; the picture is both clubs', or the one
           club's whose count it is */
        var GL = gameLeg(lg, r);
        o.big = GL.under ? "U" + GL.line + " " + GL.what : GL.need + "+ " + GL.what;
        o.nm = GL.ab ? fbClub(GL.ab, row.lg) : [(GL.under ? "Under " : "Over ") + GL.line, GL.name];
        if (GL.ab) { o.img = img(pic(GL.ab)); o.logo = true; if (!pre) GL.by = clubCatches(r, GL.tid); } else o.img = '<span class="btkduo">' + img(pic(g[3])) + img(pic(g[4])) + "</span>";
        o.bar = bar(pre ? 0 : GL.n, GL.need);
        if (!pre) {
          if (!GL.under && GL.n < GL.need) o.cnt = GL.n + " of " + GL.need;
          o.mid = GL.by ? countLine(GL.by, GL.n, fper, fclk, fin, 900, 600) : plain();
        } else o.mid = blank();
        if (!GL.under) o.pct = tdPct(lg.odds, GL.need, pre ? 0 : GL.n, fper, fclk, pre, fin);
      } else if (v.k === "prop") {
        var P = propParse(lg), man = propMan(r, P.who, lg.pid);
        var stat = PROPSTAT.filter(function (p) { return p[0].test(P.what || "") || p[0].test(P.mk || ""); })[0];
        var mid = man && man.id ? man.id : lg.pid ? String(lg.pid) : "", fl = sportOf(lg.g) || "nfl";
        var DS = dstLeg(lg, r);
        if (DS) { o.img = img(clubPic("nfl", DS.ab.toLowerCase()), clubAway("nfl", DS.ab.toLowerCase())); o.logo = true; }
        if (mid) o.img = img("face/" + fl + "/" + mid + ".png", "https://a.espncdn.com/i/headshots/" + fl + "/players/full/" + mid + ".png");
        o.nm = DS ? [NFLCLUB[DS.ab] ? NFLCLUB[DS.ab][1] : DS.ab, "D/ST"] : P.who ? whoNm(P.who) : ["", String(lg.evn || "")];
        if (P.n && stat) {
          var got = DS ? DS.n : man ? statSum(man, stat) : 0;
          o.big = h((P.over === false ? "U" + (P.line || P.n) : P.n + "+") + " " + stat[2]);
          if (fin && !man && !DS && !got) { o.cnt = "\u2013"; o.bar = ""; }
          else if (!pre) { o.cnt = String(Math.round(got * 10) / 10); o.bar = bar(got, P.n); } else o.bar = bar(0, P.n);
          if (/^(P|R)?TDS?$|PASS TD|RUSH TD|REC TD/i.test(stat[2]) && P.over !== false) o.pct = tdPct(lg.odds, P.n, pre ? 0 : got, fper, fclk, pre, fin);
          o.mid = pre || DS || (fin && !man && (r.full || r.whole)) ? plain()
            : manLine(mid, stat[2], got, man && stat[1].some(function (x) { return man.st[x[0]]; }));
        }
      } else if (v.k === "htft") {
        o.big = "HT/FT"; o.nm = ["", String(lg.pick || lg.label || "").split(" \u00b7 ")[0]];
        o.mid = plain();
      }
      return o;
    }
    /* a man's name as the two lines beside his face, first over last; a
       club's, its place over its nickname */
    function whoNm(full, last) {
      full = String(full || "").trim(); last = String(last || "").trim();
      if (last && full.length > last.length && full.slice(-last.length) === last) return [full.slice(0, -last.length).trim(), last];
      var cut = full.indexOf(" ");
      return cut < 0 ? ["", full] : [full.slice(0, cut), full.slice(cut + 1)];
    }
    /* a football club in full, its place over its nickname, the way the
       NBA's legs read ("CHICAGO" / "BEARS", Dec 26, 2026). The NFL's from the
       recorded club names (data/clubs.json); a school's place is ESPN's
       (cfb_schools.json) and its nickname what is left of its full recorded
       name (cfb_names.json), read once when a sheet first needs it. */
    var NFLCLUB = {"ARI":["Arizona","Cardinals"],"ATL":["Atlanta","Falcons"],"BAL":["Baltimore","Ravens"],"BUF":["Buffalo","Bills"],"CAR":["Carolina","Panthers"],"CHI":["Chicago","Bears"],"CIN":["Cincinnati","Bengals"],"CLE":["Cleveland","Browns"],"DAL":["Dallas","Cowboys"],"DEN":["Denver","Broncos"],"DET":["Detroit","Lions"],"GB":["Green Bay","Packers"],"HOU":["Houston","Texans"],"IND":["Indianapolis","Colts"],"JAX":["Jacksonville","Jaguars"],"KC":["Kansas City","Chiefs"],"LAC":["Los Angeles","Chargers"],"LAR":["Los Angeles","Rams"],"LV":["Las Vegas","Raiders"],"MIA":["Miami","Dolphins"],"MIN":["Minnesota","Vikings"],"NE":["New England","Patriots"],"NO":["New Orleans","Saints"],"NYG":["New York","Giants"],"NYJ":["New York","Jets"],"PHI":["Philadelphia","Eagles"],"PIT":["Pittsburgh","Steelers"],"SEA":["Seattle","Seahawks"],"SF":["San Francisco","49ers"],"TB":["Tampa Bay","Buccaneers"],"TEN":["Tennessee","Titans"],"WSH":["Washington","Commanders"]};
    var CFBNICK = null;
    function fbClub(ab, lg) {
      ab = String(ab || "");
      if (lg !== "college-football") return NFLCLUB[ab] || ["", ab];
      var sch = (typeof CFBNAME === "object" && CFBNAME && CFBNAME[ab]) || "";
      if (!CFBNICK) {
        CFBNICK = {};
        fetch("cfb_names.json").then(function (r) { return r.json(); }).then(function (j) {
          Object.keys(j || {}).forEach(function (nm) {
            var a = j[nm], sc = (typeof CFBNAME === "object" && CFBNAME && CFBNAME[a]) || "";
            if (sc && nm.length > sc.length + 1 && nm.slice(0, sc.length + 1) === sc + " ") CFBNICK[a] = nm.slice(sc.length + 1);
          });
          draw();
        }).catch(function () {});
      }
      return !sch ? ["", ab] : CFBNICK[ab] ? [sch, CFBNICK[ab]] : ["", sch];
    }
    /* a ticket's prices: four figures in thousands, always with the decimal
       ("+1.0k", Dec 26, 2026) */
    function odds1(o) {
      var t = String(o == null ? "" : o).trim().replace(/\u2212/g, "-");
      if (!/^[+\-]?\d{4,}$/.test(t)) return shortOdds(o);
      var n = parseInt(t, 10);
      return (n < 0 ? "\u2212" : "+") + (Math.round(Math.abs(n) / 100) / 10).toFixed(1) + "k";
    }
    function club(full) {
      full = String(full || "").trim();
      var m = /^(.+?) ((?:Trail )?\S+)$/.exec(full);
      return m ? [m[1], m[2]] : ["", full];
    }
    /* one row: the face with the name beside it, its two lines the face's
       own height, and the bar beside the name at the top of that band, its
       half-point under it and the count at its end; under the face the
       number, the stat and the price, and level with them the quarters and
       the game line (Jose, Dec 23, 2026: "stacked under the image ... name
       next to the image ... move the bar next to the name ... higher"). One word stands alone; a market that will not split
       ("KO / DEC") is the small line */
    /* ---- a leg Claude recommended (Dec 26, 2026: "Mark the lost and or
       recommendations yours ... make it the Claude logo and then place it
       bottom right of the image. And if I click it") ----
       A leg with rec on it wears the logo on its picture, in these sheets
       only. A tap opens what was said: whose idea it was, the man he
       originally had where there was one (rec.said, a leg of its own), and
       how each came out. "Wrong" and "finished" are said only once they
       are true. */
    var RECOPEN = {}, RECSVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"/></svg>';
    function recLine(o, m) {
      var c = /^(\d+)\/(\d+)$/.exec(o.cnt || ""), n = parseInt(o.cnt, 10), fin = /Final/.test(o.game || "");
      var what = /3PM$/.test(m) ? "three" + (n === 1 ? "" : "s") : /PTD$/.test(m) ? "passing touchdown" + (n === 1 ? "" : "s") : "";
      if (o.state === "pre" && !fin || o.cnt === "" || o.cnt == null) return "";
      /* a club leads, trails, won or lost, by the score with its own first */
      var ml = / ML$/.test(m) && /^(\d+)-(\d+)$/.exec(o.cnt);
      if (ml) { var up = +ml[1] - +ml[2]; return (fin ? (up > 0 ? "won " : up < 0 ? "lost " : "tied ") : up > 0 ? "lead " : up < 0 ? "trail " : "are tied ") + "<u>" + ml[1] + "-" + ml[2] + "</u>"; }
      return (fin ? "finished " : "has ") + (c ? "<u>" + c[1] + " of " + c[2] + "</u> from three" : "<u>" + h(o.cnt) + "</u>" + (what ? " " + what : ""));
    }
    function recHtml(lg, o, key) {
      var R = lg.rec, nm = (o.nm || []).filter(Boolean).join(" ") || String(lg.label || ""), mine = recLine(o, String(lg.label || "")), had = "";
      if (R.said && R.said.leg) {
        var v2 = nbLeg(R.said.leg), o2 = v2 ? nbRow(R.said.leg, v2) : null, his = o2 ? recLine(o2, String(R.said.leg.label || "")) : "";
        had = "<p>You originally had <u>" + h(R.said.name) + "</u>" + (his ? ", who " + his : "") + ".</p>";
      }
      return '<div class="btksaid"' + (RECOPEN[key] ? "" : " hidden") + "><b>" + (o.state === "lost" ? "I was wrong to recommend this." : "I recommended this.") + "</b>" + had +
        (had || o.state === "lost" ? "<p>I recommended <u>" + h(nm) + "</u>" + (mine ? ", and " + (/ ML$/.test(String(lg.label || "")) ? "they " : "he ") + mine : "") + ".</p>" : mine ? "<p><u>" + h(nm) + "</u> " + mine + ".</p>" : "") + "</div>";
    }
    function rowHtml(lg, o, bid) {
      var big = String(o.big || ""), cut = big.indexOf(" "), a = cut < 0 ? big : big.slice(0, cut), b = cut < 0 ? "" : big.slice(cut + 1);
      if (b.charAt(0) === "/") { a = ""; b = big; }
      var od = odds1(lg.odds || ""), nm = o.nm || ["", ""];
      /* at the bar's end: the count, and under it the chance the leg still
         lands -- on an open leg only, never one that has hit or lost */
      var cnt = o.cnt && /\D/.test(o.cnt) ? h(o.cnt) : "", pct = o.pct != null && o.state !== "hit" && o.state !== "lost" ? o.pct + "%" : "";
      if (o.state === "void") pct = "";
      var end = o.state === "void" ? '<b class="btkvoid">VOID</b>' : o.out && o.state === "pre" ? '<b class="btkvoid">OUT</b>' : cnt || pct ? '<span class="btkend"><span class="btkcnt">' + cnt + "</span>" + (pct ? '<b class="btkpct">' + pct + "</b>" : "") + "</span>" : "";
      /* a settled leg the board has no picture for wears its mark in the
         face's place, never an empty box; one it holds nothing for at all
         is one line: the mark, the leg as written, the price */
      var mark = o.state === "hit" ? CHK : o.state === "lost" ? XMK : "";
      if (!o.img && !o.wait && !big && !o.mid && !o.game)
        return '<div data-mk="' + h(bid + "|" + (lg.sel || lg.label || "")) + '" class="btkleg btkleg--bare btk--' + o.state + '">' + (mark ? '<span class="btkmk">' + mark + "</span>" : "") +
          '<b class="btkbl">' + h(nm[1] || nm[0] || lg.label || "") + "</b>" + (od ? '<span class="btkod">' + h(od) + "</span>" : "") + "</div>";
      var rk = lg.rec ? bid + "|" + (lg.sel || lg.label || "") : "";
      var rec = rk ? '<button class="btkrec" type="button" data-rec="' + h(rk) + '" aria-expanded="' + (RECOPEN[rk] ? "true" : "false") + '" aria-label="Claude recommended">' + RECSVG + "</button>" : "";
      var face = o.img ? '<div class="btkface' + (rec ? " btkface--rec" : "") + (o.logo ? " btkface--logo" : "") + '">' + o.img + (o.state === "hit" ? CHK : "") + rec + "</div>"
        : mark && !o.wait ? '<div class="btkface btkface--none">' + mark + rec + "</div>" : '<div class="btkface"><img alt="" style="visibility:hidden">' + rec + "</div>";
      return '<div data-mk="' + h(bid + "|" + (lg.sel || lg.label || "")) + '" class="btkleg btk--' + o.state + '"><div class="btkleft">' + face +
        (a ? '<b class="btkbig' + (a.replace(/&[a-z]+;/g, "x").length > 4 ? " btkbig--long" : "") + '">' + a + "</b>" : "") + (b ? '<small class="btkstat">' + b + "</small>" : "") +
        (od ? '<span class="btkod">' + h(od) + "</span>" : "") + "</div>" +
        '<div class="btkbody"><div class="btkband"><div class="btknm">' + (nm[0] ? "<span>" + h(nm[0]) + "</span>" : "") + (nm[1] ? "<b>" + h(nm[1]) + "</b>" : "") + "</div>" +
        (o.side ? o.side : !o.bar && !end ? "" : '<div class="btkbr">' + (o.bar || '<i class="btkgap"></i>') + end + "</div>") + "</div>" +
        o.mid + (o.game ? '<div class="btkgame"><span class="btkdot"></span>' + o.game + "</div>" : "") + (rk ? recHtml(lg, o, rk) : "") + "</div></div>";
    }
    /* a name wider than its seat shrinks to fit: never a third line, never cut */
    function fit(root) {
      if (!root) return;
      /* only a name that is new, changed or was not on show is measured, and
         every measure is read before any is written */
      var els = [].filter.call(root.querySelectorAll(".btknm > *"), function (el) { return el._fit !== el.textContent; });
      els.forEach(function (el) { if (el.style.fontSize) el.style.fontSize = ""; });
      els.map(function (el) {
        var c = el.clientWidth, s = c ? el.scrollWidth : 0;
        if (c) el._fit = el.textContent;
        return s > c + 1 ? Math.max(9, Math.floor(parseFloat(getComputedStyle(el).fontSize) * c / s)) + "px" : "";
      }).forEach(function (f, i) { if (f) els[i].style.fontSize = f; });
    }
    function money(n) { return "$" + (+n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
    /* when a leg's game starts */
    function legKick(lg, map, byEv) {
      var nv = nbLeg(lg), iso = "";
      if (nv) iso = (nbBase(String(nv.g), nv) || {}).kick;
      else {
        var v = legV(lg, map, byEv), row = v && (v.fight ? trkFightRow(v.g) : trkRow(v.g));
        iso = row ? row.g[2] : "";
      }
      return Date.parse(iso || lg.kick || lg.start || "") || 0;
    }
    /* One ticket's card, for MY BETS and for the Bet History alike.
       opt.shut: folded to its header. opt.past: a settled ticket in the
       history -- its legs' answers are the ones it was settled with, so the
       wallet's tracker is not run for it and it has no worth this minute; a
       ticket that neither won nor lost (cashed out, a push) keeps a neutral
       bar and says what it was. Folded there, its legs are not drawn at all
       until it is opened. */
    var ENDS = {}, OUTBY = {};
    /* a folded settled ticket's leg: its picture alone, nothing read for it */
    function picOf(lg, map, byEv) {
      try { var nv = nbLeg(lg), o = nv ? nbRow(lg, nv) : anyRow(lg, map, byEv); /* a past night's NBA club, its game not read: the logo by its own letters */
        var m = nv && !o.img && /^([A-Z]{2,4}) ML$/.exec(String(lg.label || ""));
        return m ? { img: img("https://a.espncdn.com/i/teamlogos/nba/500/" + m[1].toLowerCase() + ".png"), logo: true } : { img: o.img, logo: o.logo }; } catch (e) { return {}; }
    }
    function ticket(bet, bi, map, opt) {
      opt = opt || {};
      var legs = bet.legs || [], byEv = {}, hit = 0, gone = betCashed(bet);
      /* the legs the book gave back: at the bottom, gray, in the ticket's own
         count and in no other (Dec 27, 2026) */
      var voids = bet.voidLegs || [], allVoid = bet.status === "void";
      /* the card's color is its ticket's, the one its tags wear */
      var hue = HUES[(((window.BETNUM || {})[bet.id] || bi + 1) - 1) % HUES.length];
      var lazy = !!(opt.past && opt.shut);
      legs.forEach(function (lg) { var v = map[lg.sel]; if (v && v.fight && lg.ev) byEv[lg.ev] = v.g; });
      /* the wallet's own tracker settles every football and fight leg as
         it draws (TRKST); it is run for that, and its picture left */
      if (!opt.past) try { slipTrack(bet); } catch (e) {}
      var rows = legs.map(function (lg, i) {
        if (lazy) { var s0 = said(lg); if (s0 === "hit") hit += 1; return { i: i, o: Object.assign(picOf(lg, map, byEv), { state: s0 || "pre" }), lg: lg }; }
        var nv = nbLeg(lg), o = nv ? nbRow(lg, nv) : anyRow(lg, map, byEv);
        var st = said(lg) || (!opt.past && !nv && TRKST[lg.sel] ? (TRKST[lg.sel] === "won" ? "hit" : "lost") : "");
        if (st) o.state = st;
        /* a leg the ticket was settled without (it was dead before the leg's
           game was played) has no answer: it is not drawn as still running */
        else if (opt.past && o.state === "live") o.state = "pre";
        /* ruled out before the game: said on the leg, which stays open until
           the game is played without him or the book voids it */
        if (o.state === "pre" && !opt.past && lg.pid && ((OUTBY[String(lg.g)] || {}).m || {})[String(lg.pid)]) { o.out = true; o.pct = null; }
        /* and a settled ticket has no chance left to show */
        if (opt.past || gone) o.pct = null;
        if (o.state === "hit") hit += 1;
        return { i: i, o: o, lg: lg };
      });
      /* the cash-out mark (his words, Dec 26, 2026: "if offered a cash out
         this is worth it. If less just let it ride"): the payout by every
         open leg's chance this minute; only when every open leg has one,
         and gone once a leg has lost. It is said only while the ticket is
         shaky: a leg whose game is on has fallen to seven tenths or less of
         the chance its price gave it. Before the games, or with every leg
         on track, there is nothing to cash out for and it is not drawn */
      var shaky = rows.some(function (x) {
        var p0 = x.o.state === "live" && x.o.pct != null ? priceP(x.lg.odds, 1.05) : null;
        return p0 != null && x.o.pct / 100 <= 0.7 * p0;
      });
      var worth = +bet.topay || 0, known = worth > 0 && !opt.past && !gone;
      rows.forEach(function (x) {
        if (x.o.state === "hit") return;
        if (x.o.state === "lost") known = false;
        else if (x.o.val != null) worth *= x.o.val;
        else if (x.o.pct == null) known = false;
        else worth *= x.o.pct / 100;
      });
      /* the whole ticket's answer: red the moment a leg is lost, green
         when it is paid or every leg is in, its own color till then */
      var end = rows.some(function (x) { return x.o.state === "lost"; }) ? "l" : legs.length && hit === legs.length ? "w" : betEnd(bet);
      var other = (opt.past || gone || allVoid) && !/^(won|lost|open)$/.test(String(bet.status || "")) ? String(bet.status || "").replace(/[_-]+/g, " ") : "";
      if (opt.past) end = bet.status === "won" ? "w" : bet.status === "lost" ? "l" : "";
      if (gone || allVoid) end = "c";
      ENDS[String(bet.id || "n" + bi)] = end;
      if (other) hue = "#8e8e93";
      else if (end) hue = end === "w" ? "#17c257" : "#e2564d";
      /* the legs run in the order their games start (his words, Dec 26,
         2026: "Sort by date time"); a leg that hit sinks to the bottom, and
         legs of one game, or with no time known, keep the slip's order */
      if (!lazy) rows.forEach(function (x) { x.t = legKick(x.lg, map, byEv); });
      voids.forEach(function (lg, i) {
        if (lazy) { rows.push({ i: legs.length + i, lg: lg, t: 0, o: Object.assign(picOf(lg, map, byEv), { state: "void" }) }); return; }
        var nv = nbLeg(lg), o = nv ? nbRow(lg, nv) : anyRow(lg, map, byEv);
        rows.push({ i: legs.length + i, lg: lg, t: 0, o: Object.assign(o, { state: "void", bar: "", side: "", mid: "", cnt: "", pct: null, wait: false }) });
      });
      rows.sort(function (a, b) { return ((a.o.state === "void") - (b.o.state === "void")) || ((a.o.state === "hit") - (b.o.state === "hit")) || ((a.t || Infinity) === (b.t || Infinity) ? 0 : (a.t || Infinity) - (b.t || Infinity)) || a.i - b.i; });
      var odds = odds1(bet.odds || ""), fid = String(bet.id || "n" + bi), shut = !!opt.shut;
      /* folded, a ticket is one line and its legs' pictures (his words, Dec
         27, 2026: "so at a glance I can see the 6/10", "In one line. The
         images below it"): what hit first, then lost, playing, still to
         start, and void last. Not started is in full color; void is black
         and white with the word on it, so the two are never mistaken */
      var paid = gone || allVoid ? (bet.returned != null && isFinite(+bet.returned) ? money(+bet.returned) : "\u2014") : +bet.topay ? money(bet.topay) : "\u2014";
      var RK = { hit: 0, lost: 1, live: 2, pre: 3, void: 4 };
      var faces = rows.slice().sort(function (a, b) { return RK[a.o.state] - RK[b.o.state] || ((a.t || Infinity) === (b.t || Infinity) ? 0 : (a.t || Infinity) - (b.t || Infinity)) || a.i - b.i; }).map(function (x) {
        var s1 = x.o.state;
        return '<span data-mk="f|' + h(x.lg.sel || x.lg.label || "") + '" class="btkf btkf--' + s1 + (x.o.logo ? " btkf--logo" : "") + '">' +
          (x.o.img || "<em>" + h(String(x.lg.label || "").slice(0, 3)) + "</em>") + (s1 === "hit" ? CHK : s1 === "lost" ? XMK : s1 === "void" ? "<u>VOID</u>" : "") + "</span>";
      }).join("");
      var foldBtn = '<button class="btkfold" type="button" data-fold="' + h(fid) + '" aria-expanded="' + (shut ? "false" : "true") + '" aria-label="' + (shut ? "Show legs" : "Hide legs") + '">' + CHEV + "</button>";
      var one = '<div class="btkone"><div><small>LEG</small><b>' + (legs.length + voids.length) + "</b></div>" +
        (+bet.wager || opt.past ? "<div><small>WAGER</small><b>" + (+bet.wager ? money(bet.wager) : "\u2014") + "</b></div><div><small>" + (gone ? "CASHED OUT" : allVoid ? "RETURNED" : "PAYOUT") + "</small><b>" + paid + "</b></div>" : "") +
        "<div><small>HIT</small><b>" + hit + "/" + legs.length + "</b></div>" + (odds ? "<div><small>ODDS</small><b>" + h(odds) + "</b></div>" : "") + foldBtn + '</div><div class="btkfaces">' + faces + "</div>";
      return '<section data-mk="' + h(fid) + '" class="btkcard' + (shut ? " btkcard--fold" : "") + '" style="--c:' + hue + '">' + one + /* open or folded, the one line is the same; open, the legs take the
           pictures' place, and what a cash out is worth has a line of its own
           (Dec 27, 2026: "The layout needs to be the same") */
        (known && shaky && hit < legs.length ? '<div class="btkcash"><small>CASH OUT</small><b>' + money(worth) + "+</b></div>" : "") +
        '<div class="btklegs">' + (lazy ? "" : rows.map(function (x) { return rowHtml(x.lg, x.o, fid); }).join("")) + "</div></section>";
    }
    /* ---- the filters over both sheets (Dec 27, 2026: "Let's add these
       filters to the bet slip and then here", "Then an all too") ----
       One strip, one rule: a ticket is open until it is settled, live while
       a game of one of its unsettled legs is on, and settled is won, lost,
       cashed out or void. MY BETS opens on what is open, or on all when
       nothing is; Bet History opens on all. The count rides on open and
       live only. */
    var TABS = [["all", "All"], ["open", "Open"], ["live", "Live"], ["settled", "Settled"], ["won", "Won"], ["cash", "Cashed Out"], ["lost", "Lost"]];
    var TAB = { my: "", hist: "all" };
    function isLive(bet, map) {
      var byEv = {};
      (bet.legs || []).forEach(function (lg) { var v = map[lg.sel]; if (v && v.fight && lg.ev) byEv[lg.ev] = v.g; });
      return (bet.legs || []).some(function (lg) {
        if (said(lg) || TRKST[lg.sel] === "won" || TRKST[lg.sel] === "lost") return false;
        var nv = nbLeg(lg);
        try { return (nv ? nbRow(lg, nv) : anyRow(lg, map, byEv)).state === "live"; } catch (e) { return false; }
      });
    }
    function inTab(bet, k, map) {
      if (k === "all") return true;
      var e = betEnd(bet), op = !e && (!bet.status || bet.status === "open");
      return k === "open" ? op : k === "live" ? op && isLive(bet, map) : k === "settled" ? !op : k === "won" ? e === "w" : k === "cash" ? e === "c" : e === "l";
    }
    function tabsDraw(root, key, list, map) {
      var bar = root.querySelector(".btktabs");
      if (!bar) return;
      var n = { open: 0, live: 0 };
      list.forEach(function (b) { if (inTab(b, "open", map)) { n.open += 1; if (inTab(b, "live", map)) n.live += 1; } });
      putHTML(bar, TABS.map(function (t) {
        return '<button type="button" class="mtab" role="tab" data-btab="' + t[0] + '" aria-selected="' + (TAB[key] === t[0] ? "true" : "false") + '">' + t[1] + (n[t[0]] ? "<i>" + n[t[0]] + "</i>" : "") + "</button>";
      }).join(""));
    }
    function tabTap(e, key, root) {
      var b = e.target.closest && e.target.closest("[data-btab]");
      if (!b) return false;
      TAB[key] = b.dataset.btab;
      root.querySelector(".sheet__scroll").scrollTop = 0;
      drawNow(); beat();
      b.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
      return true;
    }
    var TABBAR = '<div class="mtabs btktabs" role="tablist"></div>';
    window._btkTab = function (k) { TAB.my = k; drawNow(); };
    function html() {
      var map = legMap();
      var shown = btkShownBets();
      if (!TAB.my && DKB) TAB.my = shown.some(function (b) { return inTab(b, "open", map); }) ? "open" : "all";
      tabsDraw(dlg, "my", shown, map);
      shown = shown.filter(function (b) { return inTab(b, TAB.my || "all", map); });
      if (!shown.length) return '<p class="btknone">No bets</p>';
      /* sorted by the answer each card is drawn with, not by the copy of the
         bets this phone last fetched: a ticket turned red on its box score
         and sat over a live one until the settled copy came (Dec 26, 2026) */
      return shown.map(function (bet, bi) {
        var t = ticket(bet, bi, map, { shut: !!FOLD[String(bet.id || "n" + bi)] });
        return { t: t, r: { w: 1, c: 2, l: 3 }[ENDS[String(bet.id || "n" + bi)]] || 0, i: bi };
      }).sort(function (a, b) { return a.r - b.r || a.i - b.i; }).map(function (x) { return x.t; }).join("");
    }
    /* ---- Bet History (Dec 25, 2026: "Under Sportsbook. Add a bet history
       ... Select range") ----
       Every settled ticket the site keeps, newest first under the day it was
       placed on (betDay: a day turns at 6 a.m. Eastern), each the tracker's
       own card, folded until it is tapped. The range is kept on the device:
       the last 24 hours by the clock; 7 and 30 days as that many of the
       board's days, today among them; or all of them. Over the list, the
       range's own count: won and lost, and the money wagered and returned --
       the money only when every ticket in the range carries both its wager
       and its payout, never a guess for one that does not. An open ticket
       is MY BETS', not history. */
    var RANGES = [["24h", "Last 24 Hours"], ["7", "Last 7 Days"], ["30", "Last 30 Days"], ["all", "All"]];
    var HRKEY = "arena.bhrange", HR = "7", HOPEN = {}, hdlg = null, hlast = "";
    try { var hr0 = localStorage.getItem(HRKEY); if (RANGES.some(function (r) { return r[0] === hr0; })) HR = hr0; } catch (e) {}
    var DOWN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5.5 9l6.5 6.5L18.5 9" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    function dayN(bet) { var p = betDay(bet).split("/"); return Date.UTC(+p[2], +p[0] - 1, +p[1]) / 86400000; }
    function histBets() {
      var now = Date.now(), today = dayN(null);
      return ((DKB && DKB.bets) || []).filter(function (b) {
        var t = Date.parse(b.placed);
        if (isNaN(t)) return false;
        if (HR === "all") return true;
        if (HR === "24h") return now - t <= 86400000;
        return today - dayN(b) < +HR;
      }).sort(function (x, y) { return Date.parse(y.placed) - Date.parse(x.placed); });
    }
    function histHtml() {
      var name = RANGES.filter(function (r) { return r[0] === HR; })[0][1];
      var out = '<button class="bhrange" type="button" aria-haspopup="true"><b>' + name + DOWN + "</b><small>DATE RANGE</small></button>";
      var map = legMap(), list = histBets();
      tabsDraw(hdlg, "hist", list, map);
      list = list.filter(function (b) { return inTab(b, TAB.hist, map); });
      if (!list.length) return out + '<p class="btknone">No bets</p>';
      /* WON is what the won tickets made over their wagers, LOST the wagers
         that went, and the difference is one less the other. A ticket with
         no amount saved counts in the record and adds no money. A ticket
         cashed out is in neither count: what it came back short of its
         wager is in LOST's money (over it, in WON's), so the difference
         stays exact. */
      var won = 0, lost = 0, up = 0, down = 0, bare = 0;
      list.forEach(function (b) {
        var w = +b.wager || 0, p = +b.topay || 0;
        if (b.status === "won") { won += 1; if (w && p) up += p - w; else bare += 1; }
        else if (b.status === "lost") { lost += 1; if (w) down += w; else bare += 1; }
        else if (betCashed(b)) {
          var back = b.returned != null && isFinite(+b.returned) ? +b.returned : null;
          if (w && back != null) { if (back >= w) up += back - w; else down += w - back; } else bare += 1;
        }
      });
      var net = Math.round((up - down) * 100) / 100, sg = function (n) { return (n > 0 ? "+" : n < 0 ? "\u2212" : "") + money(Math.abs(n)); };
      /* nothing open has won or lost yet: no totals over it */
      if (TAB.hist !== "open" && TAB.hist !== "live") out += '<div class="bhtot" data-n="' + list.length + '" data-bare="' + bare + '">' +
        '<div class="w"><small>WON</small><span><b>' + won + "</b><em>" + sg(up) + "</em></span></div>" +
        '<div class="l"><small>LOST</small><span><b>' + lost + "</b><em>" + sg(-down) + "</em></span></div>" +
        '<div class="d ' + (net > 0 ? "w" : net < 0 ? "l" : "") + '"><small>DIFFERENCE</small><b>' + sg(net) + "</b></div></div>";
      var day = "", yr = betDay(null).split("/")[2];
      list.forEach(function (bet, bi) {
        var d = betDay(bet);
        if (d !== day) {
          day = d;
          var t = new Date(Date.parse(bet.placed) - 6 * 3600000);
          out += '<h3 class="bhday">' + h(t.toLocaleDateString("en-US", { weekday: "short", timeZone: "America/New_York" }).toUpperCase() + " " +
            t.toLocaleDateString("en-US", d.split("/")[2] === yr ? { month: "numeric", day: "numeric", timeZone: "America/New_York" } : { month: "numeric", day: "numeric", year: "2-digit", timeZone: "America/New_York" })) + "</h3>";
        }
        out += ticket(bet, bi, map, { past: !inTab(bet, "open", map), shut: !HOPEN[String(bet.id || "n" + bi)] });
      });
      return out;
    }
    /* What changed is changed in place (putHTML): a clock, a count, a bar.
       It used to write the whole sheet again, every picture with it, each
       time any live game's clock ticked, so it flashed, the scroll caught
       and a tap on the arrow could land on a node already gone (Dec 27,
       2026: "Why is it loading all over again and again"). Many answers at
       once are one draw, and none is made under a finger or a scroll. */
    var drawT = null, drawAt = 0, HANDS = 0;
    ["touchstart", "touchmove", "scroll", "wheel"].forEach(function (k) {
      document.addEventListener(k, function () { if ((dlg && dlg.open) || (hdlg && hdlg.open)) HANDS = Date.now(); }, { capture: true, passive: true });
    });
    function draw() {
      if (drawT || !((dlg && dlg.open) || (hdlg && hdlg.open))) return;
      drawT = setTimeout(function go() {
        drawT = null;
        if (Date.now() - HANDS < 350 && Date.now() - drawAt < 4000) { drawT = setTimeout(go, 200); return; }
        drawNow();
      }, Math.max(0, 500 - (Date.now() - drawAt)));
    }
    function drawNow() {
      clearTimeout(drawT); drawT = null; drawAt = Date.now();
      if (dlg && dlg.open) {
        var out = html();
        if (out !== last) { last = out; putHTML(dlg.querySelector(".btk"), out); fit(dlg); }
      }
      if (hdlg && hdlg.open) {
        var out2 = histHtml();
        if (out2 !== hlast) { hlast = out2; putHTML(hdlg.querySelector(".btk"), out2); fit(hdlg); }
      }
    }
    /* who ESPN lists out for a game still to start, by id: asked of its own
       summary, once in ten minutes while a ticket on the game is up */
    function outRead(lg, nba) {
      var gid = String(lg.g || ""), had = OUTBY[gid], row = nba ? null : trkRow(gid);
      if (!gid || !lg.pid || (!nba && !row) || (had && Date.now() - had.at < 600000)) return;
      OUTBY[gid] = { at: Date.now(), m: (had || {}).m || {} };
      fetch("https://site.api.espn.com/apis/site/v2/sports/" + (nba ? "basketball/nba" : "football/" + row.lg) + "/summary?event=" + gid, { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) {
          if (!j) return;
          var m = {};
          (j.injuries || []).forEach(function (t) { (t.injuries || []).forEach(function (i) { if (/^(out|injured reserve)$/i.test(String(i.status || ""))) m[String((i.athlete || {}).id || "")] = 1; }); });
          OUTBY[gid].m = m;
          draw();
        }).catch(function () {});
    }
    /* a settled ticket's games, read once each: the NBA's off ESPN's summary
       (nbRead), a football game's off its settled file (gameFeed asks
       final/<id>.json first), a bout's off its night (fightPull). Asked
       three times at most, and never again once it reads final. */
    var PASTASK = {};
    function pastAsk(k) {
      var a = PASTASK[k] = PASTASK[k] || { n: 0, at: 0 };
      if (a.n >= 3 || Date.now() - a.at < 20000) return false;
      a.n += 1; a.at = Date.now();
      return true;
    }
    function fullRead(lg, v, map, byEv) {
      if (!v || v.fight) return false;
      var gid = String(v.g), row = trkRow(gid), r = TRKD[gid];
      /* the settled file keeps the passers' lines and the defense's, not
         every runner and receiver, nor a play's last words: a leg on a man it
         does not hold, or with no count by quarter (noq), asks
         ESPN's own summary for the game, once */
      if (row && r && r.state === "post" && !r.full && ((v.k === "prop" && !(dstLeg(lg, r) || marginLeg(lg) || fbHalves(lg) || (gameLeg(lg, r) || {}).sure || (vsLeg(lg, r) ? vsLeg(lg, r).a.v != null && vsLeg(lg, r).b.v != null : propMan(r, propParse(lg).who, lg.pid)))) || anyRow(lg, map, byEv).noq) && pastAsk("w" + gid)) {
        fetch(espnUrl("https://site.web.api.espn.com/apis/site/v2/sports/football/" + (row.lg === "college-football" ? "college-football" : "nfl") + "/summary?event=" + gid))
          .then(function (x) { return x.ok ? x.json() : null; })
          .then(function (d) {
            if (!d || !d.boxscore) return;
            var x = trkRead(d);
            if (x.state !== "post") return;
            x.at = Date.now(); x.full = 1; TRKD[gid] = x;
            draw();
          }).catch(function () {});
        return true;
      }
      return false;
    }
    /* asked as soon as the settled file is in, not a beat later */
    function fullLegs(gid, bets, map, byEv) {
      bets.forEach(function (bet) {
        (bet.legs || []).forEach(function (lg) {
          var v = nbLeg(lg) ? null : legV(lg, map, byEv);
          if (v && String(v.g) === String(gid)) fullRead(lg, v, map, byEv);
        });
      });
    }
    window._btkFull = function (gid) { if (BTKON) fullLegs(gid, btkOpenBets(), legMap(), {}); };
    function pastRead(bet, map) {
      var byEv = {};
      (bet.legs || []).forEach(function (lg) { var v = map[lg.sel]; if (v && v.fight && lg.ev) byEv[lg.ev] = v.g; });
      (bet.legs || []).forEach(function (lg) {
        var nv = nbLeg(lg);
        if (nv) { nbRead(nv.g, nv); return; }
        var v = legV(lg, map, byEv);
        if (!v) return;
        if (v.fight) {
          var fr = trkFightRow(v.g), r0 = TRKD["f" + v.g];
          if (fr && !(r0 && r0.state === "post") && Date.parse(fr.g[2]) < Date.now() && pastAsk("f" + v.g)) fightPull(fr.g);
          return;
        }
        var gid = String(v.g), row = trkRow(gid), r = TRKD[gid];
        if (fullRead(lg, v, map, byEv)) return;
        if (!row || (r && r.state === "post") || !(Date.parse(row.g[2]) < Date.now()) || !pastAsk(gid)) return;
        gameFeed(gid, row.lg).then(function (d) {
          TRKD[gid] = trkRead(typeof dkPatch === "function" ? dkPatch(gid, d) : d);
          TRKD[gid].at = Date.now();
          fullLegs(gid, [bet], map, byEv);
          draw();
        }).catch(function () {});
      });
    }
    /* every game an open slip rides, read again: the NBA's off ESPN's
       summary here, the rest by the wallet's own reader (trkPull); and the
       games of each settled ticket whose legs are showing, in either sheet */
    /* the bets as the site keeps them now: read when a sheet opens, once a
       minute while one is up, and when the board comes back to the front.
       They were read once a page load, so a phone left open kept a cashed
       out ticket running and a settled one on top (Dec 26, 2026) */
    function betsFresh(age) { if (Date.now() - DKB_T > age) dkPull().then(draw); }
    function beat() {
      var my = !!(dlg && dlg.open), hi = !!(hdlg && hdlg.open);
      if ((!my && !hi) || document.visibilityState !== "visible") return;
      betsFresh(60000);
      var past = [];
      if (my || hi) {
        lpLoad();
        var LK = legMap();
        btkOpenBets().forEach(function (bet) {
          (bet.legs || []).forEach(function (lg) {
            var v = nbLeg(lg);
            if (v) nbRead(v.g, v);
            else fullRead(lg, legV(lg, LK, {}), LK, {});
            if (legKick(lg, LK, {}) > Date.now()) outRead(lg, !!v);
          });
        });
        try { trkPull(); } catch (e) {}
        if (my) btkShownBets().forEach(function (bet, bi) { if (bet.status !== "open" && !FOLD[String(bet.id || "n" + bi)]) past.push(bet); });
      }
      if (hi) histBets().forEach(function (bet, bi) { if (bet.status !== "open" && HOPEN[String(bet.id || "n" + bi)]) past.push(bet); });
      if (past.length) { var map = legMap(); past.forEach(function (bet) { pastRead(bet, map); }); }
    }
    var BACK = '<button class="sheet__x" type="button" data-shut aria-label="Back"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">' +
      '<path d="M14.5 5.5L8 12l6.5 6.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>';
    function tick() {
      clearInterval(timer); timer = null;
      if ((dlg && dlg.open) || (hdlg && hdlg.open)) timer = setInterval(beat, 25000);
    }
    /* the fold arrow of a ticket, in either sheet: kept(id, shut) remembers it */
    function foldTap(e, root, isShut, keep) {
      var c = e.target.closest && e.target.closest(".btkrec");
      if (c) {
        e.stopPropagation();
        var k = c.dataset.rec, on = !RECOPEN[k], box = c.closest(".btkleg").querySelector(".btksaid");
        if (on) RECOPEN[k] = 1; else delete RECOPEN[k];
        c.setAttribute("aria-expanded", on ? "true" : "false");
        if (box) box.hidden = !on;
        return true;
      }
      var f = e.target.closest && e.target.closest(".btkfold");
      if (!f) return false;
      e.stopPropagation();
      var id = f.dataset.fold, shut = !isShut(id);
      keep(id, shut);
      f.closest(".btkcard").classList.toggle("btkcard--fold", shut);
      f.setAttribute("aria-expanded", shut ? "false" : "true");
      f.setAttribute("aria-label", shut ? "Show legs" : "Hide legs");
      if (!shut) fit(root);
      return true;
    }
    /* a man's face held on a ticket opens his page, as on the game cards
       (Dec 30, 2026): the picture already carries his league and his id, and
       a club's logo its own, which opens the club's. A game's two logos are
       no one club's */
    (function () {
      var T = null, X = 0, Y = 0, mute = 0, FACE = /\/?(?:face|headshots)\/(nba|nfl|college-football|mma)\/(?:players\/full\/)?(\d+)\.png/;
      var CLUB = /logos\/(nfl|nba|ncaa)\/(?:500\/)?(?:scoreboard\/)?([a-z0-9]+)\.png/i;
      var LG = { nba: "nba", nfl: "nfl", "college-football": "cfb", mma: "ufc" };
      var spec = function (t) {
        var box = t && t.closest && t.closest(".btkface, .btkf");
        if (!box || !box.closest(".btkcard") || t.closest("button")) return null;
        var im = box.querySelector(".btkduo") ? null : box.querySelector("img"), src = im && im.getAttribute("src") || "", m = FACE.exec(src);
        if (m) return { k: "p", lg: LG[m[1]], id: m[2] };
        m = CLUB.exec(src);
        return m ? { k: "t", lg: m[1].toLowerCase() === "ncaa" ? "cfb" : m[1].toLowerCase(), key: m[2] } : null;
      };
      var drop = function () { clearTimeout(T); T = null; };
      document.addEventListener("pointerdown", function (e) {
        drop();
        var s = e.isPrimary !== false && !e.button && spec(e.target);
        if (!s || !window._favOpen) return;
        X = e.clientX; Y = e.clientY;
        T = setTimeout(function () { T = null; mute = Date.now() + 900; if (s.k === "t") window._favClub(s.lg, s.key); else window._favOpen(s); }, 350);
      });
      document.addEventListener("pointermove", function (e) { if (T && Math.hypot(e.clientX - X, e.clientY - Y) > 8) drop(); });
      ["pointerup", "pointercancel"].forEach(function (ev) { document.addEventListener(ev, drop); });
      document.addEventListener("scroll", drop, true);
      document.addEventListener("contextmenu", function (e) { if (spec(e.target)) e.preventDefault(); });
      /* the lift that ends the hold is not a tap on anything */
      document.addEventListener("click", function (e) { if (Date.now() < mute) { mute = 0; e.preventDefault(); e.stopPropagation(); } }, true);
    })();
    function show() {
      if (!dlg) {
        dlg = document.createElement("dialog");
        dlg.className = "sheet gsheet btksheet";
        dlg.innerHTML = '<div class="sheet__head sheet__head--add">' + BACK +
          '<h2 class="sheet__title">My Bets</h2><button class="abadd" type="button" data-abadd>' +
          '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round"/></svg>ADD BET</button></div>' +
          TABBAR + '<div class="sheet__scroll"><div class="btk"></div></div><div class="abpick" hidden><div class="bhscrim" data-abx></div><div class="abpanel"></div></div>';
        document.body.appendChild(dlg);
        /* the alerts' bell and its switches live here: the wallet button that
           held them is off the board (Dec 27, 2026: "How do I turn it on") */
        var bell = document.getElementById("cashbell"), aset = document.getElementById("alertset"), add = dlg.querySelector(".abadd");
        if (bell && aset) {
          var rt = document.createElement("div"); rt.className = "abright";
          add.parentNode.insertBefore(rt, add); rt.appendChild(bell); rt.appendChild(add);
          dlg.querySelector(".sheet__scroll").insertBefore(aset, dlg.querySelector(".btk"));
          bell.addEventListener("click", function () { dlg.querySelector(".sheet__scroll").scrollTop = 0; });
        }
        dlg.addEventListener("close", function () { BTKON = false; if (aset) aset.hidden = true; addShut(); tick(); });
        dlg.addEventListener("change", function (e) { if (e.target.matches && e.target.matches(".abfile")) addFiles(e.target.files); });
        ["input", "paste"].forEach(function (k) {
          dlg.addEventListener(k, function (e) { if (e.target.matches && e.target.matches(".ablink")) { var el = e.target; setTimeout(function () { addLink(el.value); }, 50); } });
        });
        dlg.addEventListener("click", function (e) {
          var t = e.target, c = function (q) { return t.closest && t.closest(q); };
          if (tabTap(e, "my", dlg)) return;
          if (c("[data-abadd]")) { addOpen(); return; }
          if (c("[data-abx]")) { addShut(); return; }
          if (c("[data-abgo]")) { addGo(c("[data-abgo]")); return; }
          if (c("[data-abrm], [data-abmore], [data-abbk], [data-abpk], [data-abmk], [data-abst], [data-abok]")) { addTap(c); return; }
          if (c(".abpick")) return;
          foldTap(e, dlg, function (id) { return !!FOLD[id]; }, function (id, shut) {
            if (shut) FOLD[id] = 1; else delete FOLD[id];
            try { localStorage.setItem(FOLDKEY, JSON.stringify(FOLD)); } catch (e2) {}
            if (!shut) beat();
          });
        });
      }
      if (dlg.open) return;
      BTKON = true; last = ""; TAB.my = "";
      window.openSheet(dlg);
      betsFresh(3000);
      drawNow(); beat();
      tick();
    }
    /* ---- ADD BET (Dec 26, 2026: "upload screenshot of bet slip") ----
       A screenshot of a placed bet -- more than one for a slip that runs
       past a screen -- is shrunk here and read by the site (slip.js, held:
       nothing is written); the run on GitHub ties each leg to its game the
       way every bet's legs are tied and answers with the bet as it would be
       kept. That is what the check panel shows, a dash for anything the
       slip does not show, and only ADD BET puts it on the board (/bets). A
       bet already there is never added twice. A DraftKings link goes down
       the wallet's own path (linkGo). */
    var ABX = '<button type="button" data-abx aria-label="Close"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg></button>';
    var ABPIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="M4 18l5.5-5.5 3.5 3.5 3-3L21 17.5"/></svg>';
    var ABLK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M10 14a4 4 0 005.7 0l3.2-3.2a4 4 0 00-5.7-5.7L12 6.3M14 10a4 4 0 00-5.7 0l-3.2 3.2a4 4 0 005.7 5.7l1.2-1.2"/></svg>';
    var ADDN = 0, ADDQ = [];
    function addPut(html) {
      var p = dlg.querySelector(".abpick");
      p.querySelector(".abpanel").innerHTML = html;
      p.hidden = false;
    }
    function addShut() {
      ADDN += 1; ADDQ = []; PK = null;
      var p = dlg && dlg.querySelector(".abpick");
      if (p) { p.hidden = true; p.querySelector(".abpanel").innerHTML = ""; }
    }
    function addPick(say) {
      ADDN += 1; ADDQ = [];
      addPut('<div class="abhd"><b>Add Bet</b>' + ABX + "</div>" + (say ? '<p class="absay">' + h(say) + "</p>" : "") +
        '<label class="abrow">' + ABPIC + '<span>Choose screenshot</span><input class="abfile" type="file" accept="image/*" multiple hidden></label>' +
        '<label class="abrow abrow--link">' + ABLK + '<input class="ablink" type="url" inputmode="url" autocomplete="off" autocorrect="off" autocapitalize="off" spellcheck="false" placeholder="Paste DraftKings link" aria-label="Paste DraftKings link"></label>');
    }
    function addWait() {
      addPut('<div class="abhd"><b>Add Bet</b>' + ABX + '</div><div class="abwait" role="status" aria-label="Reading"><i></i><i></i><i></i></div>');
    }
    /* The slip is read on the phone (Dec 26, 2026: "we want it free and
       easy"): the reader (lib/ocr) and the parser (slipread.js) are fetched
       the first time he picks a screenshot and kept by the browser after.
       The pictures never leave the phone; only the reading goes to be tied. */
    var OCRJS = null;
    function addTool(src) {
      return new Promise(function (ok, no) {
        var el = document.createElement("script");
        el.src = src; el.onload = ok; el.onerror = function () { el.remove(); no(new Error(src)); };
        document.head.appendChild(el);
      });
    }
    /* the site's build at this moment, off the network and never the page's own */
    function addStamp() {
      var slow = new Promise(function (ok) { setTimeout(function () { ok(""); }, 4000); });
      return Promise.race([slow, fetch("build.txt?t=" + Date.now(), { cache: "no-store" }).then(function (r) { return r.ok ? r.text() : ""; })
        .then(function (t) { t = String(t || "").trim().split(/\s+/)[0] || ""; return /^\d{14}$/.test(t) ? t : ""; }).catch(function () { return ""; })]);
    }
    /* the parser is fetched again for every pick, by the site's build of
       that moment: an app left open for hours read the first slip of the
       night with the parser it had loaded before a fix (Dec 26, 2026) */
    var PARSER = null;
    function addTools() {
      return addStamp().then(function (v) {
        var jobs = [window.Tesseract ? 0 : addTool("lib/ocr/tesseract.min.js")];
        if (!window.SlipRead || PARSER === null || !PARSER || (v && v !== PARSER)) jobs.push(addTool("slipread.js?b=" + (v || Date.now())).then(function () { PARSER = v; }));
        return Promise.all(jobs);
      });
    }
    /* Add Bet opens on the site's newest code: where the page is an older
       build, it is taken first and Add Bet opened again on it, before any
       picture is picked */
    function addOpen() {
      addWait();
      var n = ADDN;
      addStamp().then(function (v) {
        if (n !== ADDN) return;
        var tried = "";
        try { tried = sessionStorage.getItem("arena.tried") || ""; } catch (e) {}
        if (v && /^\d{14}$/.test(BUILT) && v !== BUILT && tried !== v) {
          try { sessionStorage.setItem("arena.addbet", "1"); sessionStorage.setItem("arena.quiet", "1"); } catch (e) {}
          freshPage(v); return;
        }
        addPick("");
      });
    }
    window._addStamp = function () { return { page: BUILT, parser: PARSER }; };
    /* A screenshot as the reader should see it: the round player photos and
       club badges down the left of a placed card and the round share button
       that floats over its last lines are painted out (they read as stray
       letters and hid a market, Dec 26, 2026), and the faint grey lines are
       brought up. Layout only: nothing is cut off the slip's own text. */
    function addClean(file) {
      return new Promise(function (ok) {
        var url = URL.createObjectURL(file), im = new Image();
        var raw = function () { URL.revokeObjectURL(url); ok(file); };
        im.onerror = raw;
        im.onload = function () {
          try {
            /* a picture the phone handed over smaller than the screen it
               was taken on is brought back up to a phone's width: at half
               size the reader lost eight legs of twelve (Dec 26, 2026) */
            var NW = im.naturalWidth, NH = im.naturalHeight, UP = NW && NW < 1100 ? 1290 / NW : 1;
            var W = Math.round(NW * UP), H = Math.round(NH * UP), cv = document.createElement("canvas");
            cv.width = W; cv.height = H;
            var cx = cv.getContext("2d", { willReadFrequently: true });
            cx.imageSmoothingQuality = "high";
            cx.drawImage(im, 0, 0, NW, NH, 0, 0, W, H);
            var id = cx.getImageData(0, 0, W, H), d = id.data, pt = W >= 1080 ? 3 : 2;
            var lum = function (x, y) { var i = (y * W + x) * 4; return (d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000; };
            /* a row from one pixel's colour to another's */
            var fill = function (y, xa, xb, xl, xr) {
              var l = (y * W + Math.max(0, xl)) * 4, r = (y * W + Math.min(W - 1, xr)) * 4, n = xb - xa, x, k, t;
              for (x = xa; x < xb; x++) { t = (x - xa) / n; for (k = 0; k < 3; k++) d[(y * W + x) * 4 + k] = d[l + k] + (d[r + k] - d[l + k]) * t; }
            };
            var x, y, e;
            /* the share button: a white disc in the middle of the lower half */
            var x0 = Math.floor(W * 0.35), x1 = Math.floor(W * 0.65), ya = -1, yb = -1;
            for (y = H >> 1; y < H; y++) {
              var best = 0, cur = 0, all = 0;
              for (x = x0; x < x1; x++) { if (lum(x, y) > 235) { cur++; all++; if (cur > best) best = cur; } else cur = 0; }
              if (best > 35 * pt && all < 75 * pt) { if (ya < 0) ya = y; yb = y; }
            }
            if (ya >= 0 && yb - ya > 35 * pt && yb - ya < 90 * pt) {
              var cy = (ya + yb) >> 1, rad = Math.floor((yb - ya) / 2 * 1.42) + 4, fx = -1, lx = -1;
              for (x = x0; x < x1; x++) if (lum(x, cy) > 235) { if (fx < 0) fx = x; lx = x; }
              var mx = (fx + lx) >> 1;
              if (fx >= 0 && mx - rad - 6 >= 0 && mx + rad + 6 < W)
                for (y = Math.max(0, cy - rad); y <= Math.min(H - 1, cy + rad); y++) fill(y, mx - rad, mx + rad + 1, mx - rad - 6, mx + rad + 6);
            }
            /* the photos: a paler disc at the card's left edge, its rim 30 points in */
            var ref = 19 * pt, ca = 30 * pt, cb = 32 * pt, xa = 24 * pt, xb = Math.round(77.4 * pt), r2 = Math.round(24.7 * pt);
            var hit = function (yy) {
              var b = lum(ref, yy);
              for (var q = ca; q < cb; q++) { var df = lum(q, yy) - b; if (df <= 10 || df >= 34) return false; }
              return true;
            };
            if (xb + 2 < W) for (y = 0; y < H; y++) {
              if (!hit(y)) continue;
              for (e = y; e < H && hit(e); e++) {}
              if (e - y >= 13 * pt && e - y <= 33 * pt) {
                var c = (y + e) >> 1;
                for (var yy = Math.max(0, c - r2); yy < Math.min(H, c + r2); yy++) fill(yy, xa, xb, ref, xb + 2);
              }
              y = e;
            }
            /* the faint lines (the bet id, a half-faded row) brought up */
            var hist = new Uint32Array(256), cnt = 0, i;
            for (i = 0; i < d.length; i += 28) { hist[Math.round((d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000)]++; cnt++; }
            var acc = 0, bg = 0;
            for (i = 0; i < 256; i++) { acc += hist[i]; if (acc * 2 >= cnt) { bg = i; break; } }
            if (bg < 128) {
              var lo = bg * 0.8, hi = Math.max(170, lo + 60), kk = 255 / (hi - lo), lut = new Uint8ClampedArray(256);
              for (i = 0; i < 256; i++) lut[i] = (i - lo) * kk;
              for (i = 0; i < d.length; i += 4) { d[i] = lut[d[i]]; d[i + 1] = lut[d[i + 1]]; d[i + 2] = lut[d[i + 2]]; }
            }
            cx.putImageData(id, 0, 0);
            cv.toBlob(function (b) { URL.revokeObjectURL(url); ok(b || file); }, "image/png");
          } catch (err) { raw(); }
        };
        im.src = url;
      });
    }
    window._slipClean = addClean;
    function addRead(list) {
      var at = new URL("lib/ocr/", location.href).href, texts = [], w = null;
      return addTools().then(function () {
        return window.Tesseract.createWorker("eng", 1, { workerPath: at + "worker.min.js", corePath: at.slice(0, -1), langPath: at.slice(0, -1), gzip: true, workerBlobURL: false });
      }).then(function (worker) {
        w = worker;
        return list.reduce(function (p, f) {
          return p.then(function () { return addClean(f); }).then(function (pic) { return w.recognize(pic); }).then(function (r) { texts.push((r && r.data && r.data.text) || ""); });
        }, Promise.resolve());
      }).then(function () {
        var rd = window.SlipRead.parse(texts);
        var short = function (b) { return !b.unplaced && (!b.odds || !b.wager || !b.topay); };
        if (!rd.bets.some(short)) return rd;
        /* a placed slip whose price, wager or payout did not come off: the
           top of each picture is read once more at twice the size, and only
           those three numbers are taken from it */
        var tops = [];
        return list.reduce(function (p, f) {
          return p.then(function () { return addTop(f); }).then(function (pic) { return pic ? w.recognize(pic) : null; }).then(function (r) { tops.push((r && r.data && r.data.text) || ""); });
        }, Promise.resolve()).then(function () {
          window._slipTops = tops;
          var again = window.SlipRead.parse(texts.concat(tops));
          rd.bets.forEach(function (b) {
            if (!short(b)) return;
            var o = again.bets.filter(function (x) { return x.bet_id === b.bet_id; })[0];
            if (!o || again.bets.length !== rd.bets.length) return;
            if (!b.odds && o.odds && o.head) { b.odds = o.odds; b.head = o.head; b.legs_said = o.legs_said; }
            if (!b.wager && o.wager) b.wager = o.wager;
            if (!b.topay && o.topay) b.topay = o.topay;
          });
          return rd;
        }, function () { return rd; });
      }).then(function (rd) { w.terminate(); window._slipTexts = texts; return rd; },
        function (e) { if (w) w.terminate(); throw e; });
    }
    /* the top half of a picture, twice the size */
    function addTop(file) {
      return new Promise(function (ok) {
        var url = URL.createObjectURL(file), im = new Image();
        im.onerror = function () { URL.revokeObjectURL(url); ok(null); };
        im.onload = function () {
          try {
            var W = im.naturalWidth, H = Math.round(im.naturalHeight * 0.5), k = W > 1400 ? 1.5 : 2, cv = document.createElement("canvas");
            cv.width = Math.round(W * k); cv.height = Math.round(H * k);
            var cx = cv.getContext("2d"); cx.imageSmoothingQuality = "high";
            cx.drawImage(im, 0, 0, W, H, 0, 0, cv.width, cv.height);
            URL.revokeObjectURL(url);
            cv.toBlob(function (b) { ok(b || null); }, "image/png");
          } catch (e) { URL.revokeObjectURL(url); ok(null); }
        };
        im.src = url;
      });
    }
    window._slipRead = addRead;
    try {
      if (sessionStorage.getItem("arena.addbet")) {
        sessionStorage.removeItem("arena.addbet");
        setTimeout(function () {
          var b = document.getElementById("trkbtn"); if (!b) return;
          b.click();
          setTimeout(function () { var a = document.querySelector("dialog.btksheet [data-abadd]"); if (a) a.click(); }, 700);
        }, 1200);
      }
    } catch (e) {}
    var ADDR = null, PK = null;
    function addSend(reading) {
      addWait();
      var n = ADDN, bad = function (say) { if (n === ADDN) addPick(say || "Could not read that slip"); };
      fetch("slip?k=" + encodeURIComponent(ARENAKEY), { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ reading: reading, hold: true }) }).then(function (r) { return r.json(); }).then(function (j) {
        if (n !== ADDN) return;
        if (!j || !j.hold) { bad(j && j.say); return; }
        var tries = 0;
        (function look() {
          if (n !== ADDN) return;
          tries += 1;
          fetch("slip?k=" + encodeURIComponent(ARENAKEY) + "&tied=" + encodeURIComponent(j.hold), { cache: "no-store" })
            .then(function (r) { return r.json(); })
            .then(function (t) {
              if (n !== ADDN) return;
              if (t && t.bets && t.bets.length) { ADDQ = t.bets; addCheck(); }
              else if (t && !t.wait) bad(t.error);
              else if (tries > 60) bad();
              else setTimeout(look, 3000);
            }).catch(function () { if (tries > 60) bad(); else setTimeout(look, 3000); });
        })();
      }).catch(function () { bad(); });
    }
    function addFiles(files) {
      var list = [].slice.call(files || [], 0, 6);
      if (!list.length) return;
      addWait();
      var n = ADDN;
      ADDR = null; PK = null;
      addRead(list).then(function (reading) {
        if (n !== ADDN) return;
        if (!reading || !reading.bets || !reading.bets.length) { addPick("No bet on that screen"); return; }
        ADDR = reading;
        addSend(reading);
      }).catch(function () { if (n === ADDN) addPick("Could not read that slip"); });
    }
    /* A slip the count will not pass is put right by hand: a wrong leg taken
       off, a missing one picked from its game's own clubs and men (the run
       sends them). The reading goes back through the same tie and the same
       count; a picked leg's price stays empty. */
    var ABBK = '<button type="button" data-abbk aria-label="Back"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></button>';
    var ABPL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>';
    var ABMN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>';
    var ABRM = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>';
    var PKM = { NBA: [["Three Pointers Made", "3PM", 2], ["Points", "PTS", 10], ["Rebounds", "REB", 4], ["Assists", "AST", 4], ["To Record a Double Double", "DBL DBL", 0], ["To Record a Triple Double", "TRP DBL", 0]],
                NFL: [["Passing Touchdowns", "PASS TD", 2], ["Anytime Touchdown Scorer", "ANY TD", 0]] };
    function addEdit(fn) {
      var b = ADDR && ADDR.bets && ADDR.bets[0];
      if (!b) return;
      fn(b); b.edited = true; PK = null;
      addSend(ADDR);
    }
    function addPk() {
      var it = ADDQ[0], st = PK, games = (it && it.pick) || [];
      if (!it || !st) return;
      var hd = function (t) { return '<div class="abhd abhd--pk">' + ABBK + "<b>" + h(t) + "</b>" + ABX + "</div>"; };
      var row = function (i, a, b2) { return '<button type="button" data-abpk="' + i + '"><b>' + h(a) + "</b><small>" + h(b2 || "") + "</small></button>"; };
      if (st.g == null) { addPut(hd("Game") + '<div class="abpk">' + games.map(function (g, i) { return row(i, g.evn, g.lg); }).join("") + "</div>"); return; }
      var g = games[st.g], ms = PKM[g.lg] || [];
      if (st.who == null) {
        addPut(hd(g.evn) + '<div class="abpk">' + g.clubs.map(function (c, i) { return row(i, c, "ML"); }).join("") +
          (ms.length ? g.men.map(function (m, i) { return row(g.clubs.length + i, m, ""); }).join("") : "") + "</div>");
        return;
      }
      addPut(hd(st.who) + '<div class="abmk">' + ms.map(function (m, i) { return '<button type="button" data-abmk="' + i + '"' + (st.m === i ? ' aria-pressed="true"' : "") + ">" + m[1] + "</button>"; }).join("") + "</div>" +
        (ms[st.m][2] ? '<div class="abst"><button type="button" data-abst="-1" aria-label="Less">' + ABMN + "</button><b>" + st.n + '+</b><button type="button" data-abst="1" aria-label="More">' + ABPL + "</button></div>" : "") +
        '<button class="abgo" type="button" data-abok>DONE</button>');
    }
    function addLeg(who, market, line) {
      var it = ADDQ[0], g = it && it.pick && PK && it.pick[PK.g];
      if (!g) return;
      addEdit(function (b) {
        b.legs.push({ who: who, team: "", market: market, line: line, odds: "", game: g.game, league: g.lg, group: g.group || "", when: "", status: "open", over: false });
      });
    }
    function addTap(c) {
      var it = ADDQ[0], el;
      if (!it) return;
      if ((el = c("[data-abrm]"))) {
        var idx = ((it.src || [])[+el.getAttribute("data-abrm")] || []).slice().sort(function (x, y) { return y - x; });
        if (idx.length) addEdit(function (b) { idx.forEach(function (j) { b.legs.splice(j, 1); }); });
        return;
      }
      if (c("[data-abmore]")) { PK = { g: null, who: null, m: 0, n: 0 }; addPk(); return; }
      if (!PK) return;
      var g = PK.g == null ? null : (it.pick || [])[PK.g], ms = g ? PKM[g.lg] || [] : [];
      if (c("[data-abbk]")) {
        if (PK.who != null) PK.who = null; else if (PK.g != null) PK.g = null; else { PK = null; addCheck(); return; }
        addPk(); return;
      }
      if ((el = c("[data-abpk]"))) {
        var i = +el.getAttribute("data-abpk");
        if (PK.g == null) { PK.g = i; addPk(); return; }
        if (i < g.clubs.length) { addLeg(g.clubs[i], "Money Line", ""); return; }
        PK.who = g.men[i - g.clubs.length]; PK.m = 0; PK.n = ms[0] ? ms[0][2] : 0;
        addPk(); return;
      }
      if ((el = c("[data-abmk]"))) { PK.m = +el.getAttribute("data-abmk"); PK.n = ms[PK.m][2]; addPk(); return; }
      if ((el = c("[data-abst]"))) { PK.n = Math.max(1, Math.min(60, PK.n + (+el.getAttribute("data-abst")))); addPk(); return; }
      if (c("[data-abok]") && PK.who != null && ms[PK.m]) addLeg(PK.who, ms[PK.m][0], ms[PK.m][2] ? PK.n + "+" : "");
    }
    function addLink(v) {
      v = String(v || "").trim();
      if (!/draftkings\.com\/social\/post\//.test(v) || !window._linkGo) return;
      addWait();
      var n = ADDN;
      window._linkGo(v, function (landed, say) {
        if (n !== ADDN) return;
        if (landed) { addShut(); last = ""; draw(); } else addPick(say || "That link didn't work");
      });
    }
    /* the bet as it would be kept, for his yes */
    function addCheck() {
      var it = ADDQ[0];
      if (!it || !it.bet) { addShut(); return; }
      var b = it.bet, legs = b.legs || [], dash = "\u2014";
      var kv = function (k, v) { return "<div><small>" + k + "</small><b>" + v + "</b></div>"; };
      var rows = (it.show || []).map(function (x, i) {
        return '<div class="abl' + (it.block ? " abl--ed" : "") + '"><span class="abim">' + (x.img ? '<img alt="" src="' + h(x.img) + '" onerror="this.remove()">' : "") + "</span><span><b>" + h(x.name || "") + "</b><small>" + h(x.sub || "") +
          "</small></span><em>" + (x.odds ? h(odds1(x.odds)) : dash) + "</em>" +
          (it.block ? '<button class="abrm" type="button" data-abrm="' + i + '" aria-label="Remove">' + ABRM + "</button>" : "") + "</div>";
      }).join("");
      var done = it.have && !(it.fill || []).length;
      addPut('<div class="abhd"><b>' + (it.said || legs.length) + " Leg" + (it.book ? " \u00b7 " + h(it.book) : "") + "</b>" + ABX + "</div>" +
        '<div class="abkv">' + kv("ODDS", b.odds ? h(odds1(b.odds)) : dash) + kv("WAGER", +b.wager ? money(b.wager) : dash) + kv("PAYOUT", +b.topay ? money(b.topay) : dash) + "</div>" +
        '<div class="ablegs">' + rows + "</div>" +
        (done ? [] : it.notes || []).map(function (x) { return '<p class="abnote">' + h(x) + "</p>"; }).join("") +
        (it.block && !done && (it.pick || []).length && ADDR ? '<button class="abmore" type="button" data-abmore>' + ABPL + "ADD LEG</button>" : "") +
        (done ? '<p class="absay absay--end">Already on the board</p>' : '<button class="abgo" type="button" data-abgo' + (it.block ? " disabled" : "") + ">ADD BET</button>"));
    }
    function addGo(btn) {
      var it = ADDQ[0], n = ADDN;
      if (!it || !it.bet || it.block || btn.disabled) return;
      btn.disabled = true;
      fetch("bets?k=" + encodeURIComponent(ARENAKEY), { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ unsent: it.bet.id, sent: it.bet }) })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) {
          if (!j || !j.sent) throw new Error("no");
          return dkPull();
        })
        .then(function () {
          last = ""; drawNow(); beat();
          if (n !== ADDN) return;
          ADDQ.shift();
          if (ADDQ.length) addCheck(); else addShut();
        })
        .catch(function () { if (n === ADDN) addPick("Could not add that bet"); });
    }
    function pick(on) {
      var p = hdlg.querySelector(".bhpick");
      p.hidden = !on;
      if (on) [].forEach.call(p.querySelectorAll(".bhopt"), function (b) { b.setAttribute("aria-checked", b.dataset.r === HR ? "true" : "false"); });
    }
    function showHist() {
      if (!hdlg) {
        hdlg = document.createElement("dialog");
        hdlg.className = "sheet gsheet btksheet bhsheet";
        hdlg.innerHTML = '<div class="sheet__head">' + BACK +
          '<h2 class="sheet__title">Bet History</h2><span aria-hidden="true"></span></div>' + TABBAR + '<div class="sheet__scroll"><div class="btk"></div></div>' +
          '<div class="bhpick" hidden><div class="bhscrim" data-bhx></div><div class="bhpanel" role="radiogroup" aria-label="Select Date Range">' +
          '<div class="bhphd"><b>Select Date Range</b><button type="button" data-bhx aria-label="Close"><svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">' +
          '<path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg></button></div>' +
          RANGES.map(function (r) { return '<button class="bhopt" type="button" role="radio" data-r="' + r[0] + '">' + r[1] + "</button>"; }).join("") + "</div></div>";
        document.body.appendChild(hdlg);
        hdlg.addEventListener("close", function () { pick(false); tick(); });
        hdlg.addEventListener("click", function (e) {
          var t = e.target, c = function (q) { return t.closest && t.closest(q); };
          if (tabTap(e, "hist", hdlg)) return;
          if (c(".bhrange")) { pick(true); return; }
          if (c("[data-bhx]")) { pick(false); return; }
          var o = c(".bhopt");
          if (o) {
            HR = o.dataset.r;
            try { localStorage.setItem(HRKEY, HR); } catch (e2) {}
            pick(false); drawNow(); beat();
            hdlg.querySelector(".sheet__scroll").scrollTop = 0;
            return;
          }
          /* a ticket opened here draws its legs then, and its games are read */
          foldTap(e, hdlg, function (id) { return !HOPEN[id]; }, function (id, shut) {
            if (shut) delete HOPEN[id]; else HOPEN[id] = 1;
            drawNow(); beat();
          });
        });
      }
      if (hdlg.open) return;
      HOPEN = {}; hlast = ""; TAB.hist = "all";
      betsFresh(3000);
      window.openSheet(hdlg);
      drawNow(); beat();
      tick();
    }
    window._betHistory = showHist;
    btn.addEventListener("click", function (e) { e.stopPropagation(); show(); });
    document.addEventListener("visibilitychange", function () {
      if (document.visibilityState === "visible") betsFresh(20000);
      if (BTKON || (hdlg && hdlg.open)) beat();
    });
    /* seated on the left of TODAY, the parlay builder's button on its
       right (Jose, Dec 23, 2026), and always there, open slip or not
       (Dec 25, 2026). Called every time the bets are drawn. */
    /* both buttons stand in whichever header is on show, the day's or a
       league's: they were the day's alone, so they went missing on every
       league page (Dec 27, 2026: "all the shit should be there") */
    window._headSeat = function () {
      var bdc = document.querySelector(".sheet > header > .betday:not([hidden]) .bdc") || document.querySelector("#betday .bdc"), pb = document.getElementById("pbbtn");
      if (bdc && (btn.parentNode !== bdc || bdc.firstChild !== btn)) bdc.insertBefore(btn, bdc.firstChild);
      if (bdc && pb && pb.parentNode !== bdc) bdc.appendChild(pb);
      if (pb && bdc) pb.hidden = false;
      btn.hidden = false;
    };
    window._btkSync = function () {
      window._headSeat();
      draw();
    };
    (function seat(n) { window._btkSync(); if (!btn.parentNode && n < 50) setTimeout(function () { seat(n + 1); }, 200); })(0);
  })();
  /* ---- the middle button: the day and MY BETS, two tabs along the top ----
     The way theScore draws HOME and MY BETS: the open one white over a bar,
     the other gray. The calendar is the first tab and the day page is
     exactly what it was, swipes and all; MY BETS is the wallet, which used
     to be the STAX mark's double tap, and its swipes go by the day a slip
     was placed. The tab is kept for the visit; a fresh visit opens on the
     day (Jose, Dec 16, 2026). */
  (function () {
    var sheet = document.getElementById("cashsheet"), legs = document.getElementById("cashlegs");
    if (!sheet || !legs) return;
    var root = document.documentElement;
    var bar = document.createElement("div");
    bar.id = "midtabs"; bar.className = "midtabs"; bar.setAttribute("role", "tablist"); bar.hidden = true;
    bar.innerHTML = '<div class="midtabs__row"><button type="button" role="tab" data-mt="day">Today</button>' +
      '<button type="button" role="tab" data-mt="bets">My Bets</button></div>';
    document.body.appendChild(bar);
    /* the one < ... > header, shared with the league pages (stepHead) */
    var head = stepHead("Earlier day", "Later day");
    head.id = "betday";
    bar.appendChild(head);
    /* MY BETS is put away for now: TODAY is the only tab, so the page opens
       on the day every time (Jose, Dec 16, 2026, 5:02 PM) */
    var cur = "day";
    /* every day a slip was placed on, oldest first, and today last */
    function days() {
      var tk = betKey(), seen = {}, out = [];
      ((typeof DKB === "object" && DKB && DKB.bets) || []).forEach(function (b) {
        var k = betKey(b.placed);
        if (k && k < tk && !seen[k]) { seen[k] = 1; out.push(k); }
      });
      out.sort();
      out.push(tk);
      return out;
    }
    /* TODAY: the day page's own rail, read and stepped through */
    function dayTabs() { return [].slice.call(document.querySelectorAll("#daybar .dtab")); }
    function dayDraw() {
      var T = dayTabs(), on = T.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0];
      var i = T.indexOf(on), k = on ? on.dataset.day : dayKeyOf(new Date().toISOString());
      head.querySelector("b").textContent = k === dayKeyOf(new Date().toISOString()) ? "Today" : k;
      head.querySelector('[data-bd="-1"]').disabled = i <= 0;
      head.querySelector('[data-bd="1"]').disabled = i < 0 || i >= T.length - 1;
    }
    function dayStep(d) {
      var T = dayTabs(), i = T.findIndex(function (t) { return t.getAttribute("aria-selected") === "true"; });
      var to = T[i + d];
      if (to) to.click();
      dayDraw();
    }
    var dbar0 = document.getElementById("daybar");
    if (dbar0) new MutationObserver(function () { if (cur === "day" && sport === "all") dayDraw(); })
      .observe(dbar0, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-selected"] });
    window._betDayDraw = function () { if (cur === "bets") betDraw(); };
    function betDraw() {
      var L = days(), k = BETDAY || betKey(), i = L.indexOf(k);
      var lab = head.querySelector("b");
      if (k === betKey()) lab.textContent = "Today";
      else {
        var p = etParts(k + "T17:00:00Z");
        lab.textContent = p.day + " " + p.date;
      }
      head.querySelector('[data-bd="-1"]').disabled = i <= 0;
      head.querySelector('[data-bd="1"]').disabled = i < 0 || i >= L.length - 1;
    };
    function step(d) {
      var L = days(), k = BETDAY || betKey(), i = L.indexOf(k);
      if (i < 0) i = L.length - 1;
      var j = Math.max(0, Math.min(L.length - 1, i + d));
      if (j === i) return;
      BETDAY = j === L.length - 1 ? "" : L[j];
      legs.classList.remove("betslide--l", "betslide--r");
      void legs.offsetWidth;
      legs.classList.add(d < 0 ? "betslide--r" : "betslide--l");
      legs.scrollTop = 0;
      bankDraw();
    }
    head.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-bd]");
      if (b && !b.disabled) { if (cur === "bets") step(+b.dataset.bd); else dayStep(+b.dataset.bd); }
    });
    /* a swipe across the slips: to the right is the day before, the way the
       day page goes; a row of faces wider than its card keeps its own */
    var sx = null, sy = 0, own = false;
    sheet.addEventListener("touchstart", function (e) {
      if (!root.classList.contains("betsmode") || e.touches.length !== 1) { sx = null; return; }
      sx = e.touches[0].clientX; sy = e.touches[0].clientY;
      var row = e.target.closest && e.target.closest(".slavs");
      own = !!(row && row.scrollWidth > row.clientWidth + 2) || !!(e.target.closest && e.target.closest("input"));
    }, { passive: true });
    sheet.addEventListener("touchend", function (e) {
      if (sx === null || own) { sx = null; return; }
      var t = e.changedTouches[0], dx = t.clientX - sx, dy = t.clientY - sy;
      sx = null;
      if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) step(dx > 0 ? -1 : 1);
    }, { passive: true });
    /* TODAY wears the league pages' header: the same < TODAY > row in the
       same sticky <header>, at the same height, and no tab strip over it
       (Jose, Dec 16, 2026, 5:02 PM: "match every other page's header"). The
       tab strip is kept, hidden, for when MY BETS comes back. */
    function paint() {
      var on = sport === "all";
      bar.hidden = true;
      var hd = document.querySelector(".sheet > header");
      if (on && hd && head.parentNode !== hd) hd.appendChild(head);
      head.hidden = !on;
      /* the yellow parlay button rides beside the day, every time the page
         is drawn, whoever seated it first (Jose, Dec 16, 2026, 5:14 PM: his
         phone showed the day and the arrows without it) */
      if (window._btkSync) window._btkSync();
      root.classList.toggle("midon", false);
      root.classList.toggle("betsmode", on && cur === "bets");
      bar.querySelectorAll("[data-mt]").forEach(function (b) { b.setAttribute("aria-selected", b.dataset.mt === cur ? "true" : "false"); });
      if (on) { if (cur === "bets") betDraw(); else dayDraw(); }
    }
    function show(k) {
      var was = cur;
      cur = k;
      try { sessionStorage.setItem("arena.midtab", k); } catch (e) {}
      paint();
      if (sport === "all" && k === "bets") {
        if (was !== "bets" || sheet.hidden) { BETDAY = ""; legs.scrollTop = 0; }
        if (sheet.hidden && window._walletShow) window._walletShow(); else bankDraw();
      } else if (!sheet.hidden && window._walletHide) window._walletHide();
    }
    bar.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-mt]");
      if (b) show(b.dataset.mt);
    });
    /* the nav changed sport: the bets go with the page, and come back with it */
    window._midSync = function () {
      paint();
      if (sport === "all") { if (cur === "bets" && sheet.hidden) show("bets"); }
      else if (!sheet.hidden && window._walletHide) window._walletHide();
    };
    window._midSync();
  })();
</script>

<script>
  /* the search (Jose, Sep 28, 2026): pull down from the top of any page and
     it drops in; a name gives his card, a few give the 1+ PTD parlay. It all
     comes from qbsearch.json, written by build/qb_search.py, so it answers as
     he types and asks nobody for anything */
  (function () {
    var box = document.getElementById("qsearch"), inp = document.getElementById("qsin"),
        sug = document.getElementById("qssug"), out = document.getElementById("qsout"),
        bar = document.getElementById("qsbar"), hint = document.getElementById("qspull");
    if (!box) return;
    var DATA = null, picked = [], LU = null, LUAT = 0;
