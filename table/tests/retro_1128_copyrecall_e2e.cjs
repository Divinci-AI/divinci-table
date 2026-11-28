// 2026-11-28: Replicator copies a token the person names on the page, and Stray from History asks which graveyard cards to return, on a phone
// (390x844, real touches) and a laptop (1512x860). A real server on a free port, temp folders, no card art.
// Not here: a real phone, Safari / WebKit, Firefox. SHOTS=<dir> keeps screenshots.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1128_copyrecall_e2e.cjs
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || path.join(os.homedir(), ".venvs/table/bin/python");
const CARDS = process.env.TABLE_CARDS_JSON || [path.join(REPO, "table/.cache/cards-trk.json"), path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json")].find(f => fs.existsSync(f));
if (!CARDS) { console.error("SKIP: needs the Star Trek set's card data (TABLE_CARDS_JSON=<file>)"); process.exit(77); }
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const LIVE = [8800, 8801, 8820, 8830, 8883, 8891];
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(LIVE.includes(p) ? freePort() : p)); }); });
(async () => {
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "retro1128cr-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Swamp':30,'Replicator':4,'Mugato':6,'Horta':6,'Stray from History':6}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", CARDS], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--pilot", "Michael", "--pilot", "Claude", "--seat-rate", "0"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TABLE_CARDS_JSON: CARDS, TABLE_ART_DIR: tmp + "/no-art", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  let browser;
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  let token = "", K = {};
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) });
    const d = await J(r);
    if (r.status === 409 && /waiting on/.test(d.error || "") && !/defenders|to block|declare blocks/.test(d.error || "")) {      // the others pass, as people would
      const p = await J(await fetch(`${BASE}/api/phase`));
      for (const w of String(Array.isArray(d.waiting) ? d.waiting.join(", ") : d.waiting || "").split(", ")) if (K[w] && w !== n)
        await fetch(`${BASE}/api/brain/pass`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[w] }, body: JSON.stringify({ seat: w, player: p.player, step: p.step }) });
      await sleep(250); continue; }
    return { code: r.status, ...d }; } };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const settle = async () => { for (const n of Object.keys(K)) for (let i = 0; i < 4; i++) { const p = (await st(n)).pending_choices || []; if (!p.length) break;
    const o = { ...((p[0].slot.options || [])[0] || {}) }; delete o.label; await seat(n, "choose", { id: p[0].id, target: o }); } };
  const onto = async (n, name, keep) => { await host("search", { seat: n, name }); await host("put", { seat: n, name, quiet: true }); if (!keep) await settle();
    return (await st(n)).permanents.filter(p => p.name === name).pop().id; };
  // (a seat that holds an instant it can pay for is never passed for by the table: here, as a person would, it passes)
  const untilMain = async who => { for (let i = 0; i < 160; i++) { const p = await ph(); if (p.player === who && p.begun && p.step === "main 1") return true;
    const nxt = (p.passes || {}).next; if (nxt && K[nxt]) await seat(nxt, "pass", { player: p.player, step: p.step }); await sleep(200); } return false; };
  const newTurn = async () => { await settle(); await seat("Michael", "end", { text: "over" }); await untilMain("Claude"); await settle(); await seat("Claude", "end", { text: "over" }); await untilMain("Michael"); await settle(); };
  const perm = async id => (await st("Michael")).permanents.find(p => p.id === id);
  const untappedLands = async () => (await st("Michael")).permanents.filter(p => /Land/.test(p.type || "") && !p.tapped).length;
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    await fetch(BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K.Claude }, body: JSON.stringify({ by: "Claude", key: K.Claude }) });
    await untilMain("Claude");
    await seat("Claude", "end", { text: "over" });
    await untilMain("Michael");
    for (let i = 0; i < 6; i++) await onto("Michael", "Swamp");
    const rep = await onto("Michael", "Replicator");
    const foods = async () => (await st("Michael")).permanents.filter(p => p.name === "Food token");
    for (const n of ["Mugato", "Horta"]) { const id = await onto("Michael", n); await host("destroy", { seat: "Michael", ref: "#" + id }); await settle(); }
    await newTurn();
    browser = await chromium.launch();
    for (const [vw, vh, label, touch] of [[390, 844, "phone", true], [1512, 860, "laptop", false]]) {
      console.log(`\n══ ${label} ${vw}x${vh}`);
      await newTurn(); await host("search", { seat: "Michael", name: "Stray from History" });
      const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, userAgent: "e2e-Michael", hasTouch: touch, isMobile: touch });
      const page = await ctx.newPage(), errors = [];
      page.on("pageerror", e => errors.push(String(e)));
      await page.goto(`${BASE}/hand?player=Michael#key=${encodeURIComponent(K.Michael)}`);
      await page.waitForSelector("#field .card", { state: "attached", timeout: 15000 }); await sleep(1500);
      const shot = async n => { if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/copyrecall-${label}-${n}.png` }); };
      const press = async loc => { await loc.scrollIntoViewIfNeeded(); touch ? await loc.tap() : await loc.click(); await sleep(900); };
      // Replicator: the dropdown names only tokens
      const before = (await foods()).length;
      const onMat = await page.locator(`#mat .mc[data-mine='1'][data-mc='${rep}']`).isVisible().catch(() => false);
      if (onMat) await press(page.locator(`#mat .mc[data-mine='1'][data-mc='${rep}']`));
      const scope = onMat ? "#matpop" : "#field";
      const sel = page.locator(`${scope} select[data-atgt='${rep}-0']`), go = page.locator(`${scope} button[data-abil='${rep}']`);
      check(await go.isVisible() && await go.isEnabled(), "Replicator's ability can be pressed");
      const opts = await sel.locator("option").allTextContents();
      check(opts.length === before && opts.every(o => /Food token/.test(o)), "its list names only my tokens", opts);
      await sel.scrollIntoViewIfNeeded(); await shot("1-replicator");
      await press(go); await sleep(800);
      const after = await foods();
      check(after.length === before + 1 && after.some(f => f.tapped) && (await perm(rep)).tapped, "a tapped copy of the Food", [before, after.map(f => f.tapped), await page.locator("#err").textContent()]);
      await page.keyboard.press("Escape"); await page.evaluate(() => { const m = document.getElementById("matpop"); if (m) m.style.display = "none"; });
      // Stray from History: two lists on Rewrite the Past
      const NAME = "Stray from History";
      let where = "#hand .card";
      let btn = page.locator("#hand .card", { hasText: NAME }).locator("button[data-listmode][data-mode='1']").first();
      let box = page.locator("#hand .card", { hasText: NAME }).first();
      if (!(await btn.isVisible().catch(() => false))) { await shot("1b-fan"); const pp = await ph(); if ((pp.passes || {}).next === "Claude") await seat("Claude", "pass", { player: pp.player, step: pp.step }); await sleep(700); await page.locator(`#fan .fc[title="${NAME}"]`).last().dispatchEvent("click"); await sleep(900); btn = page.locator("#fanact button[data-fanmode][data-mode='1']"); box = page.locator("#fanact"); }
      check(await btn.isVisible() && await btn.isEnabled(), "Rewrite the Past can be cast");
      const lists = btn.locator("xpath=..").locator("select[data-slot]");
      check(await lists.count() === 2, "it asks for up to two cards", await lists.count());
      const first = await lists.nth(0).locator("option").allTextContents(), second = await lists.nth(1).locator("option").allTextContents();
      check(first.some(o => /Mugato/.test(o)) && first.some(o => /Horta/.test(o)) && !first.some(o => /Swamp|Stray/.test(o)) && second[0] === "(none)", "my graveyard's creature cards; the second may be none", [first, second]);
      await lists.nth(0).selectOption("card|Michael|Mugato"); await lists.nth(1).selectOption("card|Michael|Horta");
      await lists.nth(1).scrollIntoViewIfNeeded(); await shot("2-stray"); if (process.env.SHOTS) await box.screenshot({ path: `${process.env.SHOTS}/copyrecall-${label}-2b-box.png` });
      await press(btn); await sleep(1500);
      for (let i = 0; i < 20; i++) { const p = await ph(); if ((p.passes || {}).next === "Claude") await seat("Claude", "pass", { player: p.player, step: p.step }); await sleep(150); if ((await st("Michael")).hand.some(c => c.name === "Horta")) break; }
      let hand = (await st("Michael")).hand.map(c => c.name);
      check(hand.includes("Mugato") && hand.includes("Horta"), "both came back", [hand, await page.locator("#err").textContent()]);
      check(!errors.length, "no page errors", errors);
      await ctx.close();
      for (const n of ["Mugato", "Horta"]) { const id = await onto("Michael", n); await host("destroy", { seat: "Michael", ref: "#" + id }); await settle(); }
    }
  } catch (e) { check(false, "threw", String(e && e.stack || e)); }
  finally { if (browser) await browser.close(); srv.kill(); await sleep(500); fs.rmSync(tmp, { recursive: true, force: true }); }
  console.log(failed.length ? `\nFAILED: ${failed.join("; ")}` : "\nall good"); process.exit(failed.length ? 1 : 0);
})();
