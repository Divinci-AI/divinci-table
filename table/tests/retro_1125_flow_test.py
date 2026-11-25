"""Two turn-flow stalls, on tables of their own on free ports with the real rules autopilot as a process of its own.

1. BACK across a turn: a person undid far enough to land on the autopilot seat's END step. Everyone owed a pass had passed, the person's
   page had no button, and the autopilot (which had ended that turn once) never ended it again. Now: the person must press Pass in the step
   BACK landed on (nothing passes for them there), the autopilot reads the table again and finishes the turn, and a seat that stays silent
   after everyone has passed is moved on by the table (TABLE_STALL_SECS).
2. Play or draw: when the chooser is the autopilot's seat and the table asked before it knew who plays that seat, nobody answered for 120 s.
   Now the autopilot answers "play" through its own key; a person is still asked.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1125_flow_test.py
    R1125_ONLY="rewind|stall"   only the sections whose title names one of these
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import cards_path  # noqa: E402

BOT = Path(os.path.expanduser(os.environ.get("BOT_DIR", str(HERE.parent / "bots"))))
cards_path.need(BOT / "claude_autopilot.py", "the Claude bot", "BOT_DIR=<dir with claude_autopilot.py>")
import combat_v6_test as V  # noqa: E402  (its Table: seats TestA and TestB on a free port; importing it runs nothing)
from freeport import LIVE_PORTS  # noqa: E402

R, check = V.R, V.check
A, B = V.A, V.B                                        # A: the autopilot's seat; B: a person
END = "end step"


class Table(V.Table):
    def __init__(self, env=None):
        super().__init__(env_extra=env or {})
        assert self.port not in LIVE_PORTS
        self.bot, self.tmp = None, Path(tempfile.mkdtemp(prefix="flow-", dir=R.TMP))

    def autopilot(self, grace="1"):
        """bots/claude_autopilot.py on A, through A's own key."""
        key = self.tmp / "a.key"
        key.write_text(self.keys[A])
        key.chmod(0o600)
        env = {**os.environ, "TABLE_URL": self.b, "CLAUDE_SEAT": A, "CLAUDE_KEY_FILE": str(key), "AUTOPILOT_GRACE": grace,
               "PYTHONDONTWRITEBYTECODE": "1"}
        with open(self.tmp / "bot.log", "a") as out:
            self.bot = subprocess.Popen([sys.executable, "-u", str(BOT / "claude_autopilot.py")], env=env, stdout=out, stderr=subprocess.STDOUT)

    def bot_log(self) -> str:
        return (self.tmp / "bot.log").read_text(errors="replace")

    def pass_for(self, seat):
        ph = self.phase()
        return self.raw(seat, "pass", player=ph.get("player"), step=ph.get("step"))

    def until(self, pred, secs=30, passer=None):
        """(reached, the last phase). With `passer`, that seat presses Pass whenever the round is on it."""
        end, ph = time.time() + secs, {}
        while time.time() < end:
            ph = self.phase()
            if pred(ph):
                return True, ph
            if passer and (ph.get("passes") or {}).get("next") == passer:
                self.pass_for(passer)
            time.sleep(0.2)
        return False, ph

    def holds(self, pred, secs):
        """True when `pred` stays true for `secs`; else the phase that broke it."""
        end = time.time() + secs
        while time.time() < end:
            ph = self.phase()
            if not pred(ph):
                return False, ph
            time.sleep(0.2)
        return True, self.phase()

    def stop(self):
        if self.bot is not None and self.bot.poll() is None:
            self.bot.terminate()
            try:
                self.bot.wait(10)
            except subprocess.TimeoutExpired:
                self.bot.kill()
                self.bot.wait(10)
        super().stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


def at(player, step):
    return lambda p: p.get("player") == player and p.get("step") == step


def main1(player):
    return lambda p: p.get("player") == player and p.get("begun") and p.get("step") == "main 1"


def waits_for(player, step, who):
    return lambda p: at(player, step)(p) and (p.get("passes") or {}).get("next") == who


def back_to_agents_end(t):
    """From the person's main 1, the host's BACK: the last saved point is the end step of the turn before."""
    c, d = t.call("POST", "/api/phase/back", {"by": B})
    check(c == 200 and d.get("rewound") and d.get("player") == A and d.get("step") == END,
          "BACK from the person's turn lands on the other seat's end step", (c, d.get("error"), d.get("player"), d.get("step")))


def rewind_with_autopilot():
    # (short pass clocks: without the rule below, the table would pass for the person within 2 s of the rewind)
    t = Table(env={"TABLE_AI_PASS_SECS": "2", "TABLE_STALL_SECS": "60"})
    try:
        t.start()
        t.autopilot()
        ok, ph = t.until(main1(B), 90, passer=B)
        check(ok, "(set-up) the autopilot plays TestA's turn and ends it: the person's main 1", (ph.get("player"), ph.get("step"), t.bot_log()[-600:]))
        time.sleep(3.0)                                # (the autopilot has seen the person's turn)
        back_to_agents_end(t)
        ok, ph = t.holds(waits_for(A, END, B), 6.0)
        check(ok, "nothing passes for the person in the step BACK landed on: 6 s later the table still waits for their Pass (autopilot running)",
              (ph.get("player"), ph.get("step"), ph.get("passes"), t.bot_log()[-600:]))
        ps = ph.get("passes") or {}
        check(ps.get("deadline") is None and ps.get("secs") is None, "…with no countdown on it", ps)
        c, d = t.pass_for(B)
        check(c == 200, "the person presses Pass", (c, d.get("error")))
        ok, ph = t.until(main1(B), 20)
        check(ok, "every pass is in: the autopilot reads the table again and ends its turn (the person's turn once more)",
              (ph.get("player"), ph.get("step"), ph.get("passes"), t.bot_log()[-900:]))
        notes = [e.get("text") for e in t.events() if e.get("kind") == "stall"]
        check(not notes, "…by itself: the table did not have to move it on", notes)
        ok, ph = t.until(main1(A), 5)
        t.raw(B, "end", text="over")
        ok, ph = t.until(main1(B), 90, passer=B)
        check(ok, "the autopilot plays its next turn as usual", (ph.get("player"), ph.get("step"), t.bot_log()[-600:]))
    finally:
        t.stop()


def silent_agent():
    """The same rewind with nobody driving the seat any more (a model agent that never looks again)."""
    t = Table(env={"TABLE_AI_PASS_SECS": "2", "TABLE_STALL_SECS": "3"})
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "model", "label": "a test model"})
        c, d = t.act(A, "end", text="over")
        ok, ph = t.until(main1(B), 30, passer=B)
        check(c == 200 and ok, "(set-up) TestA ends its turn: the person's main 1", (c, d.get("error"), ph.get("player"), ph.get("step")))
        back_to_agents_end(t)
        ok, ph = t.holds(waits_for(A, END, B), 6.0)
        check(ok, "a silent seat, the person has not passed: the table waits for the person (longer than the stall time)",
              (ph.get("player"), ph.get("step"), ph.get("passes")))
        t.pass_for(B)
        ok, ph = t.holds(at(A, END), 1.5)
        check(ok, "…and gives the seat its time after the last pass", (ph.get("player"), ph.get("step")))
        ok, ph = t.until(main1(B), 20)
        check(ok, "still silent: the table ends that turn itself", (ph.get("player"), ph.get("step"), ph.get("passes")))
        notes = [e.get("text") or "" for e in t.events() if e.get("kind") == "stall"]
        check(len(notes) == 1 and A in notes[0], "…and says so in the log, once", notes)
    finally:
        t.stop()


def persons_seat_never_moved():
    t = Table(env={"TABLE_AI_PASS_SECS": "2", "TABLE_STALL_SECS": "2"})
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "person"})
        c, d = t.act(A, "end", text="over")
        ok, ph = t.until(main1(B), 30, passer=B)
        check(c == 200 and ok, "(set-up) the person at TestA ends their turn", (c, d.get("error"), ph.get("player"), ph.get("step")))
        back_to_agents_end(t)
        t.pass_for(B)
        ok, ph = t.holds(at(A, END), 6.0)
        check(ok, "a person's turn is never ended by the table, however long they take", (ph.get("player"), ph.get("step")))
    finally:
        t.stop()


def asked_table(chooser):
    t = Table(env={"TABLE_FIRST": f"{chooser}:choose", "TABLE_FIRST_REASON": f"{chooser} lost game 1", "TABLE_MULLIGAN": "off"})
    t.claim()
    # START before anybody has said who plays TestA (the autopilot starts, or is still running from the table before, after this)
    c, d = t.call("POST", "/api/phase/next", {"by": B, "key": t.keys[B]}, key=t.keys[B])
    fp = t.phase().get("first_player") or {}
    check(c == 202 and fp.get("pending") and fp.get("seat") == chooser, f"START: {chooser} is asked to play or draw", (c, d.get("error"), fp))
    return t


def agent_chooses():
    t = asked_table(A)
    try:
        t.autopilot()
        ok, ph = t.until(lambda p: p.get("player") == A, 15)
        hr = t.call("GET", "/api/highroll")[1]
        check(ok and hr.get("choice") == "play", "the autopilot's seat chooses: it answers play at once, and its turn begins",
              (ph.get("player"), ph.get("first_player"), hr.get("choice"), t.bot_log()[-600:]))
        said = [e.get("text") or "" for e in t.events() if e.get("action") == "first-player"]
        check(not any("the table played for them" in x for x in said), "…as its own answer, not the table's after the wait", said)
    finally:
        t.stop()


def person_still_asked():
    t = asked_table(B)
    try:
        t.autopilot()                                  # at the OTHER seat
        ok, ph = t.holds(lambda p: p.get("player") is None and (p.get("first_player") or {}).get("pending"), 7.0)
        check(ok, "the person chooses: the autopilot at the other seat leaves the question to them", (ph.get("player"), ph.get("first_player"), t.bot_log()[-400:]))
        c, d = t.raw(B, "playdraw", choice="draw")
        ok, ph = t.until(lambda p: p.get("player") == A, 15)
        check(c == 200 and ok, "the person answers draw: the other seat goes first", (c, d.get("error"), ph.get("player")))
    finally:
        t.stop()
    t = asked_table(A)
    try:
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "person"})   # a person holds the seat the autopilot was started on
        t.autopilot()
        ok, ph = t.holds(lambda p: p.get("player") is None and (p.get("first_player") or {}).get("pending"), 7.0)
        check(ok, "an autopilot started on a seat a person holds does not answer for them", (ph.get("player"), ph.get("first_player"), t.bot_log()[-400:]))
    finally:
        t.stop()


SECTIONS = [("rewind: BACK onto the autopilot's end step", rewind_with_autopilot),
            ("stall: a silent agent seat after a rewind", silent_agent),
            ("person: a person's turn is never ended for them", persons_seat_never_moved),
            ("playdraw-agent: the autopilot answers", agent_chooses),
            ("playdraw-person: a person is still asked", person_still_asked)]


def main():
    only = os.environ.get("R1125_ONLY")
    try:
        for title, fn in SECTIONS:
            if only and not any(k.lower() in title.lower() for k in only.split("|")):
                continue
            print("\n" + title, flush=True)
            try:
                fn()
            except Exception as e:  # noqa: BLE001 — one section that throws is one failure
                traceback.print_exc()
                check(False, f"{title}: raised {type(e).__name__}", e)
    finally:
        shutil.rmtree(R.TMP, ignore_errors=True)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    return 1 if R.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
