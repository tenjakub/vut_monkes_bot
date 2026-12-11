"""🎲 Kostky, 🪙 mince a 🔢 magické číslo."""

from __future__ import annotations

import random

DICE = 2  # kolik kostek se hází najednou

HEADS, TAILS, EDGE = "panna", "orel", "hrana"
EDGE_CHANCE = 1 / 200  # mince zůstane stát na hraně


def roll(rng=random) -> tuple[int, ...]:
    return tuple(rng.randint(1, 6) for _ in range(DICE))


def flip(rng=random) -> str:
    if rng.random() < EDGE_CHANCE:
        return EDGE
    return rng.choice((HEADS, TAILS))


def ranks(totals: list[int]) -> list[int]:
    """Pořadí podle součtu (seřazené sestupně), stejný součet = stejné místo: [11, 11, 7] -> [1, 1, 2]."""
    distinct = sorted(set(totals), reverse=True)
    return [distinct.index(t) + 1 for t in totals]


MAGIC_MAX = 30
NEGATIVE_CHANCE = 1 / 50  # místo čísla padne -1 (vtip)
MAGIC_NOTES = {
    -1: "Mínus jedna?! To se ani nemělo stát. 🫠",
    0: "Nula. Čistá, krásná nula.",
    13: "Třináctka. Radši dneska nic nepodepisuj.",
    15: "Přesně napůl. Ani tam, ani sem.",
    MAGIC_MAX: "Třicet! Víc to fakt nejde. 🤯",
}


def magic_number(rng=random) -> int:
    """🔢 Magické číslo 0–30, občas -1."""
    if rng.random() < NEGATIVE_CHANCE:
        return -1
    return rng.randint(0, MAGIC_MAX)
