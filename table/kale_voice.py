#!/usr/bin/env python3
"""Kale TTS voices for the AI seats: local, offline, opt-in. (kale-tts-1-nano, Apache-2.0, 10 synthetic voices.)

    TABLE_VOICE_ENGINE=kale|say|off     default `say`: nothing changes until a host opts in.
    KALE_TTS_DIR=<folder>               default ~/.divinci/star-trek-mtg/kale-tts (the model, voices.json, python/, frontend/)
    TABLE_KALE_VOICES="Claude=jack,Fusion=magnus"    seat -> Kale voice (these are the defaults); only seats listed here are ever voiced

    python3 table/kale_voice.py --list                       the 10 voices (id, name, accent, description)
    python3 table/kale_voice.py --voice jack "Hello there"   speak one line here (afplay)
    python3 table/kale_voice.py --voice jack --wav out.wav "Hello there"   write it instead of playing

What this module is, and is not:
  - It speaks text it is GIVEN. It never writes, respells or adds any text: callers hand it exactly what the table already speaks, after
    every filter that path already applies (the draft's card-name guard in Banter.add, the table's public_text in emit()). A caller that
    wants a second look passes `guard=`: a line it flags is never synthesised.
  - A person never gets a synthetic voice: only seats named in the voice map are voiced, and the table hook (speak_event) also requires
    the seat to be an AI.
  - It never blocks the caller: speak() only queues (at most 3 waiting, the rest dropped, like the draft's host voice). The model loads,
    synthesises and plays on the worker thread, one line at a time, so lines never overlap.
  - Kale missing, a package missing, a bad file, a failed synthesis: that line falls back to macOS `say`, once-logged on stderr.
  - Nothing here touches the network. The model folder is read from disk; audio is a temp WAV in a private (0700) folder, deleted after.
"""
from __future__ import annotations

import atexit
import importlib.util
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from pathlib import Path

SAMPLE_RATE = 24000
DEFAULT_DIR = Path.home() / ".divinci" / "star-trek-mtg" / "kale-tts"
DEFAULT_VOICES = {"Claude": "jack", "Fusion": "magnus"}        # seat -> Kale voice name (lowercase, as in voices.json)
DEFAULT_SAY_VOICES = {"Claude": "Samantha", "Fusion": "Daniel"}  # the macOS voices the draft host voice already uses
ENGINES = ("kale", "say", "off")
REQUIRED = ("kale-tts-1-nano.onnx", "voices.json", "tokenizer.json", "python/kale_tts.py", "python/kale_frontend.js",
            "frontend/words/lexicon.tsv", "frontend/words/g2p.bin")


class KaleUnavailable(RuntimeError):
    """The model cannot be used here (files, packages): callers fall back to `say`."""


def engine() -> str:
    """The configured engine; anything unrecognised is the default `say` (a typo must not silence or change the table)."""
    e = os.environ.get("TABLE_VOICE_ENGINE", "").strip().lower()
    return e if e in ENGINES else "say"


def kale_dir() -> Path:
    return Path(os.path.expanduser(os.environ.get("KALE_TTS_DIR") or str(DEFAULT_DIR)))


def seat_voices() -> dict:
    """seat -> Kale voice. The defaults, overlaid by TABLE_KALE_VOICES="Seat=voice,Seat2=voice2" (a bad pair is ignored)."""
    out = dict(DEFAULT_VOICES)
    for pair in (os.environ.get("TABLE_KALE_VOICES") or "").split(","):
        seat, sep, voice = pair.partition("=")
        if sep and seat.strip() and voice.strip():
            out[seat.strip()] = voice.strip().lower()
    return out


def voice_for(who: str) -> str | None:
    return seat_voices().get(who)


def list_voices(directory: Path | None = None) -> list[dict]:
    """The voices in voices.json (no model, no onnxruntime needed): [{id, name, accent, description}]."""
    import json
    d = Path(directory) if directory else kale_dir()
    try:
        vj = json.loads((d / "voices.json").read_text())
    except (OSError, ValueError) as e:
        raise KaleUnavailable(f"no voices.json in {d}: {e}") from e
    return [{"id": v["id"], "name": v.get("name", v["id"]), "accent": v.get("accent", "en-us"), "description": v.get("description", "")}
            for v in vj.get("voices", [])]


def _load_runtime(directory: Path):
    """The published runtime (python/kale_tts.py in the model folder) on the model folder. Raises KaleUnavailable with the reason."""
    d = Path(directory)
    missing = [r for r in REQUIRED if not (d / r).is_file()]
    if missing:
        raise KaleUnavailable(f"{d} is missing {', '.join(missing)}")
    try:
        import onnxruntime
        import quickjs                                      # noqa: F401 — the text front end (the runtime's other route, node, is not shipped)
        onnxruntime.set_default_logger_severity(3)          # (its graph-cleanup warnings are not for a table's stderr)
        spec = importlib.util.spec_from_file_location("kale_tts", d / "python" / "kale_tts.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.KaleTTS(str(d), threads=2)               # modest CPU: two threads
    except Exception as e:                                  # noqa: BLE001 — a missing package, a bad file: all the same to the caller
        raise KaleUnavailable(f"{type(e).__name__}: {e}") from e


class KaleModel:
    """The model, loaded once (on first use) from `directory`. `runtime` is a test seam: runtime(directory) -> an object with
    speak(text, voice=...) -> float32 audio at 24 kHz and resolve_voice(name)."""

    def __init__(self, directory: Path | None = None, runtime=None):
        self.dir = Path(directory) if directory else kale_dir()
        self._runtime_fn, self._tts, self._lock = runtime or _load_runtime, None, threading.Lock()

    def load(self):
        with self._lock:
            if self._tts is None:
                self._tts = self._runtime_fn(self.dir)
            return self._tts

    def synth(self, voice: str, text: str):
        """text -> mono float32 audio at 24 kHz in the named voice."""
        import numpy as np
        tts = self.load()
        tts.resolve_voice(voice)                            # a wrong voice name raises here, before any work
        audio = np.asarray(tts.speak(text, voice=voice), dtype=np.float32).reshape(-1)
        if audio.size == 0:
            raise KaleUnavailable("synthesis returned no audio")
        return audio


def write_wav(path, audio, sample_rate: int = SAMPLE_RATE) -> None:
    """16-bit mono PCM WAV."""
    import numpy as np
    pcm = (np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())


def afplay(path) -> None:
    """Play a WAV on this Mac and wait for it. A line that runs past 60 s is cut: speech never holds the table."""
    try:
        subprocess.run(["afplay", str(path)], timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except subprocess.TimeoutExpired:
        pass


class Speaker:
    """Queued, non-blocking speech for AI seats. One worker thread: load, synthesise, play, next. Seams for tests: `model`, `player`,
    `say_runner`."""

    def __init__(self, model: KaleModel | None = None, player=afplay, say_runner=subprocess.run, say_cmd: str = "say",
                 say_voices: dict | None = None, guard=None, maxq: int = 3):
        self.model, self.player, self.say_runner = model or KaleModel(), player, say_runner
        self.say_cmd = say_cmd
        self.say_voices = dict(DEFAULT_SAY_VOICES if say_voices is None else say_voices)
        self.guard = guard                                  # guard(text) truthy = never speak this line
        self.q: queue.Queue = queue.Queue(maxsize=maxq)
        self.warned = False
        self.kale_broken = False                            # the model could not load: skip straight to `say` from now on
        self._tmp = None
        self._worker = None
        self._wlock = threading.Lock()

    # ---- the queue (never blocks the caller)
    def speak(self, who: str, text: str) -> bool:
        """Queue one line. False when it was not accepted (engine off, nobody to voice, full)."""
        if engine() == "off" or not (text or "").strip():
            return False
        if engine() == "kale" and voice_for(who) is None:   # a person, or a seat with no voice: no synthetic voice
            return False
        try:
            self.q.put_nowait((who, text))
        except queue.Full:
            return False
        self._start()
        return True

    def _start(self) -> None:
        with self._wlock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, daemon=True, name="kale-voice")
                self._worker.start()

    def _run(self) -> None:
        while True:
            who, text = self.q.get()
            try:
                self.say_line(who, text)
            except Exception as e:                          # noqa: BLE001 — speech never touches the game
                self._warn(f"line dropped: {type(e).__name__}: {e}")
            finally:
                self.q.task_done()

    def flush(self) -> None:
        """Drop every line still waiting (the one being spoken finishes)."""
        while True:
            try:
                self.q.get_nowait()
            except queue.Empty:
                return
            self.q.task_done()

    def wait_idle(self, timeout: float = 30.0) -> bool:
        """(tests) True when everything queued has been spoken."""
        end = threading.Event()
        threading.Thread(target=lambda: (self.q.join(), end.set()), daemon=True).start()
        return end.wait(timeout)

    # ---- one line, synchronously (the worker's job; HostVoice calls it from its own thread)
    def say_line(self, who: str, text: str) -> bool:
        """Speak one line now, on this thread. True when something was played. Kale first (engine=kale); on any Kale failure, `say`."""
        text = (text or "").strip()
        eng = engine()
        if not text or eng == "off":
            return False
        if self.guard is not None and self.guard(text):
            return False                                    # the line names something the stream must not hear: never synthesised
        if eng == "kale":
            voice = voice_for(who)
            if voice is None:
                return False
            if not self.kale_broken:
                try:
                    return self._kale(voice, text)
                except KaleUnavailable as e:
                    self.kale_broken = self.kale_broken or self.model._tts is None     # a load failure is permanent for this run
                    self._warn(f"Kale unavailable ({e}); falling back to macOS say")
                except Exception as e:                      # noqa: BLE001
                    self._warn(f"Kale failed on a line ({type(e).__name__}: {e}); falling back to macOS say")
        return self._say(who, text)

    def _kale(self, voice: str, text: str) -> bool:
        audio = self.model.synth(voice, text)
        if self._tmp is None:
            self._tmp = Path(tempfile.mkdtemp(prefix="kale-voice-"))      # mkdtemp is 0700
            atexit.register(self.close)
        fd, name = tempfile.mkstemp(suffix=".wav", dir=self._tmp)
        os.close(fd)
        try:
            write_wav(name, audio)
            self.player(name)
        finally:
            Path(name).unlink(missing_ok=True)
        return True

    def _say(self, who: str, text: str) -> bool:
        cmd = [self.say_cmd]
        v = self.say_voices.get(who)
        if v:
            cmd += ["-v", v]
        try:
            self.say_runner(cmd + ["-f", "-"], input=text.encode(), timeout=40, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:                                   # noqa: BLE001 — `say` failing or missing is ignored
            return False

    def _warn(self, msg: str) -> None:
        if not self.warned:
            self.warned = True
            print(f"[kale_voice] {msg}", file=sys.stderr, flush=True)

    def close(self) -> None:
        if self._tmp is not None:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None


# ---- the table server's hook: one process-wide speaker, used only when TABLE_VOICE_ENGINE=kale
_TABLE_SPEAKER: Speaker | None = None


def speak_event(e: dict, is_ai) -> bool:
    """A table `say` event -> Kale, when engine=kale. Speaks exactly what the table pages speak for the event: `speech` (the line respelled
    for a voice) when the event has one, else `text`; an explicit empty `speech` means silent. Only AI seats (is_ai(name)) that have a
    voice in the map; TABLE_NO_VOICE=1 keeps everything quiet. A `new-game` event drops the lines still waiting from the finished game.
    Returns whether a line was queued. Never raises."""
    global _TABLE_SPEAKER
    try:
        if e.get("type") == "new-game" and _TABLE_SPEAKER is not None:
            _TABLE_SPEAKER.flush()
        if engine() != "kale" or os.environ.get("TABLE_NO_VOICE") == "1" or e.get("type") != "say":
            return False
        who = e.get("speaker")
        if not isinstance(who, str) or not is_ai(who) or voice_for(who) is None:
            return False
        text = e["speech"] if "speech" in e else e.get("text")
        if not isinstance(text, str) or not text.strip():
            return False
        if _TABLE_SPEAKER is None:
            _TABLE_SPEAKER = Speaker()
        return _TABLE_SPEAKER.speak(who, text)
    except Exception:                                       # noqa: BLE001 — a voice must never stop a game
        return False


def _main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Speak one line with a Kale voice (local, offline).")
    ap.add_argument("text", nargs="?", help="what to say")
    ap.add_argument("--voice", default="jack", help="a name from --list (default jack)")
    ap.add_argument("--list", action="store_true", help="list the voices and exit")
    ap.add_argument("--wav", help="write this WAV file instead of playing")
    ap.add_argument("--dir", help="the model folder (default $KALE_TTS_DIR or ~/.divinci/star-trek-mtg/kale-tts)")
    a = ap.parse_args(argv)
    d = Path(os.path.expanduser(a.dir)) if a.dir else kale_dir()
    try:
        if a.list:
            for v in list_voices(d):
                print(f"{v['name'].lower():10} {v['id']:7} {v['accent']:6} {v['description']}")
            return 0
        if not a.text:
            ap.error("give some text to say (or --list)")
        audio = KaleModel(d).synth(a.voice.lower(), a.text)
        if a.wav:
            write_wav(a.wav, audio)
            print(f"wrote {a.wav}: {len(audio) / SAMPLE_RATE:.2f} s at {SAMPLE_RATE} Hz")
        else:
            tmp = Path(tempfile.mkdtemp(prefix="kale-voice-"))
            try:
                write_wav(tmp / "line.wav", audio)
                afplay(tmp / "line.wav")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        return 0
    except (KaleUnavailable, ValueError) as e:
        print(f"kale_voice: {e}\n(needs onnxruntime + quickjs: run it with ~/.venvs/table/bin/python)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(_main())
