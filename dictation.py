#!/usr/bin/env python3
"""Dictation: records the microphone with pw-record and transcribes it locally with Whisper (faster-whisper).

Dependencies live in the project's .venv (see setup-dictation.sh); the model is cached by Hugging Face Hub
(~/.cache/huggingface). Runs on the NVIDIA GPU when available (CUDA libs from pip), otherwise on the CPU.
Run this file directly to download the model.
"""

import ctypes
import glob
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import wave

from offline_translate import HERE, _use_project_venv

DEFAULT_MODEL = "large-v3-turbo"
SAMPLE_RATE = 16000


def missing_requirements():
    """Return a human readable reason why dictation can't work, or None if it can."""
    if not shutil.which("pw-record"):
        return "pw-record not found (install pipewire-bin)"
    _use_project_venv()
    try:
        import faster_whisper  # noqa: F401
    except ImportError as e:
        return f"Dictation libraries missing ({e.name}). Run ./setup-dictation.sh"
    return None


class Recorder:
    """Records mono 16 kHz audio from the default PipeWire source into a temporary WAV file."""

    def __init__(self):
        fd, self.path = tempfile.mkstemp(prefix="ai-fixer-", suffix=".wav", dir=os.environ.get("XDG_RUNTIME_DIR"))
        os.close(fd)
        self.proc = subprocess.Popen(
            ["pw-record", "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16", self.path],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )

    def _finish(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)  # lets pw-record finalize the WAV header
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def stop(self):
        """Stop recording and return the audio as a float32 numpy array."""
        self._finish()
        try:
            with wave.open(self.path) as w:
                pcm = w.readframes(w.getnframes())
        except (OSError, EOFError, wave.Error) as e:
            err = self.proc.stderr.read().decode(errors="replace").strip()
            raise RuntimeError(f"Recording failed: {err or e}") from None
        finally:
            self.cancel()
        import numpy as np

        return np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0

    def cancel(self):
        self._finish()
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass


def _preload_cuda_libs():
    """CTranslate2 needs cuBLAS / cuDNN; load them from the pip packages in .venv (no system CUDA needed)."""
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    nvidia = os.path.join(HERE, ".venv", "lib", ver, "site-packages", "nvidia")
    for pattern in ("cublas/lib/libcublasLt.so.*", "cublas/lib/libcublas.so.*", "cudnn/lib/libcudnn*.so.*"):
        for path in sorted(glob.glob(os.path.join(nvidia, pattern))):
            try:
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


_model = None
_model_name = None
_lock = threading.Lock()


def load_model(name=DEFAULT_MODEL):
    """Load (once) and return the Whisper model; GPU (float16) if possible, else CPU (int8). Thread-safe."""
    global _model, _model_name
    with _lock:
        if _model is None or _model_name != name:
            _use_project_venv()
            from faster_whisper import WhisperModel

            try:
                import ctranslate2

                if not ctranslate2.get_cuda_device_count():
                    raise RuntimeError("no CUDA device")
                _preload_cuda_libs()
                _model = WhisperModel(name, device="cuda", compute_type="float16")
            except Exception as e:  # noqa: BLE001 - any CUDA problem: fall back to the CPU
                print(f"Whisper on GPU unavailable ({e}), using CPU", file=sys.stderr)
                _model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=min(8, os.cpu_count() or 1))
            _model_name = name
        return _model


def transcribe(audio, language, model=DEFAULT_MODEL):
    """Transcribe float32 16 kHz audio; language is an ISO code ("pl", "en")."""
    if len(audio) < SAMPLE_RATE // 4:
        return ""
    segments, _info = load_model(model).transcribe(audio, language=language, vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


if __name__ == "__main__":
    load_model(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL)
    print("Whisper model ready")
