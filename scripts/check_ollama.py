"""Run a synthetic DM through Momentum and local Ollama. No Discord login."""
import asyncio
import os
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def check():
    load_dotenv(ROOT / ".env")
    os.environ.pop("OPENAI_API_KEY", None)
    import llm
    if not llm.local():
        raise SystemExit("Set MOMENTUM_LLM_PROVIDER=ollama before this test.")
    from cogs import przywolanie as summon

    async def history(**kwargs):
        yield message

    channel = SimpleNamespace(id=1, history=history, send=AsyncMock(), typing=nullcontext)
    user = SimpleNamespace(id=summon.MOMENTUM_OWNER_ID, display_name="Test", bot=False)
    text = "Momentum, właśnie skończyłem pierwszą sesję pracy w skupieniu. Przybijesz piątkę?"
    message = SimpleNamespace(author=user, guild=None, mentions=[], channel=channel,
                              content=text, clean_content=text, attachments=[])
    cog = summon.Przywolanie(SimpleNamespace(user=SimpleNamespace(id=2)))
    start = time.monotonic()
    with patch.object(summon, "_run_tool", return_value="Brak danych testowych."):
        await cog.on_message(message)
    channel.send.assert_awaited()
    reply = channel.send.await_args.args[0]
    if not reply.strip() or "Doprecyzuj jednym zdaniem" in reply or "<think>" in reply:
        raise RuntimeError(f"Unexpected reply: {reply!r}")
    print(f"Ollama OK ({time.monotonic() - start:.1f} s) — {reply}")


if __name__ == "__main__":
    asyncio.run(check())
