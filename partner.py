"""Invitation-only collaboration board; accept/decline; no automatic DMs."""
import asyncio
import discord
from discord import app_commands as app
from discord.ext import commands
from ui import png,guild_icon
import visuals

@app.guild_only()
class Partner(commands.GroupCog,group_name="partner",group_description="Opt-in community collaborations"):
    def __init__(self,bot):
        self.bot=bot

    @app.command(description="Propose a reciprocal community partnership by server ID")
    @app.checks.has_permissions(manage_guild=True)
    @app.checks.cooldown(2,30)
    async def propose(self,i:discord.Interaction,server_id:str):
        if not server_id.isascii() or not server_id.isdecimal():
            return await i.response.send_message("Use a numeric server ID from a discovery listing.",ephemeral=True)
        dst=int(server_id)
        src=i.guild_id
        if dst==src:
            return await i.response.send_message("Choose another server.",ephemeral=True)
        a,b=self.bot.store.get(src),self.bot.store.get(dst)
        if not a or not a["live"] or not b or not b["live"]:
            return await i.response.send_message("Both communities must have active campaigns.",ephemeral=True)
        if not self.bot.get_guild(dst):
            return await i.response.send_message("That server is not connected to this bot.",ephemeral=True)
        if not self.bot.store.propose(src,dst):
            return await i.response.send_message("A proposal already exists or was recently declined.",ephemeral=True)
        await i.response.send_message(
            "**Partnership requested.** The other server's managers can review /partner inbox.\n"
            "No unsolicited messages were sent.",ephemeral=True
        )

    @app.command(description="See incoming collaboration requests")
    @app.checks.has_permissions(manage_guild=True)
    async def inbox(self,i:discord.Interaction):
        rows=self.bot.store.rows(
            "SELECT p.src,p.created,a.name FROM orbit_partners p JOIN orbit_ads a ON a.gid=p.src WHERE p.dst=? AND p.status='pending' ORDER BY p.created DESC LIMIT 20",
            i.guild_id
        )
        await i.response.send_message(
            "\n".join(f"**{discord.utils.escape_markdown(r['name'])}** · ID {r['src']} · <t:{r['created']}:R>" for r in rows)
            or "No pending requests.",ephemeral=True
        )

    @app.command(description="Accept or reject an incoming collaboration")
    @app.checks.has_permissions(manage_guild=True)
    async def reply(self,i:discord.Interaction,server_id:str,accept:bool):
        if not server_id.isascii() or not server_id.isdecimal():
            return await i.response.send_message("Enter a numeric server ID.",ephemeral=True)
        src=int(server_id)
        if not self.bot.store.respond(src,i.guild_id,accept):
            return await i.response.send_message("No pending request from that server.",ephemeral=True)
        await i.response.send_message("Partnership "+("accepted." if accept else "declined."),ephemeral=True)

    @app.command(description="List collaborations for your own community")
    @app.checks.has_permissions(manage_guild=True)
    async def list(self,i:discord.Interaction):
        rows=self.bot.store.rows(
            """SELECT src,dst,status FROM orbit_partners
               WHERE src=? OR dst=? ORDER BY updated DESC LIMIT 25""",i.guild_id,i.guild_id
        )
        await i.response.send_message(
            "\n".join(f"{r['src']} → {r['dst']} · {r['status']}" for r in rows)
            or "No partnerships.",ephemeral=True
        )

    @app.command(description="Show a partner campaign publicly in your preapproved digest channel")
    @app.checks.has_permissions(manage_guild=True)
    async def feature(self,i:discord.Interaction,server_id:str):
        if not server_id.isascii() or not server_id.isdecimal():
            return await i.response.send_message("Enter a numeric server ID.",ephemeral=True)
        dst=int(server_id)
        source=self.bot.store.get(dst)
        feed=self.bot.store.feed(i.guild_id)
        if not feed or not source or not source["live"]:
            return await i.response.send_message("Enable a feed and ensure the partner campaign is active.",ephemeral=True)
        relation=self.bot.store.partner(i.guild_id,dst) or self.bot.store.partner(dst,i.guild_id)
        if not relation or relation["status"]!="accepted":
            return await i.response.send_message("Both communities must accept a partnership first.",ephemeral=True)
        channel=self.bot.get_channel(feed["channel"])
        if (not isinstance(channel,discord.TextChannel) or channel.guild.id!=i.guild_id
                or channel.is_nsfw() or not channel.permissions_for(i.guild.me).send_messages):
            return await i.response.send_message("Configured digest channel is unavailable.",ephemeral=True)
        # Check the daily limit before sending. Posting uses the same opt-in feed channel.
        if relation["last_shared"]+86400>int(discord.utils.utcnow().timestamp()):
            return await i.response.send_message("This partnership can be featured once every 24 hours.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        try:
            inv=await asyncio.wait_for(self.bot.fetch_invite(source["invite"]),timeout=8)
            if not inv.guild or inv.guild.id!=dst:
                return await i.followup.send("Partner invitation needs updating.",ephemeral=True)
        except (TimeoutError,discord.HTTPException):
            return await i.followup.send("Partner invite is unavailable.",ephemeral=True)
        f=await png(visuals.card,source,await guild_icon(self.bot,dst),description="Featured partner: "+source["name"])
        a,b=relation["src"],relation["dst"]
        if not self.bot.store.share(a,b):
            return await i.followup.send("Feature cooldown active.",ephemeral=True)
        try:
            await channel.send(
                "**Community spotlight** · One of our accepted partners.\n"
                "Use **/discover** to browse and request validated invites privately.",
                file=f,allowed_mentions=discord.AllowedMentions.none()
            )
        except discord.HTTPException:
            self.bot.store.execute("UPDATE orbit_partners SET last_shared=? WHERE src=? AND dst=?",
                relation["last_shared"],a,b)
            return await i.followup.send("Could not post in your feed channel.",ephemeral=True)
        self.bot.store.mark_shown(dst)
        await i.followup.send("Featured partner in the configured channel.",ephemeral=True)
