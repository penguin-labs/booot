import unittest
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch
from PIL import Image

import creative
import main
import visuals
from settings import CATEGORIES, THEMES, invite_code, tags
from storage import Store

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.db=Store(":memory:")
        self.db.upsert(1,"Alpha","A welcoming learning community for everyone.","study","learning,coding","https://discord.gg/abc","neon")
        self.db.upsert(2,"Beta","Collaborative gaming and creative conversations.","gaming","gaming,chat","https://discord.gg/xyz","paper")
    def tearDown(self):
        self.db.close()
    def test_isolation_and_blocks(self):
        self.assertEqual([x["gid"] for x in self.db.select(1)], [2])
        self.db.block(1,2)
        self.assertEqual(self.db.select(1), [])
        self.db.block(1,2,False)
        self.assertEqual(len(self.db.select(1)),1)
    def test_spotlight_limit(self):
        self.assertEqual(self.db.boost(1,100000),0)
        self.assertEqual(self.db.boost(1,100005),100000+21600)
    def test_feed_throttle(self):
        self.db.feed_set(1,100,"all",6,10000)
        self.assertFalse(self.db.due(10001))
        self.assertEqual(len(self.db.due(32000)),1)
        self.assertTrue(self.db.claim(1,32000))
        self.assertFalse(self.db.claim(1,32000))
    def test_partnership(self):
        self.assertTrue(self.db.propose(1,2,10000))
        self.assertFalse(self.db.propose(1,2,10001))
        self.assertTrue(self.db.respond(1,2,True))
        self.assertFalse(self.db.respond(1,2,True))
        self.assertTrue(self.db.share(1,2,100000))
        self.assertFalse(self.db.share(1,2,100100))
    def test_reports_once(self):
        self.assertTrue(self.db.report(1,2,55,"Broken invite link"))
        self.assertFalse(self.db.report(1,2,55,"Different report"))
    def test_data_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"orbit.sqlite3"
            db=Store(p)
            db.upsert(7,"Theta","A nice focused server for book lovers.","books","books","https://discord.gg/theta","bento")
            db.close()
            db=Store(p)
            self.assertEqual(db.get(7)["category"],"books")
            db.close()
    def test_invites(self):
        self.assertEqual(invite_code("https://discord.gg/abcd"),"abcd")
        self.assertEqual(invite_code("https://discord.com/invite/abcd"),"abcd")
        self.assertIsNone(invite_code("https://example.com/x"))
        self.assertEqual(tags("gaming, Gaming, Art"),"gaming,art")

class CreativeTests(unittest.TestCase):
    def test_library(self):
        n=creative.stats()
        self.assertEqual(set(n),set(CATEGORIES))
        self.assertTrue(all(v>=200 for v in n.values()),n)
        for cat in CATEGORIES:
            entries=creative.ideas(cat,3,seed=1)
            self.assertEqual(len(entries),3)
            for e in entries:
                self.assertTrue(all(e.get(k) for k in ("headline","hook","art_note")))
    def test_pillow_visual_styles(self):
        row={"gid":77,"name":"Lunar Library","summary":"Meet new reading friends here",
             "category":"books","tags":"books,reading","theme":"neon","shown":17,
             "opened":3}
        samples=[]
        for theme in THEMES:
            pic=visuals.card(row,None,theme)
            self.assertEqual(pic.size,(1100,620))
            self.assertEqual(pic.mode,"RGB")
            samples.append(pic.getpixel((50,50)))
        self.assertGreater(len(set(samples)),6)
        self.assertEqual(visuals.collage([(row,None)]).size,(1200,900))
        self.assertEqual(visuals.metrics(row).size,(1100,530))
        self.assertEqual(visuals.guide().size,(1100,620))
        self.assertIsInstance(visuals.file(visuals.guide()).getvalue(),bytes)

class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration(self):
        bot=main.Orbit(":memory:")
        try:
            with patch.dict("os.environ",{"DEV_GUILD_ID":"0"}):
                bot.tree.sync=AsyncMock(return_value=[])
                await bot.setup_hook()
            names={x.name for x in bot.tree.get_commands()}
            self.assertEqual(names,{"campaign","partner","feed","safety","discover",
                                    "network","report","block","guide"})
            self.assertFalse(bot.intents.message_content)
            self.assertFalse(bot.intents.members)
        finally:
            await bot.close()
