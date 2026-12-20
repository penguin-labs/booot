"""Admin slash commands and the interactive /config panel (embeds, buttons, dropdowns, modals)."""
from __future__ import annotations

import functools
import logging
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from config import ACTIONS, CAPTCHA_TYPES, LEVELS, THEMES
from database import Database
from verification import StartView, Verification, admin_only

log = logging.getLogger("verify.admin")

DIFFICULTY_INFO = {
    "easy": "Short, forgiving challenges.",
    "medium": "Balanced — good default for most servers.",
    "hard": "Bigger grids, longer sequences, subtler differences.",
    "adaptive": "New accounts (<7 days) start hard, then each correct stage raises and each mistake lowers the level.",
}


def role_problem(guild: discord.Guild, role: discord.Role) -> str | None:
    if role.is_default():
        return "❌ `@everyone` can't be used for verification."
    if role.managed:
        return "❌ That role is managed by an integration and can't be assigned."
    if not guild.me.guild_permissions.manage_roles:
        return "❌ I need the **Manage Roles** permission first."
    if role >= guild.me.top_role:
        return f"❌ {role.mention} is above my highest role. Drag my role higher in **Server Settings → Roles**."
    return None


def _role(guild: discord.Guild, rid: int | None) -> str:
    r = guild.get_role(rid) if rid else None
    return r.mention if r else "*not set*"


def _chan(guild: discord.Guild, cid: int | None) -> str:
    c = guild.get_channel(cid) if cid else None
    return c.mention if c else "*not set*"


def flow_text(cfg: dict) -> str:
    if cfg["flow_mode"] == "custom" and any(t in CAPTCHA_TYPES for t in cfg["flow"]):
        return " → ".join(CAPTCHA_TYPES[t][0] for t in cfg["flow"] if t in CAPTCHA_TYPES)
    return f"Rotation: {cfg['stages']} random stage(s) from {len(cfg['enabled_types'])} enabled types"


def rules_text(cfg: dict) -> str:
    return (f"• **{cfg['max_attempts']} failed attempts** → {ACTIONS[cfg['fail_action']]}\n"
            f"• **Timeout** ({cfg['timeout']}s per challenge) → {ACTIONS[cfg['timeout_action']]}\n"
            f"• Cooldown length: **{cfg['cooldown'] // 60} min**\n"
            "• **Success** → verified role added, unverified role removed\n"
            "• Members are **never banned** automatically.")


def stats_embed(guild: discord.Guild, db: Database) -> discord.Embed:
    st = db.stats(guild.id)
    attempts = st["stage_ok"] + st["failed_attempts"]
    tried = st["completed"] + st["failed_verifications"]
    e = discord.Embed(title=f"📊 Verification statistics — {guild.name}", color=0x5865F2)
    e.add_field(name="✅ Verified members", value=str(st["verified"]))
    e.add_field(name="❌ Failed attempts", value=str(st["failed_attempts"]))
    e.add_field(name="⏱️ Avg completion time", value=f"{st['avg_time']:.1f}s" if st["avg_time"] else "—")
    e.add_field(name="📈 Verification success", value=f"{st['completed'] / tried * 100:.1f}%" if tried else "—")
    e.add_field(name="🎯 Challenge pass rate", value=f"{st['stage_ok'] / attempts * 100:.1f}%" if attempts else "—")
    e.add_field(name="🚫 Failed verifications", value=str(st["failed_verifications"]))
    top = "\n".join(f"{i}. {CAPTCHA_TYPES.get(t, (t,))[0]} — {c}" for i, (t, c) in enumerate(st["top_types"], 1))
    e.add_field(name="🧩 Most used CAPTCHA types", value=top or "No data yet", inline=False)
    return e


async def post_panel(channel: discord.TextChannel, theme: str) -> None:
    th = THEMES[theme]
    e = discord.Embed(title=f"{th['header']}", color=th["color"],
                      description="Press the button below to verify that you're human and unlock the server.\n"
                                  "The challenge is shown **privately** — only you can see it.")
    e.set_footer(text=th["footer"])
    await channel.send(embed=e, view=StartView())


class NumberModal(discord.ui.Modal):
    def __init__(self, panel: ConfigView, key: str, label: str, lo: int, hi: int, current: int, scale: int = 1):
        super().__init__(title=f"Set {label}"[:45])
        self.panel, self.key, self.lo, self.hi, self.scale = panel, key, lo, hi, scale
        self.input = discord.ui.TextInput(label=f"{label} ({lo}-{hi})"[:45], default=str(current), max_length=6)
        self.add_item(self.input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            n = int(self.input.value.strip())
        except ValueError:
            return await interaction.response.send_message("❌ Please enter a whole number.", ephemeral=True)
        if not self.lo <= n <= self.hi:
            return await interaction.response.send_message(f"❌ Enter a number between {self.lo} and {self.hi}.", ephemeral=True)
        self.panel.db.set_config(self.panel.guild.id, **{self.key: n * self.scale})
        await self.panel.refresh(interaction)


class ConfigView(discord.ui.View):
    PAGES = [("general", "General Settings"), ("types", "CAPTCHA Types"), ("difficulty", "Difficulty"),
             ("failure", "Failure Rules"), ("roles", "Roles"), ("themes", "Themes"), ("stats", "Statistics")]

    def __init__(self, cog: Admin, guild: discord.Guild, owner_id: int, page: str = "general") -> None:
        super().__init__(timeout=900)
        self.cog, self.db, self.guild, self.owner_id, self.page = cog, cog.db, guild, owner_id, page
        self.build()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ok = interaction.user.id == self.owner_id and isinstance(interaction.user, discord.Member) \
            and interaction.user.guild_permissions.manage_guild
        if not ok:
            await interaction.response.send_message("🚫 Only the admin who opened this panel can use it.", ephemeral=True)
        return ok

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Config panel error: %s", error, exc_info=error)

    # ---------------------------------------------------------------- layout
    def build(self) -> None:
        self.clear_items()
        for i, (key, label) in enumerate(self.PAGES):
            self._add(discord.ui.Button(label=label, row=i // 5,
                                        style=discord.ButtonStyle.primary if key == self.page else discord.ButtonStyle.secondary),
                      functools.partial(self.goto, key))
        getattr(self, f"page_{self.page}")(self.db.get_config(self.guild.id))

    def _add(self, item: discord.ui.Item, callback) -> discord.ui.Item:
        item.callback = callback
        self.add_item(item)
        return item

    async def refresh(self, interaction: discord.Interaction) -> None:
        self.build()
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def goto(self, page: str, interaction: discord.Interaction) -> None:
        self.page = page
        await self.refresh(interaction)

    def _set(self, **values) -> None:
        self.db.set_config(self.guild.id, **values)

    # ----------------------------------------------------------------- pages
    def page_general(self, cfg: dict) -> None:
        self._add(discord.ui.Button(label="Disable verification" if cfg["enabled"] else "Enable verification", row=2,
                                    style=discord.ButtonStyle.danger if cfg["enabled"] else discord.ButtonStyle.success), self.toggle)
        self._add(discord.ui.Button(label="Max attempts…", row=2), functools.partial(
            self.number, "max_attempts", "Max attempts", 1, 10, cfg["max_attempts"], 1))
        self._add(discord.ui.Button(label="Timeout…", row=2), functools.partial(
            self.number, "timeout", "Timeout (seconds)", 30, 900, cfg["timeout"], 1))
        for row, key, ph in ((3, "fallback_channel", "Fallback verification channel (DMs closed)"),
                             (4, "log_channel", "Log / moderator review channel")):
            sel = discord.ui.ChannelSelect(placeholder=ph, channel_types=[discord.ChannelType.text], row=row)
            self._add(sel, functools.partial(self.channel_picked, key, sel))

    def page_types(self, cfg: dict) -> None:
        opts = [discord.SelectOption(label=lbl, value=k, description=cat, default=k in cfg["enabled_types"])
                for k, (lbl, cat) in CAPTCHA_TYPES.items()]
        sel = discord.ui.Select(placeholder="Enabled CAPTCHA types (rotation pool)", options=opts, min_values=1,
                                max_values=len(opts), row=2)
        self._add(sel, functools.partial(self.types_picked, sel))
        add = discord.ui.Select(placeholder="➕ Add a stage to the custom flow (max 6)", row=3, options=[
            discord.SelectOption(label=lbl, value=k, description=cat) for k, (lbl, cat) in CAPTCHA_TYPES.items()])
        self._add(add, functools.partial(self.flow_add, add))
        custom = cfg["flow_mode"] == "custom"
        self._add(discord.ui.Button(label=f"Mode: {'Custom flow' if custom else 'Rotation'}", row=4,
                                    style=discord.ButtonStyle.success if custom else discord.ButtonStyle.secondary), self.toggle_mode)
        self._add(discord.ui.Button(label=f"Rotation stages: {cfg['stages']}", row=4), self.cycle_stages)
        self._add(discord.ui.Button(label="↩ Remove last", row=4), self.flow_undo)
        self._add(discord.ui.Button(label="🗑 Clear flow", row=4, style=discord.ButtonStyle.danger), self.flow_clear)

    def page_difficulty(self, cfg: dict) -> None:
        sel = discord.ui.Select(placeholder="Difficulty", row=2, options=[
            discord.SelectOption(label=k.title(), value=k, description=v[:100], default=k == cfg["difficulty"])
            for k, v in DIFFICULTY_INFO.items()])
        self._add(sel, functools.partial(self.simple_pick, "difficulty", sel))

    def page_failure(self, cfg: dict) -> None:
        a = discord.ui.Select(placeholder="When max attempts are reached…", row=2, options=[
            discord.SelectOption(label=k.title(), value=k, description=ACTIONS[k][:100], default=k == cfg["fail_action"])
            for k in ("kick", "cooldown", "review", "none")])
        self._add(a, functools.partial(self.simple_pick, "fail_action", a))
        t = discord.ui.Select(placeholder="When time runs out…", row=3, options=[
            discord.SelectOption(label=k.title(), value=k, description=ACTIONS[k][:100], default=k == cfg["timeout_action"])
            for k in ("retry", "kick", "cooldown", "review", "none")])
        self._add(t, functools.partial(self.simple_pick, "timeout_action", t))
        self._add(discord.ui.Button(label="Max attempts…", row=4), functools.partial(
            self.number, "max_attempts", "Max attempts", 1, 10, cfg["max_attempts"], 1))
        self._add(discord.ui.Button(label="Timeout…", row=4), functools.partial(
            self.number, "timeout", "Timeout (seconds)", 30, 900, cfg["timeout"], 1))
        self._add(discord.ui.Button(label="Cooldown…", row=4), functools.partial(
            self.number, "cooldown", "Cooldown (minutes)", 1, 1440, cfg["cooldown"] // 60, 60))

    def page_roles(self, cfg: dict) -> None:
        for row, key, ph in ((2, "verified_role", "Verified role (given after passing)"),
                             (3, "unverified_role", "Unverified role (given on join)")):
            sel = discord.ui.RoleSelect(placeholder=ph, row=row)
            self._add(sel, functools.partial(self.role_picked, key, sel))
        self._add(discord.ui.Button(label="Clear unverified role", row=4), self.clear_unverified)

    def page_themes(self, cfg: dict) -> None:
        sel = discord.ui.Select(placeholder="Verification theme", row=2, options=[
            discord.SelectOption(label=t["label"], value=k, description=t["desc"], default=k == cfg["theme"])
            for k, t in THEMES.items()])
        self._add(sel, functools.partial(self.simple_pick, "theme", sel))
        self._add(discord.ui.Button(label="🧪 Preview with a test CAPTCHA", row=3, style=discord.ButtonStyle.primary),
                  self.preview)

    def page_stats(self, cfg: dict) -> None:
        self._add(discord.ui.Button(label="Refresh", row=2, emoji="🔄"), self.refresh)

    # ------------------------------------------------------------- callbacks
    async def toggle(self, interaction: discord.Interaction) -> None:
        self._set(enabled=int(not self.db.get_config(self.guild.id)["enabled"]))
        await self.refresh(interaction)

    async def number(self, key: str, label: str, lo: int, hi: int, current: int, scale: int,
                     interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(NumberModal(self, key, label, lo, hi, current, scale))

    async def channel_picked(self, key: str, sel: discord.ui.ChannelSelect, interaction: discord.Interaction) -> None:
        channel = self.guild.get_channel(sel.values[0].id)
        self._set(**{key: sel.values[0].id})
        if key == "fallback_channel" and isinstance(channel, discord.TextChannel):
            try:
                await post_panel(channel, self.db.get_config(self.guild.id)["theme"])
            except discord.HTTPException:
                pass  # missing permissions in that channel; the admin will see no panel there
        await self.refresh(interaction)

    async def types_picked(self, sel: discord.ui.Select, interaction: discord.Interaction) -> None:
        self._set(enabled_types=list(sel.values))
        await self.refresh(interaction)

    async def flow_add(self, sel: discord.ui.Select, interaction: discord.Interaction) -> None:
        flow = self.db.get_config(self.guild.id)["flow"]
        if len(flow) < 6:
            flow.append(sel.values[0])
            self._set(flow=flow, flow_mode="custom")
        await self.refresh(interaction)

    async def flow_undo(self, interaction: discord.Interaction) -> None:
        self._set(flow=self.db.get_config(self.guild.id)["flow"][:-1])
        await self.refresh(interaction)

    async def flow_clear(self, interaction: discord.Interaction) -> None:
        self._set(flow=[], flow_mode="rotate")
        await self.refresh(interaction)

    async def toggle_mode(self, interaction: discord.Interaction) -> None:
        cfg = self.db.get_config(self.guild.id)
        self._set(flow_mode="rotate" if cfg["flow_mode"] == "custom" else "custom")
        await self.refresh(interaction)

    async def cycle_stages(self, interaction: discord.Interaction) -> None:
        self._set(stages=self.db.get_config(self.guild.id)["stages"] % 5 + 1)
        await self.refresh(interaction)

    async def simple_pick(self, key: str, sel: discord.ui.Select, interaction: discord.Interaction) -> None:
        self._set(**{key: sel.values[0]})
        await self.refresh(interaction)

    async def role_picked(self, key: str, sel: discord.ui.RoleSelect, interaction: discord.Interaction) -> None:
        role = sel.values[0]
        if problem := role_problem(self.guild, role):
            return await interaction.response.send_message(problem, ephemeral=True)
        self._set(**{key: role.id})
        await self.refresh(interaction)

    async def clear_unverified(self, interaction: discord.Interaction) -> None:
        self._set(unverified_role=None)
        await self.refresh(interaction)

    async def preview(self, interaction: discord.Interaction) -> None:
        verification: Verification = self.cog.bot.get_cog("Verification")  # type: ignore[assignment]
        code, text = await verification.start(interaction.user, interaction=interaction, test=True)  # type: ignore[arg-type]
        if code != "ok":
            await interaction.response.send_message(text, ephemeral=True)

    # ---------------------------------------------------------------- embeds
    def embed(self) -> discord.Embed:
        cfg, g = self.db.get_config(self.guild.id), self.guild
        titles = dict(self.PAGES)
        e = discord.Embed(title=f"⚙️ {titles[self.page]}", color=THEMES[cfg["theme"]]["color"])
        if self.page == "general":
            e.description = "Use the controls below to change settings. Changes apply to **new** sessions."
            e.add_field(name="Status", value="🟢 Enabled" if cfg["enabled"] else "🔴 Disabled")
            e.add_field(name="Max attempts", value=str(cfg["max_attempts"]))
            e.add_field(name="Timeout", value=f"{cfg['timeout']}s")
            e.add_field(name="Verified role", value=_role(g, cfg["verified_role"]))
            e.add_field(name="Unverified role", value=_role(g, cfg["unverified_role"]))
            e.add_field(name="Difficulty / Theme", value=f"{cfg['difficulty'].title()} / {THEMES[cfg['theme']]['label']}")
            e.add_field(name="Fallback channel", value=_chan(g, cfg["fallback_channel"]))
            e.add_field(name="Log / review channel", value=_chan(g, cfg["log_channel"]))
            e.add_field(name="Flow", value=flow_text(cfg), inline=False)
            e.add_field(name="Failure rules", value=rules_text(cfg), inline=False)
        elif self.page == "types":
            groups: dict[str, list[str]] = {}
            for k in cfg["enabled_types"]:
                if k in CAPTCHA_TYPES:
                    groups.setdefault(CAPTCHA_TYPES[k][1], []).append(CAPTCHA_TYPES[k][0])
            e.description = ("**Rotation** picks random enabled types each time (avoiding ones the member saw recently).\n"
                             "**Custom flow** runs exactly the stages you add below, in order.")
            e.add_field(name="Mode", value="Custom flow" if cfg["flow_mode"] == "custom" else "Rotation")
            e.add_field(name="Current flow", value=flow_text(cfg), inline=False)
            for cat, names in groups.items():
                e.add_field(name=f"Enabled — {cat}", value=", ".join(names), inline=False)
        elif self.page == "difficulty":
            e.description = "\n".join(f"{'▶️' if k == cfg['difficulty'] else '▫️'} **{k.title()}** — {v}"
                                      for k, v in DIFFICULTY_INFO.items())
        elif self.page == "failure":
            e.description = rules_text(cfg)
        elif self.page == "roles":
            e.description = ("The bot's highest role must sit **above** both roles in Server Settings → Roles.\n"
                             "Hide your channels from the unverified role's opposite: give *verified* access, "
                             "and deny *@everyone* where needed.")
            e.add_field(name="Verified role", value=_role(g, cfg["verified_role"]))
            e.add_field(name="Unverified role", value=_role(g, cfg["unverified_role"]))
        elif self.page == "themes":
            e.description = "\n".join(f"{'▶️' if k == cfg['theme'] else '▫️'} **{t['label']}** — {t['desc']}"
                                      for k, t in THEMES.items())
        else:
            return stats_embed(g, self.db)
        return e


# ------------------------------------------------------------------ the cog
class ConfirmView(discord.ui.View):
    def __init__(self, owner_id: int) -> None:
        super().__init__(timeout=30)
        self.owner_id, self.confirmed = owner_id, False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    @discord.ui.button(label="Yes, erase all verification data", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.confirmed = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()
        self.stop()


class Admin(commands.Cog):
    def __init__(self, bot) -> None:
        self.bot, self.db = bot, bot.db

    @property
    def verification(self) -> Verification:
        return self.bot.get_cog("Verification")  # type: ignore[return-value]

    @app_commands.command(name="setup", description="Quick start: choose the roles and channels used for verification.")
    @admin_only
    @app_commands.describe(verified_role="Role given after passing", unverified_role="Role given on join (optional)",
                           verification_channel="Fallback channel when DMs are closed (optional)",
                           log_channel="Channel for logs and moderator review (optional)")
    async def setup(self, interaction: discord.Interaction, verified_role: discord.Role,
                    unverified_role: discord.Role | None = None, verification_channel: discord.TextChannel | None = None,
                    log_channel: discord.TextChannel | None = None) -> None:
        g = interaction.guild
        assert g is not None
        for role in (verified_role, unverified_role):
            if role and (problem := role_problem(g, role)):
                return await interaction.response.send_message(problem, ephemeral=True)
        if unverified_role and unverified_role == verified_role:
            return await interaction.response.send_message("❌ The two roles must be different.", ephemeral=True)
        self.db.set_config(g.id, enabled=1, verified_role=verified_role.id,
                           unverified_role=unverified_role.id if unverified_role else None,
                           fallback_channel=verification_channel.id if verification_channel else None,
                           log_channel=log_channel.id if log_channel else None)
        note = ""
        if verification_channel:
            try:
                await post_panel(verification_channel, self.db.get_config(g.id)["theme"])
            except discord.HTTPException:
                note = f"\n⚠️ I couldn't post the panel in {verification_channel.mention} (check my permissions there)."
        await interaction.response.send_message(
            f"✅ Verification is **on**.\n• Verified: {verified_role.mention}\n• Unverified: {_role(g, unverified_role.id if unverified_role else None)}\n"
            f"• Fallback channel: {_chan(g, verification_channel.id if verification_channel else None)}\n"
            f"• Log channel: {_chan(g, log_channel.id if log_channel else None)}{note}\n\n"
            "Next: run `/config` to tune CAPTCHA types, difficulty, themes and failure rules, and `/verification-test` to try it.",
            ephemeral=True)

    @app_commands.command(name="config", description="Open the interactive configuration panel.")
    @admin_only
    async def config(self, interaction: discord.Interaction) -> None:
        view = ConfigView(self, interaction.guild, interaction.user.id)  # type: ignore[arg-type]
        await interaction.response.send_message(embed=view.embed(), view=view, ephemeral=True)

    @app_commands.command(name="setrole", description="Set the role members receive after verifying.")
    @admin_only
    @app_commands.describe(role="The verified role")
    async def setrole(self, interaction: discord.Interaction, role: discord.Role) -> None:
        if problem := role_problem(interaction.guild, role):  # type: ignore[arg-type]
            return await interaction.response.send_message(problem, ephemeral=True)
        self.db.set_config(interaction.guild_id, verified_role=role.id)
        await interaction.response.send_message(f"✅ Verified role is now {role.mention}.", ephemeral=True)

    @app_commands.command(name="setunverifiedrole", description="Set (or clear) the role given to members when they join.")
    @admin_only
    @app_commands.describe(role="The unverified role — leave empty to clear it")
    async def setunverifiedrole(self, interaction: discord.Interaction, role: discord.Role | None = None) -> None:
        if role and (problem := role_problem(interaction.guild, role)):  # type: ignore[arg-type]
            return await interaction.response.send_message(problem, ephemeral=True)
        self.db.set_config(interaction.guild_id, unverified_role=role.id if role else None)
        await interaction.response.send_message(f"✅ Unverified role: {role.mention if role else 'cleared'}.", ephemeral=True)

    @app_commands.command(name="setattempts", description="Set how many failed attempts are allowed.")
    @admin_only
    @app_commands.describe(attempts="Failed attempts before the failure action triggers (1-10)")
    async def setattempts(self, interaction: discord.Interaction, attempts: app_commands.Range[int, 1, 10]) -> None:
        self.db.set_config(interaction.guild_id, max_attempts=attempts)
        await interaction.response.send_message(f"✅ Members get **{attempts}** attempt(s).", ephemeral=True)

    @app_commands.command(name="settimeout", description="Set the time limit for each challenge.")
    @admin_only
    @app_commands.describe(seconds="Seconds per challenge (30-900)")
    async def settimeout(self, interaction: discord.Interaction, seconds: app_commands.Range[int, 30, 900]) -> None:
        self.db.set_config(interaction.guild_id, timeout=seconds)
        await interaction.response.send_message(f"✅ Each challenge now lasts **{seconds}s**.", ephemeral=True)

    @app_commands.command(name="setdifficulty", description="Set the CAPTCHA difficulty.")
    @admin_only
    @app_commands.describe(difficulty="Easy, medium, hard or adaptive")
    async def setdifficulty(self, interaction: discord.Interaction, difficulty: Literal["easy", "medium", "hard", "adaptive"]) -> None:
        self.db.set_config(interaction.guild_id, difficulty=difficulty)
        await interaction.response.send_message(f"✅ Difficulty: **{difficulty}** — {DIFFICULTY_INFO[difficulty]}", ephemeral=True)

    @app_commands.command(name="setcaptcha", description="Choose which CAPTCHA types are used and in what order.")
    @admin_only
    async def setcaptcha(self, interaction: discord.Interaction) -> None:
        view = ConfigView(self, interaction.guild, interaction.user.id, "types")  # type: ignore[arg-type]
        await interaction.response.send_message(embed=view.embed(), view=view, ephemeral=True)

    @app_commands.command(name="settheme", description="Choose the verification theme.")
    @admin_only
    @app_commands.describe(theme="Visual theme for CAPTCHA messages and images")
    @app_commands.choices(theme=[app_commands.Choice(name=t["label"], value=k) for k, t in THEMES.items()])
    async def settheme(self, interaction: discord.Interaction, theme: str) -> None:
        self.db.set_config(interaction.guild_id, theme=theme)
        await interaction.response.send_message(f"✅ Theme: **{THEMES[theme]['label']}** — try `/verification-test`.", ephemeral=True)

    @app_commands.command(name="setfailureaction", description="Configure what happens when verification fails.")
    @admin_only
    @app_commands.describe(on_fail="When the attempt limit is reached", on_timeout="When a challenge times out",
                           cooldown_minutes="Cooldown length when 'cooldown' is used (1-1440)")
    async def setfailureaction(self, interaction: discord.Interaction,
                               on_fail: Literal["kick", "cooldown", "review", "none"] | None = None,
                               on_timeout: Literal["retry", "kick", "cooldown", "review", "none"] | None = None,
                               cooldown_minutes: app_commands.Range[int, 1, 1440] | None = None) -> None:
        values: dict = {}
        if on_fail:
            values["fail_action"] = on_fail
        if on_timeout:
            values["timeout_action"] = on_timeout
        if cooldown_minutes:
            values["cooldown"] = cooldown_minutes * 60
        if values:
            self.db.set_config(interaction.guild_id, **values)
        await interaction.response.send_message("✅ Failure rules:\n" + rules_text(self.db.get_config(interaction.guild_id)),
                                                ephemeral=True)

    @app_commands.command(name="setverificationchannel", description="Set (or clear) the fallback channel used when DMs are closed.")
    @admin_only
    @app_commands.describe(channel="Fallback channel — leave empty to clear")
    async def setverificationchannel(self, interaction: discord.Interaction, channel: discord.TextChannel | None = None) -> None:
        self.db.set_config(interaction.guild_id, fallback_channel=channel.id if channel else None)
        if not channel:
            return await interaction.response.send_message("✅ Fallback channel cleared.", ephemeral=True)
        try:
            await post_panel(channel, self.db.get_config(interaction.guild_id)["theme"])
        except discord.HTTPException:
            return await interaction.response.send_message(
                f"⚠️ Saved, but I can't post in {channel.mention}. Give me **View Channel**, **Send Messages** and **Embed Links** there.",
                ephemeral=True)
        await interaction.response.send_message(f"✅ Fallback channel set to {channel.mention} and a **Start verification** panel was posted.",
                                                ephemeral=True)

    @app_commands.command(name="verification-stats", description="Show verification statistics for this server.")
    @admin_only
    async def verification_stats(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=stats_embed(interaction.guild, self.db), ephemeral=True)  # type: ignore[arg-type]

    @app_commands.command(name="verification-test", description="Try the verification flow yourself (no roles or stats change).")
    @admin_only
    @app_commands.describe(captcha_type="Test one type only (default: your configured flow)",
                           difficulty="Override difficulty for this test")
    @app_commands.choices(captcha_type=[app_commands.Choice(name=f"{lbl} ({cat})", value=k) for k, (lbl, cat) in CAPTCHA_TYPES.items()])
    async def verification_test(self, interaction: discord.Interaction, captcha_type: str | None = None,
                                difficulty: Literal["easy", "medium", "hard"] | None = None) -> None:
        code, text = await self.verification.start(
            interaction.user, interaction=interaction, test=True, only_type=captcha_type,  # type: ignore[arg-type]
            level=LEVELS[difficulty] if difficulty else None)
        if code != "ok":
            await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="verification-reset", description="Reset one member's verification data, or all stats.")
    @admin_only
    @app_commands.describe(member="Member to reset — leave empty to erase ALL verification history and profiles")
    async def verification_reset(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        g = interaction.guild
        assert g is not None
        if member:
            await self.verification._cancel((g.id, member.id, False), "↩️ An admin reset your verification.")
            self.db.reset_user(g.id, member.id)
            return await interaction.response.send_message(
                f"✅ Cleared profile, history, cooldown and review state for {member.mention}. Their roles are unchanged.",
                ephemeral=True)
        view = ConfirmView(interaction.user.id)
        await interaction.response.send_message("⚠️ Erase **all** verification history and member profiles for this server? "
                                                "Settings are kept; roles are not changed.", view=view, ephemeral=True)
        await view.wait()
        if view.confirmed:
            self.db.reset_guild(g.id)
        await interaction.edit_original_response(
            content="✅ All verification data erased." if view.confirmed else "Cancelled.", view=None)
