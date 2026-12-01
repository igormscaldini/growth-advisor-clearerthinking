/* Unstuck page: the icons on the card (scoreboard, reminders, share), the scoreboard box (join or change
   nickname, then the Today and History tabs) and the footer's "Reset everything". Served as
   /unstuck/community.js by the team repo (copied there by unstuck/sync_host.sh; this file is the source).

   - The scoreboard box sits beside the card on wide screens (below it on phones) and never replaces the
     tool (Igor 2026-12-01). People join, rename and leave here, straight with the server
     (unstuck/unstuck-suggest-api, api/board.js), using their private board id. GuidedTrack reports every
     finished round itself, so minutes can't be faked from the page.
   - The board id, owl stage and today's minutes come from GuidedTrack's subprogram "Unstuck - setup"
     through hidden #ut-pass elements (text in spans; the LAST one on the page is the newest) and are kept
     in localStorage so they survive a reload.
   - Reminders and Reset are GuidedTrack *navigation items, kept off-screen; their icons click them. Every
     countdown page hides that bar (NAV_HIDE) and those two hide with it.
   - Pages opened with ?fast=1 (testing) use the server's separate test space.
   - Free-plan budget: the board is fetched once a minute while the tab is visible (cached at the edge). */
(function () {
  "use strict";
  var API = "https://unstuck-suggest-api.vercel.app";
  var PAGE = "https://programs.clearerthinking.org/unstuck/";
  var TEST = /[?&]fast=1(&|$)/.test(location.search);
  var Q = TEST ? "?test=1" : "";
  var KEY = "unstuck." + (TEST ? "test." : "");
  var OWL_NAMES = ["an egg", "a cracking egg", "a hatchling", "a chick", "a fledgling", "a young owl", "a full-grown owl"];

  function $(id) { return document.getElementById(id); }
  function get(k) { try { return localStorage.getItem(KEY + k) || ""; } catch (e) { return ""; } }
  function put(k, v) { try { if (v) localStorage.setItem(KEY + k, v); else localStorage.removeItem(KEY + k); } catch (e) { /* private mode */ } }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function show(node, on) { if (node && node.hidden === !!on) node.hidden = !on; }

  var me = { id: get("id"), owl: Number(get("owl")) || 0, todayMin: 0, nick: get("nick"), today: 0, total: 0 };
  var features = null;
  var board = null;
  var tab = get("tab") === "history" ? "history" : "today";
  var panelOpen = null; // null = not decided yet (opens by itself once there are names, unless closed before)
  var editing = false;
  var clockOffset = 0;
  var resetsAt = 0;

  function post(body) {
    if (TEST) body.test = 1;
    return fetch(API + "/api/board", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json(); });
  }

  // ---------------------------------------------------------------- GuidedTrack navigation items
  function navItem(label) {
    var items = document.querySelectorAll("#program_navigation .navigation_items li");
    for (var i = 0; i < items.length; i++) if (items[i].textContent.trim() === label) return items[i];
    return null;
  }
  function navUsable(label) {
    var li = navItem(label);
    var box = li && li.closest(".navigation_container");
    return !!(box && getComputedStyle(box).display !== "none");
  }
  function openNav(label) {
    var li = navItem(label);
    if (!li) return;
    show($("ut-share"), false);
    li.click();
    var card = document.querySelector(".ut-card");
    if (card && card.getBoundingClientRect().top < 0) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function syncButtons() {
    var f = features || {};
    show($("ut-reset"), navUsable("Reset"));
    show($("ut-btn-board"), !!f.board);
    show($("ut-btn-remind"), !!f.reminders && navUsable("Reminders"));
    show($("ut-btn-share"), true);
    show($("ut-tools"), true);
    var b = $("ut-btn-board");
    if (b) b.setAttribute("aria-expanded", isOpen() ? "true" : "false");
  }

  // What GuidedTrack last told us (the newest hidden #ut-pass).
  function readPass() {
    var all = document.querySelectorAll("#ut-pass");
    if (!all.length) return;
    var p = all[all.length - 1];
    function span(c) { var s = p.querySelector(c); return s ? s.textContent.trim() : ""; }
    var id = span(".ut-pass-id");
    var owl = Math.min(6, Number(span(".ut-pass-owl")) || 0);
    var todayMin = Number(span(".ut-pass-min")) || 0;
    if (!/^[A-Za-z0-9_-]{8,40}$/.test(id)) return;
    var newId = id !== me.id;
    if (!newId && owl === me.owl && todayMin === me.todayMin) return;
    me.id = id; me.owl = owl; me.todayMin = todayMin;
    put("id", id); put("owl", String(owl));
    if (newId) loadMe(); else if (!editing) renderMe();
  }

  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; readPass(); syncButtons(); });
  }).observe(document.body, { childList: true, subtree: true });

  // ---------------------------------------------------------------- the person's own row: join, rename, leave
  function setNote(text, isError) {
    var n = $("ut-me-note");
    if (!n) return;
    n.textContent = text || "";
    n.classList.toggle("is-error", !!isError);
  }

  function loadMe() {
    if (!me.id) { renderMe(); return; }
    post({ action: "me", id: me.id }).then(function (d) {
      if (!d || !d.ok) return;
      me.nick = d.nickname || ""; me.today = d.today || 0; me.total = d.total || 0;
      put("nick", me.nick);
      if (!editing) renderMe();
      markMe();
    }).catch(function () { renderMe(); });
  }

  function nicknameForm(label, value) {
    var form = el("form", "ut-me-form");
    var input = el("input");
    input.type = "text"; input.id = "ut-me-input"; input.maxLength = 20; input.value = value || "";
    input.placeholder = "e.g. Night Owl"; input.setAttribute("aria-label", "Nickname"); input.autocomplete = "off";
    var go = el("button", "ut-me-go", label); go.type = "submit";
    form.appendChild(input); form.appendChild(go);
    form.addEventListener("submit", function (e) { e.preventDefault(); join(input, go); });
    return form;
  }

  function addNote(box) {
    var n = el("p", "ut-me-note");
    n.id = "ut-me-note";
    n.setAttribute("role", "status");
    box.appendChild(n);
  }

  function renderMe() {
    var box = $("ut-me");
    if (!box) return;
    box.textContent = "";
    if (!me.id) {
      box.appendChild(el("p", "ut-me-text", "Start a task in Unstuck and you can join the scoreboard here."));
      return;
    }
    if (!me.nick || editing) {
      if (!me.nick) box.appendChild(el("p", "ut-me-text", "Join with a nickname to show your owl and your minutes focused (10 for each finished round). Nothing else about you is shown, and you can leave anytime."));
      box.appendChild(nicknameForm(me.nick ? "Save" : "Join", editing ? me.nick : ""));
      box.appendChild(el("p", "ut-me-hint", "2 to 20 letters or numbers. Everyone can see it, so you may prefer not to use your full name."));
      if (editing) {
        var cancel = el("button", "ut-me-link", "Cancel"); cancel.type = "button";
        cancel.addEventListener("click", function () { editing = false; renderMe(); });
        box.appendChild(cancel);
      }
      addNote(box);
      return;
    }
    var line = el("p", "ut-me-text");
    line.appendChild(document.createTextNode("You're on the board as "));
    line.appendChild(el("b", null, me.nick));
    line.appendChild(document.createTextNode("."));
    box.appendChild(line);
    var today = Math.max(me.today, me.todayMin);
    box.appendChild(el("p", "ut-me-stats", "Today " + today + " min · Total " + minutesText(Math.max(me.total, today))));
    var actions = el("div", "ut-me-actions");
    var rename = el("button", "ut-me-link", "Change nickname"); rename.type = "button";
    rename.addEventListener("click", function () { editing = true; renderMe(); var i = $("ut-me-input"); if (i) i.focus(); });
    var leave = el("button", "ut-me-link", "Leave the scoreboard"); leave.type = "button";
    leave.addEventListener("click", leaveBoard);
    actions.appendChild(rename); actions.appendChild(leave);
    box.appendChild(actions);
    addNote(box);
  }

  function join(input, button) {
    var name = input.value.trim();
    if (!name) { setNote("Type a nickname first.", true); return; }
    button.disabled = true;
    setNote("Checking…");
    post({ action: "join", id: me.id, nickname: name, owlStage: me.owl, minutes: me.todayMin }).then(function (d) {
      button.disabled = false;
      if (!d || !d.ok) { setNote((d && d.message) || "Something went wrong. Try again.", true); return; }
      var wasNew = !me.nick;
      me.nick = d.nickname; put("nick", me.nick); editing = false;
      renderMe();
      var needed = (board && board.needed) || 3;
      setNote(wasNew
        ? "You're in. Your name shows once you've finished a round" + (d.count < needed ? " and " + needed + " people are on the board." : ". It can take a minute to appear.")
        : "Nickname saved. It can take a minute to change on the board.");
      loadMe();
    }).catch(function () { button.disabled = false; setNote("Couldn't reach the scoreboard. Try again.", true); });
  }

  function leaveBoard() {
    if (!window.confirm("Leave the scoreboard? Your nickname and minutes are removed from both lists.")) return;
    post({ action: "leave", id: me.id }).then(function () {
      me.nick = ""; me.today = 0; me.total = 0; put("nick", ""); editing = false;
      renderMe();
      setNote("You've left the scoreboard. You can join again anytime.");
      markMe();
    }).catch(function () { setNote("Couldn't reach the scoreboard. Try again.", true); });
  }

  // ---------------------------------------------------------------- the lists
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function tick() {
    var c = $("ut-board-reset");
    if (!resetsAt || !c) return;
    var left = Math.max(0, Math.round((resetsAt - (Date.now() + clockOffset)) / 1000));
    c.textContent = "New day in " + pad(Math.floor(left / 3600)) + ":" + pad(Math.floor(left / 60) % 60) + ":" + pad(left % 60);
    if (left === 0) { resetsAt = 0; setTimeout(loadBoard, 3000); }
  }

  function minutesText(m) {
    if (m < 600) return m + " min";
    return (Math.round(m / 6) / 10) + " h"; // 600 min -> 10 h, 615 -> 10.3 h
  }

  function markMe() {
    var rows = document.querySelectorAll("#ut-board-list li");
    for (var i = 0; i < rows.length; i++) rows[i].classList.toggle("is-me", !!me.nick && rows[i].getAttribute("data-nick") === me.nick);
  }

  function renderList() {
    if (!board) return;
    var needed = board.needed || 3;
    var data = tab === "history" ? board.history : board;
    var list = $("ut-board-list");
    list.textContent = "";
    (data.people || []).forEach(function (p) {
      var li = el("li");
      li.setAttribute("data-nick", p.nickname);
      li.appendChild(el("span", "ut-rank", String(p.rank)));
      var owl = el("span", "ut-mini");
      owl.style.backgroundImage = "url(/unstuck/img/owl-" + (Math.min(6, Math.max(0, p.owl)) + 1) + ".svg)";
      owl.title = "Owl: " + (OWL_NAMES[p.owl] || OWL_NAMES[0]);
      li.appendChild(owl);
      li.appendChild(el("span", "ut-nick", p.nickname));
      li.appendChild(el("span", "ut-min", minutesText(p.minutes)));
      list.appendChild(li);
    });
    var shown = (data.people || []).length;
    var empty = $("ut-board-empty");
    empty.textContent = tab === "history"
      ? "The History list shows names once " + needed + " people have finished a round since joining."
      : "Today's list shows names once " + needed + " people have finished a round today.";
    show(empty, shown === 0);
    $("ut-board-count").textContent = shown === 0 ? "" : data.count > shown ? "Top " + shown + " of " + data.count : data.count + " people";
    $("ut-tab-today").setAttribute("aria-selected", tab === "today" ? "true" : "false");
    $("ut-tab-history").setAttribute("aria-selected", tab === "history" ? "true" : "false");
    show($("ut-board-foot-today"), tab === "today");
    show($("ut-board-foot-history"), tab === "history");
    markMe();
  }

  function isOpen() { return panelOpen === true; }
  function setPanel(open, byPerson) {
    panelOpen = open;
    if (byPerson) put("closed", open ? "" : "1");
    show($("ut-board"), open);
    syncButtons();
  }

  function renderBoard(d) {
    if (!d.history) d.history = { count: 0, people: [] };
    board = d;
    features = d.features || {};
    clockOffset = (d.now || Date.now()) - Date.now();
    resetsAt = d.resetsAt || 0;
    var todayOn = (d.people || []).length > 0;
    var historyOn = (d.history.people || []).length > 0;
    if (tab === "today" && !todayOn && historyOn) tab = "history";
    renderList();
    // Opens by itself once there are names to show, unless the person closed it before.
    if (panelOpen === null && (todayOn || historyOn) && get("closed") !== "1") setPanel(true, false);
    tick();
    syncButtons();
  }

  function loadBoard() {
    fetch(API + "/api/board" + Q).then(function (r) { return r.json(); }).then(renderBoard).catch(function () { /* keep what is shown */ });
  }

  function toggleBoard() {
    if (isOpen()) { setPanel(false, true); return; }
    setPanel(true, true);
    renderMe();
    loadMe();
    var panel = $("ut-board");
    if (panel && matchMedia("(max-width: 1279px)").matches) panel.scrollIntoView({ behavior: "smooth", block: "start" });
    var input = $("ut-me-input");
    if (input && matchMedia("(pointer: fine)").matches) input.focus();
  }

  function pickTab(name) {
    tab = name;
    put("tab", name);
    renderList();
  }

  // ---------------------------------------------------------------- share
  function shareText() {
    if (me.owl >= 6) return "I grew a full owl on Unstuck, one 10-minute round at a time. It helps you start the things you've been putting off. Free to try:";
    if (me.owl >= 1) return "My Unstuck owl is " + OWL_NAMES[me.owl] + " now: every 10-minute round I finish grows it. It helps you start the things you've been putting off. Free to try:";
    return "I'm using Unstuck to start the things I've been putting off, 10 minutes at a time. Free to try:";
  }
  function shareUrl(source) {
    return PAGE + "?src=share&utm_source=" + source + "&utm_medium=social&utm_campaign=unstuck_share";
  }
  function openShare() {
    var text = shareText();
    if (navigator.share && matchMedia("(pointer: coarse)").matches) {
      navigator.share({ title: "Unstuck", text: text, url: shareUrl("native") }).catch(function () { /* cancelled */ });
      return;
    }
    var box = $("ut-share");
    if (!box.hidden) { show(box, false); return; }
    var links = {
      "ut-share-x": "https://twitter.com/intent/tweet?text=" + encodeURIComponent(text) + "&url=" + encodeURIComponent(shareUrl("x")),
      "ut-share-wa": "https://wa.me/?text=" + encodeURIComponent(text + " " + shareUrl("whatsapp")),
      "ut-share-li": "https://www.linkedin.com/sharing/share-offsite/?url=" + encodeURIComponent(shareUrl("linkedin")),
      "ut-share-fb": "https://www.facebook.com/sharer/sharer.php?u=" + encodeURIComponent(shareUrl("facebook")),
    };
    Object.keys(links).forEach(function (id) { $(id).href = links[id]; });
    $("ut-share-text").textContent = text;
    $("ut-share-copy").textContent = "Copy link";
    show(box, true);
  }
  function copyShare() {
    var value = shareText() + " " + shareUrl("copy");
    var done = function () { $("ut-share-copy").textContent = "Copied"; };
    if (navigator.clipboard) navigator.clipboard.writeText(value).then(done, function () { window.prompt("Copy this:", value); });
    else window.prompt("Copy this:", value);
  }

  // ---------------------------------------------------------------- wiring
  function on(id, fn) { var n = $(id); if (n) n.addEventListener("click", fn); }
  on("ut-reset", function () { openNav("Reset"); });
  on("ut-btn-board", toggleBoard);
  on("ut-board-close", function () { setPanel(false, true); });
  on("ut-btn-remind", function () { openNav("Reminders"); });
  on("ut-btn-share", openShare);
  on("ut-share-close", function () { show($("ut-share"), false); });
  on("ut-share-copy", copyShare);
  on("ut-tab-today", function () { pickTab("today"); });
  on("ut-tab-history", function () { pickTab("history"); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") show($("ut-share"), false); });
  document.addEventListener("visibilitychange", function () { if (!document.hidden) loadBoard(); });
  setInterval(function () { if (!document.hidden) loadBoard(); }, 60000);
  setInterval(tick, 1000);

  readPass();
  renderMe();
  if (me.id) loadMe();
  syncButtons();
  loadBoard();
})();
