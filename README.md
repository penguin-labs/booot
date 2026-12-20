# Discord CAPTCHA bot

Six Python files, one Railway worker and an automatically created SQLite database. No separate database service or public web endpoint is required.

## Discord setup

1. Create an application at https://discord.com/developers/applications and open Bot. Enable **Server Members Intent** and save. Keep the bot token private. Message Content and Presence intents can stay off.
2. Install the app to your server with the bot and applications.commands scopes. Grant View Channels, Send Messages, Embed Links, Attach Files and Manage Roles. Include Kick Members if using kicks or moderator denial. Administrator is unnecessary.
3. Create ordinary Verified and Unverified roles. Move the bot's role above both. Use a Verified role without moderation privileges.
4. Hide member-only categories from @everyone and allow Verified to view them. Check channel overrides. New members must still see the verification channel and be able to use application commands there. Give the bot access to this channel and a private staff log channel. The bot does not change channel permissions.

## Railway

1. Extract the ZIP. Push its contents to a GitHub repository with main.py and Dockerfile at the root. Keep .env and database files out of Git.
2. In Railway create a project from the GitHub repository. Attach a volume to the service with mount path /data. Use one replica and keep sleeping disabled for continuous operation.
3. Set DISCORD_TOKEN in the service's Variables. Leave DB_PATH unset for /data/verification.db. The example .env is for local use only. Optional DEV_GUILD_ID limits command sync to one test server. Omit it for global sync.
4. Deploy. The Docker build installs Python 3.12, the image font and dependencies. The start command is python main.py. No domain, HTTP health check or port is needed.
5. Look for “Synced 22 commands” and “Ready as” in the logs. Check the volume if you see a database fallback warning. Configure the bot only after the volume is attached.

## First run

- As a server manager, run /verification-test to preview the challenges privately. This skips role changes, kicks and statistics.
- The original defaults are two stages, medium difficulty, 300 seconds per challenge and **kick after three failures**. Timeouts count toward this limit. For a gentler trial run /setfailureaction on_fail:cooldown on_timeout:retry before enabling verification.
- Run /setup with verified_role, unverified_role, verification_channel and log_channel. This enables verification for new human joins and posts the fallback button. The last three arguments are optional but recommended.
- Use /config to select a theme, challenge types, ordered stages, timeout and failure rules. Changes apply to new sessions. For review mode set a private log channel first. The Deny button kicks the member.
- Test with a consenting non-admin member. Check their DM, successful role change, access to protected channels and fallback with DMs closed. Use /verification-stats to inspect results.

## Recovery

- /verify starts a private challenge in the server. /retry replaces an active challenge and keeps failed attempts. /verification-status shows progress. Moderators can use /retry-verification to clear blocks or /verify-user to grant access manually.
- SQLite preserves settings, profile history, cooldowns and pending reviews on the mounted volume. Active challenges live in memory. After a restart use /retry in the server. The fallback panel and moderator buttons are registered at startup.
- If role changes fail, check Manage Roles and role order, then use /verify-user after fixing permissions. If no join DM arrives, check Server Members Intent, /setup, the fallback channel and the member's DM settings.

## Local run

Use Python 3.12. Copy .env.example to .env, set DISCORD_TOKEN there and keep DB_PATH=./verification.db. Run the following from the extracted folder. Stop the local copy before running the same bot on Railway.

    python -m pip install -r requirements.txt
    python main.py

References: https://docs.railway.com/volumes and https://discordpy.readthedocs.io/en/stable/intents.html
