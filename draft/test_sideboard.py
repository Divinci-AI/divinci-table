"""Sideboarding between the games of a match (2026-11-20). Offline; a real draft_server on an ephemeral loopback port, LIVE in a scratch folder,
and for the table watcher a stand-in table (a real HTTP server on another ephemeral loopback port) that answers /api/phase and /api/game/id.
Run: DRAFT_CARDS_JSON=~/.divinci/star-trek-mtg/cards.json python3 -m unittest test_sideboard -v

Proved: a finished game opens THAT person's sideboard only (host-only route; the same game twice does nothing; a second game counts as the
next); the ready flag is cleared so the next game waits for "Ready for game N"; the deck .txt the launcher reads always holds the latest saved
deck (40 or more cards); nobody sees anyone else's sideboard or deck; the next game's links close the sideboard (a tunnel that merely moves
does not); the state survives a restart; the watcher opens it from a table that reports game over, and only from a published link."""
from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import test_ready as T

S, MICHAEL_LINK, SAM_LINK = T.S, T.MICHAEL_LINK, T.SAM_LINK


class SB(T.Base):
    def over(self, who="Michael", game="g1", **kw):
        return self.req("POST", "/api/match/game-over", {"player": who, "game": game}, **kw)

    def mine(self, who):
        return self.req("GET", "/api/match", token=who)[1]

    def txt(self, who):
        return (self.live / f"deck-{who.lower()}.txt").read_text()

    def total(self, who):
        return sum(int(l.split(" ", 1)[0]) for l in self.txt(who).splitlines() if l.strip())


class OpenAndClose(SB):
    def test_before_any_game_there_is_no_sideboard(self):
        self.publish()
        self.assertEqual(self.mine("Michael")["sideboard"], {"open": False, "over": 0})

    def test_a_finished_game_opens_that_persons_sideboard_and_nobody_elses(self):
        self.publish()
        code, out, raw = self.over("Michael", "g1", )
        self.assertEqual((code, out["new"], out["game"]), (200, True, 1))
        self.assertNotIn("key=", raw)
        m = self.mine("Michael")["sideboard"]
        self.assertEqual((m["open"], m["over"], m["game"]), (True, 1, 2))
        self.assertEqual(self.mine("Sam")["sideboard"], {"open": False, "over": 0})        # Sam's table is still playing
        self.assertNotIn("sideboard", json.dumps(self.req("GET", "/api/broadcast?k=" + self.dr.broadcast_key)[1]))

    def test_the_route_is_host_only_and_only_for_a_person(self):
        self.publish()
        self.assertEqual(self.over(headers={"X-Forwarded-For": "1.2.3.4"})[0], 403)
        self.assertEqual(self.over(headers={"Cf-Connecting-Ip": "1.2.3.4"})[0], 403)
        self.assertEqual(self.over(host="evil.example")[0], 403)
        self.assertEqual(self.req("POST", "/api/match/game-over", {"player": "Michael", "game": "g1"}, token="Sam", headers={"X-Forwarded-For": "1.2.3.4"})[0], 403)   # a seat's token through a tunnel is no host
        self.assertEqual(self.over("Claude")[0], 400)                                       # an agent builds its own deck
        self.assertEqual(self.over("Nobody")[0], 400)
        self.assertEqual(self.req("POST", "/api/match/game-over", {"player": "Michael", "game": ""})[0], 400)
        self.assertEqual(self.mine("Michael")["sideboard"]["open"], False)

    def test_not_before_the_draft_is_over(self):
        self.start(finish=False)
        self.assertEqual(self.over()[0], 409)

    def test_the_same_game_twice_is_one_game_and_a_new_id_is_the_next_game(self):
        self.publish()
        self.over(game="g1")
        self.assertFalse(self.over(game="g1")[1]["new"])
        self.assertEqual(self.mine("Michael")["sideboard"]["game"], 2)
        self.publish({"Michael": "http://127.0.0.1:18899/me?player=Michael#key=NEW", "Sam": SAM_LINK})   # game 2 starts: closed
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])
        self.assertTrue(self.over(game="g2")[1]["new"])
        m = self.mine("Michael")["sideboard"]
        self.assertEqual((m["open"], m["over"], m["game"]), (True, 2, 3))

    def test_ready_is_cleared_and_the_next_game_needs_ready_again(self):
        self.ready("Michael"); self.ready("Sam"); self.ready("Claude")
        self.over("Michael")
        st = self.req("GET", "/api/ready/state")[1]["players"]
        self.assertEqual((st["Michael"]["ready"], st["Sam"]["ready"], st["Claude"]["ready"]), (False, True, True))   # only the finished table's person
        self.assertEqual(self.ready("Michael")[0], 200)
        self.assertTrue(self.req("GET", "/api/ready/state")[1]["players"]["Michael"]["ready"])

    def test_the_deck_as_played_is_kept_for_the_changes_line_and_is_private(self):
        self.publish()
        before = self.deck("Michael")
        self.over("Michael")
        dk = self.deck("Michael"); dk["basics"]["Island"] = dk["basics"].get("Island", 0) + 2
        self.req("POST", "/api/deck", dk, token="Michael")
        played = self.mine("Michael")["sideboard"]["played"]
        self.assertEqual(played, before)                                                    # the snapshot, not the edit
        sam = json.dumps(self.mine("Sam")) + json.dumps(self.req("GET", "/api/state", token="Sam")[1]["ready"])
        for cid in before["main"]:
            self.assertNotIn(cid, sam)
        self.assertNotIn('"played"', sam)


class LinksCloseIt(SB):
    def setUp(self):
        super().setUp()
        self.publish()
        self.over("Michael")

    def test_a_moved_tunnel_does_not_close_it_but_a_new_key_does(self):
        self.publish({"Michael": MICHAEL_LINK, "Sam": SAM_LINK.replace("quiet-river", "moved-river")})      # Sam's tunnel moved; Michael's link is the same
        self.assertTrue(self.mine("Michael")["sideboard"]["open"])
        self.publish({"Michael": MICHAEL_LINK.replace("MICHAEL-SECRET-KEY-AAAA", "A-NEW-TABLE-KEY-ZZ"), "Sam": SAM_LINK})
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])

    def test_withdrawn_then_published_again_closes_it_even_with_the_same_link(self):
        self.publish({"Sam": SAM_LINK})                                                     # the launcher withdraws Michael's old link
        self.assertTrue(self.mine("Michael")["sideboard"]["open"])
        self.publish({"Michael": MICHAEL_LINK, "Sam": SAM_LINK})
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])

    def test_clear_then_publish_closes_it_and_a_score_alone_does_not(self):
        self.req("POST", "/api/match/publish", {"scores": {"Michael": "Tied 1–1"}})
        self.assertTrue(self.mine("Michael")["sideboard"]["open"])
        self.req("POST", "/api/match/publish", {"clear": True})
        self.assertTrue(self.mine("Michael")["sideboard"]["open"])
        self.publish()
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])

    def test_the_link_digest_not_the_link_is_what_is_saved(self):
        raw = (self.live / "draft-decks.json").read_text()
        self.assertNotIn("MICHAEL-SECRET-KEY-AAAA", raw)
        self.assertNotIn("quiet-river", raw)


class Deck(SB):
    def test_the_launcher_file_always_holds_the_latest_saved_deck_and_ready_needs_forty(self):
        self.publish(); self.over("Michael")
        dk = self.deck("Michael")
        dk["basics"]["Plains"] = dk["basics"].get("Plains", 0) + 6                          # 46 cards: sideboarding in extra lands
        self.assertEqual(self.req("POST", "/api/deck", dk, token="Michael")[0], 200)
        self.assertEqual(self.total("Michael"), 46)
        dk["basics"]["Plains"] -= 7                                                         # 39: not legal
        self.req("POST", "/api/deck", dk, token="Michael")
        self.assertEqual(self.total("Michael"), 39)                                         # the file is the saved deck, and ready is refused:
        self.assertEqual(self.ready("Michael")[0], 400)
        dk["basics"]["Plains"] += 1
        self.req("POST", "/api/deck", dk, token="Michael")
        self.assertEqual((self.total("Michael"), self.ready("Michael")[0]), (40, 200))

    def test_a_swap_of_a_pool_card_for_a_basic_lands_in_the_file(self):
        self.publish(); self.over("Sam")
        dk = self.deck("Sam")
        cid = next(iter(dk["main"]))
        name = self.dr.cards[cid]["name"]
        dk["main"][cid] -= 1
        if not dk["main"][cid]:
            del dk["main"][cid]
        dk["basics"]["Forest"] = dk["basics"].get("Forest", 0) + 1
        self.req("POST", "/api/deck", dk, token="Sam")
        line = [l for l in self.txt("Sam").splitlines() if l.endswith(" " + name)]
        self.assertEqual(self.total("Sam"), 40)
        self.assertIn("Forest", self.txt("Sam"))
        self.assertTrue(len(line) <= 1)


class TheTablesLook(SB):
    """POST /api/match/between and /game-started: the table itself, between the games of a match on ONE table (2026-11-28)."""
    def between(self, who="Michael", game="g1", **kw):
        extra = {k: kw.pop(k) for k in ("n", "over") if k in kw}
        return self.req("POST", "/api/match/between", {"player": who, "game": game, **extra}, **kw)

    def test_host_only_a_person_only_and_the_deck_only_once_ready(self):
        self.publish()
        self.assertEqual(self.between(headers={"Cf-Connecting-Ip": "1.2.3.4"})[0], 403)
        self.assertEqual(self.between(headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.between(host="evil.example")[0], 403)
        self.assertEqual(self.between("Claude")[0], 400)
        code, out, _ = self.between(n=1)
        self.assertEqual((code, out["open"], out["ready"], "deck" in out), (200, True, False, False))
        self.assertEqual(self.ready("Michael")[0], 200)
        out = self.between(n=1)[1]
        self.assertEqual((out["ready"], sum(c["count"] for c in out["deck"]["mainBoard"])), (True, self.total("Michael")))

    def test_the_match_number_and_the_close_when_the_game_is_dealt(self):
        self.publish()
        self.over("Michael", "g1")                                    # the watcher saw it first
        self.between(n=3)
        self.assertEqual(self.mine("Michael")["sideboard"]["game"], 4)
        self.assertEqual(self.req("POST", "/api/match/game-started", {"player": "Michael", "after": "another"})[0], 200)
        self.assertTrue(self.mine("Michael")["sideboard"]["open"])
        self.req("POST", "/api/match/game-started", {"player": "Michael", "after": "g1"})
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])
        self.assertFalse(self.between(n=3)[1]["open"])                # a late look doesn't open it again

    def test_a_decided_match_clears_ready_and_opens_nothing(self):
        self.publish(); self.ready("Michael")
        out = self.between(n=2, over=True)[1]
        self.assertEqual((out["open"], out["ready"]), (False, False))
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])


class Restart(SB):
    def test_the_sideboard_survives_a_restart_with_its_games_so_a_replay_is_not_a_new_game(self):
        self.publish(); self.over("Michael", "g1")
        self.start(keep=True)
        self.publish()
        m = self.mine("Michael")["sideboard"]
        self.assertEqual((m["open"], m["over"]), (True, 1))
        self.assertFalse(self.over("Michael", "g1")[1]["new"])
        self.assertTrue(self.over("Michael", "g2")[1]["new"])

    def test_an_old_state_file_without_the_key_loads(self):
        self.req("GET", "/api/state", token="Michael")
        f = self.live / "draft-decks.json"
        d = json.loads(f.read_text()); d.pop("sideboard", None); f.write_text(json.dumps(d))
        self.start(keep=True)
        self.assertEqual(self.mine("Michael")["sideboard"], {"open": False, "over": 0})


class StandInTable(BaseHTTPRequestHandler):
    state = {"over": False, "game": "20261120-210000-p0-ab12", "hits": [], "match": None, "phase_game": None}

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.state["hits"].append(self.path)
        if self.path == "/api/phase":
            out = {"player": "Sam", "step": 3, **({"game_over": True, "winner": "Sam"} if self.state["over"] else {}),
                   **({"match": self.state["match"]} if self.state["match"] else {}),
                   **({"game_id": self.state["phase_game"]} if self.state["phase_game"] else {})}
        elif self.path == "/api/game/id":
            out = {"game": "magic", "game_id": self.state["game"]}
        else:
            self.send_response(404); self.end_headers(); return
        raw = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers()
        self.wfile.write(raw)


class Watcher(SB):
    def setUp(self):
        super().setUp()
        self.t = ThreadingHTTPServer(("127.0.0.1", 0), StandInTable)
        threading.Thread(target=self.t.serve_forever, daemon=True).start()
        StandInTable.state.update(over=False, game="20261120-210000-p0-ab12", hits=[], match=None, phase_game=None)
        self.link = f"http://127.0.0.1:{self.t.server_address[1]}/me?player=Michael#key=MICHAEL-SECRET-KEY-AAAA"

    def tearDown(self):
        self.t.shutdown(); self.t.server_close()
        super().tearDown()

    def look(self):
        return self.dr.table_watch_once(S.fetch_table)

    def test_a_table_that_reports_game_over_opens_the_sideboard_once(self):
        self.publish({"Michael": self.link, "Sam": SAM_LINK})
        self.assertEqual(self.look(), 0)                                                     # still playing
        StandInTable.state["over"] = True
        self.assertEqual(self.look(), 1)
        m = self.mine("Michael")["sideboard"]
        self.assertEqual((m["open"], m["over"], m["winner"]), (True, 1, "Sam"))
        self.assertEqual(self.look(), 0)                                                     # an open sideboard is not asked again
        self.assertEqual(StandInTable.state["hits"].count("/api/game/id"), 1)

    def test_a_match_names_the_game_in_the_same_reply_and_its_last_game_opens_nothing(self):
        self.publish({"Michael": self.link, "Sam": SAM_LINK})
        StandInTable.state.update(over=True, phase_game="from-the-phase-reply", match={"game": 3, "over": False})
        self.assertEqual(self.look(), 1)
        self.assertEqual(self.mine("Michael")["sideboard"]["game"], 3)                      # game 3 is next
        self.assertNotIn("/api/game/id", StandInTable.state["hits"])                        # no second request that could name the NEXT game
        self.dr.game_started(next(s for s, n in S.NAMES.items() if n == "Michael"), "")
        self.ready("Michael")
        StandInTable.state.update(phase_game="the-decider", match={"game": 3, "over": True})
        self.assertEqual(self.look(), 0)
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])
        self.assertFalse(self.req("GET", "/api/ready/state")[1]["players"]["Michael"]["ready"])    # the next round asks again

    def test_only_public_table_routes_are_read_and_the_key_never_leaves(self):
        self.publish({"Michael": self.link, "Sam": SAM_LINK})
        StandInTable.state["over"] = True
        self.look()
        self.assertEqual(set(StandInTable.state["hits"]), {"/api/phase", "/api/game/id"})

    def test_the_old_game_is_not_counted_again_after_the_next_game_starts(self):
        self.publish({"Michael": self.link, "Sam": SAM_LINK})
        StandInTable.state["over"] = True
        self.look()
        self.publish({"Michael": self.link.replace("AAAA", "BBBB"), "Sam": SAM_LINK})        # game 2's link: closed
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])
        self.assertEqual(self.look(), 0)                                                     # the old table still says over, with the same game id
        self.assertFalse(self.mine("Michael")["sideboard"]["open"])
        StandInTable.state.update(game="20261120-213000-p0-cd34")                            # game 2 ends: a new id
        self.assertEqual(self.look(), 1)
        self.assertEqual(self.mine("Michael")["sideboard"]["over"], 2)

    def test_nothing_is_asked_without_a_published_link_or_before_the_draft_is_over(self):
        StandInTable.state["over"] = True
        self.assertEqual(self.look(), 0)
        self.assertEqual(StandInTable.state["hits"], [])
        self.start(finish=False)
        self.assertEqual(self.dr.table_watch_once(S.fetch_table), 0)

    def test_an_unreachable_table_is_not_an_error(self):
        self.publish({"Michael": "http://127.0.0.1:1/me?player=Michael#key=X", "Sam": SAM_LINK.replace("quiet-river-1234", "q")})
        self.assertEqual(self.dr.table_watch_once(lambda o, p: None), 0)
        self.assertIsNone(S.fetch_table("http://127.0.0.1:1", "/api/phase"))

    def test_a_redirect_is_not_followed(self):
        class R(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(302); self.send_header("Location", f"http://127.0.0.1:{StandInTable_port}/api/phase"); self.end_headers()
        StandInTable_port = self.t.server_address[1]
        r = ThreadingHTTPServer(("127.0.0.1", 0), R)
        threading.Thread(target=r.serve_forever, daemon=True).start()
        try:
            self.assertIsNone(S.fetch_table(f"http://127.0.0.1:{r.server_address[1]}", "/api/phase"))
        finally:
            r.shutdown(); r.server_close()


if __name__ == "__main__":
    unittest.main()
