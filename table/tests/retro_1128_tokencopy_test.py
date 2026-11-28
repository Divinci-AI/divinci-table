"""Game retro 2026-11-28: Replicator's "Create a tapped token that's a copy of target token you control" was by hand; copying a Food did nothing.

A copy takes the token's copiable values (name, types, printed power and toughness, keywords, text: so a predefined token's ability), never its
counters, damage, attachments or "until end of turn" changes. Its enter triggers fire once. A driven seat names the token (with the activation,
or asked); only its own tokens may be named, and nothing is paid for a refused one.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1128_tokencopy_test.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402

REP, SUPPORT = "Replicator", "Support Mission"
for n in (REP, SUPPORT, "Sickbay"):
    R.POOL[n] = 6
DECK = R.deck_file("Michael-copy")
R.DECK_MICHAEL, R.DECK_CLAUDE = DECK, R.deck_file("Claude-copy")
check, player = R.check, R.player
M, C = "Michael", "Claude"


def seat(*names, asks=True):
    p = player.VirtualPlayer(DECK, "Probe", seed=1)
    p.hand.clear()
    p.battlefield.clear()
    p.__dict__["asks"] = asks
    for n in names:
        p.battlefield.append(player.Perm(R.CARDS[n], sick=False))
    return p


def lands(p, n=6):
    for _ in range(n):
        p.battlefield.append(player.Perm(R.CARDS["Forest"], sick=False))


def named(p, name):
    return [x for x in p.battlefield if x.name == name]


def refused(fn):
    try:
        fn()
    except player.IllegalAction as e:
        return str(e)
    return ""


def copy(p, target, **kw):
    """Untap Replicator and its lands, activate it on `target`; the new permanents."""
    for x in p.battlefield:
        if x.name in (REP, "Forest"):
            x.tapped = False
    before = {x.id for x in p.battlefield}
    said = p.activate(f"#{named(p, REP)[0].id}", target=target, target_owner=p, **kw)
    return [x for x in p.battlefield if x.id not in before], said


def engine():
    p = seat(REP)
    lands(p)
    p.artifact_token("Food")
    food = named(p, "Food token")[0]
    new, said = copy(p, food)
    check(len(new) == 1 and new[0].token and new[0].name == "Food token" and new[0].tapped, "a Food is copied, tapped", (said, [x.name for x in new]))
    check(new and new[0].card is not food.card and new[0].card.get("text") == food.card.get("text"), "with its ability, as its own card")
    check(named(p, REP)[0].tapped and sum(1 for x in named(p, "Forest") if x.tapped) == 2 and not food.tapped, "{2} and {T} paid; the original untouched")
    new[0].tapped = False
    life = p.life
    p.activate(f"#{new[0].id}")
    check(p.life == life + 3 and new[0] not in p.battlefield and food in p.battlefield, "the copy's own ability works", (life, p.life))

    for kind in ("Treasure", "Clue"):
        p.artifact_token(kind)
        t = named(p, f"{kind} token")[-1]
        new, said = copy(p, t)
        check(len(new) == 1 and new[0].name == f"{kind} token" and new[0].subtypes == [kind] and new[0].tapped and new[0].card["text"] == t.card["text"], f"a {kind} is copied", said)
    # the Treasure it names is not spent to pay for the copy of it
    p = seat(REP)
    lands(p, 1)
    p.artifact_token("Treasure", 2)
    t1 = named(p, "Treasure token")[0]
    new, said = copy(p, t1)
    check(t1 in p.battlefield and len(new) == 1, "the Treasure being copied isn't sacrificed for the cost", said)
    p = seat(REP)
    lands(p, 1)
    p.artifact_token("Treasure")
    t1 = named(p, "Treasure token")[0]
    why = refused(lambda: copy(p, t1))
    check(why and t1 in p.battlefield and not named(p, REP)[0].tapped and not named(p, "Forest")[0].tapped, "if only it could pay: refused, nothing paid", why)

    # a creature token: printed values only
    p = seat(REP)
    lands(p)
    p.token_phrase(1, 2, 1, "red Klingon Warrior", haste=True, granted='"This token can\'t block"')
    k = named(p, "Klingon Warrior token")[0]
    k.counters, k.damage, k.temp, k.temp_kw, k.base_override, k.temp_types, k.stun, k.charge = 3, 1, (4, 4), ("Flying",), (9, 9), ("Doctor",), 2, 5
    k.tapped = False
    p.add_role(k, "Monster")
    new, said = copy(p, k)
    n = new[0] if new else None
    check(n is not None and len(new) == 1 and n.name == "Klingon Warrior token" and n.types == ["Creature"] and n.card["subtypes"] == ["Klingon", "Warrior"], "a creature token is copied", said)
    check(n is not None and p.stats(n) == (2, 1) and not (n.counters or n.damage or n.stun or n.charge or n.temp_kw or n.temp_types) and n.temp == (0, 0) and n.base_override is None,
          "no counters, damage or temporary changes", n and (p.stats(n), n.counters, n.damage, n.temp))
    check(n is not None and "Haste" in p.kws(n) and "Flying" not in p.kws(n) and "can't block" in n.card["text"], "its own keywords and text, no granted ones", n and p.kws(n))
    check(n is not None and not any(a.attached_to == n.id for a in p.battlefield), "no attachment")
    # a copy of a copy
    new2, said = copy(p, n)
    check(len(new2) == 1 and new2[0].name == n.name and p.stats(new2[0]) == (2, 1) and new2[0].tapped, "a copy of a copy", said)

    # enter triggers fire exactly once
    p = seat(REP, SUPPORT, "Sickbay")
    lands(p)
    p.token_phrase(1, 1, 1, "Officer")
    q, life, o = named(p, SUPPORT)[0], p.life, named(p, "Officer token")[0]
    quest = q.quest
    new, said = copy(p, o)
    check(q.quest == quest + 1 and p.life == life + 1 and new and new[0].counters == 1, "creature-enters triggers once", (quest, q.quest, life, p.life, said))

    # a token that is a copy of a card with its own enter trigger
    p = seat(REP)
    lands(p)
    tok = player.Perm(dict(R.CARDS[REP]), token=True, sick=False)
    p.battlefield.append(tok)
    new, said = copy(p, tok)
    check(len(named(p, "Food token")) == 1 and sum(1 for x in p.battlefield if x.token and x.name == REP) == 2, "the copy's enters trigger runs once", said)

    # a land token and a Role token
    p = seat(REP)
    lands(p)
    p.land_token("New Planet", "{T}: Add one mana of any color.", tapped=False)
    land = named(p, "New Planet token")[0]
    new, said = copy(p, land)
    check(len(new) == 1 and new[0].is_("Land") and new[0].tapped, "a land token", said)
    p = seat(REP, "Mugato", "Horta")
    lands(p)
    mug, horta = named(p, "Mugato")[0], named(p, "Horta")[0]
    p.add_role(mug, "Monster")
    role = next(x for x in p.battlefield if x.role)
    _, said = copy(p, role)
    ch = (p.__dict__.get("pending_choices") or [None])[0]
    check(ch is not None and ch["kind"] == "role", "a Role copy asks what it goes on", said)
    if ch:
        p.resolve_choice(ch, [{"perm": horta, "owner": p}])
    check(sorted(x.attached_to for x in p.battlefield if x.role == "Monster") == sorted([mug.id, horta.id]), "and goes there")

    # refusals: nothing paid
    p = seat(REP, "Mugato")
    lands(p)
    why = refused(lambda: copy(p, None))
    check("token" in why and not named(p, REP)[0].tapped, "no token: refused", why)
    p.artifact_token("Food")
    why = refused(lambda: copy(p, named(p, "Mugato")[0]))
    check("token" in why and not named(p, REP)[0].tapped and not any(x.tapped for x in p.battlefield), "a card isn't a token: refused", why)
    foe = seat()
    foe.artifact_token("Food")
    why = refused(lambda: p.activate(f"#{named(p, REP)[0].id}", target=named(foe, "Food token")[0], target_owner=foe))
    check("you control" in why and not named(p, REP)[0].tapped, "another seat's token: refused", why)
    # no target named: asked; the token gone by then: nothing
    new, said = copy(p, None)
    ch = (p.__dict__.get("pending_choices") or [None])[0]
    check(not new and ch is not None and ch["slot"].get("token_only") and ch["slot"].get("side") == "own", "unnamed: the seat is asked", (said, ch))
    if ch:
        food = named(p, "Food token")[0]
        p.battlefield.remove(food)
        p.resolve_choice(ch, [{"perm": food, "owner": p}])
    check(not named(p, "Food token"), "a token that left isn't copied")
    check(p.can_run("Create a tapped token that's a copy of target token you control.", REP), "the table can run it")


def table():
    t = R.Table()
    try:
        t.start()
        t.turn(M)
        for _ in range(4):
            t.onto(M, "Forest")
        rep = t.onto(M, REP)
        foods = t.perms(M, "Food token")
        check(len(foods) == 1, "Replicator's enters trigger made one Food", foods)
        food = foods[0]["id"]
        mine = t.perm(M, REP)
        ab = mine["abilities"][0]
        check(ab.get("can") is True and [o["ref"] for o in ab.get("target_options") or []] == [f"#{food}"], "the page is told which tokens it may name", ab)
        legal = t.legal(M) if hasattr(t, "legal") else t.call("GET", f"/api/brain/legal?seat={M}", key=t.keys[M])[1]
        c, d = t.act(M, "activate", source=f"#{rep}", target=f"#{rep}")
        check(c != 200 and "token" in str(d), "a non-token is refused", d)
        c, d = t.act(M, "activate", source=f"#{rep}")
        check(c == 200, "activate without a target", d)
        pend = t.state(M).get("pending_choices") or []
        check(len(pend) == 1 and [o["ref"] for o in pend[0]["slot"]["options"]] == [f"#{food}"] or len(t.perms(M, "Food token")) == 2, "asked (or the only token taken)", pend)
        if pend:
            o = {k: v for k, v in pend[0]["slot"]["options"][0].items() if k != "label"}
            c, d = t.act(M, "choose", id=pend[0]["id"], target=o)
            check(c == 200, "the choice is taken", d)
        foods = t.perms(M, "Food token")
        check(len(foods) == 2 and sum(1 for f in foods if f["tapped"]) == 1, "a second Food, tapped", foods)
    finally:
        t.stop()


if __name__ == "__main__":
    for title, fn in (("engine", engine), ("table", table)):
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
