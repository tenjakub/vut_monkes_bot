"""🍀 Štěstíčko na den: pro každého člověka a den jiné, ale celý den stejné (žádné točení znovu)."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date

FOOD = [
    "Economy 1 bude dneska trefa.",
    "Smažák. Dneska rozhodně smažák. 🧀",
    "Dej si polévku navíc, zasloužíš si ji.",
    "Pizza tě dneska nezklame. 🍕",
    "V menze ti dneska nabere víc. Možná.",
    "Dneska radši restaurace, menza má slabší den.",
    "Co si dáš, to ti bude chutnat. Dokonce i rizoto.",
    "Vyhni se všemu, co se jmenuje „specialita šéfkuchaře“.",
]
TRANSIT = [
    "Tramvaj ti dneska přijede přesně, jak bude potřeba. 🚋",
    "Dneska ti ujede 12. Ale hned za ní pojede další.",
    "Na zastávce potkáš někoho známého.",
    "Dneska je den na chůzi. Nebo na kolo. 🚲",
    "Šalinou dneska pojedeš vsedě. Zázraky se dějí.",
    "Noční N99 bude dneska tvůj kamarád. 🌙",
]
SCHOOL = [
    "Projekt se dneska skoro napíše sám. Skoro. 💻",
    "Na přednášce to dneska bude dávat smysl.",
    "Dneska se ti podaří najít bug na první pokus. 🐛",
    "Deadline je dál, než si myslíš. Nebo blíž. Radši se podívej.",
    "Dneska dostaneš dobrou radu od spolužáka.",
    "Kód ti dneska projde testy napoprvé. Nevěř tomu, ale je to tak.",
    "Dneska je ideální den nic neodevzdávat. Ale jen dneska.",
]
EVENING = [
    "Večer padne pivo. Nebo dvě. 🍺",
    "Večer je ideální na film a brzké spaní. Ha ha.",
    "Večer tě někdo pozve, kam jsi nečekal(a).",
    "Večer se vyplatí zůstat na koleji. 🏠",
    "Večer ti chutná pivo, které jsi nikdy nepil(a).",
    "Večer budeš řešit, kdo půjde zítra na oběd.",
]
ADVICE = [
    "Napij se vody. Fakt. 💧",
    "Odpověz dneska na tu zprávu, co odkládáš.",
    "Ulož si práci. A pak ještě jednou.",
    "Zavolej domů, budou mít radost.",
    "Dneska nekupuj nic, co je v akci jen na oko. 🎣",
    "Uvař si čaj a dej si pauzu. ☕",
    "Zalij kytku. Jestli nějakou máš.",
]


@dataclass(frozen=True)
class Fortune:
    stars: int  # 1–5
    number: int  # šťastné číslo 1–99
    food: str
    transit: str
    school: str
    evening: str
    advice: str


def _rng(user_id: int, day: date) -> random.Random:
    digest = hashlib.sha256(f"stesti:{user_id}:{day.isoformat()}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def fortune(user_id: int, day: date) -> Fortune:
    rng = _rng(user_id, day)
    return Fortune(
        stars=rng.choices([1, 2, 3, 4, 5], weights=[1, 2, 4, 4, 2])[0],
        number=rng.randint(1, 99),
        food=rng.choice(FOOD),
        transit=rng.choice(TRANSIT),
        school=rng.choice(SCHOOL),
        evening=rng.choice(EVENING),
        advice=rng.choice(ADVICE),
    )
