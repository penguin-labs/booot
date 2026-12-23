"""Opt-in curated community digest: never posts until a server manager enables it."""
import asyncio
import logging
import time

import discord
from discord import app_commands as app
from discord.ext import commands, tasks

import visuals
from settings import CATEGORIES
from ui import guild_icon, png

log=logging.getLogger(__name__)

@app.guild_only()
class Feed(commands.GroupCog,group_name="feed",group_description="Opt-in ad digests for your server"):
    def __init__(self,bot):
        self.bot=bot

    async def find(self,gid,category):
        rows=self.bot.store.select(gid,category,limit=3)
        valid=[]
        for ad in rows:
            if not self.bot.get_guild(ad["gid"]):
                continue
            try:
                inv=await asyncio.wait_for(self.bot.fetch_invite(ad["invite"]),timeout=8)
                if not inv.guild or inv.guild.id!=ad["gid"]:
                    continue
            except (discord.HTTPException,TimeoutError):
                continue
            valid.append((ad,await guild_icon(self.bot,ad["gid"])))
        return valid

    @app.command(description="Opt in to a curated digest in a channel you own")
    @app.checks.has_permissions(manage_guild=True)
    @app.choices(category=[app.Choice(name="Any category",value="all")]+[
        app.Choice(name=c.title(),value=c) for c in CATEGORIES
    ])
    async def enable(self,i:discord.Interaction,channel:discord.TextChannel,
                     hours:app.Range[int,6,168]=24,category:str="all"):
        if channel.is_nsfw():
            return await i.response.send_message("Please use a general-audience channel.",ephemeral=True)
        perms=channel.permissions_for(i.guild.me)
        user_perms=channel.permissions_for(i.user)
        if not(perms.view_channel and perms.send_messages and perms.attach_files and user_perms.manage_channels):
            return await i.response.send_message(
                "You need Manage Channels there, and the bot needs View, Send and Attach Files.",ephemeral=True
            )
        self.bot.store.feed_set(i.guild_id,channel.id,category,hours)
        await i.response.send_message(
            f"**Digest enabled:** {channel.mention}, at most one digest every {hours} hours.\n"
            "Recommendations are opt-in, cannot mention everyone, and are only posted when another matching community is available.",
            ephemeral=True
        )

    @app.command(description="Disable recurring recommendations immediately")
    @app.checks.has_permissions(manage_guild=True)
    async def disable(self,i:discord.Interaction):
        self.bot.store.execute("UPDATE orbit_feeds SET enabled=0 WHERE gid=?",i.guild_id)
        await i.response.send_message("Ad digest disabled. Existing messages are untouched.",ephemeral=True)

    @app.command(description="Preview the next potential digest without posting")
    async def preview(self,i:discord.Interaction):
        setting=self.bot.store.feed(i.guild_id)
        if not setting:
            return await i.response.send_message("Feed is off. An admin can use /feed enable.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        choices=await self.find(i.guild_id,setting["category"])
        if not choices:
            return await i.followup.send("No matching communities with valid invites yet.",ephemeral=True)
        f=await png(visuals.collage,choices,description="Preview of curated recommendations")
        await i.followup.send("**Preview only — nothing posted.**",file=f,ephemeral=True)

    @app.command(description="Send an owner-triggered digest to your configured channel")
    @app.checks.has_permissions(manage_guild=True)
    @app.checks.cooldown(1,30)
    async def post(self,i:discord.Interaction):
        feed=self.bot.store.feed(i.guild_id)
        if not feed:
            return await i.response.send_message("Run /feed enable first.",ephemeral=True)
        now=int(time.time())
        if now<feed["last_sent"]+feed["interval_h"]*3600:
            return await i.response.send_message(
                f"Next digest available <t:{feed['last_sent']+feed['interval_h']*3600}:R>.",ephemeral=True
            )
        await i.response.defer(ephemeral=True,thinking=True)
        sent=await self.publish(feed,now)
        await i.followup.send("Digest published." if sent else "No matching communities or missing channel access.",ephemeral=True)

    async def publish(self,feed,now=None):
        now=int(time.time()) if now is None else now
        channel=self.bot.get_channel(feed["channel"])
        if not isinstance(channel,discord.TextChannel) or channel.is_nsfw():
            return False
        if channel.guild.id!=feed["gid"] or not channel.permissions_for(channel.guild.me).send_messages:
            return False
        choices=await self.find(feed["gid"],feed["category"])
        if not choices:
            return False
        if not self.bot.store.claim(feed["gid"],now):
            return False
        # Render before sending; a failed render avoids a broken public post.
        f=await png(visuals.collage,choices,description="Three opt-in Discord community recommendations")
        try:
            await channel.send(
                "**Orbit community discovery** · Curated for your server.\n"
                "To explore or get validated invite links, use **/discover**.\n"
                "An admin can turn off these digests anytime with **/feed disable**.",
                file=f,allowed_mentions=discord.AllowedMentions.none()
            )
        except discord.HTTPException:
            # Recover reservation on failures only if nothing has advanced it.
            self.bot.store.execute(
                "UPDATE orbit_feeds SET last_sent=? WHERE gid=? AND last_sent=?",
                feed["last_sent"],feed["gid"],now
            )
            return False
        for ad,_ in choices:
            self.bot.store.mark_shown(ad["gid"])
        return True

    @tasks.loop(minutes=5)
    async def tick(self):
        for feed in self.bot.store.due()[:8]:
            try:
                await self.publish(feed)
            except Exception:
                log.exception("Feed error: server %s",feed["gid"])
            await asyncio.sleep(0.5)

    @tick.before_loop
    async def wait_ready(self):
        await self.bot.wait_until_ready()

    async def cog_load(self):
        self.tick.start()
    async def cog_unload(self):
        self.tick.cancel()
