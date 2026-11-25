// The "It's your turn" banner is gone from /hand except where its button is the only one a person has: in Two-Headed Giant the teammate who
// does not lead the shared turn has a disabled "Begin my turn" in the step row, so when the host hands them the turn (the table page's AI turn
// button, POST /api/ai/turn, with --pilot-auto-begin off) the banner is how they untap and draw. A real server on a free port (never a live
// game's), a real browser, the press through the page.
//   PW=<node_modules/@playwright/test> node table/tests/hand_mate_begin_e2e.cjs
let chromium;
try { ({ chromium } = require(process.env.PW || "@playwright/test")); }
catch (e) { console.error("SKIP: needs Playwright (PW=<path to node_modules/@playwright/test>)"); process.exit(77); }
const { spawn, execFileSync, spawnSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || path.join(os.homedir(), ".venvs/table/bin/python");
{ // the card data (rules text, and the Star Trek set the deck is built from): without it this SKIPS (77), as the Python tests do
  const r = spawnSync(PY, ["-c", "import sys; sys.path.insert(0,'table/tests'); import cards_path; cards_path.need_card_data(); cards_path.cards_json()"],
    { cwd: REPO, encoding: "utf8", env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  if (r.error || r.status !== 0) {
    console.error(r.status === 77 ? (r.stderr || "").trim() : `SKIP: no Python to build the test deck with (${PY}; set PY=<python>)`);
    process.exit(77);
  }
}
const LIVE = [8800, 8801, 8820, 8830, 8883];
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(d).slice(0, 400)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); }); });
(async () => {
  let PORT = await freePort(); while (LIVE.includes(PORT)) PORT = await freePort();
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "handmate-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Forest':30,'Plains':10,'Mountain':10,'Xenobotanist':4,'Tal Shiar Operative':4,'Horta':2,'Plasma Cascade':4,'Collation Trimatrix':2,'Starfleet Security':16,'Support Mission':2}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    ...["Claude", "Michael", "Aria", "Bo"].flatMap(n => ["--ai", n + "|", "--ai-deck", tmp + "/deck.json", "--pilot", n]),
    "--team", "A:Claude,Michael", "--team", "B:Aria,Bo", "--order", "Claude,Michael,Aria,Bo", "--pilot-auto-begin", "off"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  let browser, token = "", K = {};
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) });
    const d = await J(r); if (r.status === 409 && /waiting on/.test(d.error || "")) { await sleep(250); continue; } return { code: r.status, ...d }; } };
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (pred, secs = 30) => { for (let i = 0; i < secs * 4; i++) { const p = await ph(); if (pred(p)) return p; await sleep(250); } return ph(); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await until(p => p.player === "Claude");
    await seat("Claude", "begin");
    const p0 = await until(p => p.player === "Claude" && p.begun && p.step === "main 1");
    check(p0.player === "Claude" && p0.begun, "the lead (Claude) has begun the shared turn", JSON.stringify(p0).slice(0, 200));

    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, userAgent: "e2e-Michael" });
    const page = await ctx.newPage(), errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=Michael#key=${encodeURIComponent(K.Michael)}`);
    await page.waitForSelector("#steprow", { timeout: 15000 }); await sleep(3500);
    check(await page.locator("#begin").isDisabled(), "the teammate's step row button is disabled on the shared turn");
    await fetch(BASE + "/api/ai/turn", { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify({ seat: "Michael" }) });   // the host's AI turn button
    const btn = page.locator("[data-beginturn]");
    await btn.waitFor({ timeout: 10000 }).catch(() => {});
    check(await btn.isVisible(), "…so the turn handed to the teammate shows the banner's Begin my turn", await page.locator("#alert").innerHTML());
    if (await btn.isVisible()) await btn.click();
    await sleep(2500);
    check(!(await page.locator("#err").textContent()).trim(), "pressing it is accepted", await page.locator("#err").textContent());
    const again = await seat("Michael", "begin");
    check(again.code === 409 && /already began/.test(again.error || ""), "…the teammate's untap and draw have happened (a second begin is refused)", JSON.stringify(again).slice(0, 200));
    check(!(await btn.isVisible().catch(() => false)), "…and the banner goes away");
    check(!errors.length, "no page errors", errors.join(" | "));
  } catch (e) {
    check(false, "the run threw", e && e.stack || e);
  } finally {
    if (browser) await browser.close();
    srv.kill();
    console.log(failed.length ? `\nFAILED: ${failed.join("; ")}` : "\nall good");
    process.exit(failed.length ? 1 : 0);
  }
})();
