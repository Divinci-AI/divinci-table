"""Game retro 2026-11-16, the flow of a game (Star Trek set, 1v1 pilot seats). Each section on a table of its own on a free port (never a live
game's: 8800, 8801, 8820, 8830, 8883 are refused), through the route a player uses (the seat's own key); set-up uses the host token.

  stale-combat  a finished attack does not stay on the public combat record into the next player's turn (Michael's attack, stage "done",
                was still attacks[0] while Sam sat at his own declare-attackers step), and an End the table refuses always leaves a line: the
                server log says "refused-end: <seat> …" and the public log a `refused` event under THAT seat's name (it used to be the first
                seat's, or nothing at all for a refusal outside the engine, e.g. a page whose key is no longer this table's)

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


SECTIONS = [("stale-combat: the combat record and a refused End", stale_combat)]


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
