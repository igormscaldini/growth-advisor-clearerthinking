"""Daily backup of Igor's master Claude folder to his Google Drive. Runs on his Mac (launchd).

One run:
1. Packs the master folder (the one Igor starts Claude Code in) into one .tar.gz, leaving out only
   what a package manager or a build recreates (SKIP_DIRS, plus a Node project's dist). With
   --with-claude-home it adds Claude Code's own files that live outside the folder
   (CLAUDE_HOME_PARTS and this folder's memory notes).
2. With --encrypt the archive is encrypted (AES-256, the system's openssl) with a passphrase kept
   in the macOS Keychain. Igor chose a plain archive on 2026-12-21, knowing that the folder holds
   API keys and other people's data, so the installed job runs without it (and with
   --with-claude-home); the file in Drive is private to his account, shared with nobody.
3. Uploads it to the Drive folder DRIVE_FOLDER and compares size and MD5 with what Drive stored.
4. Moves old archives to Drive's trash by the retention rule (to_trash).

One backup a day: the job fires twice a day so that a Mac that was off at the first time still
gets its backup, and a run that finds today's archive in Drive does nothing.

A sleeping Mac: launchd starts a missed run at the next wake, and that includes the 45-second
background wakes of a Mac asleep on mains power. So the run holds the Mac awake until it ends
(main), waits for a network that is not up yet, and resumes an upload whose connection died
instead of failing (patiently). On 2026-12-26 both runs died that way, of a "Broken pipe".

Google login: the task bot's own Drive token (task_google.credentials, permission drive.file, so
it only reaches files made through this OAuth client). This module lists and trashes files, which
task_google must never offer the bot as a tool; here no model is involved, and both are limited to
this module's own folder and to names that match NAME_RE.

    .venv/bin/python folder_backup.py --dry-run        # what would go in and how big; writes and uploads nothing
    .venv/bin/python folder_backup.py --with-claude-home --force   # back up now, as the job does (no --force: only if today has none)
    .venv/bin/python folder_backup.py --status         # what is in Drive, is there a passphrase
    .venv/bin/python folder_backup.py --restore-help   # how to get the files back

Installed and scheduled by bots/install_folder_backup.sh; bots/README.md has the entry.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOME = Path.home()

DRIVE_FOLDER = "Claude folder backups"
NAME_RE = re.compile(r"^claude-folder-backup-(\d{4}-\d{2}-\d{2})_\d{4}\.tar\.gz(\.enc)?$")
RESTORE_NOTE = "HOW-TO-RESTORE.txt"

# Recreated by `npm install`, `python -m venv` + `pip install`, or the next build or test run.
SKIP_DIRS = frozenset({"node_modules", ".venv", "venv", "__pycache__", ".next", ".pytest_cache", ".turbo",
                       ".parcel-cache"})
SKIP_FILES = frozenset({".DS_Store"})
# Claude Code's own files under ~/.claude that are worth keeping (not session history, not caches).
CLAUDE_HOME_PARTS = ("CLAUDE.md", "settings.json", "keybindings.json", "skills", "scripts", "agents", "commands")

KEEP_DAYS = 30        # every backup of the last 30 days
KEEP_MONTHS = 12      # plus the first backup of each of the last 12 calendar months
MIN_FREE_BYTES = 3 * 1024 ** 3   # the archive is built in the temp folder first; refuse to fill the disk

KEYCHAIN_SERVICE = "claude-folder-backup"
SECURITY = "/usr/bin/security"
OPENSSL = "/usr/bin/openssl"
CIPHER = ("-aes-256-cbc", "-pbkdf2", "-iter", "600000", "-md", "sha256")   # also printed by restore_help
CAFFEINATE = "/usr/bin/caffeinate"
UPLOAD_CHUNK = 64 * 1024 * 1024
RETRY_TRIES = 10      # connection failures in a row, with nothing gained in between, before a step gives up
RETRY_MAX_WAIT = 60   # seconds; the waits are 2, 4, 8, 16, 32, then 60: about 5 minutes in all
MB = 1_000_000


def log(msg: str) -> None:
    print(f"[backup {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", file=sys.stderr)


# --- what goes in ------------------------------------------------------------------------------
def workspace() -> Path:
    """The master folder Igor starts Claude Code in (FOLDER_BACKUP_SOURCE overrides the lookup)."""
    if os.getenv("FOLDER_BACKUP_SOURCE"):
        return Path(os.environ["FOLDER_BACKUP_SOURCE"]).expanduser().resolve()
    import advisor_conversations

    return advisor_conversations.find_workspace(ROOT)


def sources(ws: Path, with_claude_home: bool) -> list[tuple[Path, str]]:
    """[(path on disk, its name inside the archive)]. The master folder keeps its own name, so
    unpacking recreates it; Claude Code's own files go under claude-home/."""
    out = [(ws, ws.name)]
    if with_claude_home:
        import advisor_conversations

        home = HOME / ".claude"
        parts = [home / p for p in CLAUDE_HOME_PARTS]
        parts.append(home / "projects" / advisor_conversations.project_dir_name(ws) / "memory")
        out += [(p, "claude-home/" + p.relative_to(home).as_posix()) for p in parts if p.exists()]
    return out


def skip_dir(path: Path) -> bool:
    """A folder that is left out: one of SKIP_DIRS anywhere, or a Node project's build output
    (a dist folder beside a package.json). Any other dist is kept."""
    return path.name in SKIP_DIRS or (path.name == "dist" and (path.parent / "package.json").is_file())


def entries(root: Path):
    """Every path under root that goes into the archive, parents before children. Symbolic links
    are yielded as themselves and never followed."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        keep = []
        for d in sorted(dirnames):
            p = here / d
            if p.is_symlink():
                yield p
            elif not skip_dir(p):
                keep.append(d)
                yield p
        dirnames[:] = keep
        for f in sorted(filenames):
            if f not in SKIP_FILES:
                yield here / f


class _Padded:
    """Reads exactly `size` bytes of a file for the tar stream. A file that shrank while it was
    being read is padded with zero bytes, because its header (already written) promised `size`:
    a short member would corrupt everything after it."""

    def __init__(self, fh, size: int):
        self.fh, self.left, self.short = fh, size, False

    def read(self, n: int = -1) -> bytes:
        n = self.left if n is None or n < 0 else min(n, self.left)
        data = self.fh.read(n)
        if len(data) < n:
            self.short = True
            data += b"\0" * (n - len(data))
        self.left -= n
        return data


def _add(tar: tarfile.TarFile, path: Path, arcname: str, stats: dict) -> None:
    try:
        info = tar.gettarinfo(str(path), arcname)
        if info is None:                      # a socket or another special file
            stats["skipped"].append(arcname)
        elif info.isreg():
            with open(path, "rb") as fh:      # opened before the header is written: unreadable = skipped cleanly
                reader = _Padded(fh, info.size)
                tar.addfile(info, reader)
            stats["files"] += 1
            stats["bytes"] += info.size
            if reader.short:
                stats["skipped"].append(arcname + " (changed while it was read)")
        else:                                 # a folder, a symbolic link, a hard link to an earlier member
            tar.addfile(info)
    except OSError:                           # vanished since the listing, or not readable
        stats["skipped"].append(arcname)


def write_archive(srcs: list[tuple[Path, str]], out: Path, passphrase: str | None = None) -> dict:
    """Write srcs as one .tar.gz at `out`, encrypted with openssl when a passphrase is given.
    Returns {"files", "bytes", "skipped"}; skipped lists members that vanished, could not be read
    or changed while being read."""
    stats = {"files": 0, "bytes": 0, "skipped": []}
    proc = None
    if passphrase is None:
        sink = open(out, "wb")
    else:
        r, w = os.pipe()                      # the passphrase travels on its own pipe, never on the command line
        os.write(w, passphrase.encode() + b"\n")
        os.close(w)
        proc = subprocess.Popen([OPENSSL, "enc", *CIPHER, "-salt", "-pass", f"fd:{r}", "-out", str(out)],
                                stdin=subprocess.PIPE, pass_fds=(r,))
        os.close(r)
        sink = proc.stdin
    try:
        with gzip.GzipFile(fileobj=sink, mode="wb", compresslevel=6, mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            for src, arc in srcs:
                _add(tar, src, arc, stats)
                if src.is_dir() and not src.is_symlink():
                    for p in entries(src):
                        _add(tar, p, arc + "/" + p.relative_to(src).as_posix(), stats)
    finally:
        try:
            sink.close()
        except OSError:                       # openssl already gone: its exit code below says so
            pass
        if proc is not None and proc.wait() != 0:
            raise RuntimeError("openssl could not encrypt the archive")
    return stats


# --- the passphrase (macOS Keychain) -----------------------------------------------------------
def passphrase_from_keychain() -> str | None:
    r = subprocess.run([SECURITY, "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
                       capture_output=True, text=True)
    value = r.stdout.strip()
    return value if r.returncode == 0 and value else None


def create_passphrase() -> bool:
    """Put a new random passphrase in the login Keychain unless one is there already. True when
    one was created. It is typed into `security -i` on stdin, so it never shows in a process list."""
    if passphrase_from_keychain():
        return False
    value = secrets.token_hex(32)             # 256 random bits as hex: nothing to quote, never starts with "-"
    account = os.getenv("USER") or "claude"
    command = (f'add-generic-password -a "{account}" -s {KEYCHAIN_SERVICE} '
               f'-l "Claude folder backup passphrase" -T {SECURITY} -w {value}\n')
    subprocess.run([SECURITY, "-i"], input=command, capture_output=True, text=True)
    if passphrase_from_keychain() != value:
        raise RuntimeError("could not store the passphrase in the Keychain")
    return True


# --- which backups stay ------------------------------------------------------------------------
def backup_day(name: str) -> date | None:
    """The day in a backup's file name, or None when the name is not one of this module's."""
    m = NAME_RE.match(name)
    return date.fromisoformat(m.group(1)) if m else None


def to_trash(names: list[str], today: date) -> list[str]:
    """The backups the retention rule lets go, oldest first. Kept: every backup of the last
    KEEP_DAYS days, the first backup of each of the last KEEP_MONTHS calendar months (this month
    included), and always the newest one. A name that is not a backup is never returned."""
    dated = sorted((backup_day(n), n) for n in names if backup_day(n))
    if not dated:
        return []
    keep = {dated[-1][1]}
    first_of_month: dict[tuple[int, int], str] = {}
    for day, name in dated:
        first_of_month.setdefault((day.year, day.month), name)
        if (today - day).days < KEEP_DAYS:
            keep.add(name)
    for (year, month), name in first_of_month.items():
        if (today.year - year) * 12 + (today.month - month) < KEEP_MONTHS:
            keep.add(name)
    return [name for _, name in dated if name not in keep]


# --- when the connection fails -----------------------------------------------------------------
def connection_trouble(e: BaseException) -> bool:
    """True when `e` is the connection failing, which waiting can cure: no network yet (a run can
    start seconds after the Mac wakes), a connection that died (the Mac slept in the middle of an
    upload), or Google answering "try again" (408, 429, 5xx). Anything else is a real error."""
    import http.client

    import httplib2
    from google.auth.exceptions import TransportError
    from googleapiclient.errors import HttpError

    if isinstance(e, HttpError):
        return e.resp.status in (408, 429) or e.resp.status >= 500
    # OSError is every socket failure: broken pipe, reset, timeout, unreachable network, DNS, TLS.
    return isinstance(e, (OSError, http.client.HTTPException, httplib2.ServerNotFoundError, TransportError))


def patiently(step, headway=lambda: 0, recover=lambda: None):
    """step()'s result, waiting out connection trouble: after each such failure it logs a line,
    calls recover(), waits (2, 4, 8 ... at most RETRY_MAX_WAIT seconds) and tries again. Any other
    error is raised at once, and the connection's own error after RETRY_TRIES failures in a row.
    headway() is a number that grows as work gets done (bytes uploaded): a failure that comes
    after new headway counts as the first one again, so a slow upload that keeps moving goes on."""
    failed, mark = 0, headway()
    while True:
        try:
            return step()
        except Exception as e:  # noqa: BLE001 - connection_trouble sorts them
            now = headway()
            failed, mark = (1, now) if now > mark else (failed + 1, mark)
            if failed >= RETRY_TRIES or not connection_trouble(e):
                raise
            wait = min(RETRY_MAX_WAIT, 2 ** failed)
            log(f"connection trouble ({type(e).__name__}), failure {failed} of {RETRY_TRIES} in a row: "
                f"trying again in {wait} s")
            recover()
            time.sleep(wait)


# --- Google Drive (thin) -----------------------------------------------------------------------
def drive_service():
    from googleapiclient.discovery import build

    import task_google

    return build("drive", "v3", credentials=task_google.credentials(), cache_discovery=False)


def backup_folder(drive) -> str:
    import task_google

    return task_google.folder_id(drive, DRIVE_FOLDER)


def list_files(drive, folder: str) -> list[dict]:
    out, token = [], None
    while True:
        page = drive.files().list(q=f"'{folder}' in parents and trashed = false", pageSize=200, pageToken=token,
                                  fields="nextPageToken, files(id, name, size, md5Checksum)").execute()
        out += page.get("files", [])
        token = page.get("nextPageToken")
        if not token:
            return out


def upload(drive, path: Path, folder: str, file_id: str | None = None) -> dict:
    """Upload `path` into the folder in resumable chunks (replacing file_id's content when given).
    Returns Drive's own record of what it stored. A connection that dies on the way (the Mac
    slept, the Wi-Fi dropped) does not end the upload: it goes on from the last byte Drive has."""
    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(str(path), mimetype="application/octet-stream", resumable=True, chunksize=UPLOAD_CHUNK)
    fields = "id, name, size, md5Checksum"
    if file_id:
        request = drive.files().update(fileId=file_id, media_body=media, fields=fields)
    else:
        request = drive.files().create(body={"name": path.name, "parents": [folder]}, media_body=media, fields=fields)
    done = None
    while done is None:
        # num_retries only covers Google's own "try again" answers: a dead connection raises out
        # of next_chunk. The request remembers that, and its next call first asks Drive how much
        # arrived, then sends the rest. httplib2 keeps the dead connection, hence the close.
        _, done = patiently(lambda: request.next_chunk(num_retries=5),
                            headway=lambda: request.resumable_progress, recover=request.http.close)
    return done


def trash(drive, file_id: str) -> None:
    drive.files().update(fileId=file_id, body={"trashed": True}).execute()


def md5_of(path: Path) -> str:
    digest = hashlib.md5()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def restore_help() -> str:
    """The restore steps, also kept as a text file beside the backups in Drive."""
    return f"""HOW TO RESTORE A BACKUP OF THE CLAUDE FOLDER

Each file here named claude-folder-backup-<date>_<time>.tar.gz.enc is one full copy of the folder
~/Documents/Claude as it was at that time (a name without .enc is not encrypted: skip step 2).
Kept: every backup of the last {KEEP_DAYS} days and the first one of each of the last {KEEP_MONTHS} months.

1. Download the backup you want from this Drive folder.

2. Decrypt it. In Terminal, in the folder holding the download:

   openssl enc -d {" ".join(CIPHER)} -in THE-FILE.tar.gz.enc -out backup.tar.gz

   It asks for the passphrase. On the Mac that made the backups it is in the Keychain:
   open "Keychain Access", search for "{KEYCHAIN_SERVICE}", or run
   security find-generic-password -s {KEYCHAIN_SERVICE} -w
   Without that Mac you need the copy of the passphrase you saved elsewhere. There is no other way in.

3. Unpack it:   tar -xzf backup.tar.gz
   This creates a folder "Claude" (the whole master folder) and, when the backup includes them,
   "claude-home" (Claude Code's own files: put its content back under ~/.claude, the memory notes
   under ~/.claude/projects/<the folder's key>/memory).

4. Not in the backup, because they are rebuilt: {", ".join(sorted(SKIP_DIRS))}, and the dist
   folder of Node projects. Run npm install, or python -m venv .venv and pip install, per project.
"""


def ensure_restore_note(drive, folder: str, existing: list[dict]) -> None:
    """Keep HOW-TO-RESTORE.txt beside the backups, rewritten when its text changes."""
    text = restore_help().encode()
    current = next((f for f in existing if f["name"] == RESTORE_NOTE), None)
    if current and current.get("md5Checksum") == hashlib.md5(text).hexdigest():
        return
    tmp = Path(tempfile.mkdtemp(prefix="claude-folder-backup-note-"))
    try:
        (tmp / RESTORE_NOTE).write_bytes(text)
        upload(drive, tmp / RESTORE_NOTE, folder, file_id=current["id"] if current else None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --- one run -----------------------------------------------------------------------------------
def run(encrypt: bool, with_claude_home: bool, force: bool = False, now: datetime | None = None) -> str:
    """One backup, start to finish. Returns the line for the log; raises on any failure."""
    ws = workspace()
    if not ws.is_dir() or not os.listdir(ws):
        raise RuntimeError(f"cannot read the folder to back up ({ws})")
    srcs = sources(ws, with_claude_home)
    passphrase = None
    if encrypt:
        passphrase = passphrase_from_keychain()
        if not passphrase:
            raise RuntimeError("the Keychain gave no passphrase, so nothing was uploaded "
                               f"(item \"{KEYCHAIN_SERVICE}\"; `folder_backup.py --create-passphrase` makes one)")
    drive = patiently(drive_service)
    folder = patiently(lambda: backup_folder(drive))
    existing = patiently(lambda: list_files(drive, folder))
    now = now or datetime.now()   # read after the wait for the network, which can outlast a night's sleep
    if not force and any(backup_day(f["name"]) == now.date() for f in existing):
        return "today's backup is already in Drive, nothing to do"

    tmp = Path(tempfile.mkdtemp(prefix="claude-folder-backup-"))
    try:
        if shutil.disk_usage(tmp).free < MIN_FREE_BYTES:
            raise RuntimeError(f"less than {MIN_FREE_BYTES // 1024 ** 3} GB free on this Mac's disk: free some space")
        out = tmp / (f"claude-folder-backup-{now.strftime('%Y-%m-%d_%H%M')}.tar.gz" + (".enc" if encrypt else ""))
        stats = write_archive(srcs, out, passphrase)
        size = out.stat().st_size
        stored = upload(drive, out, folder)
        if int(stored.get("size") or -1) != size or stored.get("md5Checksum") != md5_of(out):
            patiently(lambda: trash(drive, stored["id"]))   # or tomorrow's run would take it for today's backup
            raise RuntimeError("the copy Drive stored does not match the archive made here; it was moved to the trash")
        ensure_restore_note(drive, folder, existing)
        gone = set(to_trash([f["name"] for f in existing] + [out.name], now.date()))
        for f in existing:
            if f["name"] in gone:
                patiently(lambda: trash(drive, f["id"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for name in stats["skipped"][:10]:
        log(f"skipped: {name}")
    return (f"backed up {stats['files']:,} files ({stats['bytes'] / MB:,.0f} MB) as {out.name} "
            f"({size / MB:,.0f} MB{', encrypted' if encrypt else ''}); {len(gone)} old backup(s) moved to the trash; "
            f"{len(stats['skipped'])} file(s) skipped")


def dry_run(with_claude_home: bool) -> str:
    """What a backup would hold, by top-level area. Reads sizes only; writes and uploads nothing."""
    ws = workspace()
    sizes, files = Counter(), 0
    for src, arc in sources(ws, with_claude_home):
        paths = entries(src) if src.is_dir() else [src]
        for p in paths:
            if p.is_file() and not p.is_symlink():
                rel = (arc + "/" + p.relative_to(src).as_posix()) if src.is_dir() else arc
                sizes["/".join(rel.split("/")[:3])] += p.stat().st_size
                files += 1
    lines = [f"{files:,} files, {sum(sizes.values()) / MB:,.0f} MB before compression, from {ws}"]
    lines += [f"  {size / MB:8,.0f} MB  {area}" for area, size in sizes.most_common(15)]
    return "\n".join(lines)


def status() -> str:
    drive = drive_service()
    files = [f for f in list_files(drive, backup_folder(drive)) if backup_day(f["name"])]
    lines = [f"Keychain passphrase: {'present' if passphrase_from_keychain() else 'none'}"]
    if not files:
        return "\n".join(lines + [f"No backups in the Drive folder \"{DRIVE_FOLDER}\" yet."])
    files.sort(key=lambda f: f["name"])
    total = sum(int(f.get("size") or 0) for f in files)
    lines.append(f"{len(files)} backup(s) in the Drive folder \"{DRIVE_FOLDER}\", {total / MB:,.0f} MB in all")
    lines.append(f"oldest: {files[0]['name']}")
    lines.append(f"newest: {files[-1]['name']} ({int(files[-1].get('size') or 0) / MB:,.0f} MB)")
    return "\n".join(lines)


def notify_failure(error: str) -> None:
    """Tell Igor by email (filed in the inbox): a backup that stops silently is no backup."""
    body = (f"The daily backup of the Claude folder to Google Drive did not complete.\n\n"
            f"What went wrong: {error}\n\n"
            f"The log on the Mac: {ROOT / '.claude' / 'folder_backup.log'}\n"
            f"Run it by hand: cd \"{ROOT}\" && .venv/bin/python folder_backup.py --status\n"
            f"The job tries again at its next scheduled time; you get this email each time it fails.\n")
    try:
        import email_transport

        email_transport.send_email("Claude folder backup FAILED", body, email_transport.EMAIL_FROM,
                                   from_label="Claude folder backup", header_tag="folder-backup", to_inbox=True)
    except Exception as e:  # noqa: BLE001 - offline, most likely: the log line is all that is left
        log(f"could not send the failure email ({type(e).__name__})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Back up the master Claude folder to Google Drive.")
    ap.add_argument("--encrypt", action="store_true", help="encrypt the archive with the Keychain passphrase")
    ap.add_argument("--with-claude-home", action="store_true",
                    help="also pack Claude Code's own files under ~/.claude (memory notes, instructions, skills)")
    ap.add_argument("--force", action="store_true", help="back up even when today's backup is already in Drive")
    ap.add_argument("--dry-run", action="store_true", help="show what would be packed; write and upload nothing")
    ap.add_argument("--status", action="store_true", help="show what is in Drive")
    ap.add_argument("--restore-help", action="store_true", help="print how to restore a backup")
    ap.add_argument("--create-passphrase", action="store_true", help="store a new passphrase in the Keychain if none is there")
    args = ap.parse_args(argv)

    if args.restore_help:
        print(restore_help())
        return 0
    if args.create_passphrase:
        print("created a passphrase in the Keychain" if create_passphrase() else "the Keychain already has a passphrase")
        return 0
    if args.dry_run:
        print(dry_run(args.with_claude_home))
        return 0

    import local_ipv4

    local_ipv4.force_ipv4()
    socket.setdefaulttimeout(600)
    if args.status:
        print(status())
        return 0
    if os.path.exists(CAFFEINATE):
        # Keep the Mac awake until this run ends. -i stops an awake Mac from idle sleep, but "has no
        # effect if the system is in Dark Wake" (Apple's IOPMLib.h): a run that launchd started in a
        # sleeping Mac's background wake was frozen 45 seconds later. -s holds that wake too; it
        # only counts on mains power, which is also the only place those wakes happen every 15 minutes.
        subprocess.Popen([CAFFEINATE, "-i", "-s", "-w", str(os.getpid())])
    try:
        log(run(args.encrypt, args.with_claude_home, args.force))
        return 0
    except Exception as e:  # noqa: BLE001 - whatever it was, Igor has to hear about it
        error = f"{type(e).__name__}: {e}"
        log(f"FAILED: {error}")
        notify_failure(error)
        return 1


if __name__ == "__main__":
    # Each line on stderr lands in the job's log: keep the libraries' import-time chatter out of it.
    import logging
    import warnings

    warnings.simplefilter("ignore")
    logging.getLogger("dotenv.main").setLevel(logging.ERROR)
    sys.exit(main())
