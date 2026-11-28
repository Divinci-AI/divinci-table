// 2026-11-28: creatures given a mana ability (Rok-Tahk: {T}: Add {G}{G}) can be tapped for mana from the page, by direct activation and as
// chosen payment, on a phone (390x844, real touches) and a laptop (1512x860). A real server on a free port, temp folders, no card art.
// Not here: a real phone, Safari / WebKit, Firefox. SHOTS=<dir> keeps screenshots.
//   PW=<node_modules/@playwright/test> node table/tests/retro_1128_grantmana_e2e.cjs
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
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "retro1128gm-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table')
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Swamp':30,'Rok-Tahk, Budding Scientist':3,'Mugato':6,'Astute Terraformer':6,'Moopsy':4,"Dr. Joseph M\'Benga":6}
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
    await onto("Claude", "Moopsy");
    await seat("Claude", "end", { text: "over" });
    await untilMain("Michael");
    const BIG = "Dr. Joseph M'Benga";
    const rok = await onto("Michael", "Rok-Tahk, Budding Scientist");
    const mug = await onto("Michael", "Mugato"), ter = await onto("Michael", "Astute Terraformer");
    await newTurn();
    browser = await chromium.launch();
    for (const [vw, vh, label, touch] of [[390, 844, "phone", true], [1512, 860, "laptop", false]]) {
      console.log(`\n══ ${label} ${vw}x${vh}`);
      await newTurn(); await host("search", { seat: "Michael", name: BIG });
      const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, userAgent: "e2e-Michael", hasTouch: touch, isMobile: touch });
      const page = await ctx.newPage(), errors = [], posts = [];
      page.on("pageerror", e => errors.push(String(e)));
      page.on("request", r => { if (r.method() === "POST" && /\/api\/brain\//.test(r.url())) posts.push([new URL(r.url()).pathname.replace("/api/brain/", ""), r.postDataJSON()]); });
      await page.goto(`${BASE}/hand?player=Michael#key=${encodeURIComponent(K.Michael)}`);
      await page.waitForSelector("#field .card", { state: "attached", timeout: 15000 }); await sleep(1500);
      const shot = async n => { if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/grantmana-${label}-${n}.png` }); };
      const press = async loc => { await loc.scrollIntoViewIfNeeded(); touch ? await loc.tap() : await loc.click(); await sleep(900); };
      const onMat = await page.locator(`#mat .mc[data-mine='1'][data-mc='${mug}']`).isVisible().catch(() => false);
      // direct activation
      if (onMat) await press(page.locator(`#mat .mc[data-mine='1'][data-mc='${mug}']`));
      const tapBtn = page.locator(`${onMat ? "#matpop" : "#field"} button[data-mpool='${mug}']`);
      check(await tapBtn.isVisible() && /Tap for \{G\}\{G\}/.test(await tapBtn.textContent()), `a creature offers "Tap for {G}{G}" (${onMat ? "its menu on the mat" : "the battlefield list"})`);
      await tapBtn.scrollIntoViewIfNeeded().catch(() => {}); await shot("1-menu");
      await press(tapBtn);
      check((await perm(mug)).tapped, "it is tapped on the table");
      check((await page.evaluate(() => window.__manaPool.join(""))) === "GG", "two green mana in the page's pool");
      // cast with it: the pooled creature pays, and a second one for the rest; nothing else is touched
      const cast = async () => { const fan = page.locator("#fan .fc").filter({ has: page.locator(`xpath=self::*[@title="${BIG}"]`) });
        const list = page.locator("#hand .card", { hasText: BIG }).locator("button[data-cast]").first();
        if (await list.isVisible().catch(() => false)) return list;
        await press(page.locator(`#fan .fc[title="${BIG}"]`).first()); return page.locator("#fanact button[data-fancast]"); };
      let btn = await cast();
      check(await btn.isEnabled(), "Cast can be pressed with mana in the pool");
      await shot("2-pooled");
      await press(btn); await sleep(800);
      let s = await st("Michael");
      check(s.permanents.some(p => p.name === BIG), "the spell was cast", await page.locator("#err").textContent());
      const tapped = s.permanents.filter(p => p.tapped).map(p => p.id);
      check(tapped.includes(mug) && tapped.length === 2, "the pooled creature paid, with one more", tapped);
      // the payment flow: choose the creatures that pay
      await newTurn(); await host("search", { seat: "Michael", name: BIG }); await page.evaluate(() => load()); await sleep(900);
      const panel = page.locator("#hand .card", { hasText: BIG }).locator('button[data-paymode="choose"]').first();
      let scope = "#hand";
      if (!(await panel.isVisible().catch(() => false))) { scope = "#fanact"; if (!(await page.locator('#fanact button[data-paymode="choose"]').isVisible().catch(() => false))) await press(page.locator(`#fan .fc[title="${BIG}"]`).first()); }
      const within = () => scope === "#hand" ? page.locator("#hand .card", { hasText: BIG }).first() : page.locator("#fanact");
      await press(within().locator('button[data-paymode="choose"]'));
      const row = name => within().locator(".payg", { hasText: name });
      check(/2 mana each/.test(await row("Astute Terraformer").textContent()), "the creature is listed as a source of 2 mana");
      await press(row("Astute Terraformer").locator('button[data-d="1"]'));
      await press(row("Rok-Tahk").locator('button[data-d="1"]'));
      await shot("3-choose");
      await press(within().locator(scope === "#hand" ? "button[data-cast]" : "button[data-fancast]"));
      await sleep(800); s = await st("Michael");
      const t2 = s.permanents.filter(p => p.tapped).map(p => p.id).sort();
      check(JSON.stringify(t2) === JSON.stringify([rok, ter].sort()), "the two chosen creatures paid", [t2, rok, ter, await page.locator("#err").textContent()]);
      check(!errors.length, "no page errors", errors);
      await ctx.close();
    }
  } catch (e) { check(false, "threw", String(e && e.stack || e)); }
  finally { if (browser) await browser.close(); srv.kill(); await sleep(500); fs.rmSync(tmp, { recursive: true, force: true }); }
  console.log(failed.length ? `\nFAILED: ${failed.join("; ")}` : "\nall good"); process.exit(failed.length ? 1 : 0);
})();
