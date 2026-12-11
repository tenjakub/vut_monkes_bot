"""🎰 Gamba: /automat, /mince, /koule, /stesti, /kam, /kostky a /sazka (vše pro legraci, nic se neukládá)."""

import asyncio
import random
from datetime import date
from types import SimpleNamespace

import pytest

from cogs import gamba, kostky, sazka
from games import chance, fortune, oracle, slots
from lunch import service
from lunch.models import Dish, Menu, Place
from tests.fakes import Interaction
from utils import render
from utils.interactions import STALE, MessageState
from utils.text import clean


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(gamba, "DELAY", 0)


class _Message:
    def __init__(self, message_id: int, embed):
        self.id = message_id
        self.embeds = [embed]


def _click(item, message, user_id):
    """Klik na tlačítko pod zprávou: vrátí (interakce, zpráva s tím, co bot zapsal)."""
    interaction = Interaction(SimpleNamespace(), user_id=user_id)
    interaction.message = message
    run(item.callback(interaction))
    call = interaction.response.calls[-1]
    if call[0] == "edit":
        message = _Message(message.id, call[1]["embed"])
    return interaction, message


# --- logika ------------------------------------------------------------------------------------------


def test_slot_verdicts():
    rng = random.Random(1)
    assert slots.verdict(slots.Spin(("🐒",) * 3), rng) == slots.TRIPLE["🐒"]
    assert slots.Spin(("🐒",) * 3).jackpot and not slots.Spin(("🍺",) * 3).jackpot
    assert slots.verdict(slots.Spin(("🐒", "🐒", "🍺")), rng) == slots.PAIR_JACKPOT
    assert slots.verdict(slots.Spin(("🍺", "🍕", "🍺")), rng) in slots.PAIR
    assert slots.verdict(slots.Spin(("🍺", "🍕", "🧀")), rng) in slots.NOTHING
    assert set(slots.TRIPLE) == set(slots.WEIGHTS)  # každý symbol má hlášku na trojici


def test_dice_coin_and_ranks():
    rng = random.Random(7)
    rolls = [chance.roll(rng) for _ in range(200)]
    assert all(len(r) == chance.DICE and all(1 <= d <= 6 for d in r) for r in rolls)
    assert {chance.flip(rng) for _ in range(500)} >= {chance.HEADS, chance.TAILS}
    assert chance.ranks([11, 11, 7, 3]) == [1, 1, 2, 3]
    assert oracle.answer(rng) in oracle.ANSWERS


def test_fortune_same_all_day_differs_between_people_and_days():
    day = date(2026, 12, 11)
    assert fortune.fortune(1, day) == fortune.fortune(1, day)
    others = {fortune.fortune(u, day) for u in range(2, 12)} | {fortune.fortune(1, date(2026, 12, d)) for d in range(1, 11)}
    assert len(others) > 15
    f = fortune.fortune(1, day)
    assert 1 <= f.stars <= 5 and 1 <= f.number <= 99


def test_clean_keeps_question_mark_only_when_asked():
    assert clean("Udělám **zkoušku**? @everyone", 100, extra="?!") == "Udělám zkoušku? everyone"
    assert clean("Udělám zkoušku?", 100) == "Udělám zkoušku"


# --- rychlé hry --------------------------------------------------------------------------------------


def test_automat_animates_and_ends_with_button():
    interaction = Interaction(SimpleNamespace(), user_id=5)
    run(gamba.Gamba.automat.callback(gamba.Gamba(SimpleNamespace()), interaction))
    kind, sent = interaction.response.calls[0]
    assert kind == "send" and "view" not in sent  # během animace žádná tlačítka
    assert "<@5> zatáčí" in sent["embed"].description
    final = interaction.edited[-1]
    assert "<@5> zatočil(a)" in final["embed"].description and final["embed"].footer.text is None
    assert [c.item.custom_id for c in final["view"].children] == ["gamba:automat"]
    assert all(e["view"] is None for e in interaction.edited[:-1])


def test_automat_jackpot_is_gold():
    class Monkeys(random.Random):
        def choices(self, population, weights=None, k=1):
            return ["🐒"]

    final = gamba.automat_frames(1, Monkeys())[-1]
    assert final.color.value == gamba.GOLD and "JACKPOT" in final.description


def test_coin_edge():
    class Edge(random.Random):
        def random(self):
            return 0.0

    final = gamba.mince_frames(1, Edge())[-1]
    assert "Hrana" in final.description and "na hraně" in final.description


def test_koule_question_is_cleaned_and_button_asks_in_modal():
    interaction = Interaction(SimpleNamespace(), user_id=2)
    run(gamba.Gamba.koule.callback(gamba.Gamba(SimpleNamespace()), interaction, "Dám **IZP**? @everyone"))
    final = interaction.edited[-1]["embed"].description
    assert "<@2> se ptá: **Dám IZP? everyone**" in final
    clicked = Interaction(SimpleNamespace(), user_id=3)
    run(gamba.AgainButton("koule").callback(clicked))
    assert clicked.response.calls[-1][0] == "modal"


def test_stesti_is_same_twice_a_day(monkeypatch):
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, 11))
    first, second = gamba.stesti_frames(4)[-1], gamba.stesti_frames(4)[-1]
    assert first.description == second.description and "<@4>" in first.description


def test_again_button_sends_new_message_for_clicker_and_unknown_is_stale():
    clicked = Interaction(SimpleNamespace(), user_id=8)
    run(gamba.AgainButton("mince").callback(clicked))
    assert clicked.response.calls[0][0] == "send" and "<@8>" in clicked.edited[-1]["embed"].description
    stale = Interaction(SimpleNamespace(), user_id=8)
    run(gamba.AgainButton("ruleta").callback(stale))
    assert stale.last() == {"content": STALE, "ephemeral": True}


# --- /kam --------------------------------------------------------------------------------------------


def test_kam_spins_pubs_and_switches_scope():
    interaction = Interaction(SimpleNamespace(), user_id=1)
    run(gamba.Gamba.kam.callback(gamba.Gamba(SimpleNamespace()), interaction))
    final = interaction.edited[-1]
    names = {f"{p.emoji} {p.name}" for p in gamba.venues.PUBS.values()}
    assert final["embed"].title in names
    ids = [c.item.custom_id for c in final["view"].children if hasattr(c, "item")]
    assert ids[0] == "kam:vse:r" and "kam:obed:s" in ids
    assert any("google.com/maps" in (getattr(c, "url", None) or "") for c in final["view"].children)

    centrum = Interaction(SimpleNamespace(), user_id=1)
    run(gamba.KamButton("centrum", "s").callback(centrum))
    assert centrum.response.calls[0][0] == "edit"  # stejná zpráva
    centre = {f"{p.emoji} {p.name}" for p in gamba.venues.pubs_in("centrum")}
    assert centrum.edited[-1]["embed"].title in centre


def test_kam_scopes_skip_areas_with_single_pub():
    scopes = gamba.kam_scopes()
    assert "ppv" not in scopes and "centrum" in scopes and "kamkoliv" not in scopes


def test_kam_lunch_only_places_that_cook_today(monkeypatch):
    def menu(key, dishes, error=None):
        return Menu(Place(key, key.title(), f"https://example.com/{key}"), dishes, error=error)

    async def menza_menus(fetcher, group, force=False):
        return [menu("kolejni", [Dish("Smažák", "89 Kč")]), menu("purkynova", []), menu("fch", [Dish("Guláš")])]

    async def restaurant_menus(fetcher, force=False):
        return [menu("padagali", [], error="nejde")]

    monkeypatch.setattr(service, "menza_menus", menza_menus)
    monkeypatch.setattr(service, "restaurant_menus", restaurant_menus)
    interaction = Interaction(SimpleNamespace(fetcher=None, db=None), user_id=1)
    run(gamba.KamButton("obed", "s").callback(interaction))
    assert interaction.response.calls[0][0] == "defer"
    final = interaction.edited[-1]["embed"]
    assert final.title == "🍽️ Kolejni"  # FCH není v /obed, Purkyňova nevaří, Padagali nejde
    card = render.dish_field(Dish("Smažák", "89 Kč"))
    assert (final.fields[0].name, final.fields[0].value) == (card.name, card.value)  # kartička jako v /menzy

    command = Interaction(SimpleNamespace(fetcher=None, db=None), user_id=1)
    run(gamba.Gamba.kam.callback(gamba.Gamba(SimpleNamespace()), command, "obed"))
    assert command.response.calls[0] == ("defer", {"thinking": True})
    assert command.edited[-1]["embed"].title == "🍽️ Kolejni"


def test_kam_stale_scope():
    interaction = Interaction(SimpleNamespace(), user_id=1)
    run(gamba.KamButton("mars", "r").callback(interaction))
    assert interaction.last()["content"] == STALE


# --- /kostky -----------------------------------------------------------------------------------------


def test_kostky_round(monkeypatch):
    monkeypatch.setattr(kostky, "_state", MessageState())
    opened = Interaction(SimpleNamespace(), user_id=1)
    run(kostky.Kostky.kostky.callback(kostky.Kostky(SimpleNamespace()), opened, "kdo **umyje** nádobí"))
    embed = opened.edited[-1]["embed"]
    assert embed.title == "🎲 Kostky · hraje se o: kdo umyje nádobí"
    rolls, stake = kostky.read_state(embed)
    assert list(rolls) == [1] and stake == "kdo umyje nádobí"

    message = _Message(10, embed)
    _, message = _click(kostky.KostkyButton("hod"), message, 2)
    again, message = _click(kostky.KostkyButton("hod"), message, 2)
    assert again.last()["ephemeral"] and "Každý hází jednou" in again.last()["content"]
    rolls, _ = kostky.read_state(message.embeds[0])
    assert set(rolls) == {1, 2}

    new = Interaction(SimpleNamespace(), user_id=3)
    new.message = message
    run(kostky.KostkyButton("nove").callback(new))
    assert kostky.read_state(new.edited[-1]["embed"]) == ({3: kostky.read_state(new.edited[-1]["embed"])[0][3]},
                                                         "kdo umyje nádobí")


def test_kostky_order_medals_and_tie():
    embed = kostky.build_embed({1: (3, 4), 2: (6, 6), 3: (6, 6), 4: (1, 1)})
    lines = [line for line in embed.description.splitlines() if "<@" in line]
    assert lines[0].startswith("🥇") and lines[1].startswith("🥇") and lines[2].startswith("🥈")
    assert "<@4>" in lines[3] and lines[3].startswith("🥉")
    assert "Remíza" in embed.description
    assert kostky.read_state(embed)[0] == {1: (3, 4), 2: (6, 6), 3: (6, 6), 4: (1, 1)}


# --- /sazka ------------------------------------------------------------------------------------------


def test_sazka_flow(monkeypatch):
    monkeypatch.setattr(sazka, "_state", MessageState())
    opened = Interaction(SimpleNamespace(), user_id=1)
    run(sazka.Sazka.sazka.callback(sazka.Sazka(SimpleNamespace()), opened, "Zítra bude **sněžit**!", "pivo"))
    embed = opened.last()["embed"]
    assert "### Zítra bude sněžit!" in embed.description and "Hraje se o: **pivo**" in embed.description

    message = _Message(20, embed)
    _, message = _click(sazka.SazkaButton("a"), message, 2)
    _, message = _click(sazka.SazkaButton("n"), message, 3)
    author, message = _click(sazka.SazkaButton("n"), message, 1)
    assert "Ty to tvrdíš" in author.last()["content"]
    _, message = _click(sazka.SazkaButton("a"), message, 3)  # přeběhl na druhou stranu
    _, message = _click(sazka.SazkaButton("a"), message, 2)  # druhé kliknutí = odhlásit
    bet = sazka.read_bet(message.embeds[0])
    assert (bet.author, bet.claim, bet.stake, bet.sides, bet.result) == (1, "Zítra bude sněžit!", "pivo", {3: "a"}, None)

    stranger, message = _click(sazka.SazkaButton("v"), message, 3)
    assert "Vyhodnotit to může jen <@1>" in stranger.last()["content"]
    done, message = _click(sazka.SazkaButton("x"), message, 1)
    embed = message.embeds[0]
    assert embed.title == "🤝 Sázka · ❌ nevyšlo!" and "Nikdo nevěřil" in embed.description
    assert [c.item.custom_id for c in done.last()["view"].children] == ["sazka:u"]
    late, message = _click(sazka.SazkaButton("n"), message, 4)
    assert "už je vyhodnocená" in late.last()["content"]

    _, message = _click(sazka.SazkaButton("u"), message, 1)  # omyl, ještě se neví
    _, message = _click(sazka.SazkaButton("v"), message, 1)
    embed = message.embeds[0]
    assert embed.title == "🤝 Sázka · ✅ vyšlo!" and embed.fields[0].name.startswith("🏆 ✅ Věří (2)")
    assert sazka.read_bet(embed).result == sazka.CAME_TRUE


def test_sazka_needs_claim():
    interaction = Interaction(SimpleNamespace(), user_id=1)
    run(sazka.Sazka.sazka.callback(sazka.Sazka(SimpleNamespace()), interaction, "***"))
    assert interaction.last()["ephemeral"] and "Napiš" in interaction.last()["content"]


def test_magic_number():
    rng = random.Random(5)
    numbers = {chance.magic_number(rng) for _ in range(3000)}
    assert numbers == set(range(-1, chance.MAGIC_MAX + 1))  # 0–30 a vzácně -1

    class Minus(random.Random):
        def random(self):
            return 0.0

    final = gamba.cislo_frames(6, Minus(1))[-1]
    assert "# -1" in final.description and "Mínus jedna" in final.description and "<@6>" in final.description
    assert "bod" not in " ".join(chance.MAGIC_NOTES.values()).lower()  # žádné body, jen magické číslo

    clicked = Interaction(SimpleNamespace(), user_id=7)
    run(gamba.AgainButton("cislo").callback(clicked))
    assert "Magické číslo pro <@7>" in clicked.edited[-1]["embed"].description
