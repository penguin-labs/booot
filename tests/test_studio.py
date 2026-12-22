import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image

import artwork
import main
import studio
from database import Database


class ArtworkTests(unittest.TestCase):
    def test_all_styles(self):
        avatar = artwork.encode(artwork.portrait, None).getvalue()
        for style in studio.STYLES:
            with self.subTest(style=style):
                buf = artwork.encode(artwork.render, style, "W" * 32, avatar)
                with Image.open(buf) as im:
                    self.assertEqual(im.format, "PNG")
                    self.assertEqual(
                        im.size, (640, 640) if style in artwork.FILTERS else (1000, 560)
                    )
                    im.verify()

    def test_missing_avatar_and_long_caption(self):
        self.assertEqual(artwork.render("meme", "", b"bad", "X" * 100).size, (640, 796))
        self.assertEqual(artwork.duel(("A", None), ("B", None)).size, (1000, 560))

    def test_mirror(self):
        im = artwork.render("mirror")
        self.assertEqual(
            im.tobytes(), im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes()
        )


class InteractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration(self):
        with patch("main.Database", lambda: Database(":memory:")), patch("main.DEV_GUILD_ID", 0):
            bot = main.VerificationBot()
            try:
                bot.tree.sync = AsyncMock(return_value=[])
                await bot.setup_hook()
                names = {c.to_dict(bot.tree)["name"] for c in bot.tree.get_commands()}
                self.assertTrue(set(studio.STYLES) <= names)
                self.assertTrue(
                    {"verify", "setup", "studio", "duel", "meme", "reflex", "choose"}
                    <= names
                )
                self.assertEqual(len(names), 43)
            finally:
                await bot.close()

    async def test_mixer(self):
        panel = studio.Mixer(1, "Test", None)
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=2),
            response=AsyncMock(),
            edit_original_response=AsyncMock(),
        )
        interaction.response.is_done = lambda: False
        self.assertFalse(await panel.interaction_check(interaction))
        interaction.user.id = 1
        self.assertTrue(await panel.interaction_check(interaction))
        await panel.show(interaction, None)
        self.assertTrue(panel.reroll.disabled)
        await panel.show(interaction, "award")
        self.assertFalse(panel.reroll.disabled)
        self.assertEqual(interaction.edit_original_response.await_count, 2)
        await panel.on_timeout()
        panel.message.edit.assert_awaited_once_with(view=None)
        panel.stop()

    async def test_early_tap(self):
        game = studio.Reflex(1)
        interaction = SimpleNamespace(response=AsyncMock())
        await game.tap.callback(interaction)
        self.assertTrue(game.is_finished())
        self.assertIn(
            "Too soon", interaction.response.edit_message.await_args.kwargs["content"]
        )
