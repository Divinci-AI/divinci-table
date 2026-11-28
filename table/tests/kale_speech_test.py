#!/usr/bin/env python3
"""Kale TTS for the AI seats (table/kale_voice.py), offline.

Everything except the first section uses a fake model and a fake player, so NOTHING is played through the speakers and no model is
needed. The first section and the CLI check use the real model in ~/.divinci/star-trek-mtg/kale-tts (or $KALE_TTS_DIR) and print
SKIP with the reason when the folder, onnxruntime or quickjs is missing (the rest still runs).

Never binds or contacts a port; the real-synthesis checks run with every socket call forbidden.

    ~/.venvs/table/bin/python table/tests/kale_speech_test.py
"""
from __future__ import annotations

import contextlib
import io
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "table"))
sys.path.insert(0, str(REPO / "draft"))
import numpy as np  # noqa: E402

import kale_voice as kv  # noqa: E402

fails: list[str] = []


def check(ok, what):
    print(("  ✅ " if ok else "  ❌ ") + what, flush=True)
    if not ok:
        fails.append(what)


def skip(what, why):
    print(f"  ⏭️  SKIP: {what}: {why}", flush=True)


@contextlib.contextmanager
def env(**kw):
    old = {k: os.environ.get(k) for k in kw}
    for k, v in kw.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@contextlib.contextmanager
def no_network():
    """Any socket use raises: a connect, a name lookup, a created connection."""
    def boom(*a, **k):
        raise AssertionError("network use: " + repr(a)[:80])
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo, socket.socket.bind)
    socket.socket.connect = socket.socket.connect_ex = boom
    socket.create_connection = socket.getaddrinfo = boom
    socket.socket.bind = boom
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo, socket.socket.bind = saved


class FakeModel:
    """audio is len(text)*10 samples, so the WAV a player receives says which line it is."""
    def __init__(self, slow=0.0):
        self.said, self._tts, self.slow = [], object(), slow

    def synth(self, voice, text):
        self.said.append((voice, text))
        time.sleep(self.slow)
        return np.full(len(text) * 10, 0.1, dtype=np.float32)


class FakePlayer:
    def __init__(self, hold=0.0):
        self.hold, self.active, self.max_active, self.lens, self.rates, self.lock = hold, 0, 0, [], [], threading.Lock()

    def __call__(self, path):
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        with wave.open(str(path)) as w:
            self.lens.append(w.getnframes() // 10)
            self.rates.append(w.getframerate())
        time.sleep(self.hold)
        with self.lock:
            self.active -= 1


class FakeSay:
    def __init__(self):
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw.get("input")))


def speaker(model=None, player=None, say=None, **kw):
    return kv.Speaker(model=model or FakeModel(), player=player or FakePlayer(), say_runner=say or FakeSay(), **kw)


# ── 1. the real model ────────────────────────────────────────────────────────────────────────────────────────────────────────────
print("the real model: jack and magnus synthesise audio at 24 kHz")
D = kv.kale_dir()
REAL_OK = True
why = ""
missing = [r for r in kv.REQUIRED if not (D / r).is_file()]
if missing:
    REAL_OK, why = False, f"{D} is missing {', '.join(missing[:3])}{'...' if len(missing) > 3 else ''} (copy the model there; see table/kale_voice.py)"
else:
    for mod in ("onnxruntime", "quickjs"):
        try:
            __import__(mod)
        except ImportError:
            REAL_OK, why = False, f"python package {mod} is missing in {sys.executable} (use ~/.venvs/table/bin/python)"
            break
if not REAL_OK:
    skip("real synthesis (jack, magnus, no network, CLI --list)", why)
else:
    model = kv.KaleModel(D)
    with no_network():
        for voice in ("jack", "magnus"):
            t0 = time.time()
            audio = model.synth(voice, "Hello there. Engage.")
            with tempfile.TemporaryDirectory() as td:
                kv.write_wav(Path(td) / "a.wav", audio)
                with wave.open(str(Path(td) / "a.wav")) as w:
                    rate, secs, ch = w.getframerate(), w.getnframes() / w.getframerate(), w.getnchannels()
            check(audio.dtype == np.float32 and audio.size > 0 and float(np.abs(audio).max()) > 0.01,
                  f"{voice}: non-empty, audible float32 audio ({audio.size} samples, peak {float(np.abs(audio).max()):.2f})")
            check(rate == 24000 and ch == 1 and 0.5 < secs < 15, f"{voice}: the WAV is mono {rate} Hz, {secs:.2f} s long")
        check(not np.array_equal(model.synth("jack", "Hello there."), model.synth("magnus", "Hello there.")),
              "jack and magnus are different voices (same text, different audio)")
        check(len(model.synth("jack", "Hello there. Engage the warp core.")) > len(model.synth("jack", "Hello.")),
              "a longer line is longer audio")
    check(True, "no socket call was made during real synthesis (every connect / lookup / bind was forbidden)")
    try:
        model.synth("nobody", "Hello.")
        check(False, "an unknown voice name is refused")
    except (ValueError, kv.KaleUnavailable):
        check(True, "an unknown voice name is refused")
    r = subprocess.run([sys.executable, str(REPO / "table" / "kale_voice.py"), "--list"], capture_output=True, text=True, timeout=60)
    names = [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]
    check(r.returncode == 0 and len(names) == 10 and "jack" in names and "magnus" in names, f"CLI --list prints the 10 voices ({len(names)})")

# ── 2. the queue ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────
print("queue: lines never overlap, the caller is never blocked")
with env(TABLE_VOICE_ENGINE="kale", TABLE_KALE_VOICES=None):
    pl, m = FakePlayer(hold=0.08), FakeModel(slow=0.02)
    sp = speaker(model=m, player=pl)
    lines = ["one", "two two", "three three three"]
    t0 = time.time()
    accepted = [sp.speak("Claude", t) for t in lines]
    queued_in = time.time() - t0
    check(all(accepted) and queued_in < 0.05, f"speak() only queues: 3 lines accepted in {queued_in * 1000:.1f} ms while each takes 100 ms to play")
    check(sp.wait_idle(10), "all lines were spoken")
    check(pl.max_active == 1, f"never two lines at once (max {pl.max_active} playing)")
    check(pl.lens == [len(t) for t in lines] and [t for _, t in m.said] == lines, "in order, each line's own audio reached the player")
    check(set(pl.rates) == {24000}, "the player is handed 24 kHz WAVs")
    check(not any(Path(sp._tmp).glob("*.wav")), "temp WAVs are deleted after playing")
    sp.close()

    pl2 = FakePlayer(hold=0.3)
    sp2 = speaker(model=FakeModel(), player=pl2, maxq=3)
    n = sum(sp2.speak("Claude", f"line {i}") for i in range(12))
    check(n <= 4, f"a flood is dropped, not queued without limit ({n} of 12 accepted; at most 3 waiting + 1 playing)")
    sp2.wait_idle(10)
    sp2.close()

# ── 3. fallback to macOS say ─────────────────────────────────────────────────────────────────────────────────────────────────────
print("fallback: Kale unusable -> say, logged once")
with env(TABLE_VOICE_ENGINE="kale", TABLE_KALE_VOICES=None):
    say, pl = FakeSay(), FakePlayer()
    sp = kv.Speaker(model=kv.KaleModel(Path("/nonexistent/kale-tts")), player=pl, say_runner=say)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        a = sp.say_line("Claude", "Hello there.")
        b = sp.say_line("Fusion", "Second line.")
    check(a and b and len(say.calls) == 2 and pl.lens == [], "a wrong model path: both lines are spoken with `say`, nothing reaches the Kale player")
    check(say.calls[0] == (["say", "-v", "Samantha", "-f", "-"], b"Hello there.") and say.calls[1][0][2] == "Daniel",
          "`say` gets the table's own voices (Claude Samantha, Fusion Daniel) and the text on stdin")
    check(err.getvalue().count("[kale_voice]") == 1 and "falling back" in err.getvalue(), "logged exactly once")
    check(sp.kale_broken, "a model that cannot load is not retried for every line")

    class Boom(FakeModel):
        def synth(self, voice, text):
            raise RuntimeError("onnx exploded")
    say2 = FakeSay()
    sp2 = kv.Speaker(model=Boom(), player=FakePlayer(), say_runner=say2)
    with contextlib.redirect_stderr(io.StringIO()):
        ok = sp2.say_line("Claude", "Hello.")
    check(ok and len(say2.calls) == 1 and not sp2.kale_broken, "a failed synthesis falls back for that line only (the model stays in use)")
    say3, err3 = FakeSay(), io.StringIO()
    sp3 = kv.Speaker(model=Boom(), player=FakePlayer(), say_runner=say3)
    with contextlib.redirect_stderr(err3):
        for t in ("a", "b", "c"):
            sp3.say_line("Claude", t)
    check(len(say3.calls) == 3 and err3.getvalue().count("[kale_voice]") == 1, "three failed syntheses: three lines said, one log line")

    class Runtime:
        def resolve_voice(self, v): return v
        def speak(self, text, voice=None): return np.zeros(0, np.float32)
    try:
        kv.KaleModel(Path("/x"), runtime=lambda d: Runtime()).synth("jack", "Hello.")
        check(False, "a synthesis that returns no audio is an error, not silence")
    except kv.KaleUnavailable:
        check(True, "a synthesis that returns no audio is an error, not silence")
    say4 = FakeSay()
    sp4 = kv.Speaker(model=kv.KaleModel(Path("/x"), runtime=lambda d: Runtime()), player=FakePlayer(), say_runner=say4)
    with contextlib.redirect_stderr(io.StringIO()):
        sp4.say_line("Claude", "Hello.")
    check(len(say4.calls) == 1, "...so the line is said with `say` instead of being lost")

# ── 4. the engine switch ─────────────────────────────────────────────────────────────────────────────────────────────────────────
print("engine switch")
for val, want in (("kale", "kale"), ("KALE", "kale"), ("say", "say"), ("off", "off"), ("", "say"), (None, "say"), ("espeak", "say")):
    with env(TABLE_VOICE_ENGINE=val):
        check(kv.engine() == want, f"TABLE_VOICE_ENGINE={val!r} -> {want}")


def routes(eng):
    m, pl, say = FakeModel(), FakePlayer(), FakeSay()
    with env(TABLE_VOICE_ENGINE=eng):
        sp = speaker(model=m, player=pl, say=say)
        sp.say_line("Claude", "Hello there.")
    sp.close()
    return len(m.said), len(say.calls)


check(routes("kale") == (1, 0), "kale: the Kale model speaks, `say` does not")
check(routes("say") == (0, 1), "say (the default): `say` speaks, the Kale model is never touched")
check(routes(None) == (0, 1), "unset: same as say, so nothing changes until a host opts in")
check(routes("off") == (0, 0), "off: nothing speaks")

# ── 5. who gets a voice ──────────────────────────────────────────────────────────────────────────────────────────────────────────
print("voices per seat; people never get one")
with env(TABLE_KALE_VOICES=None):
    check(kv.voice_for("Claude") == "jack" and kv.voice_for("Fusion") == "magnus", "defaults: Claude -> jack, Fusion -> magnus")
    check(kv.voice_for("Michael") is None and kv.voice_for("Sam") is None, "a person (any name not in the map) has no voice")
with env(TABLE_KALE_VOICES="Claude=Owen, Fusion=amy,garbage,=x,Bot="):
    check(kv.voice_for("Claude") == "owen" and kv.voice_for("Fusion") == "amy" and kv.voice_for("Bot") is None, "TABLE_KALE_VOICES overrides, bad pairs ignored")
with env(TABLE_VOICE_ENGINE="kale", TABLE_KALE_VOICES=None):
    m, pl, say = FakeModel(), FakePlayer(), FakeSay()
    sp = speaker(model=m, player=pl, say=say)
    check(sp.speak("Michael", "Hello.") is False and sp.say_line("Michael", "Hello.") is False, "kale engine: a person's line is never queued or synthesised")
    check(not m.said and not say.calls, "nothing was synthesised or said for the person")
    m2, say2 = FakeModel(), FakeSay()
    sp = speaker(model=m2, say=say2, guard=lambda t: "Spock" in t)
    check(sp.say_line("Claude", "Spock is here.") is False and not m2.said and not say2.calls, "a line the guard flags is never synthesised (nor said)")
    check(sp.say_line("Claude", "Nobody here.") is True and len(m2.said) == 1, "an unflagged line is spoken")

# ── 6. the table hook: exactly what the pages speak ──────────────────────────────────────────────────────────────────────────────
print("table hook (speak_event)")
isai = lambda n: n in ("Claude", "Fusion", "Bot")  # noqa: E731
with env(TABLE_VOICE_ENGINE="kale", TABLE_KALE_VOICES=None, TABLE_NO_VOICE=None):
    m, pl = FakeModel(), FakePlayer()
    kv._TABLE_SPEAKER = speaker(model=m, player=pl)
    ev = lambda **k: {"type": "say", "speaker": "Claude", "text": "I attack Sam.", **k}  # noqa: E731
    check(kv.speak_event(ev(), isai) and kv._TABLE_SPEAKER.wait_idle(5) and m.said[-1] == ("jack", "I attack Sam."), "an AI seat's line is spoken in its voice, text as given")
    kv.speak_event(ev(speech="I attack Sam, with the spelling for a voice."), isai)
    kv._TABLE_SPEAKER.wait_idle(5)
    check(m.said[-1][1] == "I attack Sam, with the spelling for a voice.", "`speech` (the line respelled for a voice) is what is spoken, as in the pages")
    n = len(m.said)
    check(kv.speak_event(ev(speech=""), isai) is False and len(m.said) == n, "an explicit empty `speech` is silent (as on the stream)")
    check(kv.speak_event(ev(speaker="Michael"), isai) is False, "a person's line: no")
    check(kv.speak_event(ev(speaker="Bot"), isai) is False, "an AI seat with no voice in the map: no (its page speech continues)")
    with env(TABLE_KALE_VOICES="Claude=jack,Sam=owen"):
        n = len(m.said)
        check(kv.speak_event(ev(speaker="Sam"), isai) is False and len(m.said) == n, "a seat that HAS a voice in the map but is not an AI (a person): still no")
    check(kv.speak_event({"type": "life", "speaker": "Claude", "text": "x"}, isai) is False, "only `say` events")
    with env(TABLE_NO_VOICE="1"):
        check(kv.speak_event(ev(), isai) is False, "TABLE_NO_VOICE=1 keeps it quiet")
with env(TABLE_VOICE_ENGINE=None):
    n = len(m.said)
    check(kv.speak_event(ev(), isai) is False and len(m.said) == n, "default engine: the hook does nothing")
kv._TABLE_SPEAKER = None

# ── 7. the draft's host voice ────────────────────────────────────────────────────────────────────────────────────────────────────
print("draft host voice")
import draft_banter  # noqa: E402


def host(eng, guard=None):
    """(kale lines, say calls) after one Claude line through HostVoice."""
    m, pl, say = FakeModel(), FakePlayer(), FakeSay()
    calls = []
    real = subprocess.run
    subprocess.run = lambda cmd, **kw: calls.append((cmd, kw.get("input")))
    try:
        with env(TABLE_VOICE_ENGINE=eng, TABLE_KALE_VOICES=None):
            hv = draft_banter.HostVoice(enabled=True, guard=guard)
            hv.kale = kv.Speaker(model=m, player=pl, say_runner=say, guard=guard)
            hv.speak("Claude", "A fine pick.")
            hv.speak("Michael", "A human line.")
            end = time.time() + 5
            while time.time() < end and not (m.said or calls or say.calls):
                time.sleep(0.02)
            time.sleep(0.15)
    finally:
        subprocess.run = real
    return len(m.said), len(calls) + len(say.calls)


check(host("kale") == (1, 0), "kale: the draft's AI line goes to Kale, a person's line is not spoken, `say` is not used")
check(host(None) == (0, 1) and host("say") == (0, 1), "default / say: exactly the old behaviour (macOS say, the AI seat only)")
check(host("off") == (0, 0), "off: the draft is quiet")
check(host("kale", guard=lambda t: "pick" in t) == (0, 0) and host(None, guard=lambda t: "pick" in t) == (0, 0), "a card-name-guarded line is spoken by no engine")

# ── 8. wired where it must be (structural) ───────────────────────────────────────────────────────────────────────────────────────
print("wiring")
srv = (REPO / "table" / "server.py").read_text()
check(re.search(r'if event_type in \("say", "new-game"\) and os\.environ\.get\("TABLE_VOICE_ENGINE".*?kale_voice\.speak_event\(e, agent_seat\)', srv, re.S) is not None,
      "table/server.py emit() hands `say` and `new-game` events to kale_voice.speak_event(e, agent_seat) only when TABLE_VOICE_ENGINE=kale")
ds = (REPO / "draft" / "draft_server.py").read_text()
check("HostVoice(enabled=True, guard=lambda t: self.banter.names_card(t, strict=True))" in ds, "draft_server gives the host voice the card-name guard")

print()
if fails:
    print(f"{len(fails)} FAILED:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("all passed")
