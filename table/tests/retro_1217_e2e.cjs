// Retro 2026-12-17 on a real server and page: Conquest Mission runs, an open card menu follows the table, BACK goes to a chosen step, and both
// graveyard copies can be picked for Stray from History. A free port, temp folders, no card art.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1217_e2e.cjs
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
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "r1217-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Swamp':10,'Plains':10,'Conquest Mission':4,'Tricorder':6,'Stray from History':4,'Obsidian Order Operative':6}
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
    const perms = async () => (await st("Michael")).permanents;
    const bring = async name => { await host("search", { seat: "Michael", name }); return host("put", { seat: "Michael", name, quiet: true }); };
    const events = async () => (await J(await fetch(BASE + "/api/events?since=0"))).events || [];

    // A. Conquest Mission over the real server: an artifact arrives, the Borg is made, nothing is "By hand"
    await bring("Conquest Mission"); await bring("Tricorder");
    let mine = await perms();
    check(mine.filter(p => /Borg/.test(p.name)).length === 1, "one Borg token for the Tricorder", mine.map(p => p.name));
    check(mine.find(p => p.name === "Conquest Mission").quest === 1, "one quest counter", mine);
    check(!(await events()).some(e => /By hand/.test(e.text || "")), "nothing is left by hand", (await events()).map(e => e.text).filter(Boolean).slice(-6));

    const ctx = await browser.newContext({ viewport: { width: 1512, height: 860 }, userAgent: "e2e-Michael" });
    const page = await ctx.newPage(); const errors = []; page.on("pageerror", e => errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`); await sleep(2500);

    // B. an open card menu follows the table: the creature the Tricorder is on leaves
    await bring("Obsidian Order Operative"); await bring("Swamp"); await bring("Plains");
    mine = await perms();
    const tri = mine.find(p => p.name === "Tricorder"), op = mine.find(p => p.name === "Obsidian Order Operative");
    const eq = await host("equip", { seat: "Michael", equipment: "#" + tri.id, creature: "#" + op.id });
    check((await perms()).find(p => p.id === tri.id).attached_to === op.id, "equipped", eq);
    const card = page.locator(`#mat .mc[data-mc="${tri.id}"][data-mine="1"]`);
    check(await until(async () => await card.count() === 1, 8), "the Tricorder is on the mat");
    await sleep(3000);
    await card.click();
    const pop = page.locator("#matpop");
    check(await until(async () => /on Obsidian Order Operative/.test(await pop.innerText()), 8), "the menu says what it is on", await pop.innerText());
    await host("manual", { seat: "Michael", op: "move", ref: "#" + op.id, to: "graveyard" });
    check(await until(async () => { const t = await pop.isVisible() ? await pop.innerText() : ""; return !/on Obsidian Order Operative/.test(t); }, 10),
      "after the creature dies the open menu no longer says so", await pop.innerText());

    // C. BACK to a chosen step
    const post = async (p, b, key) => fetch(BASE + p, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": key, "X-Brain-Token": token, "User-Agent": "e2e-Michael" }, body: JSON.stringify(b) });
    const turnOf = async n => { const p = await ph(); return p.player === n && p.begun && p.step === "main 1"; };
    for (const [ender, next] of [["Michael", "Claude"], ["Claude", "Michael"]]) {
      await host("end", { seat: ender, text: "That's my turn." });
      for (let i = 0; i < 40 && !(await turnOf(next)); i++) { await host("pass", { seat: next }); await host("pass", { seat: ender }); await host("end", { seat: ender, text: "That's my turn." }); await sleep(400); }
      check(await turnOf(next), `${next}'s turn starts`, await ph());
    }
    const before = await ph(), pts = before.back_points || [];
    console.log("    points:", JSON.stringify(pts.map(x => x.player + " " + x.step)));
    check(pts.some(x => x.player === "Michael" && x.step === "main 1"), "a begun turn's main 1 is one of them", pts);
    const target = pts.find(x => x.player === "Claude") || pts[pts.length - 1];
    check(pts.length > 1 && !!target, "the table lists the steps BACK can go to", { step: before.step, pts });
    const r = await J(await post("/api/phase/back", { by: "Michael", to: target.ev, force: true }, K.Michael));
    const after = await ph();
    check(r.rewound === true && after.player === target.player && after.step === target.step, "one request lands on the chosen step", { r: r.error, after: [after.player, after.step], target });
    const gone = await post("/api/phase/back", { by: "Michael", to: 999999999 }, K.Michael);
    check(gone.status === 409, "a point that does not exist is refused", gone.status);
    check(!errors.length, "no page errors", errors);

    // D. Stray from History: both graveyard copies can be chosen on the page (two cards of one name)
    await bring("Swamp"); await bring("Plains"); await bring("Swamp"); await bring("Plains"); await bring("Swamp");
    for (let i = 0; i < 2; i++) { await bring("Obsidian Order Operative"); const o = (await perms()).filter(p => p.name === "Obsidian Order Operative").pop(); await host("manual", { seat: "Michael", op: "move", ref: "#" + o.id, to: "graveyard" }); }
    await host("search", { seat: "Michael", name: "Stray from History" });
    await sleep(3500);
    const hand = (await st("Michael")).hand, k = hand.findIndex(c => c.name === "Stray from History");
    await page.evaluate(k => { const f = document.querySelector(`#fan [data-fan="${k}"]`); if (f) f.click(); }, k);
    const selects = page.locator('#fanact select[data-slot="fanm0"]');
    check(await until(async () => await selects.count() === 2, 8), "Rewrite the Past offers two target lists", await selects.count());
    let clear = true;
    for (let i = 0; i < 2; i++) clear = clear && await selects.nth(i).evaluate(el => { el.scrollIntoView({ block: "center" }); const r = el.getBoundingClientRect(); const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return !!top && (top === el || el.contains(top)); });
    check(clear, "nothing lies over either list", await selects.evaluateAll(els => els.map(el => { el.scrollIntoView({ block: "center" }); const r = el.getBoundingClientRect(), t = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); const up = t && (t.closest("[id]") || t); return [Math.round(r.x), Math.round(r.y), Math.round(r.width), t && t.tagName, t && String(t.className).slice(0, 40), up && up.id]; })));
    await page.screenshot({ path: process.env.SHOT || (tmp + "/stray.png") });
    const vals = await selects.nth(1).evaluate(el => [...el.options].map(o => o.value));
    await selects.nth(1).selectOption(vals.filter(v => v.includes("Obsidian")).pop(), { timeout: 4000 });
    await sleep(3000);
    check(/Obsidian/.test(await selects.nth(1).inputValue()), "the second choice stays chosen through the page's redraws", await selects.nth(1).inputValue());
  } finally {
    await browser.close(); srv.kill();
  }
  console.log(failed.length ? `${failed.length} FAILED: ${failed.join("; ")}` : "all passed");
  process.exit(failed.length ? 1 : 0);
})();
