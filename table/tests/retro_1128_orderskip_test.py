"""Game retro 2026-11-28: ask for the damage-assignment order only when it can change what happens.

Seen at a table: a 5-power attacker blocked by two 1/1s was still asked which to damage first, though both die in any order. The order matters
when the attacker cannot deal lethal damage to every blocker, and in the cases where it can but the order still shows: a double striker that
needs both steps (who dies in the first step decides who hits back), protection / prevention, and abilities that hear damage. In doubt: ask.

The predicate first (checked against the engine itself, every order of every duel), then a real table on a free port.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_orderskip_test.py
"""
from __future__ import annotations

import itertools
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_1123_damage_order_test as O  # noqa: E402  (the engine duel and the table set-up; it keeps off the live ports)
import ai_turn  # noqa: E402
import player  # noqa: E402

R, check, bc, duel = O.R, O.check, O.bc, O.duel
M, C, TARG = O.M, O.C, O.TARG


def matters(Dv, A_, a_, blk, power=None):
    return ai_turn.combat_order_matters(Dv, blk, A_.stats(a_)[0] if power is None else power, atk=a_, atk_owner=A_)


def outcomes(blockers, ap, at, atk_kws=(), trample=False, marked=()):
    """What the ENGINE does under every order: the set of distinct results (who is left and how hurt, the attacker, the life totals)."""
    seen = set()
    for perm in itertools.permutations(range(len(blockers))):
        A_, Dv, a_, blk = duel(blockers, ap=ap, at=at, atk_kws=atk_kws, trample=trample)
        for i, n in marked:
            blk[i].damage = n
        r = O.hit(Dv, a_, A_, blk, int(ap), order=[blk[i].id for i in perm], trample=trample)
        seen.add((tuple(b in Dv.battlefield for b in blk), r["attacker_died"] is not None, r["through"], r["attacker_lifelink"], Dv.life,
                  tuple(sorted(x for x in r["said"] if x.endswith(" dies.") and " deals " not in x))))
    return seen


def case(label, want, blockers, ap="5", at="5", atk_kws=(), trample=False, marked=()):
    A_, Dv, a_, blk = duel(blockers, ap=ap, at=at, atk_kws=atk_kws, trample=trample)
    for i, n in marked:
        blk[i].damage = n
    got = matters(Dv, A_, a_, blk)
    check(got is want, f"{label}: {'asked' if want else 'not asked'}", got)
    if not want:                                       # a skipped question is only right if no order could have changed anything
        res = outcomes(blockers, ap, at, atk_kws, trample, marked)
        check(len(res) == 1, f"…and the engine gives one result under every order ({label})", res)


def predicate():
    one = [bc("Ensign A", 1, 1), bc("Ensign B", 1, 1)]
    mix = [bc("Specialist", 2, 1), bc("Wall", 2, 7)]
    case("the case seen: 5 power into two 1/1s", False, one)
    case("exactly lethal on both (1 + 4)", False, [bc("a", 2, 1), bc("b", 2, 4)])
    case("one short of lethal on both (1 + 5)", True, [bc("a", 2, 1), bc("b", 2, 5)])
    case("damage already marked counts (7 toughness, 3 marked: 1 + 4)", False, mix, marked=((1, 3),))
    case("…and 2 marked is one short", True, mix, marked=((1, 2),))
    case("deathtouch: 1 each is lethal", False, [bc("a", 0, 9), bc("b", 0, 9)], ap="2", atk_kws=("Deathtouch",))
    case("deathtouch, three blockers and 2 power", True, [bc("a", 0, 9), bc("b", 0, 9), bc("c", 0, 9)], ap="2", atk_kws=("Deathtouch",))
    case("trample with lethal on all: the same excess either way", False, one, atk_kws=("Trample",), trample=True)
    case("trample without it", True, mix, atk_kws=("Trample",), trample=True)
    case("trample and deathtouch", False, mix, atk_kws=("Trample", "Deathtouch"), trample=True)
    case("an indestructible blocker, lethal assigned to both", False, [bc("a", 1, 1, kws=("Indestructible",)), bc("b", 1, 1)])
    case("an indestructible blocker, not enough for both", True, [bc("a", 1, 4, kws=("Indestructible",)), bc("b", 1, 4)])
    case("lifelink on the attacker with lethal on all", False, one, atk_kws=("Lifelink",))
    case("blockers' first strike that leaves the attacker standing", False, [bc("a", 1, 1, kws=("First strike",)), bc("b", 1, 1)])
    case("blockers' first strike that kills the attacker first: it deals nothing in any order", False,
         [bc("a", 3, 9, kws=("First strike",)), bc("b", 3, 9, kws=("First strike",))])
    case("…not when the attacker has first strike too", True, [bc("a", 3, 9, kws=("First strike",)), bc("b", 3, 9)], atk_kws=("First strike",))
    case("first-strike attacker, lethal on all in its step", False, one, atk_kws=("First strike",))
    case("double strike, lethal on all in the first step", False, one, atk_kws=("Double strike",))
    case("double strike that needs both steps (who dies first decides who hits back)", True, [bc("a", 4, 5), bc("b", 1, 1)], ap="3", at="3",
         atk_kws=("Double strike",))
    A_, Dv, a_, blk = duel([bc("a", 4, 5), bc("b", 1, 1)], ap="3", at="5", atk_kws=("Double strike",))
    check(len(outcomes([bc("a", 4, 5), bc("b", 1, 1)], "3", "5", ("Double strike",))) > 1, "…and the engine really differs there")
    case("no power: nothing to assign", False, mix, ap="0")


def doubt():
    one = [bc("Ensign A", 1, 1), bc("Ensign B", 1, 1)]
    for label, text in (("protection", "protection from white"), ("a damage trigger", "Whenever this creature is dealt damage, draw a card."),
                        ("prevention", "Prevent all damage that would be dealt to this creature.")):
        A_, Dv, a_, blk = duel([{**one[0], "text": text}, one[1]])
        check(matters(Dv, A_, a_, blk), f"{label} on a blocker: asked", text)
    A_, Dv, a_, blk = duel(one)
    sword = player.Perm({"name": "Sword", "types": ["Artifact"], "text": "Equipped creature gets +2/+2 and has protection from white"}, sick=False)
    Dv.battlefield.append(sword)
    sword.attached_to = blk[0].id
    check(matters(Dv, A_, a_, blk, power=9), "protection from Equipment: asked", "")
    mccoy = {"name": "Dr. McCoy", "types": ["Creature"], "power": "1", "toughness": "1", "keywords": [], "text":
             "If another creature you control with a +1/+1 counter on it would be destroyed, instead remove all +1/+1 counters from it and all damage already dealt to it is healed"}
    A_, Dv, a_, blk = duel(one, atk_kws=("Double strike",))
    Dv.battlefield.append(player.Perm(mccoy, sick=False))
    blk[0].counters = 1
    check(matters(Dv, A_, a_, blk), "double strike into a blocker that would be saved and hit again: asked", "")
    A_, Dv, a_, blk = duel(one)                         # a real-deck attacker: no permanent, no keywords; the numbers still decide
    check(not ai_turn.combat_order_matters(Dv, blk, 5), "no permanent behind the attacker, lethal on both: not asked", "")
    check(ai_turn.combat_order_matters(Dv, blk, 1), "no permanent behind the attacker, 1 power: asked", "")


def table_skips():
    t = R.Table()
    t.start()
    try:
        ids = {"targ": t.onto(M, TARG), "a": t.onto(C, "Cybernetic Specialist"), "b": t.onto(C, "Tal Shiar Operative")}
        t.act(C, "surveil", graveyard=[])
        t.turn(M)
        t.act(M, "attack", assign={f"#{ids['targ']}": C})
        ev = len(t.events(0))
        c, d = t.act(C, "block", attacker=f"#{ids['targ']}", blockers=[f"#{ids['a']}", f"#{ids['b']}"])
        check(c == 200, "blocked by a 2/1 and a 2/2 (lethal on both is 3 of 5)", (c, d))
        c, d = t.act(M, "damage")
        text = O.said(t, ev)
        check(c == 200 and not O.pending(t, M), "the person attacking is not asked", (c, d, O.pending(t, M)))
        check(t.perm(C, "Cybernetic Specialist") is None and t.perm(C, "Tal Shiar Operative") is None, "both die", t.state(C)["permanents"])
        check("Cybernetic Specialist dies." in text and "Tal Shiar Operative dies." in text
              and "Cybernetic Specialist deals 2; Tal Shiar Operative deals 2" in text, "the damage summary is said", text[-700:])
        check("damage order" not in text.lower(), "no order line for a choice nobody had", text[-700:])
    finally:
        t.stop()


SECTIONS = [("engine: asked only when the order can show", predicate), ("engine: in doubt, ask", doubt), ("table: no question, the summary stands", table_skips)]

if __name__ == "__main__":
    for title, fn in SECTIONS:
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    shutil.rmtree(R.TMP, ignore_errors=True)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
