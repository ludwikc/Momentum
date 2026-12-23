"""Local Whisper transcription on Apple Silicon (mlx-whisper), no API involved.

Enable with MOMENTUM_STT_PROVIDER=mlx. Each recording is transcribed in a short
child process, so the ~2 GB model leaves memory afterwards and does not compete
with the chat model between meetings. Returns the same (text, words) shape as
the OpenAI path, so diarization works unchanged.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

MODEL = "mlx-community/whisper-large-v3-turbo"
SAMPLE_RATE = 16000
TIMEOUT_S = 3600


def enabled() -> bool:
    provider = os.getenv("MOMENTUM_STT_PROVIDER", "openai").strip().lower()
    if provider not in {"openai", "mlx"}:
        raise ValueError("MOMENTUM_STT_PROVIDER must be openai or mlx")
    return provider == "mlx"


def _decode(audio_path: str, wav_path: str) -> None:
    """Any audio file -> 16 kHz mono 16-bit WAV, with ffmpeg or macOS afconvert."""
    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", audio_path,
               "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", wav_path]
    else:
        cmd = ["/usr/bin/afconvert", "-f", "WAVE", "-d", f"LEI16@{SAMPLE_RATE}", "-c", "1",
               audio_path, wav_path]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(f"audio decode failed: {proc.stderr.decode('utf-8', 'replace')[-300:]}")


def collect_words(result: dict) -> list[dict]:
    """Flatten Whisper segments into [{"word", "start", "end"}]."""
    return [
        {"word": w["word"], "start": float(w["start"]), "end": float(w["end"])}
        for seg in result.get("segments") or []
        for w in seg.get("words") or []
        if (w.get("word") or "").strip()
    ]


def transcribe_words(audio_path: str, language: str = "pl") -> tuple[str, list[dict]]:
    """Blocking. Raises RuntimeError when decoding or the model fails."""
    with tempfile.TemporaryDirectory(prefix="momentum-stt-") as tmp:
        wav_path, out_path = os.path.join(tmp, "audio.wav"), os.path.join(tmp, "out.json")
        _decode(audio_path, wav_path)
        proc = subprocess.run(
            [sys.executable, os.path.abspath(__file__), wav_path, out_path, language],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=TIMEOUT_S,
            env={**os.environ, "HF_HUB_OFFLINE": "1"},
        )
        if proc.returncode != 0:
            raise RuntimeError(f"local whisper failed: {proc.stderr.decode('utf-8', 'replace')[-300:]}")
        with open(out_path, encoding="utf-8") as f:
            out = json.load(f)
    return out["text"], out["words"]


def _child(wav_path: str, out_path: str, language: str) -> None:
    import mlx_whisper
    import numpy as np

    with wave.open(wav_path, "rb") as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    result = mlx_whisper.transcribe(
        pcm.astype(np.float32) / 32768.0,
        path_or_hf_repo=MODEL,
        language=language,
        word_timestamps=True,
        # Off: one misheard loop would otherwise repeat through the whole meeting.
        condition_on_previous_text=False,
        hallucination_silence_threshold=2.0,
    )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"text": (result.get("text") or "").strip(), "words": collect_words(result)},
                  f, ensure_ascii=False)


if __name__ == "__main__":
    _child(*sys.argv[1:4])
