# Booot Orbit — an opt-in Discord discovery network

**Not another bump spam bot.** Orbit helps server owners make **beautiful unique ads**, find complementary communities, form mutually accepted partnerships and run curated recommendations in *channels they explicitly authorize*. No unsolicited DMs, scraping members, paid boosts or automated crossposting to unapproved places.

## Highlights

- **12 actually different Pillow layouts**, not one recolored template: neon rings, offset editorial paper, cosmic star fields, blocky pixel panels, bento layout, retro terminal, sunset skyline, glass cards, monochrome print, botanical petals, brutalist graphics and record-store retro.
- **3,200 hardcoded, individually usable creative idea packs**: 200 for each of 16 categories. Each contains a headline, a short ad hook and a design note. Ideas are loaded on demand, not turned into Python modules.
- **Campaign studio** with interactive theme dropdown and copy remix, linked to your existing server icon. Campaign text, tags, category, invite and theme persist in SQLite.
- **Fair discovery**: filtered by category and optional tag, blocked servers excluded, low exposure listings get priority. Spotlights break ties but never initiate messages.
- **Invite integrity**: the campaign's official Discord invite is checked to belong to the listing server at creation and whenever a member requests it. Links appear only in a user's private interaction.
- **Opt-in feed**: a server manager designates one channel and a digest interval of 6–168 hours. Up to three validated listings appear in a custom collage. **Nothing posts without an explicit opt-in.**
- **Collaboration inbox**: owners propose, review and accept partnerships manually. Accepted partners can be featured in that server's opted-in digest channel, at most once per day.
- **Reports and owner moderation**: report listings, block servers, and use bot-owner-only /safety queue and /safety hide. No public accusations or automatic punishment.
- **Private metrics**: campaign card displays and link requests, never fabricated joins or estimated engagement.

## Slash commands

| Group | Commands |
| --- | --- |
| Campaign | /campaign create, edit, style, studio, preview, stats, pause, spotlight, ideas |
| Directory | /discover, /network, /guide, /block, /report |
| Feeds | /feed enable, disable, preview, post |
| Collaboration | /partner propose, inbox, reply, list, feature |
| Owner safety | /safety queue, hide |

## Setup on Railway

1. Keep the same existing **DISCORD_TOKEN**, **DB_PATH**, **DEV_GUILD_ID** and **LOG_LEVEL** variables; no new secrets or services are required. Only DISCORD_TOKEN is required.
2. Set Railway to build the included Dockerfile, start with **python main.py**, one replica, and mount a persistent volume under /data (or the folder of your existing DB_PATH). The app uses new **orbit_** tables; previous tables remain untouched.
3. In Discord invite the bot using **bot** and **applications.commands** scopes. The bot initially needs View Channel, Send Messages and Attach Files, with access granted to the digest channel.
4. Run /campaign create using an invite **from that same server**, a concise description, a category, comma-separated tags and a theme.
5. Run /campaign studio to design an ad. Save a layout through /campaign style. Try /discover to browse other enrolled communities.
6. Optional: **/feed enable** requires Manage Server and Manage Channels in the channel chosen. To stop immediately, use /feed disable. Server admins explicitly decide if and where anything is posted.

The bot needs **no Message Content or Members privileged intents**. No prefix spam. If DEV_GUILD_ID is set, it syncs in that guild for fast testing; leave unset for global commands.

### Privacy, moderation and platform limits

This network only advertises servers that opted in. Owners cannot advertise other servers, use @everyone in ads, or send unsolicited DMs. The bot never requests server member lists. Digest interval minimum is six hours. Campaign exposure counts record rendered cards, not verified human visits. Report details and Discord IDs are stored until manually cleared. Review Discord platform policies before listing any sensitive or age-restricted communities.

Existing server-specific channel roles and permission gates are not changed.

### Local testing

Requires Python 3.12, Pillow, discord.py and DejaVu Sans. Run:

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python main.py

For local development, DB_PATH=./orbit.sqlite3 avoids writing to /data. Never commit a real .env or bot token.
