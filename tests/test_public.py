"""Regression checks for public Pillow image posts and per-user controls."""
import inspect
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

from PIL import Image, ImageDraw, ImageChops

import art
from icons import draw_icon
from main import SocialHub
from storage import Store
from views import Feed


class VisualTests(unittest.TestCase):
    def test_vector_icons(self):
        icons=("heart","chat","bookmark","globe","lock","sparkle",
               "camera","users","eye","bolt","play","grid","plus")
        for name in icons:
            with self.subTest(icon=name):
                im=Image.new("RGB",(128,128),"#f9fafc")
                bg=im.copy()
                draw_icon(ImageDraw.Draw(im),name,12,12,98,"#272f57")
                self.assertIsNotNone(ImageChops.difference(im,bg).getbbox())

    def test_custom_image_attachments_not_discord_embed(self):
        src=inspect.getsource(SocialHub.feed.callback)
        self.assertIn("defer(thinking=True)",src)
        self.assertNotIn("ephemeral=True,thinking=True",src)
        post_src=inspect.getsource(SocialHub.post.callback)
        self.assertIn("file=card",post_src)
        self.assertNotIn("discord.Embed(",post_src)
        record={"id":57,"author":8,"author_name":"Visual Maker",
                "caption":"Here is a new creative project","tag":"art","public":1,
                "likes":15,"comments":3}
        image=art.post_card(record)
        self.assertEqual(image.size,(960,1240))
        buf=art.to_png(image)
        self.assertEqual(buf.getvalue()[:4],bytes((137,80,78,71)))


class InteractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_other_users_can_react_but_not_navigate(self):
        db=Store(":memory:")
        try:
            db.publish(17,5,"Artist","A new illustration",tag="art",now=int(time.time()))
            bot=NS(store=db)
            view=Feed(bot,17,20)
            visitor=NS(user=NS(id=100),data={"custom_id":view.like.custom_id},
                       response=NS(send_message=AsyncMock()))
            self.assertTrue(await view.interaction_check(visitor))
            visitor.data["custom_id"]=view.next.custom_id
            self.assertFalse(await view.interaction_check(visitor))
            visitor.response.send_message.assert_awaited_once()
            view.stop()
        finally:
            db.close()


class MigrationTests(unittest.TestCase):
    def test_existing_opt_out_stays_off_and_new_guild_starts_global(self):
        import sqlite3
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"old.sqlite3"
            db=sqlite3.connect(path)
            db.execute("CREATE TABLE s_settings(guild INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1, public INTEGER NOT NULL DEFAULT 0)")
            db.execute("INSERT INTO s_settings(guild,enabled,public) VALUES(5,1,0)")
            db.commit()
            db.close()
            store=Store(path)
            try:
                self.assertEqual(store.settings(5)["public"],0)
                self.assertEqual(store.settings(99)["public"],1)
            finally:
                store.close()
