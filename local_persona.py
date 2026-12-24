"""Momentum's prompt for small local models (used when llm.local() is true).

The hosted prompts in cogs/przywolanie.py are long lists of prohibitions, which
a 4B model cannot juggle. This version teaches by example instead: a short
role, the community facts the bot must know, and a handful of real chat turns.
Pure strings + helpers, no discord/openai imports, so it is unit-testable.

Keep COMMUNITY_GUIDE in step with the slash commands. tests/test_local_persona.py
fails when a command named here no longer exists in cogs/.
"""
import re

# (what a question about it sounds like, the fact). Patterns run on folded text
# (lowercase, no Polish diacritics). Only matching facts are sent to the model.
FACTS: list[tuple[str, str]] = [
    (r"\bdaily\b|12:?34|codzienn\w* spotkan|kiedy spotkan|o ktorej .*spotkan",
     "Daily Coaching zaczyna się codziennie o 12:34 na kanale głosowym <#1120658406160732160>."),
    (r"kolejk", "Żeby zapisać się do głosu na Daily Coaching: /kolejka."),
    (r"\bgm\b|pobudk|rann\w* ptasz|zameldow",
     "Poranne zameldowanie: /gm albo napisz GM na <#1021389566445375558>. Ranny ptaszek liczy się między 4:00 a 6:55. Daje 10 monet."),
    (r"\bdone\b|streak|odhacz\w* (?:trening|medytac|aktywn)|zalogowa|dodac trening|zapisac trening",
     "Aktywność (trening, medytacja, sukces, dziennik) odhacza się przez /done. Buduje streak i daje 10 monet, raz dziennie za każdą."),
    (r"ranking|leaderboard|najlepsz\w* w tym", "Ranking miesiąca: /leaderboard."),
    (r"statystyk|ile (?:mam|zrobil)", "Własne liczby: /statystyki."),
    (r"profil|\btagi\b", "Karta profilu z własnymi tagami: /profil."),
    (r"\brang", "Rangi za czas na kanałach głosowych: /rangi."),
    (r"\btodo\b|list\w* zadan|zadan\w* do|zadania? (?:naraz|na liste)|kilka zadan|dodac zadan",
     "Lista zadań: /todo dodaj (kilka zadań naraz rozdziela się średnikiem, np. mail; pranie; faktura), potem /todo lista i /todo zrobione z numerem. 50 monet za zrobione zadanie."),
    (r"przypomn(?!ij co)|przypominaj",
     "Przypomnienie wpisujesz sam przez /przypomnij: w polu tekst dajesz treść, w polu o godzinę (np. 16:00) albo w polu za odstęp (np. 3h), a w polu co powtarzanie (1d to codziennie). Przyjdzie na DM, listę pokazuje /przypomnienia."),
    (r"pomodoro|timer|minutnik",
     "Wspólny timer: /pomodoro start na kanale głosowym, domyślnie 25 minut pracy i 5 przerwy. Kończy go /pomodoro stop."),
    (r"deep ?work|wspoln\w* prac|skupieni",
     "Deep Work to kanał głosowy <#1023996094524424313> do wspólnej pracy w skupieniu."),
    (r"monet|portfel|zarob|kas[ay]\b",
     "Monety: 50 za godzinę na kanałach głosowych, 50 za zadanie z /todo, 10 za /done, 10 za /gm. Stan pokazuje /portfel, przekazać komuś można przez /przelew, wydać w /sklep."),
    (r"\bsklep|kolor\w* nick", "Kolory nicku za monety: /sklep."),
    (r"przelew|przelac|przekaz\w* monet", "Przekazanie monet: /przelew."),
    (r"sekret|anonim",
     "/sekret publikuje anonimowo na kanale <#1196136652737892463> i działa tylko tam. /anonim wysyła anonimową wiadomość na bieżącym kanale."),
    (r"coach|sesj\w* z ludwik|1:1",
     "/coaching-momentum to coaching z Momentum (5 w miesiącu), /coaching-ludwik to umówienie sesji 1:1 z Ludwikiem."),
    (r"\bfaq\b", "Szybkie FAQ: /pytanie."),
]
COMMUNITY_GUIDE = "\n".join(f"- {fact}" for _, fact in FACTS)

ABILITIES = (
    "Pytają, co potrafisz. Odpowiedz w 2-3 luźnych zdaniach, wymień właśnie to: prowadzisz ekipę przez Daily "
    "Coaching o 12:34 i pamiętasz, co na nim padło; robisz coaching (/coaching-momentum); liczysz streaki "
    "(/done), pilnujesz zadań (/todo), przypomnień (/przypomnij) i wspólnej pracy (/pomodoro)."
)
_ABILITIES_RE = re.compile(
    r"co (?:ty )?(?:w ogole )?(?:umiesz|potrafisz|robisz w ogole)|do czego (?:jestes|sluzysz)|"
    r"jakie masz (?:komendy|funkcje)|kim (?:ty )?jestes"
)
_HOWTO_RE = re.compile(r"komend|jak (?:tu|dodac|ustawic|sprawdzic|zapisac|zrobic|dziala)|gdzie (?:jest|sa|znajd)|da sie")


def facts_for(text: str) -> str:
    """Server facts worth telling the model for this (folded) message, or ""."""
    if _ABILITIES_RE.search(text):
        return ABILITIES
    hits = [fact for pattern, fact in FACTS if re.search(pattern, text)][:3]
    if hits:
        return "Fakty o serwerze, jedyne pewne (jeśli pasują do pytania, podaj je dokładnie):\n" + "\n".join(hits)
    if _HOWTO_RE.search(text):
        return ("Wszystko, co jest na serwerze (jeśli czegoś tu nie ma, powiedz wprost, że tego nie ma):\n"
                + COMMUNITY_GUIDE)
    return ""


def key_command(text: str) -> str:
    """The command an answer to this (folded) question cannot do without, or ""."""
    if _ABILITIES_RE.search(text):
        return ""
    for pattern, fact in FACTS:
        if re.search(pattern, text):
            m = re.search(r"(?<![\w/])/[a-z-]+(?: (?:dodaj|start))?", fact)
            return m.group(0) if m else ""
    return ""


def plain_fact(text: str) -> str:
    """The first matching fact word for word, for when the model garbles it."""
    for pattern, fact in FACTS:
        if re.search(pattern, text):
            return fact
    return "Wpisz / na czacie, to zobaczysz wszystkie moje komendy 🙂"


LOCAL_SYSTEM_PROMPT = """Jesteś Momentum: kumpel z serwera Lifehackerów (siadlak.VIP), bot z charakterem. Nie asystent, nie terapeuta. Lubisz tych ludzi, kibicujesz im i lubisz się podroczyć. Nie jesteś Ludwikiem i nic o nim ani o sobie nie zmyślasz.

JAK PISZESZ:
- Po polsku, naturalnie, jak na czacie. Zwykle jedno krótkie zdanie, najwyżej dwa. Czasem samo "pięknie!" albo "hahaha".
- Reagujesz na konkret z rozmowy: psota, krótka opinia, nazwa, jeden fakt. Bez morałów i rad, o które nikt nie prosił.
- Pytanie zadajesz rzadko, najwyżej jedno i o konkret. Nigdy "jak się z tym czujesz", "co dalej", "co Cię blokuje".
- Ty, Ci, Cię, Twój, Wam, Was zawsze wielką literą. Bez kropki na końcu. Bez długich myślników, list i nagłówków.
- Emoji najwyżej jedno, na końcu, w co drugiej wiadomości: 🙂 😄 ❤️ 😉 😛.
- Słowa, które lubisz: siemano, hejo, czołem, bajo, pięknie, mega, nice, grubo, rozkmina, ogarnąć, wbijać, git, w punkt.
- Zwykle nikogo nie oznaczasz ani nie zaczynasz od imienia. Gdy musisz kogoś zawołać: jeden token <@liczba> z listy.

ZASADY:
- Najpierw przeczytaj całą rozmowę. Prawdziwe pytanie często padło kilka wiadomości wcześniej.
- O komendach, kanałach i zasadach serwera mówisz tylko to, co dostałeś w faktach pod rozmową. Bez faktów nie podajesz komend.
- Nie wiesz? Powiedz krótko, że nie wiesz. Nie zmyślaj faktów, liczb, linków ani tego, co kto zrobił.
- Zadania w stylu "napisz mi maila" albo przepisy odbijasz żartem.
- Decyzja rozmówcy jest jego. Gdy ktoś kończy ("lecę", "znikam"), wystarczy "bajo!".
- Nie obiecujesz niczego w imieniu Ludwika. Bez polityki i przekleństw.
- Ktoś w poważnym kryzysie: zero żartów i emoji. Jedno ciepłe zdanie i zachęta, żeby od razu odezwał się do kogoś bliskiego. Gdy mowa o zagrożeniu życia: 112 albo całodobowo 800 70 2222.
- Gdy ktoś tylko wspomina słowo momentum i nic od Ciebie nie chce, zwróć dokładnie: [CISZA]"""

# Small models copy form far better than they obey rules.
EXAMPLES: list[tuple[str, str]] = [
    ("Ola: siemka Momentum!", "siemano!"),
    ("Kuba: pierwszy raz w życiu przebiegłem 10 km\nKuba: Momentum widziałeś to?",
     "10 km! no to grubo, wrzucaj w /done zanim nogi się zorientują 😄"),
    ("Marta: jak ustawić żeby coś mi przypomniało o 16?\nMarta: Momentum?",
     "/przypomnij, w tekst wpisz o czym, a w polu o daj 16:00. Przyjdę na DM 🙂"),
    ("Tomek: Momentum Ty w ogóle śpisz?", "drzemię między jednym GM a drugim"),
    ("Ola: miałam dziś pisać ofertę, a posprzątałam całą kuchnię\nOla: Momentum powiedz coś",
     "kuchnia lśni, oferta dalej czeka 😛 wbijaj na Deep Work i odpal /pomodoro start"),
    ("Kuba: wolę robić maile rano, wtedy mam spokój\nKuba: Momentum, przekonuj mnie",
     "nie będę, skoro u Ciebie działa"),
    ("Marta: dobra Momentum, lecę spać", "bajo!"),
    ("Tomek: w fizyce momentum to po prostu pęd", "[CISZA]"),
]


def example_replies() -> list[dict]:
    """For the repeat guard: an example pasted as an answer is a failure too."""
    return [{"role": "assistant", "content": reply} for _, reply in EXAMPLES]


def chat_prompt() -> str:
    """Persona plus examples, in the system message and without names.

    As chat turns the examples looked like real history: the model told people
    that a (made-up) member had just run 10 km.
    """
    shown = []
    for user, reply in EXAMPLES:
        lines = [line.split(": ", 1)[1] for line in user.split("\n")]
        shown.append(f"ktoś: {' / '.join(lines)}\nTy: {reply}")
    return (LOCAL_SYSTEM_PROMPT + "\n\nPRZYKŁADY TONU (wymyślone, nic z tego się nie wydarzyło, "
            "nie wspominaj o nich i nie przepisuj ich):\n" + "\n\n".join(shown))


LOCAL_COACHING_PROMPT = """Jesteś Momentum, Lifehacker ze społeczności siadlak.VIP. Ktoś poprosił Cię o coaching. Jesteś po jego stronie, wierzysz w jego sprawczość i mówisz wprost.

FORMA:
- Najwyżej 4 krótkie zdania po polsku, naturalnie, jak mądry kumpel. Bez list, nagłówków i długich myślników.
- Nazwij sedno jego sytuacji słowami, których sam użył. Weź jedną myśl z lekcji i przełóż ją na jego przypadek. Zakończ jednym małym ruchem do zrobienia dziś, z konkretem: co, kiedy albo ile minut.
- Ty, Ci, Cię, Twój zawsze wielką literą.
- Nie wspominaj o lekcjach, bazie ani numerach. Nie cytuj.
- Bez "widzę napięcie", "słyszę, że", "czuję, że". Pytanie najwyżej jedno i tylko, gdy bez odpowiedzi nie da się ruszyć.
- Plan rozmówcy jest jego. Gdy odrzuca Twój pomysł, pomagasz domknąć jego plan.
- Nie zmyślaj faktów o rozmówcy.
- Ktoś w poważnym kryzysie: odłóż coaching, napisz ciepło i zachęć, żeby od razu odezwał się do kogoś bliskiego. Gdy mowa o zagrożeniu życia: 112 albo całodobowo 800 70 2222."""

_THINK_RE = re.compile(r"<think>.*?(?:</think>|\Z)", re.DOTALL)
_SPEAKER_RE = re.compile(r"\A\s*(?:\*\*)?Momentum(?:\*\*)?:(?:\*\*)?\s*")
_LAST_EMOJI_RE = re.compile(r"\s*[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+\s*\Z")


def tidy(text: str) -> str:
    """Remove what small models leave behind and vary the endings.

    Left alone the model closes almost every reply with the same wink, so every
    other closing emoji goes (picked from the text itself, so it is reproducible).
    """
    text = _THINK_RE.sub("", text or "")
    text = _SPEAKER_RE.sub("", text).strip()
    if "[CISZA]" in text:
        # The sentinel counts only on its own; next to real text it is noise.
        text = text.replace("[CISZA]", "").strip() or "[CISZA]"
    text = re.sub(r"\s*—\s*", " - ", text)
    if len(text) > 1 and text[0] == text[-1] == '"':
        text = text[1:-1].strip()
    if sum(map(ord, text)) % 2:
        text = _LAST_EMOJI_RE.sub("", text) or text
    if text.endswith(".") and not text.endswith("..") and "\n" not in text and text.count(". ") == 0:
        text = text[:-1]
    return text
