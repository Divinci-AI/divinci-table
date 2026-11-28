"""Game retro 2026-11-28: the damage-assignment order for an attacker made of REAL cards.

A person playing physical cards declares an attack from their phone; the table owns the blockers and dealt the damage among them itself, in the
order the blocks were declared. Now the attacking person is asked on their page (/api/phase `damage_orders`, POST /api/damage-order), only
when the order can change something, with the same timeout fallback, and the game is never blocked for good. Nobody's real life total moves.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_realorder_test.py
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_1123_damage_order_test as O  # noqa: E402  (the table set-up; it keeps off the live ports)

R, check, said = O.R, O.check, O.said
M, C, S = "Michael", "Claude", "Sam"


def table(secs=None):
    old = os.environ.get("TABLE_DAMAGE_ORDER_SECS")
    if secs:
        os.environ["TABLE_DAMAGE_ORDER_SECS"] = str(secs)
    try:
        t = R.Table(extra=["--human", "Sam|", "--order", f"{C},{M},{S}", "--human-pass-secs", "0.2"])
        t.start()
    finally:
        if secs:
            os.environ.pop("TABLE_DAMAGE_ORDER_SECS") if old is None else os.environ.__setitem__("TABLE_DAMAGE_ORDER_SECS", old)
    t.keys[S] = t.call("POST", "/api/seat/claim", {"name": S}, key="dev-Sam")[1].get("key", "")
    return t


def blockers_in(t, names=("Astute Terraformer", "Cybernetic Specialist")):
    ids = [t.onto(C, n) for n in names]
    t.act(C, "surveil", graveyard=[])                  # the Specialist's enters-surveil, settled
    return ids


def attack(t, attacks):
    return t.call("POST", "/api/declare/attack", {"by": S, "key": t.keys[S], "attacks": attacks}, key=t.keys[S])


def block(t, attacker, ids):
    return t.call("POST", "/api/brain/block", {"seat": C, "attacker": attacker, "blockers": [f"#{i}" for i in ids]}, key=t.keys[C])


def orders(t):
    return t.call("GET", "/api/phase")[1].get("damage_orders") or []


def choose(t, o, pick, by=S, who=S):
    return t.call("POST", "/api/damage-order", {"by": by, "id": o["id"], "pick": pick}, key=t.keys[who])


def life(t):
    return t.call("GET", "/api/life")[1]


def person():
    t = table()
    try:
        astu, cyb = blockers_in(t)                     # 2/2 and 2/1: 2 power cannot deal lethal to both (1 + 2)
        life0, ev = life(t), len(t.events(0))
        c, d = attack(t, [{"attacker": "Grizzly Bears", "target": C, "power": 2}])
        c, d = block(t, "Grizzly Bears", [astu, cyb])
        check(c == 200, "the real Grizzly Bears is double-blocked", (c, d))
        o = orders(t)
        check(len(o) == 1 and o[0]["by"] == S and o[0]["attacker"] == "Grizzly Bears" and o[0]["power"] == 2, "Sam owes the order", o)
        check([b["name"] for b in o[0]["blockers"]] == ["Cybernetic Specialist", "Astute Terraformer"] and o[0]["picked"] == [],
              "the blockers, the table's own order first", o)
        check(t.perm(C, "Cybernetic Specialist") and t.perm(C, "Astute Terraformer")["damage"] == 0, "no damage yet", t.state(C)["permanents"])
        c, d = t.call("POST", "/api/brain/cast", {"seat": C, "name": "Energize"}, key=t.keys[C])
        check(c == 409 and "assigning combat damage" in str(d.get("error")), "nobody acts while damage is being assigned", (c, d))
        c, d = choose(t, o[0], astu, who=C)
        check(c == 403 and orders(t), "another seat's key cannot answer for Sam", (c, d))
        c, d = choose(t, o[0], 424242)
        check(c == 400 and orders(t), "a creature that isn't blocking is refused", (c, d))
        c, d = choose(t, o[0], astu)                   # Astute first: both points go there, the Specialist lives
        check(c == 200 and not orders(t), "the one pick of two blockers", (c, d, orders(t)))
        a, s = t.perm(C, "Astute Terraformer"), t.perm(C, "Cybernetic Specialist")
        check(a is None and s and s["damage"] == 0, "all the damage on the one Sam chose: it dies, the other is untouched", (a, s))
        text = said(t, ev)
        check("damage order: Astute Terraformer, then Cybernetic Specialist." in text and "Astute Terraformer dies." in text, "said", text[-700:])
        check(life(t) == life0, "no life total moved", (life0, life(t)))
        c, d = choose(t, o[0], cyb)
        check(c == 409, "a second answer finds nothing open", (c, d))
    finally:
        t.stop()


def no_question():
    t = table()
    try:
        astu, cyb = blockers_in(t)
        ev = len(t.events(0))
        attack(t, [{"attacker": "Hill Giant", "target": C, "power": 3}])
        block(t, "Hill Giant", [astu, cyb])
        check(not orders(t) and t.perm(C, "Astute Terraformer") is None and t.perm(C, "Cybernetic Specialist") is None,
              "3 power, lethal on both: no question, both die at once", (orders(t), t.state(C)["permanents"]))
        text = said(t, ev)
        check("Cybernetic Specialist dies." in text and "damage order" not in text, "the summary, no order line", text[-600:])
    finally:
        t.stop()


def trample_three_restart():
    t = table()
    t2 = None
    try:
        ids = blockers_in(t, ("Astute Terraformer", "Cybernetic Specialist", "Tal Shiar Operative"))
        lt = life(t)
        attack(t, [{"attacker": "Craw Wurm", "target": C, "power": 4, "trample": True}, {"attacker": "Eager Cadet", "target": C, "power": 1}])
        block(t, "Craw Wurm", ids)
        check(not orders(t), "not asked while another attacker still waits for its block", orders(t))
        block(t, "Eager Cadet", [])
        o = orders(t)
        check(len(o) == 1 and o[0]["trample"] and len(o[0]["blockers"]) == 3 and life(t) == lt, "asked; nothing dealt yet", (o, life(t)))
        c, d = choose(t, o[0], ids[0])
        o = orders(t)
        check(c == 200 and o and o[0]["picked"] == [ids[0]], "the 1st pick is in; the 2nd is asked", (c, d, o))
        c, d = choose(t, o[0], ids[0])
        check(c == 400, "the same blocker twice is refused", (c, d))
        t.stop()
        snap = next((t.dir / "r").rglob("snapshot.pkl"))
        t2 = R.Table(extra=["--human", "Sam|", "--order", f"{C},{M},{S}", "--restore", str(snap)])
        t2.keys = t.keys
        o = orders(t2)
        check(len(o) == 1 and o[0]["picked"] == [ids[0]], "restored: still open, half answered", o)
        ev = len(t2.events(0))
        c, d = choose(t2, o[0], ids[2])
        check(c == 200 and not orders(t2), "the 2nd pick finishes it", (c, d, orders(t2)))
        text = said(t2, ev)
        check("damage order: Astute Terraformer, then Tal Shiar Operative, then Cybernetic Specialist." in text, "in the chosen order", text[-800:])
        check(t2.perm(C, "Astute Terraformer") is None and t2.perm(C, "Tal Shiar Operative") is None and t2.perm(C, "Cybernetic Specialist") is not None,
              "2 + 2 kill the first two; the third gets nothing", t2.state(C)["permanents"])
        check(life(t2)[C] == lt[C] - 1 and life(t2)[S] == lt[S], "the unblocked attacker hits as before; Sam's life is Sam's", (lt, life(t2)))
    finally:
        t.stop()
        if t2:
            t2.stop()


def never_blocks():
    t = table(secs=3)
    try:
        astu, cyb = blockers_in(t)
        life0, ev = life(t), len(t.events(0))
        attack(t, [{"attacker": "Grizzly Bears", "target": C, "power": 2}])
        block(t, "Grizzly Bears", [astu, cyb])
        check(orders(t), "asked", orders(t))
        end = time.time() + 20
        while orders(t) and time.time() < end:
            time.sleep(0.5)
        text = said(t, ev)
        check(not orders(t) and t.perm(C, "Cybernetic Specialist") is None and t.perm(C, "Astute Terraformer")["damage"] == 1
              and "no order was chosen in 3 s" in text, "no answer: the table orders it and deals the damage", (orders(t), text[-600:]))
        check(life(t) == life0, "no life total moved", (life0, life(t)))
    finally:
        t.stop()
    t = table()
    try:
        astu, cyb = blockers_in(t)
        attack(t, [{"attacker": "Grizzly Bears", "target": C, "power": 2}])
        block(t, "Grizzly Bears", [astu, cyb])
        check(orders(t), "asked", orders(t))
        t.call("POST", "/api/brain/manual", {"seat": C, "op": "move", "ref": f"#{cyb}", "to": "graveyard"}, key=t.keys[C])
        end = time.time() + 20
        while orders(t) and time.time() < end:
            time.sleep(0.5)
        a = t.perm(C, "Astute Terraformer")
        check(not orders(t) and a is None, "a blocker leaves: the question is taken back and the damage is dealt", (orders(t), a))
    finally:
        t.stop()


SECTIONS = [("table: the person attacking with real cards is asked, and their order is followed", person),
            ("table: no question when the order can't matter", no_question),
            ("table: trample, three blockers, two attackers, a restart with the question open", trample_three_restart),
            ("table: the question never blocks for good", never_blocks)]

if __name__ == "__main__":
    only = os.environ.get("R1128_ONLY")
    for title, fn in SECTIONS:
        if only and not any(k.lower() in title.lower() for k in only.split("|")):
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    shutil.rmtree(R.TMP, ignore_errors=True)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
