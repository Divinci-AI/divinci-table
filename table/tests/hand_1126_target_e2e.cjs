// Retro 2026-11-26, the page level: an {X} burn spell cast from the hand page landed on the CASTER's own creature (its target list started on it, and
// went back to it on every redraw). Now no hostile target is pre-chosen, the opponents' come first, a choice survives a redraw, and a cast with none
// chosen spends nothing. A real server on a free port (never a live game's), a real browser, every press through the page.
//   PW=<path to node_modules/@playwright/test> node table/tests/hand_1126_target_e2e.cjs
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
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "hand1126-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Mountain':36,'Khaaaaaaaaaaaannn!':4,'Horta':6,'Cold-Blooded Crew':6,'Starfleet Security':14}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--ai", "Ben|", "--ai-deck", tmp + "/deck.json", "--pilot", "Claude", "--pilot", "Ben", "--pilot-auto-begin", "off"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  let browser, token = "", K = {};
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) });
    const d = await J(r); if (r.status === 409 && /waiting on/.test(d.error || "")) { await sleep(250); continue; } return { code: r.status, ...d }; } };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (pred, secs = 30) => { for (let i = 0; i < secs * 4; i++) { const p = await ph(); if (pred(p)) return p; await sleep(250); } return ph(); };
  const onto = async (n, name) => { await host("search", { seat: n, name }); await host("put", { seat: n, name, quiet: true }); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Ben"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await until(p => p.player === "Claude");
    await seat("Claude", "begin");
    await until(p => p.player === "Claude" && p.begun && p.step === "main 1");
    await seat("Claude", "end", { text: "over" });
    await until(p => p.player === "Ben");
    await seat("Ben", "begin");
    await until(p => p.player === "Ben" && p.begun && p.step === "main 1");

    for (const n of ["Mountain", "Mountain", "Mountain", "Mountain", "Mountain", "Cold-Blooded Crew"]) await onto("Ben", n);    // the caster's own creature
    await onto("Claude", "Horta");
    await host("search", { seat: "Ben", name: "Khaaaaaaaaaaaannn!" });
    const s0 = await st("Ben"), own = s0.permanents.find(p => p.name === "Cold-Blooded Crew");
    const foe = (await st("Claude")).permanents.find(p => p.name === "Horta");

    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 1000 }, userAgent: "e2e-Ben" });
    const page = await ctx.newPage(), errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=Ben#key=${encodeURIComponent(K.Ben)}`);
    await page.waitForSelector("#fan .fc", { timeout: 15000 }); await sleep(2500);
    const i = s0.hand.findIndex(c => c.name === "Khaaaaaaaaaaaannn!");
    await page.locator(`#fan .fc[data-fan="${i}"]`).click({ force: true }); await sleep(500);
    const box = page.locator("#fanact"), tsel = box.locator('[data-slot="fan"][data-sloti="0"]');
    const opts = await tsel.locator("option").allTextContents();
    check(await tsel.inputValue() === "", "no target is chosen for the player", await tsel.inputValue());
    check(/^Claude's Horta/.test(opts[1] || "") && opts.some(t => /^your Cold-Blooded Crew/.test(t)), "every creature, with whose it is, the opponent's first", opts.join(" | "));
    await box.locator("[data-xfor]").fill("4");
    await box.locator("[data-fancast]").click(); await sleep(900);
    const a = await st("Ben");
    check(a.hand.some(c => c.name === "Khaaaaaaaaaaaannn!") && !a.permanents.some(p => p.tapped), "Cast with no target: the card stays, nothing is tapped");
    check(/Choose a target first/.test(await page.locator("#err").textContent()) && await box.locator("[data-xfor]").inputValue() === "4", "…the page says why, and X is kept", await page.locator("#err").textContent());
    await tsel.selectOption(`Claude|#${foe.id}`);
    await page.evaluate(() => { fanSig = ""; draw(); }); await sleep(3500);
    check(await tsel.inputValue() === `Claude|#${foe.id}`, "the choice survives a redraw", await tsel.inputValue());
    await onto("Ben", "Starfleet Security"); await sleep(3500);          // the board changes under the open panel
    check(await tsel.inputValue() === `Claude|#${foe.id}`, "…and a change on the board", await tsel.inputValue());
    await box.locator("[data-fancast]").click(); await sleep(1500);
    const m1 = await st("Ben"), c1 = await st("Claude");
    check(!c1.permanents.some(p => p.id === foe.id) && m1.permanents.some(p => p.id === own.id), "Cast: the opponent's creature is hit, the caster's is untouched", await page.locator("#err").textContent());
    check((c1.exile || []).filter(n => n === "Horta").length === 1 && (m1.opponents.Claude.exile || []).includes("Horta"), "…and it is in its owner's exile, for both to see", JSON.stringify(c1.exile));
    check(!errors.length, "no page errors", errors.join(" | "));
  } catch (e) {
    check(false, "the run threw", e && e.stack || e);
  } finally {
    if (browser) await browser.close();
    srv.kill();
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log(failed.length ? `\nFAILED: ${failed.join("; ")}` : "\nall good");
    process.exit(failed.length ? 1 : 0);
  }
})();
