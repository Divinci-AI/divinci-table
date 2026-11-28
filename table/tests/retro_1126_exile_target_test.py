"""Retro 2026-11-26: an exiled card that was in NO zone, and a burn spell that landed on the caster's own creature.

  A  every non-token permanent that is exiled is in its OWNER's exile exactly once (lethal damage under "exile it instead", plain exile, the
     "until it leaves" and "next end step" kinds, Borg Cube, manual moves, an ability paid from the graveyard), stolen creatures and commanders
     too; an Aura that was on it goes to its owner's graveyard, Equipment stays; "on their cards" never holds an exiled card
  B  a hostile spell lists every legal creature with whose it is, the opponents' first, and nothing is paid when none is named
  C  a real table: Khan cast through the seats' own keys

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1126_exile_target_test.py
    R1126_ONLY="A|B"   only the sections whose title starts with one of these letters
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
import freeport  # noqa: E402
import player  # noqa: E402

R.free_port = freeport.free_port                  # never a live game's port
KHAN, GENESIS, CASCADE, PHASERS = "Khaaaaaaaaaaaannn!", "Genesis Effect", "Plasma Cascade", "Set Phasers to . . ."
HORTA, MOUNTAIN, CREW = "Horta", "Mountain", "Cold-Blooded Crew"
R.POOL.update({KHAN: 6, HORTA: 6, CREW: 6, "Relentless Drednok": 6, "Marooned": 6, "Tricorder": 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1126"), R.deck_file("Claude-1126")
check, CARDS = R.check, R.CARDS
M, C = "Michael", "Claude"


def card(n):
    return dict(CARDS[n])


def seats():
    mi, cl = player.VirtualPlayer(R.DECK_MICHAEL, M, seed=1), player.VirtualPlayer(R.DECK_CLAUDE, C, seed=2)
    for v in (mi, cl):
        v.hand.clear()
        v.turn = 1
    player.OPPONENTS[0] = lambda who: [v for v in (mi, cl) if v.name != who]
    return mi, cl


def give(v, name=HORTA, **kw):
    p = player.Perm(card(name), sick=False, **kw)
    v.battlefield.append(p)
    return p


def count(cards, name):
    return sum(c["name"] == name for c in cards)


def once_in_owner_exile(owner, other, name, what):
    check(count(owner.exile_zone(), name) == 1 and count(other.exile_zone(), name) == 0
          and not count(owner.graveyard, name) and not count(other.graveyard, name)
          and not any("(exiled)" in x for v in (owner, other) for x in v.on_their_cards)
          and name in owner.public()["exile"],
          what, ([c["name"] for c in owner.exile_zone()], [c["name"] for c in other.exile_zone()], owner.on_their_cards, other.on_their_cards))


SENTENCES = [("lethal damage, exiled instead", None),
             ("destroy under 'exile it instead'", None),
             ("a plain exile", "Exile target creature or Spacecraft"),
             ("until it leaves the battlefield", "Exile target creature an opponent controls until this artifact leaves the battlefield"),
             ("exiled with the source", "Exile up to one target creature"),
             ("until a later chapter", "Exile up to one target nontoken artifact or creature"),
             ("until the next end step", "Exile target creature you control. Return that card to the battlefield under its owner's control at the beginning of the next end step"),
             ("moved by hand", None),
             ("the host's exile", None)]


def a_every_route():
    print("\nA every route into exile")
    for title, sentence in SENTENCES:
        for stolen in (False, True):
            mi, cl = seats()
            p = give(mi)                                    # Michael owns it
            ctl, other = mi, cl
            if stolen:
                cl.take_control(p, mi, until_eot=False)     # …and Claude controls it
                ctl, other = cl, mi
            src = give(other, "Tricorder")
            gear = give(ctl, "Tricorder", attached_to=p.id)
            role_said = ctl.add_role(p, "Monster")
            if title.startswith("lethal"):
                p.exile_tick = player.DEATH_TICK[0] = max(1, player.DEATH_TICK[0])
                said = ctl.deal_damage(p, 40, source=KHAN)
                check(any("exiled instead" in x for x in said), f"{title}: said", said)
            elif title.startswith("destroy"):
                p.exile_tick = player.DEATH_TICK[0] = max(1, player.DEATH_TICK[0])
                ctl.move(f"#{p.id}", "graveyard", destroy=True)
            elif title.startswith("moved by hand"):
                ctl.manual("move", ref=f"#{p.id}", to="exile")
            elif title.startswith("the host"):
                ctl.move(f"#{p.id}", "exile")
            else:
                actor = ctl if "you control" in sentence else other
                left = actor.run_effects(src if actor is other else None, sentence, aim=[{"perm": p, "owner": ctl}])
                check(p not in ctl.battlefield, f"{title}: ran", (left, role_said))
            tag = f"{title}{' (stolen)' if stolen else ''}"
            once_in_owner_exile(mi, cl, HORTA, f"{tag}: once, in the owner's exile")
            check(gear in ctl.battlefield and gear.attached_to is None, f"{tag}: Equipment stays, unattached", gear)
            if title.startswith("until it leaves"):
                other.move(f"#{src.id}", "graveyard")
                check(count([q.card for q in mi.battlefield], HORTA) == 1 and not count(mi.exile_zone(), HORTA), f"{tag}: back to its owner, out of exile")
            if title.startswith("until a later"):
                other.run_effects(src, "Return the exiled card to the battlefield under its owner's control")
                check(count([q.card for q in mi.battlefield], HORTA) == 1 and not count(mi.exile_zone(), HORTA), f"{tag}: back to its owner, out of exile")
            if title.startswith("until the next"):
                mi.return_delayed(), cl.return_delayed()
                check(count([q.card for q in mi.battlefield], HORTA) == 1 and not count(mi.exile_zone(), HORTA), f"{tag}: back to its owner, out of exile")
            if title.startswith("exiled with"):
                check(len(src.exiled_with) == 1 and src.exiled_with[0][0] is mi, f"{tag}: remembered with the source, as its owner's", src.exiled_with)

    # the commander: the command zone, never exile, and a later "return" brings no second copy
    for sentence in (None, SENTENCES[3][1], SENTENCES[5][1]):
        mi, cl = seats()
        mi.commander, mi.cmdr_in_zone = card(HORTA), False
        p = give(mi)
        cl.take_control(p, mi, until_eot=False)
        if sentence:
            src = give(mi, "Tricorder")
            mi.run_effects(src, sentence, aim=[{"perm": p, "owner": cl}])
            mi.run_effects(src, "Return the exiled card to the battlefield under its owner's control")
            mi.move(f"#{src.id}", "graveyard")
        else:
            cl.move(f"#{p.id}", "exile")
        check(mi.cmdr_in_zone and not count(mi.exile_zone(), HORTA) and not count(cl.exile_zone(), HORTA)
              and not any(q.name == HORTA for q in mi.battlefield + cl.battlefield),
              f"a stolen commander exiled ({sentence or 'plain'}): the command zone, once", (mi.cmdr_in_zone, mi.exile_zone()))

    # an Aura on the exiled creature goes to its owner's graveyard
    mi, cl = seats()
    p = give(mi)
    give(mi, "Marooned", attached_to=p.id).owner = cl
    mi.move(f"#{p.id}", "exile")
    check(count(cl.graveyard, "Marooned") == 1 and not count(cl.exile_zone(), "Marooned") and not count(mi.exile_zone(), "Marooned"),
          "an Aura that was on it: its owner's graveyard", (cl.graveyard, cl.exile_zone()))

    # paid from the graveyard
    mi, cl = seats()
    mi.graveyard.append(card("Relentless Drednok"))
    for _ in range(4):
        give(mi, "Swamp")
    mi.activate_zone("Relentless Drednok", "graveyard")
    once_in_owner_exile(mi, cl, "Relentless Drednok", "'exile this card from your graveyard' as a cost: in exile")


def b_targets():
    print("\nB hostile spells: marked, never pre-chosen")
    for name, mode in ((KHAN, None), (GENESIS, None), (CASCADE, None), (PHASERS, 0), (PHASERS, 1)):
        c = card(name)
        slots = player.card_slots(c, player.modal_options(c)[1][mode] if mode is not None else None)
        check(bool(slots) and slots[0].get("hostile") and slots[0]["side"] == "any" and not slots[0]["optional"],
              f"{name}{'' if mode is None else f' mode {mode + 1}'}: a required hostile target on any board", slots)
    check(not player.card_slots(card(GENESIS))[1].get("hostile"), "Genesis Effect's own land is not marked (it is the caster's by the card's words)")


def c_real_table():
    print("\nC a real table: Khan through the seats' own keys")
    t = R.Table()
    try:
        t.start()
        t.turn(C, fresh=False)
        mine = t.onto(C, CREW)                          # the CASTER's creature, listed first on the board
        theirs = t.onto(M, HORTA)
        t.lands(C, 8, MOUNTAIN)
        for n in (KHAN, GENESIS, CASCADE):
            t.hand(C, n)
        st = t.state(C)
        for n in (KHAN, GENESIS, CASCADE):
            sl = next(h for h in st["hand"] if h["name"] == n)["slots"][0]
            labels = [o["label"] for o in sl["options"]]
            check(sl.get("hostile") and labels[0].startswith(f"{M}'s ") and any(x.startswith("your ") for x in labels),
                  f"{n}: every legal target with whose it is, the opponent's first", labels)
        tapped = lambda: sum(bool(p["tapped"]) for p in t.state(C)["permanents"])
        for what, body, host in (("no targets", {}, False), ("an empty target", {"targets": [{}]}, False), ("the host, no targets", {}, True)):
            if host:
                c, d = t.call("POST", "/api/brain/cast", {"seat": C, "name": KHAN, "x": 3})
            else:
                c, d = t.act(C, "cast", name=KHAN, x=3, **body)
            check(c == 400 and "Nothing was paid" in str(d.get("error")), f"{what}: refused", (c, d))
            check(tapped() == 0 and any(h["name"] == KHAN for h in t.state(C)["hand"]) and not (t.state(C).get("pending_choices") or []),
                  f"{what}: nothing tapped, the card in hand, nothing parked", tapped())
        c, d = t.act(C, "cast", name=KHAN, x=3, targets=[{"at": M, "ref": f"#{theirs}"}])
        check(c == 200, "cast on the opponent's Horta", (c, d))
        ms, cs = t.state(M), t.state(C)
        check(t.perm(C, CREW) is not None and t.perm(M, HORTA) is None, "the opponent's creature left, the caster's stays")
        check(ms.get("exile", []).count(HORTA) == 1 and HORTA not in (cs.get("exile") or []) and HORTA not in (ms.get("graveyard") or []),
              "…and it is in its owner's exile, once, where they see it", (ms.get("exile"), cs.get("exile")))
        check(t.board(M).get("exile", []).count(HORTA) == 1 and not any("(exiled)" in x for x in (t.board(M).get("on_their_cards") or [])),
              "…and on the public board once", t.board(M))
        c, d = t.call("POST", "/api/brain/manual", {"seat": M, "op": "move", "ref": f"exile:{HORTA}", "to": "battlefield"}, key=t.keys[M])
        check(c == 200 and t.perm(M, HORTA) is not None and HORTA not in (t.state(M).get("exile") or []), "…and it can be restored from there", (c, d))
        hid = t.perm(M, HORTA)["id"]
        c, d = t.call("POST", "/api/host/rule", {"seat": M, "ref": f"#{hid}", "action": "exile"})
        check(c == 200 and t.state(M).get("exile", []).count(HORTA) == 1, "the host's exile: in the owner's exile, once", (c, d))
    finally:
        t.stop()


SECTIONS = [("A every route into exile", a_every_route), ("B hostile targets", b_targets), ("C a real table", c_real_table)]

if __name__ == "__main__":
    only = os.environ.get("R1126_ONLY")
    for title, fn in SECTIONS:
        if only and not any(title.split()[0] == k for k in only.split("|")):
            continue
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    import shutil
    shutil.rmtree(R.TMP, ignore_errors=True)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
