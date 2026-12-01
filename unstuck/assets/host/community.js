/* Unstuck page: the icons on the card (scoreboard, reminders, share), the scoreboard panel (Today and
   History tabs) and the footer's "Reset everything". Served as /unstuck/community.js by the team repo
   (copied there by unstuck/sync_host.sh; this file is the source).

   - Scoreboard, Reminders and Reset are GuidedTrack *navigation items (guidedtrack/Unstuck.gt). Their
     items sit off-screen in GuidedTrack's bar; the icons click them. Every countdown page hides that bar
     (NAV_HIDE), and the icons hide with it, so a running timer is never left behind.
   - The board comes from the server (unstuck/unstuck-suggest-api, api/board.js). The owl stage and the
     person's nickname come from GuidedTrack through the hidden #ut-pass element in the owl card and are
     remembered in localStorage, so the share text and the "you" row survive a reload.
   - Pages opened with ?fast=1 (testing) use the server's separate test board.
   - Free-plan budget: the board is fetched once a minute, only while the tab is visible, and the server
     caches it at the edge for a minute. */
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

  var me = { owl: Number(get("owl")) || 0, nick: get("nick") };
  var features = null;
  var board = null;
  var tab = get("tab") === "history" ? "history" : "today";
  var clockOffset = 0;
  var resetsAt = 0;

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
    show($("ut-btn-board"), !!f.board && navUsable("Scoreboard"));
    show($("ut-btn-remind"), !!f.reminders && navUsable("Reminders"));
    show($("ut-btn-share"), true);
    show($("ut-tools"), true);
  }

  // What GuidedTrack last told us (the owl card's hidden #ut-pass).
  function readPass() {
    var p = $("ut-pass");
    if (!p) return;
    // Text in spans: GuidedTrack strips data- attributes.
    var o = p.querySelector(".ut-pass-owl");
    var n = p.querySelector(".ut-pass-nick");
    var owl = Math.min(6, Number(o && o.textContent.trim()) || 0);
    var nick = n ? n.textContent.trim() : "";
    if (owl === me.owl && nick === me.nick) return;
    me = { owl: owl, nick: nick };
    put("owl", String(owl));
    put("nick", nick);
    markMe();
  }

  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; readPass(); syncButtons(); });
  }).observe(document.body, { childList: true, subtree: true });

  // ---------------------------------------------------------------- scoreboard
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function tick() {
    var c = $("ut-board-reset");
    if (!resetsAt || !c) return;
    var left = Math.max(0, Math.round((resetsAt - (Date.now() + clockOffset)) / 1000));
    c.textContent = "New day in " + pad(Math.floor(left / 3600)) + ":" + pad(Math.floor(left / 60) % 60) + ":" + pad(left % 60);
    if (left === 0) { resetsAt = 0; setTimeout(loadBoard, 3000); }
  }

  function markMe() {
    var rows = document.querySelectorAll("#ut-board-list li");
    for (var i = 0; i < rows.length; i++) rows[i].classList.toggle("is-me", !!me.nick && rows[i].getAttribute("data-nick") === me.nick);
  }

  function minutesText(m) {
    if (m < 600) return m + " min";
    return (Math.round(m / 6) / 10) + " h"; // 600 min -> 10 h, 615 -> 10.3 h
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
      ? "The History list appears once " + needed + " people have joined."
      : "Today's list appears once " + needed + " people are on it. Rounds you finish today count toward it.";
    show(empty, shown === 0);
    $("ut-board-count").textContent = shown === 0 ? "" : data.count > shown ? "Top " + shown + " of " + data.count : data.count + " people";
    $("ut-tab-today").setAttribute("aria-selected", tab === "today" ? "true" : "false");
    $("ut-tab-history").setAttribute("aria-selected", tab === "history" ? "true" : "false");
    show($("ut-board-foot-today"), tab === "today");
    show($("ut-board-foot-history"), tab === "history");
    markMe();
  }

  function renderBoard(d) {
    if (!d.history) d.history = { count: 0, people: [] };
    board = d;
    features = d.features || {};
    clockOffset = (d.now || Date.now()) - Date.now();
    resetsAt = d.resetsAt || 0;
    var todayOn = (d.people || []).length > 0;
    var historyOn = (d.history.people || []).length > 0;
    // Open on a list that has names in it.
    if (tab === "today" && !todayOn && historyOn) tab = "history";
    renderList();
    show($("ut-board"), todayOn || historyOn);
    tick();
    syncButtons();
  }

  function loadBoard() {
    fetch(API + "/api/board" + Q).then(function (r) { return r.json(); }).then(renderBoard).catch(function () { show($("ut-board"), false); });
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
  on("ut-btn-board", function () { openNav("Scoreboard"); });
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
  syncButtons();
  loadBoard();
})();
