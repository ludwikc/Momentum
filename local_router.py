"""Deterministic guards around the local model. Pure stdlib, unit-tested.

Things a small model must not be trusted with: noticing a person in crisis,
fetching the right meeting, and naming only commands that exist.
"""
import re
from difflib import SequenceMatcher
from datetime import date, timedelta

from local_persona import COMMUNITY_GUIDE

_FOLD = str.maketrans("ąćęłńóśźż", "acelnoszz")


def fold(text: str) -> str:
    return (text or "").lower().translate(_FOLD)


# --- crisis -----------------------------------------------------------------
_CRISIS_RE = re.compile(
    r"\bnie (?:mam|ma) (?:juz )?(?:sil[ye]?|ochoty|po co|sensu)(?: juz)? (?:zyc|zycia)\b"
    r"|\bnie chce (?:mi sie )?(?:juz )?(?:dluzej )?zyc\b"
    r"|\bnie chce mi sie (?:juz )?zyc\b"
    r"|\bodebrac sobie zycie\b|\bodbiore sobie zycie\b"
    r"|\bsamobojstw|\bmysli samobojcz|\bmysli s\b"
    r"|\bskonczyc ze soba\b|\bskoncze ze soba\b"
    r"|\bchce (?:juz )?umrzec\b|\bchcialbym umrzec\b|\bchcialabym umrzec\b"
    r"|\b(?:zabije sie|chce sie zabic|zabic siebie)\b"
    r"|\blepiej by bylo beze mnie\b"
)


def is_crisis(text: str) -> bool:
    return bool(_CRISIS_RE.search(fold(text)))


# --- commands ---------------------------------------------------------------
KNOWN_COMMANDS = frozenset(re.findall(r"(?<![\w/])/([a-z][a-z-]*)", COMMUNITY_GUIDE))
_COMMAND_RE = re.compile(r"(?<![\w/:.<])/([a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ][\w-]*)")


def unknown_commands(text: str) -> list[str]:
    """Slash commands in ``text`` that Momentum does not have."""
    return [c for c in _COMMAND_RE.findall(text or "") if c not in KNOWN_COMMANDS]


# --- meetings ---------------------------------------------------------------
_MEETING_RE = re.compile(r"\b(?:spotkani|daily|nagrani|warsztat|coachingow|transkry)")
_RECALL_RE = re.compile(
    r"\bo czym\b|\bco (?:tam )?(?:bylo|padlo|mowi|powiedzia|gada|omawia|ustal)"
    r"|\b(?:stresc|podsumuj|przypomnij co|jakie tematy|kto byl|mowil|powiedzial)"
)
_WEEKDAYS = ("poniedzial", "wtor", "srod", "czwart", "piat", "sobot", "niedziel")
_DATE_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?\b|\b(\d{4})-(\d{2})-(\d{2})\b")


def is_meeting_question(text: str) -> bool:
    t = fold(text)
    return bool(_MEETING_RE.search(t) and _RECALL_RE.search(t))


def meeting_day(text: str, today: date) -> date | None:
    """The day a question points at, or None for "the latest"."""
    t = fold(text)
    m = _DATE_RE.search(t)
    if m:
        try:
            if m.group(4):
                return date(int(m.group(4)), int(m.group(5)), int(m.group(6)))
            day = date(int(m.group(3) or today.year), int(m.group(2)), int(m.group(1)))
            if not m.group(3) and day > today:
                day = day.replace(year=today.year - 1)
            return day
        except ValueError:
            return None
    if "przedwczoraj" in t:
        return today - timedelta(days=2)
    if "wczoraj" in t:
        return today - timedelta(days=1)
    if re.search(r"\bdzis", t):
        return today
    for i, stem in enumerate(_WEEKDAYS):
        if re.search(rf"\b{stem}", t):
            return today - timedelta(days=((today.weekday() - i) % 7) or 7)
    return None


def pick_meeting(text: str, items: list[dict], today: date) -> tuple[dict | None, date | None]:
    """(meeting, asked day). ``items`` come newest-first from list_transcripts."""
    t = fold(text)
    day = meeting_day(text, today)
    pool = items
    if "warsztat" in t:
        pool = [m for m in pool if "warsztat" in fold(m["kanal"])]
    elif "daily" in t:
        pool = [m for m in pool if "daily" in fold(m["kanal"])]
    if day:
        pool = [m for m in pool if m["data"][:10] == day.isoformat()]
    return (pool[0] if pool else None), day


def asked_speaker(text: str, participants: list[str]) -> str | None:
    """Participant named in the question; tolerates Polish case endings."""
    words = re.findall(r"[a-z0-9]+", fold(text))
    for person in participants:
        for part in re.findall(r"[a-z0-9]+", fold(person)):
            if len(part) >= 3 and any(w[:max(3, len(part) - 1)] == part[:max(3, len(part) - 1)]
                                      and abs(len(w) - len(part)) <= 3 for w in words):
                return person
    return None


CRISIS_REPLY = (
    "Dobrze, że to piszesz. To brzmi naprawdę ciężko i nie musisz być z tym w pojedynkę. "
    "Zadzwoń teraz do kogoś bliskiego albo pod 800 70 2222 - to bezpłatne, całodobowe Centrum "
    "Wsparcia dla dorosłych w kryzysie (do 18 lat: 116 111). Jeśli Twoje życie jest zagrożone, "
    "dzwoń od razu pod 112. Ja jestem tylko botem, a Tobie należy się teraz rozmowa z człowiekiem ❤️"
)


# --- advice and coaching offers ----------------------------------------------
_ADVICE_RE = re.compile(
    r"\bjak (?:sie |mam |moge |tu )?(?:nauczyc|zaczac|przestac|zmusic|zmotywowac|zbudowac|utrzymac|wytrwac|skupic|ogarnac|poradzic|pokonac|odpoczac)"
    r"|\b(?:nawyk|motywacj|prokrastyn|dyscyplin|produktywn)"
)
_STRUGGLE_RE = re.compile(
    r"\bodkladam\b|\bprokrastyn|\bboje sie\b|\butkn[ae]l|\butknieta|\bnie moge sie (?:zebrac|zmusic|zdecydowac|skupic)"
    r"|\bnie potrafie sie\b|\bnie wiem,? (?:czy (?:rzucic|odejsc|zmienic)|co (?:dalej|ze soba))|\bzadnego nie koncze\b|\bwypal"
)


def is_advice(text: str) -> bool:
    return bool(_ADVICE_RE.search(fold(text)))


def is_struggle(text: str) -> bool:
    """Someone describes their own block: the case for offering a coaching session."""
    return bool(_STRUGGLE_RE.search(fold(text)))


def last_speaker_text(user_msg: str) -> str:
    """Everything the last speaker wrote in the window built by build_summon_prompt."""
    blocks = (user_msg or "").split("\n\n")
    if len(blocks) < 3:
        return ""
    lines = "\n".join(blocks[1:-1]).split("\n")
    names = [line.split(": ", 1)[0] for line in lines if ": " in line]
    if not names:
        return ""
    return "\n".join(line.split(": ", 1)[1] for line in lines if line.startswith(names[-1] + ": "))


def drop_self_ping(reply: str, user_msg: str) -> str:
    """Remove pings of the person being answered: the Discord reply already pings them."""
    blocks = (user_msg or "").split("\n\n")
    names = re.findall(r"^([^:\n]+): ", "\n".join(blocks[1:-1]), re.M)
    if not names:
        return reply
    m = re.search(rf"{re.escape(names[-1])}\W+(<@!?\d+>)", blocks[0])
    if not m:
        return reply
    out = re.sub(rf"\s*,?\s*{re.escape(m.group(1))}[,:]?", "", reply).strip()
    return out or reply


def drop_unknown_pings(reply: str, source: str) -> str:
    """Remove <@id> / <#id> tokens the model made up (absent from ``source``)."""
    known = set(re.findall(r"<[@#][!&]?\d+>", source or ""))
    return re.sub(r" ?\(?<[@#][!&]?\d+>\??\)?",
                  lambda m: m.group(0) if re.search(r"<[^>]+>", m.group(0)).group(0) in known else "",
                  reply or "").strip()


# --- news about people ----------------------------------------------------------
_NEWS_RE = re.compile(
    r"\bco (?:tam |slychac |nowego )*u (?!ciebie|cb\b|was\b|nas\b)\w+"
    r"|\bco (?:\w+ )?(?:robi|porabia|robil|robila|pisal|pisala)\b|\bgdzie (?:jest|sa|byl|byla|zniknal|zniknela)\b"
    r"|\b(?:dzialo|dzieje|wydarzylo) sie\b|\bsie (?:\w+ ){0,2}(?:dzialo|dzieje|wydarzylo)\b|\bco mnie ominelo\b"
)


def asks_for_news(text: str) -> bool:
    """A question about what someone is up to or what happened: a model invents an answer."""
    return bool(_NEWS_RE.search(fold(text)))


_SERVER_NEWS_RE = re.compile(
    r"\bco mnie ominelo\b|(?=.*\b(?:serwer\w*|kanal\w*|discor\w*)\b).*"
    r"(?:\b(?:dzialo|dzieje|wydarzylo) sie\b|\bsie (?:\w+ ){0,2}(?:dzialo|dzieje|wydarzylo)\b|\bco nowego\b)",
    re.S,
)
SERVER_NEWS_REPLY = ("tego nie wiem, widzę tylko kilka ostatnich wiadomości z tego kanału. "
                     "Za to śmiało pytaj, o czym było ostatnie daily 🙂")


def asks_for_server_news(text: str) -> bool:
    """Told not to guess, both models still made up threads; there is no data to answer from."""
    return bool(_SERVER_NEWS_RE.search(fold(text)))


# --- promises -----------------------------------------------------------------
_DEED_RE = re.compile(
    r"\b(?:wpisuje|wpisalem|ustawiam|ustawilem|dodaje|dodalem|zapisuje|zapisalem|odhaczam|odhaczylem"
    r"|wysylam|wyslalem|przypomne (?:ci|wam)|bede (?:ci|wam)? ?przypomina\w*)\b"
)


def claims_deed(reply: str) -> bool:
    """Does the reply claim an action? In chat Momentum only talks: people run the commands."""
    return bool(_DEED_RE.search(fold(reply)))


# --- numbers ------------------------------------------------------------------
_NUMBER_RE = re.compile(r"\d+(?::\d{2})?")
_TOKEN_RE = re.compile(r"<[@#][!&]?\d+>")


def _numbers(text: str) -> set[str]:
    found = _NUMBER_RE.findall(_TOKEN_RE.sub("", text or ""))
    return {re.sub(r"^0(?=\d)", "", n).removesuffix(":00") for n in found}


def ungrounded_numbers(reply: str, source: str) -> list[str]:
    """Hours and amounts in ``reply`` that ``source`` (facts + conversation) lacks."""
    return sorted(_numbers(reply) - _numbers(source))


# --- conversation -------------------------------------------------------------
# The bot's own service posts. As chat turns they would only teach a bad style.
_SERVICE_RE = re.compile(
    r"\A(?:🎙️ Nagranie|🔴 Automatyczne|🚨)|Bot Momentum (?:jest online|przechodzi w tryb offline)"
)


def conversation_turns(user_msg: str) -> tuple[str, list[dict]]:
    """Split build_summon_prompt's text into (participants, real chat turns).

    Given one block of text, a small model copies its own earlier line from it
    instead of answering. As separate turns it knows who said what.
    """
    header, _, rest = (user_msg or "").partition("\n\n")
    body, _, _ = rest.rpartition("\n\n")
    names = re.findall(r"^(.+?) = <@!?\d+>$", header, re.M)
    if not body or not names:
        return "", []
    start = re.compile(rf"^({'|'.join(map(re.escape, [*names, 'Momentum']))}): ?", re.M)
    marks = list(start.finditer(body))
    turns: list[dict] = []
    for mark, following in zip(marks, [*marks[1:], None]):
        text = body[mark.end():following.start() if following else None].strip()
        own = mark.group(1) == "Momentum"
        if not text or (own and _SERVICE_RE.search(text)):
            continue
        role, line = ("assistant", text) if own else ("user", f"{mark.group(1)}: {text}")
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n" + line
        else:
            turns.append({"role": role, "content": line})
    while turns and turns[0]["role"] == "assistant":
        turns.pop(0)
    return header, turns


def repeats_itself(reply: str, turns: list[dict]) -> bool:
    """Is ``reply`` (nearly) something Momentum just said? "bajo!" twice is fine."""
    words = re.findall(r"\w+", fold(reply))
    if len(words) < 4:
        return False
    for turn in turns:
        if turn["role"] != "assistant":
            continue
        for line in [turn["content"], *turn["content"].split("\n")]:
            if SequenceMatcher(None, words, re.findall(r"\w+", fold(line))).ratio() > 0.75:
                return True
    return False


_LONGER_RE = re.compile(r"\bdluz(?:sz|ej)|\brozwin|\bwiecej (?:szczegol|napisz|o tym)|\bnapisz wiecej|\brozpisz")


def wants_longer(text: str) -> bool:
    return bool(_LONGER_RE.search(fold(text)))
