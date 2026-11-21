"""Game retro 2026-11-16, the flow of a game (Star Trek set, 1v1 pilot seats). Each section on a table of its own on a free port (never a live
game's: 8800, 8801, 8820, 8830, 8883 are refused), through the route a player uses (the seat's own key); set-up uses the host token.

  stale-combat  a finished attack does not stay on the public combat record into the next player's turn (Michael's attack, stage "done",
                was still attacks[0] while Sam sat at his own declare-attackers step), and an End the table refuses always leaves a line: the
                server log says "refused-end: <seat> …" and the public log a `refused` event under THAT seat's name (it used to be the first
                seat's, or nothing at all for a refusal outside the engine, e.g. a page whose key is no longer this table's)

  first-env     TABLE_FIRST=<seat>:choose is on the table from the moment it comes up (GET /api/phase first_player), and a start that is
                not START (the 🎲 "Who goes first?" roll on /me, /table, /stage, `tablectl highroll`) is refused while it is set: it used to
                roll, so the game opened with the roll's winner and no play/draw question (Sam vs Fusion, Sam's turn first). The 1v1 case:
                a person chooses, the AI pilot (the autopilot) presses START

  first-mull    every person gets the opening-hand decision before the first turn, whoever chose and however fast: game 2 (TABLE_FIRST=
                Claude:choose, Claude the autopilot, Michael a person) began Claude's turn before Michael had kept. The autopilot chooser plays at
                once and keeps at once, pilot auto-begin is on, and the first turn still waits for the person's keep; a host-token `begin`
                (tablectl, an agent with the table's token) can't start it early either; the same when the person chooses (draw)

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 HF_HUB_OFFLINE=1 python3 table/tests/retro_1116_flow_test.py
    R1116F_ONLY="combat|first"   only the sections whose name contains one of these
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import json  # noqa: E402
import urllib.request  # noqa: E402
import combat_v6_test as V  # noqa: E402  (its Table: seats TestA and TestB on a free port; importing it runs nothing)

R, check = V.R, V.check
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
A, B = V.A, V.B


class Table(V.Table):
    def __init__(self, env=None, extra=()):
        super().__init__(extra=extra, env_extra=env or {})
        assert self.port not in LIVE_PORTS

    def log(self) -> str:
        try:
            return (self.dir / "log").read_text(errors="replace")
        except OSError:
            return ""


def stale_combat():
    t = Table()
    try:
        t.start()
        xs = t.onto(A, "Xindi Surveyors")
        t.fresh(B)
        t.fresh(A)
        c, d = t.act(A, "attack", assign={f"#{xs}": B})
        check(c == 200 and (t.phase().get("combat") or {}).get("attacks"), "(set-up) TestA attacks TestB", (c, d.get("error")))
        c, d = t.raw(B, "block", attacker=f"#{xs}")
        ph = t.phase()
        att = (ph.get("combat") or {}).get("attacks") or []
        check(c == 200 and att and att[0]["attacker"] == A and att[0]["stage"] == "done" and att[0]["damage_dealt"],
              "(set-up) no block: the damage is dealt, and TestA's own turn still shows its attack (stage done)", (c, d.get("error"), att))
        t.turn(B)
        t.next_to(B, "declare attackers")
        ph = t.phase()
        check(ph.get("player") == B and ph.get("step") == "declare attackers", "(set-up) TestB's turn, at its own declare-attackers step", (ph.get("player"), ph.get("step")))
        check((ph.get("combat") or {}).get("attacks") == [], "the public combat record is empty in TestB's turn: TestA's finished attack is not on it",
              (ph.get("combat") or {}).get("attacks"))
        st = t.state(B)
        check(((st.get("combat") or {}).get("attacks")) == [] and not (st.get("incoming") or []),
              "…nor on TestB's own page (its state's combat)", (st.get("combat") or {}).get("attacks"))

        print("  a refused End leaves a line, under the seat that pressed it")
        ev0 = t.events()[-1]["id"]
        c, d = t.call("POST", "/api/brain/end", {"seat": B, "text": "over"}, key="a-key-from-an-earlier-table")
        evs = [e for e in t.events(ev0) if e["id"] > ev0 and e["type"] == "refused" and e.get("action") == "end"]
        check(c == 403 and len(evs) == 1 and evs[0].get("seat") == B and evs[0].get("kind") == "http-403",
              "TestB's End sent with a key this table doesn't know (a page left from an earlier table): refused 403, and the log says so", (c, d, evs))
        check("refused-end: TestB pressed End: refused (http-403)" in t.log(), "…in the server log too", t.log()[-400:])
        ev1 = t.events()[-1]["id"]
        c, d = t.act(B, "end", text="over")
        ph = t.wait(lambda p: p.get("player") == A)
        check(c == 200 and ph.get("player") == A, "TestB's own End (its real key) ends its turn: TestA's turn", (c, d.get("error"), ph.get("player")))
        evs = [e for e in t.events(ev1) if e["id"] > ev1 and e["type"] == "refused"]
        check(not evs, "…and an End that went through leaves no refusal", evs)
        ev0 = t.events()[-1]["id"]
        c, d = t.raw(B, "end", text="over")
        evs = [e for e in t.events(ev0) if e["id"] > ev0 and e["type"] == "refused" and e.get("action") == "end"]
        check(c == 409 and len(evs) == 1 and evs[0].get("seat") == B and evs[0].get("kind") == "not-your-turn",
              "TestB presses End in TestA's turn: refused, and the public log names TestB (it used to name the table's first seat, TestA)", (c, evs))
        check("refused-end: TestB pressed End: refused (not-your-turn)" in t.log(), "…and the server log has the refused-end line", t.log()[-400:])
    finally:
        t.stop()


def as_autopilot(t, seat, action, **body):
    """A move from the seat's key as claude_autopilot.py sends it (X-Seat-Driver: autopilot)."""
    r = urllib.request.Request(t.b + f"/api/brain/{action}", method="POST", data=json.dumps({"seat": seat, **body}).encode(),
                               headers={"Content-Type": "application/json", "X-Seat-Key": t.keys[seat], "X-Seat-Driver": "autopilot"})
    try:
        with urllib.request.urlopen(r, timeout=30) as x:
            return x.status, json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def first_env():
    # Sam (a person, TestB) lost game 1 and chooses; Fusion (TestA, the autopilot) is the launcher's starter
    t = Table(env={"TABLE_FIRST": f"{B}:choose", "TABLE_FIRST_REASON": f"{B} lost game 1", "TABLE_HIGHROLL": "table", "TABLE_MULLIGAN": "on",
                   "TABLE_MULLIGAN_SECS": "0"})
    try:
        t.claim()
        t.call("POST", "/api/phase/windows", {"on": False, "by": "host"}, host=False)
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "autopilot"})
        fp = t.phase().get("first_player") or {}
        check(t.phase().get("player") is None and fp.get("seat") == B and fp.get("choose") and not fp.get("pending"),
              "the table comes up with TABLE_FIRST on it: /api/phase first_player names TestB, who chooses (not asked until START)", fp)
        c, d = t.call("POST", "/api/highroll/start", {"mode": "physical", "sides": 20, "by": B}, key=t.keys[B])
        hr = t.call("GET", "/api/highroll")[1]
        check(c == 409 and "no high roll this game" in str(d.get("error")) and not hr.get("mode") and (t.phase().get("first_player") or {}).get("seat") == B,
              "the 🎲 roll is refused while the launcher's pick stands, and says why; no roll starts", (c, d.get("error"), hr.get("mode")))
        c, d = t.call("POST", "/api/highroll/start", {"mode": "table", "sides": 20, "by": "host"})
        check(c == 409 and t.phase().get("player") is None, "…from the host's token too (tablectl highroll)", (c, d.get("error")))
        c, d = t.call("POST", "/api/phase/next", {"by": A, "key": t.keys[A]}, key=t.keys[A])   # the launcher's START, as the AI seat
        ph = t.phase()
        check(c == 202 and (ph.get("first_player") or {}).get("pending") and ph.get("player") is None,
              "START (pressed for the AI seat): TestB is asked to play or draw; no turn yet", (c, d.get("error"), ph.get("first_player")))
        c, d = t.raw(B, "playdraw", choice="play")
        ph = t.phase()
        check(c == 200 and (ph.get("mulligan") or {}).get("on") and (ph.get("mulligan") or {}).get("first") == B and ph.get("player") is None,
              "TestB plays first: the opening-hand step opens, TestB first", (c, d.get("error"), ph.get("mulligan")))
        for n in (A, B):
            t.raw(n, "keep")
        ph = t.wait(lambda p: p.get("player") == B)
        check(ph.get("player") == B and (t.call("GET", "/api/highroll")[1].get("mode") == "host"), "both kept: TestB's turn, decided by the pick, not a roll",
              (ph.get("player"), t.call("GET", "/api/highroll")[1].get("mode")))
    finally:
        t.stop()


def first_mull_one(chooser, choice, first):
    t = Table(env={"TABLE_FIRST": f"{chooser}:choose", "TABLE_HIGHROLL": "table", "TABLE_MULLIGAN": "on", "TABLE_MULLIGAN_SECS": "0"})
    other = B if first == A else A
    try:
        t.claim()
        t.call("POST", "/api/phase/windows", {"on": False, "by": "host"}, host=False)
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "autopilot"})       # TestA: the AI pilot (claude_autopilot); TestB a person
        c, d = as_autopilot(t, A, "say", text="good luck")                             # (the autopilot has been at its seat since the launch)
        c, d = t.call("POST", "/api/phase/next", {"by": A, "key": t.keys[A]}, key=t.keys[A])   # the launcher's START, for the AI seat
        if chooser == B:
            check(c == 202 and (t.phase().get("first_player") or {}).get("pending"), f"START: {B} (the person) is asked to play or draw", (c, d.get("error")))
            c, d = t.raw(B, "playdraw", choice=choice)
            check(c == 200, f"{B} answers {choice}", (c, d.get("error")))
        ph = t.phase()
        check((ph.get("mulligan") or {}).get("on") and (ph.get("mulligan") or {}).get("first") == first and ph.get("player") is None,
              f"{chooser} chose to {choice}: {first} goes first, and the opening-hand step is open with no turn yet", (ph.get("player"), ph.get("mulligan"), ph.get("first_player")))
        c, d = as_autopilot(t, A, "keep")
        check(c == 200, "the autopilot keeps at once", (c, d.get("error")))
        c, d = t.call("POST", "/api/brain/begin", {"seat": first})                     # a host-token begin (tablectl begin, an agent with the token)
        time.sleep(2.5)                                                                # (pilot auto-begin runs every second)
        ph = t.phase()
        check(c == 409 and "opening hands come first" in str(d.get("error")) and ph.get("player") is None and (ph.get("mulligan") or {}).get("waiting") == [B],
              f"the host's begin for {first} is refused, and the first turn waits for {B}'s keep (pilot auto-begin on)", (c, d.get("error"), ph.get("player"), ph.get("mulligan")))
        c, d = t.raw(first, "begin")
        check(c == 409 and t.phase().get("player") is None, f"…{first}'s own key can't begin it either", (c, d.get("error")))
        m = (t.state(B).get("mulligan") or {})
        check(m.get("open") and not m.get("kept") and m.get("can_mulligan"), f"{B}'s own page is offered keep or mulligan", m)
        c, d = t.raw(B, "mulligan")
        c2, d2 = t.raw(B, "keep", bottom=[t.state(B)["hand"][0]["name"]])
        check(c == 200 and c2 == 200, f"{B} mulligans once and keeps six", (c, d.get("error"), c2, d2.get("error")))
        ph = t.wait(lambda p: p.get("player") == first and p.get("begun"))
        check(ph.get("player") == first and ph.get("begun"), f"only now does {first}'s first turn begin", (ph.get("player"), ph.get("step")))
        check(len(t.state(B)["hand"]) == 6, f"{B} plays with the six kept", len(t.state(B)["hand"]))
    finally:
        t.stop()


def first_mull():
    print("  the autopilot chooses (and plays at once)")
    first_mull_one(A, "play", A)
    print("  the person chooses: draw")
    first_mull_one(B, "draw", A)


SECTIONS = [("stale-combat: the combat record and a refused End", stale_combat),
            ("first-env: TABLE_FIRST from the start, and no roll past it", first_env),
            ("first-mull: every person keeps or mulligans before the first turn", first_mull)]


def main():
    only = os.environ.get("R1116F_ONLY")
    for title, fn in SECTIONS:
        if only and not any(k.lower() in title.lower() for k in only.split("|")):
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    return 1 if R.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
