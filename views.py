"""Discord-native interactive feed: real navigation, social actions and compose modal."""
import asyncio
import logging
import discord
from discord import ui

import art

log=logging.getLogger("social.views")
RENDER_LIMIT=asyncio.Semaphore(3)
MODES={"for_you":"For You","trending":"Trending","explore":"Explore All","home":"My Server","following":"Following","saved":"Saved","mine":"My Posts"}

async def avatar_bytes(bot,user_id):
    try:
        user=bot.get_user(user_id) or await asyncio.wait_for(bot.fetch_user(user_id),timeout=5)
        return await asyncio.wait_for(user.display_avatar.with_size(128).read(),timeout=5)
    except (discord.HTTPException,TimeoutError,OSError):
        return None

async def render_png(fn,*args):
    async with RENDER_LIMIT:
        buf=await asyncio.to_thread(lambda:art.to_png(fn(*args)))
    return discord.File(buf,filename="social.png",description="Discord social feed image")

class Owned(ui.View):
    def __init__(self, owner, timeout=600):
        super().__init__(timeout=timeout)
        self.owner=owner
        self.message=None
    async def interaction_check(self,i):
        if i.user.id!=self.owner:
            await i.response.send_message("Open your own feed with /feed.",ephemeral=True)
            return False
        return True
    async def on_timeout(self):
        if self.message:
            try:await self.message.edit(view=None)
            except discord.HTTPException:pass
    async def on_error(self,i,error,item):
        log.error("Feed interaction failed",exc_info=error)
        try:
            if i.response.is_done():await i.followup.send("Action failed. Try /feed again.",ephemeral=True)
            else:await i.response.send_message("Action failed. Try /feed again.",ephemeral=True)
        except discord.HTTPException:pass

class CommentModal(ui.Modal,title="Write a comment"):
    text=ui.TextInput(label="Your comment",style=discord.TextStyle.paragraph,max_length=280,
                      placeholder="Add something kind or useful…")
    def __init__(self,feed,post_id,user):
        super().__init__(timeout=180)
        self.feed=feed
        self.post_id=post_id
        self.user=user
    async def on_submit(self,i):
        if i.user.id!=self.user:
            return await i.response.send_message("Not your feed.",ephemeral=True)
        try:
            i.client.store.comment(self.post_id,i.guild_id,i.user.id,
                                   i.user.display_name,str(self.text.value).strip())
        except ValueError as e:
            return await i.response.send_message(str(e),ephemeral=True)
        await i.response.send_message("Comment posted! Press **Refresh** on the feed to update its count.",ephemeral=True)

class ReportModal(ui.Modal,title="Report this post"):
    reason=ui.TextInput(label="What should moderators review?",style=discord.TextStyle.paragraph,
                        max_length=280,min_length=10,placeholder="Tell the moderators what is wrong.")
    def __init__(self,post_id):
        super().__init__(timeout=180)
        self.post_id=post_id
    async def on_submit(self,i):
        try:
            did=i.client.store.report(self.post_id,i.guild_id,i.user.id,str(self.reason.value).strip())
        except ValueError as e:
            return await i.response.send_message(str(e),ephemeral=True)
        await i.response.send_message(
            "Report recorded for the originating server's moderators." if did
            else "You already reported that post.",ephemeral=True
        )

class TextPostModal(ui.Modal,title="Share a story • global by default"):
    caption=ui.TextInput(label="Your story",style=discord.TextStyle.paragraph,max_length=700,
                         min_length=1,placeholder="A moment worth sharing…")
    tag=ui.TextInput(label="Topic (optional)",required=False,max_length=24,placeholder="art, code, music…")
    audience=ui.TextInput(label="Audience: global or server",required=True,default="global",
                          max_length=6,placeholder="Type global or server")
    def __init__(self,guild):
        super().__init__(timeout=180)
        self.guild=guild
    async def on_submit(self,i):
        import re
        topic=str(self.tag.value).strip().lower().lstrip("#")
        if topic and not re.fullmatch("[a-z0-9_-]{1,24}",topic):
            return await i.response.send_message("Use a short topic with letters, digits, _ or -.",ephemeral=True)
        scope=str(self.audience.value).strip().lower()
        if scope not in ("global","server"):
            return await i.response.send_message("Type **global** or **server** for the audience.",ephemeral=True)
        try:
            post=i.client.store.publish(self.guild,i.user.id,i.user.display_name,
                                        str(self.caption.value).strip(),topic,public=scope=="global")
        except ValueError as e:
            return await i.response.send_message(str(e),ephemeral=True)
        record=i.client.store.eligible(post,i.guild_id)
        await i.response.defer(thinking=True)
        f=await render_png(
            art.post_card,record,None,await avatar_bytes(i.client,i.user.id),
            False,False,False,0,1
        )
        await i.followup.send(
            f"**Text story #{post}** · **{'🌐 Global network' if scope=='global' else '🔒 This server'}**",
            file=f
        )

class DeleteConfirm(Owned):
    def __init__(self,owner,feed,post_id):
        super().__init__(owner,120)
        self.feed=feed
        self.post_id=post_id

    @ui.button(label="Delete post permanently",style=discord.ButtonStyle.danger)
    async def yes(self,i,button):
        record=i.client.store.eligible(self.post_id,i.guild_id)
        if not record or record["guild"]!=i.guild_id:
            return await i.response.edit_message(content="Post unavailable.",view=None)
        moderator=i.user.guild_permissions.manage_messages
        ok=i.client.store.delete(self.post_id,i.guild_id,i.user.id,moderator)
        await i.response.edit_message(content="Post deleted." if ok else "Permission denied.",view=None)
        self.stop()

    @ui.button(label="Cancel",style=discord.ButtonStyle.secondary)
    async def no(self,i,button):
        await i.response.edit_message(content="Cancelled.",view=None)
        self.stop()

class Feed(Owned):
    async def interaction_check(self,i):
        # Public image gallery: others can react, while navigation belongs to its opener.
        if i.user.id==self.owner:
            return True
        action=(i.data or {}).get("custom_id","")
        shared={
            self.like.custom_id,self.save.custom_id,self.follow.custom_id,
            self.comment.custom_id,self.comments.custom_id,self.report.custom_id,
            self.topics.custom_id,self.help_button.custom_id,
            self.less_like_this.custom_id,self.mute_creator.custom_id,
            self.delete.custom_id
        }
        if action in shared:
            return True
        await i.response.send_message(
            "Open **/feed** for your own recommendations and browsing controls.",
            ephemeral=True
        )
        return False

    def __init__(self,bot,guild,owner,mode="for_you",tag=""):
        super().__init__(owner)
        self.bot=bot
        self.guild=guild
        self.mode=mode if mode in MODES else "for_you"
        self.tag=tag
        self.ids=bot.store.page(guild,owner,self.mode,tag)
        self.index=0
        self.busy=False
        self.current=None
        self.update_buttons()

    def update_buttons(self):
        self.prev.disabled=self.index==0
        self.next.disabled=self.index>=len(self.ids)-1
        self.follow.disabled=not self.current
        self.mute_creator.disabled=not self.current
        self.less_like_this.disabled=not self.current

    async def draw(self,i):
        if self.busy:
            if not i.response.is_done():
                await i.response.send_message("Updating your feed…",ephemeral=True)
            return
        self.busy=True
        try:
            if not i.response.is_done():
                await i.response.defer()
            store=self.bot.store
            while self.ids:
                self.index=min(self.index,len(self.ids)-1)
                post_id=self.ids[self.index]
                post=store.eligible(post_id,self.guild)
                if post:
                    break
                self.ids.pop(self.index)
                post=None
            self.current=post if self.ids else None
            if not self.current:
                self.update_buttons()
                self.message=await i.edit_original_response(
                    content=f"**{MODES[self.mode]}** is empty.\n"
                            "Use **/post** or **Share Text** to create your first story. "
                            "Use **/help** to learn how global sharing works.",
                    attachments=[],view=self)
                return
            post=self.current
            media=store.photo(post["id"])
            file=await render_png(
                art.post_card,post,media["photo"] if media else None,
                await avatar_bytes(self.bot,post["author"]),
                store.reacted(post["id"],self.owner,"like"),
                store.reacted(post["id"],self.owner,"save"),
                store.following(self.owner,post["author"]),self.index,len(self.ids)
            )
            # Generic labels stay accurate for every viewer of this public post.
            self.like.label="Like"
            self.save.label="Bookmark"
            self.follow.label="Follow"
            self.mute_creator.label="Mute creator"
            self.update_buttons()
            self.message=await i.edit_original_response(
                content=f"**{MODES[self.mode]}**  ·  Post **#{post['id']}**  ·  "
                        f"{'🌐 Global network' if post['public'] else '🔒 This server only'}  ·  <t:{post['created']}:R>\n"
                        "Everyone can react to this Pillow card. The opener controls browsing.",
                attachments=[file],view=self
            )
        finally:
            self.busy=False

    @ui.button(label="Previous",emoji="◀️",row=0,style=discord.ButtonStyle.secondary)
    async def prev(self,i,button):
        if self.index>0:self.index-=1
        await self.draw(i)

    @ui.button(label="Next",emoji="▶️",row=0,style=discord.ButtonStyle.primary)
    async def next(self,i,button):
        self.index+=1
        await self.draw(i)

    @ui.button(label="Like",emoji="❤️",row=0,style=discord.ButtonStyle.secondary)
    async def like(self,i,button):
        if self.current:
            try:self.bot.store.react(self.current["id"],i.user.id,self.guild,"like")
            except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.draw(i)

    @ui.button(label="Save",emoji="🔖",row=0,style=discord.ButtonStyle.secondary)
    async def save(self,i,button):
        if self.current:
            try:self.bot.store.react(self.current["id"],i.user.id,self.guild,"save")
            except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.draw(i)

    @ui.button(label="Follow",emoji="➕",row=0,style=discord.ButtonStyle.secondary)
    async def follow(self,i,button):
        if self.current and self.current["author"]!=i.user.id:
            self.bot.store.follow(i.user.id,self.current["author"])
        elif self.current:
            return await i.response.send_message("You cannot follow yourself.",ephemeral=True)
        await self.draw(i)

    @ui.button(label="Comment",emoji="💬",row=1,style=discord.ButtonStyle.primary)
    async def comment(self,i,button):
        if not self.current:return await i.response.send_message("Nothing to comment on.",ephemeral=True)
        await i.response.send_modal(CommentModal(self,self.current["id"],i.user.id))

    @ui.button(label="Comments",row=1,style=discord.ButtonStyle.secondary)
    async def comments(self,i,button):
        if not self.current:return await i.response.send_message("No post selected.",ephemeral=True)
        comments=self.bot.store.comments(self.current["id"],self.guild)
        lines=[f"**{discord.utils.escape_markdown(c['username'])}:** {discord.utils.escape_markdown(c['body'])}"
               for c in reversed(comments)]
        await i.response.send_message("\n".join(lines)[:1900] or "No comments yet.",ephemeral=True,
                                      allowed_mentions=discord.AllowedMentions.none())

    @ui.button(label="Report",emoji="🚩",row=1,style=discord.ButtonStyle.secondary)
    async def report(self,i,button):
        if not self.current:return await i.response.send_message("No post selected.",ephemeral=True)
        await i.response.send_modal(ReportModal(self.current["id"]))

    @ui.button(label="Delete",row=1,style=discord.ButtonStyle.danger)
    async def delete(self,i,button):
        if not self.current:return await i.response.send_message("No post selected.",ephemeral=True)
        mine=self.current["author"]==i.user.id
        staff=self.current["guild"]==self.guild and i.user.guild_permissions.manage_messages
        if not (mine and self.current["guild"]==self.guild or staff):
            return await i.response.send_message("Only the author or this server's moderators may delete that post.",ephemeral=True)
        await i.response.send_message(
            f"Delete post #{self.current['id']} and all its comments and reactions? This cannot be undone.",
            view=DeleteConfirm(i.user.id,self,self.current["id"]),ephemeral=True
        )

    @ui.select(placeholder="Switch feed",row=2,options=[
        discord.SelectOption(label=label,value=key) for key,label in MODES.items()
    ])
    async def switch(self,i,select):
        self.mode=select.values[0]
        self.ids=self.bot.store.page(self.guild,self.owner,self.mode,self.tag)
        self.index=0
        await self.draw(i)

    @ui.button(label="Refresh",emoji="🔄",row=3,style=discord.ButtonStyle.secondary)
    async def refresh(self,i,button):
        current=self.current["id"] if self.current else None
        self.ids=self.bot.store.page(self.guild,self.owner,self.mode,self.tag)
        self.index=self.ids.index(current) if current in self.ids else 0
        await self.draw(i)

    @ui.button(label="Share Text",emoji="✏️",row=3,style=discord.ButtonStyle.success)
    async def compose(self,i,button):
        await i.response.send_modal(TextPostModal(self.guild))

    @ui.button(label="Not interested",emoji="🙈",row=3,style=discord.ButtonStyle.secondary)
    async def less_like_this(self,i,button):
        if not self.current:
            return await i.response.send_message("No post selected.",ephemeral=True)
        self.bot.store.skip(i.user.id,self.current["id"],self.guild)
        if i.user.id!=self.owner:
            return await i.response.send_message(
                "This post will be skipped in **your** recommendations.",
                ephemeral=True
            )
        if self.current["id"] in self.ids:
            self.ids.remove(self.current["id"])
        self.index=min(self.index,max(len(self.ids)-1,0))
        await self.draw(i)

    @ui.button(label="Mute creator",emoji="🔕",row=3,style=discord.ButtonStyle.secondary)
    async def mute_creator(self,i,button):
        if not self.current or self.current["author"]==i.user.id:
            return await i.response.send_message("Choose another creator.",ephemeral=True)
        muted=self.bot.store.mute(i.user.id,self.current["author"])
        if i.user.id!=self.owner:
            return await i.response.send_message(
                "Creator muted in your feed." if muted else "Creator unmuted in your feed.",
                ephemeral=True
            )
        self.ids=self.bot.store.page(self.guild,self.owner,self.mode,self.tag)
        self.index=0
        await self.draw(i)

    @ui.button(label="Topics",emoji="🔥",row=4,style=discord.ButtonStyle.primary)
    async def topics(self,i,button):
        rows=self.bot.store.topics(self.guild)
        await i.response.send_message(
            "**Trending topics across the network**\n"+
            ("\n".join(f"#{row['tag']} · {row['posts']} posts" for row in rows)
             if rows else "No topics yet. Add one with /post."),
            ephemeral=True,allowed_mentions=discord.AllowedMentions.none()
        )

    @ui.button(label="Help",emoji="❔",row=4,style=discord.ButtonStyle.secondary)
    async def help_button(self,i,button):
        f=await render_png(art.help_card)
        await i.response.send_message(file=f,ephemeral=True)

class HelpPanel(Owned):
    def __init__(self,bot,user,guild):
        super().__init__(user,timeout=300)
        self.bot=bot
        self.guild=guild

    @ui.button(label="For You",emoji="✨",style=discord.ButtonStyle.primary)
    async def for_you(self,i,button):
        await Feed(self.bot,self.guild,self.owner,"for_you").draw(i)

    @ui.button(label="Trending",emoji="🔥",style=discord.ButtonStyle.secondary)
    async def trending(self,i,button):
        await Feed(self.bot,self.guild,self.owner,"trending").draw(i)

    @ui.button(label="Posting tips",emoji="📷",style=discord.ButtonStyle.secondary)
    async def tips(self,i,button):
        await i.response.send_message(
            "**Share a post** with /post caption:… photo:… topic:…\n"
            "Posts appear in the worldwide network by default when the server permits. "
            "Set **public:false** to share with this server only. "
            "For text-only posts, use **Share Text** inside /feed and choose an audience.",
            ephemeral=True
        )

    @ui.button(label="Privacy controls",emoji="🔒",style=discord.ButtonStyle.secondary)
    async def privacy(self,i,button):
        cfg=self.bot.store.settings(self.guild)
        await i.response.send_message(
            "**Visibility**\n"
            "Global posts can be viewed from any server using SocialCanvas. "
            "Server-only posts stay in their home server. "
            "A manager can disable global sharing using /settings public:false.\n"
            f"This server's current global sharing setting: **{'ON' if cfg['public'] else 'OFF'}**.\n"
            "Older servers that previously opted out remain off until their managers enable them. "
            "Use **Not interested**, **Mute creator**, and **Report** to control recommendations.",
            ephemeral=True
        )
