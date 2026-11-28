// The hand page says each thing once. No life / turn box under the heading: life is in the table's bars (and its owner changes it on the bottom
// one), the turn and step are on the step row and the bottom bar, whose "waiting on" carries the pass clock. No graveyard / exile buttons where the
// mat shows a pile that opens the same thing; they stay where there is no such pile (phones; the other players' piles at a table of three or more,
// which share one spot). My own exile keeps its button at every size, even holding one card or with a card dragged over its pile. The title line has no empty field. A real server on a free port (never a live game's), a real browser.
//   PW=/path/to/@playwright/test node table/tests/hand_rows_e2e.cjs        (SHOTS=<dir> also writes screenshots there)
let chromium;
try { ({ chromium } = require(process.env.PW || "@playwright/test")); }
catch (e) { console.error("SKIP: needs Playwright (PW=<path to node_modules/@playwright/test>)"); process.exit(77); }
const { spawn, execFileSync, spawnSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const REPO = path.resolve(__dirname, "../..");
const PY = process.env.PY || path.join(os.homedir(), ".venvs/table/bin/python");
{ // the card data: without it this SKIPS (77), as the Python tests do
  const r = spawnSync(PY, ["-c", "import sys; sys.path.insert(0,'table/tests'); import cards_path; cards_path.need_card_data(); cards_path.cards_json()"],
    { cwd: REPO, encoding: "utf8", env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  if (r.error || r.status !== 0) {
    console.error(r.status === 77 ? (r.stderr || "").trim() : `SKIP: no Python to build the test deck with (${PY}; set PY=<python>)`);
    process.exit(77);
  }
}
const LIVE = [8800, 8801, 8820, 8830, 8883], SHOTS = process.env.SHOTS || "";
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(d).slice(0, 400)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); }); });
const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };

async function table(names, browser, run) {
  let PORT = await freePort(); while (LIVE.includes(PORT)) PORT = await freePort();
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "handrows-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Forest':30,'Plains':10,'Mountain':10,'Horta':20,'Starfleet Security':30}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    ...names.flatMap(n => ["--ai", n + "|", "--ai-deck", tmp + "/deck.json", "--pilot", n]), "--pilot-auto-begin", "off"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  const K = {};
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) });
    const d = await J(r); if (r.status === 409 && /waiting on/.test(d.error || "")) { await sleep(250); continue; } return { code: r.status, ...d }; } };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const lifeOf = async n => (await J(await fetch(`${BASE}/api/life`)))[n];
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    for (const n of names) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    const open = async (n, width, height) => {
      const ctx = await browser.newContext({ viewport: { width, height }, userAgent: "e2e-" + n });
      const page = await ctx.newPage(), errors = [];
      page.on("pageerror", e => errors.push(String(e)));
      await page.goto(`${BASE}/hand?player=${n}&mute=1#key=${encodeURIComponent(K[n])}`);
      await page.waitForFunction(() => /cards in library/.test(document.getElementById("who").textContent) && document.querySelector(".tbs [title^='your life']"), null, { timeout: 15000 }); await sleep(2000);
      return { ctx, page, errors };
    };
    await run({ open, seat, st, ph, lifeOf, names, BASE, K });
  } finally { srv.kill(); await sleep(300); fs.rmSync(tmp, { recursive: true, force: true }); }
}
// one card into each seat's graveyard and one (two for the second seat) into its exile, through the table's own by-hand move
async function fillPiles(t) {
  for (const [i, n] of t.names.entries()) {
    for (const to of ["graveyard", "exile", ...(i === 1 ? ["exile"] : [])]) {          // (the first seat: exactly one card in exile)
      const r = await t.seat(n, "manual", { op: "move", ref: `hand:${(await t.st(n)).hand[0].name}`, to }); if (r.code !== 200) throw new Error(`move ${n} ${to}: ${r.code} ${r.error} ${r.said || ""}`);
    }
  }
}
const shown = page => page.$$eval("#gyrow button", bs => bs.filter(b => b.offsetParent !== null).map(b => (b.dataset.gy ? "gy:" + b.dataset.gy : "ex:" + b.dataset.ex)).sort());
const allPiles = names => names.flatMap(n => ["ex:" + n, "gy:" + n]).sort();
// open a pile by what is on the screen (its button, or its pile on the mat) and read the viewer's title
async function openPile(page, sel) {
  await page.locator(sel).click({ timeout: 5000 });
  await page.waitForSelector("#matgy .box", { state: "visible", timeout: 3000 });
  const title = (await page.locator("#matgy .box b").first().textContent()).trim();
  await page.locator("#matgy [data-gyclose]").click();
  return title;
}
async function opensAll(page, names, where, label) {
  for (const n of names) for (const [kind, word] of [["gy", "graveyard"], ["ex", "exile"]]) {
    let title = ""; try { title = await openPile(page, where(n, kind)); } catch (e) { title = e.message.split("\n")[0]; }
    check(title.startsWith(`${n}'s ${word} (`) && !title.endsWith("(0)"), `${label}: ${n}'s ${word} opens`, title);
  }
}
const button = (n, k) => `#gyrow button[data-${k}="${n}"]`, pile = (n, k) => `#mat .pile.${k}[data-${k}="${n}"]`;
async function saysItOnce(page, name, label) {
  check(await page.locator("#life, #phase").count() === 0, `${label}: no life / turn box under the heading`);
  const who = (await page.locator("#who").textContent()).trim();
  check(new RegExp(`^${name} · \\d+ cards in library$`).test(who), `${label}: the title line has one separator when there is no commander`, who);
}
const strip = page => page.locator(".tbs").innerText();
async function shot(page, name) { if (!SHOTS) return; await page.evaluate(() => scrollTo(0, 0)); await page.screenshot({ path: path.join(SHOTS, name + ".png") }); await page.screenshot({ path: path.join(SHOTS, name + "-full.png"), fullPage: true }); }

(async () => {
  const browser = await chromium.launch();
  try {
    await table(["Ava", "Ben"], browser, async t => {
      console.log("two seats, before the game");
      const wide = await t.open("Ava", 1400, 1000), phone = await t.open("Ava", 390, 844);
      await saysItOnce(wide.page, "Ava", "desktop");
      for (const [p, l] of [[wide.page, "desktop"], [phone.page, "phone"]]) {
        const s = await strip(p);
        check(/♥\s*20/.test(s) && /not started/.test(s), `${l}: life and "not started" are on the bottom bar before the game`, s);
      }
      await fetch(t.BASE + "/api/phase/next", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": t.K.Ava }, body: JSON.stringify({ by: "Ava", key: t.K.Ava }) });
      for (let i = 0; i < 60 && (await t.ph()).player !== "Ava"; i++) await sleep(250);
      await t.seat("Ava", "begin");
      await sleep(3000);
      console.log("the pass clock (it was only in the removed box)");
      const p1 = await t.ph();
      for (const [p, l] of [[wide.page, "desktop"], [phone.page, "phone"]]) {
        const s = await strip(p);
        check(p1.passes.next === "Ben" && p1.passes.seconds_left != null && /waiting on Ben \(\d+s\)/.test(s), `${l}: "waiting on" shows the seconds left`, s + " " + JSON.stringify(p1.passes));
      }

      await fillPiles(t);
      await sleep(5000);

      console.log("two seats, in the game");
      for (const [p, l] of [[wide.page, "desktop"], [phone.page, "phone"]]) {
        const now = await t.ph(), steps = (await p.locator("#stepbar").innerText()).replace(/\s+/g, " ");
        check(steps.startsWith("Ava ") && (await p.locator("#stepbar span.now").textContent()).trim() === "Main 1", `${l}: whose turn and which step are on the step row`, steps + " / " + now.step);
        check((await strip(p)).includes(now.step), `${l}: …and the step is on the bottom bar`, await strip(p));
        check(/Ava\s*♥\s*20/.test(await p.locator(".tb-who").innerText()), `${l}: life is on the top bar`, await p.locator(".tb-who").innerText());
        await shot(p, `two-${l}`);
      }
      check(JSON.stringify(await shown(wide.page)) === JSON.stringify(["ex:Ava"]), "desktop, two seats: only my own exile still has a button", await shown(wide.page));
      await opensAll(wide.page, t.names, pile, "desktop, on the mat");
      check(JSON.stringify(await shown(phone.page)) === JSON.stringify(allPiles(t.names)), "phone (no mat): a button for every graveyard and exile", await shown(phone.page));
      await opensAll(phone.page, t.names, button, "phone");
      await wide.page.setViewportSize({ width: 800, height: 900 }); await sleep(300);
      check(JSON.stringify(await shown(wide.page)) === JSON.stringify(allPiles(t.names)), "a window narrowed past the mat gets the buttons at once", await shown(wide.page));
      await wide.page.setViewportSize({ width: 900, height: 900 }); await sleep(300);
      check(JSON.stringify(await shown(wide.page)) === JSON.stringify(["ex:Ava"]) && await wide.page.locator("#matpanel").isVisible(), "…and at the mat's own width they go again", await shown(wide.page));
      await wide.page.setViewportSize({ width: 1400, height: 1000 }); await sleep(1500);

      console.log("every size: my exile (one card) and the other player's open from this page");
      for (const n of t.names) for (const _ of [0, 1, 2, 3, 4, 5]) {                     // cards on both battlefields: rows beside the piles
        const c = (await t.st(n)).hand[0]; if (!c) break; await t.seat(n, "manual", { op: "move", ref: `hand:${c.name}`, to: "battlefield" }); }
      for (const [width, height] of [[320, 640], [390, 844], [430, 932], [899, 800], [900, 640], [1024, 768], [1280, 720], [1440, 900], [1920, 1080], [900, 1180]]) {
        const p = width < 900 ? phone.page : wide.page;
        await p.setViewportSize({ width, height }); await sleep(3200);                      // (the mat is laid out again on its next board read)
        for (const n of t.names) {
          let title = ""; try { title = await openPile(p, width < 900 ? button(n, "ex") : pile(n, "ex")); } catch (e) { title = e.message.split("\n").slice(0, 12).join(" "); }
          check(title === `${n}'s exile (${n === "Ava" ? 1 : 2})`, `${width}×${height}: ${n}'s exile opens`, title);
        }
        let mine = ""; try { mine = await openPile(p, button("Ava", "ex")); } catch (e) { mine = e.message.split("\n")[0]; }
        check(mine === "Ava's exile (1)", `${width}×${height}: my exile button opens it (one card)`, mine);
      }
      await wide.page.setViewportSize({ width: 1400, height: 1000 }); await phone.page.setViewportSize({ width: 390, height: 844 }); await sleep(3200);

      console.log("a card dragged over my exile pile");
      const card = wide.page.locator('#mat .mc[data-pos^="Ava:"], #mat .lstack[data-pos*="Ava"]').first(), under = wide.page.locator(pile("Ava", "ex"));
      await under.scrollIntoViewIfNeeded(); await wide.page.evaluate(() => scrollBy(0, 250)); await sleep(300);
      const a = await card.boundingBox(), b = await under.boundingBox();
      await wide.page.mouse.move(a.x + a.width / 2, a.y + a.height / 2); await wide.page.mouse.down();
      await wide.page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 12 }); await wide.page.mouse.up(); await sleep(800);
      const covered = await under.evaluate(el => { const r = el.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return !el.contains(top) && !!top.closest(".mc"); });
      let own = ""; try { own = await openPile(wide.page, button("Ava", "ex")); } catch (e) { own = e.message.split("\n")[0]; }
      check(covered && own === "Ava's exile (1)", "the pile is covered, and my exile still opens", `${covered} ${own}`);

      console.log("the owner changes their life");
      await wide.page.locator('.tbs [data-s="life"][data-d="-1"]').click(); await sleep(1800);
      check(await t.lifeOf("Ava") === 19 && /♥\s*19/.test(await strip(wide.page)), "desktop: −1 on the bottom bar", await strip(wide.page));
      await phone.page.locator('.tbs [data-s="more"]').click(); await sleep(300);
      await phone.page.locator('.tbs [data-s="life"][data-d="5"]').click(); await sleep(1800);
      check(await t.lifeOf("Ava") === 24 && /♥\s*24/.test(await strip(phone.page)), "phone: +5 under ⋯", await strip(phone.page));
      check(!wide.errors.length && !phone.errors.length, "no page errors", [...wide.errors, ...phone.errors].join(" | "));
    });
    await table(["Ava", "Ben", "Cam"], browser, async t => {
      console.log("three seats: the other players' mat piles share one spot, so their buttons stay");
      const wide = await t.open("Ava", 1400, 1000), phone = await t.open("Ava", 390, 844);
      await fillPiles(t);
      await sleep(5000);
      await saysItOnce(wide.page, "Ava", "desktop, three seats");
      check(JSON.stringify(await shown(wide.page)) === JSON.stringify(["ex:Ava", ...allPiles(["Ben", "Cam"])].sort()), "desktop: buttons for the other two, and my exile", await shown(wide.page));
      await shot(wide.page, "three-desktop"); await shot(phone.page, "three-phone");
      await opensAll(wide.page, ["Ava"], pile, "desktop, on the mat");
      await opensAll(wide.page, ["Ben", "Cam"], button, "desktop");
      await opensAll(phone.page, t.names, button, "phone");
      check(!wide.errors.length && !phone.errors.length, "no page errors", [...wide.errors, ...phone.errors].join(" | "));
    });
  } catch (e) { check(false, "the run", e.stack); }
  finally { await browser.close(); }
  console.log(failed.length ? `\n${failed.length} FAILED` : "\nall passed"); process.exit(failed.length ? 1 : 0);
})();
