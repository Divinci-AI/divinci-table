"""Retro 2026-11-20: TEMPORARY CONTROL CHANGE ("threaten"). Sam played Worf, Intelligence Contractor three times ("When Worf enters, for each opponent, gain
control of up to one target creature that player controls with mana value 3 or less until end of turn. Untap those creatures. Until end of turn, they
become Warriors in addition to their other types and gain haste.") and the table only logged a note: the judge bounced the creature, took it from the hand,
put it onto the battlefield, granted haste, and moved it back with a script.

Now the SAME permanent (its id, counters, damage, attachments, token-ness) moves to the new controller's board, untapped when the card says untap, with the
haste (and the type, and Grilka's trample and Treasure) the card gives; it goes back to the seat it was taken from when the turn ends, tapped as it is by
then; if it dies while stolen it goes to its OWNER's graveyard; a target that is gone, over mana value 3, or a trigger whose source changed hands does
nothing. A person's seat is asked once per opponent ("up to one": may name none); an AI seat takes the most powerful creature it may take.

  A  an AI seat (Worf, two opponents): one creature from each, the best it may take, mana value 4+ left alone; the log says it plainly
  B  what the creature IS under the thief: same object, counters, damage, attachment; sick, then untapped, hasty, a Warrior; the type is current
  C  attacks and deals combat damage under the thief; a tapped attacker goes back tapped; the end of the turn returns it ("X returns to Y.")
  D  it dies under the thief: its OWNER's graveyard (a token: gone; a commander: its owner's command zone)
  E  a person's seat: one question per opponent, "up to one" may be declined, an opponent is never asked, an over-limit target is refused,
     a target already gone and a source that changed hands do nothing
  F  Grilka (trample, haste, tapped Treasure tokens) and The Wrath of Khan (control at the beginning of the next combat)
  G  a real table: Worf cast on Michael's turn takes Claude's and Sam's creatures, they attack, and they return at the end of the turn

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1120_control_test.py
    R1120_ONLY="A|C"   only the sections whose title starts with one of these letters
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

WORF, GRILKA, KHAN = "Worf, Intelligence Contractor", "Grilka, Widowed Warrior", "The Wrath of Khan"
PATROL, INCORP, HORTA, MUGATO = "Planetary Patrol", "Antagonist Incorporator", "Horta", "Mugato"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({WORF: 6, KHAN: 6, PATROL: 6, INCORP: 6, HORTA: 6, MUGATO: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1120"), R.deck_file("Claude-1120")
check, CARDS = R.check, dict(R.CARDS)
CARDS.update({c["name"]: c for c in R.shim.load(R.cards_path.cards_json(), "trc") if c["name"] == GRILKA})     # Grilka is in the commander set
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


def board(seats):
    """The table's seats, as the server tells the engine who the opponents are."""
    player.OPPONENTS[0] = lambda who: [v for v in seats if v.name != who]


def give(v, name, **kw):
    p = player.Perm(card(name), sick=kw.pop("sick", False), **kw)
    v.battlefield.append(p)
    return p


def names(v):
    return [p.name for p in v.battlefield]


def worf(thief, aim=None):
    c = card(WORF)
    thief.hand.append(c)
    return thief.cast("x", c, [], False, lambda *a: None, aim=aim)


def three(asks=False):
    sam, cl, mi = seat(S, 1, asks), seat(C, 2), seat(M, 3)
    board([sam, cl, mi])
    return sam, cl, mi


# ── A ──
def a_ai():
    sam, cl, mi = three()
    patrol = give(cl, PATROL, tapped=True)
    give(cl, HORTA)                                    # mana value 6: never takeable by Worf
    give(mi, INCORP)
    mug = give(mi, MUGATO)                              # mana value 5
    said = worf(sam)
    check(names(cl) == [HORTA] and names(mi) == [MUGATO], "Sam's Worf takes ONE creature from each opponent, never one over mana value 3 (Horta 6, Mugato 5 stay)", (names(cl), names(mi)))
    check(patrol in sam.battlefield and patrol not in cl.battlefield, "…the very same permanent now on Sam's board", names(sam))
    check(f"{S} gains control of {PATROL} until end of turn." in said and f"{S} gains control of {INCORP} until end of turn." in said,
          "the public line says it plainly: 'Sam gains control of Planetary Patrol until end of turn.'", said)
    check(not sam.todo and not cl.todo, "…and nothing is left 'by hand' for the judge", sam.todo)
    # AI picks the most powerful it may take
    sam, cl, mi = three()
    give(cl, PATROL)
    big = give(cl, "Brad Boimler, Eager Ensign")       # mana value 2, power 2 as well; add a 3-power one below
    b3 = give(cl, "Andromedan Automatons")              # mana value 3, power 3
    worf(sam)
    check(b3 in sam.battlefield and big in cl.battlefield, "an AI seat takes the creature with the most power among those it may take (the 3-power one)", names(sam))
    # nothing to take
    sam, cl, mi = three()
    give(cl, HORTA)
    said = worf(sam)
    check(names(sam) == [WORF] and "no creature to gain control of" in said and not sam.todo, "no creature with mana value 3 or less anywhere: it says so, takes nothing", said)


# ── B ──
def b_state():
    sam, cl, mi = three()
    p = give(cl, PATROL, tapped=True, counters=2, damage=1)
    aura = give(cl, "Cold-Blooded Crew", sick=False)    # (any permanent: stands in for an attachment)
    aura.attached_to = p.id
    pid, ctr = p.id, p.counters
    worf(sam)
    check(p.id == pid and p.counters == ctr == 2 and p.damage == 1, "the same object: id, counters and damage marked are kept", (p.id, p.counters, p.damage))
    check(not p.tapped, "'Untap those creatures': it is untapped", p.tapped)
    check("Haste" in sam.kws(p, my_turn=True) and sam.attack_refusal(p) is None, "it has haste, so it may attack at once (summoning sick otherwise)", (sam.kws(p), sam.attack_refusal(p)))
    check("Warrior" in p.subtypes and "Warrior" in sam.creature_types(), "'they become Warriors in addition to their other types': a Warrior now, still a Scout", (p.subtypes, sam.creature_types()))
    check("Scout" in p.subtypes, "…the other types are kept", p.subtypes)
    check(aura in sam.battlefield and aura.attached_to == p.id, "what is attached to it goes with it", (names(sam), aura.attached_to))
    check(sam.stats(p) == (4, 4), "…its counters still count (2/2 with two +1/+1 counters is 4/4)", sam.stats(p))
    # a creature that is NOT hasty and not given haste stays sick (a control change without haste)
    sam2, cl2, mi2 = three()
    q = give(cl2, PATROL)
    sam2.take_control(q, cl2, until_eot=True)
    check(q.sick and sam2.attack_refusal(q) is not None, "taken without haste (the primitive alone): summoning sick under its new controller", sam2.attack_refusal(q))
    # a token: stays a token, comes back a token
    sam3, cl3, mi3 = three()
    tok = player.Perm({"name": "Klingon Warrior token", "types": ["Creature"], "power": "2", "toughness": "1", "text": "", "keywords": []}, token=True, sick=False)
    cl3.battlefield.append(tok)
    worf(sam3)
    check(tok in sam3.battlefield and tok.token, "a token is taken as a token", names(sam3))


# ── C ──
def c_combat_and_return():
    sam, cl, mi = three()
    p = give(cl, PATROL)
    worf(sam)
    check(p in sam.battlefield, "set-up: Sam holds it", names(sam))
    # attacks (taps), deals combat damage under its new controller
    p.tapped = True                                    # it attacked
    p.attacked_turn = sam.turn
    said, life = sam.combat_damage({f"#{p.id}": (C, None)})
    check(life == {C: -2} and any(f"{PATROL} deals 2 to {C}" in x for x in said), "it deals combat damage under Sam's control (2 to Claude)", (said, life))
    out = []
    for v in (sam, cl, mi):
        out += v.clear_until_eot({S})
    check(p in cl.battlefield and p not in sam.battlefield, "at the end of the turn it is back on Claude's board", (names(sam), names(cl)))
    check(f"{PATROL} returns to {C}." in out, "…the public line: 'Planetary Patrol returns to Claude.'", out)
    check(p.tapped, "…TAPPED, as it was (it attacked): tapped state is kept", p.tapped)
    check("Warrior" not in p.subtypes and "Haste" not in cl.kws(p) and p.owner is None and p.back_to is None, "…no longer a Warrior, no haste, nobody's thief", (p.subtypes, cl.kws(p), p.owner, p.back_to))
    cl.turn = 0
    cl.begin_turn(skip_draw=True)                      # Claude's own turn 1 begins: the turn Sam attacked with it in is Sam's number, not Claude's
    check(p.attacked_turn == 0 and cl.attack_refusal(p) is None, "…and Claude's turn that shares Sam's turn NUMBER does not call it 'already attacked'", (p.attacked_turn, cl.attack_refusal(p)))
    # untapped it comes back untapped
    sam, cl, mi = three()
    q = give(cl, PATROL, tapped=True)
    worf(sam)
    for v in (sam, cl, mi):
        v.clear_until_eot({S})
    check(q in cl.battlefield and not q.tapped, "taken tapped, untapped by Worf, never used: it returns untapped", q.tapped)
    # control only lasts a turn: a second turn change returns nothing
    check(player.VirtualPlayer.return_control(sam) == [], "…and nothing is returned twice", names(sam))


# ── D ──
def d_dies_elsewhere():
    sam, cl, mi = three()
    p = give(cl, PATROL)
    worf(sam)
    sam.move(f"#{p.id}", "graveyard")
    check([c["name"] for c in cl.graveyard] == [PATROL] and not [c for c in sam.graveyard if c["name"] == PATROL],
          "it dies under Sam: it goes to its OWNER's graveyard (Claude's), not the thief's", ([c["name"] for c in cl.graveyard], [c["name"] for c in sam.graveyard]))
    sam, cl, mi = three()
    p = give(cl, PATROL)
    worf(sam)
    sam.deal_damage(p, 5, source="a test")
    check(p not in sam.battlefield and [c["name"] for c in cl.graveyard] == [PATROL], "lethal damage does the same", ([c["name"] for c in cl.graveyard]))
    sam, cl, mi = three()
    tok = player.Perm({"name": "Klingon Warrior token", "types": ["Creature"], "power": "2", "toughness": "1", "text": "", "keywords": []}, token=True, sick=False)
    cl.battlefield.append(tok)
    worf(sam)
    sam.move(f"#{tok.id}", "graveyard")
    check(tok not in sam.battlefield and tok not in cl.battlefield and not cl.graveyard and not sam.graveyard, "a token that dies under the thief is just gone", (names(sam), names(cl)))
    # bounced: to its owner's hand
    sam, cl, mi = three()
    p = give(cl, PATROL)
    worf(sam)
    sam.move(f"#{p.id}", "hand")
    check([c["name"] for c in cl.hand] == [PATROL] and not sam.hand, "returned to hand while stolen: its owner's hand", ([c["name"] for c in cl.hand], [c["name"] for c in sam.hand]))
    # a commander goes back to its OWNER's command zone
    sam, cl, mi = three()
    cl.commander = card(INCORP)
    cl.cmdr_in_zone = False
    p = give(cl, INCORP)
    worf(sam)
    sam.move(f"#{p.id}", "graveyard")
    check(cl.cmdr_in_zone and not cl.graveyard and not sam.graveyard, "a stolen commander that dies: back to its owner's command zone", (cl.cmdr_in_zone, cl.graveyard))


# ── E ──
def e_person():
    sam, cl, mi = three(asks=True)
    p1, p2 = give(cl, PATROL), give(mi, INCORP)
    give(cl, HORTA)
    cl_asks = cl.__dict__.get("asks")
    said = worf(sam)
    pend = sam.__dict__.get("pending_choices") or []
    check(len(pend) == 1 and len(pend[0]["slots"]) == 2 and [s["of_seat"] for s in pend[0]["slots"]] == [C, M],
          "a person's seat is asked: ONE question per opponent (Claude's creature, Michael's creature), on its own seat", [s.get("of_seat") for s in (pend[0]["slots"] if pend else [])])
    check(all(s.get("optional") and s.get("mv_max") == 3 for s in pend[0]["slots"]), "…each 'up to one', with the mana value limit 3", pend[0]["slots"])
    check(not (cl.__dict__.get("pending_choices") or []) and not (mi.__dict__.get("pending_choices") or []) and cl_asks is None,
          "…the opponents are asked nothing: a target is just a target", (cl.__dict__.get("pending_choices"), mi.__dict__.get("pending_choices")))
    check(names(sam) == [WORF], "…nothing moves until it answers", names(sam))
    out = sam.resolve_choice(pend[0], [{"perm": p1, "owner": cl}])          # names Claude's, declines Michael's ("up to one")
    check(p1 in sam.battlefield and p2 in mi.battlefield, "it names Claude's Planetary Patrol and declines Michael's: only Claude's moves", (names(sam), names(mi)))
    check(not sam.__dict__.get("pending_choices"), "…and a declined 'up to one' is not asked again", sam.__dict__.get("pending_choices"))
    check(any(f"{S} gains control of {PATROL}" in x for x in out) and "Haste" in sam.kws(p1, my_turn=True), "…it resolved with its riders (haste) from the answer", out)
    # up to one: none at all
    sam, cl, mi = three(asks=True)
    p1 = give(cl, PATROL)
    worf(sam)
    pend = sam.__dict__["pending_choices"]
    out = sam.resolve_choice(pend[0], [])
    check(p1 in cl.battlefield and names(sam) == [WORF] and any("no target" in x for x in out), "'up to one': naming none takes nothing", out)
    # the cast already named one opponent's creature: only the other opponent is asked
    sam, cl, mi = three(asks=True)
    p1, p2 = give(cl, PATROL), give(mi, INCORP)
    said = worf(sam, aim=[{"perm": p1, "owner": cl}])
    pend = sam.__dict__.get("pending_choices") or []
    check(p1 in sam.battlefield and len(pend) == 1 and [s["of_seat"] for s in pend[0]["slots"]] == [M],
          "named at cast for Claude: taken at once, and only Michael is asked", (names(sam), [s.get("of_seat") for s in (pend[0]["slots"] if pend else [])]))
    # a target with mana value over the limit, aimed at by hand: nothing happens
    sam, cl, mi = three(asks=True)
    h = give(cl, HORTA)
    c = card(WORF)
    sam.hand.append(c)
    said = sam.cast("x", c, [], False, lambda *a: None, aim=[{"perm": h, "owner": cl}])
    check(h in cl.battlefield and "mana value 6" in said, "aimed at mana value 6: not a legal target, nothing happens", said)
    # not a creature now (a Spacecraft below its station threshold): checked by what it IS when it resolves
    sam, cl, mi = three(asks=True)
    sh = give(cl, "Class-F Shuttlecraft")
    c = card(WORF)
    sam.hand.append(c)
    said = sam.cast("x", c, [], False, lambda *a: None, aim=[{"perm": sh, "owner": cl}])
    check(sh in cl.battlefield and "isn't a creature" in said, "aimed at a Class-F Shuttlecraft that is not a creature: not a legal target, nothing happens", said)
    # the target is gone when it resolves
    sam, cl, mi = three(asks=True)
    p1 = give(cl, PATROL)
    worf(sam)
    pend = sam.__dict__["pending_choices"]
    cl.battlefield.remove(p1)                           # died in response
    out = sam.resolve_choice(pend[0], [{"perm": p1, "owner": cl}])
    check(names(sam) == [WORF] and any("already gone" in x for x in out), "the target is gone: nothing happens", out)
    # Worf itself changed hands before the trigger resolved
    sam, cl, mi = three(asks=True)
    p1 = give(cl, PATROL)
    w = sam.battlefield[-1] if names(sam) else None  # noqa: F841
    worf(sam)
    wp = next(x for x in sam.battlefield if x.name == WORF)
    pend = sam.__dict__["pending_choices"]
    mi.take_control(wp, sam, until_eot=True)           # Michael takes Worf before Sam answers
    out = sam.resolve_choice(pend[0], [{"perm": p1, "owner": cl}])
    check(p1 in cl.battlefield and any("nothing happens" in x for x in out), "the trigger's source changed controller: nothing happens", out)
    # no opponent has anything it may take: no question at all
    sam, cl, mi = three(asks=True)
    give(cl, HORTA)
    said = worf(sam)
    check(not sam.__dict__.get("pending_choices") and "no creature to gain control of" in said, "nothing legal to take: no question, said plainly", said)


# ── F ──
def f_grilka_and_khan():
    sam, cl, mi = three()
    p = give(cl, HORTA)                                # Grilka has no mana value limit
    c = card(GRILKA)
    sam.hand.append(c)
    said = sam.cast("x", c, [], False, lambda *a: None)
    check(p in sam.battlefield and not p.tapped, "Grilka takes the creature with the most power, no mana value limit, untapped", (names(sam), said))
    check({"Trample", "Haste"} <= set(sam.kws(p, my_turn=True)), "…with trample and haste", sam.kws(p, my_turn=True))
    before = len(sam.battlefield)
    said, life = sam.combat_damage({f"#{p.id}": (C, None)})
    treas = [x for x in sam.battlefield[before:] if x.name.startswith("Treasure")]
    n = sam.stats(p)[0]
    check(len(treas) == n and all(t.tapped for t in treas) and any("tapped Treasure" in x for x in said),
          "it deals combat damage to a player: that many TAPPED Treasure tokens for Sam", (n, [(t.name, t.tapped) for t in treas], said))
    out = []
    for v in (sam, cl, mi):
        out += v.clear_until_eot({S})
    check(p in cl.battlefield and f"{HORTA} returns to {C}." in out, "…and it goes home at the end of the turn", out)
    said, life = cl.combat_damage({f"#{p.id}": (S, None)})
    check(not [x for x in cl.battlefield if x.name.startswith("Treasure")], "…and the next turn it makes no Treasure", names(cl))

    # The Wrath of Khan (a person's seat is asked what chapter I aims at): 4 damage now, control at the beginning of the next combat
    def khan_chapter(sam, cl, mi, victim):
        sam.hand.append(card(KHAN))
        said = [sam.cast("x", sam.hand[-1], [], False, lambda *a: None)]
        pend = sam.__dict__.get("pending_choices") or []
        said += sam.resolve_choice(pend[0], [{"perm": victim, "owner": cl}]) if pend else []
        return pend, said

    sam, cl, mi = three(asks=True)
    p = give(cl, HORTA, tapped=True)
    pend, said = khan_chapter(sam, cl, mi, p)
    check(pend and pend[0]["slot"]["side"] == "opp", "Khan I asks Sam for a creature an opponent controls", pend)
    check(p in cl.battlefield and p.damage == 4, "Khan I: 4 damage now, the creature stays where it is until combat", (names(cl), p.damage, said))
    check(any("next combat" in x for x in said), "…and says control comes at the beginning of the next combat", said)
    check(p.tapped and "Haste" not in sam.kws(p), "…untap and haste wait for the control change: it is still tapped, no haste yet", (p.tapped, p.temp_kw))
    said = sam.begin_combat()
    check(p in sam.battlefield and not p.tapped and "Haste" in sam.kws(p, my_turn=True) and any("gains control of" in x for x in said),
          "at the beginning of combat: Sam gains control, untapped, with haste", (names(sam), said))
    check(p.damage == 4, "…the damage marked stays on it", p.damage)
    check(sam.begin_combat() == [], "…once: the same combat again changes nothing", names(sam))
    out = []
    for v in (sam, cl, mi):
        out += v.clear_until_eot({S})
    check(p in cl.battlefield and f"{HORTA} returns to {C}." in out, "…and it is back at the end of the turn", out)
    # the 4 damage killed it: nothing to take
    sam, cl, mi = three(asks=True)
    q = give(cl, PATROL)
    khan_chapter(sam, cl, mi, q)
    said = sam.begin_combat()
    check(q not in sam.battlefield and q not in cl.battlefield and [c["name"] for c in cl.graveyard] == [PATROL], "a creature the 4 damage killed is not taken: it is in its owner's graveyard", (names(sam), said))
    # the combat never comes: the control change expires with the turn
    sam, cl, mi = three(asks=True)
    p = give(cl, HORTA)
    khan_chapter(sam, cl, mi, p)
    for v in (sam, cl, mi):
        v.clear_until_eot({S})
    check(sam.begin_combat() == [] and p in cl.battlefield, "no combat this turn: the next turn's combat does not take it", names(sam))


# ── G ──
def three_seat_table():
    """Claude, Michael and Sam, all engine seats a person (or a bot) drives through its own key: Sam is a pilot seat, as at the table."""
    t = R.Table(extra=["--ai", "Sam|", "--ai-deck", R.DECK_CLAUDE, "--pilot", "Sam"])
    t.start()                                          # Michael's main 1
    t.keys[S] = t.call("POST", "/api/seat/claim", {"name": S}, key="dev-" + S)[1].get("key", "")
    return t


def g_table():
    t = three_seat_table()
    try:
        pc = t.onto(C, PATROL)
        ps = t.onto(S, INCORP)
        hh = t.onto(C, HORTA)
        t.lands(M, 3, "Mountain")
        t.hand(M, WORF)
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=WORF)
        pend = t.state(M).get("pending_choices") or []
        check(c == 200 and len(pend) == 1 and sorted(s.get("of_seat") for s in pend[0]["slots"]) == [C, S],
              "Michael casts Worf on a real table: asked once per opponent (Claude, Sam)", (c, d, pend))
        check(not (t.state(C).get("pending_choices") or []) and not (t.state(S).get("pending_choices") or []),
              "…neither opponent is asked anything: a target is just a target", (t.state(C).get("pending_choices"), t.state(S).get("pending_choices")))
        slot = pend[0]["slot"]
        check(slot.get("options") and all(o.get("at") == slot.get("of_seat") for o in slot["options"]),
              "…each question lists only THAT opponent's creatures", (slot.get("of_seat"), [o.get("label") for o in slot.get("options") or []]))
        refs = {o.get("at"): o.get("ref") for o in (slot.get("options") or [])}
        check(slot.get("of_seat") in (C, S) and f"#{hh}" not in refs.values(), "…the list never offers Horta (mana value 6)", slot.get("options"))
        for _ in range(2):                             # answer each: the first option offered
            cur = (t.state(M).get("pending_choices") or [None])[0]
            if cur is None:
                break
            o = cur["slot"]["options"][0]
            c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": cur["id"], "target": {k: v for k, v in o.items() if k != "label"}}, key=t.keys[M])
        check(c == 200 and t.perm(M, PATROL) is not None and t.perm(M, INCORP) is not None and t.perm(C, PATROL) is None and t.perm(S, INCORP) is None,
              "…both creatures are on Michael's board, off theirs", (c, d, [p["name"] for p in t.state(M)["permanents"]]))
        mine = t.perm(M, PATROL)
        check(mine and mine["id"] == pc and not mine["tapped"] and "Haste" in (mine.get("keywords") or []) and mine.get("can_attack"),
              "…the SAME id, untapped, hasty, and the table says it can attack", mine)
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check(f"{M} gains control of {PATROL} until end of turn." in text and f"{M} gains control of {INCORP} until end of turn." in text,
              "the public log says it plainly for each", text[-700:])
        c, d = t.act(M, "next")                         # to combat
        t.next_to(M, "declare attackers")
        life0 = t.lifeof(C)
        c, d = R.attack_through(t, M, [pc], C)
        check(c == 200, "the stolen Planetary Patrol attacks Claude (no summoning sickness: haste)", (c, d))
        c, d = t.act(C, "block", attacker=f"#{pc}")      # Claude: no block, I take it
        c2, d2 = t.act(M, "damage")
        check(c == 200 and c2 == 200 and t.lifeof(C) == life0 - 2, "…and deals its 2 combat damage to Claude under Michael's control", (c, c2, t.lifeof(C), life0))
        t.turn(C, fresh=True)                           # the turn ends: it goes home
        check(t.perm(C, PATROL) is not None and t.perm(M, PATROL) is None, "at the end of the turn Planetary Patrol is back on Claude's board", (t.perm(C, PATROL), t.perm(M, PATROL)))
        check(t.perm(S, INCORP) is not None and t.perm(M, INCORP) is None, "…and Antagonist Incorporator on Sam's", (t.perm(S, INCORP), t.perm(M, INCORP)))
        back = t.perm(C, PATROL)
        check(back and back["id"] == pc, "…with its own id", back)
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check(f"{PATROL} returns to {C}." in text, "the public log says 'Planetary Patrol returns to Claude.'", text[-900:])
        check(t.perm(C, HORTA) is not None and t.perm(C, HORTA)["id"] == hh, "Horta (mana value 6) was never touched", t.perm(C, HORTA))
    finally:
        t.stop()


def g_table_refused():
    t = three_seat_table()
    try:
        hh = t.onto(C, HORTA)
        t.onto(C, PATROL)
        t.lands(M, 3, "Mountain")
        t.hand(M, WORF)
        c, d = t.act(M, "cast", name=WORF, targets=[{"at": C, "ref": f"#{hh}"}])
        check(c == 400 and "mana value" in str(d.get("error")) and t.perm(C, HORTA) is not None, "a cast aimed at Horta (mana value 6) is refused, nothing paid", (c, d))
        c, d = t.act(M, "cast", name=WORF)
        pend = t.state(M).get("pending_choices") or []
        check(len(pend) == 1, "casting it with no target named asks Michael (one question for each opponent that has something to take)", pend)
        if pend:                                        # decline both: 'up to one'
            for _ in range(3):
                cur = (t.state(M).get("pending_choices") or [None])[0]
                if cur is None:
                    break
                t.call("POST", "/api/brain/choose", {"seat": M, "id": cur["id"], "target": {}}, key=t.keys[M])
        check(t.perm(C, PATROL) is not None and t.perm(M, PATROL) is None, "…Michael says no to both ('up to one'): nothing is taken", t.state(M).get("pending_choices"))
    finally:
        t.stop()


SECTIONS = [("A an AI seat takes one from each opponent", a_ai),
            ("B what the creature is under the thief", b_state),
            ("C combat, then back at the end of the turn", c_combat_and_return),
            ("D it dies under the thief", d_dies_elsewhere),
            ("E a person's seat is asked", e_person),
            ("F Grilka and The Wrath of Khan", f_grilka_and_khan),
            ("G a real table: Worf, through the seats' own keys", g_table),
            ("G a real table: over the limit, and 'up to one'", g_table_refused)]

if __name__ == "__main__":
    only = os.environ.get("R1120_ONLY")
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
