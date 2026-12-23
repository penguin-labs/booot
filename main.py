"""Booot Orbit: opt-in community advertising without unsolicited broadcasts."""
import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from campaign import Campaign
from explore import Explore,Safety
from feed import Feed
from partner import Partner
from settings import db_path
from storage import Store

load_dotenv()
log=logging.getLogger("orbit")

class Orbit(commands.Bot):
    def __init__(self,path=None):
        intents=discord.Intents.none()
        intents.guilds=True
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),
            activity=discord.Activity(type=discord.ActivityType.watching,name="/guide • Orbit discovery"),
        )
        self.path=path
        self.store=None
        self.tree.on_error=self.command_error

    async def setup_hook(self):
        self.store=Store(self.path or db_path())
        await self.add_cog(Campaign(self))
        await self.add_cog(Explore(self))
        await self.add_cog(Safety(self))
        await self.add_cog(Feed(self))
        await self.add_cog(Partner(self))
        guild_id=int(os.getenv("DEV_GUILD_ID") or 0)
        if guild_id:
            guild=discord.Object(id=guild_id)
            self.tree.copy_global_to(guild=guild)
            found=await self.tree.sync(guild=guild)
        else:
            found=await self.tree.sync()
        log.info("Synced %s Orbit commands",len(found))

    async def command_error(self,i,error):
        if isinstance(error,app_commands.CommandOnCooldown):
            message=f"Try again in {error.retry_after:.1f}s."
        elif isinstance(error,app_commands.MissingPermissions):
            message="Server Manage permissions required for this action."
        elif isinstance(getattr(error,"original",None),discord.Forbidden):
            message="Discord denied the action; check bot and channel permissions."
        else:
            log.error("Command failed",exc_info=error)
            message="Could not complete that action. Check the bot logs."
        try:
            if i.response.is_done():await i.followup.send(message,ephemeral=True)
            else:await i.response.send_message(message,ephemeral=True)
        except discord.HTTPException:pass

    async def on_ready(self):
        log.info("Orbit online as %s in %s servers",self.user,len(self.guilds))

    async def close(self):
        await super().close()
        if self.store:
            self.store.close()
            self.store=None

if __name__=="__main__":
    token=os.getenv("DISCORD_TOKEN","").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN missing. Keep the old Railway variable.")
    logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO").upper())
    Orbit().run(token,log_handler=None)
