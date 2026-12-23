"""Server information and visual guide."""

import re

import discord
from discord import app_commands as app
from discord.ext import commands

import visuals
from mixer import avatar, picture

PAGES = {
    "Get started": [
        ("/server", "Live membership and boosts"),
        ("/profile", "Member ID and dates"),
        ("/setup status", "Manager settings"),
        ("/cmd list", "Custom shortcuts"),
        ("/ticket open", "Get private help"),
        ("/studio", "72 avatar and poster styles"),
    ],
    "Staff": [
        ("/mod warn", "Record and DM a warning"),
        ("/mod timeout", "Pause a member"),
        ("/mod history", "Read staff notes"),
        ("/mod purge", "Clear recent messages"),
        ("/setup logs", "Pick a staff log"),
        ("/roles offer", "Offer a self-role"),
    ],
    "Manage": [
        ("/automod", "Filter floods and mass mentions"),
        ("/welcome", "Set greeting cards"),
        ("/setup levels", "Enable activity points"),
        ("/mod slowmode", "Set the channel timer"),
        ("/ticket list", "See active support threads"),
        ("/mod case", "Look up a case number"),
    ],
    "Community": [
        ("/poll", "Collect votes"),
        ("/roles toggle", "Join or leave a role"),
        ("/rank", "Your XP card"),
        ("/leaderboard", "View top contributors"),
        ("/remind add", "Schedule a private DM"),
        ("/cmd save", "Add a custom response"),
    ],
    "Prefix tools": [
        ("!help", "Open this menu"),
        ("!zones kolkata", "Find timezone shortcuts"),
        ("!convert km mi 10", "Convert distances"),
        ("!commands", "List server shortcuts"),
        ("!profile @member", "Member portrait"),
        ("!wanted @member", "Make a poster"),
    ],
    "Arcade": [
        ("/hunt", "Find the odd symbol"),
        ("/mathdash", "Five rounds of maths"),
        ("/duel", "Challenge a friend"),
        ("/reflex", "Wait for green"),
        ("/puzzle", "Picture riddles"),
        ("/meme", "Caption an avatar"),
    ],
}


async def guide_file(title):
    return await picture(
        visuals.guide,
        title,
        PAGES[title],
        description=" • ".join(f"{a} {b}" for a, b in PAGES[title]),
    )


class Guide(discord.ui.View):
    def __init__(self, user):
        super().__init__(timeout=180)
        self.user = user

    @discord.ui.select(
        placeholder="Explore categories",
        options=[discord.SelectOption(label=k) for k in PAGES],
    )
    async def change(self, i, menu):
        if i.user.id != self.user:
            return await i.response.send_message(
                "Use /help for your own menu.", ephemeral=True
            )
        await i.response.defer()
        await i.edit_original_response(
            attachments=[await guide_file(menu.values[0])], view=self
        )


async def server_file(g):
    return await picture(
        visuals.dashboard,
        g.name,
        g.member_count or 0,
        len(g.channels),
        len(g.roles) - 1,
        g.premium_subscription_count or 0,
        g.created_at.strftime("%d %b %Y"),
        description=f"{g.name} · {g.member_count} members",
    )


async def profile_file(u):
    return await picture(
        visuals.profile,
        u.display_name,
        await avatar(u),
        u.joined_at.strftime("%d %b %Y") if u.joined_at else "Unknown",
        u.created_at.strftime("%d %b %Y"),
        len(u.roles) - 1,
        description=f"Member profile · {u.display_name}",
    )


@app.guild_only()
class Tools(commands.Cog):
    @app.command(description="Open the illustrated command guide")
    @app.checks.cooldown(2, 6)
    async def help(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            file=await guide_file("Get started"),
            view=Guide(interaction.user.id),
            ephemeral=True,
        )

    @app.command(description="Show live server statistics")
    @app.checks.cooldown(2, 6)
    async def server(self, interaction: discord.Interaction):
        await interaction.response.defer(thinking=True)
        await interaction.edit_original_response(
            attachments=[await server_file(interaction.guild)]
        )

    @app.command(description="Create a member ID card")
    @app.checks.cooldown(2, 6)
    async def profile(
        self, interaction: discord.Interaction, member: discord.Member = None
    ):
        await interaction.response.defer(thinking=True)
        await interaction.edit_original_response(
            attachments=[await profile_file(member or interaction.user)]
        )

    @app.command(description="Build five tints and shades from a six-digit hex colour")
    @app.checks.cooldown(2, 6)
    async def color(self, interaction: discord.Interaction, hex_code: str):
        if not re.fullmatch("#?[0-9a-fA-F]{6}", hex_code):
            return await interaction.response.send_message(
                "Example · #BA86FA", ephemeral=True
            )
        rgb = tuple(bytes.fromhex(hex_code.lstrip("#")))
        await interaction.response.send_message(
            file=await picture(
                visuals.palette, rgb, description=f"Shades of {hex_code}"
            )
        )

    @app.command(description="Check Discord gateway latency")
    async def ping(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"Gateway · {interaction.client.latency * 1000:.0f} ms", ephemeral=True
        )

    @app.command(description="Get the full-size display avatar link")
    async def avatar(
        self, interaction: discord.Interaction, member: discord.Member = None
    ):
        await interaction.response.send_message(
            str((member or interaction.user).display_avatar.with_size(1024))
        )
