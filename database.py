"""SQLite storage (single file, created automatically). Queries are tiny, so calls are synchronous."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from typing import Any

from config import CAPTCHA_TYPES, DB_PATH

log = logging.getLogger("verify.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS guild_config (
    guild_id INTEGER PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    verified_role INTEGER, unverified_role INTEGER, fallback_channel INTEGER, log_channel INTEGER,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    timeout INTEGER NOT NULL DEFAULT 300,
    difficulty TEXT NOT NULL DEFAULT 'medium',
    theme TEXT NOT NULL DEFAULT 'minimalist',
    flow_mode TEXT NOT NULL DEFAULT 'rotate',
    stages INTEGER NOT NULL DEFAULT 2,
    enabled_types TEXT, flow TEXT,
    fail_action TEXT NOT NULL DEFAULT 'kick',
    timeout_action TEXT NOT NULL DEFAULT 'retry',
    cooldown INTEGER NOT NULL DEFAULT 600
);
CREATE TABLE IF NOT EXISTS profiles (
    guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    verifications INTEGER NOT NULL DEFAULT 0,
    failed_verifications INTEGER NOT NULL DEFAULT 0,
    total_time REAL NOT NULL DEFAULT 0,
    round_fails INTEGER NOT NULL DEFAULT 0,
    verified INTEGER NOT NULL DEFAULT 0,
    review_pending INTEGER NOT NULL DEFAULT 0,
    cooldown_until REAL NOT NULL DEFAULT 0,
    types_done TEXT NOT NULL DEFAULT '{}',
    recent_types TEXT NOT NULL DEFAULT '[]',
    updated REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL, ts REAL NOT NULL,
    event TEXT NOT NULL, captcha_type TEXT, difficulty INTEGER, duration REAL, detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_history_guild ON history (guild_id, event);
CREATE INDEX IF NOT EXISTS idx_history_user ON history (guild_id, user_id, ts);
"""

CONFIG_DEFAULTS: dict[str, Any] = {
    "enabled": 1, "verified_role": None, "unverified_role": None, "fallback_channel": None,
    "log_channel": None, "max_attempts": 3, "timeout": 300, "difficulty": "medium",
    "theme": "minimalist", "flow_mode": "rotate", "stages": 2,
    "enabled_types": list(CAPTCHA_TYPES), "flow": [],
    "fail_action": "kick", "timeout_action": "retry", "cooldown": 600,
}
JSON_COLS = {"enabled_types", "flow"}
PROFILE_DEFAULTS = {
    "attempts": 0, "failures": 0, "verifications": 0, "failed_verifications": 0, "total_time": 0.0,
    "round_fails": 0, "verified": 0, "review_pending": 0, "cooldown_until": 0.0,
    "types_done": {}, "recent_types": [],
}


class Database:
    def __init__(self, path: str = DB_PATH) -> None:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            open(path, "a").close()
        except OSError as exc:
            log.warning("Cannot use %s (%s); falling back to ./verification.db", path, exc)
            path = "verification.db"
        if os.path.abspath(path).startswith("/data/") and not os.path.ismount("/data"):
            log.warning("/data is not a mounted volume - the database will NOT survive redeploys. "
                        "Attach a Railway volume at /data.")
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
        log.info("SQLite database ready at %s", path)

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def _q(self, sql: str, args: tuple = (), one: bool = False):
        with self.lock:
            cur = self.conn.execute(sql, args)
            return cur.fetchone() if one else cur.fetchall()

    # ---------------------------------------------------------------- config
    def get_config(self, gid: int) -> dict[str, Any]:
        cfg = dict(CONFIG_DEFAULTS)
        cfg["enabled_types"], cfg["flow"] = list(CONFIG_DEFAULTS["enabled_types"]), []
        row = self._q("SELECT * FROM guild_config WHERE guild_id=?", (gid,), one=True)
        if row:
            for key in row.keys():
                if key != "guild_id" and row[key] is not None:
                    cfg[key] = json.loads(row[key]) if key in JSON_COLS else row[key]
        cfg["guild_id"] = gid
        return cfg

    def set_config(self, gid: int, **values: Any) -> None:
        unknown = set(values) - set(CONFIG_DEFAULTS)
        if unknown:
            raise KeyError(f"Unknown config keys: {unknown}")
        with self.lock:
            self.conn.execute("INSERT OR IGNORE INTO guild_config (guild_id) VALUES (?)", (gid,))
            cols = ", ".join(f"{k}=?" for k in values)
            args = [json.dumps(v) if k in JSON_COLS else v for k, v in values.items()]
            self.conn.execute(f"UPDATE guild_config SET {cols} WHERE guild_id=?", (*args, gid))

    # -------------------------------------------------------------- profiles
    def profile(self, gid: int, uid: int) -> dict[str, Any]:
        row = self._q("SELECT * FROM profiles WHERE guild_id=? AND user_id=?", (gid, uid), one=True)
        p = dict(PROFILE_DEFAULTS)
        p["types_done"], p["recent_types"] = {}, []
        if row:
            p.update(dict(row))
            p["types_done"] = json.loads(p["types_done"] or "{}")
            p["recent_types"] = json.loads(p["recent_types"] or "[]")
        return p

    def _upd(self, gid: int, uid: int, assignments: str, args: tuple = ()) -> None:
        with self.lock:
            self.conn.execute("INSERT OR IGNORE INTO profiles (guild_id, user_id) VALUES (?, ?)", (gid, uid))
            self.conn.execute(f"UPDATE profiles SET {assignments}, updated=? WHERE guild_id=? AND user_id=?",
                              (*args, time.time(), gid, uid))

    def bump_pass(self, gid: int, uid: int) -> None:
        self._upd(gid, uid, "attempts=attempts+1")

    def bump_fail(self, gid: int, uid: int) -> None:
        self._upd(gid, uid, "attempts=attempts+1, failures=failures+1, round_fails=round_fails+1")

    def push_recent(self, gid: int, uid: int, types: list[str]) -> None:
        recent = [t for t in self.profile(gid, uid)["recent_types"] if t not in types] + types
        self._upd(gid, uid, "recent_types=?", (json.dumps(recent[-12:]),))

    def record_success(self, gid: int, uid: int, duration: float, types: list[str]) -> None:
        done = self.profile(gid, uid)["types_done"]
        for t in types:
            done[t] = done.get(t, 0) + 1
        self._upd(gid, uid, "verified=1, verifications=verifications+1, total_time=total_time+?, round_fails=0, "
                            "review_pending=0, cooldown_until=0, types_done=?", (duration, json.dumps(done)))

    def record_failed_verification(self, gid: int, uid: int) -> None:
        self._upd(gid, uid, "failed_verifications=failed_verifications+1, round_fails=0")

    def set_verified(self, gid: int, uid: int, flag: bool) -> None:
        extra = ", review_pending=0, cooldown_until=0, round_fails=0" if flag else ""
        self._upd(gid, uid, "verified=?" + extra, (int(flag),))

    def set_cooldown(self, gid: int, uid: int, until: float) -> None:
        self._upd(gid, uid, "cooldown_until=?", (until,))

    def set_review(self, gid: int, uid: int, flag: bool) -> None:
        self._upd(gid, uid, "review_pending=?", (int(flag),))

    def clear_blocks(self, gid: int, uid: int) -> None:
        self._upd(gid, uid, "cooldown_until=0, review_pending=0, round_fails=0")

    def reset_user(self, gid: int, uid: int) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM profiles WHERE guild_id=? AND user_id=?", (gid, uid))
            self.conn.execute("DELETE FROM history WHERE guild_id=? AND user_id=?", (gid, uid))

    def reset_guild(self, gid: int) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM profiles WHERE guild_id=?", (gid,))
            self.conn.execute("DELETE FROM history WHERE guild_id=?", (gid,))

    # --------------------------------------------------------------- history
    def add_history(self, gid: int, uid: int, event: str, ctype: str | None = None, level: int | None = None,
                    duration: float | None = None, detail: str | None = None) -> None:
        self._q("INSERT INTO history (guild_id, user_id, ts, event, captcha_type, difficulty, duration, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (gid, uid, time.time(), event, ctype, level, duration, detail))

    def recent_history(self, gid: int, uid: int, limit: int = 6):
        return self._q("SELECT * FROM history WHERE guild_id=? AND user_id=? ORDER BY id DESC LIMIT ?",
                       (gid, uid, limit))

    def stats(self, gid: int) -> dict[str, Any]:
        def count(where: str) -> int:
            return self._q(f"SELECT COUNT(*) c FROM history WHERE guild_id=? AND {where}", (gid,), one=True)["c"]

        avg = self._q("SELECT AVG(duration) a FROM history WHERE guild_id=? AND event='completed'",
                      (gid,), one=True)["a"]
        types = self._q("SELECT captcha_type t, COUNT(*) c FROM history WHERE guild_id=? AND captcha_type IS NOT NULL "
                        "AND event IN ('stage_ok','stage_fail','timeout') GROUP BY t ORDER BY c DESC LIMIT 5", (gid,))
        return {
            "verified": self._q("SELECT COUNT(*) c FROM profiles WHERE guild_id=? AND verified=1",
                                (gid,), one=True)["c"],
            "completed": count("event='completed'"),
            "failed_verifications": count("event IN ('kicked','cooldown','review','failed')"),
            "stage_ok": count("event='stage_ok'"),
            "failed_attempts": count("event IN ('stage_fail','timeout')"),
            "avg_time": avg,
            "top_types": [(r["t"], r["c"]) for r in types],
        }
