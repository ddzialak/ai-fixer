#!/usr/bin/env python3
"""Voice typing: press a global shortcut, speak, press it again - the text is pasted into the focused window.

The first run starts a small background server (no window, so the focus stays where you type) that records
with pw-record and transcribes locally with Whisper (dictation.py). Later runs only send it a command over
a Unix socket. The text is put into the clipboard and the PRIMARY selection (wl-copy) and pasted with a
simulated Shift+Insert (ydotool), which works in GTK/Qt/browser/Electron apps and in terminals alike.
The previous clipboard content is not restored. The server keeps the model loaded for a while and then exits.

Usage: voice_type.py [pl|en|auto] [--fix]   start recording / stop and paste (default language: pl)
       voice_type.py --cancel               discard the running recording
Setup: ./setup-dictation.sh, ./setup-voice-type.sh, ./install-shortcut.sh --type pl
"""

import fcntl
import glob
import os
import socket
import subprocess
import sys
import threading
import time

SOCKET_NAME = f"\0ai-fixer-voice-type-{os.getuid()}"  # abstract socket: no stale file after a crash
LANGS = ("pl", "en", "auto")

# Linux key codes (input-event-codes.h)
KEY_LEFTSHIFT, KEY_INSERT = 42, 110
MODIFIER_KEYS = (29, 97, 42, 54, 56, 100, 125, 126)  # Ctrl, Shift, Alt, Super (left + right)
EVIOCGKEY = (2 << 30) | (96 << 16) | (ord("E") << 8) | 0x18  # read the key state bitmap (KEY_MAX / 8 bytes)


def send_command(command):
    """Send a command to a running server; False if none is running."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        try:
            s.connect(SOCKET_NAME)
        except (ConnectionRefusedError, FileNotFoundError):
            return False
        s.sendall(command.encode())
    return True


def notify(summary, body="", replace_id=None, critical=False):
    """Show a desktop notification; returns its id so the next one can replace it."""
    cmd = ["notify-send", "-p", "-a", "AI Fixer", "-i", "audio-input-microphone", "-h", "boolean:transient:true",
           "-u", "critical" if critical else "normal"]
    if replace_id:
        cmd += ["-r", str(replace_id)]
    try:
        out = subprocess.run([*cmd, summary, body], capture_output=True, text=True, timeout=5).stdout.strip()
        return int(out) if out.isdigit() else None
    except (OSError, subprocess.SubprocessError):
        print(f"{summary} {body}", file=sys.stderr)
        return None


def modifiers_down():
    """True if Ctrl/Shift/Alt/Super is held on any physical keyboard (needs read access to /dev/input)."""
    devices = {os.path.realpath(p) for p in glob.glob("/dev/input/by-id/*-event-kbd")
               + glob.glob("/dev/input/by-path/*-event-kbd")}
    for dev in devices:
        try:
            fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            state = bytearray(96)
            fcntl.ioctl(fd, EVIOCGKEY, state)
        except OSError:
            continue
        finally:
            os.close(fd)
        if any(state[k // 8] >> (k % 8) & 1 for k in MODIFIER_KEYS):
            return True
    return False


def wait_for_modifiers_release(timeout=5.0):
    """Wait until the shortcut keys are released - otherwise Shift+Insert would arrive as e.g. Ctrl+Alt+Shift+Insert."""
    deadline = time.monotonic() + timeout
    while modifiers_down() and time.monotonic() < deadline:
        time.sleep(0.05)


def paste(text):
    """Put text into the clipboard + PRIMARY selection and paste it into the focused window with Shift+Insert."""
    for extra in ([], ["--primary"]):
        # wl-copy forks a process serving the selection; it must not inherit our pipes, or run() would wait for it
        subprocess.run(["wl-copy", *extra], input=text.encode(), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=5)
    wait_for_modifiers_release()
    time.sleep(0.15)  # let the focus settle back after wl-copy's helper surface
    keys = [f"{KEY_LEFTSHIFT}:1", f"{KEY_INSERT}:1", f"{KEY_INSERT}:0", f"{KEY_LEFTSHIFT}:0"]
    res = subprocess.run(["ydotool", "key", *keys], capture_output=True, text=True, timeout=5)
    if res.returncode or "failed" in (res.stdout + res.stderr).lower():
        raise RuntimeError(f"ydotool failed: {(res.stderr or res.stdout).strip()} - is ydotoold running? "
                           "(./setup-voice-type.sh)")


def missing_tools():
    for tool, package in (("wl-copy", "wl-clipboard"), ("ydotool", "ydotool"), ("notify-send", "libnotify-bin")):
        if not subprocess.run(["which", tool], capture_output=True).returncode == 0:
            return f"{tool} not found (sudo apt install {package})"
    return None


class Server:
    def __init__(self, sock):
        import ai_fixer  # heavy (GTK, LLM clients) - only in the server process
        import dictation

        self.ai_fixer, self.dictation = ai_fixer, dictation
        self.sock = sock
        self.lock = threading.Lock()  # guards the recording state
        self.paste_lock = threading.Lock()  # transcriptions are pasted one at a time, in order
        self.recorder = None
        self.lang, self.fix = "pl", False
        self.timer = None
        self.busy = 0
        self.last_used = time.monotonic()
        self.notification = None
        self.cfg = ai_fixer.load_config()

    def run(self, first_command):
        self.handle(first_command)
        self.sock.settimeout(10)
        while True:
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                idle = self.cfg.get("voice_type_idle_minutes", 15) * 60
                with self.lock:
                    if not self.recorder and not self.busy and time.monotonic() - self.last_used > idle:
                        return
                continue
            with conn:
                conn.settimeout(2)
                try:
                    command = conn.recv(256).decode()
                except (OSError, UnicodeDecodeError):
                    continue
            self.handle(command)

    def handle(self, command):
        parts = command.split()
        with self.lock:
            self.last_used = time.monotonic()
            if parts[:1] == ["cancel"]:
                if self.recorder:
                    self._cancel()
            elif parts[:1] == ["toggle"]:
                if self.recorder:
                    self._stop()
                else:
                    self._start(parts[1] if len(parts) > 1 else "pl", "fix" in parts[2:])

    def _start(self, lang, fix):
        self.cfg = self.ai_fixer.load_config()  # pick up config changes
        if problem := missing_tools() or self.dictation.missing_requirements():
            self.notification = notify("Voice typing unavailable", problem, self.notification)
            return
        try:
            self.recorder = self.dictation.Recorder()
        except OSError as e:
            self.notification = notify("Cannot record", str(e), self.notification)
            return
        self.lang, self.fix = lang, fix or self.cfg.get("voice_type_fix", False)
        max_seconds = self.cfg.get("voice_type_max_seconds", 300)
        self.timer = threading.Timer(max_seconds, self.handle, args=("toggle",))
        self.timer.daemon = True
        self.timer.start()
        label = "auto" if lang == "auto" else self.ai_fixer.LANGS[lang]
        self.notification = notify(f"🎙 Recording ({label})…", "Press the shortcut again to paste the text.",
                                   self.notification, critical=True)
        model = self.cfg.get("dictation_model") or self.dictation.DEFAULT_MODEL
        threading.Thread(target=self._preload, args=(model,), daemon=True).start()

    def _preload(self, model):
        try:  # load while the user speaks; errors are reported on transcription
            self.dictation.load_model(model)
        except Exception:  # noqa: BLE001
            pass

    def _cancel(self):
        self.timer.cancel()
        self.recorder.cancel()
        self.recorder = None
        self.notification = notify("Recording discarded", "", self.notification)

    def _stop(self):
        self.timer.cancel()
        recorder, self.recorder = self.recorder, None
        self.busy += 1
        self.notification = notify("Transcribing…", "", self.notification)
        threading.Thread(target=self._transcribe_and_paste, args=(recorder, self.lang, self.fix), daemon=True).start()

    def _transcribe_and_paste(self, recorder, lang, fix):
        try:
            model = self.cfg.get("dictation_model") or self.dictation.DEFAULT_MODEL
            text = self.dictation.transcribe(recorder.stop(), None if lang == "auto" else lang, model)
            if not text:
                self.notification = notify("Nothing recognized", "", self.notification)
                return
            warning = ""
            if fix:
                try:
                    text = self.ai_fixer.ask_ai(self.cfg, self.ai_fixer.PROMPTS["correct"], text)[0] or text
                except Exception as e:  # noqa: BLE001 - paste the raw transcription anyway
                    warning = f"AI correction failed ({e}), pasted as recognized."
            if self.cfg.get("voice_type_append_space", True):
                text += " "
            with self.paste_lock:
                paste(text)
            self.notification = notify("⚠ Pasted without correction" if warning else "✓ Pasted",
                                       warning or text.strip(), self.notification)
        except Exception as e:  # noqa: BLE001 - report any failure to the user
            self.notification = notify("⚠ Voice typing failed", str(e), self.notification)
        finally:
            with self.lock:
                self.busy -= 1
                self.last_used = time.monotonic()


def main(argv):
    args = argv[1:]
    if {"-h", "--help"} & set(args):
        print(__doc__.strip())
        return 0
    unknown = [a for a in args if a not in (*LANGS, "--fix", "--cancel")]
    if unknown:
        sys.exit(f"voice_type.py: unknown argument {unknown[0]!r}\n\n{__doc__.strip()}")
    if "--cancel" in args:
        send_command("cancel")
        return 0
    lang = next((a for a in args if a in LANGS), "pl")
    command = f"toggle {lang}" + (" fix" if "--fix" in args else "")
    if send_command(command):
        return 0
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(SOCKET_NAME)
    except OSError:  # another instance started at the same moment
        return 0 if send_command(command) else 1
    sock.listen(4)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    Server(sock).run(command)
    return 0


if __name__ == "__main__":
    status = main(sys.argv)
    # Skip interpreter teardown: finalizing the native libs (ctranslate2, CUDA) can segfault or delay the exit.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)
