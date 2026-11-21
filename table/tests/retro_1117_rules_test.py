"""Game retro 2026-11-16/17 (the Star Trek set), six rules the table got wrong, each found live:

  D  discover N had no runner (U.S.S. Discovery, at Black Alert: "Whenever U.S.S. Discovery enters or attacks, discover 5"; Data, Exploring Humanity's
     "Whenever you draw your second card each turn, discover 4"). Now: exile from the top until a nonland card with mana value N or less, every
     exiled card named; the hit is cast without paying its mana cost or put into the hand (a driven seat is asked; an engine seat casts it unless
     it is a spell that needs a target or a mode); the rest go to the bottom in a random order.
  S  a Saga put onto the battlefield (a host `put`, the discover free cast, a blink, a return) entered with lore 0 and no chapter I.
  X  "exile a card from your hand" (All Good Things... I–III) took the card out of the hand and put it nowhere. Now it is in its owner's exile,
     named, and remembered as exiled with the Saga, so chapter IV ("If all cards exiled with this Saga share a card type, you gain 10 life") runs.
  T  He's Dead, Jim destroyed a Class-F Shuttlecraft below its station threshold (not a creature). A creature-targeting effect checks what the
     permanent is NOW, when it is aimed and again when it resolves; the spoken/attention removal routes check it too.
  P  Astute Terraformer showed 4/4: its activated "{6}: This creature gets +2/+2 until end of turn" was read as a static bonus.
  K  kicked Eject the Warp Core could be aimed at the creature its kicker sacrificed (it fizzled). The cast is refused, nothing paid.

The engine on its own (seeded seats, libraries stacked by hand), then real tables on free ports, through the seats' own keys.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1117_rules_test.py
    R1117_ONLY="D|S"   only the sections whose title starts with one of these letters (or names one of these words)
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

DISC, DATA, AGT, JIM, SHUTTLE, TERRA, EJECT = ("U.S.S. Discovery, at Black Alert", "Data, Exploring Humanity", "All Good Things...", "He's Dead, Jim",
                                               "Class-F Shuttlecraft", "Astute Terraformer", "Eject the Warp Core")
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({DISC: 6, AGT: 6, JIM: 6, SHUTTLE: 6, TERRA: 6, EJECT: 6, "Horta": 6, "Mugato": 6, "Cold-Blooded Crew": 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1117"), R.deck_file("Claude-1117")
check, CARDS = R.check, dict(R.CARDS)
CARDS.update({c["name"]: c for c in R.shim.load(R.cards_path.cards_json(), "trc") if c["name"] == DATA})   # Data is in the commander set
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


def stack(v, *top_first):
    """The library, its top card first (the engine draws from the END of the list)."""
    v.library[:] = [card(n) for n in reversed(top_first)]


def perm(v, name):
    return next((p for p in v.battlefield if p.name == name), None)


def names(cards):
    return [c["name"] for c in cards]


def onto(v, name, **kw):
    p = player.Perm(card(name), sick=False, **kw)
    v.battlefield.append(p)
    return p


# ── D: discover ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def discover_engine():
    a = seat(C, 1)                                      # an engine seat: nobody drives it
    stack(a, "Forest", "Island", "Mugato", "Plains", "Horta")     # Mugato: {3}{G}{G}, mana value 5: exactly N
    a.hand.append(card(DISC))
    said = " ".join(a.put(DISC))
    check("discover 5: I exile Forest, Island, Mugato from the top of my library" in said,
          "Discovery enters (a host put): discover 5 exiles from the top until a nonland card with mana value 5 or less, naming each", said)
    check(perm(a, "Mugato") is not None and "Mugato without paying its mana cost" in said, "…an engine seat casts the hit, without paying for it", said)
    check(names(a.library)[:2] in (["Forest", "Island"], ["Island", "Forest"]) and names(a.library)[2:] == ["Horta", "Plains"],
          "…the two lands go to the BOTTOM (the untouched cards stay on top)", names(a.library))
    check(not a.exile_zone() and not a.hand, "…and nothing is left in exile or the hand", (names(a.exile_zone()), names(a.hand)))

    a = seat(C, 2)
    stack(a, "Forest", JIM, "Plains")                   # a spell that needs a target: an engine seat keeps it for later
    a.hand.append(card(DISC))
    said = " ".join(a.put(DISC))
    check(names(a.hand) == [JIM] and "I put He's Dead, Jim into my hand" in said and not a.exile_zone(),
          "…a removal spell it would have to aim blind goes into its hand instead", (said, names(a.hand)))

    a = seat(C, 3)
    stack(a, "Forest", "Island", "Plains")              # nothing to find: everything to the bottom
    a.hand.append(card(DISC))
    said = " ".join(a.put(DISC))
    check("No nonland card with mana value 5 or less" in said and len(a.library) == 3 and not a.exile_zone(),
          "no hit: every exiled card goes back (bottom), nothing is cast", (said, names(a.library)))

    rng_rest = []                                       # "in a random order": two seeds, two orders
    for seed in range(4, 12):
        a = seat(C, seed)
        stack(a, "Forest", "Island", "Swamp", "Mountain", "Horta")
        a.hand.append(card(DISC))
        a.put(DISC)
        rng_rest.append(tuple(names(a.library)))
    check(len(set(rng_rest)) > 1, "…the rest are put on the bottom in a random order (not always the same)", rng_rest)

    c = seat(C, 42)                                     # a Saga discovered and cast for free: a cast, so lore 1 and chapter I
    stack(c, "Forest", AGT, "Plains", "Island", "Swamp")
    c.hand.append(card(DISC))
    c.put(DISC)
    check(perm(c, AGT) is not None and perm(c, AGT).lore == 1, "a Saga discovered and cast for free: lore 1 and chapter I", perm(c, AGT) and perm(c, AGT).lore)


def discover_human():
    b = seat(S, 20, asks=True)                         # a seat a person (or a bot) drives: it is asked
    stack(b, "Swamp", "Mugato", "Forest")
    b.hand.append(card(DISC))
    said = " ".join(b.put(DISC))
    pend = b.__dict__.get("pending_choices") or []
    labels = pend[0]["slot"].get("choices") if pend else []
    check(len(pend) == 1 and labels == ["Cast Mugato without paying its mana cost", "Put Mugato into your hand"],
          "a driven seat is asked: cast it free, or put it into your hand", (said, labels))
    check(names(b.exile_zone()) == ["Mugato"] and perm(b, "Mugato") is None and not b.hand, "…the hit waits in exile (face up) while it chooses",
          names(b.exile_zone()))
    out = " ".join(b.resolve_choice(pend[0], [{"option": 1}]))
    check(names(b.hand) == ["Mugato"] and not b.exile_zone() and "I put Mugato into my hand" in out, "it says hand: Mugato is in its hand, out of exile", out)

    b = seat(S, 21, asks=True)
    stack(b, "Swamp", JIM)
    v = onto(b, "Horta")                                # something for the free He's Dead to aim at
    b.hand.append(card(DISC))
    b.put(DISC)
    pend = b.__dict__.get("pending_choices") or []
    out = " ".join(b.resolve_choice(pend[0], [{"option": 0}]))
    nxt = b.__dict__.get("pending_choices") or []
    check("I cast He's Dead, Jim without paying its mana cost" in out and names(b.graveyard) == [JIM] and not b.exile_zone(),
          "it says cast: the spell is cast for free (it is in the graveyard, out of exile)", out)
    check(len(nxt) == 1 and nxt[0]["slot"].get("kinds") == ["Creature"] and nxt[0]["source"] == JIM,
          "…and the free spell asks for its own target, like any spell the seat casts", nxt)
    b.resolve_choice(nxt[0], [{"perm": v, "owner": b}])
    check(v not in b.battlefield, "…which it then destroys", [p.name for p in b.battlefield])


def discover_attack_and_draw():
    a = seat(C, 30)
    ship = onto(a, DISC)
    ship.charge = 6                                     # stationed: a creature, so it can attack
    stack(a, "Forest", "Mugato", "Plains")
    said = " ".join(a.attack_triggers(ship, M, [ship]))
    check("discover 5: I exile Forest, Mugato" in said and perm(a, "Mugato") is not None,
          "Discovery attacks: discover 5 too (its name's own full stops no longer hide the trigger)", said)

    d = seat(C, 31)
    onto(d, DATA)
    stack(d, "Plains", "Island", "Swamp", "Mugato", TERRA, "Forest")   # Mugato is mana value 5: discover 4 passes it by
    d.draw()
    check(not d.exile_zone() and perm(d, TERRA) is None and len(d.hand) == 1, "Data: the first card drawn this turn does nothing", names(d.hand))
    d.draw()
    said = " ".join(x["text"] for x in d.drain() if x.get("kind") == "say")
    check("discover 4: I exile Swamp, Mugato, Astute Terraformer" in said and perm(d, TERRA) is not None and "Mugato" in names(d.library),
          "…the SECOND card drawn this turn: discover 4 (past Mugato, mana value 5, to Astute Terraformer)", said)
    d.draw()
    check(len([x for x in d.drain() if "discover" in str(x.get("text"))]) == 0, "…and the third does nothing")
    for n in (DISC, DATA):
        check(player.VirtualPlayer.can_run(d, "discover 5", n), f"discover is a sentence the table can carry out ({n}: coverage)")


# ── S: a Saga entering by any route ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def saga_routes():
    a = seat(C, 40)
    stack(a, "Plains", "Island", "Forest", "Swamp")
    a.hand.append(card(AGT))
    said = " ".join(a.put(AGT))
    g = perm(a, AGT)
    check(g is not None and g.lore == 1, "a host put of All Good Things...: lore counter 1 (it was 0)", g and g.lore)
    check("I draw 2 cards" in said and len(a.hand) == 1 and len(a.library) == 2, "…and chapter I happens (draw two, then exile a card)", said)
    blinked = " ".join(a.blink(f"#{g.id}"))
    g2 = perm(a, AGT)
    check(g2 is not None and g2 is not g and g2.lore == 1 and "lore counter 1" in blinked, "blinked: a new Saga, at chapter I again", (g2 and g2.lore, blinked))

    b = seat(C, 41)                                     # cast: exactly one lore counter (the cast route and the new check don't both tick)
    stack(b, "Plains", "Island", "Forest", "Swamp")
    for n in ("Forest", "Forest", "Island", "Island", "Plains"):
        onto(b, n)
    b.hand.append(card(AGT))
    b.manual_cast(AGT)
    check(perm(b, AGT).lore == 1, "cast from the hand: still exactly one lore counter", perm(b, AGT).lore)



# ── X: exile from hand, and chapter IV ───────────────────────────────────────────────────────────────────────────────────────────────────────
def exile_from_hand():
    b = seat(S, 50, asks=True)
    stack(b, "Mugato", "Horta", "Plains", "Island")
    b.hand.append(card("Forest"))
    b.hand.append(card(AGT))
    b.put(AGT)
    g = perm(b, AGT)
    pend = b.__dict__.get("pending_choices") or []
    check(len(pend) == 1 and pend[0]["slot"].get("zone") == "hand", "chapter I: draw two, then the seat is asked which card to exile from its hand", pend)
    forest = next(c for c in b.hand if c["name"] == "Forest")
    out = " ".join(b.resolve_choice(pend[0], [{"card": forest, "owner": b}]))
    check(not any(c["name"] == "Forest" for c in b.hand) and names(b.exile_zone()) == ["Forest"],
          "the exiled card is in its owner's exile zone (it used to vanish)", (names(b.hand), names(b.exile_zone())))
    check("I exile Forest from my hand" in out, "…and the log names it (it is exiled face up)", out)
    check([c["name"] for _, c in g.exiled_with] == ["Forest"], "…linked to the Saga: exiled WITH it", g.exiled_with)

    def run_iv(exiled):
        v = seat(S, 51)
        sg = onto(v, AGT)
        sg.lore = 3
        sg.exiled_with = tuple((v, card(n)) for n in exiled)
        life0 = v.life
        said = " ".join(v.saga_tick(sg))
        return v.life - life0, said, sg in v.battlefield
    gain, said, left = run_iv(["Forest", "Plains", "Island"])
    check(gain == 10 and "are all land cards: I gain 10 life" in said and not left, "chapter IV: three lands exiled with it share a type: +10 life, then it goes", (gain, said))
    gain, said, _ = run_iv(["Forest", "Mugato", "Horta"])
    check(gain == 0 and "share no card type" in said, "…a land and two creatures: no life", (gain, said))
    gain, said, _ = run_iv(["Mugato", "Horta"])
    check(gain == 10, "…two creature cards: +10", (gain, said))
    check(player.VirtualPlayer.can_run(b, "IV — If all cards exiled with this Saga share a card type, you gain 10 life.", AGT),
          "chapter IV is no longer a by-hand line (coverage)")

    a = seat(C, 52)                                     # an engine seat picks its cheapest card; the same zone, the same link
    stack(a, "Mugato", "Plains")
    a.hand.append(card(AGT))
    a.put(AGT)
    g = perm(a, AGT)
    check(names(a.exile_zone()) == ["Plains"] and [c["name"] for _, c in g.exiled_with] == ["Plains"], "an engine seat's pick goes to exile and is linked too",
          (names(a.exile_zone()), g.exiled_with))


# ── T: a creature-targeting effect needs a creature NOW ─────────────────────────────────────────────────────────────────────────────────────
def target_types():
    a, b = seat(M, 60), seat(S, 61)
    sh = onto(b, SHUTTLE)
    check(player.type_refusal(sh, ["Creature"]) is not None, "an un-stationed Class-F Shuttlecraft isn't a creature", sh.types)
    jim = card(JIM)
    a.hand.append(jim)
    for _ in range(4):
        onto(a, "Swamp")
    said = a.cast("x", jim, [], False, lambda *x: None, aim=[{"perm": sh, "owner": b}])
    check(sh in b.battlefield and "isn't a legal target" in said, "He's Dead, Jim aimed at it anyway: it isn't destroyed when the spell resolves", said)
    sh.charge = 6
    check(player.type_refusal(sh, ["Creature"]) is None, "…stationed (6 charge): an artifact creature, a legal target", sh.types)
    jim = card(JIM)
    a.hand.append(jim)
    a.cast("x", jim, [], False, lambda *x: None, aim=[{"perm": sh, "owner": b}])
    check(sh not in b.battlefield, "…and then it is destroyed", [p.name for p in b.battlefield])
    face_down = onto(b, "Horta", face_down=True)
    check(player.type_refusal(face_down, ["Creature"]) is None and player.type_refusal(face_down, ["Artifact"]) is not None,
          "a face-down card is a creature and nothing else")


# ── P: Astute Terraformer ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def terraformer():
    a = seat(M, 70)
    t = onto(a, TERRA)
    for n in ("Forest", "Island", "Swamp"):
        onto(a, n)
    check(a.stats(t) == (2, 2), "Astute Terraformer is 2/2 with nothing paid (it showed 4/4)", a.stats(t))
    idx = next(i for i, ab in enumerate(a.ability_list(t)))
    said = a.activate(f"#{t.id}", index=idx)
    check(a.stats(t) == (4, 4), "…activated (three differently named lands: {3}): 4/4 until end of turn", (a.stats(t), said))
    check(all(p.tapped for p in a.battlefield if p.is_("Land")), "…and the three lands paid for it", [(p.name, p.tapped) for p in a.battlefield])
    a.clear_until_eot()
    check(a.stats(t) == (2, 2), "…and back to 2/2 when the turn ends", a.stats(t))
    for other in ("Captain Pike, Fullness of Time", "The Traveler"):   # the other "Strange new worlds" bodies still count the lands
        q = onto(a, other)
        check(a.stats(q)[0] == 3, f"{other}: power still the number of differently named lands (3)", a.stats(q))


# ── K: the kicker's sacrifice can't be the target ────────────────────────────────────────────────────────────────────────────────────────────
def kicker():
    a, b = seat(M, 80), seat(S, 81)
    for _ in range(3):
        onto(a, "Swamp")
    h = onto(a, "Horta")
    crew = onto(b, "Cold-Blooded Crew")
    a.hand.append(card(EJECT))
    try:
        a.manual_cast(EJECT, kicked=True, kick_sac=f"#{h.id}", aim=[{"perm": h, "owner": a}])
        refused = ""
    except player.IllegalAction as e:
        refused = str(e)
    check("can't also be its target" in refused and "Nothing was paid" in refused, "kicked, aimed at the creature it sacrifices: refused", refused)
    check(h in a.battlefield and EJECT in names(a.hand) and not any(p.tapped for p in a.battlefield), "…nothing was paid or sacrificed", [(p.name, p.tapped) for p in a.battlefield])
    said = " ".join(a.manual_cast(EJECT, kicked=True, kick_sac=f"#{h.id}", aim=[{"perm": crew, "owner": b}]))
    check(h not in a.battlefield and crew not in b.battlefield and "sacrificing Horta" in said, "aimed at Cold-Blooded Crew instead: Horta is sacrificed, the Crew gets -6/-6 and dies", said)


# ── a real table ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def table():
    t = R.Table()
    t.start()                                          # Michael's main 1
    try:
        t.lands(M, 5, "Forest")
        t.hand(M, DISC)                                 # (a search shuffles the library: the stacking comes after it)
        t.hand(M, JIM)
        c, d = t.call("POST", "/api/brain/topdeck", {"seat": M, "name": JIM})     # host set-up: He's Dead, Jim on top, the first card discover 5 meets
        assert c == 200, d
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=DISC)
        pend = t.state(M).get("pending_choices") or []
        opts = [o["label"] for o in (pend[0]["slot"].get("options") or [])] if pend else []
        check(c == 200 and opts == ["Cast He's Dead, Jim without paying its mana cost", "Put He's Dead, Jim into your hand"],
              "Michael casts U.S.S. Discovery: discover 5 asks him, on his own seat, cast or hand", (c, d, opts))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check("discover 5: I exile He's Dead, Jim" in text, "…and the public log names the exiled card", text[-500:])
        it = pend[0]
        o = next(x for x in it["slot"]["options"] if x["label"].startswith("Put"))
        c, d = t.call("POST", "/api/brain/choose", {"seat": M, "id": it["id"], "target": {k: v for k, v in o.items() if k != "label"}}, key=t.keys[M])
        check(c == 200 and JIM in [x["name"] for x in t.state(M).get("hand", [])], "he says hand: He's Dead, Jim is in his hand", (c, d))

        g = t.onto(C, AGT)                              # S: a host put of a Saga, on a real table
        sg = t.perm(C, AGT)
        check(sg is not None and sg.get("lore") == 1, "a host put of All Good Things...: lore 1 on the table", sg)

        sid = t.onto(C, SHUTTLE)                        # T: what Michael's He's Dead, Jim may aim at
        t.lands(M, 4, "Swamp")
        t.hand(M, JIM)
        hand = next(h for h in t.state(M).get("hand", []) if h["name"] == JIM)
        refs = [o.get("ref") for o in (hand.get("slots") or [{}])[0].get("options") or []]
        check(f"#{sid}" not in refs, "the hand page's target list for He's Dead, Jim does not offer the un-stationed Class-F", refs)
        c, d = t.act(M, "cast", name=JIM, targets=[{"at": C, "ref": f"#{sid}"}])
        check(c == 400 and "isn't creature" in str(d.get("error")) and t.perm(C, SHUTTLE) is not None, "…and a cast aimed at it is refused, nothing paid", (c, d))
        t.call("POST", "/api/brain/manual", {"seat": C, "op": "counter", "ref": f"#{sid}", "kind": "charge", "n": 6})
        hand = next(h for h in t.state(M).get("hand", []) if h["name"] == JIM)
        refs = [o.get("ref") for o in (hand.get("slots") or [{}])[0].get("options") or []]
        check(f"#{sid}" in refs, "…stationed to 6, it is offered (it is an artifact creature now)", refs)
    finally:
        t.stop()


def table_spoken():
    """The spoken route: a person at the table SAYS the removal, and the seat it names applies it to its own board ('apply-removal')."""
    t = R.Table(human=True, extra=["--human-pass-secs", "0.2"])
    t.start()
    try:
        sid = t.onto(C, SHUTTLE)
        t.keys[S] = t.call("POST", "/api/seat/claim", {"name": S}, key="dev-" + S)[1].get("key", "")
        ev1 = len(t.events(0))
        t.call("POST", "/api/chat", {"by": S, "text": "I cast He's Dead, Jim on Claude's Class-F Shuttlecraft"}, key=t.keys[S])
        rem = [e for e in t.events(ev1) if e.get("type") == "attention" and e.get("kind") == "removal" and e.get("addressee") == C]
        check(rem and "can't target it" in str(rem[-1].get("illegal")), "Sam says it aloud: Claude's removal notice says He's Dead, Jim can't target the Class-F",
              rem[-1:] or t.events(ev1)[-3:])
        c, d = t.act(C, "effect", kind="apply-removal")
        check(c == 400 and "can't target it" in str(d.get("error")) and t.perm(C, SHUTTLE) is not None and t.perm(C, SHUTTLE)["id"] == sid,
              "…and Claude applying it is refused: the Shuttlecraft stays", (c, d))
    finally:
        t.stop()


SECTIONS = [("D discover: an engine seat", discover_engine),
            ("D discover: a driven seat is asked", discover_human),
            ("D discover: on attack, and Data's second draw", discover_attack_and_draw),
            ("S a Saga entering by any route", saga_routes),
            ("X exile from hand; chapter IV", exile_from_hand),
            ("T creature targets by current type", target_types),
            ("P Astute Terraformer", terraformer),
            ("K kicker sacrifice is not the target", kicker),
            ("table: through the seats' own keys", table),
            ("table: a person says the removal aloud", table_spoken)]

if __name__ == "__main__":
    only = os.environ.get("R1117_ONLY")
    for title, fn in SECTIONS:
        if only and not any(title.split()[0] == k or k.lower() in title.lower() for k in only.split("|")):
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
