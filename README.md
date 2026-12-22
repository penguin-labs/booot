# Booot • Pillow arcade

A Discord entertainment bot with 81 slash commands. Open **/studio** for the image picker or **/help** for a quick guide. Results are public. The person who opens a panel controls it for two minutes after the last interaction.

## Image studio

Pick any of the 40 cards or 32 effects from the menus. Each style has its own slash command too. Choose an optional member to use their display avatar. **Surprise me** switches styles and **Remix** rolls another version of randomized designs. Avatar downloads use Discord's CDN. Missing images get a smiley fallback. Font coverage varies for emoji and non-Latin scripts.

| Command | Try it |
| --- | --- |
| /wanted | Give a friend a snack bounty |
| /album | Make a record sleeve with their avatar |
| /report | Rate daydreaming and snack breaks |
| Ticket designs | Use /tour, /flight or /movie for a ticket |
| /meme | Add a caption of up to 100 characters. Long words may be shortened. |
| /wave, /dots, /glitch | Distort a photo, print it in dots or scramble its colours |
| /duel | Pick a friend for a pretend contest with random scores |
| /choose | Enter comma-separated options for a random pick |

## Arcade

- **/hunt** finds the column with the odd symbol.
- **/puzzle** turns words and their positions into picture clues.
- **/mathdash** quizzes players on the order of operations.
- **/reflex** measures time to tap after the button turns green, including network latency.

The first three games keep score across five rounds. Scores and images stay in memory on the worker. Discord messages remain in the channel.

## Hosting

Use the existing Railway service with the repository Dockerfile and one worker. The start command is `python main.py`. No database, volume or extra keys are required. Keep existing environment variables.

| Variable | Use |
| --- | --- |
| DISCORD_TOKEN | Required bot token |
| DEV_GUILD_ID | Optional single-server command sync. Leave unset for global sync. |
| LOG_LEVEL | Optional logging level, defaults to INFO |
| DB_PATH | Accepted and ignored. Existing data is left alone. |

Install the bot with the bot and applications.commands scopes. Give it View Channel, Send Messages and Attach Files. It uses no privileged intents. For an existing server, check channel access before switching. This version does not assign roles, verify members, kick members or change channel permissions. Old role gates remain in place. Sync replaces the commands in the selected scope only.

## Development

Use Python 3.12 and DejaVu Sans. Install with `python -m pip install -r requirements.txt`. Set DISCORD_TOKEN in a local .env file. Never commit it. Run `python -m unittest discover -s tests -v` for offline checks and `python main.py` to start.

Each file in cards/ defines a layout, headline, badge and text pool. Each filters/ recipe selects a Pillow operation and optional gradient. Each puzzles/ entry defines a picture clue and four possible answers. Restart to reload edited JSON.
