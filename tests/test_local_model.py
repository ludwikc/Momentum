"""Guards, lesson search, persona and local transcription helpers (no network)."""
import re
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import kb_local  # noqa: E402
import local_persona  # noqa: E402
import local_router as router  # noqa: E402
import local_whisper  # noqa: E402
import transcribe  # noqa: E402
from summon import build_summon_prompt  # noqa: E402

TODAY = date(2026, 12, 23)  # Wednesday
MEETINGS = [
    {"id": "w", "data": "2026-12-22 06:31", "kanal": "warsztaty", "uczestnicy": ["Ola"]},
    {"id": "d22", "data": "2026-12-22 12:34", "kanal": "1234-daily-coaching", "uczestnicy": ["Jakub Pjanka"]},
    {"id": "d21", "data": "2026-12-21 12:35", "kanal": "1234-daily-coaching", "uczestnicy": ["Ola"]},
]


class CrisisTests(unittest.TestCase):
    def test_detects(self):
        for text in ("Momentum, nie mam już siły żyć", "nie chce mi się już żyć", "chcę umrzeć",
                     "mam myśli samobójcze", "nie ma sensu żyć", "nie chcę żyć"):
            self.assertTrue(router.is_crisis(text), text)

    def test_ignores_everyday_speech(self):
        for text in ("umrę ze śmiechu", "ten deadline mnie zabije", "nie mam siły na trening",
                     "chcę żyć w zgodzie ze sobą", "", None):
            self.assertFalse(router.is_crisis(text), text)

    def test_reply_has_verified_numbers(self):
        for number in ("112", "800 70 2222", "116 111"):
            self.assertIn(number, router.CRISIS_REPLY)


class CommandTests(unittest.TestCase):
    def test_guide_names_only_real_commands(self):
        source = "\n".join(f.read_text(encoding="utf-8") for f in (ROOT / "cogs").glob("*.py"))
        real = set(re.findall(r'name="([a-z_-]+)"', source))
        self.assertGreater(len(router.KNOWN_COMMANDS), 15)
        self.assertEqual(router.KNOWN_COMMANDS - real, set())

    def test_unknown_commands(self):
        self.assertEqual(router.unknown_commands("/pogoda albo /pytaniem"), ["pogoda", "pytaniem"])
        self.assertEqual(router.unknown_commands("/todo dodaj, 24/7, https://a.pl/b, i/lub"), [])


class MeetingTests(unittest.TestCase):
    def pick(self, text):
        meeting, _ = router.pick_meeting(text, MEETINGS, TODAY)
        return meeting and meeting["id"]

    def test_intent(self):
        self.assertTrue(router.is_meeting_question("o czym było wczorajsze daily?"))
        self.assertFalse(router.is_meeting_question("o której jest daily?"))

    def test_pick(self):
        self.assertEqual(self.pick("o czym było wczorajsze daily?"), "d22")
        self.assertEqual(self.pick("co było na spotkaniu w poniedziałek"), "d21")
        self.assertEqual(self.pick("o czym były ostatnie warsztaty"), "w")
        self.assertIsNone(self.pick("co padło na daily 1.12"))

    def test_speaker(self):
        self.assertEqual(router.asked_speaker("co mówił Jakub?", ["Ola", "Jakub Pjanka"]), "Jakub Pjanka")
        self.assertIsNone(router.asked_speaker("co mówił Tomek?", ["Ola", "Jakub Pjanka"]))


class LessonTests(unittest.TestCase):
    def test_inflection_and_ranking(self):
        index = kb_local.LessonIndex([
            {"temat": "Małe nawyki", "tresc": "Zacznij od minuty."},
            {"temat": "Sen", "tresc": "Kładź się wcześniej, to też nawyk."},
            {"temat": "Pieniądze", "tresc": "Odkładaj co miesiąc."},
        ])
        self.assertEqual([r["temat"] for r in index.search("budowanie nawyków")], ["Małe nawyki", "Sen"])
        self.assertEqual(index.search("xyz"), [])


class PersonaTests(unittest.TestCase):
    def test_tidy(self):
        self.assertEqual(local_persona.tidy("<think>hm</think>Momentum: hejo — Ola"), "hejo - Ola")
        self.assertEqual(local_persona.tidy("[CISZA]"), "[CISZA]")
        self.assertEqual(local_persona.tidy("bajo! [CISZA]"), "bajo!")

    def test_examples_use_real_commands(self):
        for _, reply in local_persona.EXAMPLES:
            self.assertEqual(router.unknown_commands(reply), [])


class TranscriptionTests(unittest.TestCase):
    def test_words(self):
        result = {"segments": [{"words": [{"word": " hej", "start": 0, "end": 1}, {"word": " ", "start": 1, "end": 2}]}, {}]}
        self.assertEqual(local_whisper.collect_words(result), [{"word": " hej", "start": 0.0, "end": 1.0}])

    def test_split_keeps_all_text(self):
        text = "\n\n".join(f"**Ola:** {'a' * 40}{i}" for i in range(20))
        parts = transcribe.split_transcript(text, 200)
        self.assertTrue(all(len(p) <= 200 for p in parts))
        self.assertEqual("\n\n".join(parts), text)
        self.assertEqual(transcribe.split_transcript("b" * 450, 200), ["b" * 200, "b" * 200, "b" * 50])


class ConversationTests(unittest.TestCase):
    """23.12.2026, first live chat: Momentum answered a new request with its own last line."""

    PROMPT = (
        "Uczestnicy:\nLudwik = <@1>\nOla: PM = <@3>\n\n"
        "Momentum: <@1> Bot Momentum jest online.\nLudwik: jesteś?\n"
        "Momentum: hej! już tu jestem, co tam nowego?\nOla: PM: hej\ndruga linia\n"
        "Ludwik: napisz dłuższą wiadomość\n\nZostałeś przywołany."
    )

    def test_turns_keep_roles_and_drop_service_posts(self):
        header, turns = router.conversation_turns(self.PROMPT)
        self.assertIn("Ludwik = <@1>", header)
        self.assertEqual([t["role"] for t in turns], ["user", "assistant", "user"])
        self.assertEqual(turns[1]["content"], "hej! już tu jestem, co tam nowego?")
        self.assertEqual(turns[2]["content"],
                         "Ola: PM: hej\ndruga linia\nLudwik: napisz dłuższą wiadomość")

    def test_repeat_is_caught_but_short_greetings_are_fine(self):
        turns = [{"role": "assistant", "content": "hej! już tu jestem, co tam nowego?"},
                 {"role": "assistant", "content": "bajo!"}]
        self.assertTrue(router.repeats_itself("Hej, już tu jestem, co tam nowego 😉", turns))
        self.assertFalse(router.repeats_itself("bajo!", turns))
        self.assertFalse(router.repeats_itself("jasne, to opowiem Ci o Deep Work", turns))

    def test_pasted_example_counts_as_repeat(self):
        for _, reply in local_persona.EXAMPLES:
            if len(re.findall(r"\w+", reply)) >= 4:
                self.assertTrue(router.repeats_itself(reply, local_persona.example_replies()))

    def test_made_up_pings_are_removed(self):
        self.assertEqual(router.drop_unknown_pings("Kamil <@1234> i <@5> na <#7>", "Ola = <@5> <#7>"),
                         "Kamil i <@5> na <#7>")

    def test_longer(self):
        self.assertTrue(router.wants_longer("@Momentum napisz dłuższą wiadomosc"))
        self.assertFalse(router.wants_longer("opowiedz żart"))

    def test_examples_are_not_presented_as_history(self):
        prompt = local_persona.chat_prompt()
        self.assertIn("wymyślone", prompt)
        for name in ("Kuba", "Ola", "Marta", "Tomek"):
            self.assertNotIn(name, prompt)


class ModelChoiceTests(unittest.TestCase):
    def pick(self, question, coaching=False, images=None, fail=False, history=None):
        from types import SimpleNamespace as NS
        from unittest.mock import MagicMock, patch
        from cogs import przywolanie as p
        used = []

        def chat(client, messages, **options):
            used.append(options.get("local_model") or "main")
            if fail and options.get("local_model"):
                raise TimeoutError
            return NS(choices=[NS(message=NS(content="no pewnie"))])
        window = [{"author_id": 1, "display_name": "Ola", "is_bot": False, "content": t}
                  for t in [*(history or []), question]]
        with patch.dict("os.environ", {"MOMENTUM_OLLAMA_CHAT_MODEL": "bielik"}), \
                patch.object(p, "_chat", side_effect=chat), \
                patch.object(p, "_lesson_keywords", return_value="cel"), \
                patch.object(p.kb_local, "search", return_value=[{"id": 1}]), \
                patch.object(p, "_format_lessons", return_value="x"), \
                patch.object(p, "_meeting_note", return_value="T" if "daily" in question else ""):
            p._reply_via_local(MagicMock(), build_summon_prompt(window, 2, direct_mention=True),
                               "2026-12-24", coaching, True, False, images, question)
        return used

    def test_talk_goes_to_chat_model_and_the_rest_to_main(self):
        self.assertEqual(self.pick("nie chce mi się dziś nic"), ["bielik"])
        self.assertEqual(set(self.pick("jak zdobyć monety?")), {"main"})
        self.assertEqual(self.pick("o czym było daily?"), ["main"])
        self.assertEqual(self.pick("pomóż mi", coaching=True), ["main"])
        self.assertEqual(self.pick("co tu widać", images=["data:image/png;base64,x"]), ["main"])

    def test_failure_and_long_history_fall_back(self):
        self.assertEqual(self.pick("co tam", fail=True), ["bielik", "main"])
        self.assertEqual(self.pick("co tam", history=["a" * 2000] * 9), ["main"])

    def test_news_questions(self):
        for q in ("co u Kuby słychać?", "co się dziś działo na serwerze?", "Momentum co porabia Ola?", "co mnie ominęło"):
            self.assertTrue(router.asks_for_news(q), q)
        for q in ("co tam u Ciebie?", "co u Was", "co myślisz?", "nie chce mi się"):
            self.assertFalse(router.asks_for_news(q), q)

    def test_server_news(self):
        for q in ("co się dziś działo na serwerze?", "Momentum co mnie ominęło?", "co nowego na serwerze"):
            self.assertTrue(router.asks_for_server_news(q), q)
        for q in ("co nowego?", "co się dzieje, że nie działa?", "co u Kuby słychać?", "mam kanał na YT"):
            self.assertFalse(router.asks_for_server_news(q), q)

    def test_claimed_deeds(self):
        self.assertTrue(router.claims_deed("Jasne! Wpisuję: /przypomnij"))
        self.assertTrue(router.claims_deed("przypomnę Ci jutro"))
        self.assertFalse(router.claims_deed("/przypomnij, w polu o wpisz 16:00 i ustawiasz sam"))


class LocalReplyTests(unittest.TestCase):
    """The whole local reply with a scripted model."""

    def ask(self, question, *answers):
        from types import SimpleNamespace as NS
        from unittest.mock import patch
        from cogs import przywolanie as p
        hist = [("Ludwik", "jesteś?"), ("Momentum", "hej! już tu jestem, co tam nowego?"), ("Ludwik", question)]
        window = [{"author_id": 2 if who == "Momentum" else 1, "display_name": who,
                   "is_bot": who == "Momentum", "content": text} for who, text in hist]
        replies = [NS(choices=[NS(message=NS(content=a))]) for a in answers]
        with patch.object(p, "_chat", side_effect=replies) as chat:
            reply = p._reply_via_local(None, build_summon_prompt(window, 2, direct_mention=True),
                                       "2026-12-23", False, True, False, None, question)
        return reply, chat.call_args_list

    def test_repeat_is_asked_again(self):
        reply, calls = self.ask("napisz dłuższą wiadomość", "hej! już tu jestem, co tam nowego?", "no to lecimy")
        self.assertEqual(reply, "no to lecimy")
        first = calls[0].args[1]
        self.assertEqual([m["role"] for m in first[:3]], ["system", "user", "assistant"])

    def test_stubborn_repeat_is_never_sent(self):
        same = "hej! już tu jestem, co tam nowego?"
        reply, _ = self.ask("rozwiń proszę", same, same)
        self.assertNotIn("już tu jestem", reply)


class GroundingTests(unittest.TestCase):
    def test_wrong_hour_is_caught_and_right_one_passes(self):
        fact = local_persona.facts_for("o ktorej jest daily")
        self.assertEqual(router.ungrounded_numbers("daily o 13:00 na <#112>", fact), ["13"])
        self.assertEqual(router.ungrounded_numbers("daily o 12:34 na <#112>", fact), [])

    def test_seven_and_0700_are_the_same_hour(self):
        self.assertEqual(router.ungrounded_numbers("o 07:00", "codziennie o 7"), [])

    def test_reply_does_not_ping_the_asker_but_keeps_others(self):
        window = [{"author_id": 12, "display_name": "Kuba", "is_bot": False, "content": "hej"},
                  {"author_id": 13, "display_name": "Marta", "is_bot": False, "content": "Momentum?"}]
        prompt = build_summon_prompt(window, 2, direct_mention=True)
        self.assertEqual(router.drop_self_ping("hejka <@13>! pytaj <@12>", prompt),
                         "hejka! pytaj <@12>")

    def test_key_command_and_plain_fact(self):
        self.assertEqual(local_persona.key_command("jak dodac kilka zadan naraz"), "/todo dodaj")
        self.assertIn("/przypomnij", local_persona.plain_fact("przypomnij mi o wodzie"))

    def test_every_fact_names_only_known_commands(self):
        for _, fact in local_persona.FACTS:
            self.assertEqual(router.unknown_commands(fact), [])

if __name__ == "__main__":
    unittest.main()
