// Unstuck's public scoreboard (Igor 2026-12-01): people who opt in get a nickname and appear with their
// owl and their minutes focused (10 per finished round), ranked by minutes, on two tabs:
//   Today    resets at midnight New York time
//   History  all-time total since the person joined; never resets
// Each list is shown only once 3 or more people are on it. Leaving removes the person from both.
//
//   GET  /api/board[?test=1]   public, cached 60 s at Vercel's edge: top 50 of each list + counts + reset time
//   POST /api/board            action = progress: GuidedTrack only (X-Unstuck-Key), after every finished round
//                              action = join | leave | me: the Unstuck page (the scoreboard box), with the
//                              person's private boardId, which GuidedTrack hands to the page (#ut-pass)
//
// Minutes come only from GuidedTrack's progress calls, so they cannot be faked from a browser. The lists
// show only people with at least one finished round, so a nickname registered straight through the API
// never appears; joins are also capped per person and per connection each day.
// Answers are always HTTP 200 with the same fields; only a server failure is a 5xx.
// Every Redis operation is one Lua script (one command), so a finished round costs 1 command.
"use strict";
const c = require("../lib/common.js");
const { checkNickname, NICK_MESSAGES } = require("../lib/guard.js");

const TTL = 3 * 86400; // day keys live 3 days
const ROUND_MINUTES = 10;
const MAX_JOINS_PER_DAY = 15;
const MAX_JOINS_PER_IP_PER_DAY = 30;
const TOP = 50;
const ID_RE = /^[A-Za-z0-9_-]{8,40}$/;

function boardMin() {
  const n = Number(c.env("BOARD_MIN"));
  return Number.isFinite(n) && n >= 1 ? n : 3;
}

function keys(sp, day) {
  const p = `u:${sp}:`;
  return {
    score: `${p}b:${day}`, info: `${p}i:${day}`, rounds: `${p}r:${day}`, act: `${p}a:${day}`,
    hist: `${p}hist`, hinfo: `${p}hinfo`, n2i: `${p}n2i`, i2n: `${p}i2n`, joins: (id) => `${p}j:${day}:${id}`,
    ipJoins: (ip) => `u:ipj:${day}:${ip}`,
    bannedKeys: "u:banned:keys", bannedIds: "u:banned:ids",
  };
}

// KEYS: score info n2i i2n joins bannedKeys bannedIds hist hinfo ipJoins
// ARGV: id key nickname owl backfill ttl maxJoins maxIpJoins
const JOIN = `
local ipn = redis.call('INCR', KEYS[10])
if ipn == 1 then redis.call('EXPIRE', KEYS[10], 86400) end
if ipn > tonumber(ARGV[8]) then return {'limited'} end
if redis.call('SISMEMBER', KEYS[7], ARGV[1]) == 1 then return {'banned'} end
if redis.call('SISMEMBER', KEYS[6], ARGV[2]) == 1 then return {'banned'} end
local n = redis.call('INCR', KEYS[5])
if n == 1 then redis.call('EXPIRE', KEYS[5], ARGV[6]) end
if n > tonumber(ARGV[7]) then return {'limited'} end
local owner = redis.call('HGET', KEYS[3], ARGV[2])
if owner and owner ~= ARGV[1] then return {'taken'} end
local old = redis.call('HGET', KEYS[4], ARGV[1])
if old then
  local oldKey = string.sub(old, 1, string.find(old, '|', 1, true) - 1)
  if oldKey ~= ARGV[2] then redis.call('HDEL', KEYS[3], oldKey) end
end
redis.call('HSET', KEYS[3], ARGV[2], ARGV[1])
redis.call('HSET', KEYS[4], ARGV[1], ARGV[2] .. '|' .. ARGV[3])
if not redis.call('ZSCORE', KEYS[1], ARGV[1]) then redis.call('ZADD', KEYS[1], tonumber(ARGV[5]), ARGV[1]) end
if not redis.call('ZSCORE', KEYS[8], ARGV[1]) then redis.call('ZADD', KEYS[8], tonumber(ARGV[5]), ARGV[1]) end
redis.call('HSET', KEYS[2], ARGV[1], ARGV[4] .. '|' .. ARGV[3])
redis.call('HSET', KEYS[9], ARGV[1], ARGV[4] .. '|' .. ARGV[3])
redis.call('EXPIRE', KEYS[1], ARGV[6])
redis.call('EXPIRE', KEYS[2], ARGV[6])
return {'ok', tostring(redis.call('ZCOUNT', KEYS[1], 1, '+inf'))}
`;

// KEYS: score info rounds i2n act bannedIds hist hinfo
// ARGV: id roundId minutes owl ttl owlsGrown remind
const PROGRESS = `
local added = 0
if ARGV[2] ~= '' then
  added = redis.call('SADD', KEYS[3], ARGV[2])
  redis.call('EXPIRE', KEYS[3], ARGV[5])
end
local onBoard = 0
local v = redis.call('HGET', KEYS[4], ARGV[1])
if v and redis.call('SISMEMBER', KEYS[6], ARGV[1]) == 0 then
  onBoard = 1
  local nick = string.sub(v, string.find(v, '|', 1, true) + 1)
  if added == 1 then
    redis.call('ZINCRBY', KEYS[1], ARGV[3], ARGV[1])
    redis.call('ZINCRBY', KEYS[7], ARGV[3], ARGV[1])
  else
    redis.call('ZADD', KEYS[1], 'NX', 0, ARGV[1])
  end
  redis.call('HSET', KEYS[2], ARGV[1], ARGV[4] .. '|' .. nick)
  redis.call('HSET', KEYS[8], ARGV[1], ARGV[4] .. '|' .. nick)
  redis.call('EXPIRE', KEYS[1], ARGV[5])
  redis.call('EXPIRE', KEYS[2], ARGV[5])
end
if ARGV[7] == '1' then
  if added == 1 then
    redis.call('HINCRBY', KEYS[5], ARGV[1] .. ':m', ARGV[3])
    redis.call('HINCRBY', KEYS[5], ARGV[1] .. ':r', 1)
  end
  if redis.call('HEXISTS', KEYS[5], ARGV[1] .. ':r') == 1 then
    redis.call('HSET', KEYS[5], ARGV[1] .. ':o', ARGV[4], ARGV[1] .. ':g', ARGV[6])
    redis.call('EXPIRE', KEYS[5], ARGV[5])
  end
end
return {tostring(onBoard), tostring(added)}
`;

// KEYS: score info n2i i2n hist hinfo     ARGV: id
const LEAVE = `
local v = redis.call('HGET', KEYS[4], ARGV[1])
if v then redis.call('HDEL', KEYS[3], string.sub(v, 1, string.find(v, '|', 1, true) - 1)) end
redis.call('HDEL', KEYS[4], ARGV[1])
redis.call('ZREM', KEYS[1], ARGV[1])
redis.call('HDEL', KEYS[2], ARGV[1])
redis.call('ZREM', KEYS[5], ARGV[1])
redis.call('HDEL', KEYS[6], ARGV[1])
return 1
`;

// KEYS: score info hist hinfo     ARGV: top min
// Returns {todayCount, histCount, todayN, minutes, info, ..., minutes, info, ...}. Only people with at least
// one finished round count; lists below the minimum are left out, so no name shows until enough are there.
const READ = `
local function top(z, h)
  local count = redis.call('ZCOUNT', z, 1, '+inf')
  local out = {}
  if count >= tonumber(ARGV[2]) then
    local rows = redis.call('ZREVRANGEBYSCORE', z, '+inf', 1, 'WITHSCORES', 'LIMIT', 0, tonumber(ARGV[1]))
    for i = 1, #rows, 2 do
      out[#out + 1] = rows[i + 1]
      out[#out + 1] = redis.call('HGET', h, rows[i]) or ''
    end
  end
  return count, out
end
local tc, t = top(KEYS[1], KEYS[2])
local hc, h = top(KEYS[3], KEYS[4])
local res = {tc, hc, #t}
for i = 1, #t do res[#res + 1] = t[i] end
for i = 1, #h do res[#res + 1] = h[i] end
return res
`;

function owlOf(v) {
  const n = Math.round(Number(v));
  return Number.isFinite(n) && n >= 0 && n <= 6 ? n : 0;
}
function wholeNumber(v, max) {
  const n = Math.floor(Number(v));
  return Number.isFinite(n) && n >= 0 ? Math.min(n, max) : 0;
}

// KEYS: i2n score hist     ARGV: id
const ME = `
local v = redis.call('HGET', KEYS[1], ARGV[1])
if not v then return {''} end
return {string.sub(v, string.find(v, '|', 1, true) + 1), redis.call('ZSCORE', KEYS[2], ARGV[1]) or '0', redis.call('ZSCORE', KEYS[3], ARGV[1]) or '0'}
`;

async function join(b, sp, day, ip) {
  const id = String(b.id || "");
  if (!ID_RE.test(id)) return { ok: false, reason: "id", message: "Something went wrong. Try again." };
  const check = checkNickname(b.nickname);
  if (!check.ok) return { ok: false, reason: check.reason, message: NICK_MESSAGES[check.reason] };
  const k = keys(sp, day);
  const backfill = wholeNumber(b.minutes, 24 * 60);
  const r = await c.evalScript(JOIN, [k.score, k.info, k.n2i, k.i2n, k.joins(id), k.bannedKeys, k.bannedIds, k.hist, k.hinfo, k.ipJoins(ip)],
    [id, check.key, check.nickname, owlOf(b.owlStage), backfill, TTL, MAX_JOINS_PER_DAY, MAX_JOINS_PER_IP_PER_DAY]);
  if (r[0] !== "ok") return { ok: false, reason: r[0], message: NICK_MESSAGES[r[0]] || NICK_MESSAGES.banned };
  const count = Number(r[1]);
  return { ok: true, nickname: check.nickname, count, shown: count >= boardMin(), needed: boardMin() };
}

async function progress(b, sp, day) {
  const id = String(b.id || "");
  if (!ID_RE.test(id)) return { ok: false, reason: "id" };
  const roundId = /^[A-Za-z0-9_-]{1,60}$/.test(String(b.roundId || "")) ? String(b.roundId) : "";
  const k = keys(sp, day);
  const r = await c.evalScript(PROGRESS, [k.score, k.info, k.rounds, k.i2n, k.act, k.bannedIds, k.hist, k.hinfo],
    [id, roundId, ROUND_MINUTES, owlOf(b.owlStage), TTL, wholeNumber(b.owlsGrown, 99), b.remind == 1 ? "1" : "0"]);
  return { ok: true, onBoard: r[0] === "1", counted: r[1] === "1" };
}

async function me(b, sp, day) {
  const id = String(b.id || "");
  if (!ID_RE.test(id)) return { ok: false, reason: "id" };
  const k = keys(sp, day);
  const r = await c.evalScript(ME, [k.i2n, k.score, k.hist], [id]);
  return { ok: true, nickname: String(r[0] || ""), today: Math.round(Number(r[1] || 0)), total: Math.round(Number(r[2] || 0)) };
}

async function leave(b, sp, day) {
  const id = String(b.id || "");
  if (!ID_RE.test(id)) return { ok: false, reason: "id" };
  const k = keys(sp, day);
  await c.evalScript(LEAVE, [k.score, k.info, k.n2i, k.i2n, k.hist, k.hinfo], [id]);
  return { ok: true };
}

function rows(flat) {
  const people = [];
  for (let i = 0; i < flat.length; i += 2) {
    const info = String(flat[i + 1] || "");
    const sep = info.indexOf("|");
    if (sep < 0) continue;
    people.push({ rank: people.length + 1, nickname: info.slice(sep + 1), minutes: Math.round(Number(flat[i])), owl: owlOf(info.slice(0, sep)) });
  }
  return people;
}

async function read(sp, day) {
  const k = keys(sp, day);
  const r = await c.evalScript(READ, [k.score, k.info, k.hist, k.hinfo], [TOP, boardMin()]);
  const n = Number(r[2]);
  return {
    count: Number(r[0]), people: rows(r.slice(3, 3 + n)),
    history: { count: Number(r[1]), people: rows(r.slice(3 + n)) },
  };
}

// GuidedTrack tests flags with "= 1", so true/false become 1/0.
function forGuidedTrack(o) {
  const out = {};
  for (const [k, v] of Object.entries(o)) out[k] = typeof v === "boolean" ? (v ? 1 : 0) : v;
  return out;
}

async function handler(req, res) {
  c.cors(req, res, "GET, POST, OPTIONS");
  if (req.method === "OPTIONS") return res.status(204).end();
  const t = c.now();
  const day = c.nyDay(t);

  if (req.method === "GET") {
    const sp = c.space(req.query && req.query.test);
    const base = {
      day, now: t, resetsAt: c.nextReset(t), needed: boardMin(),
      features: { board: !!c.redisConfig(), reminders: !!c.redisConfig() && !!c.env("RESEND_API_KEY") && !!c.env("REMIND_FROM") },
    };
    const empty = { count: 0, people: [], history: { count: 0, people: [] } };
    if (!c.redisConfig()) {
      res.setHeader("Cache-Control", "public, s-maxage=60");
      return res.status(200).json({ ...base, ...empty });
    }
    try {
      const board = await read(sp, day);
      // One Redis read per edge region per minute, however many people are watching.
      res.setHeader("Cache-Control", "public, max-age=20, s-maxage=60, stale-while-revalidate=60");
      return res.status(200).json({ ...base, ...board });
    } catch (err) {
      console.error("board read", err.message);
      res.setHeader("Cache-Control", "public, s-maxage=30");
      return res.status(200).json({ ...base, ...empty, error: "unavailable" });
    }
  }

  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });
  const b = c.body(req);
  const action = String(b.action || "");
  const gt = c.fromGuidedTrack(req);
  // progress only from GuidedTrack; the rest from GuidedTrack or the Unstuck page.
  if (action === "progress" ? !gt : !(gt || c.allowedOrigin(req.headers.origin))) return res.status(401).json({ error: "Unauthorized" });
  if (!c.redisConfig()) return res.status(503).json({ error: "Board not configured" });
  const sp = c.space(b.test);
  const ip = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim() || "unknown";
  try {
    const out = action === "join" ? await join(b, sp, day, ip)
      : action === "progress" ? await progress(b, sp, day)
      : action === "leave" ? await leave(b, sp, day)
      : action === "me" ? await me(b, sp, day)
      : null;
    if (!out) return res.status(400).json({ error: "Unknown action" });
    return res.status(200).json(forGuidedTrack({ ok: false, reason: "", message: "", nickname: "", count: 0, shown: false, needed: boardMin(), onBoard: false, counted: false, ...out }));
  } catch (err) {
    console.error("board", err.message);
    return res.status(500).json({ error: "Board unavailable" });
  }
}

module.exports = handler;
module.exports._scripts = { JOIN, PROGRESS, LEAVE, READ, ME };
module.exports._keys = keys;
