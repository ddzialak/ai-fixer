#!/usr/bin/env python3
"""Offline translation EN <-> PL using OPUS-MT models (Argos Translate packages) run by CTranslate2.

Dependencies live in the project's .venv (see setup-offline.sh); models in ~/.local/share/ai-fixer/models.
Run this file directly to download the models.
"""

import glob
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_HOME = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
MODELS_DIR = os.path.join(DATA_HOME, "ai-fixer", "models")
INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
PAIRS = [("en", "pl"), ("pl", "en")]
LANG_NAMES = {"en": "English", "pl": "Polish"}

PL_CHARS = set("ąćęłńśźż")
PL_WORDS = {
    "się", "nie", "jest", "że", "jak", "czy", "ale", "tak", "dla", "już", "jestem", "są", "był", "była",
    "tylko", "oraz", "przez", "może", "tego", "jego", "bardzo", "też", "jeszcze", "gdzie", "kiedy",
    "który", "która", "które", "mnie", "mam", "jeśli", "żeby", "będzie", "proszę", "dzięki",
}
SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


def _use_project_venv():
    """Make packages installed in the project's .venv importable from the system Python (needed for GTK)."""
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for path in glob.glob(os.path.join(HERE, ".venv", "lib", ver, "site-packages")):
        if path not in sys.path:
            sys.path.append(path)


def looks_polish(text):
    words = re.findall(r"\w+", text.lower())
    if not words:
        return False
    hits = sum(1 for w in words if w in PL_WORDS or PL_CHARS & set(w))
    return hits / len(words) > 0.15


def model_dir(src, dst):
    return os.path.join(MODELS_DIR, f"{src}_{dst}")


def model_installed(src, dst):
    return os.path.isfile(os.path.join(model_dir(src, dst), "model", "model.bin"))


def missing_requirements():
    """Return a human readable reason why offline translation can't work, or None if it can."""
    _use_project_venv()
    try:
        import ctranslate2  # noqa: F401
        import sacremoses  # noqa: F401
        import sentencepiece  # noqa: F401
        import subword_nmt  # noqa: F401
    except ImportError as e:
        return f"Offline translation libraries missing ({e.name}). Run ./setup-offline.sh"
    if not model_installed("en", "pl"):
        return "Offline model not downloaded. Run ./setup-offline.sh"
    return None


def _open(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ai-fixer"}), timeout=timeout)


def download_models(pairs=PAIRS):
    with _open(INDEX_URL, 30) as resp:
        index = json.load(resp)
    for src, dst in pairs:
        if model_installed(src, dst):
            print(f"{src}->{dst}: already installed")
            continue
        pkg = next(p for p in index if p["from_code"] == src and p["to_code"] == dst)
        url = pkg["links"][0]
        print(f"{src}->{dst}: downloading {url}")
        with _open(url, 300) as resp:
            data = resp.read()
        os.makedirs(MODELS_DIR, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=MODELS_DIR) as tmp:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                zf.extractall(tmp)
            (inner,) = [d for d in glob.glob(os.path.join(tmp, "*")) if os.path.isdir(d)]
            shutil.move(inner, model_dir(src, dst))
        print(f"{src}->{dst}: installed in {model_dir(src, dst)}")


class _Model:
    def __init__(self, src, dst):
        _use_project_venv()
        import ctranslate2

        path = model_dir(src, dst)
        spm_path = os.path.join(path, "sentencepiece.model")
        if os.path.isfile(spm_path):  # packages use either SentencePiece or Moses + BPE tokenization
            import sentencepiece

            sp = sentencepiece.SentencePieceProcessor(model_file=spm_path)
            self.encode = lambda s: sp.encode(s, out_type=str)
            self.decode = lambda tokens: sp.decode_pieces(tokens).replace("▁", " ")
        else:
            from sacremoses import MosesDetokenizer, MosesPunctNormalizer, MosesTokenizer
            from subword_nmt.apply_bpe import BPE

            normalizer, tokenizer, detokenizer = MosesPunctNormalizer(src), MosesTokenizer(src), MosesDetokenizer(dst)
            with open(os.path.join(path, "bpe.model"), encoding="utf-8") as f:
                bpe = BPE(f)
            self.encode = lambda s: bpe.segment_tokens(tokenizer.tokenize(normalizer.normalize(s), escape=False))
            self.decode = lambda tokens: detokenizer.detokenize(" ".join(tokens).replace("@@ ", "").split(" "))
        self.translator = ctranslate2.Translator(os.path.join(path, "model"), device="cpu",
                                                 intra_threads=min(8, os.cpu_count() or 1))

    def translate_line(self, line):
        sentences = [s for s in SENTENCE_RE.split(line.strip()) if s]
        if not sentences:
            return ""
        results = self.translator.translate_batch([self.encode(s) for s in sentences], beam_size=4)
        return " ".join(self.decode(r.hypotheses[0]).strip() for r in results)


_models = {}
_lock = threading.Lock()


def translate(text, src, dst):
    """Translate text line by line (keeps line breaks). Thread-safe; models are loaded lazily."""
    with _lock:
        if (src, dst) not in _models:
            if not model_installed(src, dst):
                raise RuntimeError(f"Offline model {src}->{dst} not installed. Run ./setup-offline.sh")
            _models[(src, dst)] = _Model(src, dst)
        model = _models[(src, dst)]
        return "\n".join(model.translate_line(line) if line.strip() else "" for line in text.splitlines())


def translate_auto(text):
    """Polish text -> English, anything else -> Polish. Returns (translation, src, dst)."""
    src, dst = ("pl", "en") if looks_polish(text) and model_installed("pl", "en") else ("en", "pl")
    return translate(text, src, dst), src, dst


if __name__ == "__main__":
    download_models()
