import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image

import arcade
import canvas
import library
import main
import mixer
import posters


class RenderTests(unittest.TestCase):
    def test_catalog(self):
        avatar = canvas.encode(canvas.portrait, None).getvalue()
        self.assertEqual(len(library.STYLES), 72)
        for style in library.STYLES:
            with self.subTest(style=style):
                data = canvas.encode(posters.render, style, "W" * 32, avatar)
                with Image.open(data) as im:
                    self.assertEqual(
                        im.size, (640, 640) if style in library.FILTERS else (1000, 560)
                    )
                    im.verify()

    def test_fallback(self):
        self.assertEqual(
            posters.render("meme", "", b"bad", "hello " * 16).size, (640, 796)
        )
        self.assertEqual(canvas.duel(("A", None), ("B", None)).size, (1000, 560))
        self.assertEqual(posters.menu().size, (1000, 560))

    def test_questions(self):
        for mode in ["hunt", "puzzle", "mathdash"]:
            deck = library.PUZZLES.copy()
            for _ in range(32):
                clue, options, key = arcade.question(mode, deck)
                self.assertEqual(len(set(options)), 4)
                self.assertIn(key, range(4))
                self.assertEqual(arcade.board(mode, 1, 0, clue, key).size, (1000, 560))


class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup(self):
        for guild in [0, 1234]:
            with patch("main.DEV_GUILD_ID", guild):
                bot = main.Booot(":memory:")
                try:
                    bot.tree.sync = AsyncMock(return_value=[])
                    await bot.setup_hook()
                    target = bot.tree.sync.await_args.kwargs["guild"]
                    names = {
                        c.to_dict(bot.tree)["name"]
                        for c in bot.tree.get_commands(guild=target)
                    }
                    self.assertEqual(
                        names,
                        set(library.STYLES)
                        | {
                            "studio",
                            "duel",
                            "meme",
                            "reflex",
                            "choose",
                            "help",
                            "mathdash",
                            "puzzle",
                            "hunt",
                            "welcome",
                            "automod",
                            "mod",
                            "cmd",
                            "setup",
                            "roles",
                            "ticket",
                            "remind",
                            "rank",
                            "leaderboard",
                            "poll",
                            "server",
                            "color",
                            "avatar",
                            "profile",
                            "ping",
                        },
                    )
                    self.assertFalse(bot.intents.members)
                finally:
                    await bot.close()

    async def test_picker(self):
        view = mixer.Mixer(42, "Player", None)
        rows = view.to_components()
        self.assertEqual(len(rows), 5)
        styles = set()
        for row in rows[:4]:
            options = row["components"][0]["options"]
            self.assertLessEqual(len(options), 25)
            styles.update(item["value"] for item in options)
        self.assertEqual(styles, set(library.STYLES))
        i = SimpleNamespace(
            user=SimpleNamespace(id=19),
            response=AsyncMock(),
            edit_original_response=AsyncMock(),
        )
        i.response.is_done = lambda: False
        self.assertFalse(await view.interaction_check(i))
        i.user.id = 42
        self.assertTrue(await view.interaction_check(i))
        for kind in [None, "album", "comic", "glitch"]:
            await view.show(i, kind)
            self.assertEqual(view.reroll.disabled, kind in (None, "comic"))
        await view.on_timeout()
        view.message.edit.assert_awaited_once_with(view=None)
        view.stop()

    async def test_rounds(self):
        for mode in ["hunt", "mathdash", "puzzle"]:
            panel = arcade.Round(1, mode)
            i = SimpleNamespace(
                response=AsyncMock(), edit_original_response=AsyncMock()
            )
            await panel.advance(i)
            for n in range(1, 6):
                self.assertEqual(panel.number, n)
                self.assertEqual(len(panel.children), 4)
                await panel.children[panel.key].callback(i)
                await panel.answer(i, 0, n)
            self.assertEqual(panel.score, 5)
            self.assertTrue(panel.is_finished())
            self.assertIsNone(i.edit_original_response.await_args.kwargs["view"])
