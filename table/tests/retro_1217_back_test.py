"""Retro 2026-12-17, BACK to a chosen step, between two people: a begun turn's main 1 is a saved point, saved after the turn's own effects,
and the other person confirms exactly the point they were shown.

    PYTHONDONTWRITEBYTECODE=1 TABLE_NO_VOICE=1 NO_GEMMA=1 python3 table/tests/retro_1217_back_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "tests")]
sys.dont_write_bytecode = True
import retro_1125_flow_test as F  # noqa: E402

R, check, A, B = F.R, F.check, F.A, F.B


def main() -> int:
    t = F.Table()
    try:
        t.start()
        t.call("POST", "/api/seat/played-by", {"seat": A, "kind": "person"})
        t.act(A, "end", text="over")
        ok, ph = t.until(F.main1(B), 30, passer=B)
        check(ok, "(set-up) the person's main 1", (ph.get("player"), ph.get("step")))
        pts = ph.get("back_points") or []
        here = next((p for p in pts if p["player"] == B and p["step"] == "main 1"), None)
        earlier = next((p for p in pts if p["player"] == A), None)
        check(here is not None and earlier is not None and here.get("turn") is not None, "the begun turn's main 1 is a point, with its turn", pts)
        if not (here and earlier):
            return 1
        ask = lambda to: t.call("POST", "/api/phase/back", {"by": B, "to": to}, key=t.keys[B])
        confirm = lambda to: t.call("POST", "/api/phase/back/confirm", {"by": A, "to": to}, key=t.keys[A])
        c, d = ask(here["ev"])
        check(c == 202 and (d.get("back_request") or {}).get("ev") == here["ev"], "asked for that point", (c, d.get("back_request")))
        ask(earlier["ev"])                                # asked again before the other has pressed
        c, d = confirm(here["ev"])
        check(c == 409 and "changed" in str(d.get("error")) and t.phase().get("player") == B, "a yes to the old request does not do the new one",
              (c, d.get("error")))
        c, d = confirm(earlier["ev"])
        ph = t.phase()
        check(c == 200 and (ph.get("player"), ph.get("step")) == (A, earlier["step"]), "a yes to what was shown does", (c, d.get("error"), ph.get("step")))
    finally:
        t.stop()
    print("\n" + (f"❌ {len(R.FAILS)} FAILED: " + "; ".join(R.FAILS) if R.FAILS else "all passed"))
    return 1 if R.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
