// Game retro 2026-11-17, the page level: a kicked Eject the Warp Core ("Kicker—Sacrifice an artifact or creature … Target creature gets -2/-2 …
// -6/-6 if kicked") was aimed at the very creature the kicker then sacrificed, and fizzled. On the hand page the kicker (and what it sacrifices)
// now comes BEFORE the target list, the sacrificed creature leaves the target list while the kicker is ticked, and a target that was it moves to
// the next one, with a note. A real server on a free port (never a live game's), a real browser, every press through the page.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/hand_1117_kicker_e2e.cjs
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
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "hand1117-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Swamp':30,'Forest':10,'Eject the Warp Core':4,'Astute Terraformer':4,'Horta':4,'Cold-Blooded Crew':4,'Starfleet Security':14}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--pilot", "Claude", "--pilot", "Michael", "--pilot-auto-begin", "off"],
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
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await until(p => p.player === "Claude");
    await seat("Claude", "begin");
    await until(p => p.player === "Claude" && p.begun && p.step === "main 1");
    await seat("Claude", "end", { text: "over" });
    await until(p => p.player === "Michael");
    await seat("Michael", "begin");
    await until(p => p.player === "Michael" && p.begun && p.step === "main 1");

    for (const n of ["Swamp", "Swamp", "Astute Terraformer", "Horta"]) await onto("Michael", n);    // Terraformer (2/2): the smallest, the kicker's default sacrifice
    await host("search", { seat: "Michael", name: "Eject the Warp Core" });
    // the legal-actions list (what a bot follows), while Michael's own Terraformer is both the kicker's default sacrifice and the first creature on the table
    const lg = await J(await fetch(`${BASE}/api/seat/legal?seat=Michael`, { headers: { "X-Seat-Key": K.Michael } }));
    const kk = (lg.actions || []).find(a => a.action === "cast" && a.body.name === "Eject the Warp Core" && a.body.kicked);
    check(kk && kk.body.kick_sac && (kk.body.targets || []).length && !(kk.body.targets || []).some(t => t.at === "Michael" && t.ref === kk.body.kick_sac),
      "the legal-actions list: its kicked cast never aims at what it sacrifices", JSON.stringify(kk || lg).slice(0, 300));
    await onto("Claude", "Cold-Blooded Crew");
    const s0 = await st("Michael"), terra = s0.permanents.find(p => p.name === "Astute Terraformer"), horta = s0.permanents.find(p => p.name === "Horta");
    const crew = (await st("Claude")).permanents.find(p => p.name === "Cold-Blooded Crew");

    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 1000 }, userAgent: "e2e-Michael" });
    const page = await ctx.newPage(), errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=Michael#key=${encodeURIComponent(K.Michael)}`);
    await page.waitForSelector("#fan .fc", { timeout: 15000 }); await sleep(2500);
    const i = s0.hand.findIndex(c => c.name === "Eject the Warp Core");
    await page.locator(`#fan .fc[data-fan="${i}"]`).click({ force: true }); await sleep(500);
    const box = page.locator("#fanact"), tsel = box.locator('[data-slot="fan"][data-sloti="0"]'), kick = box.locator("[data-kickfor]"), sac = box.locator("[data-ksacfor]");
    check(await tsel.count() === 1 && await kick.count() === 1, "Eject the Warp Core's panel: a target list and the kicker", await box.innerHTML().catch(() => ""));
    const kickFirst = await page.evaluate(() => { const k = document.querySelector("#fanact [data-kickfor]"), t = document.querySelector('#fanact [data-slot="fan"]');
      return !!(k && t && (k.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING)); });
    check(kickFirst, "the kicker (what it sacrifices) comes BEFORE the target list");
    const mine = `Michael|#${terra.id}`, theirs = `Claude|#${crew.id}`;
    await tsel.selectOption(mine);                                        // aim at the Terraformer first, as Sam's target was left
    check(await tsel.inputValue() === mine, "aimed at Michael's own Astute Terraformer (before kicking)");
    await kick.check(); await sleep(300);
    check(await sac.isVisible() && await sac.inputValue() === `#${terra.id}`, "ticking the kicker: it offers to sacrifice the Terraformer (the smallest)", await sac.inputValue());
    const offMine = await tsel.locator(`option[value="${mine}"]`).evaluate(o => o.disabled && o.hidden);
    check(offMine, "…and the Terraformer is no longer offered as the target");
    check(await tsel.inputValue() !== mine, "…the target that WAS it moved to another one", await tsel.inputValue());
    check(/can't also be its target/.test(await box.locator("[data-kicknote]").textContent().catch(() => "")) && await box.locator("[data-kicknote]").isVisible(),
      "…and the page says why");
    await sac.selectOption(`#${horta.id}`); await sleep(200);           // sacrifice the Horta instead: the Terraformer is a target again, the Horta is not
    check(!(await tsel.locator(`option[value="${mine}"]`).evaluate(o => o.disabled)) && await tsel.locator(`option[value="Michael|#${horta.id}"]`).evaluate(o => o.disabled),
      "changing the sacrifice to Horta: Horta leaves the target list, the Terraformer comes back");
    await sac.selectOption(`#${terra.id}`); await sleep(200);
    await tsel.selectOption(theirs);
    await sleep(3000);                                                    // a poll and a redraw: the ticked kicker still keeps its sacrifice off the list
    await page.evaluate(() => draw());                                     // and a forced redraw of the whole page
    check(await kick.isChecked() && await tsel.locator(`option[value="${mine}"]`).evaluate(o => o.disabled),
      "after the page redraws, the kicker is still ticked and its sacrifice still off the target list");
    await box.locator("[data-fancast]").click(); await sleep(1200);
    const m1 = await st("Michael"), c1 = await st("Claude");
    check(!m1.permanents.some(p => p.id === terra.id) && !c1.permanents.some(p => p.id === crew.id) && m1.graveyard.includes("Eject the Warp Core"),
      "Cast: the Terraformer is sacrificed, Claude's Cold-Blooded Crew gets -6/-6 and dies", (await page.locator("#err").textContent()) + JSON.stringify(c1.permanents.map(p => p.name)));
    await host("search", { seat: "Michael", name: "Eject the Warp Core" }); await onto("Michael", "Swamp"); await onto("Michael", "Swamp");
    const r = await seat("Michael", "cast", { name: "Eject the Warp Core", kicked: true, kick_sac: `#${horta.id}`, targets: [{ at: "Michael", ref: `#${horta.id}` }] });
    check(r.code === 400 && /can't also be its target/.test(r.error || ""), "the table itself refuses a kicked cast aimed at its own sacrifice (the second copy, by API)", JSON.stringify(r).slice(0, 300));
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
