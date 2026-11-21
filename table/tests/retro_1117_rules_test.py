"""Game retro 2026-11-16/17 (the Star Trek set), one rule the table got wrong, each found live:

  P  Astute Terraformer showed 4/4: its activated "{6}: This creature gets +2/+2 until end of turn" was read as a static bonus.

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
# ── S: a Saga entering by any route ──────────────────────────────────────────────────────────────────────────────────────────────────────────
# ── X: exile from hand, and chapter IV ───────────────────────────────────────────────────────────────────────────────────────────────────────
# ── T: a creature-targeting effect needs a creature NOW ─────────────────────────────────────────────────────────────────────────────────────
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
# ── a real table ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

SECTIONS = [("P Astute Terraformer", terraformer)]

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
