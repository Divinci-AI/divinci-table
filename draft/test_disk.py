#!/usr/bin/env python3
"""A full disk (draft night 2026-12-17): the draft does not start on one, and a save that fails leaves the last good save in place.

    python3 draft/test_disk.py
"""
import errno
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import draft_server as S  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    S.LIVE = Path(d)
    assert S.disk_refusal(S.LIVE, 0) is None
    assert "MB free" in (S.disk_refusal(S.LIVE, 10**12) or "")

    class Fake:
        seed, history, pending = 1, [{"0": "a"}], {}

    S.Draft._persist(Fake())
    good = (S.LIVE / "draft-state.json").read_text()
    real = Path.write_text

    def full(self, text, *a, **k):
        real(self, text[:5])
        raise OSError(errno.ENOSPC, "No space left on device")

    Path.write_text = full
    Fake.history = [{"0": "a"}, {"0": "b"}]
    try:
        S.Draft._persist(Fake())
        raise AssertionError("the failed save did not raise")
    except OSError:
        pass
    finally:
        Path.write_text = real
    assert (S.LIVE / "draft-state.json").read_text() == good, "the last good save was damaged"
# the real start-up, not only the function: it stops before it binds a port or writes a key
with tempfile.TemporaryDirectory() as d:
    r = subprocess.run([sys.executable, "-B", str(Path(S.__file__)), "--port", "0"], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "DRAFT_LIVE": d, "DRAFT_MIN_FREE_MB": str(10**12), "DRAFT_TABLE_WATCH": "0"})
    assert r.returncode and "MB free" in r.stderr, (r.returncode, r.stderr[-400:])
    assert not list(Path(d).iterdir()), list(Path(d).iterdir())
print("all passed")
