"""Game retro 2026-11-22: Support Mission (Sam's, at the table) surfaced its trigger EXACTLY ONCE, as a "By hand" note when the
enchantment was cast, and every LATER instance — a creature entering while it was out — was silently dropped: no +1/+1 on the entering
creature, no quest counter. The judge applied the missed counters by hand mid-game.

Two things this file pins down:

  1  Support Mission ("Whenever a creature you control enters, put a quest counter on this enchantment. Put a +1/+1 counter on that
     creature. If this enchantment has five or more quest counters on it, instead put two +1/+1 counters on that creature.") is the
     engine's own (player.creature_entered, as before), and the trigger fires from EVERY route a creature enters by — the pilot's cast,
     the host's `put`, a person's manual move, a token (the host's `token` route), a blink return — one quest per entry, the creature's
     counters AT THAT MOMENT (the fifth entry's creature gets two, the fourth's one).
  2  the general rule that row calls for: a "Whenever (…) creature(s) you control enters, …" trigger the table does not run by itself
     (Captain Kathryn Janeway's "that creature explores", Conquest Mission's artifact twin) is noted ONCE PER INSTANCE it should fire —
     the permanent's name and the entering creature named — instead of one note when the card lands and silence after (that one note
     lived in card_coverage's "manual" rows, said when the card landed). Also: the runner's own shapes (Support Mission's quest, Sickbay's
     life, Kira's pump) note nothing, so the note is not spam.

The engine on its own first (seeded seats, cards into a hand by name), then one real table on a free port through the seats' own keys
(cast and manual through Michael's seat key; the host's `put`, `token` and `counter` through the host token, as at the table).

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1122_suppmission_test.py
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

LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({"Support Mission": 4, "Captain Kathryn Janeway": 2, "Tal Shiar Operative": 4, "Horta": 4, "Mugato": 4,
               "Xindi Surveyors": 4, "Xenobotanist": 4, "Kira Nerys, Firebrand": 2, "Sickbay": 4, "Conquest Mission": 2})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1122"), R.deck_file("Claude-1122")
check, CARDS = R.check, R.CARDS
M, C = "Michael", "Claude"


def card(n):
    return dict(CARDS[n])


def seat(name, seed):
    v = player.VirtualPlayer(R.DECK_MICHAEL, name, seed=seed)
    v.hand.clear()
    v.turn = 1
    return v


def cast_it(v, name):
    c = card(name)
    v.hand.append(c)
    return v.cast("x", c, [], False, lambda *a: None)


def put_it(v, name):
    v.hand.append(card(name))
    return v.put(name)


def said_of(said):
    """cast returns its words as one string; the other routes return lists. One shape."""
    return said if isinstance(said, str) else " ".join(said)


def sm_engine_routes():
    """One quest counter per entry, on every route the table runs: cast, host put, manual move, tokens (in order), blink return;
    the entering creature takes one +1/+1 until the enchantment has five quest counters (counting the one just put), then two."""
    v = seat(M, 1)
    sm = player.Perm(card("Support Mission"), sick=False)
    v.battlefield.append(sm)
    said = cast_it(v, "Tal Shiar Operative")
    op = next(p for p in v.battlefield if p.name == "Tal Shiar Operative")
    check(sm.quest == 1 and op.counters == 1 and "quest counter (1)" in said_of(said)
          and "a +1/+1 counter" in said_of(said),
          "cast a creature: a quest counter on the enchantment, one +1/+1 on the creature", (said, sm.quest, op.counters))
    v.todo.clear()

    said = put_it(v, "Horta")
    check(sm.quest == 2 and next(p for p in v.battlefield if p.name == "Horta").counters == 1
          and "quest counter (2)" in said_of(said), "the host's put (the same route the table sets a board up with): the trigger fires", (said, sm.quest))
    v.todo.clear()

    v.hand.append(card("Xindi Surveyors"))
    said = v.manual("move", ref="hand:Xindi Surveyors", to="battlefield")
    check(sm.quest == 3 and next(p for p in v.battlefield if p.name == "Xindi Surveyors").counters == 1
          and "quest counter (3)" in said_of(said), "a person's manual move from the hand: the trigger fires", (said, sm.quest))
    v.todo.clear()

    said = v.make_tokens("Klingon Warrior", 2, 2, n=2)
    toks = [p for p in v.battlefield if p.token and p.is_("Creature")]
    check(sm.quest == 5 and [t_.counters for t_ in toks] == [1, 2]
          and "quest counter (4)" in said_of(said) and "quest counter (5)" in said_of(said)
          and "two +1/+1 counters" in said_of(said),
          "two tokens entering: each resolves in order — the 4th entry one counter, the 5th (the threshold, counted then) two", (said, sm.quest, [t_.counters for t_ in toks]))
    v.todo.clear()

    v.hand.append(card("Mugato"))
    said = v.put("Mugato")
    check(sm.quest == 6 and next(p for p in v.battlefield if p.name == "Mugato").counters == 2,
          "the sixth entry, five or more quest counters on it: two +1/+1 counters", (said, sm.quest))
    v.todo.clear()

    horta = next(p for p in v.battlefield if p.name == "Horta")
    horta_id = horta.id
    said = v.blink(f"#{horta_id}")
    back = next(p for p in v.battlefield if p.name == "Horta" and p.id != horta_id)
    check(back.counters == 2 and sm.quest == 7 and "quest counter (7)" in said_of(said),
          "a blink return (a new object entering again): the trigger fires on it too", (said, sm.quest, back.counters))
    check(not v.todo, "…and nothing is left on the seat's to-do: every trigger ran by itself", v.todo)


def sm_engine_scaled():
    """The threshold is read at the moment the trigger resolves, from the enchantment's quest counters as they are then."""
    v = seat(M, 2)
    sm = player.Perm(card("Support Mission"), sick=False)
    v.battlefield.append(sm)
    for _ in range(4):
        v.todo.clear()
        v.hand.append(card("Horta"))
        v.put("Horta")
    hortas = [p for p in v.battlefield if p.name == "Horta"]
    check(sm.quest == 4 and [h.counters for h in hortas] == [1, 1, 1, 1], "four entries: four quest counters, one +1/+1 each", (sm.quest, [h.counters for h in hortas]))
    v.todo.clear()
    v.hand.append(card("Xenobotanist"))
    said = v.put("Xenobotanist")
    xb = next(p for p in v.battlefield if p.name == "Xenobotanist")
    check(sm.quest == 5 and xb.counters == 2 and "two +1/+1 counters" in said_of(said),
          "the fifth entry (the 'five or more' clause counts the quest counter it just put): two +1/+1", (said, sm.quest, xb.counters))


def etb_tokens_once():
    """A creature whose own enters trigger creates tokens: each new permanent enters exactly ONCE, as on the spell route (token_phrase runs
    creature_entered for each token, so the trigger route must not run it again): one quest, one life, one counter per entry."""
    for source, made in (("Cha'DIch Investigator", 1), ("U.S.S. Cerritos, Following Up", 2)):
        v = seat(M, 7)
        sm = player.Perm(card("Support Mission"), sick=False)
        v.battlefield += [sm, player.Perm(card("Sickbay"), sick=False)]
        p = player.Perm(card(source), sick=False)
        v.battlefield.append(p)
        life0, creature_ = v.life, 1 if p.is_("Creature") else 0
        if creature_:
            v.creature_entered(p)
        said = v.enter_effects(p, lambda c_, cands: cands[0])
        toks = [q for q in v.battlefield if q.token]
        n = creature_ + made
        check(len(toks) == made and sm.quest == n and v.life == life0 + n and [t_.counters for t_ in toks] == [1] * made
              and sum("quest counter" in x for x in said) == made,
              f"{source}: its enters tokens trigger Support Mission and Sickbay once each", (said, sm.quest, v.life - life0, [t_.counters for t_ in toks]))


def note_every_instance():
    """"(2) A runner-less trigger of a permanent already in play says so at EVERY instance: one note per entering creature, the
    permanent's name and the event, never a second silence. The runner's own shapes note nothing."""
    v = seat(M, 3)
    jw = player.Perm(card("Captain Kathryn Janeway"), sick=False)      # "…that creature explores": the table has no runner for it
    sm = player.Perm(card("Support Mission"), sick=False)
    v.battlefield.extend([jw, sm])
    said = put_it(v, "Horta")
    todo = list(v.todo)
    check(len(todo) == 1 and "Captain Kathryn Janeway" in todo[0] and "Horta" in todo[0] and "entered" in todo[0]
          and "by hand" in todo[0], "a first entry while Janeway is out: ONE note, Janeway's name, the event and the trigger", (said, todo))
    v.todo.clear()
    said = put_it(v, "Mugato")
    todo = list(v.todo)
    check(len(todo) == 1 and "Mugato" in todo[0] and "(instance 2)" in todo[0],
          "a second entry: a SECOND note, the entering creature named (the first was not a one-time note)", todo)
    v.todo.clear()
    said = cast_it(v, "Xenobotanist")
    check(any("Xenobotanist" in x for x in v.todo), "…the same when a pilot CASTS the entering creature", v.todo)
    v.todo.clear()

    # the runner's own shapes do not note (Support Mission's quest, Sickbay's life, Kira's pump) and a fresh board shows only theirs
    w = seat(M, 5)
    w.battlefield.extend([player.Perm(card("Support Mission"), sick=False),
                          player.Perm(card("Sickbay"), sick=False),
                          player.Perm(card("Kira Nerys, Firebrand"), sick=False)])
    said = put_it(w, "Tal Shiar Operative")
    said_txt = said_of(said)
    check(not w.todo and "quest counter" in said_txt,
          "a creature entering with Support Mission, Sickbay and Kira out (no runner-less trigger): nothing is noted", (said_txt, w.todo))
    check("Kira Nerys, Firebrand" in said_txt and "+1/+1 until end of turn" in said_txt, "…and Kira's pump ran, in its own words", said_txt)
    check("Sickbay: I gain 1 life" in said_txt, "…and Sickbay's life ran", said_txt)
    w.todo.clear()


def note_artifact_twin():
    """Conquest Mission ("Whenever a nontoken artifact you control enters, put a quest counter on this enchantment. Create a 1/1
    colorless Borg artifact creature token. If … six …"): the artifact twin of the quest trigger. Since retro 2026-12-17 the table runs it
    (retro_1217_test), so an artifact makes the counter and the token and leaves no note; an artifact TOKEN still does nothing."""
    v = seat(M, 4)
    conq = player.Perm(card("Conquest Mission"), sick=False)
    v.battlefield.append(conq)
    borgs = lambda: sum(1 for p in v.battlefield if p.token and p.name.startswith("Borg"))
    said = put_it(v, "Sickbay")                         # a nontoken artifact
    check(not v.todo and conq.quest == 1 and borgs() == 1, "a nontoken artifact entering: Conquest Mission runs, nothing is noted", (said, v.todo))
    said = put_it(v, "Sickbay")
    check(not v.todo and conq.quest == 2 and borgs() == 2, "a second artifact: again", (v.todo, conq.quest, borgs()))
    v.artifact_token("Treasure")                        # an artifact TOKEN: not what the card names
    check(not v.todo and conq.quest == 2 and borgs() == 2, "…an artifact TOKEN entering is not the 'nontoken artifact' the card names: nothing happens", (v.todo, conq.quest))
    v.todo.clear()


def table_routes():
    """On a real table through the seats' own keys: Michael (a pilot seat) casts Support Mission, then a creature enters by cast (its
    key), by the host's `put`, by its own manual move, by the host's `token`; quest counters accumulate and the counters land. The
    runner-less trigger notes once per instance; the cast of Support Mission itself notes nothing (the engine runs it now)."""
    t = R.Table()
    assert t.port not in LIVE_PORTS
    t.start()
    try:
        t.lands(M, 5, "Forest")
        t.lands(M, 2, "Plains")
        t.hand(M, "Support Mission")
        c, d = t.act(M, "cast", name="Support Mission")          # the pilot, with its own key and its own mana
        check(c == 200 and t.perm(M, "Support Mission"), "Michael casts Support Mission with its own key", (c, d.get("error")))
        ev0 = t.events(0)[-1]["id"]
        sm_id = t.perm(M, "Support Mission")["id"]

        t.hand(M, "Xenobotanist")
        c, d = t.act(M, "cast", name="Xenobotanist")
        op, mis = t.perm(M, "Xenobotanist"), t.perm(M, "Support Mission")
        check(c == 200 and mis["quest"] == 1 and op and op["counters"] == 1 and op["pt"] == "2/4",
              "a pilot's cast: quest 1 and the creature keeps a +1/+1 (2/4)", (c, d, mis, op))

        t.hand(M, "Mugato")
        c, d = t.call("POST", "/api/brain/put", {"seat": M, "name": "Mugato"})   # the host's route, for Michael
        mis, mug = t.perm(M, "Support Mission"), t.perm(M, "Mugato")
        check(c == 200 and mis["quest"] == 2 and mug["counters"] == 1 and any("quest counter (2)" in x for x in d.get("said") or []),
              "the host's put: the trigger fires and says so", (c, d.get("said"), mis, mug))

        t.hand(M, "Xindi Surveyors")
        c, d = t.act(M, "manual", op="move", ref="hand:Xindi Surveyors", to="battlefield")   # a person's own route, its own key
        mis, xs = t.perm(M, "Support Mission"), t.perm(M, "Xindi Surveyors")
        check(c == 200 and mis["quest"] == 3 and xs["counters"] == 1,
              "a manual move by the seat itself: the trigger fires", (c, d.get("error"), mis, xs))

        c, d = t.call("POST", "/api/brain/counter", {"seat": M, "ref": f"#{sm_id}", "n": 1})   # the host corrects by hand, as it did
        mis = t.perm(M, "Support Mission")
        check(c == 200 and mis["quest"] == 4 and mis["counters"] == 0, "…the host can catch up the quest count (a quest, not a +1/+1)", (c, d, mis))

        c, d = t.call("POST", "/api/brain/token", {"seat": M, "name": "Klingon Warrior", "power": 2, "toughness": 2})
        tok = next(p for p in t.state(M)["permanents"] if p["name"] == "Klingon Warrior token")
        mis = t.perm(M, "Support Mission")
        check(c == 200 and mis["quest"] == 5 and tok["counters"] == 2 and tok["pt"] == "4/4",
              "the host's token route: the token entered as a creature, and the fifth quest counter paid it two", (c, d, mis, tok))

        # the general rule: Janeway enters (one note), then another creature (a second note) — and Support Mission itself never noted
        t.hand(M, "Captain Kathryn Janeway")
        c, d = t.call("POST", "/api/brain/put", {"seat": M, "name": "Captain Kathryn Janeway"})
        check(c == 200, "the host puts Janeway out", (c, d.get("error")))
        notes = [e.get("text") or "" for e in t.events(ev0) if e.get("type") == "table-note"]
        check(any("Captain Kathryn Janeway" in x and "entered" in x and "by hand" in x for x in notes),
              "Janeway's own entry is noted once (a runner-less trigger, at its first instance)", notes)
        t.hand(M, "Tal Shiar Operative")
        c, d = t.call("POST", "/api/brain/put", {"seat": M, "name": "Tal Shiar Operative"})
        check(c == 200, "…then the host puts a Tal Shiar Operative out", (c, d.get("error")))
        notes = [e.get("text") or "" for e in t.events(ev0) if e.get("type") == "table-note"]
        jn = [x for x in notes if "Captain Kathryn Janeway" in x and "entered" in x and "by hand" in x]
        check(len(jn) == 2 and "(instance 2)" in jn[-1] and "Tal Shiar Operative" in jn[-1],
              "…and the second entry is a second note: the instances are named, one by one", notes)
        check(not any("Support Mission" in x and "By hand" in x for x in notes),
              "…and Support Mission itself surfaced no by-hand note: the trigger is the engine's now", notes)
    finally:
        t.stop()


def known_cover():
    """(why the row saw a note once, at cast) The whole trigger sentence reads as the engine's own: `can_run` says so, and the deck that
    carries it says nothing "By hand" when the card lands (that sentence used to read as three unrunnable lines, one note at cast)."""
    sm = card("Support Mission")
    check(player.VirtualPlayer.can_run(seat(M, 6), sm["text"], "Support Mission"),
          "the whole trigger sentence reads as runnable to the table itself", sm["text"])
    import card_coverage as _cv
    check(not _cv.by_hand_lines(sm), "…and the 'By hand' note when the card lands names nothing", sm["text"])


SECTIONS = [("engine: quest counters and the entering creature, every route", sm_engine_routes),
            ("engine: the threshold is read at the moment it resolves", sm_engine_scaled),
            ("engine: enters-trigger tokens enter once", etb_tokens_once),
            ("engine: a runner-less trigger notes every instance", note_every_instance),
            ("engine: the artifact twin (Conquest Mission)", note_artifact_twin),
            ("engine: the trigger reads as the engine's own (the one-time note is gone)", known_cover),
            ("table: through the seats' own keys", table_routes)]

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
