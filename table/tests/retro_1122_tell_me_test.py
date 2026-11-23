"""Game retro 2026-11-22: Tell Me What You See ({1}{B} Enchantment): "When this enchantment enters, target opponent may have you draw a card.
If they don't, they lose 4 life and you surveil 1. Whenever you face a dilemma, you may return this enchantment to its owner's hand. (You face a
dilemma as you choose one or more modes for a spell or ability.)"

Seen at the table: Michael cast it; the table parked both sentences "By hand" on HIS side (the enter branch for "you draw a card" even handed
Michael the draw outright), and Claude — the named opponent, an AI seat with its own key — was never asked anything: Michael announced the draw
in chat and the judge applied it by hand. Now the NAMED OPPONENT answers, through the same yes/no option question "pay, or it is countered" parks
on a driven seat's page (the human's hand page shows it the same way): allow, and the caster draws ("Claude lets Michael draw a card."); refuse,
and the opponent's own 4 life goes through the engine (the `life` event, 0 or less a lost game) while the caster's surveil parks on the caster
(the "existing surveil helper": its page shows the top cards, it answers with a `surveil`). An opponent nobody drives decides by its own policy
(tmwys_wants_draw): it would rather give a card than pay 4 life, and pays to refuse only on a total at least 4x the refusal. The dilemma half
runs on the EXISTING dilemma hook (face_dilemma, called wherever a modal spell or ability resolves): "you may return this enchantment to its
owner's hand" now has a runner — a driven seat answers yes/no, an engine seat takes it. The target is named at cast, as every other "target
opponent" is (card_slots: players_only, side opp).

The engine on its own first (seeded seats), then one real table on a free port through the seats' own keys.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1122_tell_me_test.py
    R1122_ONLY="engine|table"   only the sections whose title names one of these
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

TM = "Tell Me What You See"
CD = "Command Decision"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({TM: 6, CD: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1122"), R.deck_file("Claude-1122")
check, CARDS = R.check, R.CARDS
M, C, S = "Michael", "Claude", "Sam"
ALLOW_LBL, REFUSE_LBL = "draw a card", "you lose 4 life"


def card(n):
    return dict(CARDS[n])


def seat(name, seed, asks=False):
    v = player.VirtualPlayer(R.DECK_MICHAEL, name, seed=seed)
    v.hand.clear()
    v.turn = 1
    if asks:
        v.__dict__["asks"] = True
    return v


def cast_tm(caster, opp_name=None):
    """The enchantment joins the caster's hand and is cast at `opp_name` ({"player": ...}, as resolve_aim wants it) — or with no target named."""
    c = card(TM)
    caster.hand.append(c)
    return caster.cast("x", c, [], False, lambda *a: None, aim=[{"player": opp_name}] if opp_name else None)


def wants_draw(life, lose_n=4):
    """The engine's own policy, read on a scratch seat: the ONE place the threshold lives."""
    v = player.VirtualPlayer.__new__(player.VirtualPlayer)
    v.life = life
    return v.tmwys_wants_draw(lose_n)


def engine_driven():
    check(player.card_slots(card(TM))[:1] == [{"side": "opp", "kinds": [], "players_only": True, "player_ok": True, "optional": False,
                                              "label": "the opponent who may let you draw"}],
          "the target names a PLAYER at cast, like every other target-opponent spell (Vengeance Mission's damage-opp slot)",
          player.card_slots(card(TM)))
    dam = player.card_slots({"name": "x", "types": ["Sorcery"], "text": "deals 4 damage to target opponent."})[0]
    mine = [player.card_slots(card(TM))[0].get(k) for k in ("side", "players_only", "player_ok", "optional")]
    theirs = [dam.get(k) for k in ("side", "players_only", "player_ok", "optional")]
    check(mine == theirs, "…and its slot has exactly the four keys a damage-to-opponent spell's has", (mine, theirs))

    # the named opponent is ASKED, on its own seat; the caster is asked nothing, and never draws first
    a, b = seat(M, 1, asks=True), seat(C, 2, asks=True)
    player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
    a.library[:] = [card("Island")]
    a.hand.append(card("Island"))                           # one card in hand, so a stray draw would show
    said = cast_tm(a, C)
    pend = b.__dict__.get("pending_choices") or []
    check(len(a.hand) == 1 and not a.__dict__.get("pending_surveil") and b.life == 20,
          "…before the answer: the caster owes no look and nothing is drawn; the opponent is alive and untouched", (len(a.hand), b.life))
    check(len(pend) == 1 and pend[0]["kind"] == "option" and pend[0]["source"] == TM and len(pend[0]["options"]) == 2
          and ALLOW_LBL in pend[0]["options"][0]["label"] and REFUSE_LBL in pend[0]["options"][1]["label"],
          "Claude (the NAMED OPPONENT, a seat with a key) is asked: allow the draw, or pay: two options, named by the spell", pend)
    check(not (a.__dict__.get("pending_choices") or []), "…and Michael, the caster, is asked nothing", a.__dict__.get("pending_choices"))
    check(any("I'm choosing" in x for x in [o.get("text") for o in b.__dict__.get("outbox", [])]),
          "…and the choosing is said in Claude's own voice", [o.get("text") for o in b.__dict__.get("outbox", [])])
    out = b.resolve_choice(pend[0], [{"option": 0}])
    check(any("Claude lets Michael draw a card." in x for x in out), "Claude allows: the line names both by name (the logged decision)", out)
    check([x["name"] for x in a.hand].count("Island") == 2, "…Michael drew HIS one card (the seeded top of his library)", [x["name"] for x in a.hand])
    check(b.life == 20 and not (b.__dict__.get("pending_choices") or []) and not a.__dict__.get("pending_surveil"),
          "…and Claude pays nothing, and owes nothing", (b.life, b.__dict__.get("pending_choices")))

    # the refusal: the OPPONENT's own 4 life, through the engine; the CASTER's surveil parks on the caster
    a, b = seat(M, 3, asks=True), seat(C, 4, asks=True)
    player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
    a.library[:] = [card("Mountain")]
    said = cast_tm(a, C)
    pend = b.__dict__.get("pending_choices") or []
    out = b.resolve_choice(pend[0], [{"option": 1}])
    check(any("Claude refuses, and loses 4 life; Michael surveils 1." in x for x in out), "Claude refuses: the line says the loss and the look", out)
    check(b.life == 16, "…Claude is at 16 (20 - 4): its own life, the engine's one writer", b.life)
    check(any(o.get("kind") == "life" and o.get("delta") == -4 for o in b.__dict__.get("outbox", [])),
          "…and the loss left on the table's own channel (the `life` event drain)", [o.get("kind") for o in b.__dict__.get("outbox", [])])
    check(a.__dict__.get("pending_surveil") == 1, "…and Michael's surveil is PARKED on Michael (its page shows the top card)", a.__dict__.get("pending_surveil"))
    out2 = a.finish_look("surveil", 1, ["Mountain"])
    check(b.life == 16 and [c_["name"] for c_ in a.graveyard] == ["Mountain"] and not a.__dict__.get("pending_surveil"),
          "…Michael surveils the Mountain away, like any engine-run look", (out2, [c_["name"] for c_ in a.graveyard]))


def engine_policy():
    # an opponent nobody drives: its own policy, at once — 20 life is a very high total, so it pays to refuse
    a, b = seat(M, 5), seat(C, 6)
    player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
    said = cast_tm(a, C)
    check(b.life == 16 and any("Claude refuses, and loses 4 life; Michael surveils 1." in (x.get("text") or "") for x in b.__dict__.get("outbox", [])),
          "at 20 life the engine's Claude refuses: the line said from ITS seat, and the look parked on Michael", (b.life, [x.get("text") for x in b.__dict__.get("outbox", [])]))
    check(not (b.__dict__.get("pending_choices") or []) and a.__dict__.get("pending_surveil") == 1,
          "…nothing parked on the engine seat, and the caster's look parks", (b.__dict__.get("pending_choices"), a.__dict__.get("pending_surveil")))
    # below the threshold it gives the card rather than pay: 12, 15
    for life in (12, 15):
        a, b = seat(M, 7), seat(C, 8)
        player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
        b.life = life
        said = cast_tm(a, C)
        check(b.life == life and len(a.hand) == 1 and
              any("Claude lets Michael draw a card." in (x.get("text") or "") for x in b.__dict__.get("outbox", [])),
              f"at {life} life the engine's Claude allows, at once, and says so from its own seat", (b.life, len(a.hand), [x.get("text") for x in b.__dict__.get("outbox", [])]))
    # the threshold itself: 4x what refusing costs (16 at the default) — and no question is ever parked on an engine seat
    check(wants_draw(15) and not wants_draw(16) and not wants_draw(24) and wants_draw(8),
          "the policy line, as documented: allow below 16 (4x the refusal), pay above it", (wants_draw(15), wants_draw(16)))
    a, b = seat(M, 9), seat(C, 10)
    player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
    a.library[:] = []
    said = cast_tm(a)
    check("Claude has answered" in said, "no target named: an engine caster's offer goes to its (first) opponent all the same", said)


def engine_fallthrough():
    # no opponents known (a scratch engine test, a seat alone): the offer is said by hand and NOTHING is drawn, by either seat
    player.OPPONENTS[0] = None
    a, b = seat(M, 11), seat(C, 12)
    said = cast_tm(a, C)
    check("isn't a seat the engine can ask: settle the offer by hand" in said and len(a.hand) == 0 and b.life == 20
          and not (b.__dict__.get("pending_choices") or []) and not a.__dict__.get("pending_surveil"),
          "the opponent isn't reachable: by hand, nothing drawn, nothing asked", (said, len(a.hand), b.life))
    # and a target that is not the opponent it was named with (left play? never a seat's name the engine knows) says the same
    a, b = seat(M, 13), seat(C, 14)
    said = cast_tm(a, "Sam")
    check("isn't a seat the engine can ask" in said and b.life == 20, "a name that isn't a seat the engine knows: by hand, nothing happens", (said, b.life))
    # …and the whole ENTER line is one the engine carries, where the old code handed the caster the draw (the live bug's wrong half)
    player.OPPONENTS[0] = lambda n_: [o for o in (a, b) if o.name != n_]
    check(player.VirtualPlayer.can_run(a, "target opponent may have you draw a card ||else|| they lose 4 life and you surveil 1", TM),
          "the enter line is carried by the engine (can_run), so it is never parked or drawn outright", card(TM)["text"])


def dilemma():
    # the engine's controller: the return, at once
    a, b = seat(M, 17), seat(C, 18)
    p = player.Perm(card(TM), sick=False)
    a.battlefield.append(p)
    cd = card(CD)
    a.hand.append(cd)

    def draw_mode(card_, spec):
        return [spec[1][1]]                                  # "Draw a card."

    said = a.cast("x", cd, [], False, lambda *aa: None, draw_mode)
    check("Tell Me What You See returns to my hand." in said and p not in a.battlefield and any(x["name"] == TM for x in a.hand),
          "a dilemma (Command Decision's modes): the engine's Michael takes the enchantment back, at no cost", said)
    # the driven controller is asked, and refuses to return it
    a, b = seat(M, 19, asks=True), seat(C, 20)
    p = player.Perm(card(TM), sick=False)
    a.battlefield.append(p)
    a.hand.append(card(CD))
    said = a.cast("x", a.hand[-1], [], False, lambda *aa: None, draw_mode)
    pend = a.__dict__.get("pending_choices") or []
    check(len(pend) == 1 and pend[0]["source"] == TM and [o["label"] for o in pend[0]["options"]] ==
          ["Return Tell Me What You See to my hand", "Keep it on the battlefield"],
          "a driven controller is asked on its page: take it back, or keep it", pend)
    out = a.resolve_choice(pend[0], [{"option": 1}])
    check(any("I keep Tell Me What You See." in x for x in out) and p in a.battlefield, "…keeps it: the enchantment stays", (out, p in a.battlefield))
    # …and taking it
    a, b = seat(M, 21, asks=True), seat(C, 22)
    p = player.Perm(card(TM), sick=False)
    a.battlefield.append(p)
    a.hand.append(card(CD))
    a.cast("x", a.hand[-1], [], False, lambda *aa: None, draw_mode)
    pend = a.__dict__.get("pending_choices") or []
    out = a.resolve_choice(pend[0], [{"option": 0}])
    check(p not in a.battlefield and any(x["name"] == TM for x in a.hand), "…takes it: off the battlefield, into its hand", (out, [x["name"] for x in a.hand]))
    check(player.effect_known("you may return this enchantment to its owner's hand", TM, aimed=False),
          "the dilemma clause is one the engine carries (coverage)", "you may return this enchantment to its owner's hand")
    check(player.effect_known("target opponent may have you draw a card ||else|| they lose 4 life and you surveil 1", TM),
          "the enter line is one the engine carries", "target opponent may have you draw a card ||else|| they lose 4 life and you surveil 1")


def table():
    t = R.Table()
    t.start()                                             # Michael's main 1
    try:
        t.lands(M, 3, "Swamp")
        t.lands(M, 3, "Plains")
        hand0 = len(t.state(M).get("hand", []))
        t.hand(M, TM)
        t.hand(M, TM)
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=TM, targets=[{"player": C}])
        check(c == 200 and t.perm(M, TM) is not None, "Michael casts it on Claude: the enchantment is on the battlefield", (c, d))
        hand1 = len(t.state(M).get("hand", []))
        check(hand1 == hand0 + 2 - 1, "…and Michael did NOT draw first (the live bug handed him the draw outright)", (hand0, hand1))
        pend = t.state(C).get("pending_choices") or []
        opts = [o["label"] for o in (pend[0].get("slot", {}).get("options") or [])] if pend else []
        check(len(pend) == 1 and pend[0]["source"] == TM and len(opts) == 2 and any(ALLOW_LBL in x for x in opts) and any(REFUSE_LBL in x for x in opts),
              "Claude (the AI seat, its own key) is asked on its hand page: two options, named by the spell", (pend, opts))
        check(not (t.state(M).get("pending_choices") or []), "…and Michael's page is asked nothing", t.state(M).get("pending_choices"))
        # Claude decides BY POLICY, through its own key: at 20 life the policy pays to refuse
        take = wants_draw(t.lifeof(C))
        check(not take, "the engine's policy (wants_draw) read on Claude's real total: refuse at 20", (t.lifeof(C), take))
        if pend:
            c, d = t.call("POST", "/api/brain/choose", {"seat": C, "id": pend[0]["id"], "target": {"at": C, "ref": "opt:1"}},
                          key=t.keys[C])
            check(c == 200, "Claude answers through its own key", (c, d))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check("Claude refuses, and loses 4 life; Michael surveils 1." in text,
              "the table's log names the refusal by name", text[-700:])
        check(t.lifeof(C) == 16, "…Claude is at 16", t.lifeof(C))
        st_m = t.state(M)
        check(st_m.get("pending_surveil") == 1 and st_m.get("surveil_cards"),
              "…Michael, the CASTER, owes the look: his page shows the top card", (st_m.get("pending_surveil"), st_m.get("surveil_cards")))
        c2, d2 = t.act(M, "surveil", graveyard=[])
        check(c2 == 200 and not (t.state(M).get("pending_surveil")),
              "Michael keeps the top card where it was (the surveil is his)", (c2, d2))
        # a LOWER total gives the card: Claude at 12 allows, and Michael draws
        t.call("POST", "/api/brain/life", {"seat": C, "player": C, "delta": -4}, host=True)
        t.hand(M, TM)
        hand_a = len(t.state(M).get("hand", []))
        ev1 = len(t.events(0))
        c3, d3 = t.act(M, "cast", name=TM, targets=[{"player": C}])
        check(c3 == 200, "…a second Tell Me What You See, at Claude's 12 life", (c3, d3))
        pend = t.state(C).get("pending_choices") or []
        check(bool(wants_draw(t.lifeof(C))), "the policy allows at 12", (t.lifeof(C), wants_draw(t.lifeof(C))))
        if pend:
            c4, d4 = t.call("POST", "/api/brain/choose", {"seat": C, "id": pend[0]["id"], "target": {"at": C, "ref": "opt:0"}}, key=t.keys[C])
            check(c4 == 200, "Claude allows through its key", (c4, d4))
        text = " ".join(e.get("text") or "" for e in t.events(ev1) if e.get("type") == "say")
        check("Claude lets Michael draw a card." in text, "…and the log names the allowance by name", text[-600:])
        check(len(t.state(M).get("hand", [])) == hand_a, "Michael's hand holds exactly the card Claude drew him (the cast's own copy out of it)", (hand_a, t.state(M).get("hand", [])))
        check(t.lifeof(C) == 12, "…and Claude pays nothing", t.lifeof(C))
        # the dilemma: a modal cast parks the return question on the CASTER's page; the return is the caster's call.
        # BOTH copies on the battlefield hear it (one question each: two casts, two copies).
        t.hand(M, CD)
        ev2 = len(t.events(0))
        c5, d5 = t.act(M, "cast", name=CD, modes=[2])
        check(c5 == 200, "Michael casts a modal spell (Command Decision, mode 2): a dilemma", (c5, d5))
        pend = t.state(M).get("pending_choices") or []
        opts = [o["label"] for o in (pend[0].get("slot", {}).get("options") or [])] if pend else []
        check(len(pend) == 2 and all(x["source"] == TM for x in pend) and opts == ["Return Tell Me What You See to my hand", "Keep it on the battlefield"],
              "Michael (the caster) is asked on HIS page to take it back, one question per copy on the battlefield", (len(pend), opts))
        for it in pend:
            c6, d6 = t.call("POST", "/api/brain/choose", {"seat": M, "id": it["id"], "target": {"at": M, "ref": "opt:0"}}, key=t.keys[M])
            check(c6 == 200, "Michael takes one back", (c6, d6))
        text = " ".join(e.get("text") or "" for e in t.events(ev2) if e.get("type") == "say")
        check(text.count("Tell Me What You See returns to my hand.") == 2 and t.perm(M, TM) is None,
              "…both copies are in Michael's hand, off the battlefield", (text[-500:], t.perm(M, TM)))
    finally:
        t.stop()


SECTIONS = [("engine: the named opponent is asked (allow; refuse)", engine_driven), ("engine: an AI seat's own policy", engine_policy),
            ("engine: the fallthroughs (no opponents; names it doesn't know)", engine_fallthrough), ("engine: the dilemma return", dilemma),
            ("table: through the seats' own keys", table)]

if __name__ == "__main__":
    only = os.environ.get("R1122_ONLY")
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
