"""Game retro 2026-11-16: 70,000 Light-Years from Home ({1}{W} Sorcery): "Exile target creature or Spacecraft. Its controller may search their
library for a basic land card, reveal it, put it into their hand, then shuffle."

Seen at the table: Michael cast it on Sam's creature; the creature was exiled and Sam was never offered the basic. The second sentence had no
runner, so it landed on the CASTER's to-do ("by hand"). Now it rides on the exile (player.RIDER) and goes to the TARGET's controller
(VirtualPlayer.offer_basic_to_hand): a seat a person or bot drives gets the same library question a "you may search your library" tutor parks
(it names a basic, or says no: no search, no shuffle); an engine seat takes a basic of the colour it makes least of, else the first basic.
A target that is gone when the spell resolves: nothing happens, and nobody searches.

The engine on its own first (seeded seats, a library stacked by hand), then one real table on a free port through the seats' own keys.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1116_lightyears_test.py
    R1116_ONLY="engine|table"   only the sections whose title names one of these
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
import player  # noqa: E402

LY = "70,000 Light-Years from Home"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({LY: 6, "Horta": 6, "Mugato": 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1116"), R.deck_file("Claude-1116")
check, CARDS = R.check, R.CARDS
M, C, S = "Michael", "Claude", "Sam"


def card(n):
    return dict(CARDS[n])


def seat(name, seed, asks=False):
    v = player.VirtualPlayer(R.DECK_MICHAEL, name, seed=seed)
    v.hand.clear()
    v.turn = 1
    if asks:
        v.__dict__["asks"] = True
    return v


def counting_shuffles(v):
    n = [0]
    real = v.rng.shuffle

    def shuffle(xs):
        n[0] += 1
        real(xs)
    v.rng.shuffle = shuffle
    return n


def cast_at(caster, owner, victim):
    c = card(LY)
    caster.hand.append(c)
    said = caster.cast("x", c, [], False, lambda *a: None, aim=[{"perm": victim, "owner": owner}])
    return said


def engine_human():
    a, b = seat(M, 1), seat(S, 2, asks=True)
    b.library[:] = [card(n) for n in ("Horta", "Plains", "Island", "Mugato", "Forest")]
    h = player.Perm(card("Horta"), sick=False)
    b.battlefield.append(h)
    said = cast_at(a, b, h)
    check(h not in b.battlefield and "Horta is exiled" in said, "the target is exiled", said)
    check(not a.todo and not b.todo, "…and nothing is left on anyone's to-do (it went to the caster's before the fix)", (a.todo, b.todo))
    pend = b.__dict__.get("pending_choices") or []
    check(len(pend) == 1 and pend[0]["slot"].get("zone") == "library" and pend[0]["slot"].get("optional") and pend[0]["source"] == LY,
          "the TARGET's controller (a driven seat) is asked: a basic from their own library, optional, named by the spell", pend)
    check(not (a.__dict__.get("pending_choices") or []), "…the caster is asked nothing", a.__dict__.get("pending_choices"))
    check("Sam may search their library for a basic land card" in said, "…and the public line says Sam is choosing", said)
    shuffles = counting_shuffles(b)
    island = next(x for x in b.library if x["name"] == "Island")
    out = b.resolve_choice(pend[0], [{"card": island, "owner": b}])
    names = [x["name"] for x in b.hand]
    check(names == ["Island"] and not any(x["name"] == "Island" for x in b.library), "Sam names Island: it is in Sam's hand, out of the library", (names, out))
    check(shuffles[0] == 1, "…and Sam's library is shuffled once", shuffles[0])
    check(any("reveal Island" in x for x in out), "…revealed: the line names the Island", out)

    # decline: no search, no shuffle
    a, b = seat(M, 3), seat(S, 4, asks=True)
    h = player.Perm(card("Horta"), sick=False)
    b.battlefield.append(h)
    cast_at(a, b, h)
    lib0 = [x["name"] for x in b.library]
    shuffles = counting_shuffles(b)
    pend = b.__dict__.get("pending_choices") or []
    out = b.resolve_choice(pend[0], []) if pend else ["(not asked)"]
    check(pend and not b.hand and [x["name"] for x in b.library] == lib0 and shuffles[0] == 0,
          "Sam says no: nothing to the hand, the library untouched and not shuffled", (out, [x["name"] for x in b.hand], shuffles[0]))


def engine_ai():
    a, b = seat(M, 5), seat(C, 6)                       # an engine seat: nobody drives it, it picks for itself
    b.library[:] = [card(n) for n in ("Plains", "Horta", "Island", "Mountain")]
    b.missing_color = lambda: "U"                       # the colour it makes least of: blue
    shuffles = counting_shuffles(b)
    h = player.Perm(card("Horta"), sick=False)
    b.battlefield.append(h)
    said = cast_at(a, b, h)
    check([x["name"] for x in b.hand] == ["Island"] and shuffles[0] == 1 and not b.__dict__.get("pending_choices"),
          "an engine seat takes the basic of the colour it needs (Island), at once, and shuffles", ([x["name"] for x in b.hand], shuffles[0], said))
    check(f"{C} searches their library, reveals Island, puts it into their hand, and shuffles." in said, "…said aloud, the Island named", said)
    a, b = seat(M, 7), seat(C, 8)
    b.library[:] = [card(n) for n in ("Horta", "Forest", "Mountain")]
    b.missing_color = lambda: "U"                       # needs blue, has no Island: the first basic
    h = player.Perm(card("Horta"), sick=False)
    b.battlefield.append(h)
    cast_at(a, b, h)
    check([x["name"] for x in b.hand] == ["Forest"], "…no basic of that colour: the first basic it has", [x["name"] for x in b.hand])


def engine_fizzle():
    a, b = seat(M, 9), seat(S, 10, asks=True)
    h = player.Perm(card("Horta"), sick=False)          # aimed at, then gone before the spell resolves
    shuffles = counting_shuffles(b)
    said = cast_at(a, b, h)
    check("already gone" in said and not b.__dict__.get("pending_choices") and not b.hand and shuffles[0] == 0,
          "the target is gone on resolution: nothing happens, nobody is asked to search, nothing is shuffled", (said, b.__dict__.get("pending_choices")))
    a, b = seat(M, 11), seat(C, 12)
    b.library[:] = [card("Island")]
    h = player.Perm(card("Horta"), sick=False)
    said = cast_at(a, b, h)
    check(not b.hand and len(b.library) == 1, "…the same for an engine seat: no basic is fetched", (said, [x["name"] for x in b.hand]))
    check(player.VirtualPlayer.can_run(a, card(LY)["text"], LY), "the whole card is one the table can carry out (coverage)", card(LY)["text"])


def table():
    t = R.Table()
    t.start()                                          # Michael's main 1
    try:
        ho = t.onto(C, "Horta")
        t.lands(M, 2, "Plains")
        t.hand(M, LY)
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=LY, targets=[{"at": C, "ref": f"#{ho}"}])
        check(c == 200 and t.perm(C, "Horta") is None, "Michael casts it on Claude's Horta: exiled", (c, d))
        pend = t.state(C).get("pending_choices") or []
        opts = [o["label"] for o in (pend[0]["slot"].get("options") or [])] if pend else []
        check(pend and pend[0]["source"] == LY and "Island" in opts and all(o in ("Plains", "Island", "Swamp", "Mountain", "Forest") for o in opts),
              "Claude (the target's controller) is asked, on its own seat, for a basic from its library", (pend, opts))
        check(not (t.state(M).get("pending_choices") or []), "…Michael, the caster, is asked nothing", t.state(M).get("pending_choices"))
        lib0 = t.state(C).get("library")
        it = pend[0]
        o = next(x for x in it["slot"]["options"] if x["label"] == "Island")
        c, d = t.call("POST", "/api/brain/choose", {"seat": C, "id": it["id"], "target": {k: v for k, v in o.items() if k != "label"}}, key=t.keys[C])
        hand = [x["name"] for x in t.state(C).get("hand", [])]
        check(c == 200 and "Island" in hand, "Claude names Island: it is in Claude's hand", (c, d, hand))
        lib1 = t.state(C).get("library")
        check(isinstance(lib0, int) and lib1 == lib0 - 1,"…one card fewer in Claude's library", (lib0, lib1))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check("reveal Island" in text, "…and the public log names the revealed Island", text[-600:])
    finally:
        t.stop()


SECTIONS = [("engine: a person's seat is asked (Island; no)", engine_human), ("engine: an AI seat picks", engine_ai),
            ("engine: the target is gone", engine_fizzle), ("table: through the seats' own keys", table)]

if __name__ == "__main__":
    only = os.environ.get("R1116_ONLY")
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
    sys.exit(1 if R.FAILS else 0)
