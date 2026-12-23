# SocialCanvas — Discord's visual social feed

A photo-first, Instagram-like experience inside Discord. **Five commands**, a button-driven gallery, personal recommendations, trending stories, rich Pillow graphics, and persistent **SQLite** storage.

## Quick start

Open **/help** for an illustrated interactive guide with buttons to launch For You, Trending, posting tips and privacy controls.

- **/feed** — For You (recommended default), Trending, Explore All (latest globally eligible posts), My Server, Following, Saved, and My Posts. Search with the optional topic field. Browse with Previous/Next and refresh when new posts arrive.
- **/post** — Publish a photo, a caption, or both. **Global sharing defaults to ON for new participating servers.** Set **public:false** to share in the home server only. Images up to 8 MB are re-encoded and stored in SQLite.
- **/profile** — Illustrated author card showing posts, received likes, followers and a three-post preview.
- **/settings** — Admin permissions: enable/disable posting, allow/restrict globally discoverable posts, review reports, hide or restore posts.
- **/help** — Visual guide and shortcuts, plus explanation of global versus local audience.

### Interactive feed controls

Like, bookmark, follow creators, comment in a modal, view comments, report a post, delete your own post, mute a creator, dismiss content with **Not interested**, explore topic counts, and switch between seven feed modes. Text stories can be created via **Share Text**: a modal explicitly asks whether the audience is **global** (default) or **server**.

### Recommendation algorithm

For You ranks up to 500 recent visible candidate posts based on freshness, logarithmically capped likes and comments, themes matching your **explicit** likes/saves, and followed authors. A small stable day-specific random term surfaces variety. It limits each author to two posts during the first 20 recommendations, reducing spam and domination. Trending uses the same private-safe visibility filtering, but only includes posts from the last seven days and weighs engagement and freshness.

No demographic profiling or message-content scraping. Explicit **Not interested** skips and creator mutes shape your recommendations. **Explore All** keeps a straightforward newest-first view; My Server is local.

### Global sharing and privacy

**New servers** have global discovery enabled by default. New /post submissions and text stories are globally visible by default **with clear audience controls**. Discord users in other servers running the same bot can view these public posts even if they are not members of the origin server. Private posts are visible only inside their original server.

**Existing servers with a saved public:false setting remain opted out after upgrade**, avoiding silently overriding an admin decision. A manager can enable cross-server sharing with **/settings public:true**. This does **not** make existing private posts global. **/settings public:false** turns off the server's public visibility and blocks new global posts; **/post public:false** makes an individual post local.

Unlike other Discord bots, posts are not broadcast into random channels or unsolicited DMs. Users open the feed voluntarily. Reports go to the original server's moderation queue.

## Railway and SQLite

The existing **DISCORD_TOKEN** works unchanged. **DB_PATH** is optional; without it, the bot uses **/data/verification.db** if /data exists, or **./social.sqlite3** otherwise. Other optional existing variables: DEV_GUILD_ID and LOG_LEVEL.

Use **one replica** and mount a Railway persistent volume at /data (or the directory containing DB_PATH). Otherwise database contents can be lost during redeployments. No external database service or API key is needed. All new schema tables are prefixed **s_** and do not delete previous bot tables.

Run with Python 3.12, discord.py and Pillow. Use application commands/bot scopes. No Message Content or Server Members privileged intents required.

Local tests:

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python main.py

Views last ten minutes; reopen /feed afterward. Uploaded images are constrained and re-encoded, but all media remains in SQLite until its post is deleted. Before opening to a large community, establish content and retention rules, backup procedures and moderation staffing. The recommendation algorithm is a transparent heuristic, not machine learning.
