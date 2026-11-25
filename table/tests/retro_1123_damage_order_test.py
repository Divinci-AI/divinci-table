"""Game retro 2026-11-23: the ATTACKER's damage-assignment order (C.R. 510.1c), and the blockers' damage summary.

Seen at a table: a 5-power attacker was blocked by a 2/1 and by a creature pumped to 7/7 after blocks. The table assigned the damage ITSELF, in
the order the blocks were declared, never asking the attacker, and said the 2/1 blocker "deals 7 back" (the pooled total).

Now: a person attacking into MORE THAN ONE blocker is asked on their page, one pick per position (the last is what is left), and damage follows
that order strictly. An agent seat (autopilot, model, engine) is not asked: the table orders for it at once (least lethal damage first). A
person who doesn't answer in TABLE_DAMAGE_ORDER_SECS gets that same order. The summary names each blocker's own damage.

The engine on its own first (seeded seats), then real tables on free ports through the seats' own keys.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1123_damage_order_test.py
    R1123_ONLY="engine|table"   only the sections whose title names one of these
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_game4_test as R  # noqa: E402
import player  # noqa: E402
from ai_turn import combat_order_policy, resolve_block  # noqa: E402

LIVE_PORTS = (8800, 8801, 8820, 8830, 8883)
_free0 = R.free_port
R.free_port = lambda: next(p for p in iter(_free0, None) if p not in LIVE_PORTS)   # never a live game's port
check, CARDS = R.check, R.CARDS
R.POOL.update({"Cybernetic Specialist": 6, "Astute Terraformer": 6, "Elim Garak, Simple Tailor": 2,
               "Tal Shiar Operative": 6, "Xindi Surveyors": 6})
R.DECK_MICHAEL, R.DECK_CLAUDE = R.deck_file("Michael-1123"), R.deck_file("Claude-1123")


def bc(name, pw, tg, kws=()):
    """A blocker card as an engine test builds it (the duel helper's shape): a creature with printed power/toughness."""
    return {"name": name, "types": ["Creature"], "power": str(pw), "toughness": str(tg), "keywords": list(kws), "text": " ".join(kws)}


def duel(blockers, ap="5", at="5", atk_kws=(), trample=False, name="Targ Wrangler"):
    """The live case's stage: an attacking creature, and the blockers ON THE DEFENDER'S BOARD as they were declared."""
    A_ = player.VirtualPlayer(R.DECK_MICHAEL, "Att", seed=1)
    Dv = player.VirtualPlayer(R.DECK_CLAUDE, "Def", seed=1)
    a_ = player.Perm({"name": name, "types": ["Creature"], "power": ap, "toughness": at, "keywords": list(atk_kws), "text": " ".join(atk_kws)}, sick=False)
    blk = [player.Perm(b, sick=False) for b in blockers]
    Dv.battlefield += blk
    A_.battlefield.append(a_)
    A_.life = 20
    return A_, Dv, a_, blk


def hit(Dv, a_, A_, blk, amount, order=None, trample=False):
    from ai_turn import resolve_block as rb
    r = rb(Dv, blk[0], amount, trample, a_.name, atk=a_, atk_owner=A_, more=blk[1:], order=order)
    Dv.drain()
    return r


def engine_order():
    # THE CASE SEEN: Targ Wrangler (5) into Cybernetic Specialist (2/1) + pumped Astute (7/7, a 2/2 with its pump as counters here).
    spec = bc("Cybernetic Specialist", 2, 1)
    astu = bc("Astute Terraformer", 2, 2)
    # nobody asked: the blockers' declaration order is the assignment (the one the table used, and the reason it is now asked)
    A_, Dv, a_, blk = duel([spec, astu])
    blk[-1].counters = 5                                # Astute at 7/7 (the +2/+2 pump read as counters for the test)
    r = hit(Dv, a_, A_, blk, 5)
    check(r["attacker_died"] == "Targ Wrangler" and blk[0].damage == 1 and blk[1].damage == 4,
          "declaration order without a question (the old shape): 1 to the Specialist (lethal), 4 into Astute", (r, [b.damage for b in blk]))
    check(any("Cybernetic Specialist deals 2; Astute Terraformer deals 7 — Targ Wrangler dies." in x for x in r["said"]),
          "…and the summary names each blocker's OWN damage, not one pooled 'deals 9 back'", r["said"])
    check(not any("deals 9" in x for x in r["said"]), "…no pooled number anywhere", r["said"])

    # THE ORDER THE ATTACKER WANTED: all 5 on pumped-Astute, the Specialist untouched
    A_, Dv, a_, blk = duel([spec, astu])
    blk[-1].counters = 5
    r = hit(Dv, a_, A_, blk, 5, order=[blk[1].id, blk[0].id])
    check(blk[0].damage == 0 and blk[0] in Dv.battlefield and blk[1].damage == 5 and blk[1] in Dv.battlefield,
          "order first = Astute: 5 into it (survives at 2), the Specialist takes nothing", ([b.damage for b in blk], [b in Dv.battlefield for b in blk]))
    check(r["attacker_died"] == "Targ Wrangler" and Dv.life == 20,
          "…the blockers' 2 + 7 still kill the attacker back, and the defender's life never moved", (r["attacker_died"], Dv.life, r["said"]))
    check(any("Astute Terraformer deals 7; Cybernetic Specialist deals 2 — Targ Wrangler dies." in x for x in r["said"]),
          "…and the summary follows the order's blockers", r["said"])

    # the other way round is the same as the declaration order: nothing changes but by the attacker's say-so
    A_, Dv, a_, blk = duel([spec, astu])
    blk[-1].counters = 5
    r2 = hit(Dv, a_, A_, blk, 5, order=[blk[0].id, blk[1].id])
    check(blk[0].damage == 1 and blk[1].damage == 4 and r2["attacker_died"] == "Targ Wrangler",
          "the assigned order may keep the declaration order: the same 1 + 4", ([b.damage for b in blk], r2["attacker_died"]))

    # trample rolls over the way it already did: the order is still the order
    A_, Dv, a_, blk = duel([spec, astu], ap="9", at="9", atk_kws=("Trample",), trample=True)
    blk[-1].counters = 5
    r = hit(Dv, a_, A_, blk, 9, order=[blk[1].id, blk[0].id], trample=True)
    check(blk[0].damage == 1 and blk[0] not in Dv.battlefield and blk[1].damage == 7 and blk[1] not in Dv.battlefield and r["through"] == 1,
          "9 trampoline in the order: 7 fills Astute, 1 fills the Specialist, the trample rolls over", (r, [b.damage for b in blk]))
    check(any("1 tramples over" in x for x in r["said"]), "…and the trample is said as before", r["said"])

    # a double striker's two steps keep ONE order: the first blocker is eaten in both, the next takes what is left
    A_, Dv, a_, blk = duel([spec, astu], ap="3", at="3", atk_kws=("Double strike",))
    blk[-1].counters = 5
    r = hit(Dv, a_, A_, blk, 3, order=[blk[1].id, blk[0].id])
    check(blk[1].damage == 6 and blk[1] in Dv.battlefield and blk[0].damage == 0 and blk[0] in Dv.battlefield,
          "6 over two steps into a 7-toughness first blocker: it lives at 2 damaged, the next takes nothing", ([b.damage for b in blk], [b in Dv.battlefield for b in blk]))
    A_, Dv, a_, blk = duel([spec, astu], ap="3", at="3", atk_kws=("Double strike",))
    blk[-1].counters = 5
    r = hit(Dv, a_, A_, blk, 3, order=[blk[0].id, blk[1].id])
    check(blk[0] not in Dv.battlefield and blk[1].damage == 5 and blk[1] in Dv.battlefield,
          "…reversed, the 2/1 dies and the remainder rolls into Astute in both steps", ([b.damage for b in blk], [b in Dv.battlefield for b in blk]))

    # an order naming a blocker that has left play is harmless: the pack is the leftovers, ordered, plus the leftovers' own order
    A_, Dv, a_, blk = duel([spec, astu])
    blk[-1].counters = 5
    r = hit(Dv, a_, A_, blk, 5, order=[999999, blk[1].id, blk[0].id])
    check(blk[0].damage == 0 and blk[1].damage == 5 and r["attacker_died"] == "Targ Wrangler",
          "an order with an id that isn't a blocker: the real ones still get theirs", ([b.damage for b in blk], r["attacker_died"]))


def engine_summary():
    # ONE blocker keeps the old line, its OWN damage, and no 'dies' while it left the attacker alive (the pooled prefix is gone both ways)
    A_, Dv, a_, blk = duel([bc("Astute Terraformer", 2, 2)], ap="5", at="20")
    blk[0].counters = 5
    r = hit(Dv, a_, A_, blk, 9)
    check(r["attacker_died"] is None and blk[0] not in Dv.battlefield
          and any(x == "Astute Terraformer deals 7 back." for x in r["said"]),
          "one blocker: its OWN 7 (it died to the 9, the 20-toughness attacker did not)", r["said"])
    # two blockers, named one clause each; the further one may deal MORE than the first
    A_, Dv, a_, blk = duel([bc("Horta Jr", 1, 1), bc("Astute Terraformer", 2, 2)], ap="5", at="20")
    blk[1].counters = 5
    r = hit(Dv, a_, A_, blk, 9)
    check(r["attacker_died"] is None and any(x == "Horta Jr deals 1; Astute Terraformer deals 7." for x in r["said"]),
          "two blockers into a 20-toughness attacker: one clause each (1; 7), no suffix (8 < 20: the attacker lives)", r["said"])
    # a double-striking blocker's own damage is its BOTH STRIKES, not the pack's
    A_, Dv, a_, blk = duel([bc("Def One", 2, 9, kws=("Double strike",))], ap="2", at="3")
    r = hit(Dv, a_, A_, blk, 2)
    check(any(x == "Def One deals 4 back — Targ Wrangler dies." for x in r["said"]) and r["attacker_died"] == "Targ Wrangler",
          "a double-strike blocker: 2 + 2 of its OWN, then 'dies'", r["said"])
    # lifelink on the blockers' side is still per-hit lines, untouched
    A_, Dv, a_, blk = duel([bc("Neelix Jr", 2, 2, kws=("Lifelink",))], ap="5", at="20")
    life0 = Dv.life
    r = hit(Dv, a_, A_, blk, 1)
    check(any("Lifelink: I gain 2." in x for x in r["said"]) and Dv.life == life0 + 2,
          "a blocker's lifelink says its gain (the engine's one life-writer)", (r["said"], Dv.life))


def engine_policy():
    A_, Dv, a_, blk = duel([bc("Astute Terraformer", 2, 2), bc("Cybernetic Specialist", 2, 1)])
    blk[0].counters = 5
    p_ = combat_order_policy(Dv, blk)
    check([Dv.stats(b) for b in p_] == [(2, 1), (7, 7)], "the table's policy: least lethal damage first", [Dv.stats(b) for b in p_])
    blk[0].damage = 7 - 0
    check(combat_order_policy(Dv, blk)[0] is blk[0], "…damage already marked counts", [b.damage for b in blk])
    x = [player.Perm(bc("Tal Shiar Operative", 2, 2), sick=False), player.Perm(bc("Xindi Surveyors", 3, 2), sick=False)]
    check(combat_order_policy(Dv, x) == [x[1], x[0]], "equal lethal damage: the bigger power first", [Dv.stats(b) for b in x])
    y = [player.Perm(bc("Twin A", 2, 2), sick=False), player.Perm(bc("Twin B", 2, 2), sick=False)]
    check(combat_order_policy(Dv, y[::-1]) == y, "same on both counts: the lower id", [b.id for b in y])
    z = [player.Perm(bc("Wall", 0, 1, kws=("Indestructible",)), sick=False), player.Perm(bc("Big", 2, 9), sick=False)]
    check(combat_order_policy(Dv, z) == [z[1], z[0]], "an indestructible blocker goes last", [Dv.stats(b) for b in z])

    # the question's answer is the PICK SEQUENCE (not sorted indices); the position not asked is what is left
    A_, Dv, a_, blk = duel([bc("Horta Jr", 1, 1), bc("Cybernetic Specialist", 2, 1), bc("Astute Terraformer", 2, 2)])
    ids = [b.id for b in blk]
    opts = [{"label": Dv.shown(b), "do": {"kind": "note", "text": "", "bid": b.id}} for b in blk]
    A_.ask_option(None, "Damage-assignment order", opts, label="first?", n=2,
                  then={"source": "Targ Wrangler", "order": True, "call": "combat_damage_order_store",
                        "args": ["#77", [[b.id, Dv.shown(b)] for b in blk]]})
    pend = A_.__dict__["pending_choices"]
    out = A_.resolve_choice(pend[0], [{"option": 2}, {"option": 0}])
    check(A_.__dict__["damage_orders"]["#77"] == [ids[2], ids[0], ids[1]], "picks in pick order, the unasked one last", A_.__dict__.get("damage_orders"))
    check(any("damage order: Astute Terraformer, then Horta Jr, then Cybernetic Specialist." in x for x in out), "…said, named in order", out)
    A_.combat_damage_order_store("#78", [[ids[0], "a"], [ids[1], "b"]], [ids[1], ids[1], 424242])
    check(A_.__dict__["damage_orders"]["#78"] == [ids[1], ids[0]], "repeats and unknown ids are dropped", A_.__dict__["damage_orders"])


M, C = "Michael", "Claude"
TARG = "Targ Wrangler"


def stage(t, extra_blocker=None, attack=True):
    """Michael's 5/3 attacks Claude, blocked by the pumped Astute (7/7, declared first), the 2/1 Specialist, and maybe a third."""
    ids = {"targ": t.onto(M, TARG), "cyb": t.onto(C, "Cybernetic Specialist"), "ast": t.onto(C, "Astute Terraformer")}
    t.act(C, "surveil", graveyard=[])                  # the Specialist's enters-surveil, settled
    t.call("POST", "/api/brain/counter", {"seat": C, "ref": f"#{ids['ast']}", "n": 5})
    if extra_blocker:
        ids["more"] = t.onto(C, extra_blocker)
    t.turn(M)
    c, d = t.act(M, "attack", assign={f"#{ids['targ']}": C})
    check(c == 200, "the 5/3 attacks", (c, d))
    blockers = [f"#{ids[k]}" for k in ("ast", "cyb", "more") if k in ids]
    c, d = t.act(C, "block", attacker=f"#{ids['targ']}", blockers=blockers)
    check(c == 200, "the defender declares the blockers (the big one first)", (c, d))
    return ids


def pending(t, seat):
    return t.state(seat).get("pending_choices") or []


def pick(t, seat, i, item=None):
    item = item or pending(t, seat)[0]
    return t.call("POST", "/api/brain/choose", {"seat": seat, "id": item["id"], "target": {"at": seat, "ref": f"opt:{i}"}}, key=t.keys[seat])


def said(t, since):
    return " ".join(e.get("text") or "" for e in t.events(since) if e.get("type") == "say")


def labels(item):
    return [o.get("label", "").rsplit(" (#", 1)[0] for o in item["slot"].get("options") or []]


def table_person():
    t = R.Table()
    t.start()
    try:
        ids = stage(t)
        ev = len(t.events(0))
        t.act(M, "damage")                                 # the attacker's pass; the window closes; THE ORDER IS ASKED
        c, d = t.act(M, "damage")                          # pressing again only says why it waits
        pend = pending(t, M)
        check(len(pend) == 1 and pend[0]["source"] == TARG, "the ATTACKER owes the order", pend)
        check(c == 409 and "damage-assignment order" in str(d.get("error", "")).lower(), "`damage` says why it waits", (c, d))
        check(labels(pend[0]) == ["Cybernetic Specialist 2/1", "Astute Terraformer 7/7"], "the options, with current size", labels(pend[0]))
        check(not pending(t, C), "the DEFENDER is asked nothing", pending(t, C))
        check(t.perm(C, "Cybernetic Specialist") and t.perm(C, "Astute Terraformer")["damage"] == 0, "no damage yet", t.state(C)["permanents"])
        c, d = t.call("POST", "/api/brain/cast", {"seat": C, "name": "Energize"}, key=t.keys[C])
        check(c == 409 and "assigning combat damage" in str(d.get("error")), "nobody acts while damage is being assigned", (c, d))
        c, d = pick(t, M, 1)                               # the person puts ASTUTE first: their say wins over the table's policy
        check(c == 200, "the one pick of two blockers", (c, d))
        ast, cyb = t.perm(C, "Astute Terraformer"), t.perm(C, "Cybernetic Specialist")
        check(cyb and cyb["damage"] == 0 and ast and ast["damage"] == 5, "all 5 on the pumped blocker, the 2/1 untouched", (cyb, ast))
        text = said(t, ev)
        check("damage order: Astute Terraformer, then Cybernetic Specialist." in text, "the order is said", text[-600:])
        check("Astute Terraformer deals 7; Cybernetic Specialist deals 2" in text and "deals 9" not in text, "each blocker's own damage", text[-600:])
        check(not pending(t, M) and t.perm(M, TARG) is None, "answered; the attacker died", (pending(t, M), t.perm(M, TARG)))
    finally:
        t.stop()


def table_three_back_restart():
    t = R.Table()
    t.start()
    t2 = None
    try:
        stage(t, extra_blocker="Tal Shiar Operative")
        t.act(M, "damage")
        first = pending(t, M)
        check(len(first) == 1 and len(first[0]["slot"]["options"]) == 3, "three blockers: three to pick from", first)
        # BACK while the question is open
        c, d = t.call("POST", "/api/phase/back", {"by": "host"})
        check(c == 200, "BACK with the question open", (c, d))
        att = (t.call("GET", "/api/phase")[1].get("combat") or {}).get("attacks") or []
        check(bool(pending(t, M)) == bool(att and att[0]["stage"] == "order"), "…no question left over without its combat", (pending(t, M), att))
        for _ in range(6):
            if pending(t, M):
                break
            ph = t.call("GET", "/api/phase")[1]
            a = (ph.get("combat") or {}).get("attacks") or []
            if a and a[0]["stage"] == "blocks":
                refs = [f"#{p['id']}" for p in t.state(C)["permanents"] if p["name"] in ("Astute Terraformer", "Cybernetic Specialist", "Tal Shiar Operative")]
                t.act(C, "block", attacker=f"#{t.perm(M, TARG)['id']}", blockers=refs)
            elif not a:
                t.act(M, "attack", assign={f"#{t.perm(M, TARG)['id']}": C})
            else:
                t.act(M, "damage")
        pend = pending(t, M)
        check(len(pend) == 1, "…and the question is asked again", (pend, t.call("GET", "/api/phase")[1]))
        want = labels(pend[0])
        c, d = pick(t, M, 1)
        pend = pending(t, M)
        check(c == 200 and len(pend) == 1 and pend[0]["slot"].get("taken") == ["opt:1"] and "next" in pend[0]["slot"]["label"],
              "the 1st pick is in; the 2nd position is asked", (c, d, pend, want))
        c, d = pick(t, M, 1)
        check(c != 200, "the same blocker twice is refused", (c, d))
        # a restart with the question half answered
        t.stop()
        snap = next((t.dir / "r").rglob("snapshot.pkl"))
        keys = t.keys
        t2 = R.Table(extra=["--restore", str(snap)])
        t2.keys = keys
        pend = pending(t2, M)
        check(len(pend) == 1 and pend[0]["slot"].get("taken") == ["opt:1"], "restored: the question is still open, half answered", pend)
        ev = len(t2.events(0))
        c, d = pick(t2, M, 2)
        check(c == 200 and not pending(t2, M), "the 2nd pick finishes it", (c, d, pending(t2, M)))
        text = said(t2, ev)
        check(t2.perm(M, TARG) is None and "damage order: " + ", then ".join(want[i].rsplit(" ", 1)[0] for i in (1, 2, 0)) + "." in text,
              "damage dealt in the chosen order", (want, text[-700:]))
    finally:
        t.stop()
        if t2:
            t2.stop()


def table_agent():
    t = R.Table()
    t.start()
    try:
        c, d = t.call("POST", "/api/seat/played-by", {"seat": M, "kind": "model", "label": "test-bot"})
        check(c == 200, "the attacking seat is played by an agent", (c, d))
        stage(t)
        c, d = t.act(M, "damage")
        ev = 0
        check(c == 200 and not pending(t, M), "an agent seat is not asked and does not wait", (c, d, pending(t, M)))
        ast, cyb = t.perm(C, "Astute Terraformer"), t.perm(C, "Cybernetic Specialist")
        check(cyb is None and ast and ast["damage"] == 4, "the policy's order: the 2/1 dies first, 4 on the rest", (cyb, ast))
        check("damage order: Cybernetic Specialist, then Astute Terraformer." in said(t, ev), "…said", said(t, ev)[-600:])
    finally:
        t.stop()


def table_never_blocks():
    old = os.environ.get("TABLE_DAMAGE_ORDER_SECS")
    os.environ["TABLE_DAMAGE_ORDER_SECS"] = "3"
    try:
        t = R.Table()
        t.start()
    finally:
        os.environ.pop("TABLE_DAMAGE_ORDER_SECS") if old is None else os.environ.__setitem__("TABLE_DAMAGE_ORDER_SECS", old)
    try:
        stage(t)
        ev = len(t.events(0))
        t.act(M, "damage")
        check(len(pending(t, M)) == 1, "asked", pending(t, M))
        end = time.time() + 20
        while pending(t, M) and time.time() < end:
            time.sleep(0.5)
        text = said(t, ev)
        check(not pending(t, M) and t.perm(C, "Cybernetic Specialist") is None and "no order was chosen in 3 s" in text,
              "no answer: the table orders it and deals the damage", (pending(t, M), text[-600:]))
    finally:
        t.stop()
    t = R.Table()
    t.start()
    try:
        ids = stage(t)
        t.act(M, "damage")
        check(len(pending(t, M)) == 1, "asked", pending(t, M))
        c, d = t.call("POST", "/api/brain/manual", {"seat": C, "op": "move", "ref": f"#{ids['cyb']}", "to": "graveyard"}, key=t.keys[C])
        end = time.time() + 20
        while pending(t, M) and time.time() < end:
            time.sleep(0.5)
        ast = t.perm(C, "Astute Terraformer")
        check(not pending(t, M) and ast and ast["damage"] == 5, "a blocker leaves: the question is taken back, damage is dealt", (c, d, pending(t, M), ast))
    finally:
        t.stop()


SECTIONS = [("engine: the attacker's order (C.R. 510.1c)", engine_order), ("engine: the blockers' damage summary names each blocker", engine_summary),
            ("engine: the table's own policy, and the parked answer records the pick sequence", engine_policy),
            ("table: a person is asked, and their order is followed", table_person),
            ("table: three blockers, BACK and a restart with the question open", table_three_back_restart),
            ("table: an agent seat never waits", table_agent), ("table: the question never blocks for good", table_never_blocks)]

if __name__ == "__main__":
    only = os.environ.get("R1123_ONLY")
    for title, fn in SECTIONS:
        if only and not any(k.lower() in title.lower() for k in only.split("|")):
            continue
        print("\n" + title, flush=True)
        try:
            fn()
        except Exception as e:  # noqa: BLE001 — one section that throws is one failure
            traceback.print_exc()
            check(False, f"{title}: raised {type(e).__name__}", e)
    shutil.rmtree(R.TMP, ignore_errors=True)
    print(("\nFAILED: " + "; ".join(R.FAILS)) if R.FAILS else "\nall good", flush=True)
    sys.exit(1 if R.FAILS else 0)
