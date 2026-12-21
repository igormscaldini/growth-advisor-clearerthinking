"""IPv4-only name lookups, for the scripts that run on Igor's Mac.

Python's calls to Google hang on this Mac's broken IPv6 route (curl is fine; CLAUDE.md, the
inbox_drafter entry). A job that runs unattended cannot afford that, so it limits name lookups to
IPv4 for its own process. Shared by task_mac.py and folder_backup.py.
"""
from __future__ import annotations

import socket


def force_ipv4() -> None:
    """Make every later name lookup in this process IPv4-only. Calling it twice is harmless."""
    if getattr(socket.getaddrinfo, "_ipv4_only", False):
        return
    original = socket.getaddrinfo

    def ipv4_only(host, port, family=0, *args, **kwargs):
        return original(host, port, socket.AF_INET, *args, **kwargs)

    ipv4_only._ipv4_only = True
    socket.getaddrinfo = ipv4_only
