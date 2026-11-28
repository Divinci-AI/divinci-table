"""2026-11-28 retro: a player may answer a kill spell with an instant. A pilot's spell that targets an opposing pilot (or one of their
permanents) is held while that player, if they can cast something at instant speed right now, responds or lets it resolve; the held spell
then checks its targets again.

    PYTHONDONTWRITEBYTECODE=1 python3 table/tests/retro_1128_respond_test.py"""
import json
import os
import time
from v6_harness import R, Table, check, run, cast, choices, says

for _n in ("He's Dead, Jim", "Shields Up!", "Plasma Cascade", "Common Goal", "Test of Priorities", "Marooned", "A Good Day to Die", "Highly Illogical", "Energize"):
    R.POOL.setdefault(_n, 4)
R.DECK_MICHAEL = R.deck_file("Michael")
R.DECK_CLAUDE = R.deck_file("Claude")

M, C = "Michael", "Claude"
KILL = "He's Dead, Jim"


def setup(env=None, claude=("Plains", 2), extra=()):
    old = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        t = Table(extra=list(extra))
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    t.start()                                              # Michael's main 1
    t.lands(M, 8, "Swamp")
    if claude:
        t.lands(C, claude[1], claude[0])
    return t


def phase(t):
    return t.call("GET", "/api/phase")[1]


def held(t):
    return phase(t).get("held")


def raw(t, seat, action, **body):
    return t.call("POST", f"/api/brain/{action}", {"seat": seat, **body}, key=t.keys[seat])


def at(t, seat, name):
    return {"at": seat, "ref": f"#{t.perm(seat, name)['id']}"}


def gy(t, seat):
    return t.state(seat).get("graveyard") or []


def kill(t, name="Mugato"):
    return cast(t, M, KILL, targets=[at(t, C, name)])


def response_makes_it_fizzle():
    t = setup()
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        seen = len(t.events(0))
        c, d = kill(t)
        h = held(t) or {}
        check(c == 200 and t.perm(C, "Mugato") is not None and h.get("spell") == KILL and h.get("waiting") == [C],
              "Claude can answer: He's Dead, Jim aimed at its Mugato is held", (c, d.get("said") or d, h))
        check(h.get("targets") == ["Claude's Mugato"] and isinstance(h.get("id"), int), "the table says what it is aimed at", h)
        check((t.state(C).get("held") or {}).get("asked") is True and (t.state(C).get("held") or {}).get("can") == ["Shields Up!"], "Claude's own state: asked, and with what", t.state(C).get("held"))
        mh = t.state(M).get("held") or {}
        check(mh.get("asked") is False and mh.get("can") == [], "the caster's state says nothing of Claude's hand", mh)
        public = json.dumps([e for e in t.events(0)[seen:]]) + json.dumps(phase(t))
        check("Shields Up" not in public, "nothing public names a card in Claude's hand", "")
        la = t.legal(C)
        acts = [(a["action"], a["body"].get("name")) for a in la["actions"]]
        check(("pass", None) in acts and ("cast", "Shields Up!") in acts, "Claude's legal list: cast the instant, or pass", acts)
        c, d = raw(t, M, "end", text="x")
        check(c == 409 and "waiting on passes" in d.get("error", ""), "Michael can't move on while it waits", (c, d.get("error")))
        c, d = raw(t, C, "cast", name="Shields Up!", targets=[at(t, C, "Mugato")])
        time.sleep(0.3)
        check(c == 200 and held(t) is None and t.perm(C, "Mugato") is not None, "Shields Up! resolves first, the Mugato survives", (c, d.get("said") or d, held(t)))
        check(KILL in gy(t, M) and any("fizzles" in x and "hexproof" in x for x in says(t)), "He's Dead, Jim fizzles to the graveyard", (gy(t, M), says(t)[-4:]))
        check(not t.state(M).get("pending_surveil"), "…and none of it happens: no surveil", t.state(M).get("pending_surveil"))
        c, d = t.act(M, "end", text="x")
        check(c == 200, "the turn goes on", (c, d.get("error")))
    finally:
        t.stop()


def pass_resolves():
    t = setup()
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        kill(t)
        c, d = raw(t, C, "pass", player=M, step="main 1")
        check(c == 200 and d.get("responded") == "pass" and held(t) is None, "Claude lets it resolve", (c, d))
        check(t.perm(C, "Mugato") is None and "Mugato" in gy(t, C) and KILL in gy(t, M), "the Mugato is destroyed", (gy(t, C), gy(t, M)))
    finally:
        t.stop()


def no_prompt_when_nothing_to_do():
    t = setup(claude=None)
    try:
        t.onto(C, "Mugato"); t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        c, d = kill(t)
        check(c == 200 and held(t) is None and len(t.perms(C, "Mugato")) == 1, "an instant but no mana: resolves at once", (c, d.get("said") or d))
        t.lands(C, 2, "Plains")
        for p in [x for x in t.state(C)["permanents"] if x["name"] == "Plains"]:
            raw(t, C, "tap", ref=f"#{p['id']}", quiet=True)
        t.turn(M)
        t.onto(M, "Mugato")
        c, d = cast(t, M, KILL, targets=[at(t, M, "Mugato")])
        check(c == 200 and held(t) is None, "a spell aimed at the caster's own creature opens no window", (c, d.get("said") or d, held(t)))
    finally:
        t.stop()
    t = setup()
    try:
        t.hand(C, "Shields Up!")                          # Claude controls no creature or artifact: nothing to aim it at
        t.lands(M, 3, "Mountain")
        c, d = cast(t, M, "Plasma Cascade", targets=[{"player": C}])
        check(c == 200 and held(t) is None, "an instant with no legal target: no prompt", (c, d.get("said") or d, held(t)))
    finally:
        t.stop()


def player_target_and_host_release():
    t = setup()
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        t.lands(M, 3, "Mountain")
        life0 = t.state(C)["life"]
        c, d = cast(t, M, "Plasma Cascade", targets=[{"player": C}])
        h = held(t) or {}
        check(c == 200 and h.get("targets") == [C] and t.state(C)["life"] == life0, "a spell aimed at the player is held", (c, d.get("said") or d, h))
        c, d = t.call("POST", "/api/held/release", {}, key=t.keys[M])
        check(c == 403 and held(t), "a seat key can't release it", (c, d))
        c, d = t.call("POST", "/api/held/release", {})
        time.sleep(0.3)
        check(c == 200 and held(t) is None and any("Plasma Cascade resolves" in x for x in says(t)), "the host releases it: it resolves", (c, d, says(t)[-4:]))
        c, d = t.call("POST", "/api/held/release", {})
        check(c == 409, "nothing left to release", (c, d))
    finally:
        t.stop()


def partial_targets():
    t = setup(claude=("Swamp", 4))
    try:
        t.lands(M, 3, "Forest")
        t.onto(M, "Mugato"); t.onto(M, "Horta"); t.onto(C, "Rogue Artificial Intelligence")
        t.hand(C, KILL)
        c, d = cast(t, M, "Common Goal", targets=[at(t, M, "Mugato"), at(t, M, "Horta"), at(t, C, "Rogue Artificial Intelligence")])
        check(c == 200 and held(t), "Common Goal at Claude's creature is held (Claude can kill a biter)", (c, d.get("said") or d, held(t)))
        c, d = raw(t, C, "cast", name=KILL, targets=[at(t, M, "Mugato")])
        for _ in range(3):
            if t.state(C).get("pending_surveil"):
                raw(t, C, "surveil", bottom=[])
        time.sleep(0.3)
        lines = says(t)
        check(c == 200 and held(t) is None and t.perm(M, "Mugato") is None, "the first biter dies in response", (c, d.get("said") or d, held(t)))
        check(any("Common Goal resolves" in x and "Horta" in x for x in lines) and not any("fizzles" in x for x in lines),
              "the rest still resolves: the other creature deals its damage", lines[-5:])
    finally:
        t.stop()


def own_creature_gone_and_depth():
    t = setup(claude=("Island", 2))
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Test of Priorities")
        t.hand(M, "Highly Illogical"); t.lands(M, 2, "Island")
        kill(t)
        c, d = raw(t, C, "cast", name="Test of Priorities", modes=[2], targets=[at(t, C, "Mugato")])
        time.sleep(0.3)
        check(c == 200 and held(t) is None, "a response is not itself held (one window at a time)", (c, d.get("said") or d, held(t)))
        check(t.perm(C, "Mugato") is None and "Mugato" not in gy(t, C) and KILL in gy(t, M) and any("fizzles" in x for x in says(t)),
              "the target left (exiled until end of turn): the kill spell fizzles", (gy(t, C), says(t)[-4:]))
    finally:
        t.stop()


def aura_gets_hexproofed():
    t = setup()
    try:
        t.lands(M, 3, "Island")
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        c, d = cast(t, M, "Marooned", on=f"#{t.perm(C, 'Mugato')['id']}")
        check(c == 200 and held(t), "an Aura aimed at Claude's creature is held", (c, d.get("said") or d, held(t)))
        c, d = raw(t, C, "cast", name="Shields Up!", targets=[at(t, C, "Mugato")])
        time.sleep(0.3)
        check(c == 200 and held(t) is None and "Marooned" in gy(t, M) and not any(p["name"] == "Marooned" for s_ in (M, C) for p in t.state(s_)["permanents"]),
              "hexproof in response: Marooned goes to the graveyard", (c, d.get("said") or d, gy(t, M), says(t)[-4:]))
    finally:
        t.stop()


def timeout_and_tap():
    t = setup(env={"TABLE_RESPOND_SECS": "3"})
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        kill(t)
        p = next(x for x in t.state(C)["permanents"] if x["name"] == "Plains")
        c, d = raw(t, C, "tap", ref=f"#{p['id']}", quiet=True)
        check(c == 200, "the responder may tap its mana by hand while asked", (c, d.get("error")))
        c, d = raw(t, M, "tap", ref=f"#{next(x for x in t.state(M)['permanents'] if not x['tapped'])['id']}", quiet=True)
        check(c == 409, "the caster waits", (c, d))
        end = time.time() + 10
        while time.time() < end and held(t):
            time.sleep(0.2)
        check(held(t) is None and t.perm(C, "Mugato") is None, "no answer: it resolves when the time runs out (step timeouts off)", held(t))
    finally:
        t.stop()


def back_reset_gameover():
    for what in ("back", "reset", "concede"):
        t = setup(env={"TABLE_RESPOND_SECS": "3"})
        try:
            t.onto(C, "Mugato")
            t.hand(C, "Shields Up!")
            t.turn(M)                                      # a saved point (the start of a step) that already has the set-up in it
            kill(t)
            check(held(t), f"{what}: held", "")
            if what == "back":
                c, d = t.call("POST", "/api/phase/back", {"by": "host", "force": True})
            elif what == "reset":
                c, d = t.call("POST", "/api/reset", {})
            else:
                c, d = raw(t, C, "concede")
            check(c == 200 and held(t) is None, f"{what}: the window is gone", (c, d.get("error"), held(t)))
            n = len(says(t))
            time.sleep(4.0)                                # past the old window's clock
            late = says(t)[n:]
            check(not any("resolves" in x or "countered" in x for x in late), f"{what}: nothing resolves later", late)
            if what == "back":
                check(t.perm(C, "Mugato") is not None and KILL not in gy(t, M), "back: the Mugato lives and the spell is not in the graveyard", gy(t, M))
                c, d = t.act(phase(t)["player"], "end", text="x")      # (BACK may land in the step before: whoever's turn that is goes on)
                check(c == 200, "back: the turn goes on", (c, d.get("error")))
        finally:
            t.stop()


def restore_resolves_with_checks():
    t = setup()
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        kill(t)
        check(held(t), "restore: held", "")
        t.call("POST", "/api/phase/hold", {"on": False})
        raw(t, C, "say", text="thinking")                   # (a saved action: the snapshot holds the waiting spell)
        t.stop()
        snap = next((t.dir / "r").rglob("snapshot.pkl"))
        t2 = Table(extra=["--restore", str(snap)])
        t2.keys = t.keys
        try:
            check(held(t2) is None and t2.perm(C, "Mugato") is None and KILL in gy(t2, M), "after a restart the waiting spell has resolved", (held(t2), gy(t2, M)))
        finally:
            t2.stop()
    finally:
        t.stop()


def bot_passes():
    import importlib.util
    import sys
    from pathlib import Path
    t = setup()
    try:
        t.onto(C, "Mugato")
        t.hand(C, "Shields Up!")
        kill(t)
        keyf = t.dir / "claude.key"
        keyf.write_text(t.keys[C])
        os.environ.update(TABLE_URL=t.b, CLAUDE_SEAT=C, SEAT=C, CLAUDE_KEY_FILE=str(keyf), TABLE_SEAT_KEY_FILE=str(keyf))
        spec = importlib.util.spec_from_file_location("ap", Path(__file__).resolve().parent.parent.parent / "bots" / "claude_autopilot.py")
        ap = importlib.util.module_from_spec(spec)
        sys.argv = ["claude_autopilot.py"]
        spec.loader.exec_module(ap)
        t0 = time.time()
        ok = ap.respond_to_held(phase(t))
        check(ok and held(t) is None and time.time() - t0 < 3 and t.perm(C, "Mugato") is None, "the autopilot answers at once (lets it resolve)", (ok, held(t)))
    finally:
        t.stop()


if __name__ == "__main__":
    run([("a response, then it fizzles", response_makes_it_fizzle), ("pass lets it resolve", pass_resolves),
         ("no prompt when there is nothing to do", no_prompt_when_nothing_to_do), ("player target, host release", player_target_and_host_release),
         ("partial targets", partial_targets), ("target gone; no nesting", own_creature_gone_and_depth), ("hostile Aura", aura_gets_hexproofed),
         ("timeout and tapping", timeout_and_tap), ("back, reset, game over", back_reset_gameover), ("restore", restore_resolves_with_checks),
         ("autopilot", bot_passes)])
