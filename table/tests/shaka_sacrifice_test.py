"""Dathon and Picard at El-Adrel, both modes, on a two-pilot table (the 1v1 of two people, each at their own /hand) and on a seat nobody drives.

  Shaka  each opponent picks which nontoken artifact/enchantment to sacrifice; a creature and a token are not offered; none means nothing
         happens and the table says so; indestructible doesn't stop it; dies and leaves triggers fire; a real-deck (--human) seat is told
  Temba  +3/+3 and trample on the named creature

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 python3 table/tests/shaka_sacrifice_test.py
"""
from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import freeport  # noqa: E402
import player  # noqa: E402

R.free_port = freeport.free_port                  # never a live game's port
DATHON, TRICORDER, DRONE, HORTA = "Dathon and Picard at El-Adrel", "Tricorder", "Tenacious Drone", "Horta"
MOONLIGHT, HOLODECK = "Vengeance Mission", "Malfunctioning Holodeck"
R.POOL.update({DATHON: 6, DRONE: 6, MOONLIGHT: 6, HOLODECK: 6, TRICORDER: 6, HORTA: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-shaka"), R.deck_file("Claude-shaka")
check, CARDS = R.check, R.CARDS


def said(t):
    return [str(e.get("text") or "") for e in t.events()]


def names(t, seat):
    return sorted(p["name"] for p in t.state(seat)["permanents"])


def table(human=False):
    t = R.Table(human=human, extra=["--human-pass-secs", "0.2"] if human else [])
    t.start()
    t.lands("Claude", 4, "Forest")
    t.hand("Claude", DATHON)
    return t


def shaka(t):
    t.turn("Claude", fresh=False)
    c, d = t.act("Claude", "cast", name=DATHON, modes=[2])
    check(c == 200, "Shaka is cast", d)
    time.sleep(0.5)


def a_pick():
    t = table()
    try:
        for n in (TRICORDER, DRONE, HORTA):
            t.onto("Michael", n)
        shaka(t)
        pend = t.state("Michael").get("pending_choices") or []
        check(len(pend) == 1, "the opponent is asked", pend)
        offered = sorted(o["label"].removeprefix("your ").split(" ")[0] for o in pend[0]["slot"].get("options", []))
        check(offered == ["Tenacious", "Tricorder"], "only the nontoken artifacts are offered (no plain creature)", pend[0]["slot"].get("options"))
        check(TRICORDER in names(t, "Michael") and DRONE in names(t, "Michael"), "nothing leaves before the answer", names(t, "Michael"))
        c, d = t.act("Claude", "end", tries=1, text="over")
        check(c == 409, "the turn waits on the answer", (c, d))
        pick = next(o for o in pend[0]["slot"]["options"] if DRONE in o["label"])
        c, d = t.call("POST", "/api/brain/choose", {"seat": "Michael", "id": pend[0]["id"], "target": {k: v for k, v in pick.items() if k != "label"}},
                      key=t.keys["Michael"])
        check(c == 200, "the opponent chooses with its own key", d)
        time.sleep(0.5)
        left = names(t, "Michael")
        check(DRONE not in left and TRICORDER in left and HORTA in left, "the chosen one is sacrificed, the rest stay", left)
        check(any("Borg" in n for n in left), "its dies trigger fired (a Borg token)", left)
        check(not (t.state("Michael").get("pending_choices") or []), "nothing is left to answer")
    finally:
        t.proc.terminate()


def b_one_and_none():
    t = table()
    try:
        t.onto("Michael", MOONLIGHT)
        t.onto("Michael", HORTA)
        shaka(t)
        check(names(t, "Michael") == [HORTA], "a single enchantment is sacrificed without a question", names(t, "Michael"))
        check(any(f"I sacrifice {MOONLIGHT}" in x for x in said(t)), "and the table names it", said(t)[-4:])
    finally:
        t.proc.terminate()
    t = table()
    try:
        t.onto("Michael", HORTA)
        before = names(t, "Michael")
        shaka(t)
        check(names(t, "Michael") == before, "no nontoken artifact or enchantment: nothing happens", names(t, "Michael"))
        check(any("no legal target" in x for x in said(t)), "and the table says so", said(t)[-4:])
        check(not (t.state("Michael").get("pending_choices") or []), "no question is left open")
    finally:
        t.proc.terminate()


def c_real_deck():
    t = table(human=True)
    try:
        c, d = t.act("Claude", "cast", name=DATHON, modes=[2])     # an instant: cast on Michael's turn, where the set-up leaves the table
        check(c == 200, "Shaka is cast", d)
        time.sleep(0.5)
        told = [e for e in t.events() if e.get("type") == "attention" and e.get("addressee") == "Sam"]
        check(any("sacrifice a nontoken artifact or enchantment" in str(e.get("text")) for e in told), "a real-deck seat is told it is theirs to do", told)
    finally:
        t.proc.terminate()


def d_temba():
    t = table()
    try:
        pid = t.onto("Claude", HORTA)
        t.turn("Claude", fresh=False)
        before = t.perm("Claude", HORTA)
        c, d = t.act("Claude", "cast", name=DATHON, modes=[1], targets=[{"at": "Claude", "ref": f"#{pid}"}])
        check(c == 200, "Temba is cast", d)
        after = t.perm("Claude", HORTA)
        pt = lambda p: tuple(int(x) for x in p["pt"].split("/"))
        check(pt(after) == (pt(before)[0] + 3, pt(before)[1] + 3), "Temba: +3/+3", (before["pt"], after["pt"]))
        kws = str(after.get("keywords")) + str(after)
        check("Trample" in kws or "trample" in kws, "Temba: trample", after)
    finally:
        t.proc.terminate()


def e_engine_seat():
    """A seat nobody drives, directly: it picks for itself; indestructible is no defence; what the Holodeck held comes back."""
    mi, cl = player.VirtualPlayer(R.DECK_MICHAEL, "Michael", seed=1), player.VirtualPlayer(R.DECK_CLAUDE, "Claude", seed=2)
    player.OPPONENTS[0] = lambda who: [v for v in (mi, cl) if v.name != who]
    sentence = "sacrifice a nontoken artifact or enchantment"
    tri = player.Perm({**CARDS[TRICORDER], "keywords": ["Indestructible"]}, sick=False)
    mi.battlefield.append(tri)
    check("Indestructible" in mi.kws(tri), "set-up: the artifact is indestructible", mi.kws(tri))
    out, left = mi.run_effects(None, sentence)
    check(tri not in mi.battlefield and any(c["name"] == TRICORDER for c in mi.graveyard) and not left, "indestructible is still sacrificed", (out, left))
    held = dict(CARDS[HORTA])
    cl.exile_zone().append(held)
    deck = player.Perm(dict(CARDS[HOLODECK]), sick=False)
    deck.held = ((cl, held),)
    mi.battlefield.append(deck)
    mi.run_effects(None, sentence)
    check(deck not in mi.battlefield and any(p.card["name"] == HORTA for p in cl.battlefield), "its leaves trigger fired (the exiled card returns)",
          [p.card["name"] for p in cl.battlefield])
    mi.artifact_token("Treasure")
    out, left = mi.run_effects(None, sentence)
    check(out and "nothing" in out[0] and not left and any(p.token for p in mi.battlefield), "a token isn't taken; nothing to sacrifice: it says so", (out, left))


if __name__ == "__main__":
    for section in (a_pick, b_one_and_none, c_real_deck, d_temba, e_engine_seat):
        print(section.__name__, flush=True)
        try:
            section()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            check(False, f"{section.__name__} threw", e)
    print(f"{len(R.FAILS)} failed" if R.FAILS else "all passed")
    sys.exit(1 if R.FAILS else 0)
