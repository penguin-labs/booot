import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import discord
from discord import app_commands

import main
import moderation
import prefixes
import shortcuts
import visuals
from automation import Flood
from storage import Store


class StorageTests(unittest.TestCase):
    def test_restart_and_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "state.sqlite"
            db = Store(p)
            db.set(1, "xp", 1)
            db.case(1, 8, 12, "note", "private")
            db.earn(1, 8, 11)
            db.earn(1, 8, 70)
            db.earn(1, 8, 71)
            db.close()
            db = Store(p)
            self.assertEqual(db.get(1, "xp"), 1)
            self.assertIsNone(db.get(2, "xp"))
            self.assertEqual(db.one("SELECT xp FROM hub_xp WHERE g=1 AND u=8"), 20)
            self.assertIsNone(db.one("SELECT reason FROM hub_cases WHERE g=2"))
            self.assertEqual(
                db.one("SELECT reason FROM hub_cases WHERE g=1"), "private"
            )
            db.close()

    def test_large_command_catalog(self):
        db = Store(":memory:")
        db.db.executemany(
            "INSERT INTO hub_cmd VALUES(?,?,?)",
            ((1, f"sample{n:05}", "body") for n in range(10000)),
        )
        self.assertEqual(len(db.commands(1)), 25)
        self.assertEqual(db.commands(1, "sample09999"), ["sample09999"])
        self.assertEqual(db.commands(2), [])
        db.close()

    def test_flood(self):
        f = Flood()
        for t in range(5):
            self.assertFalse(f.hit(1, t / 2))
        self.assertFalse(f.hit(2, 3))
        self.assertTrue(f.hit(1, 3))
        self.assertFalse(f.hit(1, 9))

    def test_hierarchy(self):
        guild = NS(owner_id=1, me=NS(id=2, top_role=6))
        staff = NS(id=4, top_role=5)
        for uid, role in [(1, 1), (2, 1), (4, 1), (3, 5), (3, 7)]:
            self.assertFalse(
                moderation.can_target(guild, staff, NS(id=uid, top_role=role))
            )
        self.assertTrue(moderation.can_target(guild, staff, NS(id=3, top_role=4)))

    def test_shortcuts(self):
        self.assertGreaterEqual(len(prefixes.BUILTINS), 2000)
        for name, (kind, zone) in shortcuts.TIME.items():
            arg = {"time": "", "local": "1700000000", "when": "2026-05-04 13:04"}[kind]
            self.assertIn(zone, shortcuts.calculate(name, arg))
        for key in shortcuts.PAIRS:
            self.assertIn("=", shortcuts.calculate(key, "22"))
        self.assertIn("1000 m", shortcuts.calculate("km-to-m", "1"))
        self.assertIn(
            "skipped", shortcuts.calculate("when-america-new_york", "2026-03-08 02:30")
        )
        self.assertIn(
            " or ", shortcuts.calculate("when-america-new_york", "2026-11-01 01:30")
        )

    def test_graphics(self):
        self.assertEqual(visuals.welcome("A", None, "B").size, (1080, 440))
        self.assertEqual(visuals.rank("A", None, 0, 1).size, (1050, 370))
        self.assertEqual(
            visuals.profile("A", None, "today", "yesterday", 5).size, (950, 460)
        )
        self.assertEqual(
            visuals.receipt(4, "warn", "a", "b", "word " * 70).size, (900, 520)
        )
        self.assertEqual(visuals.palette((1, 2, 3)).size, (900, 350))


class CommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_prefix(self):
        db = Store(":memory:")
        db.sql("INSERT INTO hub_cmd VALUES(1,'rules','Welcome {user} to {server}')")
        bot = NS(user=NS(id=456), store=db)
        handler = prefixes.Prefixes(bot)
        m = NS(
            guild=NS(id=1, name="Cafe"),
            author=NS(id=123, bot=False, display_name="Sky"),
            webhook_id=None,
            channel=NS(mention="#test", send=AsyncMock()),
            content="!rules",
            mentions=[],
        )
        await handler.handle(m)
        self.assertEqual(m.channel.send.await_args.args[0], "Welcome Sky to Cafe")
        m.content = "<@456> km-to-m 2"
        await handler.handle(m)
        self.assertIn("2000 m", m.channel.send.await_args.args[0])
        m.content = "!warn"
        m.author.guild_permissions = discord.Permissions.none()
        await handler.handle(m)
        self.assertIn("permission", m.channel.send.await_args.args[0])
        db.close()

    async def test_discord_payload_and_permissions(self):
        bot = main.Booot(":memory:")
        bot.tree.sync = AsyncMock(return_value=[])
        flags = discord.ApplicationFlags._from_value(0)
        flags.gateway_message_content_limited = True
        flags.gateway_guild_members_limited = True
        with patch.object(bot._connection, "application_flags", flags):
            await bot.setup_hook()
        try:
            self.assertTrue(bot.intents.message_content)
            self.assertTrue(bot.intents.members)
            self.assertLessEqual(len(bot.tree.get_commands()), 100)
            self.assertEqual(
                len(
                    [
                        x
                        for x in bot.tree.walk_commands()
                        if isinstance(x, app_commands.Command)
                    ]
                ),
                118,
            )
            for c in bot.tree.get_commands():
                payload = c.to_dict(bot.tree)
                self.assertEqual(payload["contexts"], [0])
                self.assertLessEqual(len(payload.get("options", [])), 25)
                self.assertLessEqual(len(payload["description"]), 100)
            for c in bot.tree.get_command("mod").commands:
                with self.assertRaises(app_commands.MissingPermissions):
                    await c._check_can_run(
                        NS(
                            permissions=discord.Permissions.none(),
                            app_permissions=discord.Permissions.all(),
                        )
                    )
        finally:
            await bot.close()
