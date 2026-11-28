// A table of three or more on the wide screens: every other player has a column of their own on the mat, and no name, life total, pile or card
// lies over (or off the edge of) another player's, measured from the boxes the browser really drew. Long names, many permanents, tapped lands,
// tokens, graveyards and exiles; 1280x720, 1512x860, 1920x1080 and the OBS hand source (1920x1080 with body zoom 1.5). A real server on a
// free port (never a live game's), a real browser.
//   PW=/path/to/@playwright/test node table/tests/retro_1128_multiopp_e2e.cjs        (SHOTS=<dir> also writes screenshots there)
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
  const BASE = `http://127.0.0.1:${PORT}`, tmp = fs.mkdtempSync(path.join(os.tmpdir(), "multiopp-"));
  const deckScript = `import json,sys
sys.path.insert(0,'table/tests'); sys.path.insert(0,'table')
import cards_path, make_deck_json_shim as s
C={c['name']:c for c in s.load(cards_path.cards_json())}
plain=sorted(n for n,c in C.items() if 'Artifact' in str(c.get('types') or c.get('type_line') or c.get('type') or '') and 'Creature' not in str(c.get('types') or c.get('type_line') or c.get('type') or '') and 'enters' not in str(c.get('text') or c.get('oracle_text') or '').lower())[:3]
assert plain, 'no plain artifacts in the card data'
P={'Forest':20,'Plains':10,'Mountain':10,'Horta':22,'Starfleet Security':26,**{n:4 for n in plain}}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json"], { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, ["table/server.py", "--any-card", "--port", String(PORT), "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    ...names.flatMap(n => ["--ai", n + "|", "--ai-deck", tmp + "/deck.json", "--pilot", n]), "--pilot-auto-begin", "off"],
    { cwd: REPO, env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TYPESAFE_API_KEY: "" }, stdio: "ignore" });
  const K = {};
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await fetch(`${BASE}/api/brain/${a}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Seat-Key": K[n] }, body: JSON.stringify({ seat: n, ...b }) });
    const d = await J(r); if (r.status === 409 && /waiting on/.test(d.error || "")) { await sleep(250); continue; } return { code: r.status, ...d }; } };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${encodeURIComponent(n)}`, { headers: { "X-Seat-Key": K[n] } }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const lifeOf = async n => (await J(await fetch(`${BASE}/api/life`)))[n];
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    for (const n of names) K[n] = (await J(await fetch(BASE + "/api/seat/claim", { method: "POST", headers: { "Content-Type": "application/json", "User-Agent": "e2e-" + names.indexOf(n) }, body: JSON.stringify({ name: n }) }))).key;
    await fetch(BASE + "/api/phase/windows", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: false, by: "host" }) });
    const open = async (n, width, height) => {
      const ctx = await browser.newContext({ viewport: { width, height }, userAgent: "e2e-" + names.indexOf(n) });
      const page = await ctx.newPage(), errors = [];
      page.on("pageerror", e => errors.push(String(e)));
      await page.goto(`${BASE}/hand?player=${encodeURIComponent(n)}&mute=1#key=${encodeURIComponent(K[n])}`);
      await page.waitForFunction(() => /cards in library/.test(document.getElementById("who").textContent) && document.querySelector(".tbs [title^='your life']"), null, { timeout: 15000 }); await sleep(2000);
      return { ctx, page, errors };
    };
    await run({ open, seat, st, ph, lifeOf, names, BASE, K });
  } finally { srv.kill(); await sleep(300); fs.rmSync(tmp, { recursive: true, force: true }); }
}
// fill a seat's side through the table's own by-hand moves: lands (some tapped), creatures, artifacts, tokens, counters, a graveyard and an exile
async function populate(t, n, many) {
  const ok = async (a, b) => { let r; for (let i = 0; i < 20; i++) { await sleep(110); r = await t.seat(n, a, b); if (r.code !== 429) break; await sleep(500); } if (r.code !== 200) throw new Error(`${a} ${n} ${JSON.stringify(b)}: ${r.code} ${r.error} ${r.said || ""}`); };
  for (let i = 0; i < many; i++) await ok("manual", { op: "move", ref: "library-top", to: "battlefield" });
  for (let i = 0; i < 4; i++) await ok("manual", { op: "move", ref: "library-top", to: "graveyard" });
  for (let i = 0; i < 3; i++) await ok("manual", { op: "move", ref: "library-top", to: "exile" });
  await ok("manual", { op: "token", name: "Tribble", power: 1, toughness: 1, n: 5 });
  const perms = (await t.st(n)).permanents;
  for (const p of perms.filter((_, i) => i % 3 === 0)) await ok("tap", { ref: "#" + p.id });
  for (const p of perms.filter(p => p.pt).slice(0, 2)) await ok("manual", { op: "counter", ref: "#" + p.id, n: 2 });
}
// every box on the mat, and what is wrong with where it is
function measure() {
  const cv = document.querySelector("#mat .canvas"); if (!cv) return { bad: ["no mat"], n: {} };
  const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; }, C = R(cv), W = C.r - C.l;
  const over = (a, b) => Math.min(a.r, b.r) - Math.max(a.l, b.l) > 1 && Math.min(a.b, b.b) - Math.max(a.t, b.t) > 1;
  const inside = (a, o) => a.l >= o.l - 1 && a.r <= o.r + 1 && a.t >= o.t - 1 && a.b <= o.b + 1;
  const bad = [], fixed = [], cards = [];
  const text = el => { const g = document.createRange(); g.selectNodeContents(el); return [...g.getClientRects()].filter(r => r.width > 0).map(r => ({ l: r.left, t: r.top, r: r.right, b: r.bottom })); };
  for (const e of cv.querySelectorAll(".who")) { const lines = text(e), box = { l: Math.min(...lines.map(r => r.l)), t: Math.min(...lines.map(r => r.t)), r: Math.max(...lines.map(r => r.r)), b: Math.max(...lines.map(r => r.b)) };
    fixed.push({ what: "name " + e.textContent.trim().slice(0, 24), box });
    if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) bad.push("clipped name: " + e.textContent); }
  for (const e of cv.querySelectorAll(".pile")) { const kind = e.classList.contains("gy") ? "graveyard" : e.classList.contains("ex") ? "exile" : "library", what = (e.dataset.pos || kind);
    const box = R(e); fixed.push({ what, box });
    for (const s of e.querySelectorAll("span, small")) if (s.offsetParent !== null && !s.classList.contains("nm")) for (const r of text(s)) if (!inside(r, box)) bad.push(`text spills out of ${what}: ${s.textContent}`);
    if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) bad.push("clipped pile " + what); }
  for (const e of cv.querySelectorAll(".zl")) { const l = R(e); fixed.push({ what: `label ${e.textContent} @${Math.round(l.l)}`, box: l });
    if (text(e).length > 1) bad.push("wrapped label: " + e.textContent); }
  fixed.push({ what: "Tidy up", box: R(cv.querySelector(".tidy")) });
  let z = 0;
  for (const e of cv.querySelectorAll(".mc")) { const st = e.closest(".lstack"), key = (st || e).dataset.pos;
    cards.push({ what: `${e.dataset.name || e.title} [${key}]`, key, seat: key.split(":")[0], box: R(e), z: (e.classList.contains("bl") ? 1e4 : 0) + (z++), line: e.classList.contains("bl") }); }
  const counts = {};
  for (const e of cv.querySelectorAll(".lstack .cnt")) fixed.push({ what: "count of " + e.parentElement.dataset.pos, box: R(e), badge: e.parentElement.dataset.pos });
  for (const f of fixed) { if (!inside(f.box, C)) bad.push("off the mat: " + f.what);
    for (const g of fixed) if (f !== g && f.what < g.what && over(f.box, g.box)) bad.push(`${f.what} overlaps ${g.what}`);
    for (const c of cards) if (f.badge !== c.key && over(f.box, c.box) && !(f.badge && f.badge.split(":")[0] === c.seat && Math.abs(f.box.t - c.box.t) < 0.5 * (c.box.b - c.box.t))) bad.push(`${f.what} overlaps ${c.what}`); }
  // …and the badge of a squeezed row's pile of lands still shows enough to be clicked
  for (const f of fixed.filter(f => f.badge)) { const own = cards.filter(c => c.key === f.badge), z = Math.max(...own.map(c => c.z)); let v = 0;
    for (let i = 0; i < 64; i++) { const x = f.box.l + (i % 8 + .5) * (f.box.r - f.box.l) / 8, y = f.box.t + (Math.floor(i / 8) + .5) * (f.box.b - f.box.t) / 8;
      if (!cards.some(o => o.key !== f.badge && o.z > z && x >= o.box.l && x <= o.box.r && y >= o.box.t && y <= o.box.b)) v++; }
    if (v < 8) bad.push(`${f.what} is covered`); }
  for (const [i, a] of cards.entries()) {
    counts[a.seat] = (counts[a.seat] || 0) + 1;
    if (!inside(a.box, C)) bad.push("off the mat: " + a.what);
    for (const b of cards.slice(i + 1)) { if (!over(a.box, b.box) || a.line || b.line) continue;
      if (a.seat !== b.seat) bad.push(`${a.what} overlaps another player's ${b.what}`);
      else if (a.key !== b.key && Math.abs((a.box.t + a.box.b) - (b.box.t + b.box.b)) / 2 > 0.4 * Math.max(a.box.b - a.box.t, b.box.b - b.box.t)
        && !(a.box.l - C.l > 0.78 * W && b.box.l - C.l > 0.78 * W)) bad.push(`${a.what} overlaps ${b.what} of another row`); }   // (my artifacts grid is a cascade)
  }
  // every card (a collapsed pile of lands: the pile) keeps a part that can be seen and clicked
  const seen = new Map();
  for (const a of cards) { let v = seen.get(a.key) || 0;
    for (let i = 0; i < 24; i++) for (let j = 0; j < 24; j++) { const x = a.box.l + (i + .5) * (a.box.r - a.box.l) / 24, y = a.box.t + (j + .5) * (a.box.b - a.box.t) / 24;
      if (!cards.some(o => o.key !== a.key && o.z > a.z && x >= o.box.l && x <= o.box.r && y >= o.box.t && y <= o.box.b)) v++; }
    seen.set(a.key, v); }
  for (const [k, v] of seen) if (v < 24) bad.push(`${k} is covered (${v} of 576 points show)`);
  if (document.scrollingElement.scrollWidth > document.scrollingElement.clientWidth + 1) bad.push("the page scrolls sideways");
  const chips = [...document.querySelectorAll("#gyrow button")].filter(b => b.offsetParent !== null).map(b => ({ what: b.textContent, box: R(b) }));
  const top = [...document.querySelectorAll(".tb a, .tb button")].filter(b => b.offsetParent !== null).map(b => ({ what: "top bar " + b.textContent.trim(), box: R(b) }));
  for (const list of [chips, top]) for (const [i, a] of list.entries()) {
    if (a.box.l < -1 || a.box.r > document.scrollingElement.getBoundingClientRect().right + 1) bad.push("off the page: " + a.what);
    for (const b of list.slice(i + 1)) if (over(a.box, b.box)) bad.push(`${a.what} overlaps ${b.what}`); }
  return { bad: [...new Set(bad)], n: counts, names: [...cv.querySelectorAll(".who")].map(e => e.textContent), piles: cv.querySelectorAll(".pile").length };
}
const SIZES = [["1280x720", 1280, 720, 1], ["1512x860", 1512, 860, 1], ["1920x1080", 1920, 1080, 1], ["obs-1920x1080-zoom1.5", 1920, 1080, 1.5], ["900x700", 900, 700, 1]];
const settle = async (page, zoom) => { await page.evaluate(z => { document.body.style.zoom = z === 1 ? "" : String(z); }, zoom); await sleep(3200);
  await page.evaluate(() => { matSig = ""; drawMat(); }); };
const shown = page => page.$$eval("#gyrow button", bs => bs.filter(b => b.offsetParent !== null).map(b => (b.dataset.gy ? "gy:" + b.dataset.gy : "ex:" + b.dataset.ex)).sort());
function report(m, label) { check(!m.bad.length, `${label}: nothing overlaps, is clipped or is hidden`, `${m.bad.length} problems: ` + m.bad.slice(0, 6).join(" | ")); }

(async () => {
  const browser = await chromium.launch();
  const LONG = ["Wilhelmina Alexandrovna Featherstonehaugh", "Bartholomew Montgomery-Vandersloot", "Konstantinopoulos the Extraordinarily Patient", "Maximiliana_Oberholzer_Quattlebaum"];
  try {
    for (const names of [LONG.slice(0, 3), ["Ava", ...LONG.slice(1, 4)]]) {
      await table(names, browser, async t => {
        const k = names.length, me = names[0];
        console.log(`${k} players`);
        for (const [i, n] of names.entries()) await populate(t, n, i === 1 ? 40 : 28);
        const w = await t.open(me, 1280, 720);
        for (const [label, width, height, zoom] of SIZES) {
          await w.page.setViewportSize({ width, height }); await settle(w.page, zoom);
          const m = await w.page.evaluate(measure);
          report(m, `${k} players, ${label}`);
          check(m.piles === 3 * k && m.names.length === k && names.every(n => m.names.some(x => x.includes(n) && x.includes("♥ 20"))) && names.every(n => m.n[n] > 5),
            `${k} players, ${label}: every player's whole name, life, three piles and cards are on the mat`, JSON.stringify([m.piles, m.names, m.n]));
          if (SHOTS) { await w.page.evaluate(() => document.querySelector("#mat .canvas").scrollIntoView({ block: "start" })); await sleep(200); await w.page.screenshot({ path: path.join(SHOTS, `${k}p-${label}.png`) });
            await w.page.locator("#mat .canvas").screenshot({ path: path.join(SHOTS, `${k}p-${label}-mat.png`), style: "#fanpanel,.tb,.tbs{visibility:hidden!important}" }); }
        }
        await w.page.setViewportSize({ width: 1512, height: 860 }); await settle(w.page, 1);
        check(JSON.stringify(await shown(w.page)) === JSON.stringify(["ex:" + me]), `${k} players: the mat has every pile, so only my own exile keeps a button`, await shown(w.page));
        for (const n of names) for (const [kind, word] of [["gy", "graveyard"], ["ex", "exile"]]) {
          let title = ""; try { await w.page.locator(`#mat .pile.${kind}[data-${kind}="${n}"]`).click({ timeout: 5000 }); title = (await w.page.locator("#matgy .box b").first().textContent()).trim(); await w.page.locator("#matgy [data-gyclose]").click(); }
          catch (e) { title = e.message.split("\n").slice(0, 8).join(" "); }
          check(title.startsWith(`${n}'s ${word} (`), `${k} players: ${n}'s ${word} opens from its pile`, title);
        }
        // one other player attacks another: the blocker stays in its own column, clear of the attacker (set and drawn in one go, between two polls)
        const fight = await w.page.evaluate(([a, d]) => {
          const board = n => B3.seats.find(s => s.name === n).permanents.filter(p => p.pt);
          const x = board(a)[0], y = board(d)[0], was = S.combat;
          S.combat = { attacks: [{ attacker: a, stage: "blocks", attackers: [{ ref: "#" + x.id, name: x.name, defender: d, answered: true, blocked: true, blockers: [{ id: y.id, name: y.name, seat: d }] }] }] }; matSig = ""; drawMat();
          const box = (s, i) => { const e = document.querySelector(`#mat .mc.bl[data-mc="${i}"][data-pos="${CSS.escape(s + ":" + i)}"]`); return e && e.getBoundingClientRect(); };
          const A = box(a, x.id), D = box(d, y.id); S.combat = was; matSig = "";
          return A && D ? { apart: A.right <= D.left + 1 || D.right <= A.left + 1 || A.bottom <= D.top + 1 || D.bottom <= A.top + 1, A: [A.x, A.y], D: [D.x, D.y] } : { missing: true };
        }, [names[1], names[2]]);
        check(fight.apart === true, `${k} players: two other players fighting: the blocker does not cover the attacker`, JSON.stringify(fight));
        check(!w.errors.length, "no page errors", w.errors.join(" | "));
      });
    }
  } catch (e) { check(false, "the run", e.stack); }
  finally { await browser.close(); }
  console.log(failed.length ? `\n${failed.length} FAILED` : "\nall passed"); process.exit(failed.length ? 1 : 0);
})();
