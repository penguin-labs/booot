"""Browse the opt-in directory and report bad advertisements."""
import discord
from discord import app_commands as app
from discord.ext import commands

import visuals
from settings import CATEGORIES,clean
from ui import Browser,Guide,png

@app.guild_only()
class Explore(commands.Cog):
    def __init__(self,bot):
        self.bot=bot
    @app.command(description="Discover opt-in servers with a private interactive ad gallery")
    @app.choices(category=[app.Choice(name="Any category",value="all")]+[
        app.Choice(name=c.title(),value=c) for c in CATEGORIES
    ])
    @app.checks.cooldown(2,12)
    async def discover(self,i:discord.Interaction,category:str="all",tag:str=""):
        if category!="all" and category not in CATEGORIES:
            return await i.response.send_message("Unknown category.",ephemeral=True)
        tags=clean(tag.lower(),18)
        matches=self.bot.store.select(i.guild_id,category,tags or None,limit=20)
        if not matches:
            return await i.response.send_message(
                "No matches yet. Try another category or ask owners to join Orbit.",ephemeral=True
            )
        await i.response.defer(ephemeral=True,thinking=True)
        await Browser(self.bot,i.user.id,matches).show(i)

    @app.command(description="See the number of communities and actual card openings")
    async def network(self,i:discord.Interaction):
        c=self.bot.store.counts()
        await i.response.send_message(
            f"**Orbit Network**\n{c['listed']} active servers · "
            f"{c['shown']} cards displayed · {c['opened']} invite requests\n"
            "No paid boosts, fake member counts or automated unsolicited DMs.",
            ephemeral=True
        )

    @app.command(description="Report a broken invite or inappropriate advertisement for owner review")
    @app.checks.cooldown(1,60)
    async def report(self,i:discord.Interaction,server_id:str,reason:app.Range[str,10,300]):
        if not server_id.isascii() or not server_id.isdecimal():
            return await i.response.send_message("Enter the numeric server ID.",ephemeral=True)
        gid=int(server_id)
        if gid==i.guild_id or not self.bot.store.get(gid):
            return await i.response.send_message("Choose another listed community.",ephemeral=True)
        created=self.bot.store.report(i.guild_id,gid,i.user.id,clean(reason,300))
        await i.response.send_message(
            "Your report has been added for human review." if created else "You've already reported this listing.",
            ephemeral=True
        )

    @app.command(description="Block or unblock a community from your server's recommendations")
    @app.checks.has_permissions(manage_guild=True)
    async def block(self,i:discord.Interaction,server_id:str,blocked:bool=True):
        if not server_id.isascii() or not server_id.isdecimal() or int(server_id)==i.guild_id:
            return await i.response.send_message("Enter another server's numeric ID.",ephemeral=True)
        self.bot.store.block(i.guild_id,int(server_id),blocked)
        await i.response.send_message("Discovery preferences updated.",ephemeral=True)

    @app.command(description="Illustrated bot guide and quick-start panel")
    async def guide(self,i:discord.Interaction):
        f=await png(visuals.guide,description="Orbit guide")
        await i.response.send_message(file=f,view=Guide(i.user.id),ephemeral=True)

@app.guild_only()
class Safety(commands.GroupCog,group_name="safety",group_description="Bot owner review and moderation"):
    def __init__(self,bot):
        self.bot=bot
    async def auth(self,i):
        if not await self.bot.is_owner(i.user):
            await i.response.send_message("Only the application owner can use this.",ephemeral=True)
            return False
        return True
    @app.command(description="Read recent reports (bot owner only)")
    async def queue(self,i:discord.Interaction):
        if not await self.auth(i):return
        rows=self.bot.store.rows(
            "SELECT id,source,target,reason,created FROM orbit_reports ORDER BY id DESC LIMIT 20"
        )
        await i.response.send_message(
            "\n".join(f"#{r['id']} {r['source']} → {r['target']} · {r['reason'][:80]}" for r in rows)
            or "No reports.",ephemeral=True
        )
    @app.command(description="Hide a reported listing after review (bot owner only)")
    async def hide(self,i:discord.Interaction,server_id:str):
        if not await self.auth(i):return
        if not server_id.isascii() or not server_id.isdecimal():
            return await i.response.send_message("Use a numeric server ID.",ephemeral=True)
        count=self.bot.store.update(int(server_id),{"live":0})
        await i.response.send_message("Listing hidden." if count else "Listing not found.",ephemeral=True)
