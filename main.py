"""Booot entertainment worker. All state lives in short Discord interactions."""

import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import arcade
import mixer

load_dotenv()
DEV_GUILD_ID = int(os.getenv("DEV_GUILD_ID") or 0)
log = logging.getLogger("booot")


class Booot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),
            activity=discord.Game("/studio • /puzzle"),
        )
        self.tree.on_error = self.error_reply

    async def setup_hook(self):
        await mixer.install(self)
        await self.add_cog(arcade.Arcade())
        guild = discord.Object(id=DEV_GUILD_ID) if DEV_GUILD_ID else None
        if guild:
            self.tree.copy_global_to(guild=guild)
        commands_synced = await self.tree.sync(guild=guild)
        log.info(
            "Synced %s commands to %s", len(commands_synced), DEV_GUILD_ID or "global"
        )

    async def on_ready(self):
        log.info("Ready as %s", self.user)

    async def error_reply(self, interaction, error):
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"Try again in {error.retry_after:.1f} seconds."
        else:
            log.error("Command failed", exc_info=error)
            message = "Could not send the result. Check Attach Files permission and try again."
        send = (
            interaction.followup.send
            if interaction.response.is_done()
            else interaction.response.send_message
        )
        try:
            await send(message, ephemeral=True)
        except discord.HTTPException:
            log.warning("Could not deliver the error message")


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN is missing.")
    Booot().run(
        token,
        log_level=getattr(
            logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO
        ),
        root_logger=True,
    )
