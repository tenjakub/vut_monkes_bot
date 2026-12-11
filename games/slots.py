"""🎰 Automat: tři válce s našimi symboly a hláška podle toho, co padlo."""

from __future__ import annotations

import random
from dataclasses import dataclass

# symbol -> váha (čím víc, tím častěji). Tři 🐒 padnou zhruba jednou za 1300 zatočení.
WEIGHTS: dict[str, int] = {"🍺": 5, "🍕": 4, "🧀": 4, "🥟": 4, "🚋": 3, "🐒": 2}
JACKPOT = "🐒"

TRIPLE: dict[str, str] = {
    "🐒": "JACKPOT! Opičák dne! Celý server se ti klaní. 👑",
    "🍺": "Tři piva! Dneska se jde na pivo, o tom se už nediskutuje.",
    "🧀": "Tři smažáky! Osud je jasný, Kolejní na tebe čeká.",
    "🍕": "Pizza time! Mozzarella volá tvoje jméno.",
    "🥟": "Knedlíky jako od babičky. Dneska to bude svíčková.",
    "🚋": "Tři tramvaje najednou. Jako vždycky, když 20 minut nejela žádná.",
}
PAIR_JACKPOT = "Dvě opice! Třetí asi šla na oběd. 🐒🐒"
PAIR = [
    "Skoro! Dva ze tří.",
    "Dva ze tří. Na zápočet by to stačilo.",
    "Těsně vedle. Jako tramvaj, co ti ujede před nosem.",
    "Dvojka. Lepší než nic, horší než všechno.",
]
NOTHING = [
    "Nic. Ale aspoň to nic nestálo. 💸",
    "Prázdno. Jako lednička na koleji v neděli večer.",
    "Nula. Jako body z prvního testu.",
    "Nic nepadlo. Automat se ti potichu směje.",
    "Smůla. Ale v lásce budeš mít štěstí. Možná.",
]


@dataclass(frozen=True)
class Spin:
    reels: tuple[str, str, str]

    @property
    def jackpot(self) -> bool:
        return self.reels == (JACKPOT,) * 3

    @property
    def triple(self) -> bool:
        return len(set(self.reels)) == 1

    @property
    def pair(self) -> bool:
        return len(set(self.reels)) == 2


def symbol(rng=random) -> str:
    return rng.choices(list(WEIGHTS), weights=list(WEIGHTS.values()))[0]


def spin(rng=random) -> Spin:
    return Spin(tuple(symbol(rng) for _ in range(3)))


def verdict(result: Spin, rng=random) -> str:
    if result.triple:
        return TRIPLE[result.reels[0]]
    if result.pair:
        if result.reels.count(JACKPOT) == 2:
            return PAIR_JACKPOT
        return rng.choice(PAIR)
    return rng.choice(NOTHING)
