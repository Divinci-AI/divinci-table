// Game retro 2026-11-16 (OBS): /hand?player=Michael&key=<a good key> in an OBS browser source kept showing seat.js's "This tab's seat key is
// from an earlier table" banner, though the same key passed /api/seat/claim, /api/seat/check and /api/brain/state from curl; it worked once,
// right after the source was refreshed. Not reproduced in OBS itself (no OBS here); reproduced in a headless Chromium with OBS's user agent,
// two ways, both of which an OBS scene invites (several browser sources share ONE profile, so one localStorage entry per table address):
//   (1) another page on the same address writes a dead key for the same seat into the shared entry (a source, or a tab, left from an earlier
//       table): the tab follows it, the table refuses it, and the tab declares ITSELF dead for good, though its own link's key is good;
//   (2) the claim with the link's key is slow (a busy laptop): the page's first read goes out with the stored, dead key, and up goes the banner;
//   (3) two sources, one per player (Michael's hand, Claude's hand): the second one's claim turned the first into the second player's page.
// A real server on a free port (never a live game's), a real browser with an OBS-like user agent.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/retro_1116_seat_e2e.cjs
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
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "seat1116-"));
  const deckScript = `import json,os,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
P={'Forest':20,'Plains':20,'Xenobotanist':4,'Tal Shiar Operative':6,'Horta':4,'Starfleet Security':14,'Support Mission':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const env = { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
    REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "",
    TABLE_HIGHROLL: "first" };
  delete env.TABLE_MULLIGAN; delete env.TABLE_FIRST;
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", "Claude|", "--ai-deck", tmp + "/deck.json", "--ai", "Michael|", "--ai-deck", tmp + "/deck.json", "--pilot", "Claude", "--pilot", "Michael", "--pilot-auto-begin", "off"],
    { cwd: REPO, env, stdio: "ignore" });
  let browser, token = "", K = {};
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  const host = async (a, b) => J(await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Brain-Token": token }, body: JSON.stringify(b) }));
  const seat = async (n, a, b = {}) => { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) }); return { code: r.status, ...(await J(r)) }; };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const until = async (pred, secs = 30) => { for (let i = 0; i < secs * 4; i++) { const p = await ph(); if (pred(p)) return p; await sleep(250); } return ph(); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of ["Claude", "Michael"]) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + n }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });

    browser = await chromium.launch();
    const UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.6533.120 Safari/537.36 OBS/31.0.0";
    const errors = [];
    const view = async pg => ({ banner: await pg.locator("[data-seat-stale]").count(), who: (await pg.locator("#who").textContent()) || "",
      dead: await pg.evaluate("!!(window.TableSeat && TableSeat.dead())"), name: await pg.evaluate("window.TableSeat ? TableSeat.name() : ''"),
      hand: await pg.locator("#hand .card").count() });
    const STALE = /seat key is from an earlier table/;
    const show = v => JSON.stringify(v).slice(0, 200);

    console.log("(1) another page on the same address writes a dead key for this seat");
    { const ctx = await browser.newContext({ userAgent: UA }); const a = await ctx.newPage(), b = await ctx.newPage();
      a.on("pageerror", e => errors.push("1a: " + e)); b.on("pageerror", e => errors.push("1b: " + e));
      await a.goto(`${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`); await sleep(3000);
      const v0 = await view(a);
      check(!v0.banner && v0.name === "Michael" && v0.hand > 0, "(set-up) the source shows Michael's hand", show(v0));
      await b.goto(BASE + "/api/game/id");
      await b.evaluate(() => localStorage.setItem("table.seat", JSON.stringify({ name: "Michael", key: "a-key-from-an-earlier-table", game: "old" })));
      await host("say", { seat: "Claude", text: "hello" });             // something happens: the page reads its state again
      await sleep(5000);
      const v1 = await view(a);
      check(!v1.banner && !v1.dead && !STALE.test(v1.who) && v1.name === "Michael" && v1.hand > 0,
        "the page with a good link key does not call itself dead: no banner, still Michael's hand", show(v1));
      const stored = JSON.parse(await b.evaluate(() => localStorage.getItem("table.seat")) || "{}");
      const ok = (await fetch(BASE + "/api/seat/check", { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": stored.key || "" }, body: "{}" })).status;
      check(stored.name === "Michael" && ok === 200, "…and the key it wrote back for every page on this address is a good one again", JSON.stringify(stored).slice(0, 80) + " " + ok);
      await ctx.close(); }

    console.log("(2) a slow claim: the first read must not go out with a stored dead key");
    { const ctx = await browser.newContext({ userAgent: UA }); const a = await ctx.newPage();
      a.on("pageerror", e => errors.push("2: " + e));
      await a.goto(BASE + "/api/game/id");
      await a.evaluate(() => localStorage.setItem("table.seat", JSON.stringify({ name: "Michael", key: "a-key-from-an-earlier-table", game: "old" })));
      await a.route(/\/api\/seat\/claim$/, async r => { await sleep(1500); await r.continue(); });
      await a.goto(`${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`);
      let shown = 0; for (let i = 0; i < 12; i++) { const v = await view(a); if (v.banner || STALE.test(v.who)) shown++; await sleep(400); }
      const v2 = await view(a);
      check(shown === 0, "while the claim is slow, the banner never goes up (sampled every 0.4 s for 5 s)", `${shown} samples showed it`);
      check(!v2.banner && v2.name === "Michael" && v2.hand > 0, "…and the hand shows", show(v2));
      await ctx.close(); }

    console.log("(3) two sources, one per player, on one profile");
    { const ctx = await browser.newContext({ userAgent: UA }); const m = await ctx.newPage(), c = await ctx.newPage();
      m.on("pageerror", e => errors.push("3m: " + e)); c.on("pageerror", e => errors.push("3c: " + e));
      await m.goto(`${BASE}/hand?player=Michael&key=${encodeURIComponent(K.Michael)}`); await sleep(2500);
      await c.goto(`${BASE}/hand?player=Claude&key=${encodeURIComponent(K.Claude)}`); await sleep(2500);
      await host("say", { seat: "Claude", text: "again" }); await sleep(3000);
      const vm = await view(m), vc = await view(c);
      check(vm.name === "Michael" && !vm.banner && vm.hand > 0 && /^Michael/.test(vm.who), "Michael's source stays Michael's", show(vm));
      check(vc.name === "Claude" && !vc.banner && vc.hand > 0 && /^Claude/.test(vc.who), "…and Claude's stays Claude's", show(vc));
      await ctx.close(); }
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
