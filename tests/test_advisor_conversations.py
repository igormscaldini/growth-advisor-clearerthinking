import json
from datetime import datetime, timedelta, timezone

import advisor_conversations as ac


def _rec(rtype, content, ts="2026-08-26T12:00:00.000Z", **extra):
    d = {"type": rtype, "timestamp": ts, "message": {"role": rtype, "content": content}}
    d.update(extra)
    return d


def _write(tmp_path, records):
    p = tmp_path / "58351d99-670f-4e0b-92a0-c80e1a81eb0d.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in records) + "\nnot json\n")
    return p


def test_extract_turns_keeps_only_what_matters(tmp_path):
    p = _write(tmp_path, [
        {"type": "ai-title", "aiTitle": "Export workshop data", "sessionId": "x"},
        _rec("user", [{"type": "text", "text": "Export the workshop signups"}]),
        _rec("assistant", [
            {"type": "thinking", "thinking": "private reasoning"},
            {"type": "text", "text": "Sure, pulling it now."},
            {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "curl export"}},
        ], ts="2026-08-26T12:01:00.000Z"),
        _rec("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "x" * 1000}]),
        _rec("user", "<task-notification>done</task-notification>"),
        _rec("user", [{"type": "text", "text": "ignored meta"}], isMeta=True),
        _rec("assistant", [{"type": "text", "text": "subagent chatter"}], isSidechain=True),
        _rec("user", [{"type": "text", "text": "<system-reminder>hidden</system-reminder>"},
                      {"type": "text", "text": "Thanks, list them."}], ts="2026-08-27T09:00:00.000Z"),
        _rec("assistant", [{"type": "text", "text": "518 emails."}], ts="2026-08-27T09:00:05.000Z"),
    ])
    turns = ac.extract_turns(p)
    assert [t["role"] for t in turns] == ["user", "assistant", "user", "user", "assistant"]
    assert turns[0] == {"role": "user", "ts": "2026-08-26T12:00:00.000Z", "text": "Export the workshop signups", "prompt": True}
    assert "private reasoning" not in turns[1]["text"]
    assert "Sure, pulling it now." in turns[1]["text"] and "[tool Bash: " in turns[1]["text"]
    assert turns[2]["text"].startswith("[tool result: xxx") and len(turns[2]["text"]) <= ac.TOOL_RESULT_CHARS + 20
    assert turns[2]["prompt"] is False
    assert turns[3]["text"] == "Thanks, list them." and turns[3]["prompt"] is True
    assert ac.count_prompts(turns) == 2
    assert ac.session_title(p) == "Export workshop data"
    rendered = ac.render_turns(turns)
    assert rendered[0].startswith("### IGOR 2026-08-26 12:00\n")
    assert rendered[2].startswith("### TOOL OUTPUT")
    assert rendered[1].startswith("### ASSISTANT")


def test_chunk_strings():
    assert ac.chunk_strings(["a" * 100] * 5, 250) == ["a" * 100 + "\n\n" + "a" * 100] * 2 + ["a" * 100]
    assert ac.chunk_strings(["b" * 500], 100) == ["b" * 500]  # oversized item stays whole
    assert ac.chunk_strings([], 100) == []


def test_should_digest_rules():
    now = datetime(2026, 8, 30, 12, 0, tzinfo=timezone.utc)
    recent = {"prompts": 3, "digested_at": (now - timedelta(minutes=10)).isoformat()}
    stale = {"prompts": 3, "digested_at": (now - timedelta(minutes=31)).isoformat()}
    assert ac.should_digest(None, 3, "stop", now) is True          # never digested
    assert ac.should_digest(None, 0, "stop", now) is False         # nothing typed
    assert ac.should_digest(recent, 3, "session_end", now) is False  # nothing new
    assert ac.should_digest(recent, 4, "stop", now) is False       # within debounce
    assert ac.should_digest(recent, 4, "session_end", now) is True  # session ended
    assert ac.should_digest(recent, 8, "stop", now) is True        # 5 new prompts
    assert ac.should_digest(stale, 4, "stop", now) is True         # debounce elapsed
    assert ac.should_digest(recent, 3, "force", now) is True       # force ignores state
    assert ac.should_digest(None, 0, "force", now) is False


def test_project_dir_name_matches_claude_code_convention():
    from pathlib import Path
    root = Path("/Users/igorscaldini/Documents/Claude/Growth Advisor - Clearer Thinking")  # a path with spaces
    assert ac.project_dir_name(root) == "-Users-igorscaldini-Documents-Claude-Growth-Advisor---Clearer-Thinking"
    assert ac.TRANSCRIPT_DIRS == (ac.REPO_TRANSCRIPTS, ac.WORKSPACE_TRANSCRIPTS)
    assert all(d.parent.name == "projects" for d in ac.TRANSCRIPT_DIRS)


def _master(folder, hook="x/.claude/on-stop.sh"):
    """Give `folder` a .claude/settings.json whose Stop hook runs `hook`."""
    (folder / ".claude").mkdir(parents=True)
    (folder / ".claude" / "settings.json").write_text(json.dumps(
        {"hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": hook}]}]}}))


def test_find_workspace_is_the_folder_that_registers_the_hook_at_any_depth(tmp_path):
    # The layout of 2026-12-14 (two levels up) and of 2026-12-16 (three levels up).
    for master, repo in (("m2", "m2/clearer-thinking/growth-advisor"),
                         ("m3", "m3/work/clearer-thinking/growth-advisor")):
        (tmp_path / repo).mkdir(parents=True)
        _master(tmp_path / master)
        assert ac.find_workspace(tmp_path / repo) == tmp_path / master


def test_find_workspace_skips_settings_without_the_hook_and_falls_back(tmp_path):
    repo = tmp_path / "master" / "work" / "clearer-thinking" / "growth-advisor"
    repo.mkdir(parents=True)
    _master(tmp_path / "master" / "work", hook="echo unrelated")   # a settings file that is not ours
    assert ac.find_workspace(repo) == repo.parent                   # nothing registers the hook: no master folder
    _master(tmp_path / "master")
    assert ac.find_workspace(repo) == tmp_path / "master"           # found above the unrelated one
    _master(repo)                                                   # the repo's own settings never count
    assert ac.find_workspace(repo) == tmp_path / "master"


def test_workspace_is_the_folder_whose_settings_run_this_repos_hook():
    # The real layout: a wrong master folder is silent (its sessions are skipped), so check it here.
    settings = ac.WORKSPACE / ".claude" / "settings.json"
    if not settings.is_file():   # CI checkout: the repo is alone, there is no master folder
        assert ac.WORKSPACE == ac.ROOT.parent
        return
    hook = f"{ac.ROOT.relative_to(ac.WORKSPACE)}/.claude/on-stop.sh"
    assert hook in settings.read_text(encoding="utf-8")


# --- sweep lock and dry run ------------------------------------------------------------
def test_sweep_lock_is_exclusive_and_recovers_from_dead_owner(monkeypatch, tmp_path):
    lock = tmp_path / "digest.lock"
    monkeypatch.setattr(ac, "LOCK_FILE", lock)
    assert ac.acquire_sweep_lock() is True
    assert lock.read_text() == str(ac.os.getpid())
    assert ac.acquire_sweep_lock() is False          # held by a live process (us)
    ac.release_sweep_lock()
    assert not lock.exists()

    lock.write_text("999999999")                     # a dead owner: taken over
    monkeypatch.setattr(ac, "_pid_alive", lambda pid: False)
    assert ac.acquire_sweep_lock() is True
    ac.release_sweep_lock()

    lock.write_text("garbage")                       # unreadable owner: taken over
    assert ac.acquire_sweep_lock() is True
    ac.release_sweep_lock()

    lock.write_text(str(ac.os.getpid()))             # someone else's lock is never released by us
    monkeypatch.setattr(ac, "_pid_alive", lambda pid: True)
    lock.write_text("4242")
    ac.release_sweep_lock()
    assert lock.exists()


def test_sweep_skips_when_another_sweep_holds_the_lock(monkeypatch, tmp_path):
    lock = tmp_path / "digest.lock"
    lock.write_text("4242")
    monkeypatch.setattr(ac, "LOCK_FILE", lock)
    monkeypatch.setattr(ac, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(ac, "TRANSCRIPT_DIRS", (tmp_path,))
    _write(tmp_path, [_rec("user", [{"type": "text", "text": "hello " * 100}])])
    calls = []
    monkeypatch.setattr(ac, "process_session", lambda *a, **k: calls.append(a))
    ac.sweep("sweep", dry_run=True, push=False, only_idle=False)
    assert calls == []
    lock.unlink()
    ac.sweep("sweep", dry_run=True, push=False, only_idle=False)
    assert len(calls) == 1
    assert not lock.exists()                          # released afterwards


def test_dry_run_lists_without_calling_claude(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(ac, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(ac, "_claude", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Claude was called")))
    path = _write(tmp_path, [
        {"type": "ai-title", "aiTitle": "Big session", "sessionId": "x"},
        _rec("user", [{"type": "text", "text": "Please export the workshop signups " * 20}]),
        _rec("assistant", [{"type": "text", "text": "Done, here is the export. " * 20}], ts="2026-08-26T12:01:00.000Z"),
    ])
    assert ac.process_session(path, "sweep", dry_run=True, push=False) is None
    assert "would digest 58351d99" in capsys.readouterr().err
    assert not (tmp_path / "state.json").exists()


# --- sessions started in the master folder: only Clearer Thinking work is digested ------
def _tool(name, **inp):
    return _rec("assistant", [{"type": "tool_use", "id": "t1", "name": name, "input": inp}])


def test_touches_clearer_thinking_reads_tool_inputs_only(monkeypatch, tmp_path):
    monkeypatch.setattr(ac, "CT_MARKER", "clearer-thinking/")
    monkeypatch.setattr(ac, "ct_skill_names", lambda: {"ct-writer"})

    def touched(*records):
        return ac.touches_clearer_thinking(_write(tmp_path, list(records)))

    ask = _rec("user", [{"type": "text", "text": "what is in clearer-thinking/growth-advisor/GOALS.md?"}])
    listing = _rec("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "clearer-thinking/\npositly/"}])
    assert touched(ask) is False                                  # Igor naming the folder is not work on it
    assert touched(ask, _tool("Read", file_path="/w/Claude/clearer-thinking/growth-advisor/GOALS.md")) is True
    assert touched(_tool("Bash", command="ls clearer-thinking/coach")) is True          # relative path
    assert touched(_tool("Read", file_path="/w/Claude/positly/outbound/PROJECT.md")) is False
    assert touched(_tool("Bash", command="ls"), listing) is False  # a tool PRINTING the folder name
    assert touched(_tool("Bash", command="gh repo view willfind/clearer-thinking-programs-static")) is False
    assert touched(_tool("Skill", skill="ct-writer")) is True
    assert touched(_tool("Skill", skill="growth-advisor:ct-writer")) is True            # directory-scoped name
    assert touched(_tool("Skill", skill="invoice-generator")) is False
    assert touched() is False                                     # no records at all


def test_master_folder_sessions_are_digested_only_for_clearer_thinking(monkeypatch, tmp_path, capsys):
    master, repo = tmp_path / "master", tmp_path / "repo"
    master.mkdir()
    repo.mkdir()
    monkeypatch.setattr(ac, "WORKSPACE_TRANSCRIPTS", master)
    monkeypatch.setattr(ac, "TRANSCRIPT_DIRS", (repo, master))
    monkeypatch.setattr(ac, "CT_MARKER", "clearer-thinking/")
    monkeypatch.setattr(ac, "ct_skill_names", lambda: set())
    monkeypatch.setattr(ac, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(ac, "LOCK_FILE", tmp_path / "digest.lock")
    monkeypatch.setattr(ac, "_claude", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Claude was called")))
    talk = [_rec("user", [{"type": "text", "text": "Please look into this for me " * 20}]),
            _rec("assistant", [{"type": "text", "text": "Here is what I found. " * 20}])]

    def session(folder, sid, *extra):
        (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(r) for r in [*talk, *extra]) + "\n")

    session(master, "aaaaaaaa-positly", _tool("Read", file_path="/w/Claude/positly/outbound/PROJECT.md"))
    session(master, "bbbbbbbb-ct", _tool("Read", file_path="/w/Claude/clearer-thinking/growth-advisor/GOALS.md"))
    session(repo, "cccccccc-repo", _tool("Read", file_path="GOALS.md"))   # started in the repo: always digested

    ac.sweep("sweep", dry_run=True, push=False, only_idle=False)
    err = capsys.readouterr().err
    assert "would digest bbbbbbbb" in err and "would digest cccccccc" in err
    assert "would digest aaaaaaaa" not in err
    assert "skip aaaaaaaa: started in the master folder" in err
    assert not (tmp_path / "state.json").exists()                 # a dry run records nothing

    assert ac.transcript_for("bbbbbbbb-ct") == master / "bbbbbbbb-ct.jsonl"   # found in whichever folder has it
    assert ac.transcript_for("cccccccc-repo") == repo / "cccccccc-repo.jsonl"
    assert ac.transcript_for("unknown") == repo / "unknown.jsonl"


def test_a_skipped_master_session_is_not_read_again_until_it_grows(monkeypatch, tmp_path, capsys):
    master = tmp_path / "master"
    master.mkdir()
    monkeypatch.setattr(ac, "WORKSPACE_TRANSCRIPTS", master)
    monkeypatch.setattr(ac, "TRANSCRIPT_DIRS", (tmp_path / "repo", master))
    monkeypatch.setattr(ac, "CT_MARKER", "clearer-thinking/")
    monkeypatch.setattr(ac, "ct_skill_names", lambda: set())
    monkeypatch.setattr(ac, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(ac, "_claude", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Claude was called")))
    ask = _rec("user", [{"type": "text", "text": "Please look into this for me " * 20}])
    answer = _rec("assistant", [{"type": "text", "text": "Here is what I found. " * 20}])
    path = master / "aaaaaaaa-positly.jsonl"
    records = [ask, answer, _tool("Read", file_path="/w/Claude/positly/outbound/PROJECT.md")]
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")

    assert ac.process_session(path, "sweep", push=False) is None
    assert "no Clearer Thinking work" in capsys.readouterr().err
    assert json.loads((tmp_path / "state.json").read_text())["aaaaaaaa-positly"]["prompts"] == 1

    scans = []
    real = ac.touches_clearer_thinking
    monkeypatch.setattr(ac, "touches_clearer_thinking", lambda p: scans.append(p) or real(p))
    assert ac.process_session(path, "sweep", push=False) is None      # nothing new: passed over unread
    assert scans == [] and "prompts=1 done=1" in capsys.readouterr().err

    # Igor comes back to that session and now works on Clearer Thinking: it is looked at again.
    records += [ask, answer, _tool("Read", file_path="/w/Claude/clearer-thinking/growth-advisor/GOALS.md")]
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    ac.process_session(path, "sweep", dry_run=True, push=False)
    assert scans == [path] and "would digest aaaaaaaa" in capsys.readouterr().err
