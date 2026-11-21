// Game retro 2026-11-16 (Sam's stuck End), the page level. During Sam's turn the table sat at his declare-attackers step; Sam pressed End on his
// hand page and nothing reached the table, not even a refusal, while the public combat record still held the PREVIOUS turn's attack (fixed on the
// server: retro_1116_flow_test.py). Here, whatever stale combat the page is sent: (1) End is never a dead (disabled) button: pressed when it is not
// your turn it says whose turn it is, and sends nothing; (2) End in your turn with something still open warns, visibly (the error line and the
// toast), and the second press ends the turn however long after the first it comes (the warning used to expire after 8 s, so a second press a
// little later only warned again and nothing was ever sent). A real server on a free port (never a live game's), a real browser.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/retro_1116_end_e2e.cjs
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
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "end1116-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Forest':20,'Plains':20,'Xenobotanist':4,'Tal Shiar Operative':6,'Horta':4,'Starfleet Security':14,'Support Mission':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
    REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "",
    TABLE_HIGHROLL: "first" };
  delete env.TABLE_MULLIGAN; delete env.TABLE_FIRST;
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--pilot", "Claude", "--pilot", "Michael", "--pilot-auto-begin", "off"],
    { cwd: REPO, env, stdio: "ignore" });
  let browser, token = "", K = {};
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const seat = async (n, a, b = {}) => { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) }); return { code: r.status, ...(await J(r)) }; };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (pred, secs = 30) => { for (let i = 0; i < secs * 4; i++) { const p = await ph(); if (pred(p)) return p; await sleep(250); } return ph(); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });

    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 1000 }, userAgent: "e2e-Michael" });
    const page = await ctx.newPage(), errors = [], ends = [];
    page.on("pageerror", e => errors.push(String(e)));
    page.on("request", r => { if (/\/api\/brain\/end$/.test(r.url())) ends.push(Date.now()); });
    // the stale record the night had: the previous turn's attack, stage done, damage dealt, on every read the page makes
    const STALE = { attacker: "Claude", stage: "done", locked: true, attacker_passed: true, waiting_on: [], damage_dealt: true,
      attackers: [{ ref: "#999", name: "Old Attacker", defender: "Michael", power: 3, damage: 3, trample: false, menace: false, answered: true, blocked: false, blockers: [] }] };
    const stale = async (route) => { const r = await route.fetch(); let j = {}; try { j = await r.json(); } catch {} 
      if (j && typeof j === "object") { j.combat = { ...(j.combat || {}), attacks: [STALE, ...(((j.combat || {}).attacks) || [])] }; }
      await route.fulfill({ response: r, json: j }); };
    await page.route(/\/api\/(phase|brain\/state)(\?|$)/, stale);
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await until(p => p.player === "Claude", 10);
    await seat("Claude", "begin");
    await until(p => p.player === "Claude" && p.begun && p.step === "main 1", 10);
    await host("search", { seat: "Michael", name: "Tal Shiar Operative" }); await host("put", { seat: "Michael", name: "Tal Shiar Operative", quiet: true });
    await page.goto(`${BASE}/hand?player=Michael#key=${encodeURIComponent(K.Michael)}`);
    await page.waitForSelector("#end"); await sleep(2500);

    console.log("End in someone else's turn (1)");
    check(!(await page.locator("#end").isDisabled()) && await page.locator("#end").isVisible(), "End is visible and not a dead (disabled) button in Claude's turn");
    await page.click("#end", { timeout: 3000 }).catch(() => {}); await sleep(500);
    check(/It's Claude's turn, not yours/.test(await page.locator("#err").textContent()) && /Claude's turn/.test(await page.locator("#handtoast").textContent().catch(() => "")),
      "pressing it says whose turn it is (beside the button and in the toast)", await page.locator("#err").textContent());
    check(ends.length === 0, "…and sends nothing", ends.length);

    console.log("End in your own turn, with stale combat on the page (2)");
    await seat("Claude", "end", { text: "over" });
    await until(p => p.player === "Michael", 15);
    await seat("Michael", "begin");
    await until(p => p.player === "Michael" && p.begun && p.step === "main 1", 10);
    for (let i = 0; i < 6; i++) { const p = await ph(); if (p.step === "declare attackers") break; await seat("Michael", "next"); await sleep(300); }
    await until(p => p.step === "declare attackers", 10);
    await sleep(2500);
    const seen = await page.evaluate("JSON.stringify([((S && S.combat && S.combat.attacks) || [])[0], ((PH && PH.combat && PH.combat.attacks) || [])[0]])");
    check((await ph()).step === "declare attackers" && /"attacker":"Claude","stage":"done"/.test(seen) && seen.split("Old Attacker").length === 3,
      "(set-up) Michael's declare-attackers step, the page holding the stale attack (Claude's, stage done) in its state and its phase", seen);
    check(!(await page.locator("#end").isDisabled()) && await page.locator("#end").isVisible(), "End is visible and enabled in Michael's turn");
    await page.click("#end", { timeout: 5000 }).catch(() => {}); await sleep(600);
    const warn = await page.locator("#err").textContent();
    check(/You still can: .*attack with 1 ready creature\. Press End again/.test(warn) && /You still can/.test(await page.locator("#handtoast").textContent().catch(() => "")),
      "the first press warns (a ready creature that hasn't attacked), in words, and in the toast", warn);
    check(ends.length === 0 && (await ph()).player === "Michael", "…and does not end the turn yet", ends.length);
    await sleep(9000);                                               // longer than the old 8 s arm: the second press must still end the turn
    await page.click("#end", { timeout: 5000 }).catch(() => {});
    const p2 = await until(p => p.player === "Claude", 15);
    check(ends.length === 1 && p2.player === "Claude", "the second press, 9 s later, sends End and the turn passes to Claude", `${ends.length} ${p2.player} ${await page.locator("#err").textContent()}`);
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
