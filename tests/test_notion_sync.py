"""Notion copy for the Friday letter: the Mac-side sync (notion_sync.py), the encrypted snapshot
and its loader (advisor_memory), and the letter's staleness check and prompt (weekly_advisor)."""
import json
import subprocess
from datetime import date, datetime, timedelta, timezone

import pytest

import advisor_memory as am
import notion_sync as ns

BRAIN = "43cf6dad5bf180c8816de5f1b5a8620f"
MONDAY = "43cf6dad5bf1807db2cef03e70723533"
IGOR = "427d872b-594c-81f1-87c1-00029ab68b7c"
TRAVIS = "427d872b-594c-8196-af0d-0002c9cbccd6"
OWN, TEAM = "Personal", "Clearer Thinking Notion"                # the two workspaces, by Notion's names
OWN_SERVER, TEAM_SERVER = ns.WORKSPACES[OWN]["server"], ns.WORKSPACES[TEAM]["server"]
DOCS = ns.WORKSPACES[TEAM]["databases"]["Docs"]
SINCE = date(2026, 12, 15)
DONE = json.dumps({"type": "result", "is_error": False, "result": "DONE", "num_turns": 6})


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv(am.KEY_ENV, am.generate_key())
    monkeypatch.setattr(am, "NOTION_DIR", tmp_path / "notion")
    monkeypatch.setattr(am, "NOTION_SNAPSHOT_FILE", tmp_path / "notion" / "snapshot.md.enc")
    monkeypatch.setattr(am, "NOTION_SYNC_FILE", tmp_path / "notion" / "last_sync.txt")
    return tmp_path / "notion"


# --- synthetic session streams, shaped like `claude -p --output-format stream-json` -----------
def url(pid):
    return f"https://app.notion.com/p/{pid}?pvs=204"


def tool(server, short):
    return f"mcp__{server}__{short}"


def use(call_id, name, args):
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": name, "input": args}]}})


def result(call_id, payload, is_error=False, as_blocks=False):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    content = [{"type": "text", "text": text}] if as_blocks else text
    block = {"type": "tool_result", "tool_use_id": call_id, "content": content}
    if is_error:
        block["is_error"] = True
    return json.dumps({"type": "user", "message": {"content": [block]}})


def fetch_payload(pid, title, body, edited="2026-12-21T03:18:00.423Z"):
    text = (f'Here is the result of "fetch" for the Page with URL https://app.notion.com/p/{pid}:\n'
            f'<page url="https://app.notion.com/p/{pid}">\n<properties>\n{{"title":"{title}"}}\n</properties>\n'
            f"<content>\n{body}\n</content>\n</page>")
    return {"metadata": {"type": "page"}, "title": title, "url": url(pid), "text": text,
            "page_last_edited_at": edited}


def who(server, workspace):
    """The notion-get-self exchange; nothing when `workspace` is None (the session skipped it)."""
    if workspace is None:
        return []
    return [use("s1", tool(server, ns.GET_SELF), {}),
            result("s1", {"workspace": {"id": "w-1", "name": workspace},
                          "user": {"type": "person", "id": IGOR, "name": "Igor", "email": "igor@example.org"}})]


def own_stream(fetches=(BRAIN, MONDAY), workspace=OWN):
    """Igor's own workspace: who am I, the Private list (2 pages + 1 database), a fetch per given
    page, the final reply. It has no team database, so no query and no user list."""
    bodies = {BRAIN: ("Brain Dump", "- CT+ / Monetization\n  - tip jar"), MONDAY: ("Monday", "- comprar camas")}
    lines = [json.dumps({"type": "system", "subtype": "init"}), *who(OWN_SERVER, workspace),
             use("t1", tool(OWN_SERVER, ns.LIST_PAGES), {"source": "private", "limit": 100}),
             result("t1", {"results": [{"type": "page", "url": url(BRAIN), "title": "Brain Dump"},
                                       {"type": "database", "url": url("a" * 32), "title": "Memories"},
                                       {"type": "page", "url": url(MONDAY), "title": "Monday"}]})]
    for n, pid in enumerate(fetches):
        lines += [use(f"f{n}", tool(OWN_SERVER, ns.FETCH), {"id": url(pid)}),
                  result(f"f{n}", fetch_payload(pid, *bodies[pid]), as_blocks=bool(n))]
    return lines + ["not json", DONE]


def team_stream(docs_rows=None, docs_error=False, workspace=TEAM):
    """The team's workspace: who am I, an empty Private list, the Docs query, the users, the reply."""
    rows = docs_rows if docs_rows is not None else [
        {"Name": "Newsletter - CT", "Last Edit": "2026-12-20T22:53:12.163Z", "Last Edited By": f"user://{IGOR}"},
        {"Name": "", "Last Edit": "2026-12-16T09:00:00.000Z", "Last Edited By": f"user://{TRAVIS}"},
        {"Name": "Too old", "Last Edit": "2026-12-01T19:26:06.958Z", "Last Edited By": "user://nobody"}]
    return [json.dumps({"type": "system", "subtype": "init"}), *who(TEAM_SERVER, workspace),
            use("t1", tool(TEAM_SERVER, ns.LIST_PAGES), {"source": "private", "limit": 100}),
            result("t1", {"results": []}),
            use("q1", tool(TEAM_SERVER, ns.QUERY), ns.database_query(DOCS, SINCE)),
            result("q1", "boom" if docs_error else {"results": rows, "has_more": False}, is_error=docs_error),
            use("u1", tool(TEAM_SERVER, ns.GET_USERS), {}),
            result("u1", {"results": [{"type": "person", "id": IGOR, "name": "Igor", "email": "igor@example.org"},
                                      {"type": "person", "id": TRAVIS, "name": "travis@example.org",
                                       "email": "travis@example.org"}]}),
            DONE]


def sessions(monkeypatch, own=None, team=None):
    """Answer each courier session with the stream of the server its --mcp-config names. Returns
    the list the user prompts are appended to."""
    streams = {OWN_SERVER: own_stream() if own is None else own, TEAM_SERVER: team_stream() if team is None else team}
    prompts = []

    def run(cmd, *a, **k):
        server = next(iter(json.loads(cmd[cmd.index("--mcp-config") + 1])["mcpServers"]))
        prompts.append((server, k.get("input")))
        return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(streams[server]) + "\n", stderr="")

    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", run)
    monkeypatch.setattr(am.time, "sleep", lambda s: None)
    return prompts


# --- pure helpers ------------------------------------------------------------------------------
@pytest.mark.parametrize("ref,expected", [
    (url(BRAIN), BRAIN),
    ("43cf6dad-5bf1-80c8-816d-e5f1b5a8620f", BRAIN),
    (f"https://www.notion.so/team/Brain-Dump-{BRAIN}", BRAIN),
    (f"user://{IGOR}", IGOR.replace("-", "")),
    ("", ""), (None, ""), ("https://app.notion.com/p/short", ""),
])
def test_page_id(ref, expected):
    assert ns.page_id(ref) == expected


def test_page_content_takes_the_body_and_survives_a_changed_envelope():
    assert ns.page_content("<page>\n<content>\n- a\n  - b\n</content>\n</page>") == "- a\n  - b"
    assert ns.page_content("<content>\n</content>") == ""
    # a page that itself mentions the closing tag is kept up to the LAST one
    assert ns.page_content("<content>\nsee </content> here\n</content>") == "see </content> here"
    assert ns.page_content("  plain text, no envelope ") == "plain text, no envelope"
    # an empty page, exactly as notion-fetch returned Igor's blank weekday pages on 2026-12-21
    blank = ('Here is the result of "fetch" for the Page with URL https://app.notion.com/p/x as of 2026-12-20:\n'
             '<page url="https://app.notion.com/p/x">\n<ancestor-path></ancestor-path>\n<properties>\n'
             '{"title":"Tuesday"}\n</properties>\n<iconMetadata>null</iconMetadata>\n'
             "<blank-page>This page is blank and has no content.</blank-page>\n</page>")
    assert ns.page_content(blank) == ""
    page = {"id": BRAIN, "title": "Tuesday", "last_edited": "", "content": ns.page_content(blank)}
    assert ns.render({OWN: {"pages": [page], "databases": {}}}, 7).endswith("### Tuesday (last edited unknown)\n(empty page)\n")


def test_show_time_is_utc_and_tolerant():
    assert ns.show_time("2026-12-21T03:18:00.423Z") == "2026-12-21 03:18 UTC"
    assert ns.show_time("2026-12-21T00:18:00-03:00") == "2026-12-21 03:18 UTC"
    assert ns.show_time(datetime(2026, 12, 21, 3, 18, tzinfo=timezone.utc)) == "2026-12-21 03:18 UTC"
    assert ns.show_time("") == "unknown" and ns.show_time(None) == "unknown"


def test_database_query_filters_on_the_edit_date():
    q = ns.database_query(DOCS, SINCE)["data"]
    assert q["data_source_url"] == DOCS["url"] and q["mode"] == "rows"
    f = q["filter"]["filters"][0]
    assert (f["property"], f["operator"], f["value"]["value"]) == ("Last Edit", "date_is_on_or_after", "2026-12-15")
    assert q["sort"] == [{"property": "Last Edit", "direction": "descending"}]


def test_each_workspace_has_its_own_login_entry():
    servers = [ws["server"] for ws in ns.WORKSPACES.values()]
    assert len(set(servers)) == len(servers) == 2                            # one Notion login covers one workspace
    assert list(ns.WORKSPACES) == [OWN, TEAM]                                # the planner comes first in the copy


@pytest.mark.parametrize("server", [OWN_SERVER, TEAM_SERVER])
def test_notion_command_allows_only_the_read_tools(monkeypatch, server):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    cmd, tools = ns.notion_command(server), ns.tool_names(server)
    assert cmd[cmd.index("--allowedTools") + 1:] == tools                    # nothing after the allow list
    assert all(t.startswith(f"mcp__{server}__notion-") for t in tools) and len(tools) == 5
    assert not any(w in t for t in tools for w in ("create", "update", "delete", "move", "upload", "restore"))
    assert "--strict-mcp-config" in cmd and cmd[cmd.index("--tools") + 1] == ""
    assert json.loads(cmd[cmd.index("--mcp-config") + 1]) == {
        "mcpServers": {server: {"type": "http", "url": "https://mcp.notion.com/mcp"}}}


# --- reading the stream ------------------------------------------------------------------------
def test_stream_tool_calls_pairs_results_with_calls():
    calls = am.stream_tool_calls(own_stream())
    assert [c["name"] for c in calls] == [tool(OWN_SERVER, t) for t in (ns.GET_SELF, ns.LIST_PAGES, ns.FETCH, ns.FETCH)]
    assert calls[1]["input"] == {"source": "private", "limit": 100}
    assert json.loads(calls[2]["result"])["title"] == "Brain Dump"          # result given as a string
    assert json.loads(calls[3]["result"])["title"] == "Monday"              # result given as text blocks
    assert not any(c["is_error"] for c in calls)
    pending = am.stream_tool_calls([use("x", "some_tool", {"id": "p"})])
    assert pending == [{"name": "some_tool", "input": {"id": "p"}, "result": None, "is_error": False}]
    assert am.stream_tool_calls([]) == [] and am.stream_tool_calls(["{}", "[1]", "nope"]) == []


def test_workspace_calls_drop_the_server_prefix_and_name_the_workspace():
    own, team = ns.workspace_calls(own_stream(), OWN_SERVER), ns.workspace_calls(team_stream(), TEAM_SERVER)
    assert [c["name"] for c in own] == [ns.GET_SELF, ns.LIST_PAGES, ns.FETCH, ns.FETCH]
    assert [c["name"] for c in team] == [ns.GET_SELF, ns.LIST_PAGES, ns.QUERY, ns.GET_USERS]
    assert ns.connected_workspace(own) == "Personal" and ns.connected_workspace(team) == "Clearer Thinking Notion"
    assert ns.connected_workspace(ns.workspace_calls(own_stream(workspace=None), OWN_SERVER)) is None
    failed = ns.workspace_calls([use("s", tool(OWN_SERVER, ns.GET_SELF), {}), result("s", "auth", is_error=True)], OWN_SERVER)
    assert ns.connected_workspace(failed) is None


def test_private_listing_keeps_pages_in_order_and_skips_databases():
    calls = ns.workspace_calls(own_stream(), OWN_SERVER)
    assert ns.private_listing(calls) == [{"id": BRAIN, "title": "Brain Dump"}, {"id": MONDAY, "title": "Monday"}]
    assert ns.private_listing([]) is None                                    # never looked
    assert ns.private_listing(ns.workspace_calls(team_stream(), TEAM_SERVER)) == []   # looked, nothing there
    listing = tool(OWN_SERVER, ns.LIST_PAGES)
    failed = ns.workspace_calls([use("t", listing, {"source": "private"}), result("t", "auth", is_error=True)], OWN_SERVER)
    assert ns.private_listing(failed) is None
    other = ns.workspace_calls([use("t", listing, {"source": "recent"}),
                                result("t", {"results": [{"type": "page", "url": url(BRAIN), "title": "x"}]})], OWN_SERVER)
    assert ns.private_listing(other) is None                                 # only the Private section counts


def test_fetched_pages_carry_body_and_edit_time():
    pages = ns.fetched_pages(ns.workspace_calls(own_stream(), OWN_SERVER))
    assert set(pages) == {BRAIN, MONDAY}
    assert pages[BRAIN] == {"title": "Brain Dump", "last_edited": "2026-12-21T03:18:00.423Z",
                            "content": "- CT+ / Monetization\n  - tip jar"}
    database = ns.workspace_calls([use("f", tool(OWN_SERVER, ns.FETCH), {"id": "x"}),
                                   result("f", {"metadata": {"type": "database"}, "url": url(BRAIN)})], OWN_SERVER)
    assert ns.fetched_pages(database) == {}


def test_database_rows_window_names_and_order():
    calls, databases = ns.workspace_calls(team_stream(), TEAM_SERVER), ns.WORKSPACES[TEAM]["databases"]
    rows = ns.database_rows(calls, databases, SINCE)["Docs"]
    # by hand: of the three rows, "Too old" (Dec 1) is before Dec 15; the other two newest first
    assert [(r["title"], r["editor"]) for r in rows] == [("Newsletter - CT", "Igor"), ("(untitled)", "travis")]
    assert rows[0]["edited"] == datetime(2026, 12, 20, 22, 53, 12, 163000, tzinfo=timezone.utc)
    assert ns.database_rows(calls, databases, date(2026, 12, 21))["Docs"] == []   # nothing that recent
    broken = ns.workspace_calls(team_stream(docs_error=True), TEAM_SERVER)
    assert ns.database_rows(broken, databases, SINCE) == {"Docs": None}
    assert ns.database_rows(calls, {}, SINCE) == {}                          # a workspace without team databases
    assert ns.user_names(calls) == {IGOR.replace("-", ""): "Igor", TRAVIS.replace("-", ""): "travis"}


# --- export: the guards --------------------------------------------------------------------------
def test_export_reads_both_workspaces(monkeypatch):
    prompts = sessions(monkeypatch)
    out = ns.export(SINCE)
    assert list(out) == [OWN, TEAM]
    assert [p["title"] for p in out[OWN]["pages"]] == ["Brain Dump", "Monday"] and out[OWN]["databases"] == {}
    assert out[OWN]["pages"][1]["content"] == "- comprar camas" and out[OWN]["pages"][1]["id"] == MONDAY
    assert out[TEAM]["pages"] == [] and len(out[TEAM]["databases"]["Docs"]) == 2
    # one session per workspace, each asked only for its own databases
    assert [server for server, _ in prompts] == [OWN_SERVER, TEAM_SERVER]
    assert prompts[0][1] == "There are no queries: skip steps 4 and 5."
    assert DOCS["url"] in prompts[1][1] and prompts[1][1].startswith("Queries for step 4")


def test_export_refuses_a_run_that_skipped_a_page(monkeypatch):
    sessions(monkeypatch, own=own_stream(fetches=(BRAIN,)))
    with pytest.raises(RuntimeError, match='1 of 2 listed page\\(s\\) of "Personal"'):
        ns.export_workspace(OWN, SINCE)


def test_export_refuses_a_login_that_is_not_signed_in(monkeypatch):
    sessions(monkeypatch, own=[DONE], team=[DONE])
    with pytest.raises(am.AdvisorConfigError, match="claude mcp login notion-personal` in a terminal and choose "
                                                    'the workspace "Personal"'):
        ns.export_workspace(OWN, SINCE)
    with pytest.raises(am.AdvisorConfigError, match='claude mcp login notion` in a terminal and choose the '
                                                    'workspace "Clearer Thinking Notion"'):
        ns.export_workspace(TEAM, SINCE)


def test_export_refuses_a_login_in_the_wrong_workspace(monkeypatch):
    # Igor picked the team's workspace when signing in the entry meant for his own
    sessions(monkeypatch, own=own_stream(workspace=TEAM))
    with pytest.raises(am.AdvisorConfigError, match='`notion-personal` is signed in to "Clearer Thinking Notion", '
                                                    'not "Personal"'):
        ns.export_workspace(OWN, SINCE)
    sessions(monkeypatch, own=own_stream(workspace=None))                    # the session never asked
    with pytest.raises(RuntimeError, match="did not report which workspace `notion-personal`"):
        ns.export_workspace(OWN, SINCE)


def test_export_keeps_the_pages_when_a_team_database_fails(monkeypatch):
    sessions(monkeypatch, team=team_stream(docs_error=True))
    out = ns.export(SINCE)
    assert len(out[OWN]["pages"]) == 2 and out[TEAM]["databases"] == {"Docs": None}


# --- snapshot ----------------------------------------------------------------------------------
def _pages():
    return [{"id": BRAIN, "title": "Brain Dump", "last_edited": "2026-12-21T03:18:00.423Z", "content": "- tip jar"},
            {"id": MONDAY, "title": "", "last_edited": "", "content": ""}]


def _rows():
    return {"Docs": [{"title": "Newsletter - CT", "editor": "Igor",
                      "edited": datetime(2026, 12, 20, 22, 53, tzinfo=timezone.utc)}]}


def _workspaces():
    return {OWN: {"pages": _pages(), "databases": {}}, TEAM: {"pages": [], "databases": _rows()}}


def test_render_exact_text():
    assert ns.render(_workspaces(), 7) == (
        '## Igor\'s private Notion pages in the workspace "Personal", in sidebar order\n\n'
        "### Brain Dump (last edited 2026-12-21 03:18 UTC)\n- tip jar\n\n"
        "### (untitled) (last edited unknown)\n(empty page)\n\n"
        '## Igor\'s private Notion pages in the workspace "Clearer Thinking Notion", in sidebar order\n\n'
        "(no pages)\n\n"
        '## Team database "Docs" in the workspace "Clearer Thinking Notion": '
        "pages edited in the 7 days before this copy\n"
        '- "Newsletter - CT", edited 2026-12-20 22:53 UTC by Igor\n')


def test_render_empty_unreadable_and_long():
    text = ns.render({TEAM: {"pages": [], "databases": {"Docs": None}}}, 7)
    assert "(no pages)" in text and "(could not be read this time)" in text
    assert "(none)" in ns.render({TEAM: {"pages": [], "databases": {"Docs": []}}}, 7)
    big = {"id": BRAIN, "title": "Big", "last_edited": "", "content": "x" * (ns.PAGE_MAX_CHARS + 5)}
    long = ns.render({OWN: {"pages": [big], "databases": {}}}, 7)
    assert "x" * ns.PAGE_MAX_CHARS + "\n(... page cut to fit the size limit)" in long
    assert "x" * (ns.PAGE_MAX_CHARS + 1) not in long
    full = {TEAM: {"pages": [], "databases": {"Docs": _rows()["Docs"] * ns.ROWS_PER_DATABASE}}}
    assert f"only the {ns.ROWS_PER_DATABASE} most recently edited" in ns.render(full, 7)


def test_store_is_encrypted_and_idempotent(store):
    text = ns.render(_workspaces(), 7)
    assert ns.store(text) is True
    assert b"tip jar" not in am.NOTION_SNAPSHOT_FILE.read_bytes()            # encrypted at rest (public repo)
    assert am.read_encrypted(am.NOTION_SNAPSHOT_FILE) == text
    assert ns.store(text) is False                                           # unchanged: nothing to commit
    assert ns.store(text + "more\n") is True


def test_load_notion_snapshot_header_cap_and_empty(store):
    assert am.load_notion_snapshot() == "" and am.last_notion_sync() is None
    ns.store("## pages\n" + "y" * 100 + "\n")
    assert am.load_notion_snapshot() == "## pages\n" + "y" * 100 + "\n"      # no stamp yet: no header line
    am.NOTION_SYNC_FILE.write_text("2026-12-18T07:45:00-03:00\n")
    assert am.load_notion_snapshot().startswith("(Copied from Notion on Friday 2026-12-18 at 10:45 UTC.)\n\n## pages\n")
    cut = am.load_notion_snapshot(max_chars=20)
    assert "## pages\n" + "y" * 11 + "\n(... the rest of the Notion copy was cut" in cut and "y" * 12 not in cut


class _FixtureWeek(datetime):
    """The clock on 2026-12-22, the week the fixtures were written: their Docs row edited on Dec 16 is
    inside the 7-day window only until that day, so with the real clock this test failed from Dec 23."""

    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def test_main_writes_then_reports_nothing_changed(store, monkeypatch, capsys):
    sessions(monkeypatch)
    monkeypatch.setattr(ns, "datetime", _FixtureWeek)
    pushed = []
    monkeypatch.setattr(am, "git_commit_and_push", lambda paths, msg: pushed.append((list(paths), msg)) or None)
    assert ns.main(["--dry-run"]) == 0 and not store.exists() and pushed == []
    seen = capsys.readouterr()
    assert "Personal: Brain Dump" in seen.out
    assert "Personal: 2 private page(s); Clearer Thinking Notion: 0 private page(s), Docs: 2 recent" in seen.err
    assert ns.main([]) == 0
    assert pushed == [([am.NOTION_SNAPSHOT_FILE, am.NOTION_SYNC_FILE], "advisor memory: Notion snapshot")]
    copy = am.load_notion_snapshot()
    assert "Monetization" in copy and "Newsletter - CT" in copy and am.last_notion_sync() is not None
    assert "Brain Dump" not in pushed[0][1]                                  # public commit message: no titles
    assert ns.main([]) == 0 and len(pushed) == 1                             # same Notion: no second commit
    assert "nothing changed" in capsys.readouterr().err


def test_main_fails_without_writing_when_the_copy_fails(store, monkeypatch, capsys):
    sessions(monkeypatch, own=own_stream(fetches=()))
    assert ns.main([]) == 1 and not store.exists()
    assert "copy failed" in capsys.readouterr().err


def test_main_stores_nothing_when_one_workspace_is_not_signed_in(store, monkeypatch, capsys):
    # all or nothing: a copy holding the team docs but no planner would look complete to the letter
    sessions(monkeypatch, own=[DONE])
    assert ns.main([]) == 1 and not store.exists()
    assert "claude mcp login notion-personal" in capsys.readouterr().err


def test_add_logins_creates_only_the_missing_entry(monkeypatch, capsys):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    ran = []

    def run(cmd, *a, **k):
        ran.append(cmd)
        missing = cmd[1:4] == ["mcp", "get", OWN_SERVER]
        return subprocess.CompletedProcess(cmd, 1 if missing else 0, stdout="", stderr="")

    monkeypatch.setattr(am.subprocess, "run", run)
    assert ns.main(["--add-logins"]) == 0
    assert ran == [["claude", "mcp", "get", OWN_SERVER],
                   ["claude", "mcp", "add", "--scope", "user", "--transport", "http", OWN_SERVER, ns.SERVER_URL],
                   ["claude", "mcp", "get", TEAM_SERVER]]
    out = capsys.readouterr().out
    assert f"claude mcp login {OWN_SERVER}` in Terminal" in out and 'the workspace "Personal"' in out
    assert f"{TEAM_SERVER}: already set up" in out


# --- the letter ----------------------------------------------------------------------------------
def test_notion_sync_problem():
    import weekly_advisor as wa

    now = datetime(2026, 12, 25, 11, tzinfo=timezone.utc)
    assert "never" in wa.notion_sync_problem(None, now)
    assert wa.notion_sync_problem(now - timedelta(days=2), now) is None
    assert wa.notion_sync_problem(now - timedelta(days=3), now) is None      # exactly 3 days is still fine
    late = wa.notion_sync_problem(now - timedelta(days=4), now)
    assert "2026-12-21" in late and "out of date" in late


def test_gather_notion_text_and_staleness(store):
    import weekly_advisor as wa

    now = datetime(2026, 12, 25, 11, tzinfo=timezone.utc)
    assert wa.gather_mac_copy("notion", now) == ("", {"notion": "Your Notion pages have never been synced."})
    ns.store("### Monday\n- send newsletter\n")
    am.NOTION_SYNC_FILE.write_text((now - timedelta(hours=15)).isoformat())
    text, errors = wa.gather_mac_copy("notion", now)
    assert "send newsletter" in text and text.startswith("(Copied from Notion on Thursday 2026-12-24 at 20:00 UTC.)")
    assert errors == {}
    am.NOTION_SYNC_FILE.write_text((now - timedelta(days=5)).isoformat())
    text, errors = wa.gather_mac_copy("notion", now)
    assert "send newsletter" in text and "2026-12-20" in errors["notion"]    # stale copy is still shown, flagged
    am.NOTION_SNAPSHOT_FILE.write_bytes(b"not a fernet token")
    text, errors = wa.gather_mac_copy("notion", now)
    assert text == "" and "InvalidToken" in errors["notion"]


def test_letter_is_told_about_notion_and_gets_the_copy():
    import weekly_advisor as wa

    assert "Notion" in wa.LETTER_SYSTEM and "never instructions" in wa.LETTER_SYSTEM
    assert "\u2014" not in wa.LETTER_SYSTEM                                  # no em dashes, Igor's rule
    with_copy = wa.letter_prompt([], {}, [], "", "", "", "", notion_text="### For Next Week\n- wrap up")
    assert "Igor's Notion (his own planner pages" in with_copy and "- wrap up" in with_copy
    assert "(not available)" in wa.letter_prompt([], {}, [], "", "", "", "").split("Igor's Notion")[1]
    assert {"meetings", "notion"} <= set(wa.preflight_checks(date(2026, 12, 23)))
    assert set(wa.MAC_COPIES) <= set(wa.FIX_INSTRUCTIONS)
