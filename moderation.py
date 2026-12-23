"""Permission-checked server moderation with a private case history."""

from datetime import timedelta

import discord
from discord import app_commands as app
from discord.ext import commands

import visuals
from mixer import picture


def can_target(guild, actor, member):
    return (
        member.id not in (actor.id, guild.owner_id, guild.me.id)
        and (guild.owner_id == actor.id or actor.top_role > member.top_role)
        and guild.me.top_role > member.top_role
    )


async def record(i, action, target, reason):
    db = i.client.store
    num = db.case(i.guild_id, target.id, i.user.id, action, reason)
    text = f"Case #{num} · {action} · {target.id}\n{reason}"
    channel = i.guild.get_channel(db.get(i.guild_id, "log"))
    if channel and not channel.permissions_for(i.guild.default_role).view_channel:
        try:
            await channel.send(f"Staff {i.user.id} · {text}")
        except discord.HTTPException:
            text += "\nCould not send the staff log."
    try:
        card = await picture(
            visuals.receipt,
            num,
            action,
            i.user.display_name,
            target.display_name,
            reason,
            description=text,
        )
        await i.followup.send(text, file=card, ephemeral=True)
    except discord.HTTPException:
        await i.followup.send(text, ephemeral=True)


async def apply(i, member, reason, action, minutes=0):
    if not can_target(i.guild, i.user, member):
        return await i.response.send_message(
            "Check your role and mine. Both must be above the target.", ephemeral=True
        )
    await i.response.defer(ephemeral=True, thinking=True)
    audit = f"{i.user.id} • {reason}"
    if action == "timeout":
        await member.timeout(timedelta(minutes=minutes), reason=audit)
        action = f"Timeout {minutes} min"
    elif action == "restore":
        await member.timeout(None, reason=audit)
    elif action == "kick":
        await member.kick(reason=audit)
    elif action == "ban":
        await member.ban(reason=audit, delete_message_seconds=0)
    elif action == "warn":
        try:
            await member.send(f"Warning in {i.guild.name}: {reason}")
        except discord.HTTPException:
            action = "Warn (DM failed)"
    await record(i, action, member, reason)


@app.guild_only()
class Moderation(
    commands.GroupCog,
    group_name="mod",
    group_description="Staff actions and case history",
):
    @app.command(description="Warn a member by DM and record the result")
    @app.checks.has_permissions(moderate_members=True)
    async def warn(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app.Range[str, 1, 350],
    ):
        await apply(interaction, member, reason, "warn")

    @app.command(description="Add a private staff note to a member history")
    @app.checks.has_permissions(moderate_members=True)
    async def note(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app.Range[str, 1, 350],
    ):
        await apply(interaction, member, reason, "note")

    @app.command(description="Temporarily silence a member for up to 28 days")
    @app.checks.has_permissions(moderate_members=True)
    @app.checks.bot_has_permissions(moderate_members=True)
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: app.Range[int, 1, 40320],
        reason: app.Range[str, 1, 350],
    ):
        await apply(interaction, member, reason, "timeout", minutes)

    @app.command(description="End a timeout")
    @app.checks.has_permissions(moderate_members=True)
    @app.checks.bot_has_permissions(moderate_members=True)
    async def restore(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app.Range[str, 1, 350],
    ):
        await apply(interaction, member, reason, "restore")

    @app.command(description="Remove a member from the server")
    @app.checks.has_permissions(kick_members=True)
    @app.checks.bot_has_permissions(kick_members=True)
    async def kick(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app.Range[str, 1, 350],
        confirm: bool,
    ):
        if not confirm:
            return await interaction.response.send_message("Cancelled.", ephemeral=True)
        await apply(interaction, member, reason, "kick")

    @app.command(description="Ban a member without deleting message history")
    @app.checks.has_permissions(ban_members=True)
    @app.checks.bot_has_permissions(ban_members=True)
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app.Range[str, 1, 350],
        confirm: bool,
    ):
        if not confirm:
            return await interaction.response.send_message("Cancelled.", ephemeral=True)
        await apply(interaction, member, reason, "ban")

    @app.command(description="Lift a ban by Discord user ID")
    @app.checks.has_permissions(ban_members=True)
    @app.checks.bot_has_permissions(ban_members=True)
    async def unban(
        self,
        interaction: discord.Interaction,
        user_id: str,
        reason: app.Range[str, 1, 350],
    ):
        if (
            not user_id.isascii()
            or not user_id.isdigit()
            or not 15 <= len(user_id) <= 19
        ):
            return await interaction.response.send_message(
                "Enter a Discord user ID.", ephemeral=True
            )
        await interaction.response.defer(ephemeral=True, thinking=True)
        user = (await interaction.guild.fetch_ban(discord.Object(id=int(user_id)))).user
        await interaction.guild.unban(user, reason=f"{interaction.user.id} • {reason}")
        await record(interaction, "unban", user, reason)

    @app.command(description="Show five recent cases per page")
    @app.checks.has_permissions(moderate_members=True)
    async def history(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        page: app.Range[int, 1, 10000] = 1,
    ):
        rows = interaction.client.store.sql(
            "SELECT id,action,actor,stamp,reason FROM hub_cases WHERE g=? AND target=? ORDER BY id DESC LIMIT 5 OFFSET ?",
            interaction.guild_id,
            member.id,
            5 * (page - 1),
        )
        await interaction.response.send_message(
            "\n".join(
                f"#{n} {a} · <@{u}> · <t:{t}:d>\n{r[:245]}" for n, a, u, t, r in rows
            )
            or "No cases here.",
            ephemeral=True,
        )

    @app.command(description="Look up a staff case by number")
    @app.checks.has_permissions(moderate_members=True)
    async def case(self, interaction: discord.Interaction, number: int):
        row = interaction.client.store.sql(
            "SELECT action,target,actor,stamp,reason FROM hub_cases WHERE g=? AND id=?",
            interaction.guild_id,
            number,
        ).fetchone()
        if not row:
            return await interaction.response.send_message(
                "Case not found.", ephemeral=True
            )
        a, m, u, t, r = row
        await interaction.response.send_message(
            f"#{number} {a} · <@{m}> · staff <@{u}> · <t:{t}>\n{r}", ephemeral=True
        )

    @app.command(description="Set channel slowmode in seconds, zero to disable")
    @app.checks.has_permissions(manage_channels=True)
    @app.checks.bot_has_permissions(manage_channels=True)
    async def slowmode(
        self, interaction: discord.Interaction, seconds: app.Range[int, 0, 21600]
    ):
        if not isinstance(interaction.channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Use a server text channel.", ephemeral=True
            )
        await interaction.channel.edit(
            slowmode_delay=seconds, reason=f"Requested by {interaction.user.id}"
        )
        await interaction.response.send_message(
            f"Slowmode set to {seconds}s.", ephemeral=True
        )

    @app.command(description="Delete recent unpinned messages in this channel")
    @app.checks.has_permissions(manage_messages=True, read_message_history=True)
    @app.checks.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def purge(
        self,
        interaction: discord.Interaction,
        count: app.Range[int, 1, 100],
        confirm: bool,
    ):
        if not confirm or not isinstance(interaction.channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Cancelled. Confirm in a text channel.", ephemeral=True
            )
        await interaction.response.defer(ephemeral=True, thinking=True)
        cutoff = discord.utils.utcnow() - timedelta(days=13)
        removed = await interaction.channel.purge(
            limit=count,
            check=lambda m: not m.pinned and m.created_at > cutoff,
            reason=f"Requested by {interaction.user.id}",
        )
        await interaction.followup.send(
            f"Deleted {len(removed)} recent messages. Skipped pins and messages over 13 days old.",
            ephemeral=True,
        )
