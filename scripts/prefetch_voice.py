"""Fetch the pinned small English voice model while the container builds."""
from hashlib import file_digest
from pathlib import Path
import shutil
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

REVISION = "0d3d19a32d3338f10357c0889762bd8d64bbdeba"
BASE = f"https://huggingface.co/Systran/faster-whisper-tiny.en/resolve/{REVISION}"
FILES = {
    "config.json": "14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5",
    "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
    "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
    "model.bin": "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a",
}


def fetch(destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        target = destination / name
        partial = target.with_suffix(".partial")
        try:
            for attempt in range(3):
                try:
                    with urlopen(f"{BASE}/{name}", timeout=45) as response, partial.open("wb") as output:
                        shutil.copyfileobj(response, output)
                    break
                except (OSError, URLError):
                    if attempt == 2:
                        raise
                    time.sleep(attempt + 1)
            with partial.open("rb") as download:
                if file_digest(download, "sha256").hexdigest() != expected:
                    raise ValueError(f"Unexpected voice model checksum for {name}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
