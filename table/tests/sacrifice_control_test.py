"""A sacrifice is chosen among what a seat CONTROLS, not what lies on its board (follow-up to shaka_sacrifice_test).

  A  the caster's Auras on an opponent's creature (Marooned, De-evolve) are not offered to that opponent; its prompt is headed by the card
  B  …and their caster, asked to sacrifice, can give one up: De-evolve is a real permanent, goes to its owner's graveyard, its record goes
  C  "no legal target" is headed by the card's name, never "That"
  D  a seat nobody drives: the same rule, and the sacrifice is recorded as a sacrifice; a sacrificed creature's Aura goes home

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 python3 table/tests/sacrifice_control_test.py
"""
from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import freeport  # noqa: E402
import player  # noqa: E402

R.free_port = freeport.free_port                  # never a live game's port
DATHON, TRICORDER, DRONE, HORTA = "Dathon and Picard at El-Adrel", "Tricorder", "Tenacious Drone", "Horta"
MAROONED, DEEVOLVE, MOONLIGHT = "Marooned", "De-evolve", "Vengeance Mission"
R.POOL.update({n: 6 for n in (DATHON, TRICORDER, DRONE, HORTA, MAROONED, DEEVOLVE, MOONLIGHT)})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-sac"), R.deck_file("Claude-sac")
check, CARDS = R.check, R.CARDS


def said(t):
    return [str(e.get("text") or "") for e in t.events()]


def names(t, seat):
    return sorted(p["name"] for p in t.state(seat)["permanents"])


def table():
    t = R.Table()
    t.start()
    t.lands("Claude", 4, "Forest")
    t.lands("Claude", 3, "Swamp")
    t.lands("Claude", 2, "Island")
    return t


def enchant(t, aura, on):
    t.hand("Claude", aura)
    c, d = t.act("Claude", "cast", name=aura, on=f"#{on}")
    check(c == 200, f"{aura} is cast on the opponent's permanent", d)
    time.sleep(0.5)


def shaka(t):
    t.hand("Claude", DATHON)
    c, d = t.act("Claude", "cast", name=DATHON, modes=[2])
    check(c == 200, "Shaka is cast", d)
    time.sleep(0.5)


def a_not_the_opponents_to_give():
    t = table()
    try:
        horta = t.onto("Michael", HORTA)
        t.onto("Michael", TRICORDER)
        t.onto("Michael", MOONLIGHT)
        t.turn("Claude", fresh=False)
        enchant(t, MAROONED, horta)
        for it in t.state("Claude").get("pending_choices") or []:      # Marooned's "you may pay {3}": not now
            opt = it["slot"]["options"][-1]
            t.call("POST", "/api/brain/choose", {"seat": "Claude", "id": it["id"], "target": {k: v for k, v in opt.items() if k != "label"}}, key=t.keys["Claude"])
        enchant(t, DEEVOLVE, horta)
        shaka(t)
        pend = t.state("Michael").get("pending_choices") or []
        check(len(pend) == 1, "the opponent is asked", pend)
        check(pend and pend[0].get("source") == DATHON, "the prompt is headed by the card's name", pend[0].get("source") if pend else None)
        opts = pend[0]["slot"].get("options", []) if pend else []
        labels = " | ".join(o["label"] for o in opts)
        check(len(opts) == 2 and TRICORDER in labels and MOONLIGHT in labels, "only what the opponent controls is offered", labels)
        aura = next((p for p in t.state("Michael")["permanents"] if p["name"] == MAROONED), None)
        check(aura is not None, "set-up: the caster's Aura lies on the opponent's board", names(t, "Michael"))
        if aura and pend:
            c, d = t.call("POST", "/api/brain/choose", {"seat": "Michael", "id": pend[0]["id"], "target": {"at": "Michael", "ref": f"#{aura['id']}"}},
                          key=t.keys["Michael"])
            check(c != 200 and MAROONED in names(t, "Michael"), "naming the caster's Aura is refused", (c, d))
    finally:
        t.proc.terminate()


def b_the_casters_to_give():
    t = table()
    try:
        horta = t.onto("Michael", HORTA)
        t.turn("Claude", fresh=False)
        enchant(t, DEEVOLVE, horta)
        check(DEEVOLVE in names(t, "Michael"), "De-evolve is a permanent on the creature it enchants", names(t, "Michael"))
        t.turn("Michael", fresh=False)
        t.lands("Michael", 3, "Forest")
        t.hand("Michael", DATHON)
        c, d = t.act("Michael", "cast", name=DATHON, modes=[2])
        check(c == 200, "Michael casts Shaka", d)
        time.sleep(0.8)
        left = names(t, "Michael")
        check(DEEVOLVE not in left and HORTA in left, "the Aura's caster sacrificed it; the creature stays", (left, said(t)[-5:]))
        claude = t.board("Claude")
        check(DEEVOLVE in claude.get("graveyard", []), "it is in its OWNER's graveyard", claude.get("graveyard"))
        check(not claude.get("on_their_cards"), "and the record of it on their card is gone", claude.get("on_their_cards"))
        lines = [x for x in said(t) if f"I sacrifice {DEEVOLVE}" in x]
        check(lines == [f"{DATHON}: I sacrifice {DEEVOLVE}."], "the log line is headed by the card, once", lines)
    finally:
        t.proc.terminate()


def c_none():
    t = table()
    try:
        t.onto("Michael", HORTA)
        t.turn("Claude", fresh=False)
        shaka(t)
        line = [x for x in said(t) if "no legal target" in x]
        check(line == [f"{DATHON}: no legal target."], "no legal target: headed by the card", line)
    finally:
        t.proc.terminate()


def d_engine_seat():
    mi, cl = player.VirtualPlayer(R.DECK_MICHAEL, "Michael", seed=1), player.VirtualPlayer(R.DECK_CLAUDE, "Claude", seed=2)
    player.OPPONENTS[0] = lambda who: [v for v in (mi, cl) if v.name != who]
    horta = player.Perm(dict(CARDS[HORTA]), sick=False)
    mi.battlefield.append(horta)
    cl.hand.clear()
    aura = player.Perm(dict(CARDS[DEEVOLVE]), attached_to=horta.id, sick=False)
    aura.owner = cl
    mi.battlefield.append(aura)
    cl.on_their_cards.append(f"{DEEVOLVE} on {HORTA}")
    out, left = mi.run_for(DATHON, "sacrifice a nontoken artifact or enchantment")
    check(aura in mi.battlefield and "nothing" in " ".join(out), "another seat's Aura lying here is not its to sacrifice", (out, left))
    out, left = cl.run_for(DATHON, "sacrifice a nontoken artifact or enchantment")
    check(aura not in mi.battlefield and any(c["name"] == DEEVOLVE for c in cl.graveyard) and not cl.on_their_cards,
          "the Aura's controller gives it up, from the other board", (out, left, cl.on_their_cards))
    drone = player.Perm(dict(CARDS[DRONE]), sick=False)
    cl.battlefield.append(drone)
    out, left = cl.run_for(DATHON, "sacrifice a creature")
    check(drone not in cl.battlefield and drone.__dict__.get("death_cause") == "sacrifice", "a seat nobody drives: recorded as a sacrifice",
          (out, drone.__dict__.get("death_cause")))
    cl.__dict__["asks"] = True
    cl.battlefield.append(player.Perm(dict(CARDS[TRICORDER]), sick=False))
    cl.run_for(DATHON, "sacrifice an artifact")
    pend = cl.__dict__.get("pending_choices") or []
    check(pend and pend[-1]["source"] == DATHON and cl.__dict__.get("spell_name") is None, "a driven seat's question is headed by the card", pend)


if __name__ == "__main__":
    for section in (a_not_the_opponents_to_give, b_the_casters_to_give, c_none, d_engine_seat):
        print(section.__name__, flush=True)
        try:
            section()
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            check(False, f"{section.__name__} threw", e)
    print(f"{len(R.FAILS)} failed" if R.FAILS else "all passed")
    sys.exit(1 if R.FAILS else 0)
