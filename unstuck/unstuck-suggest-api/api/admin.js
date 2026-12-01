// Moderation for the Unstuck scoreboard. Header X-Admin-Key must equal BOARD_ADMIN_KEY (kept locally in
// .env.board-admin, gitignored). See the README for ready-to-paste commands.
//
//   POST /api/admin { action: "ban", nickname, test? }     removes the person from Today and History
//                                                          and blocks the nickname and the person
//   POST /api/admin { action: "unban", nickname, test? }   unblocks the nickname
"use strict";
const c = require("../lib/common.js");
const { squash } = require("../lib/guard.js");
const board = require("./board.js");

async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "Method not allowed" });
  if (!c.sameSecret(req.headers["x-admin-key"], c.env("BOARD_ADMIN_KEY"))) return res.status(401).json({ error: "Unauthorized" });
  const b = c.body(req);
  const sp = c.space(b.test);
  const key = squash(String(b.nickname || ""));
  if (!key) return res.status(400).json({ error: "Missing nickname" });
  try {
    if (b.action === "unban") {
      await c.redis(["SREM", "u:banned:keys", key]);
      return res.status(200).json({ ok: true });
    }
    if (b.action === "ban") {
      const id = await c.redis(["HGET", `u:${sp}:n2i`, key]);
      await c.redis(["SADD", "u:banned:keys", key]);
      if (id) {
        await c.redis(["SADD", "u:banned:ids", String(id)]);
        const k = board._keys(sp, c.nyDay(c.now()));
        await c.evalScript(board._scripts.LEAVE, [k.score, k.info, k.n2i, k.i2n, k.hist, k.hinfo], [String(id)]);
      }
      return res.status(200).json({ ok: true, note: id ? "removed and banned" : "nickname blocked (nobody was using it)" });
    }
    return res.status(400).json({ error: "Unknown action" });
  } catch (err) {
    console.error("admin", err.message);
    return res.status(500).json({ error: err.message });
  }
}

module.exports = handler;
