"""Server-scoped state. Tables are separate from the former verification schema."""

import sqlite3
import time
from pathlib import Path


class Store:
    def __init__(self, path):
        if path != ":memory:":
            Path(path).parent.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=2)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS hub_config(g INTEGER,k TEXT,v INTEGER,PRIMARY KEY(g,k));
        CREATE TABLE IF NOT EXISTS hub_cmd(g INTEGER,name TEXT,body TEXT,PRIMARY KEY(g,name));
        CREATE TABLE IF NOT EXISTS hub_cases(id INTEGER PRIMARY KEY AUTOINCREMENT,g INTEGER,target INTEGER,actor INTEGER,action TEXT,reason TEXT,stamp INTEGER);
        CREATE INDEX IF NOT EXISTS case_target ON hub_cases(g,target,id);
        CREATE TABLE IF NOT EXISTS hub_xp(g INTEGER,u INTEGER,xp INTEGER,stamp INTEGER,PRIMARY KEY(g,u));
        CREATE TABLE IF NOT EXISTS hub_roles(g INTEGER,r INTEGER,PRIMARY KEY(g,r));
        CREATE TABLE IF NOT EXISTS hub_tickets(g INTEGER,u INTEGER,thread INTEGER UNIQUE,PRIMARY KEY(g,u));
        CREATE TABLE IF NOT EXISTS hub_reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,u INTEGER,due INTEGER,body TEXT);
        CREATE INDEX IF NOT EXISTS next_reminder ON hub_reminders(due);
        """)

    def sql(self, q, *args):
        return self.db.execute(q, args)

    def one(self, q, *args):
        row = self.sql(q, *args).fetchone()
        return row[0] if row else None

    def set(self, g, key, value):
        self.sql("INSERT OR REPLACE INTO hub_config VALUES(?,?,?)", g, key, value)

    def get(self, g, key):
        return self.one("SELECT v FROM hub_config WHERE g=? AND k=?", g, key)

    def case(self, g, target, actor, action, reason):
        return self.sql(
            "INSERT INTO hub_cases VALUES(NULL,?,?,?,?,?,?)",
            g,
            target,
            actor,
            action,
            reason,
            int(time.time()),
        ).lastrowid

    def commands(self, g, query="", offset=0):
        return [
            r[0]
            for r in self.sql(
                "SELECT name FROM hub_cmd WHERE g=? AND instr(name,?)>0 ORDER BY name LIMIT 25 OFFSET ?",
                g,
                query.lower(),
                offset,
            )
        ]

    def earn(self, g, u, now):
        self.sql(
            """INSERT INTO hub_xp VALUES(?,?,10,?) ON CONFLICT(g,u) DO UPDATE SET xp=xp+10,stamp=excluded.stamp WHERE excluded.stamp-hub_xp.stamp>=60""",
            g,
            u,
            now,
        )

    def close(self):
        self.db.close()
