"""Gamba pro zábavu v konverzaci: /automat, /mince, /cislo, /koule, /stesti a /kam. O nic se nehraje.

Každá hra pošle do kanálu novou zprávu s krátkou animací (zpráva se 2–3× přepíše) a pod ní tlačítko
„… taky“, které pošle novou zprávu toho, kdo klikl (výsledek nikomu nepřepíše). Jen /kam losuje znovu
ve stejné zprávě (je to společné rozhodování, jako /co-jist). Logika her je v `games/`.
Kostky jsou v `cogs/kostky.py`, sázky v `cogs/sazka.py`.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
from dataclasses import dataclass

import discord
from discord import app_commands
from discord.ext import commands

from cogs import hodnoceni
from cogs.menza import MODE_ALL, menza_fields
from cogs.obed import SPOTS as LUNCH_SPOTS
from cogs.restaurace import restaurant_fields
from games import chance, fortune, oracle, slots
from lunch import kam, service
from lunch.models import NO_MENU, Menu
from pubs import venues
from utils import render
from utils.interactions import STALE, reported
from utils.text import clean

log = logging.getLogger(__name__)

DELAY = 0.5  # s mezi snímky animace (testy ho nastaví na 0)
QUESTION_LIMIT = 100
COLOR = 0x9B59B6  # fialová jako u kasina
GOLD, GREEN, GREY = 0xF1C40F, 0x2ECC71, 0x95A5A6


async def play(
    interaction: discord.Interaction, frames: list[discord.Embed], view: discord.ui.View, *, edit: bool = False
) -> None:
    """Pošle (nebo u /kam přepíše) zprávu a postupně ukáže snímky, poslední s tlačítky.
    Během animace tlačítka nejsou, ať nikdo nekliká do rozjetého losování."""
    first, *rest = frames
    first_view = view if not rest else None
    if interaction.response.is_done():  # tlačítko už odpovědělo defer() (/kam čekal na jídelníčky)
        await interaction.edit_original_response(content=None, embed=first, view=first_view)
    elif edit:
        await interaction.response.edit_message(content=None, embed=first, view=first_view)
    elif first_view is not None:
        await interaction.response.send_message(embed=first, view=first_view)
    else:
        await interaction.response.send_message(embed=first)
    for i, frame in enumerate(rest):
        await asyncio.sleep(DELAY)
        last = i == len(rest) - 1
        await interaction.edit_original_response(embed=frame, view=view if last else None)


# --- 🎰 automat --------------------------------------------------------------------------------------


def _reels(reels: tuple[str, ...] | list[str]) -> str:
    return "# " + " ".join(reels)


def automat_frames(user_id: int, rng=random) -> list[discord.Embed]:
    result = slots.spin(rng)
    who = f"<@{user_id}> zatáčí…"
    frames = []
    for shown in range(3):  # válce se zastavují postupně zleva
        reels = list(result.reels[:shown]) + [slots.symbol(rng) for _ in range(3 - shown)]
        frames.append(discord.Embed(title="🎰 Automat", description=f"{who}\n{_reels(reels)}", color=COLOR))
    color = GOLD if result.jackpot else GREEN if result.triple else GREY
    final = discord.Embed(
        title="🎰 Automat",
        description=f"<@{user_id}> zatočil(a)\n{_reels(result.reels)}\n**{slots.verdict(result, rng)}**",
        color=color,
    )
    return frames + [final]


# --- 🪙 mince ----------------------------------------------------------------------------------------

COIN_TEXT = {
    chance.HEADS: ("🪙", "Panna!", GREEN),
    chance.TAILS: ("🦅", "Orel!", 0x3498DB),
    chance.EDGE: ("😮", "Hrana!", GOLD),
}


def mince_frames(user_id: int, rng=random) -> list[discord.Embed]:
    side = chance.flip(rng)
    icon, text, color = COIN_TEXT[side]
    flying = discord.Embed(title="🪙 Mince", description=f"<@{user_id}> hází…\n# 🌀", color=COLOR)
    final = discord.Embed(title="🪙 Mince", description=f"<@{user_id}> hodil(a)\n# {icon} {text}", color=color)
    if side == chance.EDGE:
        final.description += "\nMince zůstala stát na hraně. Tohle se fakt nestává. 🤯"
    return [flying, final]


# --- 🔢 magické číslo -------------------------------------------------------------------------------


def cislo_frames(user_id: int, rng=random) -> list[discord.Embed]:
    number = chance.magic_number(rng)
    frames = [
        discord.Embed(title="🔢 Magické číslo", description=f"<@{user_id}> losuje…\n# {rng.randint(0, chance.MAGIC_MAX)}",
                      color=COLOR)
        for _ in range(2)
    ]
    color = 0xE74C3C if number < 0 else GOLD if number == chance.MAGIC_MAX else COLOR
    lines = [f"Magické číslo pro <@{user_id}>", f"# {number}"]
    if number in chance.MAGIC_NOTES:
        lines.append(f"**{chance.MAGIC_NOTES[number]}**")
    return frames + [discord.Embed(title="🔢 Magické číslo", description="\n".join(lines), color=color)]


# --- 🔮 koule ----------------------------------------------------------------------------------------


def koule_frames(user_id: int, question: str = "", rng=random) -> list[discord.Embed]:
    asked = f"<@{user_id}> se ptá: **{question}**" if question else f"<@{user_id}> se ptá koule"
    misty = discord.Embed(title="🔮 Věštecká koule", description=f"{asked}\n\n_Koule se zamlžuje…_ 🌫️", color=COLOR)
    final = discord.Embed(title="🔮 Věštecká koule", description=f"{asked}\n### {oracle.answer(rng)}", color=COLOR)
    return [misty, final]


def clean_question(text: str | None) -> str:
    return clean(text or "", QUESTION_LIMIT, extra="?!")


class QuestionModal(discord.ui.Modal, title="🔮 Věštecká koule"):
    question = discord.ui.TextInput(
        label="Na co se chceš zeptat? (nepovinné)", required=False, max_length=QUESTION_LIMIT,
        placeholder="Udělám zítra zkoušku?",
    )

    @reported
    async def on_submit(self, interaction: discord.Interaction) -> None:
        frames = koule_frames(interaction.user.id, clean_question(self.question.value))
        await play(interaction, frames, again_view("koule"))


# --- 🍀 štěstíčko ------------------------------------------------------------------------------------


def stesti_frames(user_id: int) -> list[discord.Embed]:
    day = service.today()
    f = fortune.fortune(user_id, day)
    looking = discord.Embed(title="🍀 Štěstíčko", description=f"<@{user_id}>\n_Hledám čtyřlístek…_ 🔍", color=GREEN)
    lines = [
        f"<@{user_id}> · {render.czech_date(day)}",
        "⭐" * f.stars + "☆" * (5 - f.stars),
        "",
        f"🍽️ {f.food}",
        f"🚋 {f.transit}",
        f"💻 {f.school}",
        f"🌙 {f.evening}",
        f"💡 {f.advice}",
        "",
        f"🔢 Šťastné číslo: **{f.number}**",
    ]
    final = discord.Embed(title="🍀 Štěstíčko na dnešek", description="\n".join(lines), color=GREEN)
    final.set_footer(text="Štěstíčko platí celý den, zítra přijde nové.")
    return [looking, final]


# --- tlačítko „… taky“ -------------------------------------------------------------------------------

GAMES: dict[str, tuple[str, str]] = {  # hra -> (emoji, popisek tlačítka)
    "automat": ("🎰", "Zatočit si taky"),
    "mince": ("🪙", "Hodit si taky"),
    "cislo": ("🔢", "Moje číslo"),
    "koule": ("🔮", "Zeptat se taky"),
    "stesti": ("🍀", "Moje štěstíčko"),
}


def frames_for(game: str, user_id: int) -> list[discord.Embed]:
    if game == "automat":
        return automat_frames(user_id)
    if game == "mince":
        return mince_frames(user_id)
    if game == "cislo":
        return cislo_frames(user_id)
    if game == "koule":
        return koule_frames(user_id)
    return stesti_frames(user_id)


class AgainButton(discord.ui.DynamicItem[discord.ui.Button], template=r"gamba:(?P<game>[a-z]+)"):
    """Pošle novou zprávu stejné hry za toho, kdo klikl. U koule se napřed zeptá na otázku."""

    def __init__(self, game: str) -> None:
        icon, label = GAMES.get(game, ("🎲", "Taky"))
        super().__init__(discord.ui.Button(
            custom_id=f"gamba:{game}", label=label, emoji=icon, style=discord.ButtonStyle.primary,
        ))
        self.game = game

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> AgainButton:
        return cls(match["game"])

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        if self.game not in GAMES:
            await interaction.response.send_message(STALE, ephemeral=True)
            return
        if self.game == "koule":
            await interaction.response.send_modal(QuestionModal())
            return
        await play(interaction, frames_for(self.game, interaction.user.id), again_view(self.game))


def again_view(game: str) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(AgainButton(game))
    return view


# --- 🎡 kam ------------------------------------------------------------------------------------------

LUNCH = "obed"
ALL_PUBS = "vse"


def kam_scopes() -> dict[str, tuple[str, str]]:
    """rozsah -> (emoji, popisek): všechny hospody, oblasti aspoň se dvěma podniky (jinak není co losovat), oběd."""
    scopes = {ALL_PUBS: ("🍺", "Hospody všude")}
    for key, area in venues.AREAS.items():
        if len(venues.pubs_in(key)) >= 2:
            scopes[key] = (area.emoji, area.label)
    scopes[LUNCH] = ("🍽️", "Na oběd")
    return scopes


@dataclass(frozen=True)
class Spot:
    name: str
    embed: discord.Embed
    link: tuple[str, str] | None = None  # (popisek, url) tlačítka s odkazem


def _pub_spot(pub: venues.Pub) -> Spot:
    area = venues.AREAS[pub.area]
    lines = [f"{area.emoji} {area.label}" + (f" · {pub.address}" if pub.address else "")]
    if pub.beer_text:
        lines.append(pub.beer_text)
    embed = discord.Embed(title=f"{pub.emoji} {pub.name}", url=pub.map, description="\n".join(lines),
                          color=venues.COLOR)
    return Spot(pub.name, embed, ("Mapa", pub.map))


def _lunch_spot(menu: Menu, notes: dict[str, str]) -> Spot:
    """Stejná karta jako v /menzy (všechna jídla) a /restaurace, i s hodnocením pod jídly."""
    if menu.place.key in kam.MENZY:
        fields = menza_fields(menu, MODE_ALL, notes)
    else:
        fields = restaurant_fields(menu, notes)
    embed = render.menu_embed(menu, fields, render.per_embed_limit(1), NO_MENU)
    return Spot(menu.place.name, embed)


async def kam_spots(bot, scope: str) -> list[Spot]:
    if scope == LUNCH:
        menus = await service.menza_menus(bot.fetcher, "vse") + await service.restaurant_menus(bot.fetcher)
        # jen místa, kam se chodí (jako v /obed), a jen kde dnes opravdu vaří
        menus = [m for m in menus if m.place.key in LUNCH_SPOTS and not m.error and m.mains]
        notes = await hodnoceni.rating_notes(bot, menus)
        return [_lunch_spot(m, notes.get(m.place.key, {})) for m in menus]
    pubs = venues.PUBS.values() if scope == ALL_PUBS else venues.pubs_in(scope)
    return [_pub_spot(p) for p in pubs]


def kam_frames(spots: list[Spot], scope: str, user_id: int, rng=random) -> tuple[list[discord.Embed], Spot | None]:
    icon, label = kam_scopes()[scope]
    title = f"🎡 Kam? · {icon} {label}"
    if not spots:
        return [discord.Embed(title=title, description="Dnes tu nikde nic nevaří. 😢", color=COLOR)], None
    pick = rng.choice(spots)
    frames = []
    previous = None
    for _ in range(3):  # kolo se točí: pár náhodných jmen, ať to netrvá věčnost
        others = [s for s in spots if s.name != previous] or spots
        previous = rng.choice(others).name
        frames.append(discord.Embed(title=title, description=f"<@{user_id}> točí kolem…\n## ▶ {previous}",
                                    color=COLOR))
    final = pick.embed.copy()
    final.set_author(name=f"🎡 Kolo vybralo ({len(spots)} možností)")
    return frames + [final], pick


class KamButton(discord.ui.DynamicItem[discord.ui.Button], template=r"kam:(?P<scope>[a-z_]+):(?P<slot>[rs])"):
    """r = zatočit znovu ve stejném rozsahu, s = přepnout rozsah (a zatočit)."""

    def __init__(self, scope: str, slot: str, **button_kwargs) -> None:
        super().__init__(discord.ui.Button(custom_id=f"kam:{scope}:{slot}", **button_kwargs))
        self.scope = scope

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> KamButton:
        return cls(match["scope"], match["slot"])

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        if self.scope not in kam_scopes():
            await interaction.response.send_message(STALE, ephemeral=True)
            return
        await spin_kam(interaction, self.scope, edit=True)


def kam_view(scope: str, pick: Spot | None) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(KamButton(scope, "r", label="Zatočit znovu", emoji="🎡", style=discord.ButtonStyle.success, row=0))
    if pick and pick.link:
        view.add_item(discord.ui.Button(label=pick.link[0], emoji="🗺️", url=pick.link[1], row=0))
    for key, (icon, label) in kam_scopes().items():
        current = key == scope
        view.add_item(KamButton(key, "s", label=label, emoji=icon, disabled=current, row=1,
                                style=discord.ButtonStyle.primary if current else discord.ButtonStyle.secondary))
    return view


async def spin_kam(interaction: discord.Interaction, scope: str, *, edit: bool = False) -> None:
    if scope == LUNCH:  # jídelníčky jsou v cache, ale po restartu se můžou ještě stahovat
        await (interaction.response.defer() if edit else interaction.response.defer(thinking=True))
    spots = await kam_spots(interaction.client, scope)
    frames, pick = kam_frames(spots, scope, interaction.user.id)
    await play(interaction, frames, kam_view(scope, pick), edit=edit)


# --- cog ---------------------------------------------------------------------------------------------


class Gamba(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(AgainButton, KamButton)

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(AgainButton, KamButton)

    @app_commands.command(name="automat", description="🎰 Zatoč si na automatu. O nic se nehraje, jen o slávu")
    async def automat(self, interaction: discord.Interaction) -> None:
        await play(interaction, automat_frames(interaction.user.id), again_view("automat"))

    @app_commands.command(name="mince", description="🪙 Hoď si mincí: panna, nebo orel?")
    async def mince(self, interaction: discord.Interaction) -> None:
        await play(interaction, mince_frames(interaction.user.id), again_view("mince"))

    @app_commands.command(name="cislo", description="🔢 Tvoje magické číslo od 0 do 30")
    async def cislo(self, interaction: discord.Interaction) -> None:
        await play(interaction, cislo_frames(interaction.user.id), again_view("cislo"))

    @app_commands.command(name="koule", description="🔮 Zeptej se věštecké koule")
    @app_commands.describe(otazka="Na co se chceš zeptat (nepovinné)")
    async def koule(self, interaction: discord.Interaction, otazka: str | None = None) -> None:
        await play(interaction, koule_frames(interaction.user.id, clean_question(otazka)), again_view("koule"))

    @app_commands.command(name="stesti", description="🍀 Tvoje štěstíčko na dnešek (jedno na celý den)")
    async def stesti(self, interaction: discord.Interaction) -> None:
        await play(interaction, stesti_frames(interaction.user.id), again_view("stesti"))

    @app_commands.command(name="kam", description="🎡 Nemůžete se rozhodnout? Kolo štěstí vybere hospodu nebo kam na oběd")
    @app_commands.describe(co="Hospoda, nebo kam na oběd (výchozí: hospoda)")
    @app_commands.choices(co=[
        app_commands.Choice(name="🍺 Hospoda", value=ALL_PUBS),
        app_commands.Choice(name="🍽️ Oběd", value=LUNCH),
    ])
    async def kam(self, interaction: discord.Interaction, co: str = ALL_PUBS) -> None:
        await spin_kam(interaction, co if co in (ALL_PUBS, LUNCH) else ALL_PUBS)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Gamba(bot))
