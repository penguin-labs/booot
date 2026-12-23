# SocialCanvas — Instagram-inspired visual feed for Discord

A complete replacement for the previous advertisement bot. **Four slash commands**, a photo-first interface, persistent SQLite content, and rich buttons and modals. No separate web front end or API service is required.

## What you can do

**/feed** opens a private interactive feed with next/previous navigation, likes, bookmarks, follows, comments and reporting. Switch between **Home** (this server), **Explore** (this server plus explicitly public posts from other opted-in servers), **Following**, **Saved** and **My Posts**. Filter by topic. Refresh for new posts. Use **Share Text** in the feed for a text-only story.

**/post** publishes a photo, caption, or both. Upload a PNG, JPEG, WebP or GIF (first frame) up to 8 MB. Images are resized, sanitized and re-encoded to JPEG before storing inside SQLite. Use the optional **public** switch to opt into cross-server Explore **only if the server manager also enables public posts**.

**/profile** displays a Pillow-generated profile banner, activity statistics and a three-picture grid.

**/settings** (Manage Server permission) lets administrators enable or pause posting, opt the server in or out of public discovery, review member reports, and hide or restore posts by ID.

There are **six graphic styles** for text posts (neon orbits, editorial paper, underwater dots, sunset, brutalist and floral), plus a photo-first card layout. All posts are rendered into attractive cards in Discord, with thumbnail previews and interactive controls.

## Start on Railway

Use the **existing** service with the Dockerfile and the current four environment variable names. Only DISCORD_TOKEN is required:

- DISCORD_TOKEN — existing Discord bot token
- DB_PATH — existing persistent SQLite path, defaults to /data/verification.db when a /data volume exists
- DEV_GUILD_ID — optional guild ID for immediate command sync in a test server
- LOG_LEVEL — optional log verbosity

**Mount a persistent Railway volume at /data** (or the parent of your custom DB_PATH) and run just **one replica**. SQLite survives redeploys when the database file is on persistent storage. The database uses **s_ prefixed tables**, so old verification, advertising and utility tables remain intact; new bot commands no longer use them.

Enable the **bot** and **applications.commands** scopes. Permissions: View Channel, Send Messages, Attach Files; users must have Use Application Commands. The bot needs no privileged **Message Content** or **Server Members** intents.

Start with **/feed** or **/post**. By default, publishing is enabled in a server, but cross-server discovery is **off**. A manager may turn it on with **/settings public:true**.

### Feed interactions

- Previous / Next — navigate up to 100 recent posts.
- Like / Save / Follow — persisted and toggleable.
- Comment — opens a Discord modal; Comments shows up to 12 latest comments.
- Report — opens a reason modal; moderators review with /settings action:reports.
- Delete — author or server moderator confirms deletion. Images, reactions, reports and comments are removed together.
- Feed selector — Home, Explore, Following, Saved, My Posts.
- Refresh — get newly submitted posts.
- Share Text — submit a text-only post using a modal.

### Privacy and moderation

Everything is opt-in at the right level. Home posts stay in the originating Discord server, and images do **not** become global automatically. Public posts may be displayed in other servers that use the bot once the originating server enables public discovery. Reports are held for the original server's managers. Cross-server users cannot view a private source guild's posts, including through Saved or Following. No server joins, direct messages, member scraping, unsolicited advertising, or external image hosting.

SQLite stores user IDs, authors' display names, captions, comments, reactions, public setting and **JPEG bytes**. Text post rate limit: six posts per hour and 24 per day per user per server. Comments have a per-post 10-second cooldown. **All post data is retained until deletion**, so add a privacy/retention policy before public launch. Avoid storing secrets in posts. Back up the volume as appropriate.

### Limitations

Discord is not a full-screen Instagram client. The feed uses interactive Discord messages, buttons and modals; it does not support native infinite swipe gestures or video playback. Views expire after ten minutes; run /feed to reopen. No content recommendation ML, video storage or website is included.

## Development

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python main.py

Python 3.12, discord.py and Pillow are used. CI compiles Python and runs automated offline tests. Live Discord and Railway behavior must be tested separately.
