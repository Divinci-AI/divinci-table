"""Game retro 2026-11-28: Stray from History ("Rewrite the Past — Return one or two target creature and/or Spacecraft cards from your graveyard
to your hand") never asked which cards to return.

Any "Return (up to N | one or two | N) target <kind> card(s) from your graveyard to your hand / the battlefield" now names its cards: one slot per
card, the right kinds from the caster's own graveyard, "up to" may name none, one card is never named twice (two copies are two cards), and a
card that has gone by resolution is skipped. A bot names the dearest first and never stalls.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_recall_test.py
"""
from __future__ import annotations

import ast
import os
import re
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402

STRAY, SHIP = "Stray from History", "Class-F Shuttlecraft"
for n in (STRAY, SHIP, "Mugato", "Horta", "Fugitive Listener", "Plasma Cascade"):
    R.POOL[n] = 6
DECK = R.deck_file("Michael-recall")
R.DECK_MICHAEL, R.DECK_CLAUDE = DECK, R.deck_file("Claude-recall")
check, player = R.check, R.player
M, C = "Michael", "Claude"
UP2 = "Return up to two target creature cards from your graveyard to your hand"
ONE2 = "Return one or two target creature and/or Spacecraft cards from your graveyard to your hand"


def server_part():
    """The table server's own functions for choosing cards, taken from server.py (importing it would start a server), with a one-seat table."""
    want = {"aim_candidates", "zone_candidates", "resolve_aim", "first_legal_aim", "next_slot", "answer_choice", "settle_choices", "recheck_picks",
            "_pick_still_legal", "_is_fight", "spell_fits"}
    body = [n for n in ast.parse((HERE / "server.py").read_text()).body if getattr(n, "name", None) in want]
    ns = {"VPS": {}, "re": re, "sys": sys, "player": player, "seat": lambda n: next((k for k in ns["VPS"] if k.lower() == str(n).lower()), None),
          "is_out": lambda n: False, "teammates": lambda n: (), "pay_ward": lambda *a: [], "emit": lambda *a, **k: None, "HUMANS": [], "turn_order": lambda: list(ns["VPS"])}
    exec(compile(ast.Module(body=body, type_ignores=[]), "server.py", "exec"), ns)
    return types.SimpleNamespace(VPS=ns["VPS"], **{k: ns[k] for k in want})


server = server_part()


def card(n):
    return R.CARDS[n]


def seat(*grave, asks=True):
    p = player.VirtualPlayer(DECK, M, seed=1)
    p.hand.clear()
    p.battlefield.clear()
    p.graveyard.extend(card(n) for n in grave)
    p.__dict__["asks"] = asks
    server.VPS.clear()
    server.VPS[M] = p
    return p


def refused(fn):
    try:
        fn()
    except player.IllegalAction as e:
        return str(e)
    return ""


def names(cards):
    return sorted(c["name"] for c in cards)


def slots():
    stray = card(STRAY)
    mode = player.modal_options(stray)[1][0]
    s = player.card_slots(stray, mode)
    check(len(s) == 2 and [x["optional"] for x in s] == [False, True] and all(x["zone"] == "graveyard" and x["side"] == "own" for x in s), "one or two: two slots, the first required", s)
    for text, want in ((UP2, [True, True]), (UP2.replace("up to two", "two"), [False, False]), (UP2.replace("up to two", "up to three"), [True] * 3),
                       ("Return up to one target creature card from your graveyard to your hand", [True]),
                       ("Return target creature card from your graveyard to your hand", [False]),
                       ("Return up to two target creature cards with mana value 3 or less from your graveyard to the battlefield", [True, True])):
        got = player.card_slots({"name": "x", "types": ["Sorcery"]}, text)
        check([x["optional"] for x in got] == want, f"{text[:50]}…: {len(want)} slot(s)", got)
    seat("Mugato", SHIP, "Plains", "Horta")
    got = [c["card"] for c in server.aim_candidates(M, s[0])]
    check(sorted(got) == sorted(["Mugato", SHIP, "Horta"]), "creature and Spacecraft cards only", got)
    mvs = [float(card(n).get("manaValue") or 0) for n in got]
    check(mvs == sorted(mvs, reverse=True), "the dearest first", list(zip(got, mvs)))


def resolution():
    s = player.card_slots(card(STRAY), player.modal_options(card(STRAY))[1][0])
    pick = lambda n: {"at": M, "card": n}
    for wanted, back in (([pick("Mugato"), pick("Horta")], ["Horta", "Mugato"]), ([pick("Mugato")], ["Mugato"]), ([pick("Mugato"), {}], ["Mugato"])):
        p = seat("Mugato", "Horta", "Plains")
        p.run_effects(None, ONE2 + ".", aim=server.resolve_aim(M, s, wanted, True))
        check(names(p.hand) == back and len(p.graveyard) == 3 - len(back), f"returns {back}", (names(p.hand), names(p.graveyard)))
    p = seat("Mugato", "Horta")
    why = refused(lambda: server.resolve_aim(M, s, [], True))
    check("name what" in why, "one or two: none named is refused", why)
    why = refused(lambda: server.resolve_aim(M, s, [pick("Mugato"), pick("Mugato")], True))
    check("already named" in why, "one card can't be named twice", why)
    p = seat("Mugato", "Mugato")
    p.run_effects(None, ONE2 + ".", aim=server.resolve_aim(M, s, [pick("Mugato"), pick("Mugato")], True))
    check(names(p.hand) == ["Mugato", "Mugato"] and not p.graveyard, "two copies are two cards", (names(p.hand), names(p.graveyard)))
    p = seat("Mugato", "Mugato")
    two = player.card_slots({"name": "x", "types": ["Sorcery"]}, UP2.replace("up to two", "two"))
    tg = server.first_legal_aim(M, two)
    check(tg is not None and len(tg) == 2 and len(server.resolve_aim(M, two, tg, True)) == 2, "an agent's listed cast may name both copies", tg)
    p = seat("Mugato", "Horta")
    aim = server.resolve_aim(M, s, [pick("Mugato"), pick("Horta")], True)
    p.graveyard.remove(card("Mugato"))
    said, left = p.run_effects(None, ONE2 + ".", aim=aim)
    check(names(p.hand) == ["Horta"] and not left, "one gone by resolution: the other still returns", (said, left, names(p.hand)))
    p = seat("Mugato", "Horta")
    p.run_effects(None, "Return up to two target creature cards from your graveyard to the battlefield.", aim=server.resolve_aim(M, s, [pick("Mugato"), pick("Horta")], True))
    check(sorted(x.name for x in p.battlefield) == ["Horta", "Mugato"], "to the battlefield", [x.name for x in p.battlefield])
    check(p.can_run(ONE2 + ".") and p.can_run(UP2 + "."), "the table can run both wordings")


def asked():
    """A trigger's question: asked one card at a time, as the page and a bot answer it."""
    def ask(*grave, text=UP2):
        p = seat(*grave)
        p.run_effects(None, text + ".")
        return p, (p.__dict__.get("pending_choices") or [None])[0]

    def answer(p, name):
        it = p.pending_choices[0]
        return server.answer_choice(M, it, {"at": M, "card": name} if name else {})

    opts = lambda p: sorted(o["card"] for o in server.aim_candidates(M, p.pending_choices[0]["slot"]))
    p, it = ask("Mugato", "Horta")
    check(it is not None and it["slot"].get("optional") and opts(p) == ["Horta", "Mugato"], "asked, may be skipped", it)
    answer(p, "")
    check(not p.pending_choices and not p.hand and len(p.graveyard) == 2, "up to two: none", names(p.hand))
    p, _ = ask("Mugato", "Horta")
    answer(p, "Mugato")
    check(opts(p) == ["Horta"] and "already" not in str(p.pending_choices), "the second question leaves out what is named", opts(p))
    why = refused(lambda: answer(p, "Mugato"))
    check(why and p.pending_choices, "naming it again is refused; the question waits", why)
    answer(p, "")
    check(names(p.hand) == ["Mugato"] and not p.pending_choices, "that's all: one", names(p.hand))
    p, _ = ask("Mugato", "Horta")
    answer(p, "Mugato"); answer(p, "Horta")
    check(names(p.hand) == ["Horta", "Mugato"], "two", names(p.hand))
    p, _ = ask("Mugato", "Mugato")
    answer(p, "Mugato"); answer(p, "Mugato")
    check(names(p.hand) == ["Mugato", "Mugato"], "two copies", names(p.hand))
    # only one card for "one or two": the table never waits on the second
    p, _ = ask("Mugato", text=ONE2)
    server.emit = lambda *a, **k: None
    server.settle_choices()
    check(names(p.hand) == ["Mugato"] and not p.pending_choices, "one card only: taken, and done", (names(p.hand), p.__dict__.get("pending_choices")))
    p, _ = ask("Plains")
    server.settle_choices()
    check(not p.pending_choices and not p.hand, "no such card: nothing to ask", p.__dict__.get("pending_choices"))


def bot():
    src = (HERE.parent / "bots" / "claude_autopilot.py").read_text()
    ns: dict = {"__name__": "autopilot_part", "SEAT": M}
    tree = ast.parse(src)
    want = {"slot_role", "_strength", "_value", "reveal_ranked", "ranked_options", "aimed_at", "recall_mode", "FRIENDLY_LABELS", "HOSTILE_LABELS"}
    body = [n for n in tree.body if getattr(n, "name", None) in want or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in want for t in n.targets))]
    ns["re"] = re
    exec(compile(ast.Module(body=body, type_ignores=[]), "bot", "exec"), ns)
    seat("Mugato", "Horta", "Fugitive Listener")
    st = card(STRAY)
    ms = [player.card_slots(st, m) for m in player.modal_options(st)[1]]
    for m_ in ms:
        for sl in m_:
            sl["options"] = server.aim_candidates(M, sl)
    how = ns["recall_mode"]({"mode_slots": ms})
    want2 = [o["card"] for o in ms[0][0]["options"][:2]]
    check(how is not None and how["modes"] == [1] and [t.get("card") for t in how["targets"]] == want2, "the bot brings back its two dearest", (how, want2))
    check(refused(lambda: server.resolve_aim(M, ms[0], how["targets"], True)) == "", "and the table takes it", how)
    seat()
    for m_ in ms:
        for sl in m_:
            sl["options"] = server.aim_candidates(M, sl)
    check(ns["recall_mode"]({"mode_slots": ms}) is None, "nothing to bring back: it keeps the card")
    seat("Mugato", "Horta")
    tg = server.first_legal_aim(M, player.card_slots(st, player.modal_options(st)[1][0]))
    check(tg is not None and len([t for t in tg if t]) == 2, "an agent's listed cast names two", tg)


def table():
    t = R.Table()
    try:
        t.start()
        t.turn(M)
        for _ in range(3):
            t.onto(M, "Swamp")
        for n in ("Mugato", "Horta"):
            pid = t.onto(M, n)
            c, d = t.call("POST", "/api/brain/destroy", {"seat": M, "ref": f"#{pid}"})
            check(c == 200, f"set-up: {n} dies", d)
            t.settle_setup()
        t.hand(M, STRAY)
        h = next(x for x in t.state(M)["hand"] if x["name"] == STRAY)
        s = (h.get("mode_slots") or [[]])[0]
        check(len(s) == 2 and sorted(o["card"] for o in s[0].get("options") or []) == ["Horta", "Mugato"], "the page is offered the cards for Rewrite the Past", h.get("mode_slots"))
        c, d = t.act(M, "cast", name=STRAY, modes=[1])
        check(c != 200 and "name what" in str(d), "cast without naming them: refused", d)
        c, d = t.act(M, "cast", name=STRAY, modes=[1], targets=[{"at": M, "card": "Mugato"}, {"at": M, "card": "Horta"}])
        check(c == 200, "cast naming two", d)
        t.wait(lambda p: not p.get("held"), 40) if hasattr(t, "wait") else None
        st = t.state(M)
        hand = [x["name"] for x in st["hand"]]
        check("Mugato" in hand and "Horta" in hand and STRAY not in hand, "both are back in hand", hand)
    finally:
        t.stop()


if __name__ == "__main__":
    for title, fn in (("slots", slots), ("resolution", resolution), ("asked", asked), ("bot", bot), ("table", table)):
        if os.environ.get("ONLY") and os.environ["ONLY"] not in title:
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
