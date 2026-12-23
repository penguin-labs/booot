"""Guild-aware social feed and image media, persisted in one SQLite database."""
import os
import sqlite3
import time
from pathlib import Path

VALID_MODES = ("for_you", "trending", "explore", "home", "following", "saved", "mine")
MAX_IMAGE_BYTES = 2_000_000

def db_path():
    value = os.getenv("DB_PATH")
    if value:
        return value
    return "/data/verification.db" if Path("/data").is_dir() else "./social.sqlite3"

class Store:
    def __init__(self, path):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA busy_timeout=10000")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS s_settings(
            guild INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1,
            public INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS s_posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild INTEGER NOT NULL, author INTEGER NOT NULL,
            author_name TEXT NOT NULL, caption TEXT NOT NULL,
            tag TEXT NOT NULL, photo BLOB, 
            public INTEGER NOT NULL DEFAULT 1, hidden INTEGER NOT NULL DEFAULT 0,
            created INTEGER NOT NULL,
            FOREIGN KEY(guild) REFERENCES s_settings(guild) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS s_post_chronology ON s_posts(guild, hidden, id DESC);
        CREATE INDEX IF NOT EXISTS s_post_author ON s_posts(author, id DESC);
        CREATE INDEX IF NOT EXISTS s_post_visibility ON s_posts(public, hidden, id DESC);
        CREATE TABLE IF NOT EXISTS s_likes(
            post INTEGER NOT NULL REFERENCES s_posts(id) ON DELETE CASCADE,
            user INTEGER NOT NULL, stamp INTEGER NOT NULL,
            PRIMARY KEY(post,user)
        );
        CREATE TABLE IF NOT EXISTS s_bookmarks(
            post INTEGER NOT NULL REFERENCES s_posts(id) ON DELETE CASCADE,
            user INTEGER NOT NULL, stamp INTEGER NOT NULL,
            PRIMARY KEY(post,user)
        );
        CREATE TABLE IF NOT EXISTS s_follows(
            follower INTEGER NOT NULL, followee INTEGER NOT NULL, stamp INTEGER NOT NULL,
            PRIMARY KEY(follower,followee), CHECK(follower!=followee)
        );
        CREATE TABLE IF NOT EXISTS s_comments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post INTEGER NOT NULL REFERENCES s_posts(id) ON DELETE CASCADE,
            user INTEGER NOT NULL, username TEXT NOT NULL,
            body TEXT NOT NULL, stamp INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS s_comment_post ON s_comments(post,id);
        CREATE TABLE IF NOT EXISTS s_skips(
            viewer INTEGER NOT NULL, post INTEGER NOT NULL REFERENCES s_posts(id) ON DELETE CASCADE,
            created INTEGER NOT NULL, PRIMARY KEY(viewer,post)
        );
        CREATE TABLE IF NOT EXISTS s_mutes(
            viewer INTEGER NOT NULL, author INTEGER NOT NULL,
            created INTEGER NOT NULL, PRIMARY KEY(viewer,author)
        );
        CREATE TABLE IF NOT EXISTS s_reports(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post INTEGER NOT NULL REFERENCES s_posts(id) ON DELETE CASCADE,
            reporter INTEGER NOT NULL, reason TEXT NOT NULL, created INTEGER NOT NULL,
            UNIQUE(post,reporter)
        );
        """)

    def sql(self, query, *args):
        return self.db.execute(query, args)

    def one(self, query, *args):
        row = self.sql(query, *args).fetchone()
        return dict(row) if row else None

    def rows(self, query, *args):
        return [dict(r) for r in self.sql(query, *args).fetchall()]

    def ensure_guild(self, guild):
        # Supply explicit visibility to migrate an older table whose DEFAULT was 0.
        # Existing guild rows are untouched, preserving each admin's prior decision.
        self.sql("INSERT OR IGNORE INTO s_settings(guild,enabled,public) VALUES(?,1,1)", guild)
    
    def settings(self, guild):
        self.ensure_guild(guild)
        return self.one("SELECT * FROM s_settings WHERE guild=?", guild)

    def configure(self, guild, enabled=None, public=None):
        self.ensure_guild(guild)
        if enabled is not None:
            self.sql("UPDATE s_settings SET enabled=? WHERE guild=?", int(enabled),guild)
        if public is not None:
            self.sql("UPDATE s_settings SET public=? WHERE guild=?", int(public),guild)
        return self.settings(guild)

    def publish(self, guild, author, name, caption, tag="", photo=None, public=True, now=None):
        now = int(time.time()) if now is None else now
        s = self.settings(guild)
        if not s["enabled"]:
            raise ValueError("This server's social feed is disabled.")
        if public and not s["public"]:
            raise ValueError("Public discovery has not been enabled by a server manager.")
        if not caption.strip() and not photo:
            raise ValueError("Add an image or some text.")
        if photo is not None and len(photo)>MAX_IMAGE_BYTES:
            raise ValueError("Image exceeds the processed media limit.")
        if self.one("SELECT COUNT(*) AS n FROM s_posts WHERE guild=? AND author=? AND created>?",
                    guild,author,now-3600)["n"]>=6:
            raise ValueError("Post limit: 6 posts per hour.")
        if self.one("SELECT COUNT(*) AS n FROM s_posts WHERE guild=? AND author=? AND created>?",
                    guild,author,now-86400)["n"]>=24:
            raise ValueError("Post limit: 24 posts per day.")
        return self.sql("""INSERT INTO s_posts(
            guild,author,author_name,caption,tag,photo,public,created)
            VALUES(?,?,?,?,?,?,?,?)""",guild,author,name[:70],caption[:700],tag[:24],
            photo,int(public),now).lastrowid

    def eligible(self, post_id, guild):
        return self.one("""SELECT p.id, p.guild, p.author, p.author_name, p.caption, 
           p.tag, p.public, p.hidden, p.created,
           (p.photo IS NOT NULL) AS has_photo,
           (SELECT COUNT(*) FROM s_likes WHERE post=p.id) AS likes,
           (SELECT COUNT(*) FROM s_comments WHERE post=p.id) AS comments
           FROM s_posts p JOIN s_settings s ON s.guild=p.guild
           WHERE p.id=? AND p.hidden=0 AND s.enabled=1
             AND (p.guild=? OR (p.public=1 AND s.public=1))""",post_id,guild)

    def photo(self, post_id):
        return self.one("SELECT photo FROM s_posts WHERE id=?",post_id)

    def page(self, guild, viewer, mode="home", tag="", limit=100):
        if mode not in VALID_MODES:
            raise ValueError("Unknown feed")
        s=self.settings(guild)
        if not s["enabled"]:
            return []
        if mode in ("for_you","trending"):
            return self.recommended(guild,viewer,mode,tag,limit)
        where=["p.hidden=0", "gs.enabled=1"]
        args=[]
        visible="(p.guild=? OR (p.public=1 AND gs.public=1))"
        if mode=="home":
            where.append("p.guild=?")
            args.append(guild)
        elif mode=="explore":
            where.append(visible)
            args.append(guild)
        elif mode=="following":
            where.extend([visible,"EXISTS (SELECT 1 FROM s_follows f WHERE f.follower=? AND f.followee=p.author)"])
            args.extend([guild,viewer])
        elif mode=="saved":
            where.extend([visible,"EXISTS (SELECT 1 FROM s_bookmarks b WHERE b.user=? AND b.post=p.id)"])
            args.extend([guild,viewer])
        else:
            where.extend([visible,"p.author=?"])
            args.extend([guild,viewer])
        if tag:
            where.append("p.tag=?")
            args.append(tag)
        return [r["id"] for r in self.rows(
            "SELECT p.id FROM s_posts p JOIN s_settings gs ON gs.guild=p.guild WHERE "+
            " AND ".join(where)+" ORDER BY p.id DESC LIMIT ?",
            *args,min(100,max(1,limit)))]

    def recommended(self,guild,viewer,mode,tag="",limit=100):
        from recommend import rank
        args=[guild]
        clause=""
        if tag:
            clause=" AND p.tag=?"
            args.append(tag)
        rows=self.rows("""SELECT p.id,p.guild,p.author,p.created,p.tag,
            (SELECT COUNT(*) FROM s_likes WHERE post=p.id) AS likes,
            (SELECT COUNT(*) FROM s_comments WHERE post=p.id) AS comments
            FROM s_posts p JOIN s_settings gs ON gs.guild=p.guild
            WHERE p.hidden=0 AND gs.enabled=1
            AND (p.guild=? OR (p.public=1 AND gs.public=1))""" + clause +
            " ORDER BY p.id DESC LIMIT 500",*args)
        liked=[r["tag"] for r in self.rows("""SELECT p.tag FROM s_likes l
            JOIN s_posts p ON p.id=l.post
            WHERE l.user=? AND p.hidden=0 AND p.tag!='' ORDER BY l.stamp DESC LIMIT 70""",viewer)]
        saved=[r["tag"] for r in self.rows("""SELECT p.tag FROM s_bookmarks b
            JOIN s_posts p ON p.id=b.post
            WHERE b.user=? AND p.hidden=0 AND p.tag!='' ORDER BY b.stamp DESC LIMIT 70""",viewer)]
        follows=[r["followee"] for r in self.rows("SELECT followee FROM s_follows WHERE follower=?",viewer)]
        skips=[r["post"] for r in self.rows("SELECT post FROM s_skips WHERE viewer=? ORDER BY created DESC LIMIT 1000",viewer)]
        mutes=[r["author"] for r in self.rows("SELECT author FROM s_mutes WHERE viewer=?",viewer)]
        return rank(rows,viewer,liked,saved,follows,skips,mutes,mode=mode,limit=limit)

    def skip(self,viewer,post_id,guild):
        if not self.eligible(post_id,guild):
            raise ValueError("Post unavailable.")
        self.sql("INSERT OR IGNORE INTO s_skips VALUES(?,?,?)",viewer,post_id,int(time.time()))

    def mute(self,viewer,author):
        if viewer==author:
            raise ValueError("Cannot mute your own posts.")
        old=self.one("SELECT 1 AS yes FROM s_mutes WHERE viewer=? AND author=?",viewer,author)
        if old:
            self.sql("DELETE FROM s_mutes WHERE viewer=? AND author=?",viewer,author)
            return False
        self.sql("INSERT OR IGNORE INTO s_mutes VALUES(?,?,?)",viewer,author,int(time.time()))
        return True

    def is_muted(self,viewer,author):
        return bool(self.one("SELECT 1 AS yes FROM s_mutes WHERE viewer=? AND author=?",viewer,author))

    def topics(self,guild,limit=10):
        return self.rows("""SELECT p.tag, COUNT(*) AS posts,
            COUNT(DISTINCT p.author) AS authors
            FROM s_posts p JOIN s_settings gs ON gs.guild=p.guild
            WHERE p.hidden=0 AND gs.enabled=1 AND p.tag!=''
             AND (p.guild=? OR (p.public=1 AND gs.public=1))
            GROUP BY p.tag ORDER BY posts DESC,authors DESC,p.tag LIMIT ?""",guild,limit)

    def react(self, post_id, viewer, guild, kind):
        if not self.eligible(post_id,guild):
            raise ValueError("Post unavailable.")
        table={"like":"s_likes","save":"s_bookmarks"}.get(kind)
        if not table:
            raise ValueError("Unknown reaction.")
        old=self.one(f"SELECT 1 AS yes FROM {table} WHERE post=? AND user=?",post_id,viewer)
        if old:
            self.sql(f"DELETE FROM {table} WHERE post=? AND user=?",post_id,viewer)
            return False
        self.sql(f"INSERT OR IGNORE INTO {table} VALUES(?,?,?)",post_id,viewer,int(time.time()))
        return True

    def reacted(self, post_id, viewer, kind):
        table={"like":"s_likes","save":"s_bookmarks"}.get(kind)
        return bool(table and self.one(f"SELECT 1 AS yes FROM {table} WHERE post=? AND user=?",post_id,viewer))

    def following(self, viewer, target):
        return bool(self.one("SELECT 1 AS yes FROM s_follows WHERE follower=? AND followee=?",viewer,target))

    def follow(self, viewer, target):
        if viewer==target:
            raise ValueError("You cannot follow yourself.")
        if self.following(viewer,target):
            self.sql("DELETE FROM s_follows WHERE follower=? AND followee=?",viewer,target)
            return False
        self.sql("INSERT OR IGNORE INTO s_follows VALUES(?,?,?)",viewer,target,int(time.time()))
        return True

    def comment(self, post_id, guild, user, username, body, now=None):
        now=int(time.time()) if now is None else now
        if not self.eligible(post_id,guild):
            raise ValueError("Post unavailable.")
        if len(body.strip())<1 or len(body)>280:
            raise ValueError("Comment must be 1–280 characters.")
        last=self.one("SELECT stamp FROM s_comments WHERE post=? AND user=? ORDER BY id DESC LIMIT 1",
                      post_id,user)
        if last and now-last["stamp"]<10:
            raise ValueError("Please leave 10 seconds between comments.")
        return self.sql("INSERT INTO s_comments(post,user,username,body,stamp) VALUES(?,?,?,?,?)",
                        post_id,user,username[:60],body,now).lastrowid

    def comments(self, post_id, guild, limit=12):
        if not self.eligible(post_id,guild):
            return []
        return self.rows("SELECT id,user,username,body,stamp FROM s_comments WHERE post=? ORDER BY id DESC LIMIT ?",
                         post_id,min(30,max(1,limit)))

    def delete(self, post_id, guild, actor, staff=False):
        row=self.one("SELECT guild,author FROM s_posts WHERE id=?",post_id)
        if not row or row["guild"]!=guild or (row["author"]!=actor and not staff):
            return False
        return bool(self.sql("DELETE FROM s_posts WHERE id=?",post_id).rowcount)

    def hide(self, post_id, guild, hidden=True):
        return bool(self.sql("UPDATE s_posts SET hidden=? WHERE id=? AND guild=?",
                             int(hidden),post_id,guild).rowcount)

    def report(self, post_id, guild, user, reason):
        if not self.eligible(post_id,guild):
            raise ValueError("Post unavailable.")
        return bool(self.sql("INSERT OR IGNORE INTO s_reports(post,reporter,reason,created) VALUES(?,?,?,?)",
                             post_id,user,reason[:280],int(time.time())).rowcount)

    def reports(self, guild, limit=15):
        return self.rows("""SELECT r.id, r.post, r.reporter, r.reason, r.created
            FROM s_reports r JOIN s_posts p ON p.id=r.post
            WHERE p.guild=? ORDER BY r.id DESC LIMIT ?""",guild,limit)

    def profile(self, guild, user):
        p=self.one("""SELECT COUNT(*) AS posts FROM s_posts
            WHERE author=? AND guild=? AND hidden=0""",user,guild)
        l=self.one("""SELECT COUNT(*) AS likes FROM s_likes l JOIN s_posts p ON p.id=l.post
            WHERE p.author=? AND p.guild=? AND p.hidden=0""",user,guild)
        f=self.one("SELECT COUNT(*) AS followers FROM s_follows WHERE followee=?",user)
        return {"posts":p["posts"],"likes":l["likes"],"followers":f["followers"]}

    def close(self):
        self.db.close()
