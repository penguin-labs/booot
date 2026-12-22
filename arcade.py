"""Five-round visual games. Each message owns an independent deck and score."""

import random

import discord
from discord import app_commands
from discord.ext import commands

from canvas import INK, PALETTES, WHITE, frame, label
from library import PUZZLES
from mixer import Panel, limit, picture


def question(mode, deck):
    if mode == "puzzle":
        item = deck.pop()
        answers = [item["answer"], *item["decoys"]]
        random.shuffle(answers)
        return item["rows"], answers, answers.index(item["answer"])
    if mode == "hunt":
        return (
            random.choice(
                [("O", "Q"), ("B", "8"), ("E", "F"), ("P", "R"), ("M", "N"), ("5", "S")]
            ),
            ["A", "B", "C", "D"],
            random.randrange(4),
        )
    a, b = random.randint(3, 19), random.randint(4, 16)
    c = random.randint(2, 12)
    total = a + b * c
    answers = [total] + random.sample([total + i for i in range(-8, 9) if i], 3)
    random.shuffle(answers)
    return [f"{a} + {b} × {c}"], list(map(str, answers)), answers.index(total)


def board(mode, number, score, clue, key):
    title = {
        "hunt": "Find the odd column",
        "puzzle": "Read the clue",
        "mathdash": "Mental math",
    }[mode]
    im, d = frame(title, f"{number} / 5", PALETTES[(number - 1) % 4])
    d.rounded_rectangle((48, 136, 952, 449), 24, fill=INK)
    if mode == "hunt":
        odd = random.randrange(16)
        for col in range(4):
            x = 100 + 220 * col
            label(d, (x + 56, 146), "ABCD"[col], 30, 48, "#c4ff63")
            for n in range(16):
                label(
                    d,
                    (x + 39 * (n % 4), 196 + 59 * (n // 4)),
                    clue[int(col == key and n == odd)],
                    34,
                    43,
                    WHITE,
                )
    else:
        for i, line in enumerate(clue):
            d.text(
                (500, 292 + (i - (len(clue) - 1) / 2) * 90),
                line,
                anchor="mm",
                font=font_for(line),
                fill=WHITE,
            )
    label(d, (54, 473), f"SCORE   {score}   /   5", 26, 290)
    label(d, (414, 473), "Choose an answer below", 26, 508)
    return im


def font_for(line):
    from canvas import font

    for size in range(69, 15, -2):
        if font(size).getlength(line) < 840:
            return font(size)
    return font(15)


class Answer(discord.ui.Button):
    def __init__(self, index, text, number):
        super().__init__(label=text, row=index // 2, style=discord.ButtonStyle.primary)
        self.index = index
        self.number = number

    async def callback(self, interaction):
        await self.view.answer(interaction, self.index, self.number)


class Round(Panel):
    def __init__(self, owner, mode):
        super().__init__(owner)
        self.mode = mode
        self.deck = random.sample(PUZZLES, 5)
        self.score = 0
        self.number = 0
        self.busy = False

    async def advance(self, interaction, feedback=""):
        self.number += 1
        self.clear_items()
        if self.number > 5:
            self.stop()
            await interaction.edit_original_response(
                content=f"{feedback}\n**Final score · {self.score}/5**  Play again with /{self.mode}",
                attachments=[],
                view=None,
            )
            return
        clue, self.answers, self.key = question(self.mode, self.deck)
        for index, text in enumerate(self.answers):
            self.add_item(Answer(index, text, self.number))
        file = await picture(
            board,
            self.mode,
            self.number,
            self.score,
            clue,
            self.key,
            description=f"{self.mode} round {self.number} of 5",
        )
        self.message = await interaction.edit_original_response(
            content=feedback or None, attachments=[file], view=self
        )

    async def answer(self, interaction, index, number):
        if self.busy or number != self.number or self.is_finished():
            return await interaction.response.defer()
        self.busy = True
        try:
            await interaction.response.defer()
            if index == self.key:
                self.score += 1
                feedback = "Correct!"
            else:
                feedback = f"The answer was **{self.answers[self.key]}**."
            await self.advance(interaction, feedback)
        finally:
            self.busy = False


async def play(interaction, mode):
    await interaction.response.defer(thinking=True)
    await Round(interaction.user.id, mode).advance(interaction)


class Arcade(commands.Cog):
    @app_commands.command(description="Solve five visual word puzzles")
    @limit(1, 8)
    async def puzzle(self, interaction: discord.Interaction):
        await play(interaction, "puzzle")

    @app_commands.command(description="Find which column hides a different symbol")
    @limit(1, 8)
    async def hunt(self, interaction: discord.Interaction):
        await play(interaction, "hunt")

    @app_commands.command(description="Test your mental maths over five picture rounds")
    @limit(1, 8)
    async def mathdash(self, interaction: discord.Interaction):
        await play(interaction, "mathdash")

    @app_commands.command(description="Get the studio and arcade command guide")
    async def help(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "**BOOOT   /   Studio**\n/studio opens 40 poster designs and 32 effects. Pick a member or use your own avatar. Try /wanted, /album, /stats, /glitch or /meme.\n\n**Arcade**\n/puzzle · word pictures\n/hunt · odd symbol\n/mathdash · mental maths\n/reflex · wait for green\n/duel · silly contests\n/choose · comma-separated picks",
            ephemeral=True,
        )
