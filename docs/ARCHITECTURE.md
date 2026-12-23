# Orbit architecture

Orbit is opt-in by design. Owners advertise only their own server. Campaigns and feeds are independent: a server can appear in the directory without subscribing to external advertisements.

## Modules

- main.py — one Discord worker, bot startup and command sync.
- settings.py — accepted categories, graphic art directions, invite parsing and sanitization.
- storage.py — SQLite tables with the orbit_ namespace to preserve older data.
- campaign.py — owner-controlled campaign lifecycle.
- explore.py — private discovery with user requested links and human-readable reporting.
- feed.py — opt-in channel digest, never unsolicited DM or broad broadcast.
- partner.py — manually accepted collaboration relationships and approval.
- visuals.py — twelve separate Pillow composition systems plus analytics, guide and collage.
- ui.py — transient interaction views with owner checks and async rendering.
- creative.py — loads a 3,200-file category-specific inspiration corpus.
- tests/ — logic, serialization, graphic output and command registration.

## Important constraints

- Native Discord application commands, without message content or member intents.
- DISCORD_TOKEN, optional DB_PATH, DEV_GUILD_ID, LOG_LEVEL: same variables as earlier deployments.
- SQLite should be backed by a Railway volume and one active bot replica.
- Staff can stop feeds and hide listings. At least 6 hours between curated digest posts.
- A spotlight is only a ranking preference when two campaigns have the same exposure; it never sends a bump.
- Invite link checks verify guild ID before accepting or revealing.
- No promise of real member joins from cards: recorded signals are card displays and requests for invite links.
- Files in packs/ideas are content assets used by /campaign ideas and the Studio remix function.
- If Discord disallows an invite or a server leaves the network, the listing may remain stored but will not pass integrity checks when requested.
