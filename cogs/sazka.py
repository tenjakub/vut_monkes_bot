"""/sazka – někdo něco tvrdí, ostatní klikají „Věřím“ / „Nevěřím“ a ten, kdo sázku vypsal, ji vyhodnotí.

Jen pro legraci: nic se nepočítá ani neukládá (žádné body ani dluhy). „O co“ je jen text. Stav je jako
u /obed v embedu zprávy (kdo tvrdí co, kdo je na které straně, jak to dopadlo), takže přežije restart.
Vyhodnotit (a omylem vyhodnocenou sázku vrátit) může jen autor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import discord
from discord import app_commands
from discord.ext import commands

from utils.interactions import STALE, MessageState, reported
from utils.text import clean

CLAIM_LIMIT = 120
STAKE_LIMIT = 40
BELIEVE, DOUBT = "a", "n"  # strany
CAME_TRUE, FAILED = "v", "x"  # výsledky
OPEN_COLOR, TRUE_COLOR, FALSE_COLOR = 0x3498DB, 0x2ECC71, 0xE74C3C
SIDES = {BELIEVE: "✅ Věří", DOUBT: "❌ Nevěří"}
TROPHY = "🏆 "

_AUTHOR_RE = re.compile(r"^<@(\d+)> tvrdí:", re.MULTILINE)
_CLAIM_RE = re.compile(r"^### (.+)$", re.MULTILINE)
_STAKE_RE = re.compile(r"^Hraje se o: \*\*(.+)\*\*$", re.MULTILINE)
_MENTION_RE = re.compile(r"<@(\d+)>")
_state = MessageState()


@dataclass
class Bet:
    author: int
    claim: str
    stake: str = ""
    sides: dict[int, str] = field(default_factory=dict)  # kdo -> strana (autor tu není, ten věří vždycky)
    result: str | None = None


def read_bet(embed: discord.Embed | None) -> Bet | None:
    if embed is None:
        return None
    text = embed.description or ""
    author, claim = _AUTHOR_RE.search(text), _CLAIM_RE.search(text)
    if not author or not claim:
        return None
    stake = _STAKE_RE.search(text)
    bet = Bet(int(author.group(1)), claim.group(1), stake.group(1) if stake else "")
    for f in embed.fields:
        name = f.name.removeprefix(TROPHY)
        side = next((key for key, label in SIDES.items() if name.startswith(label)), None)
        if side:
            for m in _MENTION_RE.finditer(f.value):
                if int(m.group(1)) != bet.author:  # autor je u „Věří“ vždycky, mezi stranami ho nevedeme
                    bet.sides[int(m.group(1))] = side
    title = embed.title or ""
    bet.result = FAILED if "nevyšlo" in title else CAME_TRUE if "vyšlo" in title else None
    return bet


def build_embed(bet: Bet) -> discord.Embed:
    lines = [f"<@{bet.author}> tvrdí:", f"### {bet.claim}"]
    if bet.stake:
        lines.append(f"Hraje se o: **{bet.stake}**")
    if bet.result is None:
        title, color = "🤝 Sázka", OPEN_COLOR
        lines.append(f"-# Věříš? Klikni. Až se to ukáže, vyhodnotí to <@{bet.author}>.")
        winner = None
    elif bet.result == CAME_TRUE:
        title, color, winner = "🤝 Sázka · ✅ vyšlo!", TRUE_COLOR, BELIEVE
        lines.append(f"🏆 Pravdu měl(a) <@{bet.author}> a všichni, kdo věřili.")
    else:
        title, color, winner = "🤝 Sázka · ❌ nevyšlo!", FALSE_COLOR, DOUBT
        doubters = [u for u, s in bet.sides.items() if s == DOUBT]
        lines.append("🏆 Pravdu měli ti, kdo nevěřili." if doubters else "Nikdo nevěřil, že to nevyjde. 🙈")
    embed = discord.Embed(title=title, description="\n".join(lines), color=color)
    for side, label in SIDES.items():
        people = [f"<@{u}>" for u, s in bet.sides.items() if s == side]
        if side == BELIEVE:
            people.insert(0, f"<@{bet.author}> (tvrdí)")
        name = f"{TROPHY if side == winner else ''}{label} ({len(people)})"
        embed.add_field(name=name, value="\n".join(people) or "_nikdo_", inline=True)
    return embed


def apply(bet: Bet, user: int, action: str) -> str | None:
    """Upraví sázku podle kliknutí. Vrací hlášku jen pro toho, kdo klikl, nebo None."""
    if action in (BELIEVE, DOUBT):
        if bet.result is not None:
            return "Sázka už je vyhodnocená. 🏁"
        if user == bet.author:
            return "Ty to tvrdíš, takže věříš. 😄"
        if bet.sides.get(user) == action:
            del bet.sides[user]  # druhé kliknutí na stejnou stranu = odhlásit
        else:
            bet.sides[user] = action
        return None
    if user != bet.author:
        return f"Vyhodnotit to může jen <@{bet.author}>, ten to tvrdil. 🙂"
    bet.result = None if action == "u" else action
    return None


class SazkaButton(discord.ui.DynamicItem[discord.ui.Button], template=r"sazka:(?P<action>[anvxu])"):
    """a = věřím, n = nevěřím, v = vyšlo, x = nevyšlo, u = ještě se neví (zpět)."""

    def __init__(self, action: str, **button_kwargs) -> None:
        super().__init__(discord.ui.Button(custom_id=f"sazka:{action}", **button_kwargs))
        self.action = action

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> SazkaButton:
        return cls(match["action"])

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        message = interaction.message
        async with _state.lock(message.id):
            bet = read_bet(_state.embed(message))
            if bet is None:
                await interaction.response.send_message(STALE, ephemeral=True)
                return
            error = apply(bet, interaction.user.id, self.action)
            if error:
                await interaction.response.send_message(error, ephemeral=True)
                return
            new = build_embed(bet)
            await interaction.response.edit_message(embed=new, view=build_view(bet))
            _state.remember(message.id, new)


def build_view(bet: Bet) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    if bet.result is None:
        view.add_item(SazkaButton(BELIEVE, label="Věřím", emoji="✅", style=discord.ButtonStyle.success, row=0))
        view.add_item(SazkaButton(DOUBT, label="Nevěřím", emoji="❌", style=discord.ButtonStyle.danger, row=0))
        view.add_item(SazkaButton(CAME_TRUE, label="Vyšlo", emoji="🏁", style=discord.ButtonStyle.secondary, row=1))
        view.add_item(SazkaButton(FAILED, label="Nevyšlo", emoji="💥", style=discord.ButtonStyle.secondary, row=1))
    else:
        view.add_item(SazkaButton("u", label="Ještě se neví", emoji="↩️", style=discord.ButtonStyle.secondary))
    return view


class Sazka(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(SazkaButton)

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(SazkaButton)

    @app_commands.command(name="sazka", description="🤝 Vsaď se pro legraci: napiš, co tvrdíš, ostatní věří, nebo ne")
    @app_commands.describe(
        co="Co tvrdíš, třeba: Zítra bude sněžit",
        o_co="O co se hraje, jen pro legraci (nepovinné), třeba: pivo",
    )
    async def sazka(self, interaction: discord.Interaction, co: str, o_co: str | None = None) -> None:
        claim = clean(co, CLAIM_LIMIT, extra="?!")
        if not claim:
            await interaction.response.send_message("Napiš, co tvrdíš. 🙂", ephemeral=True)
            return
        bet = Bet(interaction.user.id, claim, clean(o_co or "", STAKE_LIMIT))
        await interaction.response.send_message(embed=build_embed(bet), view=build_view(bet))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Sazka(bot))
