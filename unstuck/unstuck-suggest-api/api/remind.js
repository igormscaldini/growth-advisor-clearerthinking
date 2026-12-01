// Unstuck's email reminders (Igor 2026-12-01): the morning after a day someone finished at least one
// round, an email with that day's progress and a nudge to do another round. No use, no email. Double
// opt-in, one-click stop, optional Clearer Thinking newsletter (unticked by default).
//
//   POST /api/remind                    GuidedTrack only: { action: subscribe | stop | status, id, ... }
//   GET  /api/remind?confirm=TOKEN      page with a Confirm button (POST); scanners that open every
//   GET  /api/remind?stop=TOKEN         link in an email therefore never confirm or unsubscribe anyone
//   POST /api/remind?confirm=TOKEN      confirms (the button)
//   POST /api/remind?stop=TOKEN         stops (the button, and RFC 8058 one-click from mail apps)
//   GET  /api/remind?cron=1             Vercel Cron once a day (Authorization: Bearer CRON_SECRET)
//
// Email goes through Resend (RESEND_API_KEY, REMIND_FROM). Resend's free plan sends 100 emails a day,
// so REMIND_DAILY_CAP (default 95) caps confirmations + reminders together; raise it with the plan.
"use strict";
const c = require("../lib/common.js");

const PAGE_URL = "https://programs.clearerthinking.org/unstuck/";
const API_URL = "https://unstuck-suggest-api.vercel.app/api/remind";
// The owl card's stage names (owlLabels in guidedtrack/Unstuck - owl.gt), as phrases.
const OWL_NAMES = ["an egg", "a cracking egg", "a hatchling", "a chick", "a fledgling", "a young owl", "a full-grown owl"];
const ID_RE = /^[A-Za-z0-9_-]{8,40}$/;
const EMAIL_RE = /^[^\s@<>"'|,;:()\[\]\\]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$/;
const PENDING_TTL = 2 * 86400;

let fetchImpl = (...a) => fetch(...a);

function dailyCap() {
  const n = Number(c.env("REMIND_DAILY_CAP"));
  return Number.isFinite(n) && n > 0 ? n : 95;
}
function keys(sp) {
  const p = `u:${sp}:m:`;
  return {
    subs: `${p}subs`, tok: `${p}tok`, e2i: `${p}e2i`, pend: (t) => `${p}pend:${t}`, idPend: (id) => `${p}idpend:${id}`,
    tries: (id, day) => `${p}tries:${day}:${id}`, sent: (day) => `${p}sent:${day}`, act: (day) => `u:${sp}:a:${day}`,
    mails: (day) => `u:mails:${day}`,
  };
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

// Reserve n emails from today's budget; returns how many may go out.
async function reserve(n, day) {
  const k = `u:mails:${day}`;
  const used = Number(await c.redis(["INCRBY", k, n]));
  await c.redis(["EXPIRE", k, 3 * 86400]);
  const over = Math.max(0, used - dailyCap());
  if (over > 0) await c.redis(["DECRBY", k, Math.min(over, n)]);
  return Math.max(0, n - over);
}

async function sendEmails(list) {
  if (!list.length) return [];
  const r = await fetchImpl("https://api.resend.com/emails/batch", {
    method: "POST",
    headers: { Authorization: `Bearer ${c.env("RESEND_API_KEY")}`, "Content-Type": "application/json" },
    body: JSON.stringify(list),
  });
  if (!r.ok) throw new Error(`resend ${r.status} ${(await r.text()).slice(0, 200)}`);
  return list;
}

function frame(inner) {
  return `<div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;color:#303030;font-size:16px;line-height:1.5">${inner}
<p style="font-size:13px;color:#737373;margin-top:28px">Unstuck is a free tool by Clearer Thinking, a not-for-profit project.</p></div>`;
}
function button(href, label) {
  return `<p style="margin:22px 0"><a href="${esc(href)}" style="background:#0885f8;color:#fff;text-decoration:none;padding:12px 22px;border-radius:10px;font-weight:600;display:inline-block">${esc(label)}</a></p>`;
}

function confirmEmail(email, token) {
  const link = `${API_URL}?confirm=${token}`;
  return {
    from: c.env("REMIND_FROM"), to: [email], reply_to: "info@clearerthinking.org",
    subject: "Confirm your Unstuck reminders",
    html: frame(`<p>Confirm and we'll email you the morning after each day you use Unstuck, with what you got done and a nudge to do one more round.</p>
${button(link, "Confirm reminders")}
<p>No email on days you don't use it, and you can stop anytime with one click.</p>
<p style="color:#737373">If you didn't ask for this, ignore this email and nothing will happen.</p>`),
    text: `Confirm your Unstuck reminders: ${link}\n\nWe'll email you the morning after each day you use Unstuck. No email on days you don't use it, and you can stop anytime with one click. If you didn't ask for this, ignore this email.`,
  };
}

// The reminder itself, from one person's activity of one day.
function reminderEmail(email, stopToken, a) {
  const stop = `${API_URL}?stop=${stopToken}`;
  const open = `${PAGE_URL}?src=reminder&utm_source=unstuck_reminder&utm_medium=email`;
  const rounds = a.rounds === 1 ? "1 round" : `${a.rounds} rounds`;
  const grown = a.owls > 0 ? ` and grew ${a.owls === 1 ? "a full owl" : `${a.owls} full owls`}` : "";
  const owl = OWL_NAMES[a.owl] || OWL_NAMES[0];
  return {
    from: c.env("REMIND_FROM"), to: [email], reply_to: "info@clearerthinking.org",
    subject: `Yesterday you focused for ${a.minutes} minutes`,
    headers: { "List-Unsubscribe": `<${stop}>`, "List-Unsubscribe-Post": "List-Unsubscribe=One-Click" },
    html: frame(`<p>Yesterday on Unstuck you finished ${rounds}${grown}: ${a.minutes} minutes of focused work. Your owl is ${owl} right now.</p>
<p>Starting is usually the hardest part, and yesterday you started. One 10-minute round today keeps it going.</p>
${button(open, "Do a round now")}
<p style="font-size:13px;color:#737373">You get this email only the morning after a day you use Unstuck. <a href="${esc(stop)}" style="color:#737373">Stop these emails</a>.</p>`),
    text: `Yesterday on Unstuck you finished ${rounds}${grown}: ${a.minutes} minutes of focused work. Your owl is ${owl} right now.\n\nStarting is usually the hardest part, and yesterday you started. One 10-minute round today keeps it going: ${open}\n\nYou get this email only the morning after a day you use Unstuck. Stop these emails: ${stop}`,
  };
}

// ---- GuidedTrack actions
async function subscribe(b, sp, day) {
  const id = String(b.id || "");
  const email = String(b.email || "").trim().toLowerCase();
  if (!ID_RE.test(id)) return { ok: false, reason: "id", message: "Something went wrong. Try again." };
  if (!EMAIL_RE.test(email) || email.length > 120) return { ok: false, reason: "email", message: "That doesn't look like an email address. Check it and try again." };
  const k = keys(sp);
  const tries = Number(await c.redis(["INCR", k.tries(id, day)]));
  await c.redis(["EXPIRE", k.tries(id, day), 86400]);
  if (tries > 4) return { ok: false, reason: "limited", message: "Too many tries today. Try again tomorrow." };
  if ((await reserve(1, day)) < 1) return { ok: false, reason: "busy", message: "We've sent all the emails we can today. Try again tomorrow." };
  const token = (sp === "test" ? "t" : "l") + c.randomId(18);
  await c.redis(["SET", k.pend(token), `${id}|${email}|${b.newsletter == 1 ? 1 : 0}`, "EX", PENDING_TTL]);
  await c.redis(["SET", k.idPend(id), email, "EX", PENDING_TTL]);
  await sendEmails([confirmEmail(email, token)]);
  return { ok: true, state: "pending", email };
}

async function status(b, sp) {
  const id = String(b.id || "");
  if (!ID_RE.test(id)) return { ok: false, state: "none", email: "" };
  const k = keys(sp);
  const sub = await c.redis(["HGET", k.subs, id]);
  if (sub) return { ok: true, state: "on", email: String(sub).split("|")[0] };
  const pend = await c.redis(["GET", k.idPend(id)]);
  return pend ? { ok: true, state: "pending", email: String(pend) } : { ok: true, state: "none", email: "" };
}

async function stopById(id, sp) {
  const k = keys(sp);
  const sub = await c.redis(["HGET", k.subs, id]);
  if (sub) {
    const [email, token] = String(sub).split("|");
    await c.redis(["HDEL", k.tok, token]);
    await c.redis(["HDEL", k.e2i, email]);
    await c.redis(["HDEL", k.subs, id]);
  }
  await c.redis(["DEL", k.idPend(id)]);
}

// ---- Links in emails
function spaceOfToken(token) {
  return String(token).startsWith("t") ? "test" : "live";
}

async function confirm(token) {
  if (!/^[lt][A-Za-z0-9_-]{20,40}$/.test(token)) return null;
  const sp = spaceOfToken(token);
  const k = keys(sp);
  const raw = await c.redis(["GET", k.pend(token)]);
  if (!raw) return null;
  const [id, email, news] = String(raw).split("|");
  const old = await c.redis(["HGET", k.e2i, email]);
  if (old && old !== id) await stopById(old, sp); // the newest device wins
  await stopById(id, sp);
  const stopToken = (sp === "test" ? "t" : "l") + c.randomId(18);
  await c.redis(["HSET", k.subs, id, `${email}|${stopToken}`]);
  await c.redis(["HSET", k.tok, stopToken, id]);
  await c.redis(["HSET", k.e2i, email, id]);
  await c.redis(["DEL", k.pend(token)]);
  if (news === "1" && sp === "live") await addToNewsletter(email);
  return { email };
}

async function addToNewsletter(email) {
  const key = c.env("BEEHIIV_API_KEY");
  const pub = c.env("BEEHIIV_PUBLICATION_ID");
  if (!key || !pub) return;
  try {
    const r = await fetchImpl(`https://api.beehiiv.com/v2/publications/${pub}/subscriptions`, {
      method: "POST",
      headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
      body: JSON.stringify({ email, reactivate_existing: false, send_welcome_email: true, utm_source: "unstuck", utm_medium: "tool", utm_campaign: "reminder_signup" }),
    });
    if (!r.ok) console.error("beehiiv", r.status);
  } catch (err) {
    console.error("beehiiv", err.message);
  }
}

async function stopByToken(token) {
  if (!/^[lt][A-Za-z0-9_-]{20,40}$/.test(token)) return false;
  const sp = spaceOfToken(token);
  const id = await c.redis(["HGET", keys(sp).tok, token]);
  if (!id) return false;
  await stopById(String(id), sp);
  return true;
}

function page(title, inner) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex"><title>${esc(title)}</title></head>
<body style="margin:0;background:#f9f1e3">${frame(`<h1 style="font-size:24px;color:#233b47">${esc(title)}</h1>${inner}`)}</body></html>`;
}
function formPage(title, text, param, token, label) {
  return page(title, `<p>${esc(text)}</p><form method="post" action="${API_URL}?${param}=${esc(token)}"><button type="submit" style="background:#0885f8;color:#fff;border:0;padding:12px 22px;border-radius:10px;font-size:16px;font-weight:600;cursor:pointer">${esc(label)}</button></form>`);
}

// ---- The daily send
function parseActivity(hash) {
  const out = {};
  const flat = Array.isArray(hash) ? hash : Object.entries(hash || {}).flat();
  for (let i = 0; i < flat.length; i += 2) {
    const [id, field] = String(flat[i]).split(":");
    out[id] = out[id] || { minutes: 0, rounds: 0, owl: 0, owls: 0 };
    const v = Number(flat[i + 1]) || 0;
    if (field === "m") out[id].minutes = v;
    if (field === "r") out[id].rounds = v;
    if (field === "o") out[id].owl = Math.min(6, Math.max(0, v));
    if (field === "g") out[id].owls = v;
  }
  return out;
}

async function cron(sp, t) {
  const day = c.dayBefore(c.nyDay(t));
  const today = c.nyDay(t);
  const k = keys(sp);
  const act = parseActivity(await c.redis(["HGETALL", k.act(day)]));
  const ids = Object.keys(act).filter((id) => act[id].rounds > 0);
  if (!ids.length) return { day, active: 0, sent: 0 };
  const subs = await c.redis(["HMGET", k.subs, ...ids]);
  const due = [];
  ids.forEach((id, i) => { if (subs[i]) due.push({ id, sub: String(subs[i]) }); });
  const done = due.length ? await c.redis(["SMISMEMBER", k.sent(day), ...due.map((d) => d.id)]) : [];
  const todo = due.filter((_, i) => Number(done[i]) !== 1);
  let sent = 0;
  for (let i = 0; i < todo.length; i += 100) {
    const chunk = todo.slice(i, i + 100);
    const allowed = await reserve(chunk.length, today);
    const go = chunk.slice(0, allowed);
    if (!go.length) break;
    await sendEmails(go.map(({ id, sub }) => { const [email, token] = sub.split("|"); return reminderEmail(email, token, act[id]); }));
    await c.redis(["SADD", k.sent(day), ...go.map((d) => d.id)]);
    await c.redis(["EXPIRE", k.sent(day), 3 * 86400]);
    sent += go.length;
    if (go.length < chunk.length) break;
  }
  return { day, active: ids.length, subscribed: due.length, sent, capped: todo.length - sent };
}

async function handler(req, res) {
  c.cors(req, res, "POST, OPTIONS");
  if (req.method === "OPTIONS") return res.status(204).end();
  const q = req.query || {};
  const t = c.now();
  const ready = !!c.redisConfig() && !!c.env("RESEND_API_KEY") && !!c.env("REMIND_FROM");
  try {
    if (q.cron) {
      if (!c.sameSecret(req.headers.authorization, `Bearer ${c.env("CRON_SECRET")}`)) return res.status(401).json({ error: "Unauthorized" });
      if (!ready) return res.status(200).json({ skipped: "not configured" });
      return res.status(200).json(await cron(c.space(q.test), t));
    }
    if (q.confirm) {
      const token = String(q.confirm);
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      if (req.method === "GET") return res.status(200).send(formPage("Confirm your reminders", "Press the button to start your Unstuck reminders. You'll only get one the morning after a day you use Unstuck.", "confirm", token, "Confirm reminders"));
      const ok = await confirm(token);
      return res.status(ok ? 200 : 404).send(ok
        ? page("You're all set", `<p>Reminders will go to ${esc(ok.email)}, only on mornings after you use Unstuck. Every email has a link to stop them.</p><p><a href="${PAGE_URL}">Back to Unstuck</a></p>`)
        : page("This link has expired", `<p>Ask for reminders again from Unstuck (the bell icon).</p><p><a href="${PAGE_URL}">Back to Unstuck</a></p>`));
    }
    if (q.stop) {
      const token = String(q.stop);
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      if (req.method === "GET") return res.status(200).send(formPage("Stop your reminders?", "You won't get any more Unstuck reminder emails.", "stop", token, "Stop reminders"));
      await stopByToken(token);
      return res.status(200).send(page("Reminders stopped", `<p>You won't get any more Unstuck reminders. You can turn them back on from Unstuck (the bell icon).</p><p><a href="${PAGE_URL}">Back to Unstuck</a></p>`));
    }
    if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });
    if (!c.fromGuidedTrack(req)) return res.status(401).json({ error: "Unauthorized" });
    const b = c.body(req);
    const sp = c.space(b.test);
    const base = { ok: 0, reason: "", message: "", state: "none", email: "" };
    let out;
    if (b.action === "status") out = await status(b, sp);
    else if (!ready) out = { ok: false, reason: "off", message: "Email reminders aren't available yet." };
    else if (b.action === "subscribe") out = await subscribe(b, sp, c.nyDay(t));
    else if (b.action === "stop") { await stopById(String(b.id || ""), sp); out = { ok: true, state: "none" }; }
    else return res.status(400).json({ error: "Unknown action" });
    out.ok = out.ok ? 1 : 0;
    return res.status(200).json({ ...base, ...out });
  } catch (err) {
    console.error("remind", err.message);
    return res.status(500).json({ error: "Reminders unavailable" });
  }
}

module.exports = handler;
module.exports._reminderEmail = reminderEmail;
module.exports._confirmEmail = confirmEmail;
module.exports._parseActivity = parseActivity;
module.exports._setFetch = (fn) => { fetchImpl = fn || ((...a) => fetch(...a)); };
