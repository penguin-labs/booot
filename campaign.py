"""Owner-created listings, ideas and art previews."""
import asyncio
import discord
from discord import app_commands as app
from discord.ext import commands
import creative
import visuals
from settings import CATEGORIES,THEMES,clean,tags,invite_code
from ui import Studio,guild_icon,png

async def owner_required(i):
    if i.user.guild_permissions.manage_guild:
        return True
    raise app.MissingPermissions(["manage_guild"])

@app.guild_only()
class Campaign(commands.GroupCog,group_name="campaign",group_description="Create and run your server's discovery campaign"):
    def __init__(self,bot):
        self.bot=bot

    @app.command(description="List your server using one of its own valid Discord invites")
    @app.check(owner_required)
    @app.choices(category=[app.Choice(name=c.title(),value=c) for c in CATEGORIES])
    @app.choices(theme=[app.Choice(name=t.title(),value=t) for t in THEMES])
    async def create(self,i:discord.Interaction,invite:str,description:app.Range[str,20,250],
                     category:str,tag_list:app.Range[str,1,100],theme:str="neon"):
        code=invite_code(invite)
        if not code or category not in CATEGORIES or theme not in THEMES:
            return await i.response.send_message("Use a Discord invite, valid category and theme.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        try:
            check=await asyncio.wait_for(self.bot.fetch_invite("https://discord.gg/"+code),timeout=10)
        except (discord.HTTPException,TimeoutError):
            return await i.followup.send("That invite couldn't be verified. Create a working invite in this server.",ephemeral=True)
        if not check.guild or check.guild.id!=i.guild_id:
            return await i.followup.send("The invite must belong to this server.",ephemeral=True)
        summary=clean(description,250)
        tag_string=tags(tag_list)
        if len(summary)<20 or not tag_string:
            return await i.followup.send("Add a meaningful description and at least one valid tag.",ephemeral=True)
        self.bot.store.upsert(i.guild_id,clean(i.guild.name,70),summary,category,tag_string,
                              "https://discord.gg/"+code,theme)
        ad=self.bot.store.get(i.guild_id)
        f=await png(visuals.card,ad,await guild_icon(self.bot,i.guild_id),description=ad["name"]+" campaign")
        await i.followup.send("**Your opt-in listing is live.** Use /campaign studio to try other designs.",file=f,ephemeral=True)

    @app.command(description="Edit existing campaign text, category or tags")
    @app.check(owner_required)
    async def edit(self,i:discord.Interaction,name:str="",description:str="",category:str="",tag_list:str="",invite:str=""):
        old=self.bot.store.get(i.guild_id)
        if not old:return await i.response.send_message("Start with /campaign create.",ephemeral=True)
        edits={}
        if name:
            x=clean(name,70)
            if len(x)<3:return await i.response.send_message("Name is too short.",ephemeral=True)
            edits["name"]=x
        if description:
            x=clean(description,250)
            if len(x)<20:return await i.response.send_message("Descriptions must be at least 20 characters.",ephemeral=True)
            edits["summary"]=x
        if category:
            if category.lower() not in CATEGORIES:
                return await i.response.send_message("Choose one of: "+", ".join(CATEGORIES),ephemeral=True)
            edits["category"]=category.lower()
        if tag_list:
            t=tags(tag_list)
            if not t:return await i.response.send_message("Use comma-separated text tags.",ephemeral=True)
            edits["tags"]=t
        if invite:
            code=invite_code(invite)
            if not code:return await i.response.send_message("Use an official Discord invite URL.",ephemeral=True)
            await i.response.defer(ephemeral=True)
            try:check=await asyncio.wait_for(self.bot.fetch_invite("https://discord.gg/"+code),timeout=10)
            except (discord.HTTPException,TimeoutError):
                return await i.followup.send("Invite couldn't be verified.",ephemeral=True)
            if not check.guild or check.guild.id!=i.guild_id:
                return await i.followup.send("The invite must be for this server.",ephemeral=True)
            edits["invite"]="https://discord.gg/"+code
        if not edits:
            return await (i.followup.send if i.response.is_done() else i.response.send_message)("No changes supplied.",ephemeral=True)
        self.bot.store.update(i.guild_id,edits)
        await (i.followup.send if i.response.is_done() else i.response.send_message)("Campaign updated.",ephemeral=True)

    @app.command(description="Change the campaign's saved Pillow theme")
    @app.check(owner_required)
    @app.choices(theme=[app.Choice(name=t.title(),value=t) for t in THEMES])
    async def style(self,i:discord.Interaction,theme:str):
        if not self.bot.store.update(i.guild_id,{"theme":theme}):
            return await i.response.send_message("Create your campaign first.",ephemeral=True)
        await i.response.send_message(f"Saved theme: **{theme.title()}**.",ephemeral=True)

    @app.command(description="Interactive studio with 12 unique graphic layouts and copy ideas")
    @app.check(owner_required)
    async def studio(self,i:discord.Interaction):
        ad=self.bot.store.get(i.guild_id)
        if not ad:return await i.response.send_message("Use /campaign create first.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        await Studio(self.bot,i.user.id,ad).show(i)

    @app.command(description="See the campaign's public ad card privately")
    async def preview(self,i:discord.Interaction):
        ad=self.bot.store.get(i.guild_id)
        if not ad:return await i.response.send_message("Nothing to preview. Ask an admin to run /campaign create.",ephemeral=True)
        await i.response.defer(ephemeral=True,thinking=True)
        await i.followup.send(file=await png(visuals.card,ad,await guild_icon(self.bot,i.guild_id),
                                  description="Preview: "+ad["name"]),ephemeral=True)

    @app.command(description="Pause or resume your listing without deleting settings")
    @app.check(owner_required)
    async def pause(self,i:discord.Interaction,visible:bool):
        if not self.bot.store.update(i.guild_id,{"live":int(visible)}):
            return await i.response.send_message("No campaign exists.",ephemeral=True)
        await i.response.send_message("Campaign is now "+("public." if visible else "hidden."),ephemeral=True)

    @app.command(description="Fair rotation spotlight every six hours; never sends spam")
    @app.check(owner_required)
    async def spotlight(self,i:discord.Interaction):
        result=self.bot.store.boost(i.guild_id)
        if result is None:
            return await i.response.send_message("Create and enable your listing first.",ephemeral=True)
        if result:
            return await i.response.send_message(f"Next spotlight <t:{result}:R>.",ephemeral=True)
        await i.response.send_message("**Spotlight refreshed!** Your listing is favored when exposure counts tie. No messages were broadcast.",ephemeral=True)

    @app.command(description="Visual report of your campaign's views and invite requests")
    @app.check(owner_required)
    async def stats(self,i:discord.Interaction):
        ad=self.bot.store.get(i.guild_id)
        if not ad:return await i.response.send_message("No listing exists.",ephemeral=True)
        await i.response.send_message(file=await png(visuals.metrics,ad,description="Campaign engagement totals"),ephemeral=True)

    @app.command(description="Draw three ready-to-customize taglines from the idea library")
    async def ideas(self,i:discord.Interaction):
        ad=self.bot.store.get(i.guild_id)
        cat=ad["category"] if ad else "community"
        options=creative.ideas(cat,3)
        if not options:return await i.response.send_message("No ideas found.",ephemeral=True)
        await i.response.send_message(
            "**Ideas for "+cat.title()+"**\n"+
            "\n".join(f"**{j+1}. {x['headline']}** — {x['hook']}\nArt note: {x['art_note']}" for j,x in enumerate(options)),
            ephemeral=True,allowed_mentions=discord.AllowedMentions.none()
        )
