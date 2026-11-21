// 2026-11-16: the battle line on a PHONE. The mat (a wide screen) shows which blocker stands opposite which attacker; a phone has no mat, so
// the hand page puts the same pairs at the top of the page (#blpin): "attacker → blocked by X" / "unblocked" / "blocks are not in yet", for
// the attacking seat and for the defending one, from attackers declared until damage is dealt. A wide screen is unchanged: the mat, no list.
// A real server on a free port (never a live game's), temp folders, no card art, a headless browser of its own; seats TestA and TestB.
// TestA attacks with two creatures; TestB blocks ONE of them on its phone page (the other is unblocked) and holds a flash card it can pay for,
// so the window after blocks stays open and both pages can be looked at with blocks in.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/phone_battleline_e2e.cjs
const { chromium } = require(process.env.PW || "@playwright/test");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs"), os = require("os"), path = require("path"), net = require("net");
const TABLE = path.resolve(__dirname, "..");
const PY = process.env.PY || path.join(os.homedir(), ".venvs/table/bin/python");
const CARDS = process.env.TABLE_CARDS_JSON || [path.join(TABLE, ".cache/cards-trk.json"), path.join(os.homedir(), ".divinci/star-trek-mtg/cards.json")].find(f => fs.existsSync(f));
if (!CARDS) { console.log("SKIP: needs the Star Trek set's card data (TABLE_CARDS_JSON=<file>)"); process.exit(77); }
const LIVE = [8800, 8801, 8820, 8830, 8883];
let failed = [];
const check = (ok, n, d = "") => { console.log(`${ok ? "  ✓" : "  ✗"} ${n}${ok ? "" : " — " + String(typeof d === "string" ? d : JSON.stringify(d)).slice(0, 500)}`); if (!ok) failed.push(n); };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const freePort = () => new Promise(res => { const s = net.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(LIVE.includes(p) ? freePort() : p)); }); });
(async () => {
  const PORT = await freePort(), BASE = `http://127.0.0.1:${PORT}`, A = "TestA", B = "TestB";
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "phone-bl-"));
  const deckScript = `import json,os,sys
sys.path.insert(0, sys.argv[3])
import make_deck_json_shim as s
C={c['name']:c for c in s.load(sys.argv[2])}
P={'Island':20,'Plains':20,'Xindi Surveyors':4,'Starfleet Security':4,'Tal Shiar Operative':4,'Mugato':4,'Wesley Crusher, Starfleet Cadet':4}
json.dump({'name':'t','commander':None,'startingLife':20,'mainBoard':[{**C[n],'count':k} for n,k in P.items()]},open(sys.argv[1],'w'))`;
  execFileSync(PY, ["-c", deckScript, tmp + "/deck.json", CARDS, TABLE], { env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } });
  const srv = spawn(PY, [path.join(TABLE, "server.py"), "--any-card", "--port", PORT, "--brain", "external", "--token-file", tmp + "/token", "--fair-seed", "off", "--seed", "3",
    "--ai", `${A}|`, "--ai-deck", tmp + "/deck.json", "--ai", `${B}|`, "--ai-deck", tmp + "/deck.json", "--pilot", A, "--pilot", B, "--order", `${A},${B}`, "--seat-rate", "0"],
    { cwd: path.dirname(TABLE), env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1", TABLE_NO_VOICE: "1", TABLE_HIGHROLL: "first", TABLE_CHECKIN: "off", STRICT_SEATS: "1", HF_HUB_OFFLINE: "1", ROUTER: "code",
      REPLIES: "template", NO_GEMMA: "1", SKIP_OLLAMA: "1", TABLE_RESEARCH_DIR: tmp + "/r", TABLE_SAVES_DIR: tmp + "/s", TABLE_CARDS_JSON: CARDS, TABLE_ART_DIR: tmp + "/no-art", TYPESAFE_API_KEY: "" },
      stdio: ["ignore", fs.openSync(tmp + "/log", "w"), fs.openSync(tmp + "/log", "a")] });
  let browser;
  const J = async r => { const t = await r.text(); try { return JSON.parse(t); } catch { return { error: t.slice(0, 200) }; } };
  let token = "", K = {};
  const post = (url, body, hdr = {}) => fetch(BASE + url, { method: "POST", headers: { "Content-Type": "application/json", ...hdr }, body: JSON.stringify(body) });
  const host = async (a, b) => J(await post(`/api/brain/${a}`, b, { "X-Brain-Token": token }));
  const seatH = n => ({ "X-Seat-Key": K[n], "User-Agent": "e2e-" + n });
  // a seat's action; when the table is waiting on the others to pass first, they pass (as people would) and it is tried again
  const seat = async (n, a, b = {}) => { for (let i = 0; i < 40; i++) { const r = await post(`/api/brain/${a}`, { seat: n, ...b }, seatH(n)), d = await J(r);
    if (r.status === 409 && /waiting on passes/.test(d.error || "") && !/blocks are in/.test(d.error || "")) { const p = await ph();
      for (const w of String(d.waiting || "").split(", ")) if (K[w] && w !== n) await post("/api/brain/pass", { seat: w, player: p.player, step: p.step }, seatH(w));
      await sleep(250); continue; } return { code: r.status, ...d }; } };
  const st = async n => J(await fetch(`${BASE}/api/brain/state?seat=${n}`, { headers: seatH(n) }));
  const ph = async () => J(await fetch(`${BASE}/api/phase`));
  const onto = async (n, name) => { await host("search", { seat: n, name }); await host("put", { seat: n, name, quiet: true }); return (await st(n)).permanents.filter(p => p.name === name).pop().id; };
  const emptyHands = async () => { for (const n of [A, B]) for (const h of (await st(n)).hand || []) await host("discard", { seat: n, name: h.name, quiet: true }); };
  const untilMain = async who => { for (let i = 0; i < 120; i++) { const p = await ph(); if (p.player === who && p.begun && p.step === "main 1") return true; const nx = (p.passes || {}).next;
    if (K[nx]) await post("/api/brain/pass", { seat: nx, player: p.player, step: p.step }, seatH(nx));
    await sleep(250); } return false; };
  const turnTo = async who => { const p = await ph(); if (p.player && p.begun) await post("/api/brain/end", { seat: p.player, text: "over" }, seatH(p.player)); await untilMain(who); await emptyHands(); };
  try {
    for (let i = 0; i < 120; i++) { try { if ((await fetch(BASE + "/api/phase")).ok) break; } catch {} await sleep(500); }
    token = fs.readFileSync(tmp + "/token", "utf8").trim();
    for (const n of [A, B]) K[n] = (await J(await post("/api/seat/claim", { name: n }, { "User-Agent": "e2e-" + n }))).key;
    await post("/api/phase/windows", { on: false, by: "host" });
    await post("/api/phase/next", { by: A, key: K[A] }, { "X-Seat-Key": K[A] });
    await untilMain(A); await emptyHands();
    const xs = await onto(A, "Xindi Surveyors"), ss = await onto(A, "Starfleet Security");
    const op = await onto(B, "Tal Shiar Operative");
    for (let i = 0; i < 4; i++) await onto(B, "Island");
    await turnTo(B); await turnTo(A);                        // past summoning sickness
    await host("search", { seat: B, name: "Wesley Crusher, Starfleet Cadet" });     // TestB holds a flash card and four Islands: the window after blocks is open
    check((await ph()).player === A, "(set-up: TestA's main phase, two ready attackers; TestB has a Tal Shiar Operative)", await ph());

    browser = await chromium.launch();
    const open = async (n, phone) => { const ctx = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, userAgent: "e2e-" + n, hasTouch: true, isMobile: true }
        : { viewport: { width: 1280, height: 900 }, userAgent: "e2e-" + n });
      const page = await ctx.newPage(); page.__errors = []; page.on("pageerror", e => page.__errors.push(String(e)));
      await page.goto(`${BASE}/hand?player=${n}#key=${encodeURIComponent(K[n])}`); await page.waitForSelector("#stepbar", { timeout: 15000 }); await sleep(1500); return page; };
    const reload = async p => { await p.evaluate(async () => { if (window.load) await load(); if (window.refreshPhase) await refreshPhase(); if (typeof matSig !== "undefined") matSig = ""; if (window.draw) draw(); }).catch(() => {}); await sleep(900); };
    // what the phone's list says: its rows, each attacker's state and blockers, and whether it is on screen near the top
    const pin = p => p.evaluate(() => { const el = document.getElementById("blpin"); if (!el) return { exists: false, shown: false, rows: [], text: "" };
      const r = el.getBoundingClientRect(), fp = document.getElementById("fieldpanel"), hp = document.getElementById("handpanel");
      return { exists: true, shown: el.offsetParent !== null && r.height > 0, text: el.innerText, heads: [...el.querySelectorAll(".bph")].map(h => h.textContent),
        aboveHand: !hp || r.bottom <= hp.getBoundingClientRect().top + 1, aboveField: !fp || r.bottom <= fp.getBoundingClientRect().top + 1,
        rows: [...el.querySelectorAll("[data-bp-atk]")].map(x => ({ id: +x.dataset.bpAtk, state: x.dataset.bpState, blk: [...x.querySelectorAll("[data-bp-blk]")].map(b => +b.dataset.bpBlk), text: x.innerText.replace(/\s+/g, " ") })),
        docW: document.documentElement.scrollWidth, vw: innerWidth }; });
    const row = (v, id) => v.rows.find(r => r.id === id) || {};
    const desk = p => p.evaluate(() => ({ pinShown: (() => { const el = document.getElementById("blpin"); return !!el && el.offsetParent !== null && el.getBoundingClientRect().height > 0; })(),
      mat: !!document.querySelector("#mat .canvas"), badges: [...document.querySelectorAll("#mat .blb")].map(b => b.textContent),
      onLine: [...document.querySelectorAll("#mat .mc[data-bl]")].map(m => [+m.dataset.mc, m.dataset.bl, m.className.match(/bl-(\w+)/) ? m.className.match(/bl-(\w+)/)[1] : ""]) }));

    const pa = await open(A, true), pb = await open(B, true), da = await open(A, false), db = await open(B, false);
    const v0 = await pin(pa);
    check(v0.exists && !v0.shown && v0.rows.length === 0, "no combat yet: the phone shows no battle-line list", v0);

    console.log("TestA attacks TestB with two creatures");
    const ra = await seat(A, "attack", { assign: { ["#" + xs]: B, ["#" + ss]: B } });
    await sleep(600);
    const c0 = (await ph()).combat || {};
    check(((c0.attacks || [])[0] || {}).stage === "blocks", "the declaration is in: the table waits for TestB's blocks", [ra, c0, (await ph()).step]);
    for (const p of [pa, pb]) await reload(p);
    let va = await pin(pa), vb = await pin(pb);
    check(va.shown && va.rows.length === 2 && va.rows.every(r => r.state === "waiting") && va.heads.join() === "⚔ Your attack" && /blocks are not in yet/.test(va.text),
      "attacker's phone, before blocks: 'Your attack', both attackers listed, each 'blocks are not in yet'", va);
    check(vb.shown && vb.rows.length === 2 && vb.heads.join() === "⚔ TestA attacks" && row(vb, xs).text.includes("→ you") && vb.rows.every(r => r.state === "waiting"),
      "defender's phone, before blocks: 'TestA attacks', each attacker '→ you', blocks not in yet", vb);
    check(va.aboveHand && va.aboveField && vb.aboveHand && vb.aboveField, "the list is at the top of the page: above the Hand and the Battlefield panels", { a: [va.aboveHand, va.aboveField], b: [vb.aboveHand, vb.aboveField] });

    console.log("TestB blocks Xindi Surveyors with the Operative, on its phone page; Starfleet Security is unblocked");
    await pb.click(`#blockpanel [data-blkm="${op}"][data-batk="#${xs}"]`); await sleep(300);
    await pb.click("#blockpanel [data-blkgo]"); await sleep(1500);
    const c1 = (await ph()).combat || {};
    check((await ph()).step === "declare blockers" && (c1.attacks || [])[0] && c1.attacks[0].stage === "window", "blocks are in; TestB can still cast Wesley: the window before damage is open", c1);
    for (const p of [pa, pb, da, db]) await reload(p);
    va = await pin(pa); vb = await pin(pb);
    check(row(va, xs).state === "blocked" && row(va, xs).blk.join() === String(op) && /Xindi Surveyors.*blocked by ⛨ Tal Shiar Operative/.test(row(va, xs).text),
      "attacker's phone: 'Xindi Surveyors → TestB, blocked by ⛨ Tal Shiar Operative'", row(va, xs));
    check(row(va, ss).state === "unblocked" && /Starfleet Security.*unblocked/.test(row(va, ss).text) && !row(va, ss).blk.length,
      "attacker's phone: 'Starfleet Security → TestB, unblocked'", row(va, ss));
    check(row(vb, xs).state === "blocked" && row(vb, xs).blk.join() === String(op) && /Tal Shiar Operative.*\(yours\)/.test(row(vb, xs).text) && /→ you/.test(row(vb, xs).text),
      "defender's phone: 'Xindi Surveyors → you, blocked by ⛨ Tal Shiar Operative (yours)'", row(vb, xs));
    check(row(vb, ss).state === "unblocked" && /Starfleet Security.*→ you.*unblocked/.test(row(vb, ss).text), "defender's phone: 'Starfleet Security → you, unblocked'", row(vb, ss));
    check(va.docW <= va.vw && vb.docW <= vb.vw, "nothing on the phone runs past the screen's width", [va.docW, va.vw, vb.docW, vb.vw]);

    console.log("the desktop (1280): unchanged: the mat shows the line, no list at the top");
    const ka = await desk(da), kb = await desk(db);
    check(ka.mat && kb.mat && !ka.pinShown && !kb.pinShown, "desktop, both seats: the mat is drawn and the phone list is not shown", { ka, kb });
    const lineA = Object.fromEntries(ka.onLine.map(([id, role, cls]) => [id, [role, cls]])), lineB = Object.fromEntries(kb.onLine.map(([id, role, cls]) => [id, [role, cls]]));
    check((lineA[xs] || []).join() === "attacker,blkd" && (lineA[ss] || []).join() === "attacker,unb" && (lineA[op] || []).join() === "blocker,blk",
      "desktop, attacker's mat: Xindi Surveyors on the line blocked, Starfleet Security unblocked, the Operative on the line as its blocker", ka.onLine);
    check((lineB[xs] || []).join() === "attacker,blkd" && (lineB[ss] || []).join() === "attacker,unb" && (lineB[op] || []).join() === "blocker,blk",
      "desktop, defender's mat: the same pairs", kb.onLine);
    check(ka.badges.some(b => /unblocked/.test(b)) && ka.badges.some(b => /^⛨ Xindi Surveyor/.test(b)), "desktop: the mat's badges still say 'unblocked' and '⛨ Xindi Surveyor…'", ka.badges);

    console.log("damage is dealt: the list is gone");
    await pb.click(".u-bar .u-pass").catch(async () => { const p = await ph(); await post("/api/brain/pass", { seat: B, player: p.player, step: p.step }, seatH(B)); });
    await sleep(1800);
    check((await ph()).step === "combat damage", "TestB passes: the damage step", (await ph()).step);
    for (const p of [pa, pb]) await reload(p);
    const ea = await pin(pa), eb = await pin(pb);
    check(!ea.shown && !eb.shown && !ea.rows.length && !eb.rows.length, "after damage: no battle-line list on either phone", { ea, eb });
    const errs = [pa, pb, da, db].flatMap(p => p.__errors);
    check(!errs.length, "no page errors on any of the four pages", errs);
  } catch (e) { check(false, "the run finished", e && e.stack || String(e)); }
  finally { if (browser) await browser.close().catch(() => {}); srv.kill("SIGTERM"); }
  console.log(failed.length ? `\n${failed.length} FAILED: ${failed.join("; ")}` : "\nall passed");
  process.exit(failed.length ? 1 : 0);
})();
