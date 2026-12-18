"""Retro 2026-12-17 (live Star Trek draft).

  A  Conquest Mission runs by itself: a quest counter and a 1/1 Borg artifact creature token when a nontoken artifact of yours enters, two from
     the sixth counter; never for a token, an opponent's artifact, a face-down card or a non-artifact; no "By hand" note anywhere
  B  "Whenever you face a dilemma" on a card in the graveyard is silent unless the card says it works from there (Gabriel Lorca)

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1217_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_1214_cards_test as T  # noqa: E402
import card_coverage  # noqa: E402
import player  # noqa: E402

check, CARDS, M, C = T.check, T.CARDS, T.M, T.C
CONQUEST, TRI, DOT, GARAK, OPER, LORCA = ("Conquest Mission", "Tricorder", "DOT-7 Repair Squad", "Elim Garak, Simple Tailor",
                                          "Obsidian Order Operative", "Gabriel Lorca, Mirror Menace")


def borgs(v):
    return [p for p in v.battlefield if p.token and p.name.startswith("Borg")]


def arrive(v, name):
    """From hand onto the battlefield by the engine's own move."""
    v.hand.append(dict(CARDS[name]))
    return " ".join(v.manual("move", ref=f"hand:{name}", to="battlefield"))


def conquest():
    m, c = T.seats()
    q = T.put(m, CONQUEST)
    check(not card_coverage.by_hand_lines(CARDS[CONQUEST]), "A: the card is not listed as by-hand", card_coverage.by_hand_lines(CARDS[CONQUEST]))
    said = arrive(m, TRI)                                    # a noncreature artifact
    check(q.quest == 1 and len(borgs(m)) == 1, "A: an artifact enters: one counter, one Borg", (q.quest, len(borgs(m)), said))
    b = borgs(m)[0]
    check(b.is_("Artifact") and b.is_("Creature") and m.stats(b)[:2] == (1, 1), "A: the Borg is a 1/1 artifact creature", (b.card, m.stats(b)))
    arrive(m, DOT)                                           # an artifact creature, if it is one in this set
    want = 2 if "Artifact" in CARDS[DOT]["types"] else 1
    check(q.quest == want and len(borgs(m)) == want, "A: an artifact creature counts too", (CARDS[DOT]["types"], q.quest, len(borgs(m))))
    before = (q.quest, len(borgs(m)))
    m.make_tokens("Drone", 1, 1)
    m.artifact_token("Food")
    arrive(m, GARAK)
    arrive(c, TRI)
    f = player.Perm(dict(CARDS[TRI]), face_down=True, sick=False)
    m.battlefield.append(f)
    m.creature_entered(f)
    check((q.quest, len(borgs(m))) == before and not borgs(c), "A: tokens, non-artifacts, a face-down card and an opponent's artifact do nothing",
          (before, q.quest, len(borgs(m))))
    q.quest = 5
    n0 = len(borgs(m))
    said = arrive(m, TRI)
    check(q.quest == 6 and len(borgs(m)) == n0 + 2, "A: the sixth counter makes two", (q.quest, len(borgs(m)) - n0, said))
    q2 = T.put(m, CONQUEST)
    n0 = len(borgs(m))
    arrive(m, TRI)
    check(q.quest == 7 and q2.quest == 1 and len(borgs(m)) == n0 + 3, "A: two Missions each trigger", (q.quest, q2.quest, len(borgs(m)) - n0))
    check(not m.todo and not c.todo, "A: nothing is left to do by hand", (m.todo, c.todo))


def artifact_land():
    """No card of this set is an artifact land, so one is made up: played from hand, and fetched out of the library."""
    m, _ = T.seats()
    q = T.put(m, CONQUEST)
    land = {"name": "Test Foundry", "types": ["Artifact", "Land"], "subtypes": [], "supertypes": [], "text": "{T}: Add {C}.", "keywords": [], "type": "Artifact Land", "cost": ""}
    m.hand.append(dict(land))
    m.manual_land("Test Foundry")
    check(q.quest == 1 and len(borgs(m)) == 1, "A: an artifact land played counts", (q.quest, len(borgs(m))))
    m.library.append(dict(land))
    m.search_library("Test Foundry", to="battlefield")
    check(q.quest == 2 and len(borgs(m)) == 2, "A: an artifact land out of the library counts", (q.quest, len(borgs(m))))


def dilemma():
    m, c = T.seats()
    m.graveyard += [dict(CARDS[GARAK]), dict(CARDS[OPER])]
    life = (m.life, c.life)
    m.face_dilemma()
    check(not m.todo and (m.life, c.life) == life, "B: Garak and the Operative are silent in the graveyard", m.todo)
    m.graveyard.append(dict(CARDS[LORCA]))
    m.face_dilemma()
    check(len(m.todo) == 1 and m.todo[0].startswith(f"{LORCA} (in your graveyard)"), "B: Lorca still says so", m.todo)
    m.todo.clear()
    T.put(m, OPER)
    m.face_dilemma()
    out = m.drain()
    check(m.life == life[0] + 1 and any(o["kind"] == "each-opponent" for o in out), "B: the Operative on the battlefield still drains", (m.life, out))


def main() -> int:
    missing = [n for n in (CONQUEST, TRI, DOT, GARAK, OPER, LORCA) if n not in CARDS]
    if missing:
        print(f"SKIP: the card data lacks {missing}")
        return 77
    for part in (conquest, artifact_land, dilemma):
        part()
    print("\n" + ("❌ " + str(len(T.R.FAILS)) + " FAILED: " + "; ".join(T.R.FAILS) if T.R.FAILS else "all passed"))
    return 1 if T.R.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
