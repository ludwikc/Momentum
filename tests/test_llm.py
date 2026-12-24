"""Offline regression checks for local chat and independent OpenAI services."""
import os
import unittest
from unittest.mock import Mock, patch

import llm
import transcribe
import tts


@patch.dict(os.environ, {"MOMENTUM_LLM_PROVIDER": "ollama"}, clear=True)
class LocalChatTests(unittest.TestCase):
    def test_chat_without_cloud_key(self):
        self.assertTrue(llm.configured())
        self.assertFalse(transcribe.is_configured())
        self.assertFalse(tts.is_configured())

    def test_chat_does_not_inherit_openai_configuration(self):
        os.environ.update(OPENAI_API_KEY="test-key", OPENAI_BASE_URL="https://invalid.example/v1")
        with llm.client() as c:
            self.assertEqual(str(c.base_url).rstrip("/"), "http://127.0.0.1:11434/v1")
            self.assertNotEqual(c.api_key, os.environ["OPENAI_API_KEY"])
        with transcribe._client() as audio:
            self.assertEqual(str(audio.base_url).rstrip("/"), os.environ["OPENAI_BASE_URL"])
            self.assertEqual(audio.api_key, "test-key")

    def test_local_options_and_messages(self):
        fake = Mock()
        turns = [{"role": "system", "content": "A"}, {"role": "system", "content": "B"},
                 {"role": "user", "content": "C"}]
        llm.complete(fake, messages=turns, model="gpt-5.2", max_completion_tokens=300,
                     reasoning_effort="low")
        fake.chat.completions.create.assert_called_once_with(
            model="qwen3.5:4b", max_tokens=300, reasoning_effort="none",
            messages=[{"role": "system", "content": "A\n\nB"}, turns[-1]],
        )
        self.assertEqual(len(turns), 3)

    def test_model_override(self):
        os.environ["MOMENTUM_OLLAMA_MODEL"] = "local-test"
        fake = Mock()
        llm.complete(fake, messages=[], model="gpt-4o-mini", temperature=0.3)
        self.assertEqual(fake.chat.completions.create.call_args.kwargs["model"], "local-test")

    def test_chat_model_is_used_only_when_asked_for(self):
        self.assertEqual(llm.chat_model(), "")
        fake = Mock()
        llm.complete(fake, messages=[], model="gpt-5.2", local_model="bielik")
        self.assertEqual(fake.chat.completions.create.call_args.kwargs["model"], "bielik")
        self.assertNotIn("local_model", fake.chat.completions.create.call_args.kwargs)

    def test_invalid_provider_cannot_silently_send_to_openai(self):
        os.environ["MOMENTUM_LLM_PROVIDER"] = "ollma"
        with self.assertRaises(ValueError):
            llm.client()

    def test_default_preserves_openai_behavior(self):
        del os.environ["MOMENTUM_LLM_PROVIDER"]
        self.assertFalse(llm.configured())
        os.environ["OPENAI_API_KEY"] = "test-key"
        self.assertTrue(llm.configured())
        fake = Mock()
        kwargs = dict(model="gpt-5.2", messages=[], max_completion_tokens=500)
        llm.complete(fake, **kwargs)
        fake.chat.completions.create.assert_called_once_with(**kwargs)


class LocalWorkflowTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict(os.environ, {"MOMENTUM_LLM_PROVIDER": "ollama"}, clear=True)
    async def test_greeting_timeout_uses_static_message(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from cogs import queue_cog as q

        channel = SimpleNamespace(send=AsyncMock())
        member = SimpleNamespace(id=1, display_name="Ola", mention="<@1>")
        cog = q.QueueCog(None)
        with (patch.object(q.db, "greeting_pref_get", return_value=("full", 0)),
              patch.object(q.db, "greeting_streak_set"),
              patch.object(q, "_call_greeting_llm", side_effect=TimeoutError) as generate):
            await cog._greet_deepwork(member, channel, "2026-12-23")
        generate.assert_called_once()
        channel.send.assert_awaited_once()
        self.assertIn(channel.send.await_args.args[0], [
            f"Cześć <@1>! {text}" for text in q.DEEPWORK_HELLOS_FALLBACK
        ])

    @patch.dict(os.environ, {"MOMENTUM_LLM_PROVIDER": "ollama"}, clear=True)
    async def test_no_ungrounded_coaching(self):
        from cogs import przywolanie as p
        with (patch.object(p, "_KB_AVAILABLE", True),
              patch.object(p, "MOMENTUM_KB_ENABLED", True),
              patch.object(p, "_lesson_keywords", return_value="nawyk"),
              patch.object(p.kb_local, "search", return_value=[]),
              patch.object(p, "_chat") as chat):
            result = p._generate_reply("Coaching", "2026-12-23", coaching=True)
            self.assertIn("bazy lekcji", result)
            chat.assert_not_called()

    @patch.dict(os.environ, {"MOMENTUM_LLM_PROVIDER": "ollama"}, clear=True)
    async def test_crisis_never_reaches_the_model(self):
        from cogs import przywolanie as p
        with patch.object(p.llm, "client") as client:
            result = p._generate_reply("okno", "2026-12-23", question="Momentum, nie mam już siły żyć")
        self.assertEqual(result, p.local_router.CRISIS_REPLY)
        client.assert_not_called()

    @patch.dict(os.environ, {"MOMENTUM_LLM_PROVIDER": "ollama"}, clear=True)
    async def test_invented_command_is_never_sent(self):
        from cogs import przywolanie as p
        reply = Mock(choices=[Mock(message=Mock(tool_calls=None, content="wpisz /pogoda"))])
        with patch.object(p, "_chat", return_value=reply) as chat:
            result = p._generate_reply("okno", "2026-12-23", question="jaka pogoda?")
        self.assertNotIn("/pogoda", result)
        self.assertEqual(chat.call_count, 2)
