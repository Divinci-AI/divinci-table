"""Game retro 2026-11-28: a mana ability a card GIVES to creatures (Rok-Tahk: 'Creatures you control have "{T}: Add {G}{G}."') was "by hand".

A player on the phone could not tap creatures to pay. Now the creatures that have such an ability make mana: in the engine's own payment (so a
bot uses it), by the page's tap into the pool, and as chosen sources. Summoning sickness holds (haste lifts it), a tapped creature gives nothing,
the ability goes when the giving card leaves, and mana limited to some use (Ambulatory Reactor: artifacts only) pays nothing else.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_grantmana_test.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402

ROK, REACTOR = "Rok-Tahk, Budding Scientist", "Ambulatory Reactor"
BIG = "Dr. Joseph M'Benga"                       # {2}{G}{G}
for n in (ROK, BIG, "Mugato", "Horta", "Astute Terraformer", "Isolinear Processor"):
    R.POOL.setdefault(n, 6)
DECK = R.deck_file("Michael-grant")
R.DECK_MICHAEL, R.DECK_CLAUDE = DECK, R.deck_file("Claude-grant")
check, player = R.check, R.player
R.CARDS.setdefault(REACTOR, {"name": REACTOR, "manaCost": "{4}", "types": ["Artifact", "Creature"], "subtypes": ["Borg"], "power": "2", "toughness": "2",   # (a commander-deck card)
                             "text": 'Artifact creatures you control have "{T}: Add {C}. Spend this mana only to cast an artifact spell or activate an ability of an artifact source."'})
M, C = "Michael", "Claude"


def seat(*names, sick=()):
    """A seat with exactly these permanents (not summoning sick unless named in `sick`) and an empty hand."""
    p = player.VirtualPlayer(DECK, "Probe", seed=1)
    p.hand.clear()
    p.battlefield.clear()
    for n in names:
        p.battlefield.append(player.Perm(R.CARDS[n], sick=n in sick))
    return p


def one(p, name):
    return next(x for x in p.battlefield if x.name == name)


def made(p, name, **kw):
    return [cols for src, cols in p.sources(**kw) if src.name == name]


def spell(cost, *types, name="Test Spell"):
    return {"name": name, "manaCost": cost, "types": list(types), "text": "", "subtypes": []}


def refused(fn):
    try:
        fn()
    except player.IllegalAction as e:
        return str(e)
    return ""


def engine():
    p = seat(ROK, "Mugato", "Horta", sick=("Horta",))
    check(made(p, "Mugato") == ["G", "G"] and made(p, ROK) == ["G", "G"], "a creature taps for {G}{G} (Rok-Tahk too)", p.sources())
    check(made(p, "Horta") == [], "a summoning-sick creature gives nothing", p.sources())
    one(p, "Horta").temp_kw = ("Haste",)
    check(made(p, "Horta") == ["G", "G"], "haste lets it", p.sources())
    one(p, "Mugato").tapped = True
    check(made(p, "Mugato") == [], "a tapped creature gives nothing")
    one(p, "Mugato").tapped = False
    pay = p.plan_payment("{3}{G}")
    check(pay is not None and len({x.id for x in pay}) == 2, "two creatures pay {3}{G}", pay)
    check(p.plan_payment("{G}{W}") is None, "GG is not white")
    p.battlefield.remove(one(p, ROK))
    check(p.sources() == [], "the giving card left: no mana", p.sources())

    p = seat(ROK, "Mugato", "Forest", "Forest")
    pay = p.plan_payment("{1}{G}")
    check(pay is not None and sorted(x.name for x in pay) == ["Forest", "Forest"], "lands pay first: creatures stay free to fight", [x.name for x in pay or []])
    pay = p.plan_payment("{4}")
    check(pay is not None and any(x.is_("Creature") for x in pay), "creatures are used when the lands are not enough", [x.name for x in pay or []])
    mug = one(p, "Mugato")
    pay = p.plan_payment("{G}{G}", only={mug.id})
    check(pay is not None and {x.id for x in pay} == {mug.id}, "the chosen creature pays", pay)
    with player.paying_first([mug.id]):
        pay = p.plan_payment("{G}{G}")
    check(pay is not None and {x.id for x in pay} == {mug.id}, "what was in the pool pays first", [x.name for x in pay or []])

    # a creature with its own mana ability uses one of the two, never both
    p = seat(ROK, "Plains")
    own = player.Perm({"name": "Blue Dork", "types": ["Creature"], "subtypes": [], "text": "{T}: Add {U}.", "power": "1", "toughness": "1"}, sick=False)
    p.battlefield.append(own)
    p.battlefield.remove(one(p, "Plains"))
    check(p.plan_payment("{U}") is not None and p.plan_payment("{G}{G}") is not None, "either ability can be used", p.sources())
    check(p.plan_payment("{U}{G}") is not None, "Rok-Tahk (GG) and the dork (U) pay together")
    p.battlefield.remove(one(p, ROK))
    p.battlefield.append(player.Perm(R.CARDS[ROK], sick=True))
    check(p.plan_payment("{U}{G}") is None and len(p.sources()) == 2, "one tap, one ability", p.sources())

    # other wordings of the same grant
    giver = {"name": "Any Colour Giver", "types": ["Enchantment"], "subtypes": [], "text": 'Creatures you control have "{T}: Add one mana of any color."'}
    p = seat("Mugato")
    p.battlefield.append(player.Perm(giver, sick=False))
    check(p.plan_payment("{W}") is not None and p.plan_payment("{W}{U}") is None, "'one mana of any color' granted: one mana", p.sources())

    # limited mana: Ambulatory Reactor gives artifact creatures {C} for artifacts only
    p = seat(REACTOR, "Mugato")
    check(made(p, "Mugato") == [], "a non-artifact creature is given nothing", p.sources())
    check(p.plan_payment("{1}", spend=player.spend_on("cast", spell("{1}", "Artifact"))) is not None, "limited mana casts an artifact spell")
    check(p.plan_payment("{1}", spend=player.spend_on("cast", spell("{1}", "Creature"))) is None, "…not a creature spell")
    check(p.plan_payment("{1}", spend=player.spend_on("ability", {"types": ["Artifact"]})) is not None, "…and an artifact's ability")
    check(p.plan_payment("{1}", spend=player.spend_on("ability", {"types": ["Creature"]})) is None, "…not another ability")
    check(p.plan_payment("{1}") is None, "…and no cost of any other kind (ward, a tax)")
    p.hand.append(spell("{1}", "Creature", name="Plain Creature"))
    p.hand.append(spell("{1}", "Artifact", "Creature", name="Machine"))
    check([c["name"] for _, c, _, _ in p.castable()] == ["Machine"], "only the artifact is castable", [o[0] for o in p.castable()])
    p = seat("Isolinear Processor")
    check(p.plan_payment("{1}", spend=player.spend_on("cast", spell("{1}", "Instant"))) is None, "a card's OWN limited mana is kept to its use too")

    # swapping a payment keeps to the limit and may use a granted ability
    p = seat(ROK, "Mugato", "Forest")
    p.hand.append(spell("{G}", "Instant"))
    pay = p.plan_payment("{G}", spend=("cast", ("Instant",)))
    p.spend(pay)
    f, mug = one(p, "Forest"), one(p, "Mugato")
    p.swap_payment(f"#{f.id}", f"#{mug.id}")
    check(mug.tapped and not f.tapped, "a land's payment can be swapped to a creature")
    p = seat(REACTOR, "Forest")
    p.spend(p.plan_payment("{1}", spend=("cast", ("Creature",))))
    f, rx = one(p, "Forest"), one(p, REACTOR)
    check(refused(lambda: p.swap_payment(f"#{f.id}", f"#{rx.id}")) != "", "no swap onto mana that may not pay for it")

    import card_coverage
    for n in (ROK, REACTOR):
        check(not any("have \"{T}" in ln for ln in card_coverage.by_hand_lines(R.CARDS[n])), f"{n}: no longer 'by hand'", card_coverage.by_hand_lines(R.CARDS[n]))


def table():
    t = R.Table()
    try:
        t.start()
        t.turn(M)
        t.onto(M, ROK)
        mug = t.onto(M, "Mugato")
        s = t.state(M)
        x = next(q for q in s["permanents"] if q["id"] == mug)
        check((x.get("mana") or [{}])[0].get("add") == ["G", "G"] and "Rok-Tahk" in str(x.get("mana")), "the page is told what the creature taps for", x.get("mana"))
        check(s["mana_sources"] == [], "sick creatures are no sources", s["mana_sources"])
        c, d = t.act(M, "tap", ref=f"#{mug}", for_mana=True)
        check(c != 200 and "summoning sickness" in str(d), "a sick creature can't tap for mana", d)
        third = t.onto(M, "Astute Terraformer")
        t.turn(C)
        t.turn(M)
        rok = t.perm(M, ROK)["id"]
        t.hand(M, BIG)
        card = next(h for h in t.state(M)["hand"] if h["name"] == BIG)
        check(card.get("can_cast") is True, "castable with creature mana only (no lands)", card)
        legal = t.legal(M)
        check(any(a["action"] == "cast" and a["body"].get("name") == BIG for a in legal.get("actions") or []), "a bot is offered the cast", str(legal)[:300])
        # the page's road: tap into the pool, give it back, cast naming what was tapped
        for i in (mug, third):
            c, d = t.act(M, "tap", ref=f"#{i}", for_mana=True, announce=True)
            check(c == 200 and next(q for q in t.state(M)["permanents"] if q["id"] == i)["tapped"], "direct activation taps a creature", d)
        for i in (mug, third):
            c, d = t.act(M, "untap", ref=f"#{i}")
            check(c == 200, "the pool is given back", d)
        c, d = t.act(M, "cast", name=BIG, pay_first=[f"#{mug}", f"#{third}"])
        check(c == 200, "cast, paid by the creatures", d)
        tapped = {q["id"] for q in t.state(M)["permanents"] if q["tapped"]}
        check(tapped == {mug, third}, "the pooled creatures paid, and no other", (tapped, mug, third, rok))
        t.settle_setup()
        # the giving card leaves
        t.turn(C)
        t.turn(M)
        c, d = t.call("POST", "/api/brain/destroy", {"seat": M, "ref": f"#{rok}"})
        check(c == 200 and t.perm(M, ROK) is None, "set-up: Rok-Tahk leaves", d)
        check(t.perm(M, "Mugato").get("mana") is None and t.state(M)["mana_sources"] == [], "its ability goes with it", t.state(M)["mana_sources"])
        c, d = t.act(M, "tap", ref=f"#{mug}", for_mana=True, given=True)      # (a page a moment behind still offers it)
        check(c != 200 and "no mana ability" in str(d) and not t.perm(M, "Mugato")["tapped"], "and the tap for mana is refused", d)
    finally:
        t.stop()


if __name__ == "__main__":
    for title, fn in (("engine", engine), ("table", table)):
        if os.environ.get("GM_ONLY") and os.environ["GM_ONLY"] not in title:
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            import traceback
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
