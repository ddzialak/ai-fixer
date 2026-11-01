#!/usr/bin/env python3
"""Text-to-speech: natural sounding offline neural voices (Piper), played through PipeWire (pw-play).

Dependencies live in the project's .venv (see setup-tts.sh); voices in ~/.local/share/ai-fixer/voices.
Run this file directly to download the voices.
"""

import os
import shutil
import subprocess
import sys
import threading
import urllib.request

from offline_translate import DATA_HOME, _use_project_venv

VOICES_DIR = os.path.join(DATA_HOME, "ai-fixer", "voices")
# https://huggingface.co/rhasspy/piper-voices - listen to samples at https://rhasspy.github.io/piper-samples/
DEFAULT_VOICES = {"pl": "pl_PL-gosia-medium", "en": "en_US-lessac-medium"}
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


def voice_path(name):
    return os.path.join(VOICES_DIR, f"{name}.onnx")


def missing_requirements(voice):
    """Return a human readable reason why speaking with the voice can't work, or None if it can."""
    if not shutil.which("pw-play"):
        return "pw-play not found (install pipewire-bin)"
    _use_project_venv()
    try:
        import piper  # noqa: F401
    except ImportError as e:
        return f"Text-to-speech libraries missing ({e.name}). Run ./setup-tts.sh"
    if not os.path.isfile(voice_path(voice)):
        return f"Voice {voice} not downloaded. Run ./setup-tts.sh"
    return None


def download_voice(name):
    """Download a Piper voice, e.g. "pl_PL-gosia-medium" (model + its JSON config)."""
    region, speaker, quality = name.split("-")
    url = f"{VOICES_URL}/{region.split('_')[0]}/{region}/{speaker}/{quality}/{name}.onnx"
    os.makedirs(VOICES_DIR, exist_ok=True)
    for suffix in (".json", ""):  # model last: its presence marks the voice as installed
        dest = voice_path(name) + suffix
        if os.path.isfile(dest):
            continue
        print(f"Downloading {name}.onnx{suffix}…", file=sys.stderr)
        with urllib.request.urlopen(url + suffix, timeout=60) as resp, open(dest + ".part", "wb") as f:
            shutil.copyfileobj(resp, f)
        os.replace(dest + ".part", dest)


_voices = {}
_lock = threading.Lock()


def _load(name):
    with _lock:
        if name not in _voices:
            _use_project_venv()
            from piper import PiperVoice

            _voices[name] = PiperVoice.load(voice_path(name))
        return _voices[name]


class Speaker:
    """Reads text aloud in the background; a new speak() or stop() interrupts the previous one."""

    def __init__(self):
        self.generation = 0
        self.proc = None

    def speak(self, text, voice):
        self.stop()
        generation = self.generation
        threading.Thread(target=self._run, args=(text, voice, generation), daemon=True).start()

    def stop(self):
        self.generation += 1
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.proc = None

    def _run(self, text, voice, generation):
        try:
            model = _load(voice)
            proc = None
            for chunk in model.synthesize(text):  # one chunk per sentence, so playback starts early
                if generation != self.generation:
                    break
                if proc is None:
                    proc = self.proc = subprocess.Popen(
                        ["pw-play", "--raw", "--rate", str(chunk.sample_rate), "--channels", "1",
                         "--format", "s16", "-"],
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                proc.stdin.write(chunk.audio_int16_bytes)
                proc.stdin.flush()
            if proc:
                proc.stdin.close()
        except (OSError, ValueError):  # BrokenPipe / closed pipe after stop() killed the player
            pass
        except Exception as e:  # noqa: BLE001
            print(f"Text-to-speech failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    for v in sys.argv[1:] or DEFAULT_VOICES.values():
        download_voice(v)
