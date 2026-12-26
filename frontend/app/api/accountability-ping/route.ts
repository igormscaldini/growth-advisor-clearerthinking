// GET /api/accountability-ping: starts the sending of the accountability partner intros
// (accountability_pairs.py send --round due, workflow accountability-pairs.yml) on a round's day
// (Vercel Cron, frontend/vercel.json: 16:55 and 17:55 UTC on Jan 4 = 11:55am and 12:55pm US Eastern).
//
// GitHub's own schedule fires this repo's workflows hours late, so the send is started from here;
// the workflow's schedule is only a fallback. The script decides everything: it waits for the
// round's send time (12pm ET), sends each pair once, and does nothing on any other day, so a
// second start or a stray call is harmless. Sends GitHub nothing but "run the send step".
//
// Vercel env (production): CRON_SECRET (Vercel Cron's Bearer token), TASK_BOT_GITHUB_TOKEN.
// Delete this route and its line in vercel.json after the last round.

import { dispatchWorkflow } from "@/lib/github-actions";
import { bearerOk } from "@/lib/task-ping";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  if (!bearerOk(request.headers.get("authorization"), process.env.CRON_SECRET)) {
    return new Response("Unauthorized", { status: 401 });
  }
  const token = process.env.TASK_BOT_GITHUB_TOKEN;
  if (!token) return Response.json({ ok: false, started: false, reason: "TASK_BOT_GITHUB_TOKEN is not set" });
  try {
    await dispatchWorkflow(token, "accountability-pairs.yml", { step: "send", round: "due" });
    return Response.json({ ok: true, started: true });
  } catch (err) {
    console.error("accountability-ping", err instanceof Error ? err.message : err);
    return Response.json({ ok: false, started: false, reason: "dispatch failed, see the function log" }, { status: 502 });
  }
}
