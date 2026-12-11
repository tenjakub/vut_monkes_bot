"""/kostky – kolo hodů v jedné zprávě: kdo založí, hodí hned, ostatní přihazují tlačítkem. Každý hází jednou,
vyhrává nejvyšší součet. O nic se nehraje (volitelné „o co“ je jen text pro legraci).

Stav kola je jako u /obed jen v embedu zprávy (řádky `<@id> · 🎲 a · 🎲 b`), přežije restart bota.
Dvě kliknutí naráz hlídá `MessageState`.
"""

from __future__ import annotations

import random
import re

import discord
from discord import app_commands
from discord.ext import commands

from cogs.gamba import COLOR, play
from games import chance
from utils.interactions import STALE, MessageState, reported
from utils.text import clean

MAX_PLAYERS = 50
STAKE_LIMIT = 40
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}

_ROLL_RE = re.compile(r"<@(\d+)> · ((?:🎲 \d(?: · )?)+)")
_STAKE_RE = re.compile(r"hraje se o: (.+)$")
_state = MessageState()


def title(stake: str = "") -> str:
    return "🎲 Kostky" + (f" · hraje se o: {stake}" if stake else "")


def read_state(embed: discord.Embed | None) -> tuple[dict[int, tuple[int, ...]], str]:
    """({user_id: hozené hodnoty}, o co se hraje) z embedu zprávy."""
    rolls: dict[int, tuple[int, ...]] = {}
    if embed is None:
        return rolls, ""
    for m in _ROLL_RE.finditer(embed.description or ""):
        rolls[int(m.group(1))] = tuple(int(d) for d in re.findall(r"🎲 (\d)", m.group(2)))
    stake = _STAKE_RE.search(embed.title or "")
    return rolls, stake.group(1) if stake else ""


def build_embed(rolls: dict[int, tuple[int, ...]], stake: str = "") -> discord.Embed:
    order = sorted(rolls.items(), key=lambda r: -sum(r[1]))
    places = chance.ranks([sum(dice) for _, dice in order])
    lines = ["Kdo hodí nejvíc, vyhrává. Každý hází jednou.", ""]
    for (user, dice), place in zip(order, places):
        faces = " · ".join(f"🎲 {d}" for d in dice)
        lines.append(f"{MEDALS.get(place, '▫️')} <@{user}> · {faces} → **{sum(dice)}**")
    if places.count(1) > 1:
        lines += ["", "🤝 Remíza o první místo! Chce to rozstřel: 🔁 Nové kolo."]
    return discord.Embed(title=title(stake), description="\n".join(lines), color=COLOR)


def rolling_embed(user_id: int, stake: str = "") -> discord.Embed:
    return discord.Embed(title=title(stake), description=f"<@{user_id}> hází…\n# 🎲 🎲", color=COLOR)


class KostkyButton(discord.ui.DynamicItem[discord.ui.Button], template=r"kostky:(?P<action>hod|nove)"):
    """hod = přihodit do tohoto kola, nove = založit nové kolo (o totéž) za toho, kdo klikl."""

    def __init__(self, action: str, **button_kwargs) -> None:
        super().__init__(discord.ui.Button(custom_id=f"kostky:{action}", **button_kwargs))
        self.action = action

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> KostkyButton:
        return cls(match["action"])

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        message = interaction.message
        if self.action == "nove":
            _, stake = read_state(_state.embed(message))
            await new_round(interaction, stake)
            return
        async with _state.lock(message.id):
            embed = _state.embed(message)
            if embed is None:
                await interaction.response.send_message(STALE, ephemeral=True)
                return
            rolls, stake = read_state(embed)
            user = interaction.user.id
            if user in rolls:
                total = sum(rolls[user])
                await interaction.response.send_message(
                    f"Už jsi hodil(a) **{total}**. Každý hází jednou. 😉", ephemeral=True
                )
                return
            if len(rolls) >= MAX_PLAYERS:
                await interaction.response.send_message("Tohle kolo je plné, založ nové. 🔁", ephemeral=True)
                return
            rolls[user] = chance.roll()
            new = build_embed(rolls, stake)
            await interaction.response.edit_message(embed=new, view=build_view())
            _state.remember(message.id, new)


def build_view() -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(KostkyButton("hod", label="Hodit taky", emoji="🎲", style=discord.ButtonStyle.success))
    view.add_item(KostkyButton("nove", label="Nové kolo", emoji="🔁", style=discord.ButtonStyle.secondary))
    return view


async def new_round(interaction: discord.Interaction, stake: str = "", rng=random) -> None:
    user = interaction.user.id
    final = build_embed({user: chance.roll(rng)}, stake)
    await play(interaction, [rolling_embed(user, stake), final], build_view())


class Kostky(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(KostkyButton)

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(KostkyButton)

    @app_commands.command(name="kostky", description="🎲 Hoď kostkami a ostatní můžou přihodit. Kdo hodí nejvíc, vyhrává")
    @app_commands.describe(o_co="O co se hraje, jen pro legraci (nepovinné), třeba: kdo umyje nádobí")
    async def kostky(self, interaction: discord.Interaction, o_co: str | None = None) -> None:
        await new_round(interaction, clean(o_co or "", STAKE_LIMIT))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Kostky(bot))
