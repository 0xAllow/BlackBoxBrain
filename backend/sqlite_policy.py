"""Pick a durable SQLite journal mode without relying on affected WAL builds."""

import sqlite3


def preferred_journal(version=None):
    """Use WAL only on releases containing SQLite's WAL-reset fix."""
    if version is None:
        version = sqlite3.sqlite_version_info
    # https://sqlite.org/wal.html#the_wal_reset_bug documents the main fix
    # and two maintenance-branch backports. An older or unknown build uses
    # a disk-based rollback journal, never MEMORY or OFF.
    if (
        isinstance(version, tuple)
        and len(version) == 3
        and all(type(part) is int and part >= 0 for part in version)
        and (
            version >= (3, 51, 3)
            or (version[:2] == (3, 50) and version[2] >= 7)
            or (version[:2] == (3, 44) and version[2] >= 6)
        )
    ):
        return "wal"
    return "delete"


def configure_journal(connection, version=None):
    """Ask SQLite to switch modes atomically; refuse an unverified result."""
    wanted = preferred_journal(version)
    # A previous installation may already use WAL. SQLite owns conversion
    # and recovery of pending committed pages; never remove a WAL by hand.
    row = connection.execute(f"PRAGMA main.journal_mode={wanted.upper()}").fetchone()
    if not row or not isinstance(row[0], str) or row[0].lower() != wanted:
        raise RuntimeError(f"Could not enable the safe SQLite journal mode ({wanted}).")
    return wanted
