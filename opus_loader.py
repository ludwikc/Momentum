"""Load libopus where discord.py does not look for it.

discord.py asks ctypes for "opus"; a standalone Python on macOS does not search
Homebrew's folder, so voice and recording would fail only once a call starts.
"""
import logging

import discord

logger = logging.getLogger("momentum_bot.opus_loader")

HOMEBREW_PATHS = ("/opt/homebrew/lib/libopus.dylib", "/usr/local/lib/libopus.dylib")


def ensure_opus() -> bool:
    """True when libopus is loaded. Never raises."""
    if discord.opus.is_loaded() or discord.opus._load_default():
        return True
    for path in HOMEBREW_PATHS:
        try:
            discord.opus.load_opus(path)
            return True
        except OSError:
            continue
    logger.error("Brak biblioteki opus: kanały głosowe i nagrywanie nie zadziałają")
    return False
