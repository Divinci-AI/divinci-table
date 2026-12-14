"""Retro 2026-12-13: U.S.S. Excelsior, Cutting Edge ("When U.S.S. Excelsior enters, destroy target tapped creature an opponent controls.") was cast in a live
1v1 game and the table only logged "By hand: … entered: destroy target tapped creature an opponent controls": no shape knew "target TAPPED creature", so
the caster was never asked. Now the caster (a person's page or a bot: both are --pilot seats) is asked, as for every other aimed enters trigger.

  A  a real table: asked; only opponents' TAPPED creatures are offered (never an untapped one, one of mine, or a ward I can't pay); the pick is destroyed
  B  a real table with nothing tapped: nothing happens, the log says "no legal target", never "By hand"
  C  the engine: indestructible survives; untapped again before it resolves: nothing happens
  D  the card report no longer lists it as something for a person to finish
  E  a real table: hexproof can't be aimed at; a ward is paid; a target named at the cast (the autopilot's way) is used

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1213_excelsior_test.py
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import card_coverage  # noqa: E402
import player  # noqa: E402

SHIP, PATROL, INCORP, HORTA, WHALES = "U.S.S. Excelsior, Cutting Edge", "Planetary Patrol", "Antagonist Incorporator", "Horta", "Humpback Whales"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({SHIP: 6, PATROL: 6, INCORP: 6, HORTA: 6, WHALES: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1213"), R.deck_file("Claude-1213")
check, CARDS = R.check, R.CARDS
M, C = "Michael", "Claude"


def said(t, ev0):
    return " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") in ("say", "table-note"))


def cast_ship(t):
    t.lands(M, 4)
    t.hand(M, SHIP)
    ev0 = len(t.events(0))
    c, d = t.act(M, "cast", name=SHIP)
    return ev0, c, d


def a_table():
    t = R.Table()
    try:
        t.start()
        tapped = t.onto(C, PATROL, tapped=True)
        horta = t.onto(C, HORTA, tapped=True)
        loose = t.onto(C, INCORP)
        whales = t.onto(C, WHALES, tapped=True)                # ward {2}: the four lands are spent on the ship, so it can't be paid
        mine = t.onto(M, PATROL, tapped=True)
        ev0, c, d = cast_ship(t)
        pend = t.state(M).get("pending_choices") or []
        check(c == 200 and len(pend) == 1 and pend[0]["source"] == SHIP, "Michael casts Excelsior: he is asked what to destroy", (c, d, pend))
        refs = sorted(o.get("ref") for o in pend[0]["slot"]["options"])
        check(refs == sorted([f"#{tapped}", f"#{horta}"]), "only Claude's tapped creatures that may be aimed at are offered", pend[0]["slot"]["options"])
        check(not (t.state(C).get("pending_choices") or []), "Claude is asked nothing")
        legal = [a for a in t.legal(M).get("actions", []) if a["action"] == "choose"]
        check({a["body"]["target"].get("ref") for a in legal} >= set(refs), "an AI seat's legal list offers the same targets", legal)
        for bad, why in ((loose, "an untapped creature"), (mine, "my own tapped creature"), (whales, "a ward I can't pay")):
            at = M if bad == mine else C
            c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": pend[0]["id"], "target": {"at": at, "ref": f"#{bad}"}}, key=t.keys[M])
            check(c >= 400, f"naming {why} is refused", (c, d))
        c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": pend[0]["id"], "target": {"at": C, "ref": f"#{horta}"}}, key=t.keys[M])
        check(c == 200 and t.perm(C, HORTA) is None and t.perm(C, PATROL) is not None and t.perm(C, INCORP) is not None, "the one named is destroyed, no other", (c, d))
        text = said(t, ev0)
        check(f"{HORTA} is destroyed." in text and "By hand" not in text, "the log says so, and nothing is left By hand", text[-600:])
    finally:
        t.stop()


def b_table_none():
    t = R.Table()
    try:
        t.start()
        t.onto(C, PATROL)                                       # untapped
        t.onto(M, PATROL, tapped=True)                          # mine
        ev0, c, d = cast_ship(t)
        text = said(t, ev0)
        check(c == 200 and t.perm(M, SHIP) is not None and not (t.state(M).get("pending_choices") or []), "nothing tapped across the table: the ship enters, no question", (c, d))
        check(f"{SHIP}: no legal target." in text and "By hand" not in text, "the log says there is no legal target", text[-600:])
        check(t.perm(C, PATROL) is not None and t.perm(M, PATROL) is not None, "nothing is destroyed")
    finally:
        t.stop()


def c_engine():
    def seat(n, seed):
        v = player.VirtualPlayer(R.DECK_MICHAEL, n, seed=seed)
        v.hand.clear()
        v.__dict__["asks"] = True
        return v

    me, them = seat(M, 1), seat(C, 2)
    player.OPPONENTS[0] = lambda who: [v for v in (me, them) if v.name != who]
    slot = player.card_slots(dict(CARDS[SHIP]))[0]
    check(slot["side"] == "opp" and slot.get("tapped") and slot.get("hostile") and slot["kinds"] == ["Creature"], "the slot: an opponent's tapped creature", slot)
    ship = player.Perm(dict(CARDS[SHIP]), sick=False)
    me.battlefield.append(ship)
    said_ = me.enter_effects(ship, lambda *a: None)
    check(len(me.__dict__.get("pending_choices") or []) == 1 and not me.todo, "entering by any route asks, with nothing on the to-do list", (said_, me.todo))
    text = me.__dict__["pending_choices"][0]["text"]

    def answer(victim):
        item = {"id": 99, "kind": "effect", "source": SHIP, "source_id": ship.id, "text": text}
        return " ".join(me.resolve_choice(item, [{"perm": victim, "owner": them}]))

    tough = player.Perm(dict(CARDS[PATROL]), sick=False, tapped=True, temp_kw=("Indestructible",))
    them.battlefield.append(tough)
    out = answer(tough)
    check(tough in them.battlefield and "is indestructible" in out, "an indestructible creature survives, and the log says why", out)
    woke = player.Perm(dict(CARDS[PATROL]), sick=False, tapped=False)
    them.battlefield.append(woke)
    out = answer(woke)
    check(woke in them.battlefield and "isn't tapped" in out, "untapped again before it resolves: nothing happens", out)


def e_table_hexproof_ward_and_named_at_cast():
    t = R.Table()
    try:
        t.start()
        hexed = t.onto(C, PATROL, tapped=True)
        whales = t.onto(C, WHALES, tapped=True)
        t.turn(C, fresh=True)                                   # Claude's turn: he grants hexproof (it lasts until the turn ends)
        t.turn(M, fresh=True)
        t.lands(M, 6)                                           # four for the ship, two for the ward
        t.hand(M, SHIP)
        for p in (hexed, whales):
            c, d = t.call("POST", "/api/brain/tap", {"seat": C, "ref": f"#{p}"}, key=t.keys[C])
        c, d = t.call("POST", "/api/brain/grant", {"seat": C, "ref": f"#{hexed}", "keyword": "hexproof"})     # the host's hand
        both = {p["id"]: p["tapped"] for p in t.state(C)["permanents"]}
        check(c == 200 and both.get(hexed) and both.get(whales), "set-up: both of Claude's creatures are tapped, one has hexproof", (c, d, both))
        c, d = t.act(M, "cast", name=SHIP, targets=[{"at": C, "ref": f"#{hexed}"}])
        check(c == 400 and "hexproof" in str(d.get("error")) and t.perm(M, SHIP) is None, "a cast aimed at a hexproof creature is refused, nothing paid", (c, d))
        c, d = t.act(M, "cast", name=SHIP, targets=[{"at": C, "ref": f"#{whales}"}])     # the way the autopilot casts: target named with the spell
        check(c == 200 and t.perm(C, WHALES) is None and t.perm(C, PATROL) is not None and not (t.state(M).get("pending_choices") or []),
              "named with the cast, ward {2} paid: destroyed, no second question", (c, d))
        check(all(p["tapped"] for p in t.state(M)["permanents"] if p["name"] == "Plains"), "all six lands are spent: four and the ward", t.state(M)["permanents"])
    finally:
        t.stop()


def d_report():
    check(not card_coverage.by_hand_lines(dict(CARDS[SHIP])) and [s for _, _, s in card_coverage.card_lines(dict(CARDS[SHIP]))][0] == "handled",
          "the card report: the enters trigger is handled", card_coverage.card_lines(dict(CARDS[SHIP])))


SECTIONS = [("A a real table: asked, and the named creature is destroyed", a_table),
            ("B a real table: no legal target", b_table_none),
            ("C the engine: indestructible, untapped again", c_engine),
            ("D the card report", d_report),
            ("E a real table: hexproof, ward paid, the target named at the cast", e_table_hexproof_ward_and_named_at_cast)]

if __name__ == "__main__":
    for title, fn in SECTIONS:
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
