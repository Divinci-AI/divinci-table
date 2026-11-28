"""The next game of a match, with the sideboarding step (retro 2026-11-28): the table and the REAL draft server together, both on free
loopback ports, temp folders. Run: DRAFT_CARDS_JSON=<cards.json> python3 table/tests/retro_1128_sideboard_test.py

Proved: when a game ends the person's sideboard opens on the draft page, numbered by the match's game; the next game waits (past the
countdown) until they press Ready, and is then dealt from the deck they readied; the draft's sideboard closes; Start now keeps the old
deck; the host can hold the next game (past the max wait) and release it; a draft server that is not running delays nothing; nobody's
sideboard opens after the match is over; seat keys and the OBS hand-page address work in every game; nothing from game 1 can be applied
in game 2."""
from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests"), str(HERE.parent / "draft")]
sys.dont_write_bytecode = True
import match_bo3_test_lib as L  # noqa: E402  (skips, exit 77, when the set's card data is not here)

os.environ.setdefault("DRAFT_CARDS_JSON", str(L.cards_path.cards_json()))
LIVE = Path(tempfile.mkdtemp(prefix="sb1128-"))
atexit.register(shutil.rmtree, LIVE, True)               # the scratch draft (its keys and decks) goes with the run
os.environ["DRAFT_LIVE"] = str(LIVE)
import draft_banter  # noqa: E402
import draft_server as S  # noqa: E402

draft_banter.HostVoice.speak = lambda *a, **k: None
draft_banter.Banter.event = lambda *a, **k: None
draft_banter.Banter._queue = lambda *a, **k: "off"

R, check, C, M = L.R, L.check, L.C, L.M


def draft():
    dr = S.Draft(7)
    while not dr.done:
        for seat in S.NAMES:
            if seat not in dr.pending:
                dr.pick(seat, dr.current[seat][0]["id"])
    with dr.lock:
        dr._decks_init()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S.make_handler(dr))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return dr, srv, next(s for s, n in S.NAMES.items() if n == M)


def table(url, countdown="1", max_wait="60"):
    t = L.Table(extra=["--match", "bo3", "--match-countdown", countdown, "--match-max-wait", max_wait], env={"TABLE_DRAFT_URL": url})
    t.open_game()
    return t


def nxt(t):
    return t.match().get("next") or {}


def cards_of(t, seat):
    z = t.zones(seat)
    return (z["hand"] or 0) + (z["library"] or 0) + (z["permanents"] or 0) + (z["graveyard"] or 0)


def post_next(t, seat, action):
    return t.call("POST", "/api/match/next", {"seat": seat, "action": action}, key=t.keys[seat] if seat else None)


def hand_page(t):
    """The OBS browser source's address: the key in the query, no header, no cookie."""
    with urllib.request.urlopen(f"{t.b}/hand?player={M}&key={t.keys[M]}", timeout=10) as r:
        page = r.status
    c, st = t.call("GET", f"/api/brain/state?seat={M}", key=t.keys[M])
    return page == 200 and c == 200 and "hand" in st


dr, srv, seat = draft()
url = f"http://127.0.0.1:{srv.server_address[1]}"

print("\n1. a person sideboards: the table waits, then deals the new deck", flush=True)
t = table(url)
try:
    keys0 = dict(t.keys)
    check(hand_page(t), "game 1: the OBS hand-page address works", "")
    before = cards_of(t, M)
    t.onto(C, "Starfleet Security")
    t.call("POST", "/api/chat", {"by": M, "text": "I cast He's Dead, Jim on Claude's Starfleet Security"})   # (from the table's laptop: read as a move)
    rem = [e for e in t.events() if e.get("type") == "attention" and e.get("kind") == "removal" and e.get("addressee") == C]
    check(bool(rem), "(game 1 raises a removal notice for Claude's seat)", t.events()[-4:])
    old_ev = t.last_id()
    t.end_game(M)
    ok = t.until(lambda: dr.match_for(seat)["sideboard"].get("open"), 15)
    sb = dr.match_for(seat)["sideboard"]
    check(ok and sb.get("over") == 1 and sb.get("game") == 2, "the draft page opens Michael's sideboard: game 1 over, ready for game 2", sb)
    time.sleep(3)                                            # well past the 1 s countdown
    check((nxt(t).get("sideboarding") == [M]) and t.match().get("game_over"), "the next game waits for him past the countdown", t.match().get("next"))
    with dr.lock:
        dk = {"main": dict(dr.decks[seat]["main"]), "basics": dict(dr.decks[seat]["basics"])}
    dk["basics"]["Island"] = dk["basics"].get("Island", 0) + 5
    code, out = dr.set_deck(seat, dk)
    assert code == 200, out
    time.sleep(2.5)
    check(t.match().get("game_over"), "an edit without Ready does not start it", t.match().get("current"))
    want = sum(dk["main"].values()) + sum(dk["basics"].values())
    dr.set_ready(seat, True)
    check(t.next_game(2, 15), "Ready for game 2 starts it", t.match().get("next"))
    t.keep_all()
    check(cards_of(t, M) == want and want != before, "game 2 is dealt from the deck he readied", (before, want, cards_of(t, M)))
    check(cards_of(t, C) == 40, "the other seat's deck is as it was", cards_of(t, C))
    check(t.until(lambda: not dr.match_for(seat)["sideboard"].get("open"), 10), "the draft's sideboard closes when game 2 begins", dr.match_for(seat)["sideboard"])
    check(t.keys == keys0 and hand_page(t), "game 2: the same keys and the same OBS address", "")

    print("\n2. nothing from game 1 reaches game 2", flush=True)
    st = t.call("GET", f"/api/brain/state?seat={C}", key=keys0[C])[1]
    check(all(e["id"] > old_ev for e in st.get("recent_events") or []), "the seat's recent events are this game's only", [e.get("id") for e in st.get("recent_events") or []])
    if rem:
        t.onto(C, "Starfleet Security")
        c, d = t.call("POST", "/api/brain/effect", {"seat": C, "kind": "apply-removal", "event": rem[-1]["id"]}, key=keys0[C])
        check(c == 400 and t.perm(C, "Starfleet Security") is not None, "game 1's removal cannot be applied to game 2's creature", (c, d.get("error") or d.get("said")))
finally:
    t.stop()

print("\n3. Start now keeps the same deck; the host can hold", flush=True)
t = table(url, max_wait="4")
try:
    n0 = cards_of(t, M)
    t.end_game(M)
    check(t.until(lambda: nxt(t).get("sideboarding") == [M], 15), "the sideboard holds the table", t.match().get("next"))
    c, d = post_next(t, None, "wait")
    check(c == 200 and nxt(t).get("host_hold"), "the host holds the next game", (c, d.get("error"), nxt(t)))
    post_next(t, M, "now")
    time.sleep(6)                                            # past the countdown AND the max wait
    check(t.match().get("game_over") and nxt(t).get("host_hold"), "a host's hold outlasts the max wait and a player's Start now", t.match().get("next"))
    c, d = post_next(t, None, "now")
    check(c == 200 and t.next_game(2, 10), "the host releases it", (c, d))
    t.keep_all()
    check(cards_of(t, M) == n0, "never pressed Ready: the same deck as last game", (n0, cards_of(t, M)))
    t.end_game(C)
    check(t.until(lambda: nxt(t).get("sideboarding") == [M], 15), "after game 2 the sideboard opens again, numbered 3", t.match().get("next"))
    check(dr.match_for(seat)["sideboard"].get("game") == 3, "…ready for game 3", dr.match_for(seat)["sideboard"])
    c, d = post_next(t, M, "now")
    check(c == 200 and t.next_game(3, 10), "his Start now starts game 3 at once", (c, d.get("next")))
    t.keep_all()
    t.end_game(C)
    t.until(lambda: t.match().get("over"), 10)
    time.sleep(3)
    check(not dr.match_for(seat)["sideboard"].get("open"), "the match is over: no sideboard for a game that will not be played", dr.match_for(seat)["sideboard"])
    check(not t.match().get("next") and t.match().get("game_over"), "and no further game", t.match())
finally:
    t.stop()

print("\n4. the draft server is not running", flush=True)
srv.shutdown(); srv.server_close()
t = table(url)
try:
    t.end_game(M)
    check(t.next_game(2, 12), "the next game starts after the countdown all the same", t.match().get("next"))
finally:
    t.stop()

print("\nFAILED: " + "; ".join(R.FAILS) if R.FAILS else "\nall good")
sys.exit(1 if R.FAILS else 0)
