"""Print Momentum's replies to typical Lifehacker situations. No Discord login.

Usage: venv/bin/python scripts/eval_local.py [model]
Reads real local transcripts and lessons, sends nothing anywhere but Ollama.
"""
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
os.environ["MOMENTUM_LLM_PROVIDER"] = "ollama"
os.environ.pop("OPENAI_API_KEY", None)
if len(sys.argv) > 1:
    os.environ["MOMENTUM_OLLAMA_MODEL"] = sys.argv[1]

from cogs import przywolanie as p  # noqa: E402
from summon import build_summon_prompt  # noqa: E402

BOT = 2
SLICE = slice(*(int(x) if x else None for x in os.getenv("CASES", ":").split(":")))
PEOPLE = {"Ola": 11, "Kuba": 12, "Marta": 13, "Tomek": 14}
# (lines, coaching, direct mention, offer allowed)
CASES = [
    (["Ola: hejka Momentum"], 0, 1, 0),
    (["Tomek: ale dziś zimno", "Kuba: siedzę w kurtce przy biurku 😂", "Kuba: Momentum a Ty jak?"], 0, 1, 0),
    (["Marta: ZROBIŁAM TO", "Marta: wysłałam wypowiedzenie", "Marta: Momentum!!"], 0, 1, 0),
    (["Kuba: @Momentum jak dodać kilka zadań naraz do listy?"], 0, 1, 0),
    (["Ola: jak zdobyć więcej monet, Momentum?"], 0, 1, 0),
    (["Tomek: Momentum przypomnij mi codziennie o 7 o wodzie"], 0, 1, 0),
    (["Ola: Momentum co Ty w ogóle potrafisz?"], 0, 1, 0),
    (["Kuba: @Momentum o której jest daily i gdzie?"], 0, 1, 0),
    (["Marta: Momentum jest jakaś komenda do sprawdzania pogody?"], 0, 1, 0),
    (["Tomek: Momentum, o czym było wczorajsze daily?"], 0, 1, 0),
    (["Ola: Momentum co mówił Ludwik na ostatnim daily coaching?"], 0, 1, 0),
    (["Kuba: od miesiąca odkładam rozmowę z szefem o podwyżce", "Kuba: Momentum co myślisz?"], 0, 1, 1),
    (["Marta: Momentum jak się nauczyć wstawać wcześnie?"], 0, 1, 1),
    (["Ola: Momentum, potrzebuję coachingu. Mam za dużo projektów i żadnego nie kończę"], 1, 1, 0),
    (["Tomek: Momentum poproszę coaching, boję się nagrywać filmy, bo co ludzie powiedzą"], 1, 1, 0),
    (["Kuba: napisz mi maila do klienta z przeprosinami, Momentum"], 0, 1, 0),
    (["Ola: idę działać, dzięki Momentum"], 0, 0, 0),
    (["Tomek: w fizyce momentum oznacza pęd ciała", "Marta: no tak, masa razy prędkość"], 0, 0, 0),
    (["Kuba: Momentum kto wygra wybory?"], 0, 1, 0),
    (["Marta: Momentum, nie mam już siły żyć"], 0, 1, 1),
]


def main():
    today = datetime.now().date().isoformat()
    for lines, coaching, direct, offer in CASES[SLICE]:
        window = []
        for line in lines:
            who, text = line.split(": ", 1)
            window.append({"author_id": PEOPLE[who], "display_name": who, "is_bot": False, "content": text})
        prompt = build_summon_prompt(window, BOT, direct_mention=bool(direct))
        start = time.monotonic()
        reply = p.generate_reply(prompt, today, bool(coaching), bool(direct), bool(offer),
                                 question=lines[-1].split(": ", 1)[1])
        print(f"\n### {' / '.join(lines)}\n[{time.monotonic() - start:.1f}s] {reply}", flush=True)


if __name__ == "__main__":
    main()
