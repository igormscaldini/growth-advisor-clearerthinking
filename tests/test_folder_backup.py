"""Folder backup (folder_backup.py): what is packed and what is left out, the archive round trip
(plain and encrypted, checked with openssl itself), the retention rule worked out by hand, and
the run's safety checks against a fake Drive."""
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import folder_backup as fb

needs_openssl = pytest.mark.skipif(not os.path.exists(fb.OPENSSL), reason="no system openssl here")


@pytest.fixture
def tree(tmp_path):
    """A small master folder: 7 regular files (33 bytes) to keep, 5 things to leave out."""
    root = tmp_path / "Claude"
    files = {
        "CLAUDE.md": "master\n",                         # 7 bytes
        ".env": "KEY=1\n",                               # 6
        "work/app/package.json": "{}",                   # 2
        "work/app/src/index.js": "x",                    # 1
        "work/data/dist/keep.csv": "a,b\n",              # 4: a dist with no package.json beside it stays
        "work/py/main.py": "print(1)\n",                 # 9
        "repo/.git/HEAD": "ref\n",                       # 4: git history stays
        # left out:
        "work/app/node_modules/dep/index.js": "dep",
        "work/app/dist/bundle.js": "built",              # a Node project's build output
        "work/py/.venv/lib/x.py": "venv",
        "work/py/__pycache__/x.pyc": "cache",
        "work/.DS_Store": "finder",
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (root / "empty").mkdir()
    (root / "link.md").symlink_to("CLAUDE.md")
    (root / "linkdir").symlink_to("work")
    return root


EXPECTED_MEMBERS = {
    "Claude", "Claude/.env", "Claude/CLAUDE.md", "Claude/empty", "Claude/link.md", "Claude/linkdir",
    "Claude/repo", "Claude/repo/.git", "Claude/repo/.git/HEAD",
    "Claude/work", "Claude/work/app", "Claude/work/app/package.json", "Claude/work/app/src",
    "Claude/work/app/src/index.js", "Claude/work/data", "Claude/work/data/dist", "Claude/work/data/dist/keep.csv",
    "Claude/work/py", "Claude/work/py/main.py",
}


def members(archive_bytes: bytes) -> dict:
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tar:
        return {m.name: (m, tar.extractfile(m).read() if m.isreg() else None) for m in tar.getmembers()}


def decrypt(path: Path, passphrase: str, openssl: str = fb.OPENSSL) -> subprocess.CompletedProcess:
    return subprocess.run([openssl, "enc", "-d", *fb.CIPHER, "-pass", f"pass:{passphrase}", "-in", str(path)],
                          capture_output=True)


# --- what goes in ------------------------------------------------------------------------------
def test_skip_dir_rules(tree):
    assert fb.skip_dir(tree / "work/app/node_modules")
    assert fb.skip_dir(tree / "work/py/.venv")
    assert fb.skip_dir(tree / "work/py/__pycache__")
    assert fb.skip_dir(tree / "work/app/dist")            # beside a package.json
    assert not fb.skip_dir(tree / "work/data/dist")       # no package.json beside it
    assert not fb.skip_dir(tree / "repo/.git")
    assert not fb.skip_dir(tree / "work/app/src")


def test_plain_archive_holds_exactly_the_expected_members(tree, tmp_path):
    out = tmp_path / "b.tar.gz"
    stats = fb.write_archive([(tree, "Claude")], out)
    got = members(out.read_bytes())
    assert set(got) == EXPECTED_MEMBERS
    assert stats == {"files": 7, "bytes": 33, "skipped": []}
    assert got["Claude/CLAUDE.md"][1] == b"master\n"
    assert got["Claude/.env"][1] == b"KEY=1\n"
    assert got["Claude/work/data/dist/keep.csv"][1] == b"a,b\n"
    assert got["Claude/empty"][0].isdir()
    link, linkdir = got["Claude/link.md"][0], got["Claude/linkdir"][0]
    assert link.issym() and link.linkname == "CLAUDE.md"
    assert linkdir.issym() and linkdir.linkname == "work"   # stored as a link, its content not repeated


def test_unpacked_archive_equals_the_source_byte_for_byte(tmp_path):
    """Second data set: binary content larger than one read block, a name with spaces and accents."""
    root = tmp_path / "src"
    (root / "pasta com espaço").mkdir(parents=True)
    blob = os.urandom(3 * 1024 * 1024 + 17)
    (root / "pasta com espaço" / "relatório final.bin").write_bytes(blob)
    (root / "zero.txt").write_bytes(b"")
    out = tmp_path / "b.tar.gz"
    stats = fb.write_archive([(root, "src")], out)
    assert stats["files"] == 2 and stats["bytes"] == len(blob)
    dest = tmp_path / "dest"
    with tarfile.open(out, "r:gz") as tar:
        tar.extractall(dest)
    assert (dest / "src" / "pasta com espaço" / "relatório final.bin").read_bytes() == blob
    assert (dest / "src" / "zero.txt").read_bytes() == b""


def test_a_single_file_source_is_packed_under_its_archive_name(tree, tmp_path):
    out = tmp_path / "b.tar.gz"
    fb.write_archive([(tree / "CLAUDE.md", "claude-home/CLAUDE.md")], out)
    got = members(out.read_bytes())
    assert set(got) == {"claude-home/CLAUDE.md"} and got["claude-home/CLAUDE.md"][1] == b"master\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_unreadable_file_is_skipped_and_the_rest_survives(tree, tmp_path):
    locked = tree / "work/py/main.py"
    locked.chmod(0)
    try:
        out = tmp_path / "b.tar.gz"
        stats = fb.write_archive([(tree, "Claude")], out)
    finally:
        locked.chmod(0o644)
    assert stats["skipped"] == ["Claude/work/py/main.py"]
    assert stats["files"] == 6 and stats["bytes"] == 24
    assert set(members(out.read_bytes())) == EXPECTED_MEMBERS - {"Claude/work/py/main.py"}


def test_padded_reader_fills_a_file_that_shrank():
    reader = fb._Padded(io.BytesIO(b"abc"), 5)       # the header promised 5 bytes, the file now has 3
    assert reader.read(4) == b"abc\0" and reader.read(4) == b"\0" and reader.read(4) == b""
    assert reader.short
    whole = fb._Padded(io.BytesIO(b"abcdefgh"), 5)   # a file that grew is cut at the promised size
    assert whole.read(100) == b"abcde" and not whole.short


def test_sources_with_claude_home_takes_memory_and_instructions_only(tree, tmp_path, monkeypatch):
    import advisor_conversations

    home = tmp_path / "home"
    key = advisor_conversations.project_dir_name(tree)
    for rel in ("CLAUDE.md", "skills/demo/SKILL.md", f"projects/{key}/memory/note.md",
                f"projects/{key}/session.jsonl", "projects/other-project/memory/x.md", "statsig/cache.json"):
        path = home / ".claude" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
    monkeypatch.setattr(fb, "HOME", home)
    assert fb.sources(tree, with_claude_home=False) == [(tree, "Claude")]
    got = fb.sources(tree, with_claude_home=True)
    assert got[0] == (tree, "Claude")
    assert sorted(arc for _, arc in got[1:]) == ["claude-home/CLAUDE.md", f"claude-home/projects/{key}/memory",
                                                 "claude-home/skills"]
    out = tmp_path / "b.tar.gz"
    fb.write_archive(got, out)
    names = set(members(out.read_bytes()))
    assert f"claude-home/projects/{key}/memory/note.md" in names and "claude-home/skills/demo/SKILL.md" in names
    assert not any("session.jsonl" in n or "other-project" in n or "statsig" in n for n in names)


def test_dry_run_counts_the_same_files(tree, monkeypatch):
    monkeypatch.setenv("FOLDER_BACKUP_SOURCE", str(tree))
    first = fb.dry_run(with_claude_home=False).splitlines()[0]
    assert first.startswith("7 files, 0 MB before compression")


# --- encryption --------------------------------------------------------------------------------
@needs_openssl
def test_encrypted_archive_round_trip(tree, tmp_path):
    out = tmp_path / "b.tar.gz.enc"
    stats = fb.write_archive([(tree, "Claude")], out, passphrase="correct horse battery")
    raw = out.read_bytes()
    assert raw[:8] == b"Salted__" and b"master" not in raw and b"KEY=1" not in raw
    plain = decrypt(out, "correct horse battery")
    assert plain.returncode == 0
    got = members(plain.stdout)
    assert set(got) == EXPECTED_MEMBERS and got["Claude/.env"][1] == b"KEY=1\n"
    assert stats == {"files": 7, "bytes": 33, "skipped": []}


@needs_openssl
def test_wrong_passphrase_gives_nothing_usable(tree, tmp_path):
    out = tmp_path / "b.tar.gz.enc"
    fb.write_archive([(tree, "Claude")], out, passphrase="right one")
    wrong = decrypt(out, "wrong one")
    assert wrong.returncode != 0 or wrong.stdout[:2] != b"\x1f\x8b"     # an error, or bytes that are no gzip


@needs_openssl
def test_the_restore_instructions_really_restore(tree, tmp_path):
    """Run the decrypt and unpack commands exactly as HOW-TO-RESTORE prints them, in an empty folder."""
    work = tmp_path / "restore"
    work.mkdir()
    fb.write_archive([(tree, "Claude")], work / "THE-FILE.tar.gz.enc", passphrase="p4ss")
    text = fb.restore_help()
    command = next(line.strip() for line in text.splitlines() if line.strip().startswith("openssl enc -d"))
    assert command.endswith("-in THE-FILE.tar.gz.enc -out backup.tar.gz")
    argv = [fb.OPENSSL] + command.split()[1:] + ["-pass", "pass:p4ss"]
    assert subprocess.run(argv, cwd=work, capture_output=True).returncode == 0
    assert "tar -xzf backup.tar.gz" in text
    assert subprocess.run(["tar", "-xzf", "backup.tar.gz"], cwd=work).returncode == 0
    assert (work / "Claude" / "CLAUDE.md").read_text() == "master\n"
    assert (work / "Claude" / "work" / "py" / "main.py").read_text() == "print(1)\n"
    assert (work / "Claude" / "link.md").is_symlink()
    assert not (work / "Claude" / "work" / "app" / "node_modules").exists()
    assert not (work / "Claude" / "work" / "py" / ".venv").exists()


@needs_openssl
def test_another_openssl_build_can_decrypt_it(tree, tmp_path):
    """Independent check: the file must open with a different openssl than the one that wrote it."""
    others = [p for p in ("/opt/local/bin/openssl", "/opt/homebrew/bin/openssl", "/usr/local/bin/openssl",
                          shutil.which("openssl") or "")
              if p and os.path.exists(p) and os.path.realpath(p) != os.path.realpath(fb.OPENSSL)]
    if not others:
        pytest.skip("only one openssl on this machine")
    out = tmp_path / "b.tar.gz.enc"
    fb.write_archive([(tree, "Claude")], out, passphrase="two tools")
    plain = decrypt(out, "two tools", openssl=others[0])
    assert plain.returncode == 0 and set(members(plain.stdout)) == EXPECTED_MEMBERS


# --- which backups stay ------------------------------------------------------------------------
def name(day: str, hhmm: str = "1000", enc: bool = True) -> str:
    return f"claude-folder-backup-{day}_{hhmm}.tar.gz" + (".enc" if enc else "")


def test_backup_day_reads_only_this_modules_names():
    assert fb.backup_day(name("2026-12-21")) == date(2026, 12, 21)
    assert fb.backup_day(name("2026-12-21", enc=False)) == date(2026, 12, 21)
    assert fb.backup_day("HOW-TO-RESTORE.txt") is None
    assert fb.backup_day("claude-folder-backup-2026-12-21.tar.gz") is None
    assert fb.backup_day("my-claude-folder-backup-2026-12-21_1000.tar.gz") is None


def test_retention_one_backup_a_day_for_82_days():
    """Oct 1 to Dec 21, 2026 (31 + 30 + 21 = 82 backups), today Dec 21. Kept: the last 30 days
    (Nov 22 to Dec 21) plus the first of October and of November (Dec 1 is inside the 30 days):
    32 kept, 50 let go."""
    start, today = date(2026, 10, 1), date(2026, 12, 21)
    names = [name((start + timedelta(days=i)).isoformat()) for i in range(82)]
    gone = fb.to_trash(names, today)
    assert len(names) == 82 and len(gone) == 50
    kept = set(names) - set(gone)
    assert name("2026-10-01") in kept and name("2026-11-01") in kept and name("2026-12-01") in kept
    assert name("2026-11-22") in kept and name("2026-11-21") in gone and name("2026-10-02") in gone
    assert gone == sorted(gone)                                     # oldest first


def test_retention_months_window_and_same_day_backups():
    """Today Dec 21, 2026. Nov 2025 is 13 months back and Dec 2025 is 12: both outside the 12
    months. Jan 2026 is 11 back: its first backup stays, its second goes. Both of today's stay."""
    names = [name("2025-11-05"), name("2025-12-03"), name("2026-01-10"), name("2026-01-20"),
             name("2026-12-21", "0900"), name("2026-12-21", "1500"), "HOW-TO-RESTORE.txt", "notes.txt"]
    assert fb.to_trash(names, date(2026, 12, 21)) == [name("2025-11-05"), name("2025-12-03"), name("2026-01-20")]


def test_retention_always_keeps_the_newest_and_never_names_other_files():
    assert fb.to_trash([name("2025-01-01"), name("2025-02-01")], date(2026, 12, 21)) == [name("2025-01-01")]
    assert fb.to_trash([name("2025-01-01")], date(2026, 12, 21)) == []
    assert fb.to_trash(["HOW-TO-RESTORE.txt", "holiday.jpg"], date(2026, 12, 21)) == []
    assert fb.to_trash([], date(2026, 12, 21)) == []


# --- one run against a fake Drive --------------------------------------------------------------
class FakeDrive:
    """Stands in for the thin Drive functions: remembers uploads and what went to the trash."""

    def __init__(self, existing=(), corrupt=False):
        self.existing = [dict(f) for f in existing]
        self.corrupt, self.uploaded, self.trashed, self.notes = corrupt, [], [], 0

    def install(self, monkeypatch):
        monkeypatch.setattr(fb, "drive_service", lambda: self)
        monkeypatch.setattr(fb, "backup_folder", lambda drive: "FOLDER")
        monkeypatch.setattr(fb, "list_files", lambda drive, folder: list(self.existing))
        monkeypatch.setattr(fb, "upload", self.upload)
        monkeypatch.setattr(fb, "trash", lambda drive, file_id: self.trashed.append(file_id))
        monkeypatch.setattr(fb, "ensure_restore_note", lambda drive, folder, existing: setattr(self, "notes", self.notes + 1))
        return self

    def upload(self, drive, path, folder, file_id=None):
        data = Path(path).read_bytes()
        self.uploaded.append((Path(path).name, data))
        md5 = "0" * 32 if self.corrupt else hashlib.md5(data).hexdigest()
        return {"id": "new-id", "name": Path(path).name, "size": str(len(data)), "md5Checksum": md5}


NOW = datetime(2026, 12, 21, 10, 0)


@pytest.fixture
def source(tree, monkeypatch):
    monkeypatch.setenv("FOLDER_BACKUP_SOURCE", str(tree))
    return tree


def test_run_uploads_verifies_and_prunes(source, monkeypatch):
    old = [{"id": "a", "name": name("2026-10-01")}, {"id": "b", "name": name("2026-10-02")},
           {"id": "c", "name": name("2026-12-20")}, {"id": "n", "name": "HOW-TO-RESTORE.txt"}]
    drive = FakeDrive(old).install(monkeypatch)
    line = fb.run(encrypt=False, with_claude_home=False, now=NOW)
    assert [n for n, _ in drive.uploaded] == ["claude-folder-backup-2026-12-21_1000.tar.gz"]
    assert set(members(drive.uploaded[0][1])) == EXPECTED_MEMBERS
    assert drive.trashed == ["b"]              # Oct 2 goes; Oct 1 is October's first, Dec 20 is recent
    assert drive.notes == 1
    assert line.startswith("backed up 7 files (0 MB) as claude-folder-backup-2026-12-21_1000.tar.gz")
    assert "1 old backup(s) moved to the trash" in line and "0 file(s) skipped" in line


def test_run_does_nothing_when_todays_backup_exists_unless_forced(source, monkeypatch):
    drive = FakeDrive([{"id": "t", "name": name("2026-12-21", "0700")}]).install(monkeypatch)
    assert "already in Drive" in fb.run(encrypt=False, with_claude_home=False, now=NOW)
    assert drive.uploaded == [] and drive.trashed == []
    fb.run(encrypt=False, with_claude_home=False, force=True, now=NOW)
    assert len(drive.uploaded) == 1 and drive.trashed == []


def test_run_trashes_a_bad_upload_and_prunes_nothing(source, monkeypatch):
    drive = FakeDrive([{"id": "b", "name": name("2026-10-02")}], corrupt=True).install(monkeypatch)
    with pytest.raises(RuntimeError, match="does not match"):
        fb.run(encrypt=False, with_claude_home=False, now=NOW)
    assert drive.trashed == ["new-id"] and drive.notes == 0     # only the bad copy; old backups untouched


def test_run_with_encrypt_and_no_passphrase_uploads_nothing(source, monkeypatch):
    drive = FakeDrive().install(monkeypatch)
    monkeypatch.setattr(fb, "drive_service", lambda: pytest.fail("Drive must not be reached"))
    monkeypatch.setattr(fb, "passphrase_from_keychain", lambda: None)
    with pytest.raises(RuntimeError, match="no passphrase"):
        fb.run(encrypt=True, with_claude_home=False, now=NOW)
    assert drive.uploaded == []


@needs_openssl
def test_run_with_encrypt_uploads_only_ciphertext(source, monkeypatch):
    drive = FakeDrive().install(monkeypatch)
    monkeypatch.setattr(fb, "passphrase_from_keychain", lambda: "from the keychain")
    line = fb.run(encrypt=True, with_claude_home=False, now=NOW)
    uploaded_name, data = drive.uploaded[0]
    assert uploaded_name == "claude-folder-backup-2026-12-21_1000.tar.gz.enc" and ", encrypted)" in line
    assert data[:8] == b"Salted__" and b"KEY=1" not in data


def test_run_refuses_an_unreadable_or_empty_source(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLDER_BACKUP_SOURCE", str(tmp_path / "missing"))
    FakeDrive().install(monkeypatch)
    with pytest.raises(RuntimeError, match="cannot read the folder"):
        fb.run(encrypt=False, with_claude_home=False, now=NOW)


def test_run_refuses_a_nearly_full_disk(source, monkeypatch):
    drive = FakeDrive().install(monkeypatch)
    monkeypatch.setattr(fb, "MIN_FREE_BYTES", 10 ** 18)
    with pytest.raises(RuntimeError, match="free"):
        fb.run(encrypt=False, with_claude_home=False, now=NOW)
    assert drive.uploaded == []


def test_ensure_restore_note_uploads_only_when_missing_or_changed(monkeypatch):
    calls = []
    monkeypatch.setattr(fb, "upload", lambda drive, path, folder, file_id=None: calls.append((Path(path).read_text(), file_id)))
    text_md5 = hashlib.md5(fb.restore_help().encode()).hexdigest()
    fb.ensure_restore_note(None, "F", [])
    fb.ensure_restore_note(None, "F", [{"id": "n", "name": fb.RESTORE_NOTE, "md5Checksum": text_md5}])
    fb.ensure_restore_note(None, "F", [{"id": "n", "name": fb.RESTORE_NOTE, "md5Checksum": "stale"}])
    assert calls == [(fb.restore_help(), None), (fb.restore_help(), "n")]


def test_main_reports_failure_by_email_and_exit_code(monkeypatch):
    import local_ipv4

    sent = []
    monkeypatch.setattr(local_ipv4, "force_ipv4", lambda: None)
    monkeypatch.setattr(fb.socket, "setdefaulttimeout", lambda seconds: None)
    monkeypatch.setattr(fb, "CAFFEINATE", "/nonexistent/caffeinate")
    monkeypatch.setattr(fb, "notify_failure", sent.append)
    monkeypatch.setattr(fb, "run", lambda encrypt, with_claude_home, force: (_ for _ in ()).throw(OSError("offline")))
    assert fb.main(["--encrypt"]) == 1 and sent == ["OSError: offline"]
    monkeypatch.setattr(fb, "run", lambda encrypt, with_claude_home, force: "backed up")
    assert fb.main(["--encrypt"]) == 0 and len(sent) == 1


def test_failure_email_goes_to_igors_inbox(monkeypatch):
    """The alert uses the real send_email signature (bind fails on a wrong argument name)."""
    import inspect

    import email_transport

    real = inspect.signature(email_transport.send_email)
    sent = []
    monkeypatch.setattr(email_transport, "send_email", lambda *a, **k: sent.append(real.bind(*a, **k).arguments))
    fb.notify_failure("OSError: offline")
    assert len(sent) == 1
    call = sent[0]
    assert call["subject"] == "Claude folder backup FAILED" and call["to_addr"] == email_transport.EMAIL_FROM
    assert call["to_inbox"] is True and "OSError: offline" in call["body"] and "folder_backup.log" in call["body"]


def test_failure_email_that_cannot_be_sent_does_not_raise(monkeypatch):
    import email_transport

    monkeypatch.setattr(email_transport, "send_email", lambda *a, **k: (_ for _ in ()).throw(OSError("no network")))
    fb.notify_failure("anything")       # logs one line and returns
