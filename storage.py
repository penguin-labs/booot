"""SQLite store: server-scoped opt-in advertising without message surveillance."""
import sqlite3
import time
from pathlib import Path

class Store:
    def __init__(self, path=":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=5, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS orbit_ads(
          gid INTEGER PRIMARY KEY, name TEXT NOT NULL, summary TEXT NOT NULL,
          category TEXT NOT NULL, tags TEXT NOT NULL, invite TEXT NOT NULL,
          theme TEXT NOT NULL, live INTEGER NOT NULL DEFAULT 1,
          created INTEGER NOT NULL, boosted INTEGER NOT NULL DEFAULT 0,
          shown INTEGER NOT NULL DEFAULT 0, opened INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS orbit_feeds(
          gid INTEGER PRIMARY KEY, channel INTEGER NOT NULL, category TEXT NOT NULL,
          interval_h INTEGER NOT NULL, last_sent INTEGER NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS orbit_partners(
          src INTEGER NOT NULL, dst INTEGER NOT NULL,
          status TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL,
          last_shared INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(src,dst)
        );
        CREATE TABLE IF NOT EXISTS orbit_blocks(
          owner INTEGER NOT NULL, target INTEGER NOT NULL, PRIMARY KEY(owner,target)
        );
        CREATE TABLE IF NOT EXISTS orbit_reports(
          id INTEGER PRIMARY KEY AUTOINCREMENT, source INTEGER NOT NULL,
          target INTEGER NOT NULL, actor INTEGER NOT NULL, reason TEXT NOT NULL,
          created INTEGER NOT NULL, UNIQUE(source,target,actor)
        );
        CREATE INDEX IF NOT EXISTS orbit_active ON orbit_ads(live,category,shown);
        CREATE INDEX IF NOT EXISTS orbit_partner_inbox ON orbit_partners(dst,status);
        """)
    def execute(self, query, *args):
        return self.db.execute(query, args)
    def one(self, query, *args):
        row = self.execute(query, *args).fetchone()
        return dict(row) if row else None
    def rows(self, query, *args):
        return [dict(r) for r in self.execute(query, *args).fetchall()]
    def get(self, gid):
        return self.one("SELECT * FROM orbit_ads WHERE gid=?", gid)
    def upsert(self, gid, name, summary, category, tags, invite, theme):
        now = int(time.time())
        self.execute("""INSERT INTO orbit_ads(
            gid,name,summary,category,tags,invite,theme,live,created)
            VALUES(?,?,?,?,?,?,?,1,?)
            ON CONFLICT(gid) DO UPDATE SET
              name=excluded.name,summary=excluded.summary,category=excluded.category,
              tags=excluded.tags,invite=excluded.invite,theme=excluded.theme,
              live=1""",
            gid,name,summary,category,tags,invite,theme,now)
    def update(self, gid, fields):
        allowed = {"name","summary","category","tags","invite","theme","live"}
        if not fields or set(fields)-allowed:
            raise ValueError("Invalid campaign edit")
        columns = ", ".join(f"{k}=?" for k in fields)
        return self.execute(
            f"UPDATE orbit_ads SET {columns} WHERE gid=?",
            *fields.values(), gid
        ).rowcount
    def boost(self, gid, now=None):
        now = int(time.time()) if now is None else now
        row = self.get(gid)
        if not row or not row["live"]:
            return None
        if now-row["boosted"]<6*3600:
            return row["boosted"]+6*3600
        self.execute("UPDATE orbit_ads SET boosted=? WHERE gid=?", now,gid)
        return 0
    def block(self, owner, target, yes=True):
        if yes:
            self.execute("INSERT OR IGNORE INTO orbit_blocks VALUES(?,?)",owner,target)
        else:
            self.execute("DELETE FROM orbit_blocks WHERE owner=? AND target=?",owner,target)
    def select(self, requester, category=None, tag=None, limit=12):
        query = """SELECT * FROM orbit_ads a WHERE a.live=1 AND a.gid != ?
          AND NOT EXISTS(SELECT 1 FROM orbit_blocks b
             WHERE (b.owner=? AND b.target=a.gid) OR
                   (b.owner=a.gid AND b.target=?))"""
        args = [requester,requester,requester]
        if category and category!="all":
            query += " AND a.category=?"
            args.append(category)
        if tag:
            query += " AND (','||a.tags||',') LIKE ?"
            args.append("%,"+tag.lower()+",%")
        # Exposures first, boosted recency only as a tie breaker. Bumps never spam.
        query += " ORDER BY a.shown ASC, a.boosted DESC, a.gid ASC LIMIT ?"
        args.append(min(max(limit,1),50))
        return self.rows(query,*args)
    def mark_shown(self, gid):
        self.execute("UPDATE orbit_ads SET shown=shown+1 WHERE gid=?",gid)
    def mark_opened(self, gid):
        self.execute("UPDATE orbit_ads SET opened=opened+1 WHERE gid=?",gid)
    def feed_set(self,gid,channel,category,interval_h,now=None):
        now=int(time.time()) if now is None else now
        self.execute("""INSERT INTO orbit_feeds VALUES(?,?,?,?,?,1)
            ON CONFLICT(gid) DO UPDATE SET
             channel=excluded.channel,category=excluded.category,
             interval_h=excluded.interval_h,last_sent=excluded.last_sent,enabled=1""",
            gid,channel,category,interval_h,now)
    def feed(self,gid):
        return self.one("SELECT * FROM orbit_feeds WHERE gid=? AND enabled=1",gid)
    def due(self, now=None):
        now=int(time.time()) if now is None else now
        return self.rows("""SELECT * FROM orbit_feeds WHERE enabled=1
            AND last_sent+interval_h*3600<=? ORDER BY last_sent LIMIT 15""",now)
    def claim(self,gid,now=None):
        now=int(time.time()) if now is None else now
        return self.execute("""UPDATE orbit_feeds SET last_sent=? WHERE gid=?
          AND enabled=1 AND last_sent+interval_h*3600<=?""",
          now,gid,now).rowcount==1
    def propose(self,src,dst,now=None):
        now=int(time.time()) if now is None else now
        prior=self.one("SELECT * FROM orbit_partners WHERE src=? AND dst=?",src,dst)
        if prior and (prior["status"] in ("pending","accepted") or now-prior["updated"]<7*86400):
            return False
        self.execute("""INSERT INTO orbit_partners(src,dst,status,created,updated)
          VALUES(?,?,'pending',?,?)
          ON CONFLICT(src,dst) DO UPDATE SET status='pending',updated=excluded.updated""",
          src,dst,now,now)
        return True
    def respond(self,src,dst,accept):
        return self.execute("""UPDATE orbit_partners SET status=?,updated=?
            WHERE src=? AND dst=? AND status='pending'""",
            "accepted" if accept else "declined",int(time.time()),src,dst).rowcount==1
    def partner(self,src,dst):
        return self.one("SELECT * FROM orbit_partners WHERE src=? AND dst=?",src,dst)
    def share(self,src,dst,now=None):
        now=int(time.time()) if now is None else now
        return self.execute("""UPDATE orbit_partners SET last_shared=?
          WHERE src=? AND dst=? AND status='accepted'
            AND last_shared+86400<=?""",now,src,dst,now).rowcount==1
    def report(self,source,target,actor,reason):
        return self.execute("""INSERT OR IGNORE INTO orbit_reports
             (source,target,actor,reason,created) VALUES(?,?,?,?,?)""",
             source,target,actor,reason,int(time.time())).rowcount>0
    def counts(self):
        r=self.one("SELECT COUNT(*) AS listed,COALESCE(SUM(shown),0) AS shown,COALESCE(SUM(opened),0) AS opened FROM orbit_ads WHERE live=1")
        return r
    def close(self):
        self.db.close()
