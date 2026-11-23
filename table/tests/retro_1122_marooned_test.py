"""Retro 2026-11-22: MAROONED, and every Aura that lands nowhere.

Seen at the table (Sam, on mobile): "I cast Marooned. It enchants an." — the card left his hand and the Aura entered
NOWHERE: not on either player's board, not in hand, graveyard or exile. Cause, two layers: the hand page casts an Aura
with `on` = the first word of the hand state's option ("an opponent's permanent (--on 'their card')" → "an"), and the
engine never resolved that word to a permanent — the hostile-Aura branch "enchanted" the string and returned before
`self.battlefield.append(p)`, with the card already out of the hand (cast()).

Now:
  A  the vanish is refused before anything is paid (page, bot, spoken, MCP: one check in manual_cast), and a hostile
     Aura whose named thing is gone by resolution fizzles to the graveyard instead of becoming "on" nothing
  B  Marooned: an any-board Aura ("Enchant artifact or creature") enters as a real permanent on the enchanted
     permanent's own battlefield, casts on an opponent's or on one of this seat's, and the optional "{3}: tap the
     enchanted permanent" is the hand page's parked question for a driven seat, or an engine seat pays what it can
  C  the hold: "Enchanted permanent doesn't untap during its controller's untap step" — respected by the untap step,
     before the stun-counter replacement (a stunned, held permanent keeps its stun counter), cleared the moment the
     Aura leaves; "can't be beamed up" refused to Beam me up and to the aimed return-to-hand runner; host manual moves
     stay unconditional, and removing Marooned by any of them untaps at the next untap step
  D  the set's other runner-less Aura (De-evolve) still takes the hostile record path on a REAL target, and Captain's
     Tutelage (which has support) is unchanged as the control
  E  a real table: cast on Fusion's creature through the seats' own keys, the human seat answers the {3} question, the
     hold crosses the controller's untap step, removal clears it, and the vanish cast is refused with the card in hand

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1122_marooned_test.py
    R1122_ONLY="A|E"   only the sections whose title starts with one of these letters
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

MAROONED, DEEVOLVE, TUTELAGE = "Marooned", "De-evolve", "Captain's Tutelage"
HORTA, ISLAND, SWAMP = "Horta", "Island", "Swamp"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({MAROONED: 6, DEEVOLVE: 6, TUTELAGE: 6, HORTA: 6, "Silicate Surveyor": 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1122"), R.deck_file("Claude-1122")
check, CARDS = R.check, R.CARDS
M, C = "Michael", "Claude"                        # Fusion is the AI seat at the live table; here that is Claude


def card(n):
    return dict(CARDS[n])


def seat(name, seed, asks=False):
    v = player.VirtualPlayer(R.DECK_MICHAEL, name, seed=seed)
    v.hand.clear()
    v.turn = 1
    if asks:
        v.__dict__["asks"] = True
    return v


def shared(views):
    """Who knows whom: the server keeps this hook; an engine test says so itself."""
    player.OPPONENTS[0] = lambda who: [v for v in views if v.name != who]


def give(v, name, sick=False, tapped=False):
    p = player.Perm(card(name), sick=sick)
    p.tapped = tapped
    v.battlefield.append(p)
    return p


def lands(v, n, name=ISLAND):
    for _ in range(n):
        give(v, name)


def aura_on(board, name=MAROONED):
    return next((p for p in board if p.name == name), None)


def cast_aura(caster, target, name=MAROONED, on=None):
    """The cast as a player names it ('#id' or the name), nothing else. Returns the sentences the table hears."""
    caster.hand.append(card(name))
    return caster.manual_cast(name, on=on if on is not None else f"#{target.id}")


# ── A ──
def a_vanish():
    print("\nA the vanish: an unresolvable cast never leaves the hand")
    # the page's route: on = the first word of the old placeholder
    mi, sa = seat(M, 1), seat(C, 2, asks=True)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 4)
    mi.hand.append(card(MAROONED))
    try:
        mi.manual_cast(MAROONED, on="an")
        check(False, "casting Marooned with the page's word ('an') is refused", mi.hand)
    except player.IllegalAction as e:
        check("Nothing was paid" in str(e), "…with the words that say so, and where the card is", str(e)[:200])
    check([x["name"] for x in mi.hand] == [MAROONED], "…and the card IS in the hand (the vanish: it was nowhere)", [x["name"] for x in mi.hand])
    check(h in sa.battlefield and not mi.graveyard and not mi.on_their_cards,
          "…the battlefield, graveyard and 'on their cards' untouched", (len(sa.battlefield), mi.graveyard, mi.on_their_cards))
    # 'an' resolves (a word of an announced name) to a LAND: refused the same way for the same reason
    try:
        mi.manual_cast(MAROONED, on="an")
        check(False, "…again, the same refusal", None)
    except player.IllegalAction:
        check(True, "…again, refused", None)
    check(len(mi.hand) == 1, "…still in the hand", [x["name"] for x in mi.hand])

    # the full refusal words, for the hostile route the page took (a runner-less Aura, garbage 'on')
    mi, sa = seat(M, 5), seat(C, 6, asks=True)
    shared([mi, sa])
    give(sa, HORTA)
    give(mi, SWAMP)
    give(mi, ISLAND)
    mi.hand.append(card(DEEVOLVE))
    try:
        mi.manual_cast(DEEVOLVE, on="an")
        check(False, "casting De-evolve on 'an' is refused, naming the problem", None)
    except player.IllegalAction as e:
        check("Nothing was paid" in str(e) and "stays in your hand" in str(e), "…'can't resolve yet', nothing spent, card named", str(e)[:260])
    check([x["name"] for x in mi.hand] == [DEEVOLVE], "…it stays in the hand", [x["name"] for x in mi.hand])
    check(not mi.on_their_cards, "…nothing went under anyone's permanent", mi.on_their_cards)

    mi, sa = seat(M, 3), seat(C, 4, asks=True)
    shared([mi, sa])
    h = give(sa, HORTA)
    give(mi, SWAMP)
    give(mi, ISLAND)
    said = cast_aura(mi, h, name=DEEVOLVE, on=HORTA)             # a hostile Aura on a REAL target is the record path
    check(f"{DEEVOLVE} on {HORTA}" in " | ".join(mi.on_their_cards), "the hostile record path unchanged on a real target", mi.on_their_cards)
    check(not mi.hand, "…and the card left the hand (as before)", [x["name"] for x in mi.hand])
    sa.battlefield.remove(h)                                     # the hold window: the target died in between
    mi2 = seat(M, 7)
    shared([mi2, sa])
    mi2.hand.append(card(TUTELAGE))
    try:
        said = mi2.manual_cast(TUTELAGE, on=f"#{h.id}")
        check(False, "an ordinary Aura whose target is gone is refused before payment", (said,))
    except player.IllegalAction:
        check(True, "an ordinary Aura whose target is gone is refused before payment", None)
    check([x["name"] for x in mi2.hand] == [TUTELAGE], "…the card stays in the hand", [x["name"] for x in mi2.hand])


# ── B ──
def b_marooned_enters():
    print("\nB Marooned enters as a real Aura, on any seat's artifact or creature")
    mi, sa = seat(M, 9), seat("Fusion", 10)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 9)                                                 # {U} to cast + the {3} to activate
    said = cast_aura(mi, h)
    a = aura_on(sa.battlefield)
    check(a is not None and a.attached_to == h.id, "the Aura is a REAL permanent, on the enchanted permanent's own board",
          ([(p.name, p.attached_to) for p in sa.battlefield],))
    check(a.owner is mi, "…whose owner is the seat that cast it (its zones when it leaves)", (a.owner and a.owner.name,))
    check(h.tapped and any("I pay {3} and tap Horta" in x for x in said),
          "…an engine seat pays the {3} it has and taps the enchanted permanent", (h.tapped, said))
    check(not any("By hand" in x or x.startswith("Todo") for x in said) and not mi.todo,
          "…nothing is left 'by hand'", (said, mi.todo))

    # the engine seat with only the cast mana: it skips the {3}, says so, and the Aura still holds
    mi, sa = seat(M, 11), seat("Fusion", 12)
    shared([mi, sa])
    h = give(sa, HORTA, tapped=True)
    lands(mi, 1)                                                 # {U} only: no {3}
    said = cast_aura(mi, h)
    a = aura_on(sa.battlefield)
    check(a is not None and any("I can't pay {3}" in x for x in said) and h.tapped,
          "…no mana for the {3}: it says so, skips the tap, the Aura still enters", (h.tapped, said))

    # one of its OWN creatures: the ordinary path
    mi, sa = seat(M, 13), seat("Fusion", 14)
    shared([mi, sa])
    own = give(mi, "Moopsy")
    lands(mi, 9)
    said = cast_aura(mi, own)
    a = aura_on(mi.battlefield)
    check(a is not None and a.attached_to == own.id and a.owner is None and own.tapped,
          "on one of its own creatures: the Aura is on its own board, no owner pointer, and the {3} tapped it",
          ([(p.name, p.attached_to) for p in mi.battlefield], own.tapped))

    # a target that is not a creature or artifact NOW (current types) is refused before anything is paid
    mi, sa = seat(M, 15), seat("Fusion", 16)
    shared([mi, sa])
    isl = give(mi, ISLAND)
    lands(mi, 9)
    mi.hand.append(card(MAROONED))
    try:
        mi.manual_cast(MAROONED, on=f"#{isl.id}")
        check(False, "it can't enchant a land", None)
    except player.IllegalAction as e:
        check("isn't artifact/creature" in str(e), "…the refusal says what it may take", str(e)[:160])
    check(len(mi.hand) == 1 and aura_on(mi.battlefield) is None, "…nothing was spent", (mi.hand, len(mi.battlefield)))


# ── C ──
def c_hold_and_beams():
    print("\nC the hold: no untap while attached, before the stun replacement, cleared the moment it leaves")
    mi, sa = seat(M, 17), seat("Fusion", 18)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 9)
    cast_aura(mi, h)
    h.tapped = True
    sa.turn = 3
    said, _ = sa.begin_turn()
    check(h.tapped, "the enchanted permanent does NOT untap", [(p.name, p.tapped) for p in sa.battlefield])
    check(any(f"{HORTA} doesn't untap this turn (Marooned holds it)" in x for x in said), "…and says so in its own words", said)

    # stun together: it doesn't untap, so the "if it would untap" counter never fires
    mi, sa = seat(M, 19), seat("Fusion", 20)
    shared([mi, sa])
    h = give(sa, HORTA)
    h.stun = 1
    lands(mi, 9)
    cast_aura(mi, h)
    h.tapped = True
    sa.turn = 4
    sa.begin_turn()
    check(h.tapped and h.stun == 1, "stunned AND held: it stays tapped and the stun counter stays (no 'would untap')",
          (h.tapped, h.stun))

    # the hold clears the moment the Aura leaves: by hand (any legal path) or with the enchanted permanent
    mi, sa = seat(M, 21), seat("Fusion", 22)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 9)
    cast_aura(mi, h)
    a = aura_on(sa.battlefield)
    sa.move(f"#{a.id}", "hand")                                  # host manual move (the judge's route)
    check(aura_on(sa.battlefield) is None, "the Aura is off the board", [p.name for p in sa.battlefield])
    check(len(mi.hand) == 1 and mi.hand[0]["name"] == MAROONED, "…and it is back in its caster's hand", [x["name"] for x in mi.hand])
    sa.turn = 5
    said, _ = sa.begin_turn()
    check(not h.tapped, "…the permanent untaps again at the next untap step", [(p.name, p.tapped) for p in sa.battlefield])
    check(not any("Marooned holds" in x for x in said), "…and nothing is said about it", said)

    mi, sa = seat(M, 23), seat("Fusion", 24)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 9)
    cast_aura(mi, h)
    sa.move(f"#{h.id}", "graveyard")                              # the enchanted permanent dies: the Aura falls off
    check(aura_on(sa.battlefield) is None, "with the enchanted permanent: the Aura leaves the battlefield", [p.name for p in sa.battlefield])
    check([x["name"] for x in mi.graveyard] == [MAROONED], "…into its CASTER's graveyard, not the controller's",
          ([x["name"] for x in mi.graveyard], [x["name"] for x in sa.graveyard]))

    # two refusals that honour the Aura's clause
    mi, sa = seat(M, 25), seat("Fusion", 26)
    shared([mi, sa])
    h = give(sa, HORTA)
    lands(mi, 9)
    cast_aura(mi, h)
    mi.hand.append({**card("Transporter Malfunction"), "text": "Return target creature to its owner's hand."})
    try:
        r, l = mi.run_effects(None, "Return target creature to its owner's hand", aim=[{"perm": h, "owner": sa}])
        check(r == [f"{HORTA} can't be beamed up: Marooned is attached."], "the aimed return-to-hand is refused, said plainly", (r, l))
    except Exception as e:                                        # noqa: BLE001 — an exception is a failure, not a refusal
        check(False, "the aimed return-to-hand is refused, said plainly", e)
    check(h in sa.battlefield and aura_on(sa.battlefield) is not None, "…and nothing moved", [p.name for p in sa.battlefield])
    sa.graveyard.append({**card("Open Communications")})
    try:
        said = sa.manual_cast("Open Communications", beam=f"#{h.id}")
        check(False, "Beam me up is refused while Marooned is attached", said)
    except player.IllegalAction as e:
        check("can't be beamed up" in str(e), "Beam me up is refused while Marooned is attached", str(e)[:160])
    check(h in sa.battlefield and h not in sa.hand, "…the creature stays put", ([p.name for p in sa.battlefield], sa.hand))

    # a creature with NO hold from the same routes: the refusals are the Aura's, not the routes'
    mi, sa = seat(M, 27), seat("Fusion", 28)
    shared([mi, sa])
    q = give(sa, HORTA)
    mi.hand.append({**card("Transporter Malfunction"), "text": "Return target creature to its owner's hand."})
    r, l = mi.run_effects(None, "Return target creature to its owner's hand", aim=[{"perm": q, "owner": sa}])
    check(not sa.battlefield and any(x["name"] == HORTA for x in sa.hand),
          "the same bounce on a creature WITHOUT the Aura goes through (the control)",
          ([p.name if not isinstance(p, dict) else p.get("name") for p in sa.battlefield], [x["name"] for x in sa.hand]))


# ── D ──
def d_others():
    print("\nD the set's other Auras: De-evolve takes the record path, Tutelage is unchanged")
    mi, sa = seat(M, 29), seat("Fusion", 30)
    shared([mi, sa])
    give(mi, SWAMP)
    give(mi, ISLAND)
    h = give(sa, HORTA)
    said = cast_aura(mi, h, name=DEEVOLVE, on=HORTA)             # the page casts a hostile Aura by NAME
    check(f"{DEEVOLVE} on {HORTA}" in " | ".join(mi.on_their_cards) and not mi.hand,
          "De-evolve on a real foe creature: the table's record, the card left the hand (as before the retro)",
          (mi.on_their_cards, [x["name"] for x in mi.hand]))
    mi, sa = seat(M, 31), seat("Fusion", 32)
    shared([mi, sa])
    t_ = give(mi, "Moopsy")
    before = mi.stats(t_)
    give(mi, "Mountain")
    lands(mi, 9)
    said = cast_aura(mi, t_, name=TUTELAGE)
    a = aura_on(mi.battlefield, TUTELAGE)
    check(a is not None and a.attached_to == t_.id, "Captain's Tutelage (the control, has support): still a real Aura", (a and a.attached_to, said))
    after = mi.stats(t_)
    check(after[0] == before[0] + 2 and after[1] == before[1], "…its 'Enchanted creature gets +2/+0' is on the enchanted creature",
          (before, after, said))
    check(any("first strike" in x for x in said), "…and its enters trigger said first strike until end of turn", said)


# ── E ──
def e_real_table():
    print("\nE a real table: Marooned on Fusion's creature, the {3} question, the hold, the removal")
    t = R.Table()
    try:
        t.start()
        t.turn(M, fresh=False)
        t.lands(M, 4, ISLAND)
        t.lands(M, 6, SWAMP)                                     # the {3} may tap either colour: both must leave a black source
        hh = t.onto(C, HORTA)
        t.hand(M, MAROONED)
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=MAROONED, on=f"#{hh}")
        check(c == 200, f"I cast Marooned on {C}'s Horta", (c, d))
        check(t.perm(C, MAROONED) is not None and t.perm(C, MAROONED)["attached_to"] == hh,
              "…the Aura is ON Fusion's board, attached to the Horta", t.perm(C, MAROONED))
        check(t.perm(C, HORTA) is not None and not t.perm(C, HORTA)["tapped"], "…the Horta is not tapped yet", t.perm(C, HORTA))
        pend = t.state(M).get("pending_choices") or []
        labels = [o["label"] for o in (pend[0].get("options") or [])] if pend else []
        check(len(pend) == 1 and any("Pay {3}" in l_ for l_ in labels) and any("Don't pay" in l_ for l_ in labels),
              "…the human seat is asked the optional {3}", (len(pend), labels))
        check(not (t.state(C).get("pending_choices") or []), "…only the caster is asked", len(t.state(C).get("pending_choices") or []))
        cur = pend[0]
        c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": cur["id"], "target": {"ref": "opt:0"}}, key=t.keys[M])
        check(c == 200 and t.perm(C, HORTA)["tapped"], "pay {3}: the enchanted permanent is tapped", (c, t.perm(C, HORTA)))
        check(not (t.state(M).get("pending_choices") or []), "…the question is gone", len(t.state(M).get("pending_choices") or []))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check("I pay {3} and tap Horta" in text, "…and the table heard it", text[-500:])

        # the vanish on a real table, while it is still Michael's main phase: refused, card in the hand; the caller's own
        # answer names the card and the problem, and the public log says the seat was refused (never why)
        t.hand(M, DEEVOLVE)
        c, d = t.act(M, "cast", name=DEEVOLVE, on="an")
        check(c == 400 and "Nothing was paid" in str(d.get("error")) and "stays in your hand" in str(d.get("error")),
              "casting it on the page's word is refused", (c, str(d.get("error"))[:220]))
        hand = [x["name"] for x in t.state(M).get("hand", [])]
        check(DEEVOLVE in hand, "…and the card is still in that hand", hand)
        refused = [e for e in t.events(ev0) if e.get("type") == "refused" and e.get("action") == "cast"]
        check(len(refused) >= 1, "…and the public log says the seat was cast-refused (never why: it could name a hand card)", refused[-1:])

        c, d = t.act(M, "end")                                   # Fusion's untap step: the hold must survive it
        ph = t.wait(lambda p: p.get("player") == C and p.get("begun") and p.get("step") == "main 1")
        check(t.perm(C, HORTA)["tapped"] and t.perm(C, MAROONED) is not None,
              "across the controller's untap step: still tapped, the Aura still there",
              ((t.perm(C, HORTA) or {}).get("tapped"), t.perm(C, MAROONED) is not None))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check(f"{HORTA} doesn't untap this turn (Marooned holds it)" in text, "…and the table said so", text[-700:])

        c, d = t.act(C, "end")                                   # the turn passes on: Claude's NEXT turn comes after Michael's
        ph = t.wait(lambda p: p.get("player") == M and p.get("begun") and p.get("step") == "main 1")
        c, d = t.act(M, "end")
        ph = t.wait(lambda p: p.get("player") == C and p.get("begun") and p.get("step") == "main 1")
        aid = t.perm(C, MAROONED)["id"]
        c, d = t.call("POST", "/api/brain/destroy", {"seat": C, "ref": f"#{aid}"}, host=True)   # the host, not a seat key
        check(c == 200 and t.perm(C, MAROONED) is None, "host manual move (destroy) of the Aura: off the board", (c, d))
        check(MAROONED in (t.state(M).get("graveyard") or []), "…back in its caster's graveyard", t.state(M).get("graveyard"))
        c, d = t.act(C, "end")
        ph = t.wait(lambda p: p.get("player") == M and p.get("begun") and p.get("step") == "main 1")
        c, d = t.act(M, "end")
        ph = t.wait(lambda p: p.get("player") == C and p.get("begun") and p.get("step") == "main 1")
        check(not t.perm(C, HORTA)["tapped"], "the hold is gone with the Aura: it untaps", t.perm(C, HORTA))

    finally:
        t.stop()


def e_real_table_decline():
    print("\nE declining the {3}: the Aura enters untapped-no-op and STILL holds the untap clause")
    t = R.Table()
    try:
        t.start()
        t.turn(M, fresh=False)
        t.lands(M, 5, ISLAND)
        hh = t.onto(C, HORTA)
        c, d = t.act(C, "tap", ref=f"#{hh}")                     # Fusion taps its own creature (a for_mana tap is not needed)
        check(c == 200 and t.perm(C, HORTA)["tapped"], "…tapped in set-up", (c, t.perm(C, HORTA)))
        t.hand(M, MAROONED)
        c, d = t.act(M, "cast", name=MAROONED, on=f"#{hh}")
        check(c == 200, "cast on Fusion's tapped creature", (c, d))
        pend = t.state(M).get("pending_choices") or []
        cur = pend[0] if pend else None
        c2, d2 = t.call("POST", "/api/brain/choose", {"seat": M, "id": cur["id"], "target": {"ref": "opt:1"}}, key=t.keys[M]) if cur else (0, {})
        check(c2 == 200 and not (t.state(M).get("pending_choices") or []), "Michael declines the {3}", (c2, d2))
        check(t.perm(C, HORTA)["tapped"] and t.perm(C, MAROONED) is not None, "…the permanent stays as it was, the Aura stays attached",
              (t.perm(C, HORTA), t.perm(C, MAROONED) is not None))
        c, d = t.act(M, "end")
        ph = t.wait(lambda p: p.get("player") == C and p.get("begun") and p.get("step") == "main 1")
        check(t.perm(C, HORTA)["tapped"], "no payment was made, and the untap clause holds all the same", t.perm(C, HORTA))
    finally:
        t.stop()


SECTIONS = [("A the vanish is refused, and the fizzle", a_vanish),
            ("B Marooned enters as a real Aura", b_marooned_enters),
            ("C the hold: untap, stun, removal, beams", c_hold_and_beams),
            ("D De-evolve and Tutelage (the control)", d_others),
            ("E a real table: through the seats' own keys", e_real_table),
            ("E a real table: declining the {3}", e_real_table_decline)]

if __name__ == "__main__":
    only = os.environ.get("R1122_ONLY")
    for title, fn in SECTIONS:
        if only and not any(title.split()[0] == k for k in only.split("|")):
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
