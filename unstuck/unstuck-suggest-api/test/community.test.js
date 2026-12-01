// Unit tests for the scoreboard and reminder endpoints. Redis is faked; the Lua
// scripts themselves were checked against the real Upstash database (test space) when written.
const { test, beforeEach } = require("node:test");
const assert = require("node:assert/strict");

process.env.UNSTUCK_GT_KEY = "gt-key-for-tests-0123456789";
process.env.KV_REST_API_URL = "https://redis.example";
process.env.KV_REST_API_TOKEN = "redis-token";

const c = require("../lib/common.js");
const g = require("../lib/guard.js");
const board = require("../api/board.js");
const remind = require("../api/remind.js");

function call(handler, { method = "POST", body, query = {}, headers = {} }) {
  return new Promise((resolve) => {
    const res = {
      code: 200, headers: {},
      setHeader(k, v) { this.headers[k] = v; },
      status(code) { this.code = code; return this; },
      json(o) { resolve({ code: this.code, body: o, headers: this.headers }); },
      send(o) { resolve({ code: this.code, body: o, headers: this.headers }); },
      end() { resolve({ code: this.code, headers: this.headers }); },
    };
    handler({ method, body, query, headers }, res);
  });
}
const GT = { "x-unstuck-key": process.env.UNSTUCK_GT_KEY };

// A fake Upstash: records every command and answers from a queue (default: "OK").
let commands = [];
let answers = [];
beforeEach(() => {
  commands = [];
  answers = [];
  c._setNow(null);
  c._setFetch(async (url, init) => {
    commands.push(JSON.parse(init.body));
    const a = answers.length ? answers.shift() : "OK";
    return { ok: true, status: 200, json: async () => ({ result: a }) };
  });
});

// ---------------------------------------------------------------- nicknames
test("nicknames: sensible ones pass, in any alphabet", () => {
  for (const n of ["Maya", "Jo", "Night Owl", "Ana Paula", "José_88", "Мария", "李华", "Owl Lover", "Grace.H"]) {
    assert.equal(g.checkNickname(n).ok, true, n);
  }
});

test("nicknames: absurd, offensive, reserved and contact-like ones are refused with a reason", () => {
  const cases = {
    x: "short", "abcdefghijklmnopqrstu": "long", "<b>hi</b>": "characters", "ab--cd": "characters", "😀😀": "characters",
    "12": "letters", "12345abc": "pattern", aaaaab: "pattern", "f u c k": "offensive", Sh1tty: "offensive", Puta: "offensive",
    Hitler: "offensive", "bob.com": "link", "www.site": "link", admin: "reserved", "CT Admin": "reserved", "Clearer Thinking": "reserved",
  };
  for (const [n, reason] of Object.entries(cases)) assert.equal(g.checkNickname(n).reason, reason, n);
  assert.ok(Object.values(cases).every((r) => g.NICK_MESSAGES[r]), "every reason has a message");
});

test("nicknames: look-alikes share one key, so they cannot both be taken", () => {
  assert.equal(g.checkNickname("Night Owl").key, g.checkNickname("night_owl").key);
  assert.equal(g.checkNickname("N1ght 0wl").key, g.checkNickname("night owl").key);
  assert.equal(g.checkNickname("  Maya  ").nickname, "Maya");
});

test("short foreign swear words match whole words only (no Scunthorpe problem)", () => {
  assert.equal(g.checkNickname("Reputation Guy").ok, true);
  assert.equal(g.isOffensive("this computer"), false);
  assert.equal(g.isOffensive("que puta"), true);
});

// ---------------------------------------------------------------- New York days
test("the day turns over at midnight New York time, daylight saving included", () => {
  assert.equal(c.nyDay(Date.UTC(2026, 11, 1, 4, 59)), "2026-11-30");
  assert.equal(c.nyDay(Date.UTC(2026, 11, 1, 5, 0)), "2026-12-01");
  assert.equal(c.nextReset(Date.UTC(2026, 11, 1, 15)), Date.UTC(2026, 11, 2, 5)); // EST
  assert.equal(c.nextReset(Date.UTC(2026, 6, 1, 15)), Date.UTC(2026, 6, 2, 4)); // EDT
  assert.equal(c.nextReset(Date.UTC(2026, 2, 8, 12)), Date.UTC(2026, 2, 9, 4)); // spring forward day (23 h)
  assert.equal(c.nextReset(Date.UTC(2026, 10, 1, 12)), Date.UTC(2026, 10, 2, 5)); // fall back day (25 h)
  assert.equal(c.dayBefore("2026-03-01"), "2026-02-28");
  assert.equal(c.dayBefore("2027-01-01"), "2026-12-31");
});

// ---------------------------------------------------------------- board endpoint
test("board POST: progress only from GuidedTrack; join, leave and me from GuidedTrack or the Unstuck page", async () => {
  const PAGE = { origin: "https://programs.clearerthinking.org" };
  let r = await call(board, { body: { action: "join", id: "abcdefgh12", nickname: "Maya" } });
  assert.equal(r.code, 401);
  r = await call(board, { headers: { origin: "https://evil.example" }, body: { action: "join", id: "abcdefgh12", nickname: "Maya" } });
  assert.equal(r.code, 401);
  r = await call(board, { headers: PAGE, body: { action: "progress", id: "abcdefgh12", roundId: "abcdefgh12-1" } });
  assert.equal(r.code, 401, "minutes can never come from a browser");
  assert.equal(commands.length, 0);
  answers = [["ok", "1"]];
  r = await call(board, { headers: { ...PAGE, "x-forwarded-for": "203.0.113.9, 10.0.0.1" }, body: { action: "join", id: "abcdefgh12", nickname: "Maya" } });
  assert.equal(r.body.ok, 1);
  assert.ok(commands[0].includes(`u:ipj:${c.nyDay(Date.now())}:203.0.113.9`), "joins are capped per connection");
});

test("board me: the page learns the person's nickname and minutes", async () => {
  answers = [["Maya", "20", "340"], [""]];
  let r = await call(board, { headers: { origin: "https://programs.clearerthinking.org" }, body: { action: "me", id: "abcdefgh12" } });
  assert.deepEqual([r.body.nickname, r.body.today, r.body.total], ["Maya", 20, 340]);
  r = await call(board, { headers: GT, body: { action: "me", id: "abcdefgh12" } });
  assert.equal(r.body.nickname, "");
});

test("board join refuses a bad nickname before touching Redis, with the same fields GuidedTrack reads", async () => {
  const r = await call(board, { headers: GT, body: { action: "join", id: "abcdefgh12", nickname: "f u c k" } });
  assert.equal(r.body.ok, 0);
  assert.equal(r.body.reason, "offensive");
  for (const k of ["ok", "reason", "message", "nickname", "count", "shown", "needed", "onBoard", "counted"]) assert.ok(k in r.body, k);
  assert.equal(commands.length, 0);
});

test("board join: the cleaned nickname, the backfill and the test space reach the script", async () => {
  answers = [["ok", "3"]];
  const r = await call(board, { headers: GT, body: { action: "join", id: "abcdefgh12", nickname: " Night  Owl ", owlStage: 9, minutes: 30, test: 1 } });
  assert.equal(r.body.ok, 1);
  assert.equal(r.body.nickname, "Night Owl");
  assert.equal(r.body.shown, 1);
  const cmd = commands[0];
  assert.equal(cmd[0], "EVAL");
  assert.equal(cmd[2], "10");
  assert.ok(cmd.slice(3, 12).every((k) => k.startsWith("u:test:") || k.startsWith("u:banned")));
  assert.ok(cmd.slice(3, 12).includes("u:test:hist"), "joining also enters the History list");
  assert.deepEqual(cmd.slice(13), ["abcdefgh12", "nightowl", "Night Owl", "0", "30", "259200", "15", "30"]); // owl 9 is invalid -> 0
});

test("board join: below 3 people the list is not shown yet; a taken nickname gets its message", async () => {
  answers = [["ok", "1"]];
  let r = await call(board, { headers: GT, body: { action: "join", id: "abcdefgh12", nickname: "Maya" } });
  assert.equal(r.body.shown, 0);
  assert.equal(r.body.count, 1);
  answers = [["taken"]];
  r = await call(board, { headers: GT, body: { action: "join", id: "abcdefgh12", nickname: "Maya" } });
  assert.equal(r.body.ok, 0);
  assert.equal(r.body.message, g.NICK_MESSAGES.taken);
});

test("board progress: 10 minutes per round, to Today and History; an invalid round id counts nothing", async () => {
  answers = [["1", "1"], ["0", "0"]];
  let r = await call(board, { headers: GT, body: { action: "progress", id: "abcdefgh12", roundId: "abcdefgh12-4", owlStage: 3, remind: 1 } });
  assert.deepEqual(commands[0].slice(11), ["abcdefgh12", "abcdefgh12-4", "10", "3", "259200", "0", "1"]);
  assert.ok(commands[0].slice(3, 11).includes("u:live:hist"));
  assert.equal(r.body.onBoard, 1);
  assert.equal(r.body.counted, 1);
  r = await call(board, { headers: GT, body: { action: "progress", id: "abcdefgh12", roundId: "bad id!" } });
  assert.equal(commands[1][12], "");
  assert.equal(r.body.onBoard, 0);
});

test("board GET: public, cached at the edge, Today and History lists, the reset time", async () => {
  c._setNow(() => Date.UTC(2026, 11, 1, 15));
  answers = [[2, 1, 0]];
  let r = await call(board, { method: "GET" });
  assert.equal(r.body.count, 2);
  assert.deepEqual(r.body.people, []);
  assert.deepEqual(r.body.history, { count: 1, people: [] });
  assert.equal(r.body.resetsAt, Date.UTC(2026, 11, 2, 5));
  assert.equal(r.body.day, "2026-12-01");
  assert.match(r.headers["Cache-Control"], /s-maxage=60/);
  answers = [[3, 4, 6, "40", "2|Maya", "20", "6|Night Owl", "0", "0|Jo", "900", "1|Ana", "40", "2|Maya", "20", "6|Night Owl", "10", "0|Jo"]];
  r = await call(board, { method: "GET" });
  assert.deepEqual(r.body.people, [
    { rank: 1, nickname: "Maya", minutes: 40, owl: 2 },
    { rank: 2, nickname: "Night Owl", minutes: 20, owl: 6 },
    { rank: 3, nickname: "Jo", minutes: 0, owl: 0 },
  ]);
  assert.equal(r.body.history.count, 4);
  assert.deepEqual(r.body.history.people.map((p) => [p.rank, p.nickname, p.minutes]), [[1, "Ana", 900], [2, "Maya", 40], [3, "Night Owl", 20], [4, "Jo", 10]]);
});

test("board GET survives a Redis failure (empty board, no error page)", async () => {
  c._setFetch(async () => ({ ok: false, status: 429, json: async () => ({ error: "limit" }) }));
  const r = await call(board, { method: "GET" });
  assert.equal(r.code, 200);
  assert.deepEqual(r.body.people, []);
  assert.deepEqual(r.body.history.people, []);
  assert.equal(r.body.error, "unavailable");
});

// ---------------------------------------------------------------- reminders
test("reminder email: yesterday's numbers, a link back, and a one-click stop", () => {
  process.env.REMIND_FROM = "Unstuck <unstuck@mail.example>";
  const e = remind._reminderEmail("a@b.co", "lTOKEN", { minutes: 30, rounds: 3, owl: 6, owls: 1 });
  assert.equal(e.subject, "Yesterday you focused for 30 minutes");
  assert.match(e.text, /finished 3 rounds and grew a full owl: 30 minutes/);
  assert.match(e.text, /only the morning after a day you use Unstuck/);
  assert.match(e.headers["List-Unsubscribe"], /stop=lTOKEN/);
  assert.equal(e.headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click");
  assert.match(remind._reminderEmail("a@b.co", "t", { minutes: 10, rounds: 1, owl: 0, owls: 0 }).text, /finished 1 round: 10 minutes/);
});

test("reminder activity parsing", () => {
  assert.deepEqual(remind._parseActivity(["id1:m", "20", "id1:r", "2", "id1:o", "9", "id1:g", "1", "id2:o", "3"]), {
    id1: { minutes: 20, rounds: 2, owl: 6, owls: 1 }, id2: { minutes: 0, rounds: 0, owl: 3, owls: 0 },
  });
});

test("reminder links: opening them (GET) changes nothing; only the button (POST) acts", async () => {
  const r = await call(remind, { method: "GET", query: { stop: "lAAAAAAAAAAAAAAAAAAAAAAAA" } });
  assert.match(r.body, /<form method="post"/);
  assert.equal(commands.length, 0);
  const r2 = await call(remind, { method: "GET", query: { confirm: "lAAAAAAAAAAAAAAAAAAAAAAAA" } });
  assert.match(r2.body, /Confirm reminders/);
  assert.equal(commands.length, 0);
});

test("reminder cron needs the cron secret", async () => {
  process.env.CRON_SECRET = "cron-secret";
  let r = await call(remind, { method: "GET", query: { cron: "1" } });
  assert.equal(r.code, 401);
  r = await call(remind, { method: "GET", query: { cron: "1" }, headers: { authorization: "Bearer cron-secret" } });
  assert.equal(r.code, 200);
});

test("reminder subscribe: off until Resend is configured, and email addresses are checked", async () => {
  delete process.env.RESEND_API_KEY;
  let r = await call(remind, { headers: GT, body: { action: "subscribe", id: "abcdefgh12", email: "a@b.co" } });
  assert.equal(r.body.reason, "off");
  process.env.RESEND_API_KEY = "re_test";
  r = await call(remind, { headers: GT, body: { action: "subscribe", id: "abcdefgh12", email: "not an email" } });
  assert.equal(r.body.reason, "email");
  assert.equal(r.body.ok, 0);
  delete process.env.RESEND_API_KEY;
});
