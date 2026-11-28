"""A person's BACK against an agent (retro 2026-11-28): there is nobody to ask, so it just happens; and it can reach the person's own step.

The person calls from "another device" (their seat key behind a forwarding header, as through the phone's tunnel), never as the laptop.
Tables of their own on free ports; the real rules autopilot runs as a process of its own.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_back_test.py
    R1128_ONLY="reach|mixed"   only the sections whose title names one of these
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_1125_flow_test as F  # noqa: E402  (its Table: TestA/TestB pilot seats + the real autopilot; importing it runs nothing)
import combat_v6_test as V  # noqa: E402

R, check = F.R, F.check
A, B = F.A, F.B                                        # A: the agent's seat; B: a person
END = F.END


def back(t, seat=B):
    return t.call("POST", "/api/phase/back", {"by": seat}, key=t.keys[seat])


def where(ph):
    return (ph.get("player"), ph.get("step"))


def request_open(t):
    return t.phase().get("back_request")


def just_happens(t, label, seat=B):
    c, d = back(t, seat)
    check(c == 200 and d.get("rewound") and not request_open(t), f"{label}: BACK happens at once, nobody is asked",
          (c, d.get("error"), d.get("back_request"), where(d)))
    return c, d


def asks(t, label, seat, other):
    before = where(t.phase())
    c, d = back(t, seat)
    req = d.get("back_request") or {}
    check(c == 202 and other in (req.get("confirm_by") or []) and where(t.phase()) == before,
          f"{label}: BACK is only asked for; {other} has to confirm", (c, d.get("error"), req, before, where(t.phase())))
    return c, d


def versus_autopilot():
    t = F.Table(env={"TABLE_AI_PASS_SECS": "2", "TABLE_STALL_SECS": "60"})
    try:
        t.start()
        t.autopilot(grace="3")
        ok, ph = t.until(F.main1(B), 90, passer=B)
        check(ok, "(set-up) the autopilot plays TestA's turn: the person's main 1", (where(ph), t.bot_log()[-600:]))
        time.sleep(1.5)
        c, d = just_happens(t, "across the turn boundary")
        check(where(d) == (A, END), "…onto the autopilot's end step", where(d))
        ok, ph = t.holds(F.waits_for(A, END, B), 5.0)
        check(ok, "…where the person has a Pass of their own (nothing passes for them, longer than the autopilot's wait)", (where(ph), ph.get("passes")))
        c, d = t.pass_for(B)
        ok2, ph = t.until(F.main1(B), 25)
        check(c == 200 and ok2, "after their Pass the autopilot ends its turn again: no stall", (c, where(ph), ph.get("passes"), t.bot_log()[-900:]))
        # same turn, after the person's own action
        c, d = t.raw(B, "say", text="a slip")
        ok, ph = t.until(F.at(B, "main 1"), 3)
        c, d = just_happens(t, "in the person's own turn, after their own line")
        # after the agent has acted: into its turn
        ok, ph = t.until(F.main1(B), 25, passer=B)
        t.raw(B, "end", text="over")
        ok, ph = t.until(lambda p: p.get("player") == A and p.get("begun") and p.get("index", 0) >= 3, 30, passer=B)
        check(ok, "(set-up) the autopilot's turn is under way", where(ph))
        time.sleep(5.0)                                # past its wait: it has played what it plays
        just_happens(t, "in the agent's turn, after the agent has acted")
    finally:
        t.stop()


def reach_own_step(gap):
    """From the agent's turn back to the person's own attack step, one BACK every `gap` seconds, with the autopilot replaying in between."""
    t = F.Table(env={"TABLE_AI_PASS_SECS": "2", "TABLE_STALL_SECS": "60"})
    try:
        t.start()
        creature = t.onto(B, "Mugato")                 # (before any point the test goes back to)
        t.autopilot(grace="1")
        ok, ph = t.until(F.main1(B), 90, passer=B)
        check(ok, "(set-up) the person's main 1", (where(ph), t.bot_log()[-600:]))
        c, d = t.act(B, "attack", assign={f"#{creature}": A})
        ok, ph = t.until(lambda p: p.get("player") == B and p.get("step") in ("declare attackers", "declare blockers", "combat damage"), 10)
        check(c == 200 and ok, "(set-up) the person attacks", (c, d.get("error"), where(ph)))
        t.until(lambda p: (p.get("combat") or {}).get("attacks", [{}])[0].get("stage") in (None, "window", "done"), 10)
        for _ in range(30):                            # on through the turn, then into the agent's
            if t.phase().get("player") == A:
                break
            t.raw(B, "end", text="over")
            t.until(lambda p: p.get("player") == A, 1.5)
        ok, ph = t.until(lambda p: p.get("player") == A and p.get("begun") and p.get("index", 0) >= 3, 30, passer=B)
        check(ok, "(set-up) the autopilot's turn is under way", where(ph))
        time.sleep(gap)
        seen, reached = [], None
        for _ in range(14):
            c, d = back(t)
            seen.append((c, d.get("player"), d.get("step"), (d.get("error") or "")[:80]))
            if c == 200 and d.get("player") == B and d.get("step") in ("main 1", "beginning of combat"):
                reached = where(d)
                break
            if c != 200:
                break
            time.sleep(gap)
        check(reached, f"BACK every {gap:g} s reaches the person's own turn before the attack was declared", (seen, t.bot_log()[-700:]))
        if not reached:
            return
        ok, ph = t.holds(F.at(*reached), 6.0)
        check(ok, "…and the table stays there for them", (where(ph), t.bot_log()[-500:]))
        c, d = t.act(B, "attack", assign={f"#{creature}": A})
        check(c == 200, "…and they can declare their attack again", (c, d.get("error")))
    finally:
        t.stop()


def model_seat():
    t = F.Table(env={"TABLE_STALL_SECS": "60"})
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "model", "label": "a test model"})
        t.act(A, "end", text="over")
        ok, ph = t.until(F.main1(B), 30, passer=B)
        check(ok, "(set-up) the person's main 1", where(ph))
        just_happens(t, "against a model seat")
        asks(t, "the model's own BACK against a person", A, B)
    finally:
        t.stop()


def people_still_asked():
    t = F.Table()
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "person"})
        t.act(A, "end", text="over")
        ok, ph = t.until(F.main1(B), 30, passer=B)
        check(ok, "(set-up) the person's main 1", where(ph))
        asks(t, "two people", B, A)
        c, d = t.call("POST", "/api/phase/back/confirm", {"by": A}, key=t.keys[A])
        check(c == 200 and d.get("rewound"), "…and their yes does it", (c, d.get("error")))
        # the autopilot STANDING IN for a person: the seat is still that person's
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "autopilot", "stand_in": True})
        asks(t, "the autopilot standing in for a person", B, A)
    finally:
        t.stop()
    t = F.Table()                                      # a seat that changes hands: who plays it now decides
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "model", "label": "a test model"})
        t.act(A, "end", text="over")
        t.until(F.main1(B), 30, passer=B)
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "person"})
        asks(t, "a seat handed from a model to a person", B, A)
    finally:
        t.stop()


def mixed_table():
    """A person, an agent and a second person (real cards): the other person's consent stays."""
    t = Mixed()
    try:
        sam = t.call("POST", "/api/seat/claim", {"name": "Sam"}, key="dev-Sam")[1].get("key", "")
        t.call("POST", "/api/autopass", {"by": "Sam", "mode": "others", "key": sam}, key=sam)
        t.start()
        t.keys["Sam"] = sam
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "model", "label": "a test model"})
        t.act(A, "end", text="over")
        ok, ph = t.until(F.main1(B), 30, passer=B)
        check(ok, "(set-up) the person's main 1", where(ph))
        asks(t, "another person at the table beside the agent", B, "Sam")
    finally:
        t.stop()


def person_keyed(t, who, other):
    """`who` is a person at their own device; `other` is declared a model. who's BACK, with no force and no host."""
    t.call("POST", "/api/seat/played-by", {"seat": other, "kind": "model", "label": "a test model"})
    return t.call("POST", "/api/phase/back", {"by": who}, key=t.keys[who])


def response_window():
    """A spell held for the agent's answer, in the person's own turn."""
    import retro_1128_respond_test as S
    t = S.setup()
    try:
        t.onto(S.C, "Mugato")
        t.hand(S.C, "Shields Up!")
        t.hand(S.M, S.KILL)                            # (every host set-up before the point BACK goes to)
        t.turn(S.M)
        S.raw(t, S.M, "cast", name=S.KILL, targets=[S.at(t, S.C, "Mugato")])
        check(S.held(t), "(set-up) the spell is held for the agent's response", S.says(t)[-3:])
        t.call("POST", "/api/seat/played-by", {"seat": S.M, "kind": "person"})
        c, d = person_keyed(t, S.M, S.C)
        check(c != 202 and not t.call("GET", "/api/phase")[1].get("back_request"), "response window open: nobody is asked", (c, d.get("error")))
        check(c == 200 and S.held(t) is None and any(x == S.KILL for x in [h["name"] for h in t.state(S.M)["hand"]]),
              "…it goes back: the window is gone and the spell is in the person's hand again", (c, d.get("error"), S.held(t)))
    finally:
        t.stop()


def damage_order():
    """The person's own damage-assignment order is open."""
    import retro_1123_damage_order_test as D
    t = D.R.Table()
    try:
        t.start()
        D.stage(t)
        t.act(D.M, "damage")
        check(len(D.pending(t, D.M)) == 1, "(set-up) the person owes the damage order", D.pending(t, D.M))
        t.call("POST", "/api/seat/played-by", {"seat": D.M, "kind": "person"})
        c, d = person_keyed(t, D.M, D.C)
        ph = t.call("GET", "/api/phase")[1]
        check(c == 200 and not ph.get("back_request"), "damage order open: BACK happens at once", (c, d.get("error"), where(ph)))
        att = (ph.get("combat") or {}).get("attacks") or []
        check(bool(D.pending(t, D.M)) == bool(att and att[0]["stage"] == "order"), "…no question left over without its combat", (D.pending(t, D.M), att))
    finally:
        t.stop()


def after_reset():
    t = F.Table()
    try:
        t.start()
        t.call("POST", "/api/reset", {})
        c, d = person_keyed(t, B, A)
        check(c == 409 and not d.get("back_request"), "after a reset for the next game: refused (nothing to go back to), nobody is asked", (c, d.get("error")))
    finally:
        t.stop()


def engine_seat():
    """The table's own engine seat (not a pilot): unchanged. Nobody is asked; its moves are never undone."""
    import rewind_test as W
    t = W.T(extra=["--ai", "Robo|", "--ai-deck", R.DECK_CLAUDE, "--order", "Michael,Robo,Claude"])
    try:
        M, C = W.M, W.C
        t.keys = {n: t.call("POST", "/api/seat/claim", {"name": n}, key="dev-" + n)[1].get("key", "") for n in (C, M)}
        t.call("POST", "/api/phase/windows", {"on": False, "by": "host"}, host=False)
        t.call("POST", "/api/seat/played-by", {"seat": M, "kind": "model", "label": "a test model"})
        t.call("POST", "/api/phase/next", {"by": M, "key": t.keys[M]}, key=t.keys[M])
        t.wait(lambda p: p.get("player") == M and p.get("begun") and p.get("step") == "main 1")
        W.pump_act(t, M, "end", text="over")
        t.wait(lambda p: p.get("player") == "Robo")
        for a, kw in (("begin", {}), ("say", {"text": "Nothing this turn."}), ("end", {"text": "Done."})):
            t.call("POST", f"/api/brain/{a}", {"seat": "Robo", **kw})
        t.wait(lambda p: p.get("player") == C and p.get("begun") and p.get("step") == "main 1")
        seen = []
        for _ in range(8):
            c, d = t.call("POST", "/api/phase/back", {"by": C}, key=t.keys[C])
            seen.append((c, d.get("player"), d.get("step"), d.get("error")))
            if c != 200:
                break
        check(seen[-1][0] == 409 and "bot" in str(seen[-1][3]) and all(x[0] != 202 for x in seen),
              "a person beside a model seat and an engine seat: never asked; stops at the engine seat's moves and says why", seen)
    finally:
        t.stop()


class Mixed(F.Table):
    """F.Table with a third, real-card person."""

    def __init__(self):
        self.bot, self.tmp = None, Path(tempfile.mkdtemp(prefix="flow-", dir=R.TMP))
        V.Table.__init__(self, extra=("--human", "Sam|", "--order", f"{A},{B},Sam"))


SECTIONS = [("autopilot: a person's BACK against the autopilot", versus_autopilot),
            ("reach-fast: back to the person's own step, quick presses", lambda: reach_own_step(0.3)),
            ("reach-slow: back to the person's own step, the autopilot replaying between presses", lambda: reach_own_step(4.0)),
            ("model: a model seat", model_seat),
            ("people: another person's yes is still needed", people_still_asked),
            ("mixed: a second person beside an agent", mixed_table),
            ("window: during a response window", response_window),
            ("damage: during the damage-assignment order", damage_order),
            ("reset: after the next-game reset", after_reset),
            ("engine: the table's own engine seat", engine_seat)]


def main():
    only = os.environ.get("R1128_ONLY")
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
