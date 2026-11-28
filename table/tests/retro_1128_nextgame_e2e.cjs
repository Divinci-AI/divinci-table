// The next game on the SAME page (retro 2026-11-28), in a real browser at a phone's width and a laptop's: the OBS hand-page address
// (/hand?player=Name&key=…), a stand-in draft server that says the person is still sideboarding, then that they are ready.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1128_nextgame_e2e.cjs      MATCH_SHOTS=<dir>: screenshots
// Proved: the card says the table waits for them to sideboard and offers "Start now, same deck"; the host's hold is said; game 2 appears
// on the same page with no reload and no new key; nothing the page remembered about game 1 (floating mana, chosen blockers, picks) is left.
const http = require("http");
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || (fs.existsSync(path.join(os.homedir(), ".venvs/table/bin/python")) ? path.join(os.homedir(), ".venvs/table/bin/python") : "python3");
const CARDS = process.env.TABLE_CARDS_JSON || [path.join(REPO, "table/.cache/cards-trk.json"), path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json")].find(f => fs.existsSync(f));
if (!CARDS) { console.error("SKIP: needs the Star Trek set's card data (TABLE_CARDS_JSON=<file>)"); process.exit(77); }
const SHOTS = process.env.MATCH_SHOTS || "";
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); }); });
const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };

async function run(browser, vw, vh, label) {
  console.log(`\n== ${label}`);
  let ready = false;
  const draft = http.createServer((q, r) => { let b = ""; q.on("data", d => b += d); q.on("end", () => {
    const who = (JSON.parse(b || "{}").player);
    const code = who === "Michael" ? 200 : 400;
    r.writeHead(code, { "Content-Type": "application/json" });
    r.end(JSON.stringify(code === 200 ? { ok: true, open: !ready, ready: false } : {}));
  }); });
  await new Promise(res => draft.listen(0, "127.0.0.1", res));
  const DRAFT = `http://127.0.0.1:${draft.address().port}`;
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "nextgame-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in {'Mountain':17,'Starfleet Security':23}.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", CARDS], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--match", "bo3", "--match-countdown", "3", "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--pilot", "Michael", "--pilot", "Claude"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_MULLIGAN: "on", TABLE_MULLIGAN_SECS: "0", TABLE_CHECKIN: "off", STRICT_SEATS: "1",
      HF_HUB_OFFLINE: "1", ROUTER: "code", REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TABLE_CARDS_JSON: CARDS, TABLE_ART_DIR: tmp + "/no-art",
      TABLE_MATCH_RECAP_SECS: "9", TABLE_MATCH_WATCH_RECAP_SECS: "7", TYPESAFE_API_KEY: "", TABLE_DRAFT_URL: DRAFT }, stdio: "ignore" });
  let token = "", K = {};
  const match = async () => J(await fetch(BASE + "/api/match"));
  const ph = async () => J(await fetch(BASE + "/api/phase"));
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const seat = async (n, a, b = {}) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) }));
  const until = async (fn, secs = 20) => { const end = Date.now() + secs * 1000; while (Date.now() < end) { try { if (await fn()) return true; } catch {} await sleep(150); } return false; };
  const kill = async loser => { const w = loser === "Michael" ? "Claude" : "Michael";
    await fetch(BASE + "/api/brain/life", { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify({ seat: w, player: loser, delta: -60, text: "The last blow." }) });
    await until(async () => (await ph()).game_over); };
  const shot = async (page, name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, `${vw}-${name}.png`) }); } };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await until(async () => ((await ph()).mulligan || {}).on);
    for (const n of ["Claude", "Michael"]) await seat(n, "keep");
    await until(async () => (await ph()).player === "Claude");
    await seat("Claude", "begin");

    const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, userAgent: "e2e-Michael", hasTouch: vw < 700 });
    const page = await ctx.newPage(), errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    const url = `${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`;
    await page.goto(url);
    await sleep(3000);
    await page.evaluate(() => { window.__sameDocument = 1; });
    // what the page remembers about game 1
    await page.evaluate(() => { MPOOL = { key: stepKey(), items: [{ color: "R", id: 999 }] }; poolSave(); blockPick = { "#999": ["#998"] }; payPick.add(999); gyOpen = "Michael"; });
    await kill("Michael");
    const card = page.locator(".mr-card");
    check(await until(async () => (await card.count()) > 0 && await card.isVisible() && /to sideboard/.test(await card.innerText()), 12), "the card says the table is waiting for Michael to sideboard", await card.innerText().catch(() => "no card"));
    const text = await card.innerText();
    check(/draft page/.test(text) && /Ready for game 2/.test(text) && /Start now, same deck/.test(text), "it says where to change the deck and offers Start now, same deck", text);
    await shot(page, "sideboard");
    await fetch(BASE + "/api/match/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify({ action: "wait" }) });
    check(await until(async () => /host is holding game 2/i.test(await card.innerText()), 8), "the host's hold is said on the card", await card.innerText());
    await shot(page, "hosthold");
    ready = true;
    await fetch(BASE + "/api/match/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify({ action: "now" }) });
    check(await until(async () => (await match()).current && (await match()).current.n === 2, 15), "game 2 begins", await match());
    check(await until(async () => page.locator("button:has-text('Keep')").first().isVisible(), 10), "game 2's opening hand is on the same page", await page.locator("body").innerText().then(t => t.slice(0, 300)));
    await sleep(2500);
    const left = await page.evaluate(() => ({ same: window.__sameDocument === 1, pool: MPOOL.items.length, stored: (JSON.parse(localStorage.getItem(poolKey()) || '{"items":[]}').items || []).length,
      block: Object.keys(blockPick).length, pay: payPick.size, gy: gyOpen, who: document.getElementById("who") ? document.getElementById("who").innerText : "", href: location.href }));
    check(left.same, "no reload", left);
    check(left.pool === 0 && left.stored === 0, "no floating mana from game 1", left);
    check(left.block === 0 && left.pay === 0 && left.gy === "", "no blocks, mana picks or open graveyard from game 1", left);
    check(await page.evaluate(() => !(window.TableSeat && TableSeat.dead && TableSeat.dead())), "the seat key still works (no stale-key banner)", left.who);
    const sc = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(sc <= 1, "no sideways scroll", sc);
    await shot(page, "game2");
    check(errors.length === 0, "no page errors", errors);
    await ctx.close();
  } finally { srv.kill(); draft.close(); fs.rmSync(tmp, { recursive: true, force: true }); }
}
(async () => {
  const browser = await chromium.launch();
  try { await run(browser, 390, 844, "phone 390x844"); await run(browser, 1366, 800, "desktop 1366x800"); } finally { await browser.close(); }
  console.log(failed.length ? "\nFAILED: " + failed.join("; ") : "\nall good");
  process.exit(failed.length ? 1 : 0);
})();
