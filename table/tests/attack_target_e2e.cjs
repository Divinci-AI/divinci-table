// The desktop hand page at a table of three: who an attack goes to. The "attack which player" select is drawn twice (the panel and its copy on
// the mat's battle line) and again on every refresh; the choice must survive both and be the one the attack is sent to (before 2026-11-16 a
// refresh put it back to the first opponent, and Confirm read whichever copy came first in the page). A real server on a free port (never a
// live game's), a headless browser of its own, seats TestA, TestB and TestC, every press through the page.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/attack_target_e2e.cjs
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const TABLE = path.resolve(__dirname, "..");
const PY = process.env.PY || path.join(os.homedir(), ".venvs/table/bin/python");
const LIVE = [8800, 8801, 8820, 8830, 8883];
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(LIVE.includes(p) ? freePort() : p)); }); });
(async () => {
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`, A = "TestA", B = "TestB", C = "TestC";
  const cards = path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json");
  if (!fs.existsSync(cards)) { console.log("SKIP: needs ~/.divinci/star-trek-mtg/cards.json (the set's card data)"); process.exit(77); }
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "attack-target-"));
  const deckScript = `import json,os,sys
sys.path.insert(0, sys.argv[2])
import make_deck_json_shim as s
C={c['name']:c for c in s.load(os.path.expanduser('~/.divinci/star-trek-mtg/cards.json'))}
P={'Island':20,'Plains':20,'Xindi Surveyors':4,'Starfleet Security':4,'Tal Shiar Operative':4,'Mugato':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", TABLE], { env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const args = [path.join(TABLE, "server.py"), "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3"];
  for (const n of [A, B, C]) args.push("--ai", `${n}|`, "--ai-deck", tmp + "/deck.json");
  for (const n of [A, B, C]) args.push("--pilot", n);
  args.push("--order", `${A},${B},${C}`, "--seat-rate", "0");
  const srv = spawn(PY, args, { cwd: path.dirname(TABLE), env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1",
    HF_HUB_OFFLINE: "1", ROUTER: "code", REPLIES: "template", NO_GEMMA: "1", SKIP_OLLAMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "" },
    stdio: ["ignore", fs.openSync(tmp + "/log", "w"), fs.openSync(tmp + "/log", "a")] });
  let browser;
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  let token = "", K = {};
  const post = (url, body, hdr = {}) => fetch(BASE + url, { method: "POST", headers: { "Content-Type": "application/json", ...hdr }, body: JSON.stringify(body) });
  const host = async (a, b) => J(await post(`/api/brain/${a}`, b, { "X-Brain-Token": token }));
  const seatH = n => ({ "X-Seat-Key": K[n], "User-Agent": "e2e-" + n });
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: seatH(n) }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const onto = async (n, name) => { await host("search", { seat: n, name }); await host("put", { seat: n, name, quiet: true }); return (await st(n)).permanents.filter(p => p.name === name).pop().id; };
  const emptyHands = async () => { for (const n of [A, B, C]) for (const h of (await st(n)).hand || []) await host("discard", { seat: n, name: h.name, quiet: true }); };
  const untilMain = async who => { for (let i = 0; i < 120; i++) { const p = await ph(); if (p.player === who && p.begun && p.step === "main 1") return true; const nx = (p.passes || {}).next;
    if (K[nx]) await post("/api/brain/pass", { seat: nx, player: p.player, step: p.step }, seatH(nx));
    await sleep(250); } return false; };
  const turnTo = async who => { const p = await ph(); if (p.player && p.begun) await post("/api/brain/end", { seat: p.player, text: "over" }, seatH(p.player)); await untilMain(who); await emptyHands(); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of [A, B, C]) K[n] = (await J(await post("/api/seat/claim", { name: n }, { "User-Agent": "e2e-" + n }))).key;
    await post("/api/phase/windows", { on: false, by: "host" });
    await post("/api/phase/next", { by: A, key: K[A] }, { "X-Seat-Key": K[A] });
    await untilMain(A); await emptyHands();
    await onto(A, "Xindi Surveyors");
    await turnTo(B); await turnTo(C); await turnTo(A);       // past summoning sickness
    check((await ph()).player === A, "(set-up: TestA's main phase, a ready Xindi Surveyors)", await ph());

    browser = await chromium.launch();
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, userAgent: "e2e-" + A });
    const pa = await ctx.newPage(); const errors = []; pa.on("pageerror", e => errors.push(String(e)));
    await pa.goto(`${BASE}/hand?player=${A}#key=${encodeURIComponent(K[A])}`); await pa.waitForSelector("#stepbar", { timeout: 15000 }); await sleep(1500);
    await pa.click("#attackgo"); await sleep(600);
    const vis = await pa.evaluate(() => [...document.querySelectorAll("select#target")].map(s => [(s.closest("[id]") || {}).id || "", s.offsetParent !== null]));
    console.log("    (the copies of the select, and which one shows:", JSON.stringify(vis) + ")");
    const tgt = pa.locator("select#target:visible").first(), btn = pa.locator("button#attack:visible").first();
    const opts = await tgt.locator("option").allTextContents();
    check(opts.join(",") === `${B},${C}`, "the desktop shortcut ticks the creature; the panel asks which player: TestB or TestC", opts);
    await tgt.selectOption(C); await sleep(2500);    // (a refresh or two redraw the panel and the mat)
    const vals = await pa.evaluate(() => [...document.querySelectorAll("select#target")].map(s => s.value));
    check(vals.length >= 1 && vals.every(v => v === C), "TestC chosen in the select on screen: it stays chosen through the refreshes, in every copy of the select (the mat's too)", vals);
    await btn.click(); await sleep(1500);
    const at = ((await ph()).combat || {}).attacks || [];
    const defs = at.flatMap(a => (a.attackers || []).map(r => r.defender));
    check(at.length === 1 && at[0].attacker === A && defs.length === 1 && defs[0] === C, "Confirm: the attack goes to TestC, the player chosen", at.map(a => [a.attacker, (a.attackers || []).map(r => r.defender)]));
    check(!errors.length, "no page errors", errors);
  } catch (e) {
    check(false, "the run finished", String(e && e.stack || e).slice(0, 600));
  } finally {
    if (browser) await browser.close().catch(() => {});
    srv.kill("SIGTERM");
  }
  console.log(failed.length ? `${failed.length} FAILED: ${failed.join("; ")}` : "all good");
  process.exit(failed.length ? 1 : 0);
})();
