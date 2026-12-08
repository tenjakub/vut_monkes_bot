"""/nastaveni – nastavení bota pro server. Jen pro adminy.

Kdo smí: command má `default_permissions(manage_guild=True)`, takže ho Discord ukáže jen lidem s oprávněním
Spravovat server. Admin serveru může v Nastavení serveru → Integrace → bot → /nastaveni povolit konkrétní roli
(třeba „Admin bota“) a ostatním ho zakázat. Odpověď vidí jen ten, kdo command zadal, takže na tlačítka nikdo
jiný nedosáhne. Command je jen na serveru (v DM s botem není, viz ObedBot.sync_commands).

Zatím: od kolika lidí zakládat událost z /na-pivo (nebo vůbec) a koleje vybraných lidí (jako by si je
sami zvolili v /koleje, každý si je pak může změnit).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from cogs.koleje import CHOICES as DORMS, UNDECIDED
from lunch.service import TZ
from storage import prefs, ready, settings
from utils.interactions import STALE, reported

log = logging.getLogger(__name__)

ONLY_GUILD = "Nastavení je jen na serveru."
EVENT_OPTIONS: dict[str, str] = {  # hodnota -> popisek
    "0": "Nezakládat",
    "2": "Od 2 lidí",
    "3": "Od 3 lidí",
    "4": "Od 4 lidí",
    "5": "Od 5 lidí",
}
DORM_PLACEHOLDERS: dict[str, str] = {  # klíč z /koleje -> popisek výběru lidí
    "ppv": "Kdo bydlí na PPV…",
    "purkyne": "Kdo bydlí na Purkyních…",
    UNDECIDED: "Komu koleje zrušit (nerozhodnuto)…",
}


def _event_text(value: str) -> str:
    label = EVENT_OPTIONS.get(value, value)
    default = " (výchozí)" if value == settings.DEFAULTS[settings.EVENT_MIN_PEOPLE] else ""
    return f"{label.lower()}{default}"


async def message(db, guild_id: int, notice: str = "") -> tuple[str, discord.ui.View]:
    value = settings.get(guild_id, settings.EVENT_MIN_PEOPLE)
    change = await settings.last_change(db, guild_id, settings.EVENT_MIN_PEOPLE)
    lines = [notice] if notice else []
    lines += [
        "### ⚙️ Nastavení bota na tomhle serveru",
        f"📅 **Události z /na-pivo:** {_event_text(value)}",
        "-# Když na pozvánku klikne ✅ Jdu aspoň tolik lidí, bot založí na serveru událost s časem a místem.",
    ]
    if change:
        lines.append(f"-# Naposledy změnil(a) <@{change.updated_by}> {change.updated_at}.")
    lines += [
        "🏠 **Koleje lidí:** vyber lidi a bot jim nastaví koleje, jako by si je zvolili sami v /koleje.",
        "-# `/menzy`, `/mhd` a `/kola` jim pak rovnou ukážou jejich koleje. Změnit si je můžou sami v /koleje.",
        "-# Kdo smí /nastaveni používat, se nastavuje v Nastavení serveru → Integrace → bot → /nastaveni.",
    ]
    view = discord.ui.View(timeout=None)
    view.add_item(EventSelect(value))
    for dorm in DORM_PLACEHOLDERS:
        view.add_item(DormAssignSelect(dorm))
    return "\n".join(lines), view


def _dorm_label(dorm: str | None) -> str:
    emoji, label = DORMS[dorm or UNDECIDED]
    return f"{emoji} {label}"


class EventSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"nastaveni:udalost"):
    def __init__(self, current: str | None = None) -> None:
        options = [
            discord.SelectOption(label=label, value=value, emoji="🚫" if value == "0" else "📅", default=value == current)
            for value, label in EVENT_OPTIONS.items()
        ]
        super().__init__(discord.ui.Select(
            custom_id="nastaveni:udalost", placeholder="📅 Události z /na-pivo", options=options,
        ))

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> EventSelect:
        return cls()

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        value = self.item.values[0] if self.item.values else None
        if interaction.guild_id is None:
            await interaction.response.send_message(ONLY_GUILD, ephemeral=True)
            return
        if value not in EVENT_OPTIONS:
            await interaction.response.send_message(STALE, ephemeral=True)
            return
        db = interaction.client.db
        await settings.put(db, interaction.guild_id, settings.EVENT_MIN_PEOPLE, value,
                           interaction.user.id, datetime.now(TZ))
        content, view = await message(db, interaction.guild_id, "✅ Uloženo.")
        await interaction.response.edit_message(content=content, view=view)


class DormAssignSelect(
    discord.ui.DynamicItem[discord.ui.UserSelect], template=r"nastaveni:koleje:(?P<dorm>[a-z]+)"
):
    """Výběr lidí, kterým admin nastaví koleje. Koleje jsou v custom_id, takže výběr = rovnou uloženo."""

    def __init__(self, dorm: str) -> None:
        emoji = DORMS[dorm][0] if dorm in DORMS else ""
        super().__init__(discord.ui.UserSelect(
            custom_id=f"nastaveni:koleje:{dorm}",
            placeholder=f"{emoji} {DORM_PLACEHOLDERS.get(dorm, '')}".strip(),
            min_values=1, max_values=25,
        ))
        self.dorm = dorm

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str], /) -> DormAssignSelect:
        return cls(match["dorm"])

    @reported
    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(ONLY_GUILD, ephemeral=True)
            return
        if self.dorm not in DORMS:
            await interaction.response.send_message(STALE, ephemeral=True)
            return
        db = interaction.client.db
        value = None if self.dorm == UNDECIDED else self.dorm
        people = []
        for user in self.item.values:
            if getattr(user, "bot", False):  # botům koleje nic neříkají
                continue
            before = await prefs.dorm(db, user.id)
            await prefs.put(db, user.id, prefs.DORM, value)
            changed = f" (dřív {_dorm_label(before)})" if before != value else ""
            people.append(f"<@{user.id}>{changed}")
        if people:
            notice = f"✅ Koleje {_dorm_label(value)}: " + ", ".join(people)
        else:
            notice = "Nikoho jsem nezměnil (boti koleje nemají)."
        content, view = await message(db, interaction.guild_id, notice)
        await interaction.response.edit_message(content=content, view=view)


class Nastaveni(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(EventSelect, DormAssignSelect)
        db = getattr(self.bot, "db", None)
        if ready(db):
            try:
                await settings.load(db)
            except Exception:  # bez uložených nastavení platí výchozí
                log.exception("Načtení nastavení serverů selhalo")

    async def cog_unload(self) -> None:
        self.bot.remove_dynamic_items(EventSelect, DormAssignSelect)

    # extras guild_only: ObedBot.sync_commands ho nedá do DM (bez @guild_only, ať serverová kopie nemá kontext)
    @app_commands.command(name="nastaveni", description="⚙️ Nastavení bota na serveru (jen pro adminy)",
                          extras={"guild_only": True})
    @app_commands.default_permissions(manage_guild=True)
    async def nastaveni(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(ONLY_GUILD, ephemeral=True)
            return
        content, view = await message(self.bot.db, interaction.guild_id)
        await interaction.response.send_message(content, view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Nastaveni(bot))
