"""Entertainment commands and short-lived, owner-controlled Discord views."""

import asyncio
import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

import canvas
import posters
from library import CARDS, FILTERS, STYLES

log = logging.getLogger(__name__)

slots = asyncio.Semaphore(2)
limit = app_commands.checks.cooldown


async def avatar(user):
    try:
        asset = user.display_avatar.with_size(512).with_format("png")
        return await asyncio.wait_for(asset.read(), timeout=6)
    except (TimeoutError, discord.HTTPException):
        return None


async def picture(fn, *args, description):
    async with slots:
        buf = await asyncio.to_thread(canvas.encode, fn, *args)
    return discord.File(buf, filename="booot.png", description=description[:1024])


class Panel(discord.ui.View):
    def __init__(self, owner):
        super().__init__(timeout=120)
        self.owner = owner
        self.message = None
        self.next_click = 0.0

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner:
            await interaction.response.send_message(
                "Open your own panel with the slash command.", ephemeral=True
            )
            return False
        if self.is_finished() or time.monotonic() < self.next_click:
            await interaction.response.send_message(
                "Please wait a moment.", ephemeral=True
            )
            return False
        self.next_click = time.monotonic() + 1.5
        return True

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except discord.HTTPException:
                pass

    async def on_error(self, interaction, error, item):
        log.error("Studio interaction failed", exc_info=error)
        send = (
            interaction.followup.send
            if interaction.response.is_done()
            else interaction.response.send_message
        )
        await send("Could not update the image. Try a fresh command.", ephemeral=True)

    async def publish(self, interaction, file):
        self.message = await interaction.edit_original_response(
            attachments=[file], view=self
        )


class StylePicker(discord.ui.Select):
    def __init__(self, title, items, row):
        super().__init__(
            placeholder=f"{title}   /   {items[0].title()} – {items[-1].title()}",
            row=row,
            options=[
                discord.SelectOption(label=k.title(), value=k, description=STYLES[k])
                for k in items
            ],
        )

    async def callback(self, interaction):
        await self.view.show(interaction, self.values[0])


class Mixer(Panel):
    def __init__(self, owner, name, data, kind=None):
        super().__init__(owner)
        self.name = name
        self.data = data
        self.kind = kind
        self.busy = False
        self.reroll.disabled = kind not in CARDS and kind not in (
            "pixel",
            "glitch",
            "blocks",
            "rain",
            "snow",
        )

        for row, (title, items) in enumerate(
            [
                ("Cards A", list(CARDS)[:20]),
                ("Cards B", list(CARDS)[20:]),
                ("Effects A", list(FILTERS)[:16]),
                ("Effects B", list(FILTERS)[16:]),
            ]
        ):
            self.add_item(StylePicker(title, items, row))

    async def show(self, interaction, kind):
        if self.busy:
            return await interaction.response.send_message(
                "Still rendering your last pick.", ephemeral=True
            )
        self.busy = True
        try:
            if not interaction.response.is_done():
                await interaction.response.defer()
            if kind:
                file = await picture(
                    posters.render,
                    kind,
                    self.name,
                    self.data,
                    description=f"{kind} • {self.name}",
                )
            else:
                file = await picture(
                    posters.menu,
                    description="Pick a style below or try /meme, /duel, /puzzle and /hunt.",
                )
            self.kind = kind
            self.reroll.disabled = kind not in CARDS and kind not in (
                "pixel",
                "glitch",
                "blocks",
                "rain",
                "snow",
            )
            await self.publish(interaction, file)
        finally:
            self.busy = False

    @discord.ui.button(
        row=4, label="Remix", style=discord.ButtonStyle.primary, emoji="🔄"
    )
    async def reroll(self, interaction, button):
        await self.show(interaction, self.kind)

    @discord.ui.button(
        row=4, label="Surprise me", style=discord.ButtonStyle.success, emoji="✨"
    )
    async def surprise(self, interaction, button):
        await self.show(
            interaction, random.choice([k for k in STYLES if k != self.kind])
        )

    @discord.ui.button(row=4, label="Home")
    async def home(self, interaction, button):
        await self.show(interaction, None)


async def start(interaction, member, kind=None):
    await interaction.response.defer(thinking=True)
    user = member or interaction.user
    panel = Mixer(interaction.user.id, user.display_name, await avatar(user), kind)
    await panel.show(interaction, kind)


def shortcut(kind, description):
    @app_commands.command(name=kind, description=description)
    @app_commands.describe(member="Choose a server member or leave blank for yourself")
    @limit(2, 8)
    async def command(interaction: discord.Interaction, member: discord.Member = None):
        await start(interaction, member, kind)

    return command


class Reflex(Panel):
    def __init__(self, owner):
        super().__init__(owner)
        self.go = None
        self.lock = asyncio.Lock()

    async def play(self, interaction):
        await interaction.response.send_message(
            "Wait for green. An early tap ends the round!", view=self
        )
        self.message = await interaction.original_response()
        await asyncio.sleep(random.uniform(2, 6))
        async with self.lock:
            if self.is_finished():
                return
            self.tap.label = "GO!"
            self.tap.style = discord.ButtonStyle.success
            self.go = time.monotonic()
            await self.message.edit(content="**GO!** Tap now!", view=self)

    @discord.ui.button(label="Wait...", style=discord.ButtonStyle.danger)
    async def tap(self, interaction, button):
        now = time.monotonic()
        async with self.lock:
            if self.is_finished():
                return await interaction.response.defer()
            self.stop()
            result = "Too soon! Try /reflex again."
            if self.go and now >= self.go:
                result = f"**{round((now - self.go) * 1000)} ms** including Discord latency. Play again with /reflex."
            await interaction.response.edit_message(content=result, view=None)


class Studio(commands.Cog):
    @app_commands.command(description="Browse the interactive image studio")
    @limit(2, 8)
    async def studio(
        self, interaction: discord.Interaction, member: discord.Member = None
    ):
        await start(interaction, member)

    @app_commands.command(description="Caption an avatar and make a meme")
    @limit(2, 8)
    async def meme(
        self,
        interaction: discord.Interaction,
        caption: app_commands.Range[str, 1, 100],
        member: discord.Member = None,
    ):
        if not caption.strip():
            return await interaction.response.send_message(
                "Enter a caption first.", ephemeral=True
            )
        await interaction.response.defer(thinking=True)
        user = member or interaction.user
        file = await picture(
            posters.render,
            "meme",
            user.display_name,
            await avatar(user),
            caption,
            description=caption,
        )
        await interaction.edit_original_response(attachments=[file])

    @app_commands.command(description="Challenge a friend to a random silly contest")
    @limit(2, 8)
    async def duel(self, interaction: discord.Interaction, member: discord.Member):
        if member.id == interaction.user.id:
            return await interaction.response.send_message(
                "Pick someone else to compete against.", ephemeral=True
            )
        await interaction.response.defer(thinking=True)
        me = interaction.user
        a, b = await asyncio.gather(avatar(me), avatar(member))
        file = await picture(
            canvas.duel,
            (me.display_name, a),
            (member.display_name, b),
            description=f"{me.display_name} vs {member.display_name}",
        )
        await interaction.edit_original_response(attachments=[file])

    @app_commands.command(description="Tap when the button turns green")
    @limit(1, 8)
    async def reflex(self, interaction: discord.Interaction):
        await Reflex(interaction.user.id).play(interaction)

    @app_commands.command(
        description="Pick a random option from a comma-separated list"
    )
    @limit(2, 8)
    async def choose(
        self, interaction: discord.Interaction, options: app_commands.Range[str, 3, 300]
    ):
        items = [s.strip() for s in options.split(",") if s.strip()]
        if len(items) < 2:
            return await interaction.response.send_message(
                "Try two or more choices like pizza, dosa, noodles.", ephemeral=True
            )
        await interaction.response.send_message(
            "🌟 My pick is **"
            + discord.utils.escape_markdown(random.choice(items))
            + "**"
        )


async def install(bot):
    await bot.add_cog(Studio())
    for kind, description in STYLES.items():
        bot.tree.add_command(shortcut(kind, description))
