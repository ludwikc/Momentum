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
