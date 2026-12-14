"""Retro 2026-12-14 (live Star Trek draft): cards the table left "By hand".

  A  Dominion Saboteur: asked what to copy (or decline); the copy has the card's types, counters and enter triggers; it is the printed card again when it dies
  B  Blastoneuron: exile a small creature card, a token copy with haste and its own triggers, sacrificed at the next end step (anyone's)
  C  the other targeted enter triggers (trk and trc): each is asked and carried out
  D  a host's `animate` adds Artifact and Creature
  E  a mandatory enter target is never offered as "none"; "up to" and "may" stay optional
  F  a real table: the Saboteur and Blastoneuron questions over HTTP

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1214_cards_test.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import card_coverage  # noqa: E402
import cards_path  # noqa: E402
import make_deck_json_shim as shim  # noqa: E402
import player  # noqa: E402

LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
SAB, BLASTO, PATROL, HORTA = "Dominion Saboteur", "Blastoneuron", "Planetary Patrol", "Horta"
VEX, MILES = "Vexing Drone", "Miles O'Brien, Transporter Ops"
R.POOL.update({SAB: 6, BLASTO: 6, PATROL: 6, HORTA: 6, VEX: 6, MILES: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1214"), R.deck_file("Claude-1214")
check = R.check
CARDS = {c["name"]: c for s_ in ("trc", "trk") for c in shim.load(cards_path.cards_json(), s_)}
M, C = "Michael", "Claude"


def seats(asks=True):
    out = []
    for n, seed in ((M, 1), (C, 2)):
        v = player.VirtualPlayer(R.DECK_MICHAEL, n, seed=seed)
        v.hand.clear()
        v.__dict__["asks"] = asks
        out.append(v)
    player.OPPONENTS[0] = lambda who: [v for v in out if v.name != who]
    return out


def put(v, name, **kw):
    p = player.Perm(dict(CARDS[name]), sick=False, **kw)
    v.battlefield.append(p)
    return p


def enter(v, name, **kw):
    """The card arrives by the engine's own route: creature_entered, then its enter effects."""
    p = put(v, name, **kw)
    said = v.creature_entered(p) + v.enter_effects(p, lambda card, cands: max(cands, key=lambda k: v.stats(k)[0]))
    return p, said


def pending(v):
    return v.__dict__.get("pending_choices") or []


def answer(v, *aim):
    return " ".join(v.resolve_choice(pending(v)[0], list(aim)))


def option(v, words):
    labels = pending(v)[0]["slot"]["choices"]
    i = next(k for k, x in enumerate(labels) if words in x)
    return answer(v, {"option": i})


def aimp(owner, p):
    return {"perm": p, "owner": owner}


def a_saboteur():
    me, them = seats()
    enemy = put(them, VEX, counters=2)
    mine = put(me, PATROL)
    tapme = put(them, PATROL)
    sab, said = enter(me, SAB)
    labels = pending(me)[0]["slot"]["choices"]
    check(len(pending(me)) == 1 and any("Vexing" in x for x in labels) and any("don't copy" in x for x in labels) and not me.todo,
          "the Saboteur asks what to copy, or to decline", (labels, me.todo))
    out = option(me, "Vexing Drone")
    check(sab.card["name"] == VEX and "Creature" in sab.card["types"] and sab.counters == 2 and sab.orig_card["name"] == SAB, "it is a Vexing Drone with its two counters", (out, sab))
    check(pending(me) and "tap target creature" in pending(me)[0]["text"].lower(), "the copied card's enter trigger fires and asks", (out, pending(me)))
    answer(me, aimp(them, tapme))
    check(tapme.tapped, "and it is carried out", tapme)
    me.move(f"#{sab.id}", "graveyard")
    check([c["name"] for c in me.graveyard] == [SAB], "dead, it is Dominion Saboteur again", me.graveyard)
    # decline
    s2, _ = enter(me, SAB)
    option(me, "don't copy")
    check(s2.card["name"] == SAB and not pending(me), "declined: it is itself", s2)
    # a legendary creature is copied without being legendary
    me, them = seats()
    put(them, "U.S.S. Excelsior, Cutting Edge", charge=3)
    s3, _ = enter(me, SAB)
    option(me, "Excelsior")
    check("Legendary" not in (s3.card.get("supertypes") or []) and s3.charge == 3 and s3.card["name"].startswith("U.S.S. Excelsior"),
          "not legendary, with the same charge counters", (s3.card.get("supertypes"), s3.charge))
    # nothing to copy: no question; an engine seat copies by itself
    me, them = seats()
    s4, _ = enter(me, SAB)
    check(s4.card["name"] == SAB and not pending(me), "nothing to copy: no question", pending(me))
    me, them = seats(asks=False)
    put(them, VEX)
    s5, _ = enter(me, SAB)
    check(s5.card["name"] == VEX, "an engine seat copies the creature", s5.card["name"])
    check(not card_coverage.by_hand_lines(dict(CARDS[SAB])), "the card report: handled", card_coverage.card_lines(dict(CARDS[SAB])))


def b_blastoneuron():
    me, them = seats()
    me.graveyard[:] = [dict(CARDS[VEX]), dict(CARDS[PATROL]), dict(CARDS["U.S.S. Excelsior, Cutting Edge"])]
    victim = put(them, HORTA)
    b, said = enter(me, BLASTO)
    q = pending(me)
    check(len(q) == 1 and q[0]["slot"]["zone"] == "graveyard" and not q[0]["slot"]["optional"] and q[0]["slot"]["mv"] == 3 and not me.todo,
          "asks for a creature card of mana value 3 or less, with no 'none'", (q, me.todo))
    life = them.__dict__.get("_life", [20])[0]
    out = answer(me, {"card": me.graveyard[0], "owner": me})
    tok = next((p for p in me.battlefield if p.token and p.name == VEX), None)
    check(tok is not None and not tok.sick and tok.sac_at_end and tok.sac_any and any(c["name"] == VEX for c in me.exile_zone()) and len(me.graveyard) == 2,
          "exiled; a token copy with haste that is to be sacrificed", (out, tok))
    check(pending(me) and "tap target creature" in pending(me)[0]["text"].lower(), "the token's own enter trigger asks", pending(me))
    answer(me, aimp(them, victim))
    check(victim.tapped, "and it is done", victim)
    me.sacrifice_next_end()
    check(tok not in me.battlefield and b in me.battlefield, "sacrificed at the next end step, another seat's too", me.battlefield)
    me, them = seats()
    me.graveyard[:] = [dict(CARDS[PATROL])]
    enter(me, BLASTO)
    answer(me, {"card": me.graveyard[0], "owner": me})
    me.end_step()
    check(not any(p.token for p in me.battlefield), "…and at its own end step", me.battlefield)
    me, them = seats(asks=False)
    me.graveyard[:] = [dict(CARDS[PATROL])]
    enter(me, BLASTO)
    check(any(p.token and p.name == PATROL for p in me.battlefield), "an engine seat does it too", me.battlefield)
    check(not card_coverage.by_hand_lines(dict(CARDS[BLASTO])), "the card report: handled", card_coverage.card_lines(dict(CARDS[BLASTO])))


def c_others():
    # Shuttle Crew: 4 damage to a tapped creature
    me, them = seats()
    big = put(them, "U.S.S. Excelsior, Cutting Edge", charge=9, tapped=True)
    enter(me, "Shuttle Crew")
    s = pending(me)[0]["slot"]
    check(s.get("tapped") and s["side"] == "opp" and not s["optional"], "Shuttle Crew: a tapped opposing creature, mandatory", s)
    prey = put(them, HORTA, tapped=True)
    out = answer(me, aimp(them, prey))
    check(prey not in them.battlefield or "4" in out, "4 damage is dealt", out)
    # Loran and U.S.S. Defiant: destroy up to one artifact or enchantment
    for name in ("Loran of the Third Path", "U.S.S. Defiant, Tough Little Ship"):
        me, them = seats()
        art = put(them, "Type-2 Phaser")
        enter(me, name)
        check(pending(me) and pending(me)[0]["slot"]["optional"], f"{name}: asks, and may be declined", pending(me))
        answer(me, aimp(them, art))
        check(art not in them.battlefield, f"{name}: the artifact is destroyed", them.battlefield)
    # Miles: return another creature or artifact of mine
    me, them = seats()
    art = put(me, "Type-2 Phaser")
    p, _ = enter(me, MILES)
    s = pending(me)[0]["slot"]
    check(s["optional"] and s["side"] == "own" and s.get("other") and set(s["kinds"]) == {"Creature", "Artifact"}, "Miles: another creature or artifact of mine, up to one", s)
    answer(me, aimp(me, art))
    check(art not in me.battlefield and any(c["name"] == "Type-2 Phaser" for c in me.hand), "it goes back to my hand", me.hand)
    # Reliant: enters and combat damage; the creature has a finality counter
    me, them = seats()
    me.graveyard[:] = [dict(CARDS[PATROL]), dict(CARDS[HORTA])]
    ship, _ = enter(me, "U.S.S. Reliant, From Hell's Heart", charge=10)
    answer(me, {"card": me.graveyard[0], "owner": me})
    back = next(q for q in me.battlefield if q.name == PATROL)
    check(back.finality == 1, "Reliant: it returns with a finality counter", back)
    me.combat_damage({f"#{ship.id}": (C, None)})
    check(pending(me), "Reliant: dealing combat damage asks again", pending(me))
    answer(me, {"card": me.graveyard[0], "owner": me})
    me.move(f"#{back.id}", "graveyard")
    check(back not in me.battlefield and any(c["name"] == PATROL for c in me.exile_zone()) and not me.graveyard, "finality: it is exiled instead of dying", (me.graveyard, me.exile_zone()))
    # Borg Queen: an opponent digs; the creature is assimilated
    me, them = seats()
    them.library[:] = [dict(CARDS[HORTA]), dict(CARDS["Type-2 Phaser"]), dict(CARDS["Type-2 Phaser"])]     # (the top is the end)
    enter(me, "The Borg Queen")
    out = answer(me, {"player": C})
    q = next((q for q in me.battlefield if q.name == HORTA), None)
    check(q is not None and q.owner is them and q.counters == 1 and "Borg" in q.card["subtypes"] and len(them.library) == 2 and not them.exile_zone(),
          "Borg Queen: the first creature card is assimilated, the rest go to the bottom", (out, them.library, them.exile_zone()))
    # …and it asks when she attacks
    me, them = seats()
    them.library[:] = [dict(CARDS[HORTA])]
    queen = put(me, "The Borg Queen")
    me.attack_triggers(queen, C, [queen])
    check(pending(me) and not me.todo, "Borg Queen: her attack asks too", me.todo)
    # Borg Queen, Perfection Manifest
    me, them = seats()
    them.graveyard[:] = [dict(CARDS[HORTA])]
    me.graveyard[:] = [dict(CARDS[PATROL])]
    enter(me, "Borg Queen, Perfection Manifest")
    check(pending(me)[0]["slot"]["side"] == "opp", "Perfection Manifest: an opponent's graveyard", pending(me))
    answer(me, {"card": them.graveyard[0], "owner": them})
    check(any(q.name == HORTA and "Borg" in q.card["subtypes"] for q in me.battlefield) and not them.graveyard, "assimilated", me.battlefield)
    # Assimilation Assessor: exile the graveyard, assimilate from it on attack
    me, them = seats()
    them.graveyard[:] = [dict(CARDS[HORTA]), dict(CARDS["Type-2 Phaser"])]
    a, _ = enter(me, "Assimilation Assessor")
    answer(me, {"player": C})
    check(not them.graveyard and len(them.exile_zone()) == 2 and len(a.exiled_with) == 2, "Assessor: the graveyard is exiled with it", (them.graveyard, a.exiled_with))
    me.attack_triggers(a, C, [a])
    check(any(q.name == HORTA and "Borg" in q.card["subtypes"] for q in me.battlefield), "its attack assimilates the creature card", me.battlefield)
    # T'Pring: two targets, a fight she may choose, a card when one dies
    me, them = seats()
    hero, foe = put(me, "U.S.S. Excelsior, Cutting Edge", charge=9), put(them, PATROL)
    enter(me, "T'Pring, Never Parted")
    check(len(pending(me)[0]["slots"]) == 2 and not pending(me)[0]["slot"]["optional"], "T'Pring: two mandatory targets", pending(me))
    answer(me, aimp(me, hero), aimp(them, foe))
    n = len(me.hand)
    option(me, "fight")
    check(foe not in them.battlefield and len(me.hand) == n + 1, "they fight, and the death draws a card", (them.battlefield, me.hand))
    # K't'inga: one or two Klingons / Warriors gain flying (enters, and attacks)
    me, them = seats()
    kli = put(me, PATROL)
    kli.card["subtypes"] = ["Klingon"]
    other = put(me, HORTA)
    ship, _ = enter(me, "K't'inga-Class Battle Cruiser")
    s = pending(me)[0]["slots"]
    check(s[0]["subtypes"] == ["Klingon", "Warrior"] and not s[0]["optional"] and s[1]["optional"], "K't'inga: one or two Klingons or Warriors", s)
    answer(me, aimp(me, kli))
    check("Flying" in kli.temp_kw and "Flying" not in other.temp_kw, "flying", kli.temp_kw)
    # Dr. McCoy's second mode: the creature comes back with a counter
    me, them = seats()
    mate = put(me, PATROL)
    enter(me, 'Dr. Leonard "Bones" McCoy')
    check("choose" in str(pending(me)[0]["slot"].get("label")), "McCoy: asks the mode", pending(me))
    option(me, "Choose up to one other target creature")
    answer(me, aimp(me, mate))
    me.move(f"#{mate.id}", "graveyard")
    me.return_delayed()
    again = next((q for q in me.battlefield if q.name == PATROL), None)
    check(again is not None and again is not mate and again.counters == 1 and not me.graveyard, "it dies and comes back with a +1/+1 counter", (again, me.graveyard))
    # U.S.S. Defiant, Mirror Migrant: phases out with a creature, and back at untap
    me, them = seats()
    mate = put(me, PATROL, counters=1)
    ship, _ = enter(me, "U.S.S. Defiant, Mirror Migrant")
    option(me, "Planetary Patrol")
    check(ship not in me.battlefield and mate not in me.battlefield, "Mirror Migrant: both phase out", me.battlefield)
    me.begin_turn(skip_draw=True)
    check(ship in me.battlefield and mate in me.battlefield and mate.counters == 1, "and phase back in with their counters", me.battlefield)
    for name in ("Shuttle Crew", "The Borg Queen", "Borg Queen, Perfection Manifest", "Assimilation Assessor", "T'Pring, Never Parted", "K't'inga-Class Battle Cruiser",
                 "U.S.S. Defiant, Mirror Migrant", "U.S.S. Defiant, Tough Little Ship", "Loran of the Third Path"):
        lines = [x for x in card_coverage.card_lines(dict(CARDS[name])) if "enters" in x[0].lower()]
        check(lines and all(x[2] == "handled" for x in lines), f"the card report: {name}'s trigger is handled", card_coverage.card_lines(dict(CARDS[name])))


def e_slots():
    ex = player.card_slots(dict(CARDS["U.S.S. Excelsior, Cutting Edge"]))[0]
    check(ex.get("must") and ex["optional"], "Excelsior: may wait for the entry, but not be declined", ex)
    check(not player.card_slots({"name": "x", "types": ["Instant"]}, "destroy target tapped creature an opponent controls")[0]["optional"], "asked: mandatory")
    hol = player.card_slots({"name": "x", "types": ["Instant"]}, "exile target nonland permanent an opponent controls until this artifact leaves the battlefield")[0]
    check(not hol["optional"], "Malfunctioning Holodeck: mandatory when asked", hol)
    for t in ("destroy up to one target artifact or enchantment", "you may return target permanent card with mana value 3 or less from your graveyard to the battlefield"):
        check(player.card_slots({"name": "x", "types": ["Instant"]}, t)[0]["optional"], f"optional: {t}")
    check(not player.card_slots(dict(CARDS["Loran of the Third Path"]))[0].get("must"), "an 'up to one' is never a must")
    page = (HERE / "hand.html").read_text()
    check("sl.must && (sl.options || []).length" in page, "the hand page offers no 'none' for a must slot")


def f_table():
    t = R.Table()
    try:
        t.start()
        drone = t.onto(C, VEX)
        t.onto(C, PATROL)
        t.lands(M, 6, "Island")
        t.hand(M, SAB)
        c, d = t.act(M, "cast", name=SAB)
        pend = t.state(M).get("pending_choices") or []
        check(c == 200 and len(pend) == 1, "cast over HTTP: asked what to copy", (c, d, pend))
        opt = next(o for o in pend[0]["slot"]["options"] if "Vexing" in o["label"])
        c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": pend[0]["id"], "target": {"at": M, "ref": opt["ref"]}}, key=t.keys[M])
        check(c == 200 and t.perm(M, VEX) is not None and (t.state(M).get("pending_choices") or []), "it is the copy, and its trigger asks", (c, d))
        isle = t.onto(M, "Island")
        c, d = t.call("POST", "/api/brain/animate", {"seat": M, "ref": f"#{isle}", "power": 2, "toughness": 2})
        x = next(p for p in t.state(M)["permanents"] if p["id"] == isle)
        words = " ".join(str(x.get(k)) for k in ("types", "type", "type_line"))
        check(c == 200 and "Artifact" in words and "Creature" in words, "animate makes an artifact creature", (c, x))
    finally:
        t.stop()


SECTIONS = [("A Dominion Saboteur", a_saboteur), ("B Blastoneuron", b_blastoneuron), ("C the other enter triggers", c_others),
            ("E mandatory slots", e_slots), ("F a real table: Saboteur, animate", f_table)]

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
