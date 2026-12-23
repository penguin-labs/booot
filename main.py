"""SocialCanvas — Instagram-inspired visual feed inside Discord, powered by SQLite."""
import logging
import os
import re

import discord
from discord import app_commands as app
from discord.ext import commands
from dotenv import load_dotenv

from storage import Store,db_path,VALID_MODES
from media import from_attachment
from views import Feed,avatar_bytes,render_png
import art

load_dotenv()
log=logging.getLogger("socialcanvas")
TOPIC=re.compile(r"^[a-z0-9_-]{1,24}$")

@app.guild_only()
class SocialHub(commands.Cog):
    def __init__(self,bot):
        self.bot=bot

    @app.command(description="Swipe through posts, likes, saves, follows and comments")
    @app.checks.cooldown(2,8)
    @app.choices(mode=[app.Choice(name=x.title(),value=x) for x in VALID_MODES])
    async def feed(self,i:discord.Interaction,mode:str="for_you",topic:str=""):
        topic=topic.strip().lower().lstrip("#")
        if topic and not TOPIC.fullmatch(topic):
            return await i.response.send_message("Topic must be 1–24 letters, digits, _ or -.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        await Feed(self.bot,i.guild_id,i.user.id,mode,topic).draw(i)

    @app.command(description="Share a photo or story globally by default; set public:false to keep it in this server")
    @app.checks.cooldown(2,15)
    async def post(self,i:discord.Interaction,caption:str="",photo:discord.Attachment=None,
                   topic:str="",public:bool=True):
        text=" ".join(caption.strip().split())
        topic=topic.strip().lower().lstrip("#")
        if len(text)>700:
            return await i.response.send_message("Captions can be up to 700 characters.",ephemeral=True)
        if topic and not TOPIC.fullmatch(topic):
            return await i.response.send_message("Use a short topic with letters, digits, _ or -.",ephemeral=True)
        if not text and not photo:
            return await i.response.send_message(
                "Add a photo or caption. For a text-only story, tap **Share Text** in /feed.",
                ephemeral=True
            )
        await i.response.defer(ephemeral=True,thinking=True)
        try:
            pixels=await from_attachment(photo)
            post_id=self.bot.store.publish(i.guild_id,i.user.id,i.user.display_name,
                                           text,topic,pixels,public)
        except ValueError as e:
            return await i.followup.send(str(e),ephemeral=True)
        record=self.bot.store.eligible(post_id,i.guild_id)
        if not record:
            return await i.followup.send("Post saved but unavailable. Ask a moderator to check feed settings.",ephemeral=True)
        card=await render_png(
            art.post_card,record,pixels,await avatar_bytes(self.bot,i.user.id),
            False,False,False,0,1
        )
        await i.followup.send(
            f"**Published post #{post_id}** to {'the global network 🌐' if public else 'this server only 🔒'}! "
            "Use /feed to browse, edit reactions or leave comments.",
            file=card,ephemeral=True
        )

    @app.command(description="Illustrated guide, privacy explanation and instant feed shortcuts")
    async def help(self,i:discord.Interaction):
        from views import HelpPanel
        await i.response.defer(ephemeral=True,thinking=True)
        panel=HelpPanel(self.bot,i.user.id,i.guild_id)
        f=await render_png(art.help_card)
        panel.message=await i.edit_original_response(
            content="**Welcome to SocialCanvas.** Choose a shortcut below.",
            attachments=[f],view=panel
        )

    @app.command(description="Your Instagram-style profile card with posts and activity")
    @app.checks.cooldown(2,8)
    async def profile(self,i:discord.Interaction,member:discord.Member=None):
        u=member or i.user
        s=self.bot.store
        stats=s.profile(i.guild_id,u.id)
        photos=s.rows("""SELECT id,caption,photo FROM s_posts
             WHERE guild=? AND author=? AND hidden=0 ORDER BY id DESC LIMIT 3""",
             i.guild_id,u.id)
        await i.response.defer(ephemeral=True,thinking=True)
        f=await render_png(art.profile_card,u.display_name,stats,photos,
                           await avatar_bytes(self.bot,u.id))
        await i.followup.send(file=f,ephemeral=True)

    @app.command(description="Manage posting, global discovery and reported posts")
    @app.choices(action=[app.Choice(name=t.title(),value=t)
                         for t in ("show","reports","hide","restore")])
    @app.checks.has_permissions(manage_guild=True)
    async def settings(self,i:discord.Interaction,action:str="show",post_id:int=0,
                       enabled:bool=None,public:bool=None):
        store=self.bot.store
        if action not in ("show","reports","hide","restore"):
            return await i.response.send_message(
                "Valid actions: show, reports, hide, restore.",ephemeral=True
            )
        if action=="show":
            config=store.configure(i.guild_id,enabled,public)
            return await i.response.send_message(
                "**SocialCanvas settings**\n"
                f"Posting: **{'enabled' if config['enabled'] else 'disabled'}**\n"
                f"Public Explore: **{'enabled' if config['public'] else 'disabled'}**\n"
                "New servers start with cross-server discovery on, and posts are global by default. "
                "Existing servers that previously disabled discovery stay opted out until changed. "
                "Members can use /post public:false to post locally. "
                "Image content is stored in SQLite.\n"
                "To review reports: /settings action:reports. To hide a post: /settings action:hide post_id:123",
                ephemeral=True
            )
        if action=="reports":
            rows=store.reports(i.guild_id)
            msg="\n".join(f"**Report #{x['id']}** · post #{x['post']} · "
                          f"user {x['reporter']}\n{discord.utils.escape_markdown(x['reason'])[:220]}"
                          for x in rows)
            return await i.response.send_message(
                msg[:1900] or "No reports for this server.",ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none()
            )
        if post_id<=0:
            return await i.response.send_message("Enter a valid post ID.",ephemeral=True)
        changed=store.hide(post_id,i.guild_id,action=="hide")
        await i.response.send_message(
            "Post moderation updated." if changed else "Post not found in this server.",
            ephemeral=True
        )

class SocialBot(commands.Bot):
    def __init__(self,path=None):
        intents=discord.Intents.none()
        intents.guilds=True
        super().__init__(
            command_prefix=commands.when_mentioned,
            help_command=None,intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),
            activity=discord.Activity(type=discord.ActivityType.watching,
                                      name="/feed • Share your moments")
        )
        self.path=path
        self.store=None
        self.tree.on_error=self.on_app_error

    async def setup_hook(self):
        self.store=Store(self.path or db_path())
        await self.add_cog(SocialHub(self))
        gid=int(os.getenv("DEV_GUILD_ID") or 0)
        if gid:
            guild=discord.Object(id=gid)
            self.tree.copy_global_to(guild=guild)
            synced=await self.tree.sync(guild=guild)
        else:
            synced=await self.tree.sync()
        log.info("Synced %s social commands",len(synced))

    async def on_ready(self):
        log.info("SocialCanvas is online as %s",self.user)

    async def on_app_error(self,i,error):
        if isinstance(error,app.CommandOnCooldown):
            text=f"Try again in {error.retry_after:.1f} seconds."
        elif isinstance(error,app.MissingPermissions):
            text="You need Manage Server to change social settings."
        elif isinstance(getattr(error,"original",None),discord.Forbidden):
            text="Missing permissions to perform that action."
        else:
            log.exception("Slash command failed: %s",error)
            text="Something went wrong. Please try again or ask an admin to check the logs."
        try:
            if i.response.is_done():
                await i.followup.send(text,ephemeral=True)
            else:
                await i.response.send_message(text,ephemeral=True)
        except discord.HTTPException:
            pass

    async def close(self):
        await super().close()
        if self.store:
            self.store.close()
            self.store=None

if __name__=="__main__":
    token=os.getenv("DISCORD_TOKEN","").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN is missing. Keep your current Railway variable.")
    logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO").upper())
    SocialBot().run(token,log_handler=None)
