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
DOCS = ns.TEAM_DATABASES["Docs"]


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setenv(am.KEY_ENV, am.generate_key())
    monkeypatch.setattr(am, "NOTION_DIR", tmp_path / "notion")
    monkeypatch.setattr(am, "NOTION_SNAPSHOT_FILE", tmp_path / "notion" / "snapshot.md.enc")
    monkeypatch.setattr(am, "NOTION_SYNC_FILE", tmp_path / "notion" / "last_sync.txt")
    return tmp_path / "notion"


# --- a synthetic session stream, shaped like `claude -p --output-format stream-json` ----------
def url(pid):
    return f"https://app.notion.com/p/{pid}?pvs=204"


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


def stream(fetches=(BRAIN, MONDAY), docs_rows=None, docs_error=False, reply="DONE"):
    """List (2 pages + 1 database), fetch the given pages, query Docs, list users, final reply."""
    since = date(2026, 12, 15)
    bodies = {BRAIN: ("Brain Dump", "- CT+ / Monetization\n  - tip jar"), MONDAY: ("Monday", "- comprar camas")}
    rows = docs_rows if docs_rows is not None else [
        {"Name": "Newsletter - CT", "Last Edit": "2026-12-20T22:53:12.163Z", "Last Edited By": f"user://{IGOR}"},
        {"Name": "", "Last Edit": "2026-12-16T09:00:00.000Z", "Last Edited By": f"user://{TRAVIS}"},
        {"Name": "Too old", "Last Edit": "2026-12-01T19:26:06.958Z", "Last Edited By": "user://nobody"}]
    lines = [json.dumps({"type": "system", "subtype": "init"}),
             use("t1", ns.LIST_PAGES, {"source": "private", "limit": 100}),
             result("t1", {"results": [{"type": "page", "url": url(BRAIN), "title": "Brain Dump"},
                                       {"type": "database", "url": url("a" * 32), "title": "Memories"},
                                       {"type": "page", "url": url(MONDAY), "title": "Monday"}]})]
    for n, pid in enumerate(fetches):
        lines += [use(f"f{n}", ns.FETCH, {"id": url(pid)}),
                  result(f"f{n}", fetch_payload(pid, *bodies[pid]), as_blocks=bool(n))]
    lines += [use("q1", ns.QUERY, ns.database_query(DOCS, since)),
              result("q1", "boom" if docs_error else {"results": rows, "has_more": False}, is_error=docs_error),
              use("u1", ns.GET_USERS, {}),
              result("u1", {"results": [{"type": "person", "id": IGOR, "name": "Igor", "email": "igor@example.org"},
                                        {"type": "person", "id": TRAVIS, "name": "travis@example.org",
                                         "email": "travis@example.org"}]}),
              "not json",
              json.dumps({"type": "result", "is_error": False, "result": reply, "num_turns": 6})]
    return lines


def fake_run(lines):
    def run(*a, **k):
        return subprocess.CompletedProcess(a, 0, stdout="\n".join(lines) + "\n", stderr="")
    return run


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


def test_show_time_is_utc_and_tolerant():
    assert ns.show_time("2026-12-21T03:18:00.423Z") == "2026-12-21 03:18 UTC"
    assert ns.show_time("2026-12-21T00:18:00-03:00") == "2026-12-21 03:18 UTC"
    assert ns.show_time(datetime(2026, 12, 21, 3, 18, tzinfo=timezone.utc)) == "2026-12-21 03:18 UTC"
    assert ns.show_time("") == "unknown" and ns.show_time(None) == "unknown"


def test_database_query_filters_on_the_edit_date():
    q = ns.database_query(DOCS, date(2026, 12, 15))["data"]
    assert q["data_source_url"] == DOCS["url"] and q["mode"] == "rows"
    f = q["filter"]["filters"][0]
    assert (f["property"], f["operator"], f["value"]["value"]) == ("Last Edit", "date_is_on_or_after", "2026-12-15")
    assert q["sort"] == [{"property": "Last Edit", "direction": "descending"}]


def test_notion_command_allows_only_the_read_tools(monkeypatch):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    cmd = ns.notion_command()
    assert cmd[cmd.index("--allowedTools") + 1:] == ns.NOTION_TOOLS      # nothing after the allow list
    assert all(t.startswith("mcp__notion__notion-") for t in ns.NOTION_TOOLS)
    assert not any(w in t for t in ns.NOTION_TOOLS for w in ("create", "update", "delete", "move", "upload"))
    assert "--strict-mcp-config" in cmd and cmd[cmd.index("--tools") + 1] == ""
    assert json.loads(cmd[cmd.index("--mcp-config") + 1]) == {
        "mcpServers": {"notion": {"type": "http", "url": "https://mcp.notion.com/mcp"}}}


# --- reading the stream ------------------------------------------------------------------------
def test_stream_tool_calls_pairs_results_with_calls():
    calls = am.stream_tool_calls(stream())
    assert [c["name"] for c in calls] == [ns.LIST_PAGES, ns.FETCH, ns.FETCH, ns.QUERY, ns.GET_USERS]
    assert calls[0]["input"] == {"source": "private", "limit": 100}
    assert json.loads(calls[1]["result"])["title"] == "Brain Dump"          # result given as a string
    assert json.loads(calls[2]["result"])["title"] == "Monday"              # result given as text blocks
    assert not any(c["is_error"] for c in calls)
    pending = am.stream_tool_calls([use("x", ns.FETCH, {"id": "p"})])
    assert pending == [{"name": ns.FETCH, "input": {"id": "p"}, "result": None, "is_error": False}]
    assert am.stream_tool_calls([]) == [] and am.stream_tool_calls(["{}", "[1]", "nope"]) == []


def test_private_listing_keeps_pages_in_order_and_skips_databases():
    calls = am.stream_tool_calls(stream())
    assert ns.private_listing(calls) == [{"id": BRAIN, "title": "Brain Dump"}, {"id": MONDAY, "title": "Monday"}]
    assert ns.private_listing([]) is None                                    # never looked
    empty = am.stream_tool_calls([use("t", ns.LIST_PAGES, {"source": "private"}), result("t", {"results": []})])
    assert ns.private_listing(empty) == []                                   # looked, nothing there
    failed = am.stream_tool_calls([use("t", ns.LIST_PAGES, {"source": "private"}), result("t", "auth", is_error=True)])
    assert ns.private_listing(failed) is None
    other = am.stream_tool_calls([use("t", ns.LIST_PAGES, {"source": "recent"}),
                                  result("t", {"results": [{"type": "page", "url": url(BRAIN), "title": "x"}]})])
    assert ns.private_listing(other) is None                                 # only the Private section counts


def test_fetched_pages_carry_body_and_edit_time():
    pages = ns.fetched_pages(am.stream_tool_calls(stream()))
    assert set(pages) == {BRAIN, MONDAY}
    assert pages[BRAIN] == {"title": "Brain Dump", "last_edited": "2026-12-21T03:18:00.423Z",
                            "content": "- CT+ / Monetization\n  - tip jar"}
    database = am.stream_tool_calls([use("f", ns.FETCH, {"id": "x"}),
                                     result("f", {"metadata": {"type": "database"}, "url": url(BRAIN)})])
    assert ns.fetched_pages(database) == {}


def test_database_rows_window_names_and_order():
    calls = am.stream_tool_calls(stream())
    rows = ns.database_rows(calls, date(2026, 12, 15))["Docs"]
    # by hand: of the three rows, "Too old" (Dec 1) is before Dec 15; the other two newest first
    assert [(r["title"], r["editor"]) for r in rows] == [("Newsletter - CT", "Igor"), ("(untitled)", "travis")]
    assert rows[0]["edited"] == datetime(2026, 12, 20, 22, 53, 12, 163000, tzinfo=timezone.utc)
    assert ns.database_rows(calls, date(2026, 12, 21))["Docs"] == []         # nothing that recent
    assert ns.database_rows(am.stream_tool_calls(stream(docs_error=True)), date(2026, 12, 15)) == {"Docs": None}
    assert ns.user_names(calls) == {IGOR.replace("-", ""): "Igor", TRAVIS.replace("-", ""): "travis"}


# --- export: the guards --------------------------------------------------------------------------
def test_export_returns_pages_and_rows(monkeypatch):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", fake_run(stream()))
    pages, databases = ns.export(date(2026, 12, 15))
    assert [p["title"] for p in pages] == ["Brain Dump", "Monday"]
    assert pages[1]["content"] == "- comprar camas" and pages[1]["id"] == MONDAY
    assert len(databases["Docs"]) == 2


def test_export_refuses_a_run_that_skipped_a_page(monkeypatch):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", fake_run(stream(fetches=(BRAIN,))))
    with pytest.raises(RuntimeError, match="1 of 2 listed page"):
        ns.export(date(2026, 12, 15))


def test_export_refuses_a_run_that_never_read_notion(monkeypatch):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    done = json.dumps({"type": "result", "is_error": False, "result": "DONE", "num_turns": 1})
    monkeypatch.setattr(am.subprocess, "run", fake_run([done]))
    with pytest.raises(am.AdvisorConfigError, match="claude mcp login notion"):
        ns.export(date(2026, 12, 15))


def test_export_keeps_the_planner_when_a_team_database_fails(monkeypatch):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", fake_run(stream(docs_error=True)))
    pages, databases = ns.export(date(2026, 12, 15))
    assert len(pages) == 2 and databases == {"Docs": None}


# --- snapshot ----------------------------------------------------------------------------------
def _pages():
    return [{"id": BRAIN, "title": "Brain Dump", "last_edited": "2026-12-21T03:18:00.423Z", "content": "- tip jar"},
            {"id": MONDAY, "title": "", "last_edited": "", "content": ""}]


def _rows():
    return {"Docs": [{"title": "Newsletter - CT", "editor": "Igor",
                      "edited": datetime(2026, 12, 20, 22, 53, tzinfo=timezone.utc)}]}


def test_render_exact_text():
    assert ns.render(_pages(), _rows(), 7) == (
        "## Igor's private Notion pages (his planner and notes), in sidebar order\n\n"
        "### Brain Dump (last edited 2026-12-21 03:18 UTC)\n- tip jar\n\n"
        "### (untitled) (last edited unknown)\n(empty page)\n\n"
        '## Team database "Docs": pages edited in the 7 days before this copy\n'
        '- "Newsletter - CT", edited 2026-12-20 22:53 UTC by Igor\n')


def test_render_empty_unreadable_and_long():
    text = ns.render([], {"Docs": None}, 7)
    assert "(no pages)" in text and "(could not be read this time)" in text
    assert "(none)" in ns.render([], {"Docs": []}, 7)
    long = ns.render([{"id": BRAIN, "title": "Big", "last_edited": "", "content": "x" * (ns.PAGE_MAX_CHARS + 5)}], {}, 7)
    assert "x" * ns.PAGE_MAX_CHARS + "\n(... page cut to fit the size limit)" in long
    assert "x" * (ns.PAGE_MAX_CHARS + 1) not in long
    full = {"Docs": _rows()["Docs"] * ns.ROWS_PER_DATABASE}
    assert f"only the {ns.ROWS_PER_DATABASE} most recently edited" in ns.render([], full, 7)


def test_store_is_encrypted_and_idempotent(store):
    text = ns.render(_pages(), _rows(), 7)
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


def test_main_writes_then_reports_nothing_changed(store, monkeypatch, capsys):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", fake_run(stream()))
    pushed = []
    monkeypatch.setattr(am, "git_commit_and_push", lambda paths, msg: pushed.append((list(paths), msg)) or None)
    assert ns.main(["--dry-run"]) == 0 and not store.exists() and pushed == []
    assert "Brain Dump" in capsys.readouterr().out
    assert ns.main([]) == 0
    assert pushed == [([am.NOTION_SNAPSHOT_FILE, am.NOTION_SYNC_FILE], "advisor memory: Notion snapshot")]
    assert "Monetization" in am.load_notion_snapshot() and am.last_notion_sync() is not None
    assert "Brain Dump" not in pushed[0][1]                                  # public commit message: no titles
    assert ns.main([]) == 0 and len(pushed) == 1                             # same Notion: no second commit
    assert "nothing changed" in capsys.readouterr().err


def test_main_fails_without_writing_when_the_copy_fails(store, monkeypatch, capsys):
    monkeypatch.setattr(am, "find_claude_binary", lambda: "claude")
    monkeypatch.setattr(am.subprocess, "run", fake_run(stream(fetches=())))
    monkeypatch.setattr(am.time, "sleep", lambda s: None)
    assert ns.main([]) == 1 and not store.exists()
    assert "copy failed" in capsys.readouterr().err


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
