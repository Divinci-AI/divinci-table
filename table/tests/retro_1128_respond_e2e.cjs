// A kill spell can be answered (retro 2026-11-28): the hand page's prompt on a phone (390x844) and a laptop (1512x860). A real server on a
// free port, temp folders, no card art. The player who is asked sees what is aimed at, what they can cast, and "let it resolve"; the caster
// sees who is waited for. Not here: a real phone, Safari / WebKit, Firefox. SHOTS=<dir> keeps screenshots.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1128_respond_e2e.cjs
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || (fs.existsSync(path.join(os.homedir(), ".venvs/table/bin/python")) ? path.join(os.homedir(), ".venvs/table/bin/python") : "python3");
const CARDS = process.env.TABLE_CARDS_JSON || [path.join(REPO, "table/.cache/cards-trk.json"), path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json")].find(f => fs.existsSync(f));
if (!CARDS) { console.error("SKIP: needs the Star Trek set's card data (TABLE_CARDS_JSON=<file>)"); process.exit(77); }
const SHOTS = process.env.SHOTS || "";
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const LIVE = [8800, 8801, 8820, 8830, 8883, 8891];
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(LIVE.includes(p) ? freePort() : p)); }); });
const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };

async function run(browser, vw, vh) {
  console.log(`\n== ${vw}x${vh}`);
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "respond-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Swamp':14,'Plains':14,"He's Dead, Jim":4,'Shields Up!':4,'Mugato':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", CARDS], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--pilot", "Michael", "--pilot", "Claude", "--seat-rate", "0"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TABLE_CARDS_JSON: CARDS, TABLE_ART_DIR: tmp + "/no-art", TYPESAFE_API_KEY: "", TABLE_RESPOND_SECS: "60" }, stdio: "ignore" });
  let token = "", K = {};
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const seat = async (n, a, b = {}) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) }));
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (fn, secs = 20) => { const end = Date.now() + secs * 1000; while (Date.now() < end) { try { if (await fn()) return true; } catch {} await sleep(150); } return false; };
  const onto = async (n, name) => { await host("search", { seat: n, name }); await host("put", { seat: n, name, quiet: true }); return (await st(n)).permanents.filter(p => p.name === name).pop().id; };
  const ctxs = [];
  const open = async n => { const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, userAgent: "e2e-" + n, hasTouch: vw < 700 }); ctxs.push(ctx);
    const page = await ctx.newPage(); page.errors = []; page.on("pageerror", e => page.errors.push(String(e)));
    await page.goto(`${BASE}/hand?player=${n}&key=${encodeURIComponent(K[n])}`); await sleep(2500); return page; };
  const shot = async (page, name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, `${vw}-${name}.png`) }); } };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Michael }, body: JSON.stringify({ by: "Michael", key: K.Michael }) });
    check(await until(async () => { const p = await ph(); return p.player === "Michael" && p.begun && p.step === "main 1"; }), "Michael's main phase", await ph());
    for (let i = 0; i < 4; i++) await onto("Michael", "Swamp");
    for (let i = 0; i < 2; i++) await onto("Claude", "Plains");
    const mug = await onto("Claude", "Mugato");
    await host("search", { seat: "Claude", name: "Shields Up!" }); await host("search", { seat: "Michael", name: "He's Dead, Jim" });
    const asked = await open("Claude"), caster = await open("Michael");
    const r = await seat("Michael", "cast", { name: "He's Dead, Jim", targets: [{ at: "Claude", ref: "#" + mug }] });
    check(!!(await ph()).held, "the spell is held", r);
    const panel = asked.locator("#heldpanel"), pass = asked.locator("#heldpanel button[data-heldpass]");
    check(await until(async () => await panel.isVisible() && /Shields Up!/.test(await panel.innerText()), 8), "the player asked sees the prompt and what they can cast", await asked.locator("#heldbox").innerText());
    const text = await panel.innerText();
    check(/Michael casts He's Dead, Jim targeting your Mugato/.test(text) && /let it resolve/i.test(await pass.innerText()), "it says who, what and what it is aimed at, with a Let it resolve button", text);
    const box = await pass.boundingBox();
    check(box && box.height >= 40 && box.x >= 0 && box.x + box.width <= vw, "the button is a full-size target inside the screen", box);
    await shot(asked, "asked");
    const onTop = () => asked.evaluate(() => { const b = document.querySelector("#heldpanel button[data-heldpass]").getBoundingClientRect(); const e = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!(e && e.closest("[data-heldpass]")); });
    check(await onTop(), "nothing covers the button", "");
    await asked.evaluate(() => { try { localStorage.setItem("divinci-autopass:Claude", "others"); } catch {} }); await sleep(6500);
    check(!!(await ph()).held, "auto-pass on the page does not answer for them", await ph());
    await asked.evaluate(() => window.scrollTo(0, document.body.scrollHeight)); await sleep(500);
    const low = await pass.boundingBox();
    check(low && low.y >= 0 && low.y + low.height <= vh && await onTop(), "scrolled down to the hand, the button stays in view and clickable", low);
    await shot(asked, "asked-scrolled");
    const mine = await until(async () => /He's Dead, Jim/.test(await caster.locator("#heldbox").innerText()) && /waiting: Claude may respond/.test(await caster.locator("#heldbox").innerText()), 8);
    const ct = await caster.locator("#heldbox").innerText();
    check(mine && !/Shields/.test(ct) && !(await caster.locator("#heldbox button").count()), "the caster sees who is waited for, no button, nothing of the other hand", ct);
    await shot(caster, "caster");
    await pass.click();
    check(await until(async () => !(await ph()).held && !(await panel.count()), 8), "pressing it lets the spell resolve; the prompt goes", await asked.locator("#heldbox").innerText());
    check(!(await st("Claude")).permanents.some(p => p.id === mug), "the Mugato was destroyed", "");
    check(!asked.errors.length && !caster.errors.length, "no page errors", [...asked.errors, ...caster.errors]);
  } finally {
    for (const c of ctxs) await c.close();
    srv.kill();
    await sleep(300);
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

(async () => {
  const browser = await chromium.launch();
  try { await run(browser, 390, 844); await run(browser, 1512, 860); }
  catch (e) { console.error(e); failed.push(String(e)); }
  finally { await browser.close(); }
  console.log(failed.length ? "\nFAILED: " + failed.join("; ") : "\nall good");
  process.exit(failed.length ? 1 : 0);
})();
