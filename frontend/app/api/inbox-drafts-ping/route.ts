// GET /api/inbox-drafts-ping: starts the daily inbox drafter (inbox_drafter.py, workflow
// inbox-drafts.yml) at 09:00 UTC = 6 AM Sao Paulo (Vercel Cron, frontend/vercel.json).
//
// GitHub's own schedule fires this repo's workflows hours late, so the morning run is started
// from here; the workflow's schedule is only a fallback (a second run finds nothing new: every
// email it looked at is labelled). Sends GitHub nothing but "run the workflow".
//
// Vercel env (production): CRON_SECRET (Vercel Cron's Bearer token), TASK_BOT_GITHUB_TOKEN.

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
    await dispatchWorkflow(token, "inbox-drafts.yml");
    return Response.json({ ok: true, started: true });
  } catch (err) {
    console.error("inbox-drafts-ping", err instanceof Error ? err.message : err);
    return Response.json({ ok: false, started: false, reason: "dispatch failed, see the function log" }, { status: 502 });
  }
}
