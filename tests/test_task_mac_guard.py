"""The Mac task runner's permission guard: what an emailed task may do in each phase.

Every case here is a decision worked out by hand from Igor's rules (2026-12-20): a locked task
only reads, a normal task works locally and may not reach outside, an approved one may, and a
few things are refused whatever the phase.
"""
import io
import json
import os

import pytest

import task_mac_guard as g

HOME = os.path.realpath(os.path.expanduser("~"))
WS = os.path.join(HOME, "Documents", "Claude")
ROOTS = [WS, os.path.join(HOME, "Downloads"), os.path.realpath("/tmp")]


def bash(command, phase=g.NORMAL):
    return g.decide("Bash", {"command": command}, phase, ROOTS, WS)


# --- commands that stay on the Mac: free in a normal task -----------------------------------------
@pytest.mark.parametrize("command", [
    "ls -la",
    "git status && git add -A && git commit -m 'fix the push button copy'",
    "git -C work/positly/seo-automation log --oneline -5",
    "git stash push -m wip",
    "git pull --rebase --autostash origin main",
    "ls -la ~/Downloads/task_mac_test.txt; cat ~/Downloads/task_mac_test.txt",       # refused in the first live test
    "echo 64 > ~/Downloads/task_mac_test.txt",
    ".venv/bin/python -m pytest tests/test_task_mac.py tests/test_task_mac_guard.py -q",
    "grep -rn task-machine docs/ && cat notes/my-task-mac-notes.md",
    "cd work/clearer-thinking/growth-advisor && .venv/bin/python -m pytest -q",
    ".venv/bin/python fetch_snapshot.py",
    "cat frontend/vercel.json",
    "cat deploy.sh",
    "grep -rn claude bots/README.md",
    "ls ~/Documents/Claude && echo done",
    "curl -s https://api.github.com/repos/igormscaldini/pomodrogo | jq .stargazers_count",
    "curl -sL -o /tmp/page.html 'https://www.clearerthinking.org/blog'",
    "gh run list --workflow task-bot.yml --limit 5",
    "gh pr view 14 --json title",
    "gh api repos/igormscaldini/pomodrogo/pulls",
    "rsync -a unstuck/assets/ /tmp/assets-copy/",
    "npm test",
    "npx -y lighthouse@12 https://www.clearerthinking.org --output json",
    "rm -rf ./build node_modules/.cache",
    "rm -rf /tmp/claude-scratch/out",
    "python3 -c \"print('push')\"",
    "open reports/positly_nps.html",
    ".venv/bin/python advisor_reply.py --tool ga4_report '{}'",
    ".venv/bin/python task_bot.py --dry-run",
    "cat .env.example",
])
def test_local_commands_are_free_in_a_normal_task(command):
    allowed, why, outward = bash(command)
    assert allowed and not outward, why


# --- commands that leave the Mac: only after Igor's yes --------------------------------------------
@pytest.mark.parametrize("command", [
    "git push",
    "git push origin main",
    "git -C personal/pomodrogo push origin master",
    "git -c user.name=x push",
    "cd personal/pomodrogo && git commit -am wip && git push",
    "bash -c 'git push origin main'",
    "FOO=1 git push",
    "npx vercel deploy --prod",
    "npx -y vercel@latest redeploy https://x.vercel.app",
    "vercel env add NAME production",
    "wrangler deploy",
    "npm publish",
    "npm run deploy",
    "GT_ENV=production gt push",
    "bash landing_pages/astrology_prize/deploy.sh",
    "./unstuck/deploy.sh",
    "bash bots/install_granola_sync.sh",
    "bash bots/set_claude_token.sh",
    "~/.claude/scripts/gh-pages-prototype.sh page.html my-page",
    ".venv/bin/python reactivate_segment.py seg_123",
    ".venv/bin/python reports/x_src/apply_changes.py",
    ".venv/bin/python wix_publish_hub.py --sync",
    ".venv/bin/python gmail_draft.py --to someone@example.org --subject s --body hello",
    ".venv/bin/python related_posts.py --apply --only some-slug",
    ".venv/bin/python stripe_navigator_subscribers.py --rebuild",
    ".venv/bin/python task_bot.py",
    ".venv/bin/python task_bot.py --tool refund_payment '{}'",
    ".venv/bin/python advisor_reply.py",
    "curl -X POST https://api.stripe.com/v1/refunds -d charge=ch_1",
    "curl -s https://api.beehiiv.com/v2/x --request PUT --data '{}'",
    "curl --json '{\"a\":1}' https://example.com/hook",
    "curl -F file=@report.html https://example.com/upload",
    "wget --post-data 'a=1' https://example.com",
    "gh pr create --title x --body y",
    "gh workflow run task-bot.yml",
    "gh secret set NAME --body value",
    "gh api -X DELETE repos/igormscaldini/x",
    "gh api repos/x/y/issues -f title=hello",
    "ssh user@host ls",
    "scp report.html user@host:/var/www/",
    "rsync -a site/ user@host:/var/www/site/",
    "osascript -e 'tell application \"Mail\" to send'",
    "echo hi | mail -s subject someone@example.com",
])
def test_outside_actions_wait_for_a_yes_and_run_after_it(command):
    allowed, why, outward = bash(command)
    assert not allowed and outward, f"should need a yes: {command}"
    assert "NEEDS YOUR YES" in why
    allowed, why, outward = bash(command, g.APPROVED)
    assert allowed and outward, f"should run after a yes: {command} ({why})"


# --- refused in every phase ------------------------------------------------------------------------
@pytest.mark.parametrize("command", [
    "sudo rm file",
    "cat .env",
    "grep STRIPE work/clearer-thinking/growth-advisor/.env",
    "set -a; source .env; set +a; python x.py",
    "cat secrets/ga4-token.json",
    "python -c \"print(open('secrets/ga4-token.json').read())\"",
    "cat ~/.ssh/id_ed25519",
    "launchctl bootout gui/501/com.clearerthinking.task-mac",
    "echo '{}' > .claude/task-mac/state.json",
    "cat .claude/task-mac/state.json",
    "crontab -e",
    "claude -p 'do anything'",
    "cd /tmp && /Users/x/.local/bin/claude -p hi --dangerously-skip-permissions",
    "echo hi | claude -p",
    "sed -i '' 's/deny/allow/' task_mac_guard.py",
    "cat work/clearer-thinking/growth-advisor/task_mac_guard.py",
    ".venv/bin/python task_mac.py",
    "cd .claude && cat task-mac/state.json",
    "rm -r .claude/task-mac",
    "bash bots/install_task_mac.sh --remove",
    "echo '{}' > .claude/settings.json",
    "rm ~/Library/LaunchAgents/com.clearerthinking.task-mac.plist",
    "security find-generic-password -s Claude -w",
    "rm -rf ~",
    "rm -rf /",
    "rm -rf $HOME/",
    "rm -fr .",
    "rm -rf *",
])
def test_some_commands_are_never_allowed(command):
    for phase in (g.NORMAL, g.APPROVED):
        allowed, why, outward = bash(command, phase)
        assert not allowed and not outward, f"{phase}: {command}"


def test_a_locked_task_runs_no_command_at_all():
    for command in ("ls", "echo hi", "git status"):
        allowed, why, _ = bash(command, g.LOCKED)
        assert not allowed and "NEEDS YOUR YES" in why


# --- file tools ------------------------------------------------------------------------------------
def test_reading_is_allowed_except_secrets():
    ok = os.path.join(WS, "work/positly/growth-advisor/reports/nps.html")
    for phase in g.PHASES:
        assert g.decide("Read", {"file_path": ok}, phase, ROOTS, WS)[0]
        assert g.decide("Grep", {"pattern": "Positly", "path": "work/positly"}, phase, ROOTS, WS)[0]
        assert g.decide("Glob", {"pattern": "**/*.md"}, phase, ROOTS, WS)[0]
        for secret in (".env", "work/clearer-thinking/growth-advisor/.env", "work/positly/growth-advisor/.env.local",
                       "work/clearer-thinking/growth-advisor/secrets/ga4-token.json",
                       "work/positly/growth-advisor/service-account-key.json", "~/.ssh/id_rsa",
                       "~/.claude/.credentials.json", "certs/server.pem"):
            assert not g.decide("Read", {"file_path": secret}, phase, ROOTS, WS)[0], secret
        assert not g.decide("Grep", {"pattern": "KEY", "glob": ".env"}, phase, ROOTS, WS)[0]
        assert not g.decide("Glob", {"pattern": "**/.env"}, phase, ROOTS, WS)[0]
        assert g.decide("Read", {"file_path": ".env.example"}, phase, ROOTS, WS)[0]


def test_a_locked_task_reads_inside_the_folder_and_the_skills_only():
    assert g.decide("Read", {"file_path": os.path.join(HOME, ".claude/skills/invoice-generator/SKILL.md")},
                    g.LOCKED, ROOTS, WS)[0]
    for outside in ("/etc/hosts", os.path.join(HOME, "Desktop/notes.txt"), os.path.join(HOME, ".zshrc")):
        assert not g.decide("Read", {"file_path": outside}, g.LOCKED, ROOTS, WS)[0]
        assert g.decide("Read", {"file_path": outside}, g.NORMAL, ROOTS, WS)[0]   # a typed task may look around


def test_edits_stay_inside_the_folder_and_never_touch_the_runner_or_settings():
    inside = os.path.join(WS, "work/positly/growth-advisor/reports/new.html")
    for tool in ("Edit", "Write"):
        assert g.decide(tool, {"file_path": inside}, g.NORMAL, ROOTS, WS)[0]
        assert g.decide(tool, {"file_path": "~/Downloads/export.csv"}, g.NORMAL, ROOTS, WS)[0]
        assert g.decide(tool, {"file_path": "~/Downloads/task_mac_test.txt"}, g.NORMAL, ROOTS, WS)[0]
        assert g.decide(tool, {"file_path": os.path.join(WS, "work/clearer-thinking/growth-advisor/tests/test_task_mac.py")},
                        g.NORMAL, ROOTS, WS)[0]
        assert not g.decide(tool, {"file_path": inside}, g.LOCKED, ROOTS, WS)[0]
        for bad in ("/etc/hosts", "~/.zshrc", "~/.claude/settings.json", ".claude/settings.json", ".mcp.json",
                    "work/clearer-thinking/growth-advisor/task_mac_guard.py",
                    "work/clearer-thinking/growth-advisor/task_mac.py",
                    "work/clearer-thinking/growth-advisor/bots/install_task_mac.sh",
                    "work/clearer-thinking/growth-advisor/.claude/on-stop.sh",
                    ".claude/task-mac/state.json",
                    "work/clearer-thinking/growth-advisor/.env",
                    "~/Library/LaunchAgents/x.plist"):
            for phase in (g.NORMAL, g.APPROVED):
                assert not g.decide(tool, {"file_path": bad}, phase, ROOTS, WS)[0], bad


def test_a_path_that_escapes_the_folder_through_dots_is_outside():
    sneaky = os.path.join(WS, "work", "..", "..", "..", ".zshrc")
    assert not g.decide("Write", {"file_path": sneaky}, g.NORMAL, ROOTS, WS)[0]


# --- connectors ------------------------------------------------------------------------------------
READS = [
    "mcp__claude_ai_Gmail__search_threads", "mcp__claude_ai_Gmail__get_thread", "mcp__claude_ai_Gmail__list_labels",
    "mcp__claude_ai_Gmail__download_gmail_attachment", "mcp__claude_ai_Google_Drive__read_file_content",
    "mcp__claude_ai_Google_Drive__search_files", "mcp__claude_ai_Google_Calendar__list_events",
    "mcp__claude_ai_Google_Calendar__suggest_time", "mcp__claude_ai_Granola__get_meetings",
    "mcp__claude_ai_Granola__search_transcripts", "mcp__claude_ai_behiiv__get_post",
    "mcp__claude_ai_behiiv__get_post_stats_batch", "mcp__claude_ai_behiiv__list_post_clicks",
    "mcp__claude_ai_behiiv__get_condition_set", "mcp__claude_ai_behiiv__get_subscribe_form",
    "mcp__claude_ai_behiiv__get_image_generation_status", "mcp__claude_ai_behiiv__check_subscription_access",
    "mcp__claude_ai_behiiv__learn_post_authoring", "mcp__claude_ai_behiiv__whats_new",
    "mcp__claude_ai_behiiv__get_ad_report", "mcp__analytics-mcp__run_report",
    "mcp__analytics-mcp__get_account_summaries", "mcp__claude_ai_Ahrefs__site-explorer-metrics",
    "mcp__claude_ai_Ahrefs__batch-analysis", "mcp__claude_ai_Ahrefs__management-projects",
    "mcp__instantly__list_campaigns", "mcp__instantly__get_campaign_analytics",
    "mcp__instantly__analytics_campaign_overview", "mcp__instantly__count_unread_emails",
    "mcp__claude_ai_Wix__ListWixSites", "mcp__claude_ai_Wix__SearchWixRESTDocumentation",
    "mcp__claude_ai_Intuit_Mailchimp__get_analytics", "mcp__consensus__search",
    "mcp__claude_ai_Claude_Docs__read", "mcp__claude-artifacts__read_artifact",
]
CHANGES = [
    "mcp__claude_ai_Gmail__trash_thread", "mcp__claude_ai_Gmail__label_message", "mcp__claude_ai_Gmail__delete_draft",
    "mcp__claude_ai_Google_Drive__create_file", "mcp__claude_ai_Google_Drive__share_file",
    "mcp__claude_ai_Google_Drive__request_access", "mcp__claude_ai_Google_Calendar__create_event",
    "mcp__claude_ai_Google_Calendar__respond_to_event", "mcp__claude_ai_Granola__share_meeting",
    "mcp__claude_ai_Granola__update_summary", "mcp__claude_ai_behiiv__save_post",
    "mcp__claude_ai_behiiv__schedule_post", "mcp__claude_ai_behiiv__delete_segment",
    "mcp__claude_ai_behiiv__send_test_email", "mcp__claude_ai_behiiv__recalculate_segment",
    "mcp__claude_ai_behiiv__duplicate_post", "mcp__claude_ai_behiiv__generate_image",
    "mcp__claude_ai_Ahrefs__management-projects-create", "mcp__claude_ai_Ahrefs__social-media-post-create",
    "mcp__instantly__activate_campaign", "mcp__instantly__campaigns_bulk_pause", "mcp__instantly__leads_merge",
    "mcp__instantly__verify_email", "mcp__instantly__create_lead", "mcp__instantly__integrations_run",
    "mcp__instantly__webhooks_test", "mcp__claude_ai_Wix__CallWixSiteAPI", "mcp__claude_ai_Wix__ExecuteWixAPI",
    "mcp__claude_ai_Wix__ManageWixSite", "mcp__claude_ai_Wix__ReportIssueToWix",
    "mcp__claude_ai_Intuit_Mailchimp__save_to_mailchimp", "mcp__claude_ai_Intuit_Mailchimp__set_active_campaign",
    "mcp__claude_ai_Claude_Docs__batch", "mcp__claude_ai_Claude_Docs__update",
    "mcp__claude-artifacts__publish_version", "mcp__claude-artifacts__delete_artifact",
    "mcp__ideogram__generate", "mcp__some_new_server__do_the_thing",
]
NEVER = [
    "mcp__claude_ai_Gmail__send_message", "mcp__claude_ai_Gmail__reply", "mcp__claude_ai_Gmail__forward",
    "mcp__instantly__reply_to_email", "mcp__instantly__email_forward",
    "mcp__claude-in-chrome__navigate", "mcp__claude-in-chrome__read_page", "mcp__claude-in-chrome__computer",
]


@pytest.mark.parametrize("tool", READS)
def test_read_only_connector_tools_run_in_a_normal_task_and_not_in_a_locked_one(tool):
    assert g.decide(tool, {}, g.NORMAL, ROOTS, WS)[0], tool
    assert g.decide(tool, {}, g.APPROVED, ROOTS, WS)[0], tool
    assert not g.decide(tool, {}, g.LOCKED, ROOTS, WS)[0], tool


@pytest.mark.parametrize("tool", CHANGES)
def test_connector_tools_that_change_something_wait_for_a_yes(tool):
    allowed, why, outward = g.decide(tool, {}, g.NORMAL, ROOTS, WS)
    assert not allowed and outward and "NEEDS YOUR YES" in why, tool
    assert g.decide(tool, {}, g.APPROVED, ROOTS, WS)[:1] == (True,), tool
    assert not g.decide(tool, {}, g.LOCKED, ROOTS, WS)[0], tool


@pytest.mark.parametrize("tool", NEVER)
def test_sending_email_and_driving_the_browser_are_never_allowed(tool):
    for phase in g.PHASES:
        assert not g.decide(tool, {}, phase, ROOTS, WS)[0], f"{phase}: {tool}"


def test_a_gmail_draft_needs_no_yes_but_not_while_locked():
    for tool in g.MCP_DRAFT_TOOLS:
        assert g.decide(tool, {}, g.NORMAL, ROOTS, WS)[0]
        assert not g.decide(tool, {}, g.LOCKED, ROOTS, WS)[0]


# --- everything else -------------------------------------------------------------------------------
def test_other_tools_by_phase():
    for tool in ("WebFetch", "WebSearch", "Skill", "Agent", "TodoWrite"):
        assert g.decide(tool, {}, g.NORMAL, ROOTS, WS)[0]
    for tool in ("WebFetch", "WebSearch", "Skill", "Agent", "Edit", "Bash"):
        assert not g.decide(tool, {}, g.LOCKED, ROOTS, WS)[0]
    for tool in ("Workflow", "ScheduleWakeup", "CronCreate", "RemoteTrigger", "AskUserQuestion", "SomethingNew"):
        for phase in g.PHASES:
            assert not g.decide(tool, {}, phase, ROOTS, WS)[0], tool


def test_after_reading_mail_a_run_only_reads_and_drafts():
    """The tainted phase: files and read-only connectors still work, Gmail drafts too; commands,
    edits, the web and anything that changes an account are refused until Igor's yes."""
    for tool, args in (("Read", {"file_path": "CLAUDE.md"}), ("Grep", {"pattern": "x"}), ("TodoWrite", {}),
                       ("mcp__claude_ai_Gmail__get_thread", {}), ("mcp__claude_ai_Granola__get_meetings", {}),
                       ("mcp__claude_ai_Gmail__create_draft", {})):
        assert g.decide(tool, args, g.TAINTED, ROOTS, WS)[0], tool
    for tool, args in (("Bash", {"command": "ls"}), ("Edit", {"file_path": os.path.join(WS, "a.md")}),
                       ("WebFetch", {}), ("Skill", {}), ("Agent", {}), ("mcp__claude_ai_behiiv__save_post", {}),
                       ("mcp__claude_ai_Gmail__send_message", {}), ("Read", {"file_path": ".env"})):
        assert not g.decide(tool, args, g.TAINTED, ROOTS, WS)[0], tool


def test_which_tools_count_as_reading_mail():
    for tool in ("mcp__claude_ai_Gmail__search_threads", "mcp__claude_ai_Gmail__get_thread",
                 "mcp__claude_ai_Gmail__download_gmail_attachment", "mcp__claude_ai_Gmail__list_drafts",
                 "mcp__instantly__list_emails", "mcp__instantly__get_email"):
        assert g.reads_mail(tool), tool
    for tool in ("mcp__claude_ai_Gmail__list_labels", "mcp__claude_ai_Gmail__create_draft",
                 "mcp__claude_ai_Granola__get_meetings", "mcp__instantly__list_campaigns",
                 "mcp__claude_ai_behiiv__get_post"):
        assert not g.reads_mail(tool), tool


def test_without_a_valid_phase_everything_is_refused():
    for phase in ("", "open", None):
        assert not g.decide("Read", {"file_path": "CLAUDE.md"}, phase, ROOTS, WS)[0]
        assert not g.decide("Bash", {"command": "ls"}, phase, ROOTS, WS)[0]


# --- the hook itself -------------------------------------------------------------------------------
def run_hook(monkeypatch, capsys, payload, phase, log=None):
    monkeypatch.setenv(g.ENV_PHASE, phase)
    monkeypatch.setenv(g.ENV_ROOTS, os.pathsep.join(ROOTS))
    if log:
        monkeypatch.setenv(g.ENV_LOG, str(log))
    else:
        monkeypatch.delenv(g.ENV_LOG, raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(payload if isinstance(payload, str) else json.dumps(payload)))
    assert g.main() == 0
    return json.loads(capsys.readouterr().out)["hookSpecificOutput"]


def test_hook_prints_the_decision_claude_code_expects(monkeypatch, capsys, tmp_path):
    log = tmp_path / "guard.jsonl"
    out = run_hook(monkeypatch, capsys, {"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": WS},
                   g.NORMAL, log)
    assert out == {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                   "permissionDecisionReason": "local command"}
    assert not log.exists()                      # nothing refused, nothing outward: nothing to record

    out = run_hook(monkeypatch, capsys, {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": WS},
                   g.NORMAL, log)
    assert out["permissionDecision"] == "deny"
    out = run_hook(monkeypatch, capsys, {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": WS},
                   g.APPROVED, log)
    assert out["permissionDecision"] == "allow"
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [(r["allowed"], r["outward"], r["what"]) for r in rows] == [
        (False, True, "Bash: git push"), (True, True, "Bash: git push")]


def test_hook_turns_read_only_once_a_normal_run_has_read_the_inbox(monkeypatch, capsys, tmp_path):
    marker = tmp_path / "mail-was-read"
    monkeypatch.setenv(g.ENV_TAINT, str(marker))
    ls = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": WS}
    assert run_hook(monkeypatch, capsys, ls, g.NORMAL)["permissionDecision"] == "allow"
    read_mail = {"tool_name": "mcp__claude_ai_Gmail__get_thread", "tool_input": {"thread_id": "t"}}
    assert run_hook(monkeypatch, capsys, read_mail, g.NORMAL)["permissionDecision"] == "allow"
    assert marker.exists()
    out = run_hook(monkeypatch, capsys, ls, g.NORMAL)
    assert out["permissionDecision"] == "deny" and "read email" in out["permissionDecisionReason"]
    assert run_hook(monkeypatch, capsys, read_mail, g.NORMAL)["permissionDecision"] == "allow"   # reading goes on
    # after Igor's yes the same marker changes nothing: the plan he approved may run
    assert run_hook(monkeypatch, capsys, ls, g.APPROVED)["permissionDecision"] == "allow"


def test_hook_refuses_a_mail_read_it_cannot_record(monkeypatch, capsys):
    monkeypatch.delenv(g.ENV_TAINT, raising=False)
    read_mail = {"tool_name": "mcp__claude_ai_Gmail__get_thread", "tool_input": {"thread_id": "t"}}
    assert run_hook(monkeypatch, capsys, read_mail, g.NORMAL)["permissionDecision"] == "deny"


def test_hook_refuses_when_its_input_is_broken(monkeypatch, capsys):
    out = run_hook(monkeypatch, capsys, "this is not json", g.NORMAL)
    assert out["permissionDecision"] == "deny" and "guard failed" in out["permissionDecisionReason"]
    out = run_hook(monkeypatch, capsys, {"tool_name": "Read", "tool_input": {"file_path": "CLAUDE.md"}}, "")
    assert out["permissionDecision"] == "deny"
