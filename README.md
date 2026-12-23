# Booot • Discord community tools

Open **/help** or **!help** for the illustrated menu. Use **@Booot help** if ordinary prefixes are unavailable. The worker uses Python, discord.py, SQLite and Pillow.

![Server overview, command guide, member profile, case receipt, XP card and welcome banner](docs/preview.webp)

## First run

1. Keep your existing Railway service and DISCORD_TOKEN. Use one replica and mount a persistent volume at /data or the directory containing your DB_PATH. Without persistent storage, redeploying can lose settings, cases, scores, tickets, reminders and custom commands.
2. Install the bot and applications.commands scopes. Start with View Channel, Send Messages and Attach Files. Grant feature permissions only where needed.
3. For ordinary **!** commands enable Message Content Intent under [Discord Developer Portal](https://discord.com/developers/applications) → application → Bot. For greeting cards enable Server Members Intent. Restart after changes. The worker checks the application flags before connecting. Slash commands and direct bot mentions work without those switches.
4. Check for the sync and Ready logs. Use /setup status. Choose a private staff channel with /setup logs and review who can read it. Enable features per server. Everything that automatically deletes messages starts off.
5. Try /server, /profile and /color. In a test channel try /poll and /ticket open before announcing these to members.

No new environment variables. DISCORD_TOKEN is required. Optional DEV_GUILD_ID scopes command sync and prefix handling to a test server. LOG_LEVEL defaults to INFO. DB_PATH defaults to /data/verification.db for compatibility. New hub_ tables are separate from legacy data. This version does not manage old verification roles or access gates.

## Staff tools

| Commands | Permissions and behaviour |
| --- | --- |
| /mod warn, note, history, case | Moderate Members. Warnings attempt a DM. Notes and cases are private to staff. |
| /mod timeout, restore | Both staff and bot need Moderate Members. Timeout duration is in minutes. |
| /mod kick, ban, unban | Corresponding kick or ban permission. Removal requires confirmation. Ban preserves chat history. |
| /mod slowmode | Manage Channels. Set seconds to 0 to disable. |
| /mod purge | Manage Messages and Read Message History. Checks the last 1–100 messages and skips pins and messages older than 13 days. |
| /automod | Manage Server and Manage Messages. Bot needs Manage Messages. Toggle flood or mass-mention deletion for the current channel. Staff with Manage Messages are exempt. Turn both off to disable. |
| /setup logs, levels, status | Manage Server. Omit the logs channel to disable staff reports. |
| /welcome | Manage Server. Choose a channel for member banners or leave it blank to disable. |

Moderator and bot roles must outrank the target. Prefix staff actions **!warn @member reason** and **!timeout @member 5 reason** are public in the channel where typed. Use slash commands for private responses. AutoMod records deletions in case history. Flood mode drops the sixth and subsequent messages within five seconds per member per channel. Mass mentions count six or more distinct user IDs.

## Community tools

- **/roles offer** requires Manage Roles and Manage Server. Use a cosmetic role below staff and bot roles with no permissions or channel grants. The bot needs Manage Roles. Members use /roles list and /roles toggle. Review roles before changing permissions, as withdrawing one does not remove existing assignments.
- **/ticket open** starts a private, non-invitable thread in the current text channel. The requester and staff with Manage Threads can access it. Grant the bot Create Private Threads, Send Messages in Threads and Manage Threads. Staff use /ticket list in the parent channel. /ticket close archives and locks the thread. No transcript is exported.
- **/poll** takes 2–10 comma-separated choices and needs Send Polls. **/remind add**, list and cancel handle up to 20 private reminders per user. Delivery requires open DMs. Closed DMs discard the reminder.
- **/rank** and **/leaderboard** use opt-in XP. Eligible messages in public text channels earn 10 XP at most once per minute per server. Scores use member IDs and timestamps. The bot stores no message history. Each level takes 500 XP.
- **/studio** offers 40 posters and 32 effects. **/meme**, **/duel**, **/reflex**, **/hunt**, **/puzzle**, **/mathdash** and **/choose** remain available.

## Commands and shortcuts

118 executable slash paths share 97 top-level registrations. Prefix support uses a separate dispatcher with a shared limit of four calls per member per server in ten seconds.

Managers can use **/cmd save** with a name such as **rules** and a response like **Welcome {user} to {server}. Please read the pinned message in {channel}.** Members can then type **!rules**, **!cmd rules** or **/cmd run**. Browse with **!commands** or **/cmd list**. Built-in names win collisions. Remove a custom response with **/cmd delete**. Responses are plain templates, with mentions suppressed.

| Prefix examples | What they do |
| --- | --- |
| !server, !profile @member, !avatar, !ping, !rank | Server info and member utilities |
| !wanted @member, !comic, !meme hello | Studio styles and captions |
| !zones kolkata | Find matching timezone identifiers |
| !time-asia-kolkata | Current local time |
| !when-asia-kolkata 2027-02-01 18:30 | Render a local event time in each reader's Discord timezone |
| !local-asia-kolkata 1800000000 | Convert Unix seconds to a city clock |
| !units, !convert km mi 10, !km-to-mi 10 | List units or convert between compatible units |

The tested catalog contains 86 base and image shortcuts, 630 unit pairs and 1,470 timezone shortcuts. Regional names include aliases and vary with the installed timezone database. The worker generates the lookup tables at startup. These are variants of shared tools. Server-defined responses are additional.

## Development

Use Python 3.12, DejaVu Sans and system tzdata. The Dockerfile installs the runtime dependencies. For local runs use a writable DB_PATH such as ./local.db and keep .env private.

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    python -m docs.preview
    python main.py

The offline suite mocks Discord sync. Test live permissions and member events in a test guild before broad deployment. Back up the volume before moving services. Cases and custom responses persist until removed from storage.
