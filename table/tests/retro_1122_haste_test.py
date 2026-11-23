"""Game-night retro 2026-11-22: an ETB create-token trigger dropped its "with haste" (Cha'DIch Investigator).

Seen at the table: Michael cast Cha'DIch Investigator ("When this creature enters, create a 2/1 red Klingon Warrior creature
token with haste.") and the log said "I create a 2/1 red Klingon Warrior token." — no haste — and the token entered summoning
sick and could not attack the turn it was made (rule 302.6). Spells made hasty tokens fine (the cast path's own regex carries
the " ( with haste)?"): the bug was the ETB trigger's token loop in enter_effects, which read only "… creature token" and
dropped what came after. Both paths now make their tokens with the same routine (token_phrase), so the trigger's "with haste"
enters the token untapped, with Haste printed on it (the later can_attack and type checks read it), and the line names haste.
A quoted ability ("This token can't block", Cleveland Booker) is carried too.

Every haste-token card in cards.json is checked here or in an older test:
  Cha'DIch Investigator (ETB)        this file
  Worf, Defiant Commander (ETB)      this file (the "When Worf enters" legendary wording)
  Boarding Action (spell)            this file
  L'Rell, Fierce Visionary (combat)  retro_1115 + this file
  D-7 Battle Cruiser (station 3+)    the same special case (begin_combat) L'Rell rides: covered by it
  The Duras Sisters (dies)           this file
  Right of Vengeance / Rite of Ascension / Sins of the Father — run by the shared effect engine (own_death, run_effects),
  which always went through token_phrase: no change, no test of its own.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1122_haste_test.py
    H22_ONLY="engine|table"     only the sections whose title names one of these
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import player  # noqa: E402

CHADI = "Cha'DIch Investigator"
WORF = "Worf, Defiant Commander"
LRELL = "L'Rell, Fierce Visionary"
LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
R.POOL.update({CHADI: 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1122"), R.deck_file("Claude-1122")
check, CARDS = R.check, R.CARDS
M, C = "Michael", "Claude"


def card(n):
    return dict(CARDS[n])


def raw_card(n):
    """A card named only in another set (Worf is 'trc'): straight from the raw card file, in the engine's shape."""
    import make_deck_json_shim as shim
    return shim.entry(next(c for c in json.load(open(R.cards_path.cards_json())) if c["name"] == n), 1)


def seat(name, seed):
    v = player.VirtualPlayer(R.DECK_MICHAEL, name, seed=seed)
    v.turn = 1
    return v


def warrior_tokens(v):
    return [p for p in v.battlefield if p.card["name"].endswith("Warrior token")]


def hasty(v, tok, what, said):
    """The token a trigger or spell made: its printed keywords carry Haste, it is untapped and never sick, and it can attack."""
    check(tok.card["name"] == "Klingon Warrior token" and v.stats(tok) == (2, 1), f"{what}: a 2/1 Klingon Warrior token", (tok.card["name"], tok.card.get("power"), tok.card.get("toughness")))
    check("Haste" in tok.card.get("keywords", []), f"{what}: Haste is PRINTED on the token (the later checks read it)", tok.card.get("keywords"))
    check("Haste" in v.kws(tok) and not tok.sick and not tok.tapped, f"{what}: it has haste and entered unsick and untapped", (v.kws(tok), tok.sick, tok.tapped))
    check(v.attack_refusal(tok) is None, f"{what}: it can attack the turn it was made (302.6)", v.attack_refusal(tok))
    check({"Klingon", "Warrior"} <= set(tok.subtypes), f"{what}: its creature types are Klingon and Warrior", tok.subtypes)
    check("with haste" in said and "By hand" not in said, f"{what}: the table's own line names haste (not a by-hand note)", said)


def cast_chadi(seed):
    v = seat(M, seed)
    c = card(CHADI)
    v.hand.append(c)
    said = v.cast("x", c, [], False, lambda *a: None)
    return v, said


def engine_etb():
    # casting the card runs the enters trigger itself (game 9: a trigger that only "entered" the fake seat made nothing)
    v, said = cast_chadi(11)
    toks = warrior_tokens(v)
    hasty(v, toks[0], "casting Cha'DIch Investigator", said)
    check(len(toks) == 1, "…exactly one token", [p.name for p in v.battlefield])
    check(not v.todo, "…nothing parked on the to-do (the trigger was carried out, not noted)", v.todo)
    src = next(p for p in v.battlefield if p.card["name"] == CHADI)
    check((src.id, "own-token") in getattr(v, "etb_done", set()),
          "…the trigger's token is recorded (no second copy by hand)", getattr(v, "etb_done", set()))
    # the legendary wording "When Worf enters", through the trigger the same way a cast does (Worf is a 'trc' card: raw entry)
    v = seat(M, 12)
    w = player.Perm(raw_card(WORF))
    v.battlefield.append(w)
    said = " ".join(v.enter_effects(w, lambda *a: None))
    hasty(v, warrior_tokens(v)[0], "the trigger on Worf, Defiant Commander", said)


def engine_writers_unchanged():
    # Boarding Action, the spell: the cast path already carried haste (G3-1) and still does
    v = seat(M, 13)
    c = card("Boarding Action")
    v.hand.append(c)
    said = v.cast("x", c, [], False, lambda *a: None)
    hasty(v, warrior_tokens(v)[0], "Boarding Action, the spell", said)
    # a plain non-haste token trigger: U.S.S. Cerritos still makes its two 1/1 Officer tokens
    v = seat(M, 15)
    cer = player.Perm(raw_card("U.S.S. Cerritos, Following Up"))
    v.battlefield.append(cer)
    v.enter_effects(cer, lambda *a: None)
    offs = [p for p in v.battlefield if p.card["name"] == "Officer token"]
    check(len(offs) == 2 and all(v.stats(p) == (1, 1) for p in offs),
          "U.S.S. Cerritos: two 1/1 Officer tokens, untouched by the haste change", [(p.name, v.stats(p)) for p in offs])
    # L'Rell, the beginning-of-combat path: its token enters hasty AND keeps its "Sacrifice it at the beginning of the next end step" rider
    v = seat(M, 17)
    lr = player.Perm(card(LRELL))
    v.battlefield.append(lr)
    v.begin_combat()
    check(len(warrior_tokens(v)) == 1, "L'Rell at beginning of combat: the token is there", [p.name for p in v.battlefield])
    tok = warrior_tokens(v)[0]
    check("Haste" in v.kws(tok) and not tok.sick and tok.sac_at_end,
          "L'Rell: the token has haste and the end-step sacrifice still rides on it", (v.kws(tok), tok.sick, tok.sac_at_end))
    v.end_step()
    check(warrior_tokens(v) == [] and lr in v.battlefield, "L'Rell: the end step sacrifices the token, and only it", [p.name for p in v.battlefield])
    # The Duras Sisters, a death trigger: it runs through the shared effect engine (own_death → run_effects → token_phrase),
    # which carried the haste before this fix — it must still.
    v = seat(M, 19)
    ds = player.Perm(card("The Duras Sisters"))
    v.battlefield.append(ds)
    v.own_death(ds)
    toks = warrior_tokens(v)
    check(len(toks) == 1 and "Haste" in v.kws(toks[0]) and not toks[0].sick and not v.todo,
          "The Duras Sisters die: the shared effect engine still makes a hasty token, and nothing parks on the to-do", (v.todo, [p.name for p in v.battlefield]))


def table():
    t = R.Table()
    t.start()                                          # Michael's main 1
    try:
        t.lands(M, 4, "Plains")                        # {4}{B}: four generic and the Swamp's black
        t.onto(M, "Swamp")
        t.hand(M, CHADI)
        ev0 = len(t.events(0))
        c, d = t.act(M, "cast", name=CHADI)
        tok = t.perm(M, "Klingon Warrior token")
        check(c == 200 and tok is not None, f"Michael casts {CHADI}: the token is on his battlefield", (c, d))
        check(bool(tok) and tok["sick"] is False and tok["tapped"] is False and "Haste" in tok["keywords"] and tok["pt"] == "2/1",
              "…it is untapped, unsick, has Haste printed on it, and is 2/1", tok and {k: tok.get(k) for k in ("sick", "tapped", "keywords", "pt")})
        check(bool(tok) and tok.get("can_attack") and not tok.get("why_not"), "…the board says it can attack this turn", (tok.get("can_attack"), tok.get("why_not")))
        text = " ".join(e.get("text") or "" for e in t.events(ev0) if e.get("type") == "say")
        check("with haste" in text and "By hand" not in text, "…and the table's log names haste (the tonight log dropped it)", text[-600:])
        # the real proof, the thing that failed tonight: declare the attack in this same turn
        t.next_to(M, "declare attackers")
        c, d = t.act(M, "attack", assign={f"#{tok['id']}": C})
        check(c == 200, "the token attacks the turn it was made (no summoning-sickness refusal)", (c, d))
    finally:
        t.stop()


SECTIONS = [("engine: the ETB triggers keep their haste", engine_etb), ("engine: the other haste-token writers (spell, plain token, rider, dies)", engine_writers_unchanged),
            ("table: through the seats' own keys", table)]

if __name__ == "__main__":
    only = os.environ.get("H22_ONLY")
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
