"""Draft night, 2026-12-13/14, two people at the table: a land went down in upkeep; BACK left a player's lands looking stuck; a haste token showed
"summoning sick"; a removal spell resolved before its target's controller could answer; nothing could return a card from a graveyard; and a surveil
was said as "kept on top" without asking. Tables of their own on free ports (never a live game's).

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 python3 table/tests/retro_1214_rules_test.py"""
import json
import os
import time
import urllib.request
from pathlib import Path
from v6_harness import R, Table, check, run, cast, says
import cards_path
import make_deck_json_shim as shim

for _n in ("He's Dead, Jim", "Shields Up!", "Sylvia Tilly, Joy of Discovery", "L'Rell, Fierce Visionary", "D'Vana Tendi, Optimistic Ensign",
           "Tricorder", "Horta", "Mugato"):
    R.POOL.setdefault(_n, 4)


def deck(name):
    """The harness deals only the main set: B'Elanna is from the commander set, added by hand."""
    f = Path(R.deck_file(name))
    d = json.loads(f.read_text())
    belanna = next(c for c in json.load(open(cards_path.cards_json())) if c["name"] == "B'Elanna Torres, Scrapper")
    d["mainBoard"].append(shim.entry(belanna, 4))
    f.write_text(json.dumps(d))
    return str(f)


R.DECK_MICHAEL, R.DECK_CLAUDE = deck("Michael-1214"), deck("Claude-1214")

M, C = "Michael", "Claude"
KILL = "He's Dead, Jim"


def table(env=None, extra=()):
    old = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        return Table(extra=list(extra))
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def phase(t):
    return t.call("GET", "/api/phase")[1]


def raw(t, seat, action, **body):
    return t.call("POST", f"/api/brain/{action}", {"seat": seat, **body}, key=t.keys[seat])


def host(t, seat, action, **body):
    return t.call("POST", f"/api/brain/{action}", {"seat": seat, **body})


def drive(t, seat, who="autopilot"):
    """The seat says what is playing it, as the autopilot's own requests do."""
    r = urllib.request.Request(t.b + "/api/brain/untap", method="POST", data=json.dumps({"seat": seat, "ref": "#0"}).encode(),
                               headers={"Content-Type": "application/json", "X-Seat-Key": t.keys[seat], "X-Seat-Driver": who})
    try:
        urllib.request.urlopen(r, timeout=30).read()
    except urllib.error.HTTPError:
        pass                                                 # (nothing to untap: the header is what counts)


def pid(t, seat, name):
    return t.perm(seat, name)["id"]


def land_waits_for_the_main_phase():
    t = table(extra=["--pilot-auto-begin", "off"])
    try:
        t.keys = {n: t.call("POST", "/api/seat/claim", {"name": n}, key="dev-" + n)[1].get("key", "") for n in (C, M)}
        t.call("POST", "/api/phase/windows", {"on": False, "by": "host"}, host=False)
        t.call("POST", "/api/phase/next", {"by": C, "key": t.keys[C]}, key=t.keys[C])
        for step in ("untap", "upkeep"):
            if phase(t).get("step") != step:
                t.act(C, "next")                              # (auto-begin is off: the seat walks its own turn's start)
            t.hand(C, "Plains")
            n0 = len(t.perms(C, "Plains"))
            c, d = raw(t, C, "land", name="Plains")
            check(c == 400 and "main phase" in str(d.get("error")) and step in str(d.get("error")) and len(t.perms(C, "Plains")) == n0
                  and phase(t).get("step") == step, f"a land pressed in {step} is refused and nothing moves", (c, d.get("error") or d, phase(t).get("step")))
        c, d = t.act(C, "begin")
        c2, d2 = t.act(C, "land", name="Plains")
        check(c == 200 and c2 == 200 and len(t.perms(C, "Plains")) == 1, "after Begin, in main 1, it is played", (c, d.get("error"), c2, d2.get("error")))
    finally:
        t.stop()


def back_says_it_is_before_the_untap_step():
    t = table()
    try:
        t.start()
        land = t.onto(M, "Swamp")
        c, d = t.act(M, "tap", ref=f"#{land}")
        check(c == 200 and t.perm(M, "Swamp")["tapped"], "Michael taps a land", (c, d.get("error")))
        t.turn(C)
        t.turn(M)
        check(not t.perm(M, "Swamp")["tapped"], "his untap step untaps it", t.perm(M, "Swamp"))
        since = len(t.events(0))
        for _ in range(2):
            c, d = t.call("POST", "/api/phase/back", {"by": M}, key=t.keys[M])
            c2, d2 = t.call("POST", "/api/phase/back/confirm", {"by": C}, key=t.keys[C])
            if phase(t).get("player") == C:
                break
        line = next((x for x in says(t)[::-1] if x.startswith("Back to")), "")
        check(phase(t).get("player") == C and t.perm(M, "Swamp")["tapped"], "BACK goes into Claude's turn, where the land is still tapped",
              (c, d, c2, d2, phase(t).get("player"), since))
        check("before Michael's untap step" in line and "untap when Michael's turn starts again" in line, "…and the log says why", line)
    finally:
        t.stop()


def haste_is_not_summoning_sick():
    t = table()
    try:
        t.start()
        t.onto(M, "L'Rell, Fierce Visionary")
        t.onto(M, "Horta")
        t.next_to(M, "beginning of combat")
        tok = t.perm(M, "Klingon Warrior token")
        check(tok is not None and tok["sick"] is False, "the haste token carries no summoning-sick mark on Michael's page", tok)
        seen = [p for p in t.board(M)["permanents"] if "Klingon Warrior" in str(p.get("name"))]
        check(bool(seen) and not seen[0].get("sick"), "…nor on the board page", seen)
        theirs = [x for x in t.state(C)["opponents"][M]["creatures"] if "Klingon" in x["name"]]
        check(bool(theirs) and not theirs[0]["sick"], "…nor in what the opponent is told", theirs)
        c, d = host(t, M, "token", name="Operative", power=2, toughness=2, keywords=["Haste"])      # a haste token made by hand
        made = t.perm(M, "Operative token")
        check(c == 200 and made is not None and made["sick"] is False, "a haste token the host made carries no mark either", (c, d.get("error"), made))
        check(t.perm(M, "Horta")["sick"] is True, "a creature without haste put down this turn still does", t.perm(M, "Horta"))
    finally:
        t.stop()


def held_setup(env):
    t = table(env)
    t.start()
    t.lands(M, 8, "Swamp")
    t.lands(C, 2, "Plains")
    t.onto(C, "Mugato")
    t.hand(C, "Shields Up!")
    return t


def kill(t):
    return cast(t, M, KILL, targets=[{"at": C, "ref": f"#{pid(t, C, 'Mugato')}"}])


def person_gets_time_to_respond():
    t = held_setup({})
    try:
        kill(t)
        h = phase(t).get("held") or {}
        check(h.get("waiting") == [C] and h.get("seconds_left", 0) > 120, "with nothing configured a person has minutes, not 20 s", h)
    finally:
        t.stop()
    t = held_setup({"TABLE_RESPOND_SECS": "2", "TABLE_RESPOND_HUMAN_SECS": "9"})
    try:
        kill(t)
        time.sleep(4.5)
        check(bool(phase(t).get("held")) and t.perm(C, "Mugato") is not None, "past the bots' time a person is still waited for", phase(t).get("held"))
        time.sleep(7)
        check(not phase(t).get("held") and t.perm(C, "Mugato") is None, "a person who never answers does not hang the table", phase(t).get("held"))
    finally:
        t.stop()
    t = held_setup({"TABLE_RESPOND_SECS": "2", "TABLE_RESPOND_HUMAN_SECS": "60"})
    try:
        drive(t, C)
        kill(t)
        h = phase(t).get("held") or {}
        time.sleep(4.5)
        check(h.get("seconds_left", 99) <= 2 and not phase(t).get("held") and t.perm(C, "Mugato") is None, "a seat the autopilot plays keeps the short wait", (h, phase(t).get("held")))
    finally:
        t.stop()


def host_returns_a_card():
    t = table()
    try:
        t.start()
        t.hand(M, "Sylvia Tilly, Joy of Discovery")
        c, d = host(t, M, "discard", name="Sylvia Tilly, Joy of Discovery")
        check(c == 200, "Tilly is in Michael's graveyard", (c, d.get("error")))
        c, d = raw(t, M, "return", name="Sylvia Tilly, Joy of Discovery")
        check(c == 403 and t.perm(M, "Sylvia Tilly, Joy of Discovery") is None, "a player's own key can't do it", (c, d))
        since = max([e.get("id", 0) for e in t.events(0)] or [0])
        c, d = host(t, M, "return", name="Sylvia Tilly, Joy of Discovery")
        st = t.state(M)
        check(c == 200 and t.perm(M, "Sylvia Tilly, Joy of Discovery") is not None and "Sylvia Tilly, Joy of Discovery" not in st["graveyard"],
              "the host returns her to the battlefield", (c, d.get("error") or d.get("said")))
        check(any("returns from my graveyard to the battlefield (the host's ruling)" in x for x in says(t, since)), "the log says so", says(t, since))
        check(st.get("pending_surveil") == 2, "her enters trigger fires: Michael is asked to surveil 2", st.get("pending_surveil"))
        c, d = host(t, M, "return", name="Mugato")
        check(c >= 400 and "graveyard" in str(d.get("error")), "a card that isn't there is refused", (c, d))
    finally:
        t.stop()


def activate(t, name, **body):
    p = t.perm(M, name)
    ix = next(i for i, a in enumerate(p.get("abilities") or []) if "urveil" in json.dumps(a))
    a = p["abilities"][ix]
    return t.act(M, "activate", source=f"#{p['id']}", index=a.get("index", ix), **body)


def surveil_always_asks():
    t = table()
    try:
        t.start()
        t.lands(M, 8, "Island")
        t.lands(M, 2, "Swamp")
        t.lands(M, 2, "Mountain")
        for name, n, tail in (("D'Vana Tendi, Optimistic Ensign", 1, None), ("B'Elanna Torres, Scrapper", 2, "reveal the top card")):
            t.onto(M, name)
            t.turn(M)
            since = max([e.get("id", 0) for e in t.events(0)] or [0])
            c, d = activate(t, name)
            st = t.state(M)
            said = says(t, since)
            check(c == 200 and st.get("pending_surveil") == n and len(st.get("surveil_cards") or []) == n and not any("on top" in x for x in said),
                  f"{name}: its ability asks Michael to surveil {n}; nothing is kept for him", (c, d.get("error"), st.get("pending_surveil"), said))
            if tail:
                check(any("by hand" in x and tail in x for x in said), "…and the rest of the ability is said, not dropped", said)
            c, d = t.act(M, "surveil", graveyard=st.get("surveil_cards") or [])
            check(c == 200 and not t.state(M).get("pending_surveil"), "…and his answer is carried out", (c, d.get("error")))
        t.onto(M, "Tricorder")
        src = f"#{pid(t, M, 'Tricorder')}"
        since = max([e.get("id", 0) for e in t.events(0)] or [0])
        c, d = t.act(M, "effect", kind="surveil", source=src)
        check(c == 200 and t.state(M).get("pending_surveil") == 1 and not any("on top" in x for x in says(t, since)),
              "the page's Surveil button: Michael is asked, and nothing says 'leave it on top' before he chooses", (c, d.get("error"), says(t, since)))
        t.act(M, "surveil", graveyard=[])
        c, d = t.act(M, "effect", kind="surveil", source=src, n=2)
        check(c == 200 and t.state(M).get("pending_surveil") == 2, "a 'surveil 2' button looks at two cards", (c, d.get("error"), t.state(M).get("pending_surveil")))
    finally:
        t.stop()


run([("land only in the main phase", land_waits_for_the_main_phase),
     ("BACK says it is before the untap step", back_says_it_is_before_the_untap_step),
     ("haste is not summoning sick", haste_is_not_summoning_sick),
     ("response window", person_gets_time_to_respond),
     ("host returns a card", host_returns_a_card),
     ("surveil always asks", surveil_always_asks)])
