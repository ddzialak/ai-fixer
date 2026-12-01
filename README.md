# AI Fixer

A small GTK 4 popup for Linux (GNOME) that corrects, shortens or improves text with an LLM,
translates between English and Polish, reads text aloud and lets you dictate or type by voice.

## Features

- **Fix text** – correct / shorten / improve with OpenAI, Anthropic or a local model via [Ollama](https://ollama.com),
  with a word-level diff of the changes.
- **Offline translation** EN ↔ PL using OPUS-MT models (CTranslate2), no network needed.
- **Text-to-speech** with natural offline voices ([Piper](https://github.com/rhasspy/piper)).
- **Dictation** – local speech-to-text with Whisper (faster-whisper), on the GPU when available.
- **Voice typing** – press a global shortcut, speak, press it again and the text is pasted
  into the focused window.

## Requirements

Linux with GTK 4, Python 3 (PyGObject), PipeWire and [uv](https://docs.astral.sh/uv/).
Voice typing additionally needs Wayland tools (`wl-clipboard`, `ydotool`).

## Installation

```bash
./install-dependencies.sh            # system packages + all optional features and models
./install-dependencies.sh --system-only
./install-dependencies.sh offline tts   # pick features: offline, dictation, tts, voice-type
```

Each feature can also be set up separately: `setup-offline.sh`, `setup-dictation.sh`,
`setup-tts.sh`, `setup-voice-type.sh`.

## Usage

```bash
./ai_fixer.py                    # main window
./ai_fixer.py --translate-only   # quick translation window
./ai_fixer.py --dictate pl       # dictate (pl / en)
./voice_type.py pl               # voice typing: start / stop and paste
```

Register GNOME keyboard shortcuts:

```bash
./install-shortcut.sh                    # main window, <Ctrl><Alt>a
./install-shortcut.sh --translate-only   # <Ctrl><Alt>s
./install-shortcut.sh --dictate pl       # <Ctrl><Alt>p
./install-shortcut.sh --type pl          # <Ctrl><Alt>v
```

## Configuration

API keys and settings are entered in the app and stored in `~/.config/ai-fixer/config.json`.
Keys can also come from the `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` environment variables.
Downloaded models and voices live in `~/.local/share/ai-fixer/`.

## License

[MIT](LICENSE)
