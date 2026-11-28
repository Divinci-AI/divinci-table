#!/usr/bin/env python3
"""Kale voices at a table as the launchers start it (retro 2026-11-28).

  1. Both seats of a match are --pilot seats (a person COULD play either): the AI one is the one the autopilot or a model plays,
     and it is the one that gets the voice. A person's seat stays silent.
  2. When the next game is dealt, lines still waiting from the finished game are dropped; the deal never waits for speech.
  3. A missing package (quickjs) makes Kale unavailable at load (one log line, `say` from then on), not a failure on every line.
  4. The speaker's temp folder is gone when the process exits.

NOTHING is played: `say` and `afplay` are stand-ins first on PATH, and the unit checks use fakes. Only free ports.

    ~/.venvs/table/bin/python table/tests/retro_1128_kale_test.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

TABLE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TABLE), str(TABLE / "tests")]
sys.dont_write_bytecode = True
import kale_voice as kv  # noqa: E402

fails: list[str] = []


def check(ok, what, got=None):
    print(("  ✅ " if ok else "  ❌ ") + what + ("" if ok or got is None else f"   got: {str(got)[:400]}"), flush=True)
    if not ok:
        fails.append(what)


print("a new game drops the finished game's waiting lines")
try:
    import numpy as np
except ImportError:
    print("SKIPPED: numpy is missing (pip install numpy)")
    sys.exit(77)

os.environ["TABLE_VOICE_ENGINE"] = "kale"
os.environ.pop("TABLE_NO_VOICE", None)
os.environ.pop("TABLE_KALE_VOICES", None)


class Model:
    _tts = object()

    def __init__(self):
        self.said = []

    def synth(self, voice, text):
        self.said.append(text)
        return np.full(100, 0.1, dtype=np.float32)


gate, playing = threading.Event(), threading.Event()
model = Model()
kv._TABLE_SPEAKER = kv.Speaker(model=model, player=lambda p: (playing.set(), gate.wait(10)), say_runner=lambda *a, **k: None)
ai = lambda n: n == "Claude"  # noqa: E731
say = lambda t: kv.speak_event({"type": "say", "speaker": "Claude", "text": t}, ai)  # noqa: E731
say("old one")
playing.wait(5)
say("old two")
say("old three")
t0 = time.time()
kv.speak_event({"type": "new-game"}, ai)
check(time.time() - t0 < 0.1, "the new game does not wait for the line being played")
say("new one")
gate.set()
check(kv._TABLE_SPEAKER.wait_idle(10), "the queue still drains afterwards (nothing is left counted as waiting)")
check(model.said == ["old one", "new one"], "waiting lines of the old game are never spoken; the new game's are", model.said)
kv._TABLE_SPEAKER.close()
kv._TABLE_SPEAKER = None

print("a missing package is a load failure")
with tempfile.TemporaryDirectory() as td:
    for rel in kv.REQUIRED:
        (Path(td) / rel).parent.mkdir(parents=True, exist_ok=True)
        (Path(td) / rel).write_text("")
    (Path(td) / "python" / "kale_tts.py").write_text("class KaleTTS:\n    def __init__(self, *a, **k): pass\n")
    had = sys.modules.get("quickjs", False)
    sys.modules["quickjs"] = None                      # `import quickjs` now raises ImportError
    said = []
    sp = kv.Speaker(model=kv.KaleModel(Path(td)), player=lambda p: None, say_runner=lambda c, **k: said.append(c))
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        sp.say_line("Claude", "Hello.")
        sp.say_line("Claude", "Again.")
    if had is False:
        del sys.modules["quickjs"]
    else:
        sys.modules["quickjs"] = had
    check(sp.kale_broken and len(said) == 2 and err.getvalue().count("[kale_voice]") == 1,
          "without quickjs: Kale is marked unavailable once and both lines go to `say`", (sp.kale_broken, len(said), err.getvalue()[:200]))

print("the temp folder does not outlive the process")
with tempfile.TemporaryDirectory() as td:
    code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True\n"
            "import numpy as np, kale_voice as kv\n"
            "class M:\n    _tts = 1\n    def synth(self, v, t): return np.zeros(10, np.float32)\n"
            "kv.Speaker(model=M(), player=lambda p: None).say_line('Claude', 'x')\n")
    r = subprocess.run([sys.executable, "-c", code, str(TABLE)], env={**os.environ, "TMPDIR": td}, capture_output=True, text=True, timeout=60)
    check(r.returncode == 0 and not list(Path(td).glob("kale-voice-*")), "no kale-voice-* folder is left behind", (r.stderr[-300:], os.listdir(td)))

print("the launcher's table: two --pilot seats, the autopilot plays Claude, a person plays Michael")
try:
    import match_bo3_test_lib as L  # noqa: E402
except (ImportError, OSError, SystemExit) as e:
    print(f"  ⏭️  SKIP: the table part needs the card data (python3 table/fetch_data.py --set trk): {e}")
    L = None
if L is not None:
    C, M = L.C, L.M
    with tempfile.TemporaryDirectory() as td:
        d, log = Path(td), Path(td) / "said.log"
        # stand-ins: `say` notes its arguments and its line, then takes 2.5 s, as a spoken line does; `afplay` is silent
        (d / "say").write_text(f'#!/bin/sh\nline=$(cat)\nprintf "%s | %s\\n" "$*" "$line" >> "{log}"\nsleep 2.5\n')
        (d / "afplay").write_text("#!/bin/sh\nexit 0\n")
        (d / "say").chmod(0o755)
        (d / "afplay").chmod(0o755)
        (d / "mlx_whisper.py").write_text("raise ImportError('not in this test')\n")      # no speech-to-text model is loaded
        env = {"PATH": f"{d}:{os.environ['PATH']}", "TABLE_VOICE_ENGINE": "kale", "TABLE_NO_VOICE": "",
               "KALE_TTS_DIR": str(d / "no-model"), "PYTHONPATH": str(d)}
        t = L.Table(extra=["--match", "bo3", "--match-countdown", "1"], roll=True, env=env)
        try:
            t.open_game()

            def post(seat, path, body, driver=None):
                h = {"Content-Type": "application/json", "X-Seat-Key": t.keys[seat], "X-Forwarded-For": "203.0.113.5", "User-Agent": "t-" + seat}
                if driver:
                    h["X-Seat-Driver"] = driver
                r = urllib.request.Request(t.b + path, method="POST", data=json.dumps({"seat": seat, **body}).encode(), headers=h)
                try:
                    with urllib.request.urlopen(r, timeout=30) as x:
                        return x.status
                except urllib.error.HTTPError as ex:
                    return ex.code

            drive = lambda seat, act, body, driver=None: post(seat, f"/api/brain/{act}", body, driver)  # noqa: E731
            c1 = post(C, "/api/seat/played-by", {"kind": "autopilot"}, "autopilot")     # as bots/claude_autopilot.py declares itself
            c2 = post(M, "/api/seat/played-by", {"kind": "person"})                      # as the person's page does
            kinds = {s["name"]: s["kind"] for s in t.call("GET", "/api/played-by", host=False)[1]["seats"]}
            check(kinds.get(C) == "autopilot" and kinds.get(M) == "person", "(set-up: the autopilot plays Claude, a person plays Michael)", (c1, c2, kinds))
            time.sleep(0.5)
            heard = lambda: log.read_text() if log.exists() else ""  # noqa: E731
            check(drive(M, "say", {"text": "Person speaking here."}) == 200, "(the person says a line)")
            check(drive(C, "say", {"text": "Alpha line."}, "autopilot") == 200, "(the autopilot says a line)")
            ok = t.until(lambda: "Alpha line." in heard(), 10)
            check(ok and "-v Samantha" in heard(), "the autopilot's seat is voiced (here by the `say` fallback: no model folder)", heard())
            check("Person speaking" not in heard(), "the person's line is not", heard())
            for text in ("Stale bravo.", "Stale charlie."):
                drive(C, "say", {"text": text}, "autopilot")
            t.end_game(C)
            t0 = time.time()
            started = t.next_game(2, secs=20)
            check(started and time.time() - t0 < 10, "game 2 is dealt on time while speech is waiting", round(time.time() - t0, 1))
            drive(C, "say", {"text": "Fresh delta."}, "autopilot")
            check(t.until(lambda: "Fresh delta." in heard(), 15), "the new game's lines are spoken", heard())
            time.sleep(3)
            check("Stale charlie." not in heard(), "a line still waiting from game 1 is not spoken into game 2", heard())
            srv = (t.dir / "log").read_text()
            check("Traceback" not in srv and t.proc.poll() is None, "the table is up and logged no traceback", srv[-600:])
        finally:
            t.stop()

print()
if fails:
    print(f"{len(fails)} FAILED:")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("all passed")
