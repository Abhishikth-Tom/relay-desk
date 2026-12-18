"""Local speech recognition and synthesis without sending audio to a third party."""
from functools import lru_cache
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np

MAX_BYTES = 5 * 1024 * 1024
MAX_SECONDS = 26
_MODEL_LOCK = Lock()


@lru_cache(maxsize=1)
def whisper_model():
    from faster_whisper import WhisperModel

    return WhisperModel(os.getenv("RELAY_WHISPER_MODEL", "tiny.en"), device="cpu",
                        compute_type="int8", cpu_threads=2)


def transcribe(audio: bytes) -> str:
    # Decode to a bounded raw stream first. This limits decompression and processing work.
    pcm = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", "pipe:0",
         "-t", str(MAX_SECONDS), "-vn", "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1"],
        input=audio, capture_output=True, check=True, timeout=12,
    ).stdout
    if len(pcm) < 3200:
        return ""
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    with _MODEL_LOCK:
        segments, _ = whisper_model().transcribe(
            samples, language="en", beam_size=4, vad_filter=True, condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()


def synthesize(text: str) -> bytes:
    # Pass the response through a file so user content never becomes filter syntax.
    with TemporaryDirectory(prefix="relay-voice-") as folder:
        Path(folder, "answer.txt").write_text(text[:1600], encoding="utf-8")
        return subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
             "flite=textfile=answer.txt:voice=slt", "-f", "wav", "pipe:1"],
            cwd=folder, capture_output=True, check=True, timeout=10,
        ).stdout
