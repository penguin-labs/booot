"""Prefix dispatch uses the bot mention or !, with one cooldown across all aliases."""

import logging
from datetime import timedelta
from types import SimpleNamespace

import discord
from discord.ext import commands

from community import fill
from library import STYLES
from mixer import avatar, picture
from moderation import can_target
from posters import render
from shortcuts import PAIRS, TIME, calculate
from tools_ui import Guide, guide_file, profile_file, server_file

BASE = {
    "help",
    "server",
    "profile",
    "avatar",
    "ping",
    "commands",
    "cmd",
    "rank",
    "meme",
    "warn",
    "timeout",
    "zones",
    "units",
    "convert",
}
BUILTINS = BASE | set(STYLES) | set(TIME) | set(PAIRS)
log = logging.getLogger(__name__)


class Prefixes:
    def __init__(self, bot):
        self.bot = bot
        self.cooldown = commands.CooldownMapping.from_cooldown(
            4, 10, commands.BucketType.member
        )

    async def handle(self, m):
        if not m.guild or m.author.bot or m.webhook_id or not m.content:
            return
        prefixes = commands.when_mentioned_or("!")(self.bot, m)
        prefix = next((p for p in prefixes if m.content.startswith(p)), None)
        if not prefix:
            return
        parts = m.content[len(prefix) :].strip().split(maxsplit=1)
        if not parts:
            return
        key = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if self.cooldown.update_rate_limit(m):
            return
        try:
            await self.dispatch(m, key, arg)
        except discord.Forbidden:
            try:
                await m.channel.send("Missing a Discord permission for this action.")
            except discord.HTTPException:
                pass
        except discord.HTTPException:
            log.exception("Prefix delivery failed")

    async def dispatch(self, m, key, arg):
        db = self.bot.store
        g = m.guild
        send = m.channel.send
        user = next(
            (
                member
                for member in m.mentions
                if isinstance(member, discord.Member) and member.id != self.bot.user.id
            ),
            m.author,
        )
        if key in TIME or key in PAIRS or key in {"zones", "units", "convert"}:
            return await send(calculate(key, arg))
        if key == "help":
            return await send(
                file=await guide_file("Get started"), view=Guide(m.author.id)
            )
        if key == "server":
            return await send(file=await server_file(g))
        if key == "profile":
            return await send(file=await profile_file(user))
        if key == "avatar":
            return await send(str(user.display_avatar.with_size(1024)))
        if key == "ping":
            return await send(f"Gateway · {self.bot.latency * 1000:.0f} ms")
        if key == "commands":
            names = db.commands(g.id, arg)
            return await send(
                " · ".join("!" + name for name in names)
                or "No matching server commands. Try /cmd list."
            )
        if key == "rank":
            if not db.get(g.id, "xp"):
                return await send("Levels are off.")
            xp = db.one("SELECT xp FROM hub_xp WHERE g=? AND u=?", g.id, user.id) or 0
            rank = 1 + db.one(
                "SELECT COUNT(*) FROM hub_xp WHERE g=? AND xp>?", g.id, xp
            )
            import visuals

            return await send(
                file=await picture(
                    visuals.rank,
                    user.display_name,
                    await avatar(user),
                    xp,
                    rank,
                    description=f"Rank {rank} · {xp} XP",
                )
            )
        if key in STYLES or key == "meme":
            if key == "meme" and not arg:
                return await send("Example · !meme When school ends")
            if key == "meme":
                user = m.author
            return await send(
                file=await picture(
                    render,
                    key,
                    user.display_name,
                    await avatar(user),
                    arg[:100],
                    description=f"{key} · {user.display_name}",
                )
            )
        if key in {"warn", "timeout"}:
            if (
                not m.author.guild_permissions.moderate_members
                or not m.channel.permissions_for(m.author).moderate_members
            ):
                return await send("Moderate Members permission required.")
            tokens = arg.split(maxsplit=2 if key == "timeout" else 1)
            if (
                len(tokens) != (3 if key == "timeout" else 2)
                or tokens[0] not in (f"<@{user.id}>", f"<@!{user.id}>")
                or not can_target(g, m.author, user)
            ):
                return await send(
                    f"Use !{key} @member "
                    + ("minutes " if key == "timeout" else "")
                    + "reason. Check role order."
                )
            reason = tokens[-1][:350]
            action = "warn"
            if key == "timeout":
                if (
                    not tokens[1].isascii()
                    or not tokens[1].isdigit()
                    or not 1 <= int(tokens[1]) <= 40320
                ):
                    return await send("Use a duration from 1 to 40320 minutes.")
                action = f"Timeout {tokens[1]} min"
                await user.timeout(
                    timedelta(minutes=int(tokens[1])),
                    reason=f"{m.author.id} • {reason}",
                )
            else:
                try:
                    await user.send(f"Warning in {g.name}: {reason}")
                except discord.HTTPException:
                    action = "Warn (DM failed)"
            num = db.case(g.id, user.id, m.author.id, action, reason)
            await send(f"Case #{num} · {action} · {user.id}")
            channel = g.get_channel(db.get(g.id, "log"))
            if channel and not channel.permissions_for(g.default_role).view_channel:
                await channel.send(
                    f"#{num} · {action} · staff {m.author.id} · member {user.id}\n{reason}"
                )
            return
        name = arg.lower() if key == "cmd" else key
        body = db.one("SELECT body FROM hub_cmd WHERE g=? AND name=?", g.id, name)
        if body:
            ctx = SimpleNamespace(user=m.author, guild=g, channel=m.channel)
            await send(
                fill(body, ctx),
                suppress_embeds=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )
