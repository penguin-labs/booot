"""Server opt-ins for greeting members and limiting disruptive messages."""

import logging
import time
from collections import deque

import discord
from discord import app_commands as app
from discord.ext import commands

import visuals
from mixer import avatar, picture

log = logging.getLogger(__name__)


class Flood:
    def __init__(self):
        self.buckets = {}

    def hit(self, key, now):
        q = self.buckets.setdefault(key, deque(maxlen=6))
        q.append(now)
        if len(self.buckets) > 10000:
            self.buckets = {k: v for k, v in self.buckets.items() if now - v[-1] < 5}
        return len(q) == 6 and now - q[0] < 5


class Automation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.flood = Flood()

    @app.command(description="Set a welcome card channel, or leave it blank to disable")
    @app.checks.has_permissions(manage_guild=True)
    async def welcome(
        self, interaction: discord.Interaction, channel: discord.TextChannel = None
    ):
        if channel and not self.bot.intents.members:
            return await interaction.response.send_message(
                "Enable Server Members Intent in the Discord Developer Portal and restart the worker first.",
                ephemeral=True,
            )
        if channel:
            perms = channel.permissions_for(interaction.guild.me)
            if not (
                perms.send_messages
                and perms.attach_files
                and channel.permissions_for(interaction.user).send_messages
            ):
                return await interaction.response.send_message(
                    "Choose a channel where you can post and I can attach files.",
                    ephemeral=True,
                )
        self.bot.store.set(
            interaction.guild_id, "greeting", channel.id if channel else None
        )
        await interaction.response.send_message(
            f"Welcoming members in {channel.mention}."
            if channel
            else "Welcome cards disabled.",
            ephemeral=True,
        )

    @app.command(
        description="Set automatic flood and mass-mention deletion in this channel"
    )
    @app.checks.has_permissions(manage_guild=True, manage_messages=True)
    @app.checks.bot_has_permissions(manage_messages=True)
    async def automod(
        self, interaction: discord.Interaction, flood: bool, mass_mentions: bool
    ):
        if not isinstance(interaction.channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Choose a text channel.", ephemeral=True
            )
        if mass_mentions and not self.bot.intents.message_content:
            return await interaction.response.send_message(
                "Enable Message Content Intent and restart for mention filtering. Flood controls work independently.",
                ephemeral=True,
            )
        self.bot.store.set(
            interaction.guild_id,
            f"guard:{interaction.channel_id}",
            int(flood) + 2 * int(mass_mentions),
        )
        await interaction.response.send_message(
            f"Flood filter · {flood}\nMass mentions · {mass_mentions}\nThresholds are 6 messages in 5 seconds or 6 distinct users in one message. Staff are exempt.",
            ephemeral=True,
        )

    @commands.Cog.listener()
    async def on_member_join(self, member):
        if member.bot:
            return
        channel = member.guild.get_channel(
            self.bot.store.get(member.guild.id, "greeting")
        )
        if not channel:
            return
        card = await picture(
            visuals.welcome,
            member.display_name,
            await avatar(member),
            member.guild.name,
            description=f"Welcome {member.display_name} to {member.guild.name}",
        )
        try:
            await channel.send(file=card)
        except discord.HTTPException:
            log.warning("Could not post welcome in %s", channel.id)

    @commands.Cog.listener()
    async def on_message(self, m):
        if (
            not m.guild
            or m.author.bot
            or m.webhook_id
            or not isinstance(m.channel, discord.TextChannel)
        ):
            return
        mode = self.bot.store.get(m.guild.id, f"guard:{m.channel.id}")
        if not mode or m.channel.permissions_for(m.author).manage_messages:
            return
        fast = mode & 1 and self.flood.hit(
            (m.channel.id, m.author.id), time.monotonic()
        )
        mass = mode & 2 and len(set(m.raw_mentions)) >= 6
        if not fast and not mass:
            return
        try:
            await m.delete()
        except discord.HTTPException:
            return
        self.bot.store.case(
            m.guild.id,
            m.author.id,
            self.bot.user.id,
            "Auto-delete",
            "Message flood" if fast else "Mass mention",
        )
