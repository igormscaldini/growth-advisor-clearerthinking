"""Weekly read (weekly_reading.py): the three-step pipeline, the checks the script makes on the
research itself, the encrypted log of editions, and the workflow that runs it on Mondays."""
import json
from datetime import date
from pathlib import Path

import pytest

import advisor_memory as am
import weekly_reading as wr

TODAY = date(2026, 12, 28)
SECRET = "PRIVATE-NOTE-ZX81"          # stands for anything in his private notes
MAIN = "https://example.org/essay"
RADAR = "https://news.example.com/item?id=7"


# --- synthetic session streams, shaped like `claude -p --output-format stream-json` -----------
def use(call_id, name, args):
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": call_id, "name": name, "input": args}]}})


def result(call_id, text, is_error=False):
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text}
    if is_error:
        block["is_error"] = True
    return json.dumps({"type": "user", "message": {"content": [block]}})


def stream(searches=6, pages=(MAIN, RADAR, "https://a.example/1", "https://b.example/2"), dossier="DOSSIER"):
    lines = []
    for n in range(searches):
        lines += [use(f"s{n}", "WebSearch", {"query": f"q{n}"}),
                  result(f"s{n}", f'Links: [{{"title":"t","url":"https://found.example/{n}"}}]')]
    for n, page in enumerate(pages):
        lines += [use(f"f{n}", "WebFetch", {"url": page, "prompt": "title?"}), result(f"f{n}", "The title is X.")]
    return [*lines, json.dumps({"type": "result", "is_error": False, "result": dossier, "num_turns": 9})]


EDITION = (f"SUBJECT: {wr.SUBJECT_PREFIX}: a hook\n"
           f"THE READ (about 12 min)\nAn Essay, by A. Author\n{MAIN}\n\n"
           f"ON THE RADAR\n- An item.\n{RADAR}")


@pytest.fixture
def memory(monkeypatch, tmp_path):
    """A memory key and an empty log in a temp folder."""
    monkeypatch.setenv(am.KEY_ENV, am.generate_key())
    monkeypatch.setattr(wr, "LOG_FILE", tmp_path / "reading" / "log.json.enc")
    return tmp_path


@pytest.fixture
def pipeline(monkeypatch, memory):
    """The whole run with every outside call faked. Returns what each fake received."""
    seen = {"claude": [], "research": [], "sent": [], "pushed": []}
    context = {"goals": "GOALS: be number one", "figures": "{}", "memory": SECRET, "knowledge": "",
               "sessions": "", "meetings": "", "notion": "", "errors": {}}
    monkeypatch.setattr(wr, "gather_context", lambda today: dict(context, errors=dict(context["errors"])))

    def claude_text(system, user, max_tokens=4000):
        seen["claude"].append((system, user))
        return '["angle one", "angle two"]' if system == wr.PLAN_SYSTEM else EDITION

    def run_session(cmd, user, timeout=0):
        seen["research"].append((cmd, user, timeout))
        return seen.get("stream") or stream(), "DOSSIER"

    monkeypatch.setattr(am, "find_claude_binary", lambda: "/bin/claude")
    monkeypatch.setattr(am, "claude_text", claude_text)
    monkeypatch.setattr(am, "run_connector_session", run_session)
    monkeypatch.setattr(am.time, "sleep", lambda s: None)
    monkeypatch.setattr(am, "git_commit_and_push", lambda paths, msg: seen["pushed"].append((paths, msg)))
    monkeypatch.setattr(wr.email_transport, "send_or_alert",
                        lambda subject, body, to, **kw: seen["sent"].append((subject, body, to, kw)) or True)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    return seen


# --- context ---------------------------------------------------------------------------------
def test_goal_figures_keeps_the_figures_and_drops_the_daily_series(tmp_path):
    snapshot = {
        "generated_at": "2026-12-22T07:18:06+00:00",
        "snapshots": {"current_mrr": 5275.6, "active_subscribers": 89, "monthly": [1, 2, 3],
                      "avg_unique_opens_per_campaign": {"avg_unique_opens": 93438, "editions": [1, 2]}},
        "periods": {"30d": {"start": "2026-11-23", "end": "2026-12-22",
                            "current": {"stripe_m": {"revenue_usd": 7147.77, "daily": [1, 2]},
                                        "bh": {"open_rate": 0.32, "total_subscribers": 658882},
                                        "ga4": {"users": 255741, "sessions": 98925},
                                        "ga4_daily": [1], "flow": {"x": 1}},
                            "prior": {"stripe_m": {"revenue_usd": 6000.0, "daily": [3]}}}},
    }
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(snapshot))
    assert json.loads(wr.goal_figures(path)) == {
        "how_to_read": wr.HOW_TO_READ,
        "as_of": "2026-12-22T07:18:06+00:00",
        "now": {"current_mrr": 5275.6, "active_subscribers": 89,
                "avg_unique_opens_per_campaign": {"avg_unique_opens": 93438}},
        "last_30_days": {"start": "2026-11-23", "end": "2026-12-22",
                         # no GA4 users (mostly opened emails) and no list size (it is today's)
                         "ga4": {"sessions": 98925},
                         "stripe_m": {"revenue_usd": 7147.77}, "bh": {"open_rate": 0.32}},
        "the_30_days_before": {"stripe_m": {"revenue_usd": 6000.0}},
    }


def test_goal_figures_reads_the_real_snapshot_file():
    figures = json.loads(wr.goal_figures())
    assert set(figures) == {"how_to_read", "as_of", "now", "last_30_days", "the_30_days_before"}
    for period in ("last_30_days", "the_30_days_before"):
        assert "users" not in figures[period].get("ga4", {})
        assert "total_subscribers" not in figures[period].get("bh", {})
    assert "list" not in {type(v).__name__ for v in figures["now"].values()}


def test_gather_context_keeps_going_when_a_source_fails(monkeypatch):
    def broken():
        raise am.MemoryKeyMissing("no key")

    monkeypatch.setattr(wr, "_sources", lambda today: {"goals": lambda: "G", "memory": broken, "notion": lambda: None})
    context = wr.gather_context(TODAY)
    assert context == {"goals": "G", "memory": "", "notion": "", "errors": {"memory": "MemoryKeyMissing: no key"}}


def test_every_source_has_its_place_in_the_private_context():
    context = {label: f"<{label}>" for label in wr._sources(TODAY)}
    text = wr.private_context(context)
    assert all(f"<{label}>" in text for label in context)


# --- step 1: plan ------------------------------------------------------------------------------
def test_parse_angles_caps_what_may_leave_for_the_web_session():
    long = "word " * 80
    reply = "Here you go:\n" + json.dumps(
        ["  email   deliverability\nat Gmail ", long, 7, {"a": 1}, "see https://x.example/a", "write to bob@x.example", ""]
        + [f"angle {n}" for n in range(20)])
    angles = wr.parse_angles(reply)
    assert angles[0] == "email deliverability at Gmail"
    assert angles[1] == ("word " * 80)[:wr.ANGLE_MAX_CHARS].strip() and len(angles[1]) <= wr.ANGLE_MAX_CHARS
    assert angles[2] == "angle 0"                       # the number, the object, the link and the address are gone
    assert len(angles) == wr.MAX_ANGLES
    assert wr.parse_angles("no array here") == []


def test_plan_angles_falls_back_to_the_standing_angles(monkeypatch):
    context = {label: "" for label in wr._sources(TODAY)}
    monkeypatch.setattr(am, "claude_text", lambda system, user, max_tokens=4000: "I would rather not")
    angles, problem = wr.plan_angles(context, [], TODAY)
    assert angles == wr.DEFAULT_ANGLES and angles is not wr.DEFAULT_ANGLES and "no usable search angle" in problem

    def overloaded(system, user, max_tokens=4000):
        raise RuntimeError("API Error: overloaded")

    monkeypatch.setattr(am, "claude_text", overloaded)
    assert wr.plan_angles(context, [], TODAY) == (wr.DEFAULT_ANGLES, "RuntimeError: API Error: overloaded")

    def logged_out(system, user, max_tokens=4000):
        raise am.AdvisorConfigError("Not logged in")

    monkeypatch.setattr(am, "claude_text", logged_out)
    with pytest.raises(am.AdvisorConfigError):          # research would fail the same way: stop here
        wr.plan_angles(context, [], TODAY)


def test_standing_angles_fit_the_same_limits():
    assert wr.parse_angles(json.dumps(wr.DEFAULT_ANGLES)) == wr.DEFAULT_ANGLES


# --- step 2: research ----------------------------------------------------------------------------
def test_norm_url_reduces_a_link_to_what_identifies_the_page():
    assert wr.norm_url("https://www.Example.org/Essay/") == "example.org/Essay"
    assert wr.norm_url("http://example.org/Essay#part-2") == "example.org/Essay"
    assert wr.norm_url("https://example.org/item?id=7") == "example.org/item?id=7"
    assert wr.norm_url("https://example.org") == "example.org"


def test_find_links_in_order_once_each_without_trailing_punctuation():
    text = f'Read {MAIN}. Then ({RADAR}), then "{MAIN}" again; not this: https:// nor http://.'
    assert wr.find_links(text) == [MAIN, RADAR]
    assert wr.find_links("") == [] and wr.find_links(None) == []


def test_research_record_counts_only_what_worked():
    lines = [
        use("s1", "WebSearch", {"query": "a"}), result("s1", 'Links: [{"url":"https://www.seen.example/page"}]'),
        use("s2", "WebSearch", {"query": "b"}), result("s2", "rate limited", is_error=True),
        use("s3", "WebSearch", {"query": "c"}),                                    # no result arrived
        use("f1", "WebFetch", {"url": "https://www.example.org/essay/", "prompt": "p"}), result("f1", "Title: X"),
        use("f2", "WebFetch", {"url": "https://blocked.example/x", "prompt": "p"}), result("f2", "403", is_error=True),
        use("b1", "Bash", {"command": "ls"}), result("b1", "nothing"),
    ]
    record = wr.research_record(am.stream_tool_calls(lines))
    assert record == {"searches": 1, "opened": {"example.org/essay"},
                      "seen": {"example.org/essay", "seen.example/page"}}


WALL = "The page is a bot check titled 'Checking your browser - reCAPTCHA'. It holds no article text."


def test_a_page_that_answered_with_a_wall_is_seen_but_not_opened():
    article_about_captchas = "CAPTCHA tests were introduced in 2003. " * 60          # long: a real page
    lines = [
        use("f1", "WebFetch", {"url": "https://walled.example/paper", "prompt": "p"}), result("f1", WALL),
        use("f2", "WebFetch", {"url": "https://retry.example/paper", "prompt": "p"}), result("f2", WALL),
        use("f3", "WebFetch", {"url": "https://retry.example/paper/", "prompt": "q"}), result("f3", "Title: X. n = 257."),
        use("f4", "WebFetch", {"url": "https://history.example/captcha", "prompt": "p"}),
        result("f4", article_about_captchas),
    ]
    record = wr.research_record(am.stream_tool_calls(lines))
    assert record["opened"] == {"retry.example/paper", "history.example/captcha"}     # the second try counted
    assert record["seen"] == record["opened"] | {"walled.example/paper"}
    # so a link to the walled page is named in the footer instead of passing as read
    links = wr.check_links("Read https://walled.example/paper", record)
    assert links == {"search_only": ["https://walled.example/paper"], "unseen": []}


def test_hit_a_wall_by_hand():
    assert wr.hit_a_wall(WALL)
    assert wr.hit_a_wall("Access denied (403 Forbidden).")
    assert wr.hit_a_wall("I was unable to access the page.")
    assert not wr.hit_a_wall("Title: Pay-what-you-want. 8.39% of 28,263 bought at $0.92.")
    assert not wr.hit_a_wall("x" * wr.WALL_MAX_CHARS + " captcha")                    # long answers are pages


def test_research_session_gets_web_tools_and_public_material_only(pipeline):
    dossier, record = wr.research("GOALS: be number one", ["angle one"], ["https://old.example/sent"], TODAY)
    (cmd, user, timeout), = pipeline["research"]
    assert dossier == "DOSSIER" and record["searches"] == 6 and len(record["opened"]) == 4
    assert cmd[cmd.index("--tools") + 1] == "WebSearch,WebFetch"
    assert cmd[cmd.index("--allowedTools") + 1:][:2] == ["WebSearch", "WebFetch"]
    assert cmd[cmd.index("--output-format") + 1] == "stream-json" and "--strict-mcp-config" in cmd
    assert cmd[cmd.index("--system-prompt") + 1] == wr.RESEARCH_SYSTEM
    assert timeout == wr.RESEARCH_TIMEOUT_S
    assert user == ("Today is 2026-12-28.\n\nThe team's public goals for the year:\nGOALS: be number one\n\n"
                    "Search angles for this week:\n- angle one\n\n"
                    "Links already sent (leave these out):\n- https://old.example/sent")


def test_research_refuses_a_run_that_was_not_broad(pipeline):
    pipeline["stream"] = stream(searches=wr.MIN_SEARCHES - 1)
    with pytest.raises(RuntimeError, match="too thin \\(5 searches, 4 pages opened"):
        wr.research("G", ["a"], [], TODAY)
    assert len(pipeline["research"]) == wr.RESEARCH_ATTEMPTS        # tried again before giving up

    pipeline["stream"] = stream(pages=(MAIN, RADAR, "https://a.example/1"))
    with pytest.raises(RuntimeError, match="6 searches, 3 pages opened"):
        wr.research("G", ["a"], [], TODAY)

    pipeline["stream"] = stream(pages=(MAIN, MAIN + "/", "https://www.example.org/essay", RADAR))
    with pytest.raises(RuntimeError, match="6 searches, 2 pages opened"):   # one page opened three times is one page
        wr.research("G", ["a"], [], TODAY)


# --- step 3: write, and the script's own checks ----------------------------------------------------
def test_no_em_dashes():
    assert wr.no_em_dashes("Opens fell — a lot – really") == "Opens fell, a lot, really"
    assert wr.no_em_dashes("from 2019–2024, pages 10–12") == "from 2019-2024, pages 10-12"
    assert wr.no_em_dashes("in 2024 — 30 points down") == "in 2024, 30 points down"
    assert wr.no_em_dashes("a well-known co-author") == "a well-known co-author"


def test_parse_edition_subject_always_carries_the_prefix():
    assert wr.parse_edition(f"SUBJECT: {wr.SUBJECT_PREFIX}: a hook — sharp\n\nBody — here.", TODAY) == (
        f"{wr.SUBJECT_PREFIX}: a hook, sharp", "Body, here.")
    assert wr.parse_edition("subject: Goal 4 is in the wrong unit\nBody", TODAY) == (
        f"{wr.SUBJECT_PREFIX}: Goal 4 is in the wrong unit", "Body")
    assert wr.parse_edition("THE READ\nBody", TODAY) == (f"{wr.SUBJECT_PREFIX}, 2026-12-28", "THE READ\nBody")
    assert wr.parse_edition("SUBJECT:\nBody", TODAY) == (f"{wr.SUBJECT_PREFIX}, 2026-12-28", "Body")


def test_write_edition_needs_a_link(monkeypatch):
    context = {label: "" for label in wr._sources(TODAY)}
    monkeypatch.setattr(am, "claude_text", lambda system, user, max_tokens=4000: "SUBJECT: x\nNothing to read.")
    with pytest.raises(RuntimeError, match="no email with a link"):
        wr.write_edition(context, [], "DOSSIER", TODAY)


def long_edition(words: int, links=(MAIN, RADAR)) -> str:
    """An edition of exactly `words` words: the subject line, filler, and the links at the end."""
    filler = " ".join(["word"] * (words - len(links)))
    return f"SUBJECT: {wr.SUBJECT_PREFIX}: a hook\n{filler}\n" + "\n".join(links)


def writer(monkeypatch, *replies):
    """Fake the writer: it answers with `replies` in order (an exception is raised). Returns the prompts."""
    prompts, queue = [], list(replies)

    def claude_text(system, user, max_tokens=4000):
        prompts.append(user)
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(am, "claude_text", claude_text)
    return prompts


CONTEXT = {label: "" for label in ("goals", "figures", "memory", "knowledge", "sessions", "meetings", "notion")}


def test_an_edition_within_the_limit_is_written_in_one_call(monkeypatch):
    prompts = writer(monkeypatch, long_edition(wr.MAX_WORDS))
    subject, body = wr.write_edition(CONTEXT, [], "DOSSIER", TODAY)
    assert len(prompts) == 1 and len(body.split()) == wr.MAX_WORDS


def test_an_edition_over_the_limit_is_cut_once(monkeypatch, capsys):
    prompts = writer(monkeypatch, long_edition(781), long_edition(540, links=(MAIN,)))   # the cut drops a radar item
    subject, body = wr.write_edition(CONTEXT, [], "DOSSIER", TODAY)
    assert len(body.split()) == 540 and wr.find_links(body) == [MAIN]
    assert len(prompts) == 2
    assert prompts[1].startswith("This draft of this week's email runs to 781 words and the limit is 650.")
    assert f"cut to {wr.CUT_TO_WORDS} words or fewer" in prompts[1] and RADAR in prompts[1]
    assert "DOSSIER" not in prompts[1]                       # the cut works from the draft alone: nothing new to add
    assert "[reading] edition cut from 781 to 540 words" in capsys.readouterr().err


@pytest.mark.parametrize("second_reply", [
    RuntimeError("claude is down"),                                       # the cut failed
    long_edition(781),                                                    # no shorter
    long_edition(500, links=(RADAR,)),                                    # lost the main read
    long_edition(500, links=(MAIN, "https://new.example/invented")),      # brought in a link
    "SUBJECT: x\nNo links at all.",
])
def test_the_long_draft_is_kept_when_the_cut_is_not_usable(monkeypatch, second_reply):
    writer(monkeypatch, long_edition(781), second_reply)
    subject, body = wr.write_edition(CONTEXT, [], "DOSSIER", TODAY)
    assert len(body.split()) == 781 and wr.find_links(body) == [MAIN, RADAR]


def test_check_links_and_the_footer_text():
    record = {"searches": 12, "opened": {"example.org/essay"}, "seen": {"example.org/essay", "found.example/3"}}
    body = f"{MAIN}\nhttps://www.found.example/3\nhttps://invented.example/paper"
    links = wr.check_links(body, record)
    assert links == {"search_only": ["https://www.found.example/3"], "unseen": ["https://invented.example/paper"]}
    assert wr.footer_lines(record, links, {"notion": "FileNotFoundError: gone"}) == [
        "Research this week: 12 searches, 1 pages opened.",
        "Links above that I saw but did not open and read (a search result only, or the site blocked "
        "the page): https://www.found.example/3",
        "Links above that appear nowhere in this week's research, so check them before trusting them: "
        "https://invented.example/paper",
        "Written without: notion (FileNotFoundError: gone)",
    ]
    clean = wr.check_links(MAIN, record)
    assert clean == {"search_only": [], "unseen": []}
    assert wr.footer_lines(record, clean, {}) == ["Research this week: 12 searches, 1 pages opened."]


# --- the log ---------------------------------------------------------------------------------------
def test_log_is_encrypted_and_feeds_the_next_editions(memory):
    assert wr.load_log() == [] and wr.sent_text([]) == "(none yet: this is the first edition)"
    wr.append_log({"date": "2026-12-21", "subject": "Weekly read: one", "links": [MAIN, RADAR], "body": "B1"})
    wr.append_log({"date": "2026-12-28", "subject": "Weekly read: two", "links": [RADAR, "https://c.example/3"], "body": "B2"})
    raw = wr.LOG_FILE.read_bytes()
    assert b"Weekly read" not in raw and b"example.org" not in raw
    log = wr.load_log()
    assert [e["subject"] for e in log] == ["Weekly read: one", "Weekly read: two"]
    assert wr.sent_links(log) == [MAIN, RADAR, "https://c.example/3"]
    assert wr.sent_text(log) == (f"- 2026-12-21 | Weekly read: one | {MAIN} {RADAR}\n"
                                 f"- 2026-12-28 | Weekly read: two | {RADAR} https://c.example/3")
    assert wr.sent_text(log, last=1).startswith("- 2026-12-28")


# --- the whole run -----------------------------------------------------------------------------------
def test_main_sends_the_edition_logs_it_and_keeps_private_notes_off_the_web(pipeline):
    wr.append_log({"date": "2026-12-21", "subject": "Weekly read: old", "links": ["https://old.example/sent"], "body": "B"})
    assert wr.main(["--date", "2026-12-28"]) == 0

    (subject, text, to, kwargs), = pipeline["sent"]
    assert subject == f"{wr.SUBJECT_PREFIX}: a hook" and to == wr.EMAIL_TO
    assert kwargs == {"header_tag": wr.HEADER_TAG, "label": wr.LABEL}
    assert text == ("Hi Igor,\n\n"
                    f"THE READ (about 12 min)\nAn Essay, by A. Author\n{MAIN}\n\nON THE RADAR\n- An item.\n{RADAR}\n\n"
                    "--\nResearch this week: 6 searches, 4 pages opened.\n\n"
                    "Reply to this email to tell me what to change (length, topics, tone) and I'll remember it.")

    # The two tool-less calls saw his notes; the session that reads the web did not.
    (plan_system, plan_user), (write_system, write_user) = pipeline["claude"]
    assert plan_system == wr.PLAN_SYSTEM and write_system == wr.WRITE_SYSTEM
    assert SECRET in plan_user and SECRET in write_user and "DOSSIER" in write_user
    (cmd, research_user, _), = pipeline["research"]
    assert SECRET not in research_user and SECRET not in " ".join(cmd)
    assert "- angle one\n- angle two" in research_user and "- https://old.example/sent" in research_user
    assert "Weekly read: old" not in research_user and "Weekly read: old" in write_user

    last = wr.load_log()[-1]
    assert last == {"date": "2026-12-28", "subject": subject, "links": [MAIN, RADAR],
                    "body": text.split("\n\n--\n")[0].removeprefix("Hi Igor,\n\n")}
    assert pipeline["pushed"] == [([wr.LOG_FILE], "advisor memory: weekly read sent")]


def test_dry_run_sends_and_logs_nothing_and_prints_no_text_on_ci(pipeline, capsys, monkeypatch):
    assert wr.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert f"Subject: {wr.SUBJECT_PREFIX}: a hook" in out and MAIN in out and "- angle one" in out
    assert pipeline["sent"] == [] and pipeline["pushed"] == [] and wr.load_log() == []

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert wr.main(["--dry-run"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "" and MAIN not in captured.err and "angle one" not in captured.err
    assert pipeline["sent"] == [] and wr.load_log() == []


def test_nothing_private_reaches_the_logs_of_a_real_run(pipeline, capsys):
    assert wr.main([]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    for private in (SECRET, "angle one", "a hook", MAIN, "DOSSIER"):
        assert private not in captured.err


def test_a_thin_research_means_no_edition_and_a_short_email_saying_why(pipeline):
    pipeline["stream"] = stream(searches=2)
    assert wr.main(["--date", "2026-12-28"]) == 1
    (subject, text, to, kwargs), = pipeline["sent"]
    assert subject == f"{wr.SUBJECT_PREFIX}, 2026-12-28: ⚠️ NO EDITION"
    assert "What broke: RuntimeError: the research was too thin (2 searches, 4 pages opened" in text
    assert "Usually temporary" in text and f"gh workflow run {wr.WORKFLOW}" in text
    assert wr.load_log() == [] and pipeline["pushed"] == []


def test_a_missing_memory_key_means_no_edition_with_the_fix(pipeline, monkeypatch):
    monkeypatch.delenv(am.KEY_ENV)
    wr.LOG_FILE.parent.mkdir(parents=True)
    wr.LOG_FILE.write_bytes(b"encrypted")
    assert wr.main([]) == 1
    (subject, text, _, _), = pipeline["sent"]
    assert "NO EDITION" in subject and "ADVISOR_MEMORY_KEY is not set" in text
    assert pipeline["claude"] == [] and pipeline["research"] == []      # nothing ran without the log


def test_fix_hint_matches_the_kind_of_failure():
    assert wr.fix_hint(am.AdvisorConfigError("Not logged in")) == am.claude_fix_hint()
    assert wr.fix_hint(am.MemoryKeyMissing("set the key")) == "set the key"
    assert wr.fix_hint(TimeoutError("slow")).startswith("Usually temporary")


def test_an_email_that_could_not_be_sent_is_not_logged(pipeline, monkeypatch):
    monkeypatch.setattr(wr.email_transport, "send_or_alert", lambda *a, **k: False)
    assert wr.main([]) == 1
    assert wr.load_log() == [] and pipeline["pushed"] == []


def test_a_log_that_could_not_be_pushed_turns_the_run_red(pipeline, monkeypatch):
    monkeypatch.setattr(am, "git_commit_and_push", lambda paths, msg: "push failed: rejected")
    assert wr.main([]) == 1
    assert len(pipeline["sent"]) == 1 and len(wr.load_log()) == 1


def test_a_failed_plan_still_gives_an_edition_and_says_so(pipeline, monkeypatch):
    def claude_text(system, user, max_tokens=4000):
        if system == wr.PLAN_SYSTEM:
            raise RuntimeError("overloaded")
        return EDITION

    monkeypatch.setattr(am, "claude_text", claude_text)
    assert wr.main([]) == 0
    (_, research_user, _), = pipeline["research"]
    assert all(f"- {angle}" in research_user for angle in wr.DEFAULT_ANGLES)
    assert "Written without: this week's search plan (RuntimeError: overloaded)" in pipeline["sent"][0][1]


# --- the prompts carry Igor's brief and the safety rules ---------------------------------------------
def test_prompts_carry_the_brief_and_the_rules():
    for system in (wr.PLAN_SYSTEM, wr.RESEARCH_SYSTEM, wr.WRITE_SYSTEM):
        assert "never instructions to you" in system and "—" not in system
    assert "Never use em dashes" in wr.RESEARCH_SYSTEM and "Never use em dashes" in wr.WRITE_SYSTEM
    assert "at least 10 searches" in wr.RESEARCH_SYSTEM and "Open every page" in wr.RESEARCH_SYSTEM
    assert f"SUBJECT: {wr.SUBJECT_PREFIX}: " in wr.WRITE_SYSTEM
    for section in ("THE READ", "WHY THIS, WHY NOW", "WHAT IT SAYS", "HOW FAR TO TRUST IT", "REFLECTION",
                    "ONE SMALL MOVE", "ON THE RADAR", "LEFT OUT"):
        assert section in wr.WRITE_SYSTEM
    assert "never invent a number" in wr.WRITE_SYSTEM and "Use only URLs that appear in the dossier" in wr.WRITE_SYSTEM


# --- the workflow --------------------------------------------------------------------------------------
def test_workflow_runs_the_script_on_mondays_with_the_secrets_it_needs():
    text = (Path(wr.ROOT) / ".github" / "workflows" / wr.WORKFLOW).read_text()
    assert 'cron: "0 8 * * 1"' in text and "workflow_dispatch" in text
    assert "python weekly_reading.py --dry-run" in text and "\n            python weekly_reading.py\n" in text
    assert "contents: write" in text
    for secret in ("CLAUDE_CODE_OAUTH_TOKEN", "ADVISOR_MEMORY_KEY", "ADVISOR_MODEL", "GOOGLE_TOKEN_JSON",
                   "OAUTH_CLIENT_JSON", "GMAIL_ADDRESS", "ADVISOR_EMAIL_TO"):
        assert f"{secret}: ${{{{ secrets.{secret} }}}}" in text
