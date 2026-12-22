"""Start the Booot image studio and verification worker."""
import asyncio
import logging
import signal

import discord
from discord import app_commands
from discord.ext import commands

import studio
from admin import Admin
from config import DEV_GUILD_ID, LOG_LEVEL, TOKEN
from database import Database
from verification import ReviewButton, StartView, Verification

log = logging.getLogger("verify")


class VerificationBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents,
                         activity=discord.Game("/studio • Pillow lab"),
                         help_command=None, allowed_mentions=discord.AllowedMentions.none())
        self.db = Database()
        self.tree.on_error = self.command_error

    async def setup_hook(self):
        await self.add_cog(Verification(self))
        await self.add_cog(Admin(self))
        await studio.install(self)
        self.add_view(StartView())
        self.add_dynamic_items(ReviewButton)
        guild = discord.Object(id=DEV_GUILD_ID) if DEV_GUILD_ID else None
        if guild:
            self.tree.copy_global_to(guild=guild)
        registered = await self.tree.sync(guild=guild)
        log.info("Synced %d commands (%s)", len(registered), DEV_GUILD_ID or "global")

    async def on_ready(self):
        log.info("Ready as %s in %d servers", self.user, len(self.guilds))

    async def command_error(self, interaction, error):
        if isinstance(error, app_commands.CommandOnCooldown):
            message = f"Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error, app_commands.CheckFailure):
            message = "You don't have permission to use that command here."
        else:
            log.error("Slash command failed", exc_info=error)
            message = "Command failed. Ask an admin to check the bot logs."
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        try:
            await send(message, ephemeral=True)
        except discord.HTTPException:
            log.warning("Unable to deliver command error")

    async def close(self):
        cog = self.get_cog("Verification")
        if cog:
            await cog.shutdown()
        try:
            await super().close()
        finally:
            self.db.close()


async def run():
    if not TOKEN:
        raise SystemExit("Set DISCORD_TOKEN in Railway Variables or your local .env file.")
    async with VerificationBot() as bot:
        loop = asyncio.get_running_loop()
        try:
            loop.add_signal_handler(signal.SIGTERM, lambda: asyncio.create_task(bot.close()))
        except NotImplementedError:
            pass  # Windows uses Ctrl+C.
        await bot.start(TOKEN)


if __name__ == "__main__":
    logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s | %(message)s")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
