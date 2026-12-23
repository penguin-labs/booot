"""Discord-native interactive feed: real navigation, social actions and compose modal."""
import asyncio
import logging
import discord
from discord import ui

import art

log=logging.getLogger("social.views")
RENDER_LIMIT=asyncio.Semaphore(3)
MODES={"home":"Home","explore":"Explore","following":"Following","saved":"Saved","mine":"My Posts"}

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
    def __init__(self,feed,post_id):
        super().__init__(timeout=180)
        self.feed=feed
        self.post_id=post_id
    async def on_submit(self,i):
        if i.user.id!=self.feed.owner:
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

class TextPostModal(ui.Modal,title="Share a text story"):
    caption=ui.TextInput(label="Your story",style=discord.TextStyle.paragraph,max_length=700,
                         min_length=1,placeholder="A moment worth sharing…")
    tag=ui.TextInput(label="Topic (optional)",required=False,max_length=24,placeholder="art, code, music…")
    def __init__(self,guild):
        super().__init__(timeout=180)
        self.guild=guild
    async def on_submit(self,i):
        import re
        topic=str(self.tag.value).strip().lower().lstrip("#")
        if topic and not re.fullmatch("[a-z0-9_-]{1,24}",topic):
            return await i.response.send_message("Use a short topic with letters, digits, _ or -.",ephemeral=True)
        try:
            post=i.client.store.publish(self.guild,i.user.id,i.user.display_name,
                                        str(self.caption.value).strip(),topic)
        except ValueError as e:
            return await i.response.send_message(str(e),ephemeral=True)
        await i.response.send_message(f"Text story **#{post}** created! Open /feed to view it.",ephemeral=True)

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
    def __init__(self,bot,guild,owner,mode="home",tag=""):
        super().__init__(owner)
        self.bot=bot
        self.guild=guild
        self.mode=mode if mode in MODES else "home"
        self.tag=tag
        self.ids=bot.store.page(guild,owner,self.mode,tag)
        self.index=0
        self.busy=False
        self.current=None
        self.update_buttons()

    def update_buttons(self):
        self.prev.disabled=self.index==0
        self.next.disabled=self.index>=len(self.ids)-1
        self.follow.disabled=not self.current or self.current["author"]==self.owner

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
                            "Admins can opt into cross-server discovery with /settings.",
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
            self.like.label="Unlike" if store.reacted(post["id"],self.owner,"like") else "Like"
            self.save.label="Saved" if store.reacted(post["id"],self.owner,"save") else "Save"
            self.follow.label="Following" if store.following(self.owner,post["author"]) else "Follow"
            self.update_buttons()
            self.message=await i.edit_original_response(
                content=f"**{MODES[self.mode]}**  ·  Post **#{post['id']}**  ·  "
                        f"{'Public' if post['public'] else 'This server'}  ·  <t:{post['created']}:R>\n"
                        "Use the buttons below to browse, react, or comment.",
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
            try:self.bot.store.react(self.current["id"],self.owner,self.guild,"like")
            except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.draw(i)

    @ui.button(label="Save",emoji="🔖",row=0,style=discord.ButtonStyle.secondary)
    async def save(self,i,button):
        if self.current:
            try:self.bot.store.react(self.current["id"],self.owner,self.guild,"save")
            except ValueError as e:return await i.response.send_message(str(e),ephemeral=True)
        await self.draw(i)

    @ui.button(label="Follow",emoji="➕",row=0,style=discord.ButtonStyle.secondary)
    async def follow(self,i,button):
        if self.current and self.current["author"]!=self.owner:
            self.bot.store.follow(self.owner,self.current["author"])
        await self.draw(i)

    @ui.button(label="Comment",emoji="💬",row=1,style=discord.ButtonStyle.primary)
    async def comment(self,i,button):
        if not self.current:return await i.response.send_message("Nothing to comment on.",ephemeral=True)
        await i.response.send_modal(CommentModal(self,self.current["id"]))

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
        mine=self.current["author"]==self.owner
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
