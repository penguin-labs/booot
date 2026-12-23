"""Booot community worker."""

import logging
import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import arcade
import automation
import community
import mixer
import moderation
import tools_ui
from prefixes import Prefixes
from storage import Store

load_dotenv()
DEV_GUILD_ID = int(os.getenv("DEV_GUILD_ID") or 0)
log = logging.getLogger("booot")


class Booot(commands.Bot):
    def __init__(self, path=None):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.guild_messages = True
        self.gateway_intents = intents
        self.path = path
        self.store = None
        super().__init__(
            command_prefix=commands.when_mentioned_or("!"),
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions.none(),
            activity=discord.Game("/help • !help"),
        )
        self.tree.on_error = self.error_reply

    async def setup_hook(self):
        self.store = Store(self.path or os.getenv("DB_PATH") or "/data/verification.db")
        flags = self.application_flags
        self.gateway_intents.message_content = bool(
            flags
            and (flags.gateway_message_content or flags.gateway_message_content_limited)
        )
        self.gateway_intents.members = bool(
            flags
            and (flags.gateway_guild_members or flags.gateway_guild_members_limited)
        )
        log.info("Message content enabled: %s", self.intents.message_content)
        self.prefixes = Prefixes(self)
        await self.add_cog(automation.Automation(self))
        await self.add_cog(community.Community(self))
        await self.add_cog(moderation.Moderation())
        await self.add_cog(tools_ui.Tools())
        await mixer.install(self)
        await self.add_cog(arcade.Arcade())
        for command in self.tree.get_commands():
            app_commands.guild_only(command)
        guild = discord.Object(id=DEV_GUILD_ID) if DEV_GUILD_ID else None
        if guild:
            self.tree.copy_global_to(guild=guild)
        commands_synced = await self.tree.sync(guild=guild)
        log.info(
            "Synced %s commands to %s", len(commands_synced), DEV_GUILD_ID or "global"
        )

    async def close(self):
        await super().close()
        if self.store:
            self.store.close()
            self.store = None

    async def on_message(self, message):
        if message.guild and (not DEV_GUILD_ID or message.guild.id == DEV_GUILD_ID):
            await self.prefixes.handle(message)

    async def on_ready(self):
        log.info("Ready as %s", self.user)

    async def error_reply(self, interaction, error):
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, app_commands.CheckFailure):
            message = str(error)
        elif isinstance(getattr(error, "original", None), discord.Forbidden):
            message = "Discord denied the action. Check bot permissions and role order."
        elif isinstance(getattr(error, "original", None), discord.NotFound):
            message = "That resource no longer exists."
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
