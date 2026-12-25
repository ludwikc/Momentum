import tempfile
import unittest
from datetime import date, datetime

import transcripts
from transcripts import _datetime_of, find_orphans, render_document


class DatetimeOfTest(unittest.TestCase):
    def test_frontmatter_format(self):
        self.assertEqual(_datetime_of("2026-08-04 12:34"), datetime(2026, 8, 4, 12, 34))

    def test_filename_stem_format(self):
        self.assertEqual(_datetime_of("2026-08-04_12-34"), datetime(2026, 8, 4, 12, 34))

    def test_date_only_falls_back_to_midnight(self):
        self.assertEqual(_datetime_of("2026-08-04"), datetime(2026, 8, 4))

    def test_garbage_returns_none(self):
        self.assertIsNone(_datetime_of("nie-data"))
        self.assertIsNone(_datetime_of(""))


class ListTranscriptsOrderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = transcripts.TRANSCRIPTS_DIR
        transcripts.TRANSCRIPTS_DIR = self._tmp.name

    def tearDown(self):
        transcripts.TRANSCRIPTS_DIR = self._orig
        self._tmp.cleanup()

    def test_same_day_meetings_sort_newest_first(self):
        transcripts.save_transcript(
            "**A:** rano", started=datetime(2026, 8, 4, 6, 31),
            channel_name="warsztaty", rec_id="aaaaaa",
        )
        transcripts.save_transcript(
            "**B:** poludnie", started=datetime(2026, 8, 4, 12, 34),
            channel_name="daily", rec_id="bbbbbb",
        )
        items = transcripts.list_transcripts(today=date(2026, 8, 4))
        self.assertEqual(
            [i["id"] for i in items],
            ["2026-08-04_12-34_daily_bbbbbb", "2026-08-04_06-31_warsztaty_aaaaaa"],
        )


class RenderDocumentTest(unittest.TestCase):
    def test_empty_text_returns_empty_string(self):
        self.assertEqual(
            render_document("", started=datetime(2026, 8, 4, 12, 34),
                             channel_name="daily", rec_id="bbbbbb"),
            "",
        )
        self.assertEqual(
            render_document("   ", started=datetime(2026, 8, 4, 12, 34),
                             channel_name="daily", rec_id="bbbbbb"),
            "",
        )

    def test_frontmatter_fields(self):
        doc = render_document(
            "**Jakub:** cześć\n\n**Ada:** hej",
            started=datetime(2026, 8, 4, 12, 34),
            channel_name="ogólny", rec_id="bbbbbb",
        )
        self.assertTrue(doc.startswith("---\n"))
        self.assertIn("data: 2026-08-04 12:34\n", doc)
        self.assertIn("kanal: ogólny\n", doc)
        self.assertIn("uczestnicy: Jakub, Ada\n", doc)
        self.assertIn("id: 2026-08-04_12-34_og-lny_bbbbbb\n", doc)

    def test_body_contains_speaker_markers(self):
        doc = render_document(
            "**Jakub:** cześć wszystkim",
            started=datetime(2026, 8, 4, 12, 34),
            channel_name="daily", rec_id="bbbbbb",
        )
        self.assertIn("**Jakub:** cześć wszystkim", doc)


class SaveTranscriptWritesRenderDocumentTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = transcripts.TRANSCRIPTS_DIR
        transcripts.TRANSCRIPTS_DIR = self._tmp.name

    def tearDown(self):
        transcripts.TRANSCRIPTS_DIR = self._orig
        self._tmp.cleanup()

    def test_saved_file_matches_render_document_output(self):
        kwargs = dict(started=datetime(2026, 8, 4, 12, 34),
                      channel_name="daily", rec_id="bbbbbb")
        text = "**Jakub:** cześć\n\n**Ada:** hej"
        path = transcripts.save_transcript(text, **kwargs)
        self.assertIsNotNone(path)
        with open(path, "r", encoding="utf-8") as f:
            on_disk = f.read()
        self.assertEqual(on_disk, render_document(text, **kwargs))


class FindOrphansTest(unittest.TestCase):
    RECORDINGS = [
        "Lifehackerzy_2026-07-28-06-30-40_warsztaty-lifehackerow_961c1e.wav",
        "Lifehackerzy_2026-07-28-06-30-40_warsztaty-lifehackerow_961c1e.wav.diarization.json",
        "Lifehackerzy_2026-08-06-12-34-01_1234-daily-coaching_c26abe.wav",
        "recording_2026-06-22_21-50-06.wav",  # legacy junk — never an orphan
        "Lifehackerzy_2026-07-23-12-34-46_1234-daily-coaching_497188.mp3",  # mp3 ≠ orphan
    ]
    TRANSCRIPTS = [
        "2026-08-06_12-34_1234-daily-coaching_c26abe.md",
        "2026-07-07_06-32_warsztaty-lifehacker-w_57010a.md",
    ]

    def test_wav_without_transcript_is_orphan(self):
        self.assertEqual(
            find_orphans(self.RECORDINGS, self.TRANSCRIPTS),
            ["Lifehackerzy_2026-07-28-06-30-40_warsztaty-lifehackerow_961c1e.wav"],
        )

    def test_empty_inputs(self):
        self.assertEqual(find_orphans([], []), [])
        self.assertEqual(find_orphans([], self.TRANSCRIPTS), [])


class IsEmptyRecordingTest(unittest.TestCase):
    """25.12.2026: a 12 s manual recording with nobody speaking became an empty
    MP3, Whisper failed on it and the mod channel got a transcription-failure
    alert for a meeting that never had a word in it."""

    def _wav(self, frames: int) -> str:
        import os
        import wave
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"\x00\x00\x00\x00" * frames)
        self.addCleanup(os.remove, path)
        return path

    def test_wav_with_no_frames_is_empty(self):
        self.assertTrue(transcripts.is_empty_recording(self._wav(0)))

    def test_wav_with_audio_is_not_empty(self):
        self.assertFalse(transcripts.is_empty_recording(self._wav(960)))

    def test_unreadable_file_is_not_treated_as_empty(self):
        fd, path = tempfile.mkstemp(suffix=".wav")
        import os
        os.write(fd, b"not a wav")
        os.close(fd)
        self.addCleanup(os.remove, path)
        self.assertFalse(transcripts.is_empty_recording(path))
