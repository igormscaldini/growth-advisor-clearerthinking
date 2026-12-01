// Shared helpers for the community endpoints (board, remind, admin): env, the GuidedTrack
// key check, CORS for the Unstuck page, New York days and the Upstash Redis client.
"use strict";
const crypto = require("crypto");

function env(name) {
  return String(process.env[name] || "").trim();
}

function sameSecret(given, expected) {
  if (typeof given !== "string" || !expected) return false;
  const a = Buffer.from(given);
  const b = Buffer.from(expected);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

// Calls relayed by the GuidedTrack service "unstuckSuggest" (its server adds X-Unstuck-Key).
function fromGuidedTrack(req) {
  return sameSecret(req.headers["x-unstuck-key"], env("UNSTUCK_GT_KEY"));
}

// The Unstuck page, the team repo's Vercel previews and local dev servers.
function allowedOrigin(origin) {
  if (!origin) return false;
  if (origin === "https://programs.clearerthinking.org") return true;
  if (/^https:\/\/clearer-thinking-programs-static[a-z0-9-]*\.vercel\.app$/.test(origin)) return true;
  return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
}

function cors(req, res, methods) {
  const origin = req.headers.origin;
  if (allowedOrigin(origin)) {
    res.setHeader("Access-Control-Allow-Origin", origin);
    res.setHeader("Vary", "Origin");
  }
  res.setHeader("Access-Control-Allow-Methods", methods);
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
}

function body(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") {
    try { return JSON.parse(req.body); } catch { return {}; }
  }
  return {};
}

// "test" for GuidedTrack runs with ?fast=1 (and the page opened with ?fast=1): a separate board
// and reminder list, so testing never shows up on the real ones.
function space(value) {
  return value === 1 || value === "1" || value === true || value === "true" ? "test" : "live";
}

// ---- New York days. The board and the reminders turn over at midnight in
// New York (Igor 2026-12-01), including on daylight-saving days.
const TZ = "America/New_York";
const fmt = new Intl.DateTimeFormat("en-CA", {
  timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
function parts(ms) {
  const o = {};
  for (const p of fmt.formatToParts(new Date(ms))) o[p.type] = p.value;
  return o;
}
function nyDay(ms) {
  const p = parts(ms);
  return `${p.year}-${p.month}-${p.day}`;
}
function wallSeconds(ms) {
  const p = parts(ms);
  return Number(p.hour) * 3600 + Number(p.minute) * 60 + Number(p.second);
}
// The next instant (ms) at which the New York clock reads 00:00:00.
function nextReset(ms) {
  let t = Math.floor(ms / 1000) * 1000 + (86400 - wallSeconds(ms)) * 1000;
  for (let i = 0; i < 3; i++) {
    const w = wallSeconds(t);
    if (w === 0) break;
    t += (w > 43200 ? 86400 - w : -w) * 1000;
  }
  return t;
}
function dayBefore(day) {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d - 1)).toISOString().slice(0, 10);
}

let now = () => Date.now();

// ---- Upstash Redis over REST (one HTTP call per command; scripts run as one EVAL).
let fetchImpl = (...a) => fetch(...a);
function redisConfig() {
  const url = env("KV_REST_API_URL") || env("UPSTASH_REDIS_REST_URL");
  const token = env("KV_REST_API_TOKEN") || env("UPSTASH_REDIS_REST_TOKEN");
  return url && token ? { url, token } : null;
}
async function redis(command) {
  const c = redisConfig();
  if (!c) throw new Error("redis not configured");
  const r = await fetchImpl(c.url, {
    method: "POST",
    headers: { Authorization: `Bearer ${c.token}`, "Content-Type": "application/json" },
    body: JSON.stringify(command.map((x) => String(x))),
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(`redis ${r.status} ${j.error || ""}`.trim());
  return j.result;
}
function evalScript(script, keys, args) {
  return redis(["EVAL", script, keys.length, ...keys, ...args]);
}

function randomId(bytes = 12) {
  return crypto.randomBytes(bytes).toString("base64url");
}

module.exports = {
  env, sameSecret, fromGuidedTrack, allowedOrigin, cors, body, space,
  nyDay, nextReset, dayBefore, wallSeconds, redis, evalScript, randomId, redisConfig,
  now: () => now(),
  _setNow: (fn) => { now = fn || (() => Date.now()); },
  _setFetch: (fn) => { fetchImpl = fn || ((...a) => fetch(...a)); },
};
