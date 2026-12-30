/* Unstuck page: the "More" menu on the card (track your progress, reminder emails, share, get coaching,
   reset) and the share box. Served as /unstuck/community.js by the team repo (copied there by
   unstuck/sync_host.sh; this file is the source). The scoreboard that used to live here was removed on
   2026-12-24 (Igor); the row of icons became one "More" button on 2026-12-26 (Igor), shown on every screen.

   - Track your progress, Reminders and Reset are GuidedTrack *navigation items, kept off-screen by the
     stylesheet; the menu's entries click them, so every screen they open (the time on the task and its
     goal, the reminder sign-up, the "Reset everything?" confirmation) is the program's own.
   - They can be opened from any screen of the main flow, a running timer included: GuidedTrack stops the
     countdown while an item is open and the timer page counts down what is left when the person comes
     back (checked on the live page 2026-12-26: tracker and Reset opened mid-timer, "Time's up" shown
     once and on time, no jump after a Reset). The one trap is a menu screen: GuidedTrack returns from an
     item to "the page the person was on", so an item opened while another item's screen is showing
     returns to that screen for ever ("Back to Unstuck" led back to the tracker, seen the same day). So
     the script first leaves the open screen by its own way out (MENU_EXITS) and only then opens the item.
   - The owl stage, used in the share wording, comes from GuidedTrack's subprogram "Unstuck - setup"
     through hidden #ut-pass elements (text in a span; the LAST one on the page is the newest) and is
     kept in localStorage so it survives a reload.
   - "Reminder emails" is listed only when the reminder server says email is set up (one request per
     page load).
   - Pages opened with ?fast=1 (testing) use the server's separate test space.
   - Once a person has done a full round and asked for an AI suggestion, the program shows a completion
     code ("Unstuck - tester code") for the testers' survey. GuidedTrack strips scripts and the user-select property from a program, so
     the easy ways to copy the code are added by the page: the "Copy code" button here, and in the
     stylesheet a click that selects the whole code. */
(function () {
  "use strict";
  var API = "https://unstuck-suggest-api.vercel.app";
  var PAGE = "https://programs.clearerthinking.org/unstuck/";
  var TEST = /[?&]fast=1(&|$)/.test(location.search);
  var KEY = "unstuck." + (TEST ? "test." : "");
  var OWL_NAMES = ["an egg", "a cracking egg", "a hatchling", "a chick", "a fledgling", "a young owl", "a full-grown owl"];
  // menu entry id -> the exact label of the GuidedTrack navigation item it opens
  var NAV_ENTRIES = { "ut-btn-track": "Track your progress", "ut-btn-remind": "Reminders", "ut-btn-reset": "Reset" };
  // The answers that leave a menu screen and change nothing (tests/test_unstuck.py keeps this list in
  // step with the program: every question of an item offers one, except the two typed ones).
  var MENU_EXITS = ["Back to Unstuck", "No, keep everything", "Never mind", "No thanks", "OK", "Keep them"];
  var LEAVE_TRIES = 4;        // screens to leave at most on the way out of an item (the deepest path is 2)
  var WANTED_FOR_MS = 4000;   // a picked entry that could not open by then is dropped, never opened later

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
  // A screen of a menu item is showing: the program hides its bar there (NAV_HIDE). Countdown pages hide
  // it too, and those are told apart by GuidedTrack's clock.
  function inMenuScreen() {
    var box = document.querySelector("#program_navigation .navigation_container");
    if (!box || getComputedStyle(box).display !== "none") return false;
    return !document.querySelector(".program_container .main #countdown");
  }
  function menuExit() {
    var answers = document.querySelectorAll(".program_container .main ul.answers li.answer");
    for (var i = 0; i < answers.length; i++) if (MENU_EXITS.indexOf(answers[i].textContent.trim()) !== -1) return answers[i];
    return null;
  }
  // A menu screen with no way out of its own (a typed answer): the items cannot be opened from it.
  function heldOnScreen() { return inMenuScreen() && !menuExit(); }

  var wanted = "";       // the item to open as soon as the main flow is showing
  var wantedAt = 0;
  var leftPage = null;   // the screen an exit was clicked on: wait for it to go before the next step
  var tries = 0;
  var openItem = "";     // the item whose screen is showing, when this script opened it

  function openNav(label) {
    closeMenu();
    show($("ut-share"), false);
    if (inMenuScreen() && openItem === label) return;   // already showing
    wanted = label; wantedAt = Date.now(); leftPage = null; tries = 0;
    pursue();
  }
  // Runs after every change of the page until the wanted item is open (or given up).
  function pursue() {
    if (!inMenuScreen()) openItem = "";
    if (!wanted) return;
    if (Date.now() - wantedAt > WANTED_FOR_MS) { wanted = ""; return; }
    if (leftPage !== null) {
      var key = pageKey();
      if (key === leftPage || key === "") return;   // the screen being left is still up, or the next is not drawn yet
      leftPage = null;
    }
    var li = navItem(wanted);
    if (!li) return;                        // GuidedTrack has not drawn its menu yet
    if (inMenuScreen()) {
      var exit = menuExit();
      if (!exit || tries >= LEAVE_TRIES) { wanted = ""; return; }
      tries++;
      leftPage = pageKey();
      exit.click();
      return;
    }
    openItem = wanted;
    wanted = "";
    li.click();
    var card = document.querySelector(".ut-card");
    if (card && card.getBoundingClientRect().top < 0) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ---------------------------------------------------------------- the "More" menu
  function syncMenu() {
    show($("ut-btn-remind"), remindersOn);
    show($("ut-tools"), true);
    if ($("ut-menu").hidden) return;
    var held = heldOnScreen();
    Object.keys(NAV_ENTRIES).forEach(function (id) { $(id).disabled = held; });
    show($("ut-menu-note"), held);
  }
  function openMenu() {
    show($("ut-share"), false);
    show($("ut-menu"), true);
    $("ut-btn-more").setAttribute("aria-expanded", "true");
    syncMenu();
  }
  function closeMenu() {
    show($("ut-menu"), false);
    $("ut-btn-more").setAttribute("aria-expanded", "false");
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
  // The share box and the open menu belong to the page they were opened on: they close when the program
  // moves on, also when it moves by itself at the end of a timer (the share box used to stay open over
  // the "Time's up" answers).
  function closeBoxesOnNewPage() {
    var key = pageKey();
    if (key === lastPage) return;
    lastPage = key;
    show($("ut-share"), false);
    closeMenu();
  }

  var queued = false;
  new MutationObserver(function () {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; readPass(); closeBoxesOnNewPage(); syncMenu(); pursue(); addCopyCode(); });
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
    closeMenu();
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
  // Puts a text on the clipboard, then calls done. Where the browser refuses, a box shows the text to
  // copy by hand.
  function copyText(value, done) {
    if (navigator.clipboard) navigator.clipboard.writeText(value).then(done, function () { window.prompt("Copy this:", value); });
    else window.prompt("Copy this:", value);
  }
  // "Copy link" copies the link alone (it used to copy the whole sentence with it).
  function copyShare() {
    copyText(shareUrl("copy"), function () { $("ut-share-copy").textContent = "Copied"; });
  }

  // ---------------------------------------------------------------- completion code (study testers)
  // The program draws the code in an element with the class ut-proof-code; a "Copy code" button goes
  // right under each one that has none yet (the program draws the card again on every page).
  function addCopyCode() {
    var codes = document.querySelectorAll(".program_container .main .ut-proof-code");
    for (var i = 0; i < codes.length; i++) {
      var next = codes[i].nextElementSibling;
      if (next && next.className === "ut-proof-copy") continue;
      var button = document.createElement("button");
      button.type = "button";
      button.className = "ut-proof-copy";
      button.textContent = "Copy code";
      button.addEventListener("click", copyCode);
      codes[i].parentNode.insertBefore(button, codes[i].nextSibling);
    }
  }
  function copyCode(e) {
    var button = e.currentTarget;
    copyText(button.previousElementSibling.textContent.trim(), function () { button.textContent = "Copied"; });
  }

  // ---------------------------------------------------------------- wiring
  function on(id, fn) { var n = $(id); if (n) n.addEventListener("click", fn); }
  on("ut-btn-more", function () { if ($("ut-menu").hidden) openMenu(); else closeMenu(); });
  Object.keys(NAV_ENTRIES).forEach(function (id) { on(id, function () { openNav(NAV_ENTRIES[id]); }); });
  on("ut-btn-share", openShare);
  on("ut-btn-coaching", closeMenu);   // the link itself opens the coaching page in a new tab
  on("ut-share-close", function () { show($("ut-share"), false); });
  on("ut-share-copy", copyShare);
  // A click anywhere else closes the menu; Escape closes it and the share box.
  document.addEventListener("click", function (e) { if (!$("ut-tools").contains(e.target)) closeMenu(); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (!$("ut-menu").hidden) { closeMenu(); $("ut-btn-more").focus(); }
    show($("ut-share"), false);
  });

  readPass();
  syncMenu();
  addCopyCode();
  // Is email set up on the reminder server? (The same answer the scoreboard request used to carry.)
  fetch(API + "/api/board" + (TEST ? "?test=1" : ""))
    .then(function (r) { return r.json(); })
    .then(function (d) { remindersOn = !!(d && d.features && d.features.reminders); syncMenu(); })
    .catch(function () { /* the reminders entry stays hidden */ });
})();
