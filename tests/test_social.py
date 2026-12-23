import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from PIL import Image

import art
import main
import media
from storage import Store
from views import Feed


def sample_image():
    im=Image.new("RGB",(900,600),"#cc9965")
    buf=io.BytesIO()
    im.save(buf,format="PNG")
    return buf.getvalue()


class SocialStorageTests(unittest.TestCase):
    def setUp(self):
        self.db=Store(":memory:")
        self.a=self.db.publish(11,101,"First user","Hello from the home server","art",None,False,now=200000)
        self.b=self.db.publish(22,202,"Second user","An exciting public server post","art",None,False,now=200001)

    def tearDown(self):
        self.db.close()

    def test_private_and_optin_public(self):
        self.assertEqual(self.db.page(11,303,"home"),[self.a])
        self.assertEqual(self.db.page(11,303,"explore"),[self.a])
        self.assertEqual(self.db.settings(22)["public"],1)
        self.db.configure(22,public=False)
        with self.assertRaisesRegex(ValueError,"Public discovery"):
            self.db.publish(22,202,"Second","Hello world!","art",None,True,now=200002)
        self.db.configure(22,public=True)
        c=self.db.publish(22,202,"Second","Hello world!","art",None,True,now=200002)
        self.assertEqual(self.db.page(11,303,"explore"),[c,self.a])
        self.assertIsNone(self.db.eligible(self.b,11))
        self.assertIsNotNone(self.db.eligible(c,11))
        self.db.configure(22,public=False)
        self.assertEqual(self.db.page(11,303,"explore"),[self.a])
        self.assertIsNone(self.db.eligible(c,11))

    def test_follow_like_save_and_comment(self):
        self.db.follow(303,101)
        self.assertTrue(self.db.following(303,101))
        self.assertEqual(self.db.page(11,303,"following"),[self.a])
        self.assertTrue(self.db.react(self.a,303,11,"like"))
        self.assertFalse(self.db.react(self.a,303,11,"like"))
        self.assertTrue(self.db.react(self.a,303,11,"save"))
        self.assertEqual(self.db.page(11,303,"saved"),[self.a])
        self.db.comment(self.a,11,303,"Reader","This is cool!",now=200005)
        with self.assertRaisesRegex(ValueError,"10 seconds"):
            self.db.comment(self.a,11,303,"Reader","Again too soon",now=200010)
        self.assertEqual(len(self.db.comments(self.a,11)),1)

    def test_reporting_and_moderation(self):
        self.assertTrue(self.db.report(self.a,11,300,"This looks suspicious to me."))
        self.assertFalse(self.db.report(self.a,11,300,"This looks suspicious to me."))
        self.assertEqual(len(self.db.reports(11)),1)
        self.assertFalse(self.db.hide(self.a,22))
        self.assertTrue(self.db.hide(self.a,11))
        self.assertEqual(self.db.page(11,555),[])
        self.assertTrue(self.db.hide(self.a,11,False))
        self.assertFalse(self.db.delete(self.a,11,300))
        self.assertTrue(self.db.delete(self.a,11,101))
        self.assertEqual(len(self.db.reports(11)),0)

    def test_rate_and_off(self):
        for n in range(5):
            self.db.publish(11,101,"First","Another post",now=200010+n)
        with self.assertRaisesRegex(ValueError,"6 posts per hour"):
            self.db.publish(11,101,"First","One too many",now=200020)
        self.db.configure(22,enabled=False)
        with self.assertRaisesRegex(ValueError,"disabled"):
            self.db.publish(22,202,"Second","Can't post now.",now=200050)

    def test_persist_media_and_profile(self):
        raw=media.pack_image(sample_image())
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"store.db"
            db=Store(path)
            db.publish(44,101,"Image user","New artwork","art",raw,False)
            db.close()
            db=Store(path)
            post_id=db.page(44,101)[0]
            self.assertTrue(db.photo(post_id)["photo"].startswith(b"\xff\xd8"))
            self.assertEqual(db.profile(44,101)["posts"],1)
            db.close()


class VisualTests(unittest.TestCase):
    def test_image_conversion(self):
        new=media.pack_image(sample_image())
        with Image.open(io.BytesIO(new)) as picture:
            self.assertEqual(picture.format,"JPEG")
            self.assertLessEqual(max(picture.size),1280)
        with self.assertRaises(ValueError):
            media.pack_image(b"not an image")

    def test_stories_and_photo_cards(self):
        source={"id":15,"author":101,"author_name":"Sample creator",
                "caption":"The start of something fantastic","tag":"art","public":0,
                "likes":7,"comments":3}
        variants=[]
        for n in range(6):
            source["id"]=n
            card=art.post_card(source,None,None,False,False,False,1,10)
            self.assertEqual(card.size,(960,1240))
            variants.append(card.getpixel((450,500)))
        self.assertGreaterEqual(len(set(variants)),4)
        with Image.open(io.BytesIO(media.pack_image(sample_image()))) as photo:
            buf=io.BytesIO();photo.save(buf,format="JPEG")
        self.assertEqual(art.post_card(source,buf.getvalue()).size,(960,1240))
        self.assertEqual(art.profile_card("Test",{"posts":3,"likes":10,"followers":2},[],None).size,(960,780))
        self.assertTrue(art.to_png(art.profile_card("Test",{"posts":0,"likes":0,"followers":0},[])).getvalue().startswith(b"\x89PNG"))


class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_and_view(self):
        bot=main.SocialBot(":memory:")
        try:
            bot.tree.sync=AsyncMock(return_value=[])
            with patch.dict("os.environ",{"DEV_GUILD_ID":"0"}):
                await bot.setup_hook()
            self.assertEqual({c.name for c in bot.tree.get_commands()},
                             {"feed","post","profile","settings","help"})
            self.assertFalse(bot.intents.members)
            self.assertFalse(bot.intents.message_content)
            view=Feed(bot,11,101)
            self.assertEqual(view.ids,[])
            self.assertGreaterEqual(len(view.children),10)
            view.stop()
        finally:
            await bot.close()


class GlobalNetworkTests(unittest.TestCase):
    def setUp(self):
        import time
        self.db=Store(":memory:")
        self.now=int(time.time())
        self.db.settings(123)
        self.db.settings(456)
    def tearDown(self):
        self.db.close()

    def test_new_guilds_publish_globally_by_default(self):
        self.assertEqual(self.db.settings(123)["public"],1)
        self.assertEqual(self.db.settings(456)["public"],1)
        pid=self.db.publish(123,100,"A","Hello world!",tag="art",now=self.now)
        self.assertTrue(self.db.eligible(pid,456)["public"])
        self.assertIn(pid,self.db.page(456,200,"for_you"))
        self.assertIn(pid,self.db.page(456,200,"explore"))

    def test_private_and_existing_opt_out_preserved(self):
        self.db.configure(123,public=False)
        pid=self.db.publish(123,100,"A","Locally shared",public=False,now=self.now)
        self.assertIsNone(self.db.eligible(pid,456))
        with self.assertRaises(ValueError):
            self.db.publish(123,100,"A","Attempt global",public=True,now=self.now)
        # Turning off discovery never leaks previously private posts.
        self.db.configure(123,public=True)
        self.assertIsNone(self.db.eligible(pid,456))

    def test_recommendation_topics_skips_mutes_and_trending(self):
        a=self.db.publish(123,100,"A","A fresh story",tag="science",now=self.now-60)
        b=self.db.publish(456,200,"B","Another creative story",tag="art",now=self.now-100)
        c=self.db.publish(123,300,"C","Older story",tag="science",now=self.now-8*86400)
        self.db.react(a,999,456,"like")
        self.db.follow(999,100)
        result=self.db.page(456,999,"for_you")
        self.assertEqual(result[0],a)
        self.assertIn(b,result)
        self.assertNotIn(c,self.db.page(456,999,"trending"))
        self.db.skip(999,a,456)
        self.assertNotIn(a,self.db.page(456,999,"for_you"))
        self.db.mute(999,200)
        self.assertNotIn(b,self.db.page(456,999,"for_you"))
        self.assertTrue(self.db.is_muted(999,200))
        self.db.mute(999,200)
        self.assertFalse(self.db.is_muted(999,200))
        topics={row["tag"] for row in self.db.topics(456)}
        self.assertIn("science",topics)
        self.assertIn("art",topics)

    def test_recommender_diversity(self):
        from recommend import rank
        posts=[{"id":i,"author":10 if i<9 else 20+i,"tag":"science",
                "created":self.now,"likes":5,"comments":3}
               for i in range(15)]
        choices=rank(posts,999,now=self.now,limit=15)
        self.assertEqual(len(choices),15)
        self.assertLessEqual(sum(pid<9 for pid in choices[:8]),2)

    def test_explainable_help_art(self):
        self.assertEqual(art.help_card().size,(960,1000))
