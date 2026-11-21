"""A scratch draft server for the browser test (test_sideboard_e2e.cjs): a finished draft, its own LIVE folder, a free loopback port.
    DRAFT_CARDS_JSON=<cards.json> python3 e2e_serve.py <scratch live dir>
Prints one JSON line ({"port": N, "tokens": {"Michael": ..., "Sam": ...}}) and then serves until killed. The tokens are this run's own: nothing
here reads the real live/ folder (DRAFT_LIVE is set to the scratch dir BEFORE draft_server is imported)."""
import json
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

live = Path(sys.argv[1]).resolve()
real = (Path.home() / ".divinci/star-trek-mtg/live").resolve()
if live == real or real in live.parents:
    sys.exit("refusing the real live/ folder")
live.mkdir(parents=True, exist_ok=True)
os.environ["DRAFT_LIVE"] = str(live)
os.environ.setdefault("DRAFT_HUMANS", "Michael,Sam")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import draft_server as S  # noqa: E402

dr = S.Draft(7)
while not dr.done:
    for seat in S.NAMES:
        if seat not in dr.pending:
            dr.pick(seat, dr.current[seat][0]["id"])
srv = ThreadingHTTPServer(("127.0.0.1", 0), S.make_handler(dr))
print(json.dumps({"port": srv.server_address[1], "tokens": {S.NAMES[s]: t for t, s in dr.tokens.items() if s in S.HUMANS}}), flush=True)
srv.serve_forever()
