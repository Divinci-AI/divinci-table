// A surveil always asks on the page (draft night 2026-12-13): the card's own Surveil button opens the chooser before anything is said, and a
// second look at the same cards right after the first still draws it. A real server on a free port, temp folders, no card art.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1214_surveil_e2e.cjs
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || (fs.existsSync(path.join(os.homedir(), ".venvs/table/bin/python")) ? path.join(os.homedir(), ".venvs/table/bin/python") : "python3");
const CARDS = process.env.TABLE_CARDS_JSON || [path.join(REPO, "table/.cache/cards-trk.json"), path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json")].find(f => fs.existsSync(f));
if (!CARDS) { console.error("SKIP: needs the Star Trek set's card data (TABLE_CARDS_JSON=<file>)"); process.exit(77); }
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const LIVE = [8800, 8801, 8820, 8830, 8883, 8891];
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(LIVE.includes(p) ? freePort() : p)); }); });
const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };

(async () => {
  const browser = await chromium.launch();
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "surveil-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Swamp':14,'Plains':14,'Tricorder':8,'Mugato':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", CARDS], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--pilot", "Michael", "--pilot", "Claude", "--seat-rate", "0"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TABLE_CARDS_JSON: CARDS, TABLE_ART_DIR: tmp + "/no-art", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  let token = "", K = {};
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (fn, secs = 20) => { const end = Date.now() + secs * 1000; while (Date.now() < end) { try { if (await fn()) return true; } catch {} await sleep(150); } return false; };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Michael }, body: JSON.stringify({ by: "Michael", key: K.Michael }) });
    check(await until(async () => { const p = await ph(); return p.player === "Michael" && p.begun && p.step === "main 1"; }), "Michael's main phase", await ph());
    await host("search", { seat: "Michael", name: "Tricorder" }); await host("put", { seat: "Michael", name: "Tricorder", quiet: true });
    const id = (await st("Michael")).permanents.find(p => p.name === "Tricorder").id;
    const ctx = await browser.newContext({ viewport: { width: 1512, height: 860 }, userAgent: "e2e-Michael" });
    const page = await ctx.newPage(); const errors = []; page.on("pageerror", e => errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`); await sleep(2500);
    // the card's own button (it lives in the card's pop-up on the mat: the same element, pressed through the page's one click handler)
    await page.evaluate(src => { const b = document.createElement("button"); b.dataset.eff = "surveil"; b.dataset.src = src; b.id = "t-surv"; document.body.appendChild(b); b.click(); }, String(id));
    const done = page.locator("#effpanel [data-survdone]");
    check(await until(async () => await done.count() === 1, 8), "the Surveil button opens the chooser", await page.locator("#effpanel").innerHTML());
    check((await st("Michael")).pending_surveil === 1, "the table is waiting on the choice", (await st("Michael")).pending_surveil);
    const log = JSON.stringify(await J(await fetch(BASE + "/api/events?since=0")));
    check(!/leave it on top|keep 1 on top/.test(log), "nothing says the card stayed on top before he chose");
    await done.click();
    check(await until(async () => !(await st("Michael")).pending_surveil && await done.count() === 0, 8), "Done keeps it on top and closes the chooser");
    // the same look again, at once (a second surveil waiting behind the first): the answer's redraw must not leave the box empty
    const again = await page.evaluate(async () => {
      act = async () => ({}); load = async () => {};
      S = { ...S, pending_surveil: 1, surveil_cards: ["Mugato"] }; drawSurveil();
      document.querySelector("#effpanel [data-survdone]").click();
      await new Promise(r => setTimeout(r, 100));
      return !!document.querySelector("#effpanel [data-survdone]");
    });
    check(again, "a second look at the same card is asked too");
    check(!errors.length, "no page errors", errors);
  } finally {
    srv.kill(); await browser.close();
  }
  console.log(failed.length ? `\nFAILED: ${failed.join("; ")}` : "\nall good"); process.exit(failed.length ? 1 : 0);
})();
