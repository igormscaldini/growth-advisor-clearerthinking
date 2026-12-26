// Calls to this repo's GitHub Actions workflows, shared by the Vercel Cron routes that start bots
// (api/task-bot-ping, api/inbox-drafts-ping, api/accountability-ping). Uses TASK_BOT_GITHUB_TOKEN: fine-grained, this
// repository only, Actions: read and write (bots/set_task_bot_secrets.sh).

const REPO = "igormscaldini/growth-advisor-clearerthinking";

export async function githubWorkflow(token: string, workflow: string, path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${workflow}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "ct-bot-ping",
      "Content-Type": "application/json",
    },
    cache: "no-store",
  });
}

/** Start a workflow_dispatch run of `workflow` on main, with its inputs if any. Throws unless GitHub accepted it. */
export async function dispatchWorkflow(token: string, workflow: string, inputs?: Record<string, string>): Promise<void> {
  const body = inputs ? { ref: "main", inputs } : { ref: "main" };
  const res = await githubWorkflow(token, workflow, "/dispatches", { method: "POST", body: JSON.stringify(body) });
  if (res.status !== 204) throw new Error(`github dispatch ${workflow}: ${res.status}`);
}
