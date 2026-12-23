"""Guild tools with explicit admin opt-in."""

import re
import time
from datetime import timedelta

import discord
from discord import app_commands as app
from discord.ext import commands, tasks

import visuals
from mixer import avatar, picture


async def reply(i, text):
    await i.response.send_message(text, ephemeral=True)


async def complete(i: discord.Interaction, current: str):
    return [
        app.Choice(name=k, value=k)
        for k in i.client.store.commands(i.guild_id, current)
    ]


def can_offer(g, role):
    return (
        not role.is_default()
        and not role.managed
        and not role.permissions.value
        and not any(ch.overwrites_for(role).pair()[0].value for ch in g.channels)
        and role < g.me.top_role
    )


def fill(body, i):
    return (
        body.replace("{user}", i.user.display_name)
        .replace("{server}", i.guild.name)
        .replace("{channel}", i.channel.mention)[:1900]
    )


@app.guild_only()
class Community(commands.Cog):
    cmd = app.Group(name="cmd", description="Custom server commands")
    setup = app.Group(name="setup", description="Configure the server")
    roles = app.Group(name="roles", description="Opt-in roles")
    ticket = app.Group(name="ticket", description="Private support threads")
    remind = app.Group(name="remind", description="Personal DM reminders")

    def __init__(self, bot):
        self.bot = bot
        self.opening = set()

    @cmd.command(
        description="Create or update a custom response using {user}, {channel} or {server}"
    )
    @app.checks.has_permissions(manage_guild=True)
    async def save(
        self,
        interaction: discord.Interaction,
        name: str,
        response: app.Range[str, 1, 1500],
    ):
        name = name.lower()
        if not re.fullmatch("[a-z0-9_-]{1,32}", name) or not response.strip():
            return await reply(
                interaction,
                "Enter a nonempty response and a short name using letters, digits, _ or -.",
            )
        interaction.client.store.sql(
            "INSERT OR REPLACE INTO hub_cmd VALUES(?,?,?)",
            interaction.guild_id,
            name,
            response,
        )
        await reply(interaction, f"Saved. Use /cmd run name:{name}")

    @cmd.command(description="Run a server command")
    @app.autocomplete(name=complete)
    @app.checks.cooldown(3, 10)
    async def run(self, interaction: discord.Interaction, name: str):
        body = interaction.client.store.one(
            "SELECT body FROM hub_cmd WHERE g=? AND name=?",
            interaction.guild_id,
            name.lower(),
        )
        if not body:
            return await reply(interaction, "No matching command. See /cmd list.")
        await interaction.response.send_message(
            fill(body, interaction),
            allowed_mentions=discord.AllowedMentions.none(),
            suppress_embeds=True,
        )

    @cmd.command(name="list", description="Browse server commands, 25 per page")
    async def names(
        self, interaction: discord.Interaction, page: app.Range[int, 1, 100000] = 1
    ):
        db = interaction.client.store
        names = db.commands(interaction.guild_id, "", 25 * (page - 1))
        total = db.one("SELECT COUNT(*) FROM hub_cmd WHERE g=?", interaction.guild_id)
        await reply(
            interaction,
            f"**{total} commands · page {page}**\n"
            + ("  ".join(f"`{k}`" for k in names) or "No entries here."),
        )

    @cmd.command(description="Remove a server command")
    @app.checks.has_permissions(manage_guild=True)
    @app.autocomplete(name=complete)
    async def delete(self, interaction: discord.Interaction, name: str):
        changed = interaction.client.store.sql(
            "DELETE FROM hub_cmd WHERE g=? AND name=?",
            interaction.guild_id,
            name.lower(),
        ).rowcount
        await reply(interaction, "Deleted." if changed else "Unknown command.")

    @setup.command(description="Set a private moderation log. Omit channel to disable")
    @app.checks.has_permissions(manage_guild=True)
    async def logs(
        self, interaction: discord.Interaction, channel: discord.TextChannel = None
    ):
        if channel and (
            channel.permissions_for(interaction.guild.default_role).view_channel
            or not channel.permissions_for(interaction.user).view_channel
            or not channel.permissions_for(interaction.guild.me).send_messages
        ):
            return await reply(
                interaction,
                "Pick a staff channel hidden from @everyone that I can post in.",
            )
        interaction.client.store.set(
            interaction.guild_id, "log", channel.id if channel else None
        )
        await reply(interaction, "Staff log updated. Review who has access to it.")

    @setup.command(
        description="Enable or pause activity levels. No message text is saved"
    )
    @app.checks.has_permissions(manage_guild=True)
    async def levels(self, interaction: discord.Interaction, enabled: bool):
        interaction.client.store.set(interaction.guild_id, "xp", int(enabled))
        await reply(interaction, "Levels enabled." if enabled else "Levels paused.")

    @setup.command(description="Show configured features and counts")
    @app.checks.has_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction):
        db, g = interaction.client.store, interaction.guild_id
        log = db.get(g, "log")
        roles = db.one("SELECT COUNT(*) FROM hub_roles WHERE g=?", g)
        tickets = db.one("SELECT COUNT(*) FROM hub_tickets WHERE g=?", g)
        await reply(
            interaction,
            f"**Settings**\nLevels · {'on' if db.get(g, 'xp') else 'off'}\nStaff log · {f'<#{log}>' if log else 'off'}\nSelf-roles · {roles}\nOpen tickets · {tickets}",
        )

    @commands.Cog.listener()
    async def on_message(self, message):
        if (
            not message.guild
            or message.author.bot
            or message.webhook_id
            or not isinstance(message.channel, discord.TextChannel)
        ):
            return
        g = message.guild
        if (
            self.bot.store.get(g.id, "xp")
            and message.channel.permissions_for(g.default_role).view_channel
        ):
            self.bot.store.earn(g.id, message.author.id, int(time.time()))

    @app.command(description="See a server level and progress card")
    @app.checks.cooldown(2, 6)
    async def rank(
        self, interaction: discord.Interaction, member: discord.Member = None
    ):
        db, g = interaction.client.store, interaction.guild_id
        if not db.get(g, "xp"):
            return await reply(
                interaction, "Levels are off. A manager can enable /setup levels."
            )
        u = member or interaction.user
        xp = db.one("SELECT xp FROM hub_xp WHERE g=? AND u=?", g, u.id) or 0
        place = 1 + db.one("SELECT COUNT(*) FROM hub_xp WHERE g=? AND xp>?", g, xp)
        await interaction.response.defer(thinking=True)
        card = await picture(
            visuals.rank,
            u.display_name,
            await avatar(u),
            xp,
            place,
            description=f"Rank {place}, {xp} XP",
        )
        await interaction.edit_original_response(attachments=[card])

    @app.command(description="Show the top ten activity scores")
    async def leaderboard(self, interaction: discord.Interaction):
        db, g = interaction.client.store, interaction.guild_id
        if not db.get(g, "xp"):
            return await reply(interaction, "Levels are off.")
        rows = db.sql(
            "SELECT u,xp FROM hub_xp WHERE g=? ORDER BY xp DESC,u LIMIT 10", g
        )
        await interaction.response.send_message(
            "\n".join(
                f"**{n}.** <@{u}> · {xp:,} XP" for n, (u, xp) in enumerate(rows, 1)
            )
            or "No scores yet."
        )

    @roles.command(
        description="Make a permission-free role available or withdraw it. Review channel overrides first"
    )
    @app.checks.has_permissions(manage_roles=True, manage_guild=True)
    async def offer(
        self, interaction: discord.Interaction, role: discord.Role, enabled: bool
    ):
        g = interaction.guild
        if enabled and (
            not can_offer(g, role)
            or (g.owner_id != interaction.user.id and role >= interaction.user.top_role)
        ):
            return await reply(
                interaction,
                "Use an ordinary role with zero permissions and no channel grants below both staff and bot roles.",
            )
        db = interaction.client.store
        if enabled:
            db.sql("INSERT OR IGNORE INTO hub_roles VALUES(?,?)", g.id, role.id)
        else:
            db.sql("DELETE FROM hub_roles WHERE g=? AND r=?", g.id, role.id)
        await reply(
            interaction, "Role menu updated. Existing assignments stay unchanged."
        )

    @roles.command(name="list", description="List the self-service roles")
    async def available(self, interaction: discord.Interaction):
        roles = interaction.client.store.sql(
            "SELECT r FROM hub_roles WHERE g=?", interaction.guild_id
        )
        await reply(
            interaction,
            ", ".join(f"<@&{r}>" for (r,) in roles if interaction.guild.get_role(r))[
                :1900
            ]
            or "No roles available.",
        )

    @roles.command(description="Join or leave a role offered by this server")
    @app.checks.bot_has_permissions(manage_roles=True)
    @app.checks.cooldown(3, 10)
    async def toggle(self, interaction: discord.Interaction, role: discord.Role):
        if not can_offer(interaction.guild, role) or not interaction.client.store.one(
            "SELECT 1 FROM hub_roles WHERE g=? AND r=?", interaction.guild_id, role.id
        ):
            return await reply(
                interaction, "This role is unavailable. Try /roles list."
            )
        u = interaction.user
        remove = role in u.roles
        await (u.remove_roles if remove else u.add_roles)(
            role, reason="Self-service role"
        )
        await reply(interaction, "Role removed." if remove else "Role added.")

    @ticket.command(
        description="Open a private thread with staff who manage threads here"
    )
    @app.checks.bot_has_permissions(
        create_private_threads=True, send_messages_in_threads=True, manage_threads=True
    )
    @app.checks.cooldown(1, 30)
    async def open(
        self, interaction: discord.Interaction, subject: app.Range[str, 1, 100]
    ):
        i = interaction
        if (
            not isinstance(i.channel, discord.TextChannel)
            or i.channel.is_news()
            or not i.permissions.send_messages_in_threads
        ):
            return await reply(
                i, "Use a regular text channel where you can write in threads."
            )
        key = (i.guild_id, i.user.id)
        db = i.client.store
        if key in self.opening:
            return await reply(i, "Already opening a ticket.")
        self.opening.add(key)
        try:
            await i.response.defer(ephemeral=True, thinking=True)
            old = db.one("SELECT thread FROM hub_tickets WHERE g=? AND u=?", *key)
            if old:
                try:
                    thread = await self.bot.fetch_channel(old)
                except discord.NotFound:
                    pass
                else:
                    if not thread.archived:
                        return await i.followup.send(
                            f"You already have <#{old}>.", ephemeral=True
                        )
            thread = await i.channel.create_thread(
                name=f"support-{i.user.id}",
                type=discord.ChannelType.private_thread,
                invitable=False,
            )
            try:
                await thread.add_user(i.user)
                await thread.send(
                    f"**Support request** · {i.user.mention}\n{subject}\nStaff with Manage Threads can see this. Use /ticket close to finish."
                )
                db.sql(
                    "INSERT OR REPLACE INTO hub_tickets VALUES(?,?,?)", *key, thread.id
                )
            except Exception:
                await thread.edit(archived=True, locked=True)
                raise
            await i.followup.send(f"Opened {thread.mention}.", ephemeral=True)
        finally:
            self.opening.discard(key)

    @ticket.command(description="Archive your support thread or close one as staff")
    async def close(self, interaction: discord.Interaction):
        i = interaction
        db = i.client.store
        owner = db.one(
            "SELECT u FROM hub_tickets WHERE g=? AND thread=?", i.guild_id, i.channel_id
        )
        if not owner or (i.user.id != owner and not i.permissions.manage_threads):
            return await reply(i, "Use this in your own open support thread.")
        await reply(i, "Archiving this thread.")
        await i.channel.edit(locked=True, archived=True)
        db.sql("DELETE FROM hub_tickets WHERE thread=?", i.channel_id)

    @ticket.command(
        name="list", description="List up to 20 open support threads in this channel"
    )
    @app.checks.has_permissions(manage_threads=True)
    async def tickets(self, interaction: discord.Interaction):
        ids = {t.id for t in getattr(interaction.channel, "threads", [])}
        rows = interaction.client.store.sql(
            "SELECT thread FROM hub_tickets WHERE g=?", interaction.guild_id
        )
        await reply(
            interaction,
            "\n".join([f"<#{t}>" for (t,) in rows if t in ids][:20])
            or "No active tickets in this channel.",
        )

    @app.command(
        description="Create a native Discord poll with 2–10 comma-separated answers"
    )
    @app.checks.cooldown(1, 20)
    @app.checks.has_permissions(send_polls=True)
    @app.checks.bot_has_permissions(send_polls=True)
    async def poll(
        self,
        interaction: discord.Interaction,
        question: app.Range[str, 1, 250],
        answers: app.Range[str, 3, 600],
        hours: app.Range[int, 1, 168] = 24,
        multiple: bool = False,
    ):
        values = list(dict.fromkeys(x.strip() for x in answers.split(",") if x.strip()))
        if (
            not question.strip()
            or not 2 <= len(values) <= 10
            or max(map(len, values)) > 55
        ):
            return await reply(
                interaction,
                "Enter a question and 2–10 different choices, each up to 55 characters.",
            )
        poll = discord.Poll(
            question=question, duration=timedelta(hours=hours), multiple=multiple
        )
        for value in values:
            poll.add_answer(text=value)
        await interaction.response.send_message(poll=poll)

    @remind.command(description="Schedule a DM in 1 minute to 30 days")
    @app.checks.cooldown(3, 60)
    async def add(
        self,
        interaction: discord.Interaction,
        minutes: app.Range[int, 1, 43200],
        text: app.Range[str, 1, 500],
    ):
        db, u = interaction.client.store, interaction.user.id
        if db.one("SELECT COUNT(*) FROM hub_reminders WHERE u=?", u) >= 20:
            return await reply(interaction, "You have 20 pending reminders.")
        due = int(time.time()) + minutes * 60
        n = db.sql(
            "INSERT INTO hub_reminders VALUES(NULL,?,?,?)", u, due, text
        ).lastrowid
        await reply(interaction, f"Reminder #{n} due <t:{due}:R>. Keep DMs open.")

    @remind.command(name="list", description="View your scheduled DMs")
    async def pending(self, interaction: discord.Interaction):
        rows = interaction.client.store.sql(
            "SELECT id,due,body FROM hub_reminders WHERE u=? ORDER BY due",
            interaction.user.id,
        )
        await reply(
            interaction,
            "\n".join(f"#{n} <t:{t}:R> {body[:55]}" for n, t, body in rows)
            or "No reminders.",
        )

    @remind.command(description="Cancel one of your scheduled reminders")
    async def cancel(self, interaction: discord.Interaction, number: int):
        result = interaction.client.store.sql(
            "DELETE FROM hub_reminders WHERE id=? AND u=?", number, interaction.user.id
        )
        await reply(
            interaction, "Cancelled." if result.rowcount else "Reminder not found."
        )

    @tasks.loop(seconds=15)
    async def deliver(self):
        db = self.bot.store
        for n, u, body in list(
            db.sql(
                "SELECT id,u,body FROM hub_reminders WHERE due<=? ORDER BY due LIMIT 20",
                int(time.time()),
            )
        ):
            try:
                user = self.bot.get_user(u) or await self.bot.fetch_user(u)
                if not db.one("SELECT 1 FROM hub_reminders WHERE id=?", n):
                    continue
                await user.send(f"Reminder #{n} · {body}", suppress_embeds=True)
            except (discord.Forbidden, discord.NotFound):
                pass
            except (TimeoutError, discord.HTTPException):
                continue
            db.sql("DELETE FROM hub_reminders WHERE id=?", n)

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.deliver.is_running():
            self.deliver.start()

    async def cog_unload(self):
        self.deliver.cancel()
