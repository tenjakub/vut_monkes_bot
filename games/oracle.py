"""🔮 Věštecká koule: odpovědi ve studentském stylu."""

from __future__ import annotations

import random

YES = [
    "Jednoznačně ano. ✅",
    "Hvězdy říkají ano. A hvězdy se nepletou. ✨",
    "Ano. Ale nikomu neříkej, že ti to řekla koule.",
    "Jasně, to dáš levou zadní.",
    "Ano, stejně jisté jako Economy v Kolejní.",
    "Na 99 %. To jedno procento je tramvaj, co nepřijede.",
]
MAYBE = [
    "Zeptej se znovu po obědě. Hladová koule nevěští.",
    "Možná. Záleží, kolik toho dneska stihneš prospat.",
    "Koule se zamlžila. Asi je zkouškové.",
    "Těžko říct. Hoď si mincí, ta to ví líp.",
    "Na tohle ti odpoví až pivo. 🍺",
    "Spíš opravný termín než řádný.",
]
NO = [
    "Ne. Ani omylem. ❌",
    "Spíš ne. Ale jdi na pivo, to pomůže.",
    "Ne. A ani se neptej podruhé.",
    "Koule říká ne. Koule je ale taky jen koule.",
    "Ne, jako že ti dneska nepojede 12 včas.",
    "Na to zapomeň a jdi se radši učit.",
]
ANSWERS = YES + MAYBE + NO


def answer(rng=random) -> str:
    return rng.choice(ANSWERS)
