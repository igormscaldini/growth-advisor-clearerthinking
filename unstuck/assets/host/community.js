/* Unstuck page: the icons on the card (track your progress, reminder emails, reset, share) and the share
   box. Served as /unstuck/community.js by the team repo (copied there by unstuck/sync_host.sh; this file
   is the source). The scoreboard that used to live here was removed on 2026-12-24 (Igor).

   - Track your progress, Reminders and Reset are GuidedTrack *navigation items, kept off-screen by the
     stylesheet; their icons click them, so every screen they open (the time on the task and its goal, the
     reminder sign-up, the "Reset everything?" confirmation) is the program's own. Every countdown page
     hides that bar (NAV_HIDE in the program) and the three icons hide with it.
   - The owl stage, used in the share wording, comes from GuidedTrack's subprogram "Unstuck - setup"
     through hidden #ut-pass elements (text in a span; the LAST one on the page is the newest) and is
     kept in localStorage so it survives a reload.
   - The bell shows only when the reminder server says email is set up (one request per page load).
   - Pages opened with ?fast=1 (testing) use the server's separate test space. */
(function () {
  "use strict";
  var API = "https://unstuck-suggest-api.vercel.app";
  var PAGE = "https://programs.clearerthinking.org/unstuck/";
  var TEST = /[?&]fast=1(&|$)/.test(location.search);
  var KEY = "unstuck." + (TEST ? "test." : "");
  var OWL_NAMES = ["an egg", "a cracking egg", "a hatchling", "a chick", "a fledgling", "a young owl", "a full-grown owl"];
  // icon id -> the exact label of the GuidedTrack navigation item it opens
  var NAV_ICONS = { "ut-btn-track": "Track your progress", "ut-btn-remind": "Reminders", "ut-btn-reset": "Reset" };

  function $(id) { return document.getElementById(id); }
  function get(k) { try { return localStorage.getItem(KEY + k) || ""; } catch (e) { return ""; } }
  function put(k, v) { try { localStorage.setItem(KEY + k, v); } catch (e) { /* private mode */ } }
  function show(node, on) { if (node && node.hidden === !!on) node.hidden = !on; }

  var owl = Math.min(6, Number(get("owl")) || 0);
  var remindersOn = false;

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
    Object.keys(NAV_ICONS).forEach(function (id) {
      show($(id), navUsable(NAV_ICONS[id]) && (id !== "ut-btn-remind" || remindersOn));
    });
    show($("ut-btn-share"), true);
    show($("ut-tools"), true);
  }

  // What GuidedTrack last told us (the newest hidden #ut-pass).
  function readPass() {
    var all = document.querySelectorAll("#ut-pass .ut-pass-owl");
    if (!all.length) return;
    var stage = Math.min(6, Number(all[all.length - 1].textContent.trim()) || 0);
    if (stage === owl) return;
    owl = stage;
    put("owl", String(owl));
  }

  // Which page of the program is showing: its headings and the ids GuidedTrack gives its questions.
  // (Not the page's text: a countdown rewrites its clock every second.)
  function pageKey() {
    var marks = document.querySelectorAll(".program_container .main h3, .program_container .main .prompt");
    var key = "";
    for (var i = 0; i < marks.length; i++) key += (marks[i].id || marks[i].textContent) + "|";
    return key;
  }
  var lastPage = pageKey();
  // The share box belongs to the page it was opened on: it closes when the program moves on, also when
  // it moves by itself at the end of a timer (it used to stay open over the "Time's up" answers).
  function closeShareOnNewPage() {
    var key = pageKey();
    if (key === lastPage) return;
    lastPage = key;
    show($("ut-share"), false);
  }

  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; readPass(); syncButtons(); closeShareOnNewPage(); });
  }).observe(document.body, { childList: true, subtree: true });

  // ---------------------------------------------------------------- share
  function shareText() {
    if (owl >= 6) return "I grew a full owl on Unstuck, one 10-minute round at a time. It helps you start the things you've been putting off. Free to try:";
    if (owl >= 1) return "My Unstuck owl is " + OWL_NAMES[owl] + " now: every 10-minute round I finish grows it. It helps you start the things you've been putting off. Free to try:";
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
    // the sentence ends in a colon: the link it points at is shown right under it
    $("ut-share-url").textContent = PAGE.replace(/^https:\/\//, "");
    $("ut-share-copy").textContent = "Copy link";
    show(box, true);
  }
  // "Copy link" copies the link alone (it used to copy the whole sentence with it).
  function copyShare() {
    var value = shareUrl("copy");
    var done = function () { $("ut-share-copy").textContent = "Copied"; };
    if (navigator.clipboard) navigator.clipboard.writeText(value).then(done, function () { window.prompt("Copy this:", value); });
    else window.prompt("Copy this:", value);
  }

  // ---------------------------------------------------------------- wiring
  function on(id, fn) { var n = $(id); if (n) n.addEventListener("click", fn); }
  Object.keys(NAV_ICONS).forEach(function (id) { on(id, function () { openNav(NAV_ICONS[id]); }); });
  on("ut-btn-share", openShare);
  on("ut-share-close", function () { show($("ut-share"), false); });
  on("ut-share-copy", copyShare);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") show($("ut-share"), false); });

  readPass();
  syncButtons();
  // Is email set up on the reminder server? (The same answer the scoreboard request used to carry.)
  fetch(API + "/api/board" + (TEST ? "?test=1" : ""))
    .then(function (r) { return r.json(); })
    .then(function (d) { remindersOn = !!(d && d.features && d.features.reminders); syncButtons(); })
    .catch(function () { /* the bell stays hidden */ });
})();
