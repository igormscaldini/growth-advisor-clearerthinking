"""Permission guard of the Mac task runner (task_mac.py): one decision per tool call.

An emailed task that runs on Igor's Mac is a headless Claude Code session in his master folder.
Claude Code runs this file as a PreToolUse hook before EVERY tool call of that session, and the
answer printed here ("allow" or "deny") is what happens: the session runs in dontAsk mode, so a
call nobody allows is refused, and a "deny" from a hook beats every allow rule. The limits are
therefore code, not prompt (Igor's choices, 2026-12-20):

  locked     the email carries text written by other people (a forward, a quoted reply). Until
             Igor replies yes the session may only READ files in the folder: no commands, no
             edits, no internet, no connectors. (task_mac.py also removes those tools outright.)
  normal     only Igor's own words. Local work is free (read, edit, run commands, commit), and
             anything that leaves the Mac waits for his yes: git push, deploys, publishing,
             changing an online account through a connector, a CLI or curl. Gmail drafts are fine.
  approved   Igor replied yes to the listed plan: the outside actions are unlocked.
  tainted    a normal task that has just read Igor's inbox through a connector (Gmail, Instantly):
             mail is text written by other people, so from that call on the run is read-only
             (files, read-only connector tools, Gmail drafts) until his yes. The guard switches
             to it by itself: the first such read leaves a marker file (ENV_TAINT).

Never, in any phase: sending email as Igor (drafts only, his rule of 2026-11-18), reading secret
files (.env, secrets/, keys, tokens), sudo, scheduling jobs, another Claude session, driving his
browser, or touching this guard, the runner and Claude's settings.

What this cannot see: what a script does once it runs. A Python file that calls an API to change
an account is stopped by name only when it is in KNOWN_CHANGERS; beyond that list the session's
instructions are what hold. Say so honestly wherever this guard is described.

Standard library only and no imports from the project: it starts in a few milliseconds and cannot
be broken by a missing package. Any error inside it answers "deny".

    echo '{"tool_name": "Bash", "tool_input": {"command": "git push"}}' | \
        CT_TASK_MAC_PHASE=normal python task_mac_guard.py
"""
from __future__ import annotations

import json
import os
import re
import sys

LOCKED, NORMAL, APPROVED, TAINTED = "locked", "normal", "approved", "tainted"
PHASES = (LOCKED, NORMAL, APPROVED, TAINTED)
ENV_PHASE = "CT_TASK_MAC_PHASE"
ENV_TAINT = "CT_TASK_MAC_TAINT"      # marker file: exists once a normal run has read Igor's inbox
ENV_ROOTS = "CT_TASK_MAC_ROOTS"      # os.pathsep-joined folders the session may write in
ENV_LOG = "CT_TASK_MAC_LOG"          # JSON lines: what was refused, and outside actions run after a yes

NEEDS_YES = ("this leaves the Mac, so it waits for Igor's yes: finish the local work and list it under "
             "NEEDS YOUR YES instead of looking for another route")
READ_ONLY = ("this task carries text written by other people, so until Igor replies yes only Read, Grep and "
             "Glob inside his folder are allowed: say what you would do under NEEDS YOUR YES")
AFTER_MAIL = ("this run has read email written by other people, so from here on it may only read (files, "
              "read-only connector tools) and leave Gmail drafts until Igor replies yes: say what you would "
              "do under NEEDS YOUR YES")

READ_TOOLS = ("Read", "Grep", "Glob")
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# Harmless in themselves; whatever they lead to (a subagent's or a skill's own tool calls) comes back here.
PLAIN_TOOLS = ("TodoWrite", "ToolSearch", "Skill", "Agent", "Task", "TaskOutput", "TaskStop", "BashOutput",
               "KillShell", "KillBash", "ListAgents", "SendMessage", "WebFetch", "WebSearch", "EnterPlanMode",
               "ExitPlanMode", "ListMcpResourcesTool", "ReadMcpResourceTool", "ReadMcpResourceDirTool",
               "McpTaskCheck")
LOCKED_PLAIN_TOOLS = ("TodoWrite", "ToolSearch")


# --- paths ------------------------------------------------------------------------------------
def real(path: str, cwd: str = "") -> str:
    path = os.path.expanduser(str(path or ""))
    if not os.path.isabs(path):
        path = os.path.join(cwd or os.getcwd(), path)
    return os.path.realpath(path)


def inside(path: str, roots) -> bool:
    return any(path == r or path.startswith(r.rstrip(os.sep) + os.sep) for r in roots if r)


_SECRET_NAME = re.compile(
    r"(?i)^(\.env(\..+)?|\.netrc|\.npmrc|\.pypirc|\.credentials\.json|id_(rsa|dsa|ecdsa|ed25519).*"
    r"|.*\.(pem|key|p12|pfx|keychain|keychain-db)|.*token.*\.json|.*credentials.*\.json"
    r"|client_secret.*\.json|service-account.*\.json)$")
_SECRET_EXAMPLES = (".env.example", ".env.sample", ".env.template")
_SECRET_DIRS = ("secrets", ".ssh", ".aws", ".gnupg", ".kube", "keychains")


def is_secret_path(path: str) -> bool:
    """A file that holds keys or passwords, judged by its name and folders (the two .gitignore
    files use the same patterns)."""
    parts = [p for p in str(path or "").replace("\\", "/").split("/") if p]
    if not parts:
        return False
    name = parts[-1].lower()
    if name in _SECRET_EXAMPLES:
        return False
    return bool(_SECRET_NAME.match(name)) or any(p.lower() in _SECRET_DIRS for p in parts)


def is_protected_path(path: str) -> bool:
    """Files no emailed task may edit: this guard, the runner, its installer, the hooks and
    Claude's own settings."""
    parts = [p for p in str(path or "").replace("\\", "/").split("/") if p]
    if not parts:
        return False
    name = parts[-1]
    # Exact names: a deliverable that merely starts with "task_mac" is an ordinary file (the first
    # live test, 2026-12-20, was refused its own ~/Downloads/task_mac_test.txt by a looser rule).
    if name in ("task_mac.py", "task_mac_guard.py", "install_task_mac.sh", "on-stop.sh", "auto-push.sh",
                ".mcp.json", ".claude.json"):
        return True
    if name in ("settings.json", "settings.local.json") and ".claude" in parts:
        return True
    return any(p in ("LaunchAgents", "LaunchDaemons", "task-mac") for p in parts)


def read_roots(roots) -> list[str]:
    """Where a locked task may read: the folders it may write in, plus the installed skills."""
    home = os.path.realpath(os.path.expanduser("~"))
    return [*roots, os.path.join(home, ".claude", "skills"), os.path.join(home, ".claude", "plugins")]


# --- Bash -------------------------------------------------------------------------------------
# "Command position": the start of the command, after a separator, after a wrapper word, or the
# string handed to `sh -c`; then any VAR=value assignments. A program name is only matched there,
# so `cat vercel.json` or a commit message that says "push" is not mistaken for the program.
_CMD = (r"(?:^|[;&|(`{\n]|\$\(|\b(?:nohup|time|env|exec|command|xargs|caffeinate|then|do|else)\s+"
        r"|\b(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c\s+[\"']?)\s*(?:\w+=\S*\s+)*")
_END = r"(?=$|[\s\"';|&)])"
_REST = r"(?:(?![;&|\n]).)*?"            # the rest of this command, up to the next separator
_RUNNER = r"(?:(?:npx|bunx|pnpm\s+dlx|yarn\s+dlx)\s+(?:-y\s+|--yes\s+)?)?"
_PYTHON = r"(?:\S*python[\d.]*\s+(?:-\w+\s+)*|\S*node\s+)?"


def _prog(names: str) -> str:
    return _CMD + _RUNNER + r"(?:\S*/)?(?:" + names + r")(?:@\S+)?" + _END


def _script(names: str, ext: str) -> str:
    return (_CMD + r"(?:(?:ba|z)?sh\s+|source\s+|\.\s+)?" + _PYTHON + r"[\"']?(?:\S*/)?(?:" + names + r")\."
            + ext + r"\b")


_SECRET_IN_COMMAND = (
    r"(?:^|[\s\"'=/<>(])\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?(?=$|[\s\"';|&)<>])"
    r"|(?:^|[\s\"'=/<>(])secrets/|\.ssh/|\.aws/|\.gnupg/|\bid_(?:rsa|dsa|ecdsa|ed25519)\b|\.netrc\b"
    r"|token[\w.-]*\.json\b|credentials[\w.-]*\.json\b|client_secret[\w.-]*\.json\b|\.pem\b")

ALWAYS_BASH = [   # refused in every phase
    (_prog("sudo|su|doas"), "sudo is never allowed"),
    (_prog("launchctl|crontab|at"), "scheduling jobs on this Mac is never allowed"),
    (_prog("claude"), "starting another Claude session is never allowed"),
    (_prog("security") + r"\s+(?:find|dump|export|unlock|delete|add|set)", "the macOS keychain is off limits"),
    # the two runner files and its installer by exact name (not tests/test_task_mac.py, not a file
    # that merely starts with task_mac), and its state folder as a whole path component
    (r"(?<![\w-])task_mac(?:_guard)?\.py\b|install_task_mac\.sh|(?<![\w-])task-mac(?![\w-])"
     r"|LaunchAgents|\.claude/settings|\.mcp\.json|on-stop\.sh|auto-push\.sh",
     "the runner's own files, the hooks and Claude's settings are off limits"),
    (_prog("rm") + r"\s+(?:-\w+\s+)*-\w*[rR]\w*\s+(?:-\w+\s+)*[\"']?"
     r"(?:/|~|\$HOME|\$\{HOME\}|/Users/[^/\s\"']+|\.\.?|\*)(?:/\*?)?[\"']?(?=\s|$|[;&|])",
     "deleting a whole folder tree at that level is never allowed"),
    (_SECRET_IN_COMMAND, "secret files (.env, secrets/, keys, tokens) are off limits; scripts load them themselves"),
]

# Programs that exist to publish, deploy or reach another machine.
_GIT_OPTS = r"(?:\s+(?:-[Cc]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|--[\w-]+(?:=(?:\"[^\"]*\"|'[^']*'|\S+))?|-[a-zA-Z]))*"
# Scripts in Igor's projects that change a live account or site when run (best effort, by name).
KNOWN_CHANGERS = ("reactivate_segment|apply_changes|wix_publish_hub|redirect_duplicates|tools_redirects"
                  "|members_only_programs|link_docs_in_sheet|inbox_drafter|weekly_advisor"
                  "|site_health_check|stripe_cancellations_report|seo_advisor|ads_agent|gmail_draft"
                  "|auth_\\w+|set_\\w+")
_CHANGE_FLAGS = r"--(?:apply|rebuild|rollback|publish|send(?:-letter)?|github|sheets|new-sheet|sync|deploy|live|push)\b"

OUTWARD_BASH = [   # refused until Igor's yes
    (_prog("git") + _GIT_OPTS + r"\s+push\b", "git push"),
    (_prog("vercel|wrangler|netlify|surge|flyctl|fly|heroku|firebase|twine|gcloud|aws"), "a deploy or cloud CLI"),
    (_prog("npm|pnpm|yarn|bun") + r"\s+(?:run\s+)?(?:publish|deploy|release)\b", "publishing or deploying a package"),
    (_prog("gt") + _REST + r"\spush\b", "pushing a GuidedTrack program"),
    (_script(r"deploy|rollout|gh-pages-prototype|install_\w+|set_\w+", "sh"), "a deploy, install or secrets script"),
    (_script(KNOWN_CHANGERS, "py"), "a script that changes a live account or sends email"),
    # The cloud bot's gated tools must never be reachable from here: only its dry run. The advisor's
    # reply script is allowed as a data tool (`--tool`), not as the thing that emails replies.
    (_script(r"task_bot", "py") + r"(?!\s+--dry-run)", "running the cloud task bot for real"),
    (_script(r"advisor_reply", "py") + r"(?!\s+--tool)", "running the advisor's reply handler for real"),
    (_CMD + _PYTHON + r"\S+\.(?:py|mjs|js|ts)\b" + _REST + r"\s" + _CHANGE_FLAGS, "a script run with a flag that applies changes"),
    (_prog("curl|wget|http|https|xh") + _REST
     + r"\s(?:-X\s*(?!GET\b|HEAD\b)[A-Za-z]+|--request[=\s]\s*(?!GET\b|HEAD\b)[A-Za-z]+|-d\b|--data[\w-]*|--json\b"
       r"|-F\b|--form[\w-]*|-T\b|--upload-file\b|--post-data|--post-file|--method|--body-data|--body-file)",
     "an HTTP request that sends data"),
    (_prog("ssh|scp|sftp|ftp|telnet|nc|ncat"), "a connection to another machine"),
    (_prog("rsync") + _REST + r"(?:\s\S*@\S+:|\srsync://|\s[\w.-]+:[^\s/\\])", "a copy to another machine"),
    (_prog("sendmail|mail|mailx|mutt|msmtp|osascript"), "sending mail or scripting other apps"),
]

_GH = re.compile(_prog("gh") + r"\s*(" + r"(?:(?![;&|\n]).)*" + r")", re.S)
_GH_READ = re.compile(r"^(?:\w+\s+(?:list|view|status|diff|checks|watch|download)\b|search\b|status\b|--version\b|help\b|auth\s+status\b)")
_GH_API_WRITE = re.compile(r"(?:^|\s)(?:-X|--method|-f|-F|--field|--raw-field|--input)(?:\s|=|$)")


def _gh_outward(command: str) -> bool:
    """`gh` is allowed for looking (run list, pr view, api GET); anything else changes GitHub."""
    for m in _GH.finditer(command):
        rest = m.group(1).strip()
        if rest.startswith("api"):
            if _GH_API_WRITE.search(rest):
                return True
        elif not _GH_READ.match(rest):
            return True
    return False


def bash_verdict(command: str, phase: str) -> tuple[bool, str, bool]:
    """(allowed, reason, outward): `outward` marks a command that only a yes unlocks."""
    command = str(command or "")
    for pattern, why in ALWAYS_BASH:
        if re.search(pattern, command, re.S):
            return False, why, False
    outward = next((why for pattern, why in OUTWARD_BASH if re.search(pattern, command, re.S)), "")
    if not outward and _gh_outward(command):
        outward = "a gh command that changes GitHub"
    if outward and phase != APPROVED:
        return False, f"{outward}: {NEEDS_YES}", True
    return True, "allowed after Igor's yes" if outward else "local command", bool(outward)


# --- connectors and other MCP tools ---------------------------------------------------------------
# Never, in any phase: these send email as Igor, or drive his real browser and desktop.
MCP_NEVER_TOOLS = ("send_message", "reply", "forward", "reply_to_email", "email_forward")
MCP_NEVER_SERVERS = ("claude-in-chrome", "Claude_Browser", "computer-use", "remote-devices")
# A Gmail draft changes nothing until Igor sends it, so it needs no yes (same as the cloud bot).
MCP_DRAFT_TOOLS = ("mcp__claude_ai_Gmail__create_draft", "mcp__claude_ai_Gmail__update_draft")
# Read-only tools whose names carry a word from WRITE_WORDS.
MCP_READ_EXACT = ("run_report", "run_realtime_report", "run_funnel_report", "run_conversions_report",
                  "batch-analysis")
# A name that STARTS with one of these is a read by convention; only a hard change word flips it.
STRONG_READ_FIRST = ("get", "list", "search", "read", "query", "describe", "count", "lookup", "fetch", "find")
HARD_WRITE = ("create", "delete", "update", "save", "send", "add", "remove", "edit", "publish", "trash")
READ_FIRST = (*STRONG_READ_FIRST, "check", "view", "guide", "doc", "learn", "whats", "discover", "suggest",
              "download", "render")
READ_LAST = ("list", "get", "status", "overview", "stats", "summary", "count", "options", "history", "results",
             "info", "details", "analytics", "metrics", "schema", "breakdown")
# Servers where every tool reads unless its name says otherwise.
READ_SERVERS = ("claude_ai_Ahrefs", "analytics-mcp", "consensus", "claude_ai_Granola", "easel")
WRITE_WORDS = frozenset(
    "create delete update save send add remove edit publish schedule apply ban pin unpin cancel trash untrash mark "
    "unmark label unlabel forward reply respond share move merge activate pause resume enable disable duplicate "
    "assign moderate restore upload import export set write insert sign toggle rename reorder recalculate build "
    "generate start deploy submit give request copy manage execute call track test verify enrich enrichment convert "
    "kill stop fire trigger run batch bulk purge declare watch unwatch resolve register pick pull push warmup fixed "
    "feedback mutate patch install upgrade invite unsubscribe refund charge pay".split())
_WORDS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+")


def mcp_parts(tool: str) -> tuple[str, str]:
    """('server', 'tool') of an mcp__server__tool name."""
    _, _, rest = tool.partition("mcp__")
    server, _, name = rest.partition("__")
    return server, name


def mcp_is_read_only(tool: str) -> bool:
    """Judged from the name alone, erring towards "needs a yes". A name that starts like a read
    (get_, list_, search_...) is one unless it also carries a hard change word (get_or_create).
    Any other name is read-only only when no word in it is a change word AND it starts or ends
    like a read, or its whole server reads. A wrong "needs a yes" costs Igor one reply; a wrong
    "read-only" changes an account, so the doubt goes to the first."""
    server, name = mcp_parts(tool)
    if name in MCP_READ_EXACT:
        return True
    words = [w.lower() for w in _WORDS.findall(name)]
    if not words or words[0] == "report":
        return False
    if words[0] in STRONG_READ_FIRST:
        return not any(w in HARD_WRITE for w in words[1:])
    if any(w in WRITE_WORDS for w in words):
        return False
    return words[0] in READ_FIRST or words[-1] in READ_LAST or server in READ_SERVERS


def reads_mail(tool: str) -> bool:
    """A read-only tool that returns the text of emails other people wrote: Igor's Gmail, or the
    replies to his cold emails in Instantly."""
    server, name = mcp_parts(tool)
    if not mcp_is_read_only(tool):
        return False
    if server == "claude_ai_Gmail":
        return name != "list_labels"
    return server == "instantly" and "email" in name.lower()


def mcp_verdict(tool: str, phase: str) -> tuple[bool, str, bool]:
    server, name = mcp_parts(tool)
    if server in MCP_NEVER_SERVERS:
        return False, "driving Igor's browser or desktop is never allowed from an emailed task", False
    if name in MCP_NEVER_TOOLS:
        return False, "sending email is never allowed: leave a draft for Igor to send", False
    if phase == LOCKED:
        return False, READ_ONLY, False
    if tool in MCP_DRAFT_TOOLS or mcp_is_read_only(tool):
        return True, "read-only connector tool (or a Gmail draft)", False
    if phase == APPROVED:
        return True, "allowed after Igor's yes", True
    if phase == TAINTED:
        return False, AFTER_MAIL, True
    return False, f"a connector tool that changes something: {NEEDS_YES}", True


# --- the decision ---------------------------------------------------------------------------------
def _mentions_secret(*texts) -> bool:
    return any(re.search(_SECRET_IN_COMMAND, str(t or "")) for t in texts)


def decide(tool: str, tool_input: dict, phase: str, roots, cwd: str = "") -> tuple[bool, str, bool]:
    """(allowed, reason, outward) for one tool call. Unknown phase or tool: refused."""
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    if phase not in PHASES:
        return False, "the guard was started without a valid phase, so everything is refused", False
    if tool.startswith("mcp__"):
        return mcp_verdict(tool, phase)

    if tool in READ_TOOLS:
        target = tool_input.get("file_path") or tool_input.get("path") or cwd or "."
        path = real(target, cwd)
        if is_secret_path(path) or _mentions_secret(tool_input.get("glob"), tool_input.get("pattern") if tool == "Glob" else ""):
            return False, "secret files (.env, secrets/, keys, tokens) are off limits", False
        if phase == LOCKED and not inside(path, read_roots(roots)):
            return False, "while this task is read-only it may read inside Igor's folder only", False
        return True, "read", False

    if phase in (LOCKED, TAINTED):
        if tool in LOCKED_PLAIN_TOOLS:
            return True, "harmless", False
        return False, READ_ONLY if phase == LOCKED else AFTER_MAIL, False

    if tool in WRITE_TOOLS:
        path = real(tool_input.get("file_path") or tool_input.get("notebook_path") or "", cwd)
        if is_secret_path(path):
            return False, "secret files (.env, secrets/, keys, tokens) are off limits", False
        if is_protected_path(path):
            return False, "the runner's own files, the hooks and Claude's settings cannot be edited by an emailed task", False
        if not inside(path, roots):
            return False, "edits are allowed inside Igor's folder, ~/Downloads and the temp folder only", False
        return True, "local edit", False
    if tool == "Bash":
        return bash_verdict(tool_input.get("command", ""), phase)
    if tool in PLAIN_TOOLS:
        return True, "allowed", False
    if tool == "AskUserQuestion":
        return False, "nobody is at the keyboard: put the question in your final message with STATUS: needs_you", False
    return False, f"{tool} is not available to an emailed task", False


def describe(tool: str, tool_input: dict) -> str:
    """One short line for the log about what was attempted."""
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    detail = (tool_input.get("command") or tool_input.get("file_path") or tool_input.get("path")
              or tool_input.get("url") or tool_input.get("query") or "")
    detail = " ".join(str(detail).split())
    return f"{tool}: {detail[:160]}" if detail else tool


def main() -> int:
    tool, tool_input = "?", {}
    try:
        data = json.load(sys.stdin)
        tool, tool_input = str(data.get("tool_name") or ""), data.get("tool_input") or {}
        roots = [real(r) for r in (os.getenv(ENV_ROOTS) or "").split(os.pathsep) if r]
        phase, marker = (os.getenv(ENV_PHASE) or "").strip().lower(), os.getenv(ENV_TAINT) or ""
        if phase == NORMAL and marker and os.path.exists(marker):
            phase = TAINTED
        allowed, why, outward = decide(tool, tool_input, phase, roots, str(data.get("cwd") or ""))
        if allowed and phase == NORMAL and reads_mail(tool):
            if not marker:      # nowhere to remember it: refuse rather than let mail in unnoticed
                allowed, why = False, "the guard cannot record that mail was read, so the read is refused"
            else:
                with open(marker, "w", encoding="utf-8") as f:
                    f.write(tool)
    except Exception as e:  # noqa: BLE001 - a broken guard must refuse, never wave things through
        allowed, why, outward = False, f"the guard failed ({type(e).__name__}), so the call is refused", False
    try:
        if os.getenv(ENV_LOG) and (not allowed or outward):
            with open(os.environ[ENV_LOG], "a", encoding="utf-8") as f:
                f.write(json.dumps({"allowed": allowed, "outward": outward, "what": describe(tool, tool_input),
                                    "why": why}) + "\n")
    except Exception:  # noqa: BLE001 - the log is a convenience; the decision stands without it
        pass
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "allow" if allowed else "deny",
        "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - exit code 2 makes Claude Code block the call
        raise SystemExit(2)
