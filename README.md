# SocialCanvas — Image-first Discord social network

An Instagram-inspired visual feed **inside Discord**. **Everyone in a channel can see the post cards**, and anyone can like, bookmark, follow, comment, mute or report a visible post. The user who opened the feed controls Next/Previous to avoid navigation fights.

The visual feed uses **Pillow-rendered PNG attachments with vector icons** (heart, chat, bookmark, globe, camera, sparkle and more). It deliberately does **not** use the ordinary Discord Embed card template or an external website. The custom card art includes photo framing, paper-style text designs, vector symbols, typography and high-resolution image layouts.

## Five commands

| Slash command | Description |
|---|---|
| /help | Public illustrated guide with shortcuts and privacy settings |
| /feed | Public image gallery; For You recommendations (default), Trending, Explore All, My Server, Following, Saved, My Posts |
| /post | Public image post preview with photo or text, topic and audience. Global by default for new participating servers; `public:false` keeps it local |
| /profile | Public illustrated profile, latest images, likes and followers |
| /settings | Private manager-only controls: disable publishing, global visibility, review reports, hide/restore posts |

Use **Share Text** from the gallery for a story without a photo. The modal asks for **global** (default) or **server** audience. Its resulting Pillow post appears publicly in the Discord channel. /feed and /profile responses are also visible to everyone. Every public interaction updates the original visual card while action-specific errors, reports, and admin controls remain private.

## Recommendation algorithm

For You ranks visible posts based on recency, capped like/comment activity, explicitly liked and bookmarked topics, followed authors, and small deterministic variation. It limits early recommendations from the same author. Trending weighs engagement and age within the past seven days. Explore All is chronological. "Not interested" and "Mute creator" persist **per user**, so they do not affect others.

The visibility filter is applied **before ranking**. Posts belonging to a server with disabled global sharing never leak through recommendations. A server-only post stays local.

## Cross-server discovery

**New servers have global sharing enabled by default, and new posts are global by default.** Every public post is visible in SocialCanvas feeds in other servers running the same bot. The /post command shows `public:true` by default and can be overridden by `public:false`.

**Existing servers that explicitly disabled cross-server sharing retain that setting** after this update. An admin can use `/settings public:true` to join the global network. This does not make previously private posts public. Admins can disable visibility again; that immediately hides their posts from other servers.

No unsolicited DMs, automatic server/channel broadcasts or cross-post spam. Members access the feed voluntarily. Images and text shared publicly are discoverable by users from other Discord servers connected to the bot, which is made clear in the Help menu.

## SQLite and Railway

**No new env variables.** `DISCORD_TOKEN` is required. `DB_PATH` is optional; if omitted, uses `/data/verification.db` when the folder exists, otherwise `./social.sqlite3`. Optional `DEV_GUILD_ID` and `LOG_LEVEL` are supported as before.

Keep a persistent Railway volume mounted at `/data` and run one worker replica. SQLite stores user IDs, profile names, post text, re-encoded image bytes, likes, bookmarks, follows, comments, skips, mutes and reports. Posts can be deleted, and moderators can hide/restores posts. All media remains in the DB until deleted.

Python 3.12, discord.py, Pillow and python-dotenv. No Message Content or Server Members privileged intents. Set View Channel, Send Messages, Attach Files and Use Application Commands. Each interactive view expires after ten minutes; use /feed to create another.

## Run tests

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python main.py

Tested by GitHub Actions. A successful CI run is not proof of a live Discord/Railway deployment. Establish content moderation and data-retention rules before a large public launch.
