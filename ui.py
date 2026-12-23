"""Ephemeral browsing and editing panels. No unsolicited direct messages."""
import asyncio
import logging
import random
import discord

import creative
import visuals
from settings import THEMES, CATEGORIES

log=logging.getLogger(__name__)
SEM=asyncio.Semaphore(3)

async def png(image_fn,*args,description="Orbit card",**kwargs):
    async with SEM:
        buffer=await asyncio.to_thread(
            lambda:visuals.file(image_fn(*args,**kwargs))
        )
    return discord.File(buffer,filename="orbit.png",description=description[:1024])

async def guild_icon(bot,gid):
    g=bot.get_guild(gid)
    if not g or not g.icon:
        return None
    try:
        return await asyncio.wait_for(g.icon.with_size(256).read(),timeout=7)
    except (discord.HTTPException,TimeoutError,OSError):
        return None

class Mine(discord.ui.View):
    def __init__(self,owner,timeout=180):
        super().__init__(timeout=timeout)
        self.owner=owner
        self.busy=False
    async def interaction_check(self,i):
        if i.user.id!=self.owner:
            await i.response.send_message("Open your own panel using the slash command.",ephemeral=True)
            return False
        return True
    async def on_error(self,i,error,item):
        log.error("UI error",exc_info=error)
        try:
            if i.response.is_done():
                await i.followup.send("The image couldn't be updated. Run the command again.",ephemeral=True)
            else:
                await i.response.send_message("The image couldn't be updated. Run the command again.",ephemeral=True)
        except discord.HTTPException:
            pass

class Browser(Mine):
    def __init__(self,bot,owner,records):
        super().__init__(owner)
        self.bot=bot
        self.records=records
        self.index=0

    async def show(self,i):
        if self.busy:return
        self.busy=True
        try:
            if not i.response.is_done():await i.response.defer()
            ad=self.records[self.index]
            current=self.bot.store.get(ad["gid"])
            if not current or not current["live"]:
                await i.edit_original_response(content="This community is no longer listed. Use /discover to refresh.",attachments=[],view=None)
                self.stop()
                return
            icon=await guild_icon(self.bot,ad["gid"])
            file=await png(visuals.card,current,icon,description="Community discovery card: "+current["name"])
            self.bot.store.mark_shown(ad["gid"])
            self.prev.disabled=self.index==0
            self.next.disabled=self.index==len(self.records)-1
            await i.edit_original_response(content=f"**Community {self.index+1} of {len(self.records)}** · {current['category'].title()}\nPress **Request invite** to view its link privately.",attachments=[file],view=self)
        finally:self.busy=False

    @discord.ui.button(label="Previous",style=discord.ButtonStyle.secondary,emoji="◀")
    async def prev(self,i,button):
        if not self.busy:
            self.index=max(0,self.index-1)
            await self.show(i)

    @discord.ui.button(label="Next",style=discord.ButtonStyle.primary,emoji="▶")
    async def next(self,i,button):
        if not self.busy:
            self.index=min(len(self.records)-1,self.index+1)
            await self.show(i)

    @discord.ui.button(label="Request invite",style=discord.ButtonStyle.success,emoji="🔎")
    async def invite(self,i,button):
        ad=self.bot.store.get(self.records[self.index]["gid"])
        if not ad or not ad["live"]:
            return await i.response.send_message("This listing has been removed.",ephemeral=True)
        try:
            invite=await asyncio.wait_for(self.bot.fetch_invite(ad["invite"]),timeout=8)
            if not invite.guild or invite.guild.id!=ad["gid"]:
                return await i.response.send_message("The owner needs to repair this invite.",ephemeral=True)
        except (discord.HTTPException,TimeoutError):
            return await i.response.send_message("The invite is unavailable. Please report the listing.",ephemeral=True)
        self.bot.store.mark_opened(ad["gid"])
        await i.response.send_message(
            f"**{discord.utils.escape_markdown(ad['name'])}**\n{ad['invite']}",
            ephemeral=True,suppress_embeds=True,
            allowed_mentions=discord.AllowedMentions.none()
        )

class Studio(Mine):
    def __init__(self,bot,owner,ad):
        super().__init__(owner)
        self.bot=bot
        self.ad=ad
        self.theme=ad["theme"]
        self.hook=""
    async def show(self,i):
        if self.busy:return
        self.busy=True
        try:
            if not i.response.is_done():await i.response.defer()
            asset=await guild_icon(self.bot,self.ad["gid"])
            f=await png(visuals.card,self.ad,asset,self.theme,self.hook,
                        description="Promotion design for "+self.ad["name"])
            await i.edit_original_response(
                content=f"**Art direction: {self.theme.title()}**\n"
                +(f"Optional copy idea: {self.hook}" if self.hook else "Choose a theme or generate a new copy idea. Changes aren't saved until /campaign style."),
                attachments=[f],view=self
            )
        finally:self.busy=False
    @discord.ui.select(placeholder="12 completely different layouts",options=[
        discord.SelectOption(label=x.title(),value=x) for x in THEMES
    ])
    async def picker(self,i,select):
        self.theme=select.values[0]
        await self.show(i)
    @discord.ui.button(label="New copy idea",style=discord.ButtonStyle.primary,emoji="✨")
    async def inspire(self,i,button):
        picks=creative.ideas(self.ad["category"],1)
        self.hook=picks[0]["hook"] if picks else ""
        await self.show(i)
    @discord.ui.button(label="Reset copy",style=discord.ButtonStyle.secondary)
    async def reset(self,i,button):
        self.hook=""
        await self.show(i)

class Guide(Mine):
    def __init__(self,user):
        super().__init__(user)
    @discord.ui.button(label="Start a campaign",style=discord.ButtonStyle.primary)
    async def campaign(self,i,button):
        await i.response.send_message(
            "**Launch checklist**\n1. Create an invite in your own server.\n"
            "2. Use /campaign create with a short description and category.\n"
            "3. Try /campaign studio to preview the twelve art layouts.\n"
            "4. Use /discover to find similar communities.\n"
            "5. Set /feed enable only if your server wants a curated ad digest.",
            ephemeral=True
        )
    @discord.ui.button(label="Browse commands",style=discord.ButtonStyle.secondary)
    async def commands(self,i,button):
        await i.response.send_message(
            "**/campaign** create · edit · style · studio · preview · stats · pause · spotlight · ideas\n"
            "**/discover** browse ads · **/network** totals · **/report** flag a listing\n"
            "**/feed** enable · disable · preview · post\n"
            "**/partner** propose · inbox · reply · list · feature\n"
            "**/block** locally hide a listing · **/guide** this panel",
            ephemeral=True
        )
