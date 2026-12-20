"""Verification sessions, challenge UI, failure rules and the user / moderator slash commands."""
from __future__ import annotations

import asyncio
import functools
import io
import logging
import time
from dataclasses import dataclass, field

import discord
from discord import app_commands
from discord.ext import commands

import captcha
from config import CAPTCHA_TYPES, LEVELS, THEMES, themed

log = logging.getLogger("verify")

GREEN, RED, ORANGE = 0x57F287, 0xED4245, 0xFAA61A
STYLES = {"primary": discord.ButtonStyle.primary, "secondary": discord.ButtonStyle.secondary,
          "success": discord.ButtonStyle.success, "danger": discord.ButtonStyle.danger}
Key = tuple[int, int, bool]  # (guild_id, user_id, is_test)


def admin_only(func):
    """Manage Server required; hidden from everyone else in the command picker."""
    func = app_commands.checks.has_permissions(manage_guild=True)(func)
    func = app_commands.default_permissions(manage_guild=True)(func)
    return app_commands.guild_only()(func)


def mod_only(func):
    """Kick Members required (moderators)."""
    func = app_commands.checks.has_permissions(kick_members=True)(func)
    func = app_commands.default_permissions(kick_members=True)(func)
    return app_commands.guild_only()(func)


@dataclass(eq=False)
class Session:
    member: discord.Member
    cfg: dict
    stages: list[str]
    level: int
    adaptive: bool = False
    test: bool = False
    stage: int = 0
    attempts: int = 0
    challenge: captcha.Challenge | None = None
    progress: list[str] = field(default_factory=list)
    hidden: bool = True                     # False while a memory challenge is still showing its sequence
    seen: set[str] = field(default_factory=set)
    mode: str = "dm"                        # dm | ephemeral
    message: discord.Message | discord.WebhookMessage | None = None
    last_interaction: discord.Interaction | None = None
    started: float = field(default_factory=time.monotonic)
    stage_started: float = 0.0
    deadline: float = 0.0
    deadline_ts: int = 0
    intro: bool = True
    done: bool = False
    view: discord.ui.View | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    tasks: list[asyncio.Task] = field(default_factory=list)

    @property
    def user_id(self) -> int:
        return self.member.id

    @property
    def key(self) -> Key:
        return (self.member.guild.id, self.member.id, self.test)


# ------------------------------------------------------------------------ UI
class AnswerModal(discord.ui.Modal):
    def __init__(self, view: ChallengeView) -> None:
        super().__init__(title="Your answer")
        self.cv = view
        self.field = discord.ui.TextInput(label="Answer", placeholder=view.s.challenge.placeholder[:100],
                                          min_length=1, max_length=40)
        self.add_item(self.field)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.cv.s.user_id:
            return await interaction.response.send_message("🚫 This verification isn't yours.", ephemeral=True)
        await interaction.response.defer()
        await self.cv.cog.handle(self.cv.s, self.cv.token, interaction, self.field.value)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        log.error("Modal error: %s", error, exc_info=error)


class ChallengeView(discord.ui.View):
    """Buttons / dropdown / modal opener for one challenge. Bound to the challenge token (anti-replay)."""

    def __init__(self, cog: Verification, s: Session) -> None:
        super().__init__(timeout=None)
        self.cog, self.s, self.token = cog, s, s.challenge.token
        ch, th = s.challenge, THEMES[s.cfg["theme"]]
        if ch.kind == "modal":
            btn = discord.ui.Button(label=th["answer"], emoji="✏️", style=discord.ButtonStyle.primary)
            btn.callback = self.open_modal
            self.add_item(btn)
        elif ch.kind in ("buttons", "sequence"):
            for o in ch.options:
                clicked = o.value in s.progress
                btn = discord.ui.Button(label=o.label or None, emoji=o.emoji, disabled=clicked,
                                        style=discord.ButtonStyle.success if clicked else STYLES[o.style])
                btn.callback = functools.partial(self.pressed, o.value)
                self.add_item(btn)
        else:
            multi = ch.kind == "multiselect"
            sel = discord.ui.Select(
                placeholder="Select all that apply…" if multi else "Choose an answer…", min_values=1,
                max_values=len(ch.options) if multi else 1,
                options=[discord.SelectOption(label=o.label, value=o.value, emoji=o.emoji) for o in ch.options])
            sel.callback = functools.partial(self.selected, sel, multi)
            self.add_item(sel)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.s.user_id:
            await interaction.response.send_message("🚫 This verification belongs to someone else.", ephemeral=True)
            return False
        if self.s.done:
            await interaction.response.send_message("⌛ This session has ended. Use `/verify` or `/retry`.",
                                                    ephemeral=True)
            return False
        if self.s.challenge.token != self.token:  # stale / replayed click: acknowledge silently, ignore
            await interaction.response.defer()
            return False
        return True

    async def open_modal(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(AnswerModal(self))

    async def pressed(self, value: str, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await self.cog.handle(self.s, self.token, interaction, value)

    async def selected(self, sel: discord.ui.Select, multi: bool, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        await self.cog.handle(self.s, self.token, interaction, list(sel.values) if multi else sel.values[0])

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        log.error("Challenge view error: %s", error, exc_info=error)


class StartView(discord.ui.View):
    """Persistent 'Start verification' button used by the fallback channel panel."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Start verification", emoji="🔐", style=discord.ButtonStyle.success, custom_id="cap:start")
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog: Verification = interaction.client.get_cog("Verification")  # type: ignore[assignment]
        if not isinstance(interaction.user, discord.Member):
            return
        code, text = await cog.start(interaction.user, interaction=interaction)
        if code != "ok":
            await interaction.response.send_message(text, ephemeral=True)


class ReviewButton(discord.ui.DynamicItem[discord.ui.Button],
                   template=r"cap:review:(?P<action>approve|deny):(?P<uid>[0-9]+)"):
    """Approve / deny buttons on moderator review posts (survive restarts)."""

    def __init__(self, action: str, uid: int) -> None:
        super().__init__(discord.ui.Button(
            label="Approve" if action == "approve" else "Deny & kick",
            style=discord.ButtonStyle.success if action == "approve" else discord.ButtonStyle.danger,
            custom_id=f"cap:review:{action}:{uid}"))
        self.action, self.uid = action, uid

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Item, match, /):
        return cls(match["action"], int(match["uid"]))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        ok = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.kick_members
        if not ok:
            await interaction.response.send_message("🚫 Only moderators can resolve reviews.", ephemeral=True)
        return bool(ok)

    async def callback(self, interaction: discord.Interaction) -> None:
        cog: Verification = interaction.client.get_cog("Verification")  # type: ignore[assignment]
        await cog.resolve_review(interaction, self.uid, self.action == "approve")


# ----------------------------------------------------------------------- Cog
class Verification(commands.Cog):
    def __init__(self, bot) -> None:
        self.bot, self.db = bot, bot.db
        self.sessions: dict[Key, Session] = {}
        self._starting: set[Key] = set()

    async def shutdown(self) -> None:
        for s in list(self.sessions.values()):
            for t in s.tasks:
                t.cancel()
        self.sessions.clear()

    # ------------------------------------------------------------- listeners
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        cfg = self.db.get_config(member.guild.id)
        if not cfg["enabled"] or not cfg["verified_role"]:
            return
        role = member.guild.get_role(cfg["unverified_role"] or 0)
        if role:
            try:
                await member.add_roles(role, reason="CAPTCHA: new member")
            except discord.HTTPException as exc:
                log.warning("Could not add unverified role in %s: %s", member.guild.id, exc)
                await self.log_to(member.guild, cfg, f"⚠️ I couldn't give {role.mention} to {member.mention}. "
                                                     "Move my role above it and give me **Manage Roles**.")
        code, _ = await self.start(member)
        if code == "dm_failed":
            await self.log_to(member.guild, cfg, f"⚠️ I couldn't DM {member.mention} and no fallback "
                                                 "verification channel is set (`/setverificationchannel`).")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await self._cancel((member.guild.id, member.id, False), "👋 You left the server.")

    # -------------------------------------------------------------- helpers
    async def log_to(self, guild: discord.Guild, cfg: dict, text: str) -> None:
        ch = guild.get_channel(cfg["log_channel"] or 0)
        if isinstance(ch, discord.abc.Messageable):
            try:
                await ch.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    def _blocker(self, member: discord.Member, cfg: dict, own_session_ok: bool = False) -> str | None:
        g = member.guild
        role = g.get_role(cfg["verified_role"] or 0)
        if not cfg["enabled"] or role is None:
            return "⚙️ Verification isn't set up on this server yet. Ask an admin to run `/setup`."
        if role in member.roles:
            return "✅ You're already verified."
        p = self.db.profile(g.id, member.id)
        if p["review_pending"]:
            return "🛡️ Your verification is waiting for a moderator to review it."
        if p["cooldown_until"] > time.time():
            return f"⏳ You're on cooldown. Try again <t:{int(p['cooldown_until'])}:R>."
        if not own_session_ok and (g.id, member.id, False) in self.sessions:
            return "📨 You already have an active verification session — check your DMs, or use `/retry` for a fresh one."
        return None

    async def grant(self, member: discord.Member, cfg: dict, reason: str) -> str | None:
        """Give the verified role, remove the unverified role. Returns an error string on failure."""
        g = member.guild
        vr, ur = g.get_role(cfg["verified_role"] or 0), g.get_role(cfg["unverified_role"] or 0)
        if vr is None:
            return "The verified role no longer exists."
        try:
            if vr not in member.roles:
                await member.add_roles(vr, reason=reason)
            if ur and ur in member.roles:
                await member.remove_roles(ur, reason=reason)
        except discord.Forbidden:
            return "I can't manage those roles — move my role above them and give me **Manage Roles**."
        except discord.HTTPException as exc:
            return f"Discord error: {exc.text or exc.status}"
        return None

    async def force_verify(self, member: discord.Member, by: str) -> str | None:
        cfg = self.db.get_config(member.guild.id)
        await self._cancel((member.guild.id, member.id, False), "✅ A moderator verified you.")
        if err := await self.grant(member, cfg, f"Manually verified by {by}"):
            return err
        self.db.set_verified(member.guild.id, member.id, True)
        self.db.add_history(member.guild.id, member.id, "manual_verify", detail=by)
        try:
            await member.send(f"✅ You've been verified in **{member.guild.name}**. Welcome!")
        except discord.HTTPException:
            pass
        await self.log_to(member.guild, cfg, f"✅ {member.mention} was manually verified by {by}.")
        return None

    # -------------------------------------------------------- session setup
    async def start(self, member: discord.Member, *, interaction: discord.Interaction | None = None,
                    test: bool = False, only_type: str | None = None, level: int | None = None) -> tuple[str, str]:
        """Start a session. Returns (code, text): ok | blocked | fallback | dm_failed.

        With `interaction` the CAPTCHA is shown ephemerally (and the interaction is consumed on "ok").
        Without it the CAPTCHA is sent by DM, falling back to the configured channel."""
        gid = member.guild.id
        key: Key = (gid, member.id, test)
        cfg = self.db.get_config(gid)
        if not test and (msg := self._blocker(member, cfg)):
            return "blocked", msg
        if key in self._starting:
            return "blocked", "⏳ Your session is already being prepared…"
        self._starting.add(key)
        try:
            if test:
                await self._cancel(key, "🧪 Replaced by a new test.")
            s = await self._make_session(member, cfg, test, only_type, level)
            try:
                await self._present(s, interaction)
            except discord.HTTPException:
                if interaction is not None:
                    raise
                return await self._fallback(member, cfg)
            s.intro = False
            self.sessions[key] = s
            s.tasks.append(asyncio.create_task(self._watch(s)))
            self._arm(s)
            return "ok", ""
        finally:
            self._starting.discard(key)

    async def _make_session(self, member: discord.Member, cfg: dict, test: bool, only_type: str | None,
                            level: int | None) -> Session:
        prof = self.db.profile(member.guild.id, member.id)
        stages = [only_type] if only_type else captcha.plan(cfg, prof["recent_types"])
        adaptive = False
        if level is not None:
            lvl = level
        elif cfg["difficulty"] == "adaptive":
            age = (discord.utils.utcnow() - member.created_at).days  # young accounts start harder
            lvl, adaptive = (2 if age < 7 else 1 if age < 90 else 0), True
        else:
            lvl = LEVELS.get(cfg["difficulty"], 1)
        s = Session(member, cfg, stages, lvl, adaptive=adaptive, test=test)
        if not test:
            s.attempts = min(prof["round_fails"], max(0, cfg["max_attempts"] - 1))
            self.db.push_recent(member.guild.id, member.id, stages)
        await self._next_challenge(s)
        return s

    async def _next_challenge(self, s: Session) -> None:
        ctype, ch = s.stages[s.stage], None
        for _ in range(8):  # never replay an identical challenge inside one session
            ch = await asyncio.to_thread(captcha.generate, ctype, s.level, s.cfg["theme"])
            if ch.fingerprint not in s.seen:
                break
        assert ch is not None
        s.seen.add(ch.fingerprint)
        s.challenge, s.progress, s.hidden = ch, [], not ch.hide_after
        window = s.cfg["timeout"] + ch.hide_after
        s.stage_started, s.deadline = time.monotonic(), time.monotonic() + window
        s.deadline_ts = int(time.time() + window)

    def _arm(self, s: Session) -> None:
        if s.challenge.hide_after and not s.hidden:
            s.tasks.append(asyncio.create_task(self._hide_later(s, s.challenge.token)))

    async def _hide_later(self, s: Session, token: str) -> None:
        await asyncio.sleep(s.challenge.hide_after)
        async with s.lock:
            if not s.done and s.challenge.token == token:
                s.hidden = True
                await self._edit(s, None, *self._payload(s))

    async def _fallback(self, member: discord.Member, cfg: dict) -> tuple[str, str]:
        ch = member.guild.get_channel(cfg["fallback_channel"] or 0)
        if not isinstance(ch, discord.TextChannel):
            return "dm_failed", "I couldn't DM you and no fallback channel is configured. Ask an admin for help."
        try:
            await ch.send(f"{member.mention} I couldn't DM you — press the button to verify privately.",
                          view=StartView(), allowed_mentions=discord.AllowedMentions(users=[member]),
                          delete_after=900)
        except discord.HTTPException:
            return "dm_failed", "I couldn't DM you and couldn't post in the fallback channel."
        return "fallback", f"DMs are closed; pinged {member.mention} in {ch.mention}."

    # ------------------------------------------------------------ rendering
    def _embed(self, s: Session, note: str | None = None) -> discord.Embed:
        th, ch, cfg = THEMES[s.cfg["theme"]], s.challenge, s.cfg
        parts: list[str] = []
        if s.test:
            parts.append("🧪 **Test mode** — nothing here affects roles, stats or profiles.")
        elif s.intro:
            parts.append(f"Welcome to **{s.member.guild.name}**, {s.member.display_name}! "
                         "Solve the challenge to unlock the server.")
        if note:
            parts.append(note)
        parts.append(f"**{CAPTCHA_TYPES[ch.type][0]}**")
        parts.append(themed(cfg["theme"], (ch.hidden_prompt or ch.prompt) if s.hidden else ch.prompt))
        if s.hidden and ch.kind == "modal":
            parts.append("*Press the button below to type your answer.*")
        if ch.kind == "sequence" and s.hidden:
            parts.append(f"Progress: **{len(s.progress)}/{len(ch.answer)}**")
        e = discord.Embed(title=th["header"], description="\n\n".join(parts), color=th["color"])
        e.add_field(name="Stage", value=f"{s.stage + 1}/{len(s.stages)}")
        e.add_field(name="Attempts left", value="∞" if s.test else str(max(0, cfg["max_attempts"] - s.attempts)))
        e.add_field(name="Expires", value=f"<t:{s.deadline_ts}:R>")
        e.set_footer(text=th["footer"])
        if ch.image:
            e.set_image(url="attachment://captcha.png")
        return e

    def _payload(self, s: Session, note: str | None = None):
        if s.view:
            s.view.stop()
        view = ChallengeView(self, s) if s.hidden else None
        s.view = view
        files = [discord.File(io.BytesIO(s.challenge.image), filename="captcha.png")] if s.challenge.image else []
        return self._embed(s, note), view, files

    async def _present(self, s: Session, interaction: discord.Interaction | None) -> None:
        embed, view, files = self._payload(s)
        kw: dict = {"embed": embed}
        if view:
            kw["view"] = view
        if files:
            kw["file"] = files[0]
        if interaction is not None:
            await interaction.response.defer(ephemeral=True)
            s.mode, s.last_interaction = "ephemeral", interaction
            s.message = await interaction.followup.send(ephemeral=True, wait=True, **kw)
        else:
            s.mode, s.message = "dm", await s.member.send(**kw)

    async def _edit(self, s: Session, interaction: discord.Interaction | None, embed: discord.Embed,
                    view: discord.ui.View | None, files: list[discord.File]) -> None:
        kw = {"embed": embed, "view": view, "attachments": files}
        try:
            if interaction is not None:
                s.last_interaction = interaction
                await interaction.edit_original_response(**kw)
            elif s.mode == "dm" and s.message:
                await s.message.edit(**kw)
            elif s.last_interaction:
                await s.last_interaction.edit_original_response(**kw)
        except discord.HTTPException as exc:
            log.debug("Could not edit challenge message: %s", exc)

    async def _finish(self, s: Session, interaction: discord.Interaction | None, text: str, *,
                      ok: bool = False, fail: bool = False) -> None:
        th = THEMES[s.cfg["theme"]]
        e = discord.Embed(title=th["ok"] if ok else th["bad"] if fail else th["header"], description=text,
                          color=GREEN if ok else RED if fail else th["color"])
        e.set_footer(text=th["footer"])
        self._cleanup(s)
        await self._edit(s, interaction, e, None, [])

    def _cleanup(self, s: Session) -> None:
        s.done = True
        if self.sessions.get(s.key) is s:
            del self.sessions[s.key]
        for t in s.tasks:
            if t is not asyncio.current_task():
                t.cancel()
        if s.view:
            s.view.stop()

    async def _cancel(self, key: Key, text: str = "↩️ This session was cancelled.") -> None:
        s = self.sessions.get(key)
        if s and not s.done:
            async with s.lock:
                if not s.done:
                    await self._finish(s, None, text)

    # ---------------------------------------------------- answer processing
    async def handle(self, s: Session, token: str, interaction: discord.Interaction, value) -> None:
        """Process one answer / click. The interaction has already been deferred."""
        try:
            async with s.lock:
                ch = s.challenge
                if s.done or ch is None or ch.token != token:
                    return  # stale or duplicate interaction
                if time.monotonic() >= s.deadline:
                    return await self._timeout(s)
                if ch.kind == "sequence":
                    if value in s.progress:
                        return
                    ok = value == ch.answer[len(s.progress)]
                    if ok:
                        s.progress.append(value)
                        if len(s.progress) < len(ch.answer):
                            return await self._edit(s, interaction, *self._payload(s))
                else:
                    ok = captcha.check(ch, value)
                await (self._stage_ok if ok else self._stage_fail)(s, interaction)
        except Exception:
            log.exception("Error while handling an answer")
            try:
                await interaction.followup.send("⚠️ Something went wrong. Please use `/retry`.", ephemeral=True)
            except discord.HTTPException:
                pass

    async def _stage_ok(self, s: Session, interaction: discord.Interaction) -> None:
        ch, gid, uid = s.challenge, s.member.guild.id, s.user_id
        if not s.test:
            self.db.add_history(gid, uid, "stage_ok", ch.type, s.level, time.monotonic() - s.stage_started)
            self.db.bump_pass(gid, uid)
        s.stage += 1
        if s.adaptive:
            s.level = min(2, s.level + 1)
        if s.stage >= len(s.stages):
            return await self._complete(s, interaction)
        await self._next_challenge(s)
        await self._edit(s, interaction, *self._payload(s, "✅ Correct! On to the next stage:"))
        self._arm(s)

    async def _stage_fail(self, s: Session, interaction: discord.Interaction) -> None:
        ch, cfg, gid, uid = s.challenge, s.cfg, s.member.guild.id, s.user_id
        if s.test:
            shown = ", ".join(ch.answer) if isinstance(ch.answer, list) else ch.answer
            return await self._finish(s, interaction, f"❌ Wrong answer — test over.\nCorrect answer: `{shown}`", fail=True)
        s.attempts += 1
        self.db.add_history(gid, uid, "stage_fail", ch.type, s.level, time.monotonic() - s.stage_started)
        self.db.bump_fail(gid, uid)
        if s.adaptive:
            s.level = max(0, s.level - 1)
        if s.attempts >= cfg["max_attempts"]:
            return await self._punish(s, interaction, cfg["fail_action"], "Too many failed attempts.")
        await self._next_challenge(s)
        left = cfg["max_attempts"] - s.attempts
        await self._edit(s, interaction, *self._payload(s, f"❌ Incorrect — **{left}** attempt(s) left. Fresh challenge:"))
        self._arm(s)

    async def _complete(self, s: Session, interaction: discord.Interaction | None) -> None:
        total, m = time.monotonic() - s.started, s.member
        if s.test:
            return await self._finish(s, interaction, f"✅ Test passed in {total:.1f}s.", ok=True)
        err = await self.grant(m, s.cfg, "CAPTCHA verification passed")
        if err:
            self.db.add_history(m.guild.id, m.id, "role_error", detail=err)
            await self._finish(s, interaction, f"⚠️ CAPTCHA solved, but role setup failed: {err}\nPlease contact a moderator.")
            await self.log_to(m.guild, s.cfg, f"⚠️ Role update failed for {m.mention}: {err}")
            return
        self.db.add_history(m.guild.id, m.id, "completed", None, s.level, total)
        self.db.record_success(m.guild.id, m.id, total, s.stages)
        text = f"✅ You're verified in **{m.guild.name}** — welcome! ({total:.0f}s)"
        await self._finish(s, interaction, text, ok=True)
        names = ", ".join(CAPTCHA_TYPES[t][0] for t in s.stages)
        await self.log_to(m.guild, s.cfg, f"✅ {m.mention} verified in {total:.0f}s ({names})")

    # --------------------------------------------------- timeouts & failures
    async def _watch(self, s: Session) -> None:
        try:
            while not s.done:
                delay = s.deadline - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay + 0.05)
                    continue
                async with s.lock:
                    if not s.done and time.monotonic() >= s.deadline:
                        await self._timeout(s)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Session watcher crashed")

    async def _timeout(self, s: Session) -> None:
        cfg, ch, gid, uid = s.cfg, s.challenge, s.member.guild.id, s.user_id
        if s.test:
            return await self._finish(s, None, "⏰ Test timed out.", fail=True)
        s.attempts += 1
        self.db.add_history(gid, uid, "timeout", ch.type, s.level, time.monotonic() - s.stage_started)
        self.db.bump_fail(gid, uid)
        action = cfg["timeout_action"]
        if action == "retry":
            if s.attempts >= cfg["max_attempts"]:
                return await self._punish(s, None, cfg["fail_action"], "Too many failed attempts.")
            await self._next_challenge(s)
            await self._edit(s, None, *self._payload(s, "⏰ Time ran out — here's a new challenge:"))
            return self._arm(s)
        await self._punish(s, None, action, "You ran out of time.")

    async def _punish(self, s: Session, interaction: discord.Interaction | None, action: str, why: str) -> None:
        m, cfg = s.member, s.cfg
        gid, uid = m.guild.id, m.id
        until = int(time.time()) + cfg["cooldown"]
        text = {
            "kick": f"❌ {why} You were removed from **{m.guild.name}** — you're welcome to rejoin and try again.",
            "cooldown": f"❌ {why} You're on cooldown — try again <t:{until}:R>.",
            "review": f"❌ {why} Your verification was sent to the moderators for review.",
        }.get(action, f"❌ {why} Use `/retry` to try again.")
        event = {"kick": "kicked", "cooldown": "cooldown", "review": "review"}.get(action, "failed")
        self.db.add_history(gid, uid, event, s.challenge.type, s.level, time.monotonic() - s.started, why)
        self.db.record_failed_verification(gid, uid)
        if action == "cooldown":
            self.db.set_cooldown(gid, uid, until)
        elif action == "review":
            self.db.set_review(gid, uid, True)
            await self._post_review(m, cfg, why)
        await self._finish(s, interaction, text, fail=True)
        if action == "kick":
            try:
                await m.kick(reason=f"CAPTCHA verification failed: {why}")
                await self.log_to(m.guild, cfg, f"👢 {m.mention} was kicked: {why}")
            except discord.HTTPException:
                await self.log_to(m.guild, cfg, f"⚠️ I couldn't kick {m.mention} (check my role position / Kick Members).")
        elif action != "review":
            await self.log_to(m.guild, cfg, f"❌ {m.mention} failed verification ({why}) → {action}.")

    async def _post_review(self, member: discord.Member, cfg: dict, why: str) -> None:
        ch = member.guild.get_channel(cfg["log_channel"] or 0)
        if not isinstance(ch, discord.abc.Messageable):
            return
        p = self.db.profile(member.guild.id, member.id)
        e = discord.Embed(title="🛡️ Verification needs review", color=ORANGE,
                          description=f"{member.mention} (`{member.id}`) — {why}")
        e.add_field(name="Failed attempts", value=str(p["failures"]))
        e.add_field(name="Account created", value=discord.utils.format_dt(member.created_at, "R"))
        view = discord.ui.View(timeout=None)
        view.add_item(ReviewButton("approve", member.id))
        view.add_item(ReviewButton("deny", member.id))
        try:
            await ch.send(embed=e, view=view)
        except discord.HTTPException:
            log.warning("Could not post review request in guild %s", member.guild.id)

    async def resolve_review(self, interaction: discord.Interaction, uid: int, approve: bool) -> None:
        guild = interaction.guild
        assert guild is not None
        if not self.db.profile(guild.id, uid)["review_pending"]:
            return await interaction.response.send_message("This review is already closed.", ephemeral=True)
        member = guild.get_member(uid)
        e = interaction.message.embeds[0].copy() if interaction.message and interaction.message.embeds else discord.Embed()
        if member is None:
            self.db.set_review(guild.id, uid, False)
            outcome = "👋 The member has left the server."
        elif approve:
            if err := await self.force_verify(member, f"{interaction.user} (review)"):
                return await interaction.response.send_message(f"⚠️ {err}", ephemeral=True)
            outcome = f"✅ Approved by {interaction.user.mention}"
        else:
            self.db.set_review(guild.id, uid, False)
            self.db.add_history(guild.id, uid, "denied", detail=str(interaction.user))
            try:
                await member.kick(reason=f"Verification denied by {interaction.user}")
                outcome = f"🚫 Denied and kicked by {interaction.user.mention}"
            except discord.HTTPException:
                outcome = "⚠️ I couldn't kick this member — check my permissions."
        e.add_field(name="Outcome", value=outcome, inline=False)
        await interaction.response.edit_message(embed=e, view=None)

    # ------------------------------------------------------------- profiles
    def _profile_embed(self, member: discord.Member, cfg: dict, title: str) -> discord.Embed:
        gid = member.guild.id
        p = self.db.profile(gid, member.id)
        role = member.guild.get_role(cfg["verified_role"] or 0)
        s = self.sessions.get((gid, member.id, False))
        if role and role in member.roles:
            status = "✅ Verified"
        elif p["review_pending"]:
            status = "🛡️ Awaiting moderator review"
        elif p["cooldown_until"] > time.time():
            status = f"⏳ Cooldown ends <t:{int(p['cooldown_until'])}:R>"
        else:
            status = "📨 Session in progress" if s else "❌ Not verified"
        e = discord.Embed(title=title, description=f"{member.mention} — **{status}**", color=THEMES[cfg["theme"]]["color"])
        avg = p["total_time"] / p["verifications"] if p["verifications"] else None
        e.add_field(name="Challenge attempts", value=str(p["attempts"]))
        e.add_field(name="Failed attempts", value=str(p["failures"]))
        e.add_field(name="Verifications passed", value=str(p["verifications"]))
        e.add_field(name="Verifications failed", value=str(p["failed_verifications"]))
        e.add_field(name="Avg completion time", value=f"{avg:.1f}s" if avg else "—")
        e.add_field(name="Failures this round", value=f"{p['round_fails']}/{cfg['max_attempts']}")
        done = ", ".join(f"{CAPTCHA_TYPES.get(t, (t,))[0]} ×{n}" for t, n in p["types_done"].items())
        e.add_field(name="Completed challenge types", value=done or "—", inline=False)
        if s:
            e.add_field(name="Active session", inline=False,
                        value=f"Stage {s.stage + 1}/{len(s.stages)} · {max(0, cfg['max_attempts'] - s.attempts)} attempts left")
        return e

    # --------------------------------------------------------- user commands
    @app_commands.command(name="verify", description="Start your CAPTCHA verification.")
    @app_commands.guild_only()
    async def verify(self, interaction: discord.Interaction) -> None:
        code, text = await self.start(interaction.user, interaction=interaction)  # type: ignore[arg-type]
        if code != "ok":
            await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="retry", description="Get a fresh CAPTCHA (your failed-attempt count is kept).")
    @app_commands.guild_only()
    async def retry(self, interaction: discord.Interaction) -> None:
        member: discord.Member = interaction.user  # type: ignore[assignment]
        cfg = self.db.get_config(member.guild.id)
        if msg := self._blocker(member, cfg, own_session_ok=True):
            return await interaction.response.send_message(msg, ephemeral=True)
        await self._cancel((member.guild.id, member.id, False), "↩️ Replaced by a new session.")
        code, text = await self.start(member, interaction=interaction)
        if code != "ok":
            await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="verification-status", description="Check your own verification status.")
    @app_commands.guild_only()
    async def verification_status(self, interaction: discord.Interaction) -> None:
        member: discord.Member = interaction.user  # type: ignore[assignment]
        cfg = self.db.get_config(member.guild.id)
        await interaction.response.send_message(embed=self._profile_embed(member, cfg, "Your verification status"),
                                                ephemeral=True)

    # ---------------------------------------------------- moderator commands
    @app_commands.command(name="verify-user", description="Manually verify a member (skips the CAPTCHA).")
    @mod_only
    @app_commands.describe(member="Member to verify")
    async def verify_user(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        err = await self.force_verify(member, str(interaction.user))
        await interaction.followup.send(f"⚠️ {err}" if err else f"✅ {member.mention} is now verified.", ephemeral=True)

    @app_commands.command(name="unverify-user", description="Remove a member's verified status.")
    @mod_only
    @app_commands.describe(member="Member to unverify")
    async def unverify_user(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        cfg, g = self.db.get_config(member.guild.id), member.guild
        vr, ur = g.get_role(cfg["verified_role"] or 0), g.get_role(cfg["unverified_role"] or 0)
        try:
            if vr and vr in member.roles:
                await member.remove_roles(vr, reason=f"Unverified by {interaction.user}")
            if ur and ur not in member.roles:
                await member.add_roles(ur, reason=f"Unverified by {interaction.user}")
        except discord.HTTPException as exc:
            return await interaction.followup.send(f"⚠️ Couldn't change roles: {exc.text or exc.status}", ephemeral=True)
        self.db.set_verified(g.id, member.id, False)
        self.db.add_history(g.id, member.id, "unverified", detail=str(interaction.user))
        await interaction.followup.send(f"✅ {member.mention} is no longer verified. Use `/retry-verification` to send a new CAPTCHA.",
                                        ephemeral=True)

    @app_commands.command(name="retry-verification", description="Clear a member's cooldown/failures and send a new CAPTCHA.")
    @mod_only
    @app_commands.describe(member="Member to re-verify")
    async def retry_verification(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        await self._cancel((member.guild.id, member.id, False), "↩️ A moderator restarted your verification.")
        self.db.clear_blocks(member.guild.id, member.id)
        cfg = self.db.get_config(member.guild.id)
        ur = member.guild.get_role(cfg["unverified_role"] or 0)
        if ur and ur not in member.roles:
            try:
                await member.add_roles(ur, reason="Verification restarted")
            except discord.HTTPException:
                pass
        code, text = await self.start(member)
        msg = {"ok": f"📨 Sent a fresh CAPTCHA to {member.mention} by DM.", "fallback": f"📣 {text}"}.get(code, f"⚠️ {text}")
        await interaction.followup.send(msg, ephemeral=True)

    @app_commands.command(name="verification-info", description="Show a member's verification profile and history.")
    @mod_only
    @app_commands.describe(member="Member to inspect")
    async def verification_info(self, interaction: discord.Interaction, member: discord.Member) -> None:
        cfg = self.db.get_config(member.guild.id)
        e = self._profile_embed(member, cfg, "Verification profile")
        rows = self.db.recent_history(member.guild.id, member.id)
        lines = [f"<t:{int(r['ts'])}:R> · `{r['event']}`" + (f" · {CAPTCHA_TYPES.get(r['captcha_type'], (r['captcha_type'],))[0]}"
                                                           if r["captcha_type"] else "") for r in rows]
        e.add_field(name="Recent events", value="\n".join(lines) or "—", inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="verification-approve", description="Approve a member waiting for moderator review.")
    @mod_only
    @app_commands.describe(member="Member to approve")
    async def verification_approve(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer(ephemeral=True)
        err = await self.force_verify(member, f"{interaction.user} (approval)")
        await interaction.followup.send(f"⚠️ {err}" if err else f"✅ Approved {member.mention}.", ephemeral=True)
