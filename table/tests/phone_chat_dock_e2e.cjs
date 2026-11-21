// 2026-11-20: the Log / Chat dock on a PHONE (hand.html at <=700px): a bar above the HUD with Log and Chat; each opens a bottom sheet. Log = the public game log,
// Chat = the table talk (the judge's replies arrive as chat by "Claude (host)") with a box + Send + "Call the judge" (prefills "@judge "). An unread badge on Chat
// (and a highlight for a host reply) while the sheet is closed. A wide screen keeps the old #log panel and draws no dock. Own server on a free port, seats TestA/TestB.
//   PW=~/Documents/server/workspace/clients/tests/node_modules/@playwright/test node table/tests/phone_chat_dock_e2e.cjs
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
    await post("/api/chat", { by: B, text: "hello before the page opened" }, seatH(B));
    const evs = async () => (await J(await fetch(`${BASE}/api/events?since=0`))).events || [];
    const chats = async () => (await evs()).filter(e => e.type === "chat");

    browser = await chromium.launch();
    const open = async (n, phone) => { const ctx = await browser.newContext(phone ? { viewport: { width: 390, height: 844 }, userAgent: "e2e-" + n, hasTouch: true, isMobile: true }
        : { viewport: { width: 1280, height: 900 }, userAgent: "e2e-" + n });
      const page = await ctx.newPage(); page.__errors = []; page.on("pageerror", e => page.__errors.push(String(e)));
      await page.goto(`${BASE}/hand?player=${n}#key=${encodeURIComponent(K[n])}`); await page.waitForSelector("#stepbar", { timeout: 15000 }); await sleep(2500); return page; };
    const vis = (p, sel) => p.evaluate(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== "none" && r.height > 0 && r.width > 0; }, sel);
    const rowsText = p => p.evaluate(() => [...document.querySelectorAll("#cblist .cb-row")].map(r => r.innerText.replace(/\s+/g, " ")));
    const geom = p => p.evaluate(() => { const r = id => { const e = document.getElementById(id); return e ? e.getBoundingClientRect() : null; };
      const bar = r("cbar"), hand = r("handpanel"), fp = r("fieldpanel");
      return { docW: document.documentElement.scrollWidth, vw: innerWidth, barL: bar && bar.left, barR: bar && bar.right, barBottom: bar && bar.bottom, vh: innerHeight,
        hud: parseInt(getComputedStyle(document.documentElement).getPropertyValue("--hud-h")) || 0 }; });

    const pa = await open(A, true), pb = await open(B, true), dk = await open(A, false);

    check(await vis(pa, "#cbar") && await vis(pa, '[data-cb="log"]') && await vis(pa, '[data-cb="chat"]'), "phone: the dock shows a Log and a Chat button", await geom(pa));
    const g0 = await geom(pa);
    check(g0.docW <= g0.vw && g0.barL >= 0 && g0.barR <= g0.vw + 0.5, "phone: nothing is wider than the screen; the dock fits", g0);
    check(g0.barBottom <= g0.vh - g0.hud + 1, "phone: the dock sits above the HUD row (not under it)", g0);
    check(!(await vis(pa, "#cbsheet")), "phone: the sheet starts closed");
    check(!(await vis(dk, "#cbar")) && await (await dk.evaluate(() => { const l = document.getElementById("log"); return !!l && l.parentElement.offsetHeight > 0 && getComputedStyle(l.parentElement).display !== "none"; })), "desktop (1280): no bottom dock, and the old #log panel is still there", { bar: await vis(dk, "#cbar"), log: await (await dk.evaluate(() => { const l = document.getElementById("log"); return !!l && l.parentElement.offsetHeight > 0 && getComputedStyle(l.parentElement).display !== "none"; })) });

    // Log: the latest events (the chat line, the turn start) in the sheet, newest at the bottom
    await pa.click('[data-cb="log"]'); await sleep(1200);
    check(await vis(pa, "#cbsheet"), "Log opens a sheet");
    const lt = await rowsText(pa);
    check(lt.length >= 2 && /hello before the page opened/.test(lt.join("\n")), "Log shows the latest events (incl. the earlier chat line)", lt);
    const ord = await pa.evaluate(() => { const l = document.getElementById("cblist"); return { atBottom: l.scrollHeight - l.scrollTop - l.clientHeight < 4, last: [...l.querySelectorAll(".cb-row")].pop().innerText }; });
    check(ord.atBottom, "Log is scrolled to the newest line at the bottom", ord);
    check(!(await vis(pa, "#cbinput")), "Log has no message box (that is the Chat sheet)");
    await pa.click("#cbsheet .cb-head button"); await sleep(300);
    check(!(await vis(pa, "#cbsheet")), "the Close button closes the sheet");
    await pa.click('[data-cb="log"]'); await sleep(300);
    await pa.mouse.click(195, 30); await sleep(300);              // the dimmed area above the sheet
    check(!(await vis(pa, "#cbsheet")), "a tap outside the sheet closes it");

    // Chat: send from the sheet; it arrives as a chat event by that seat
    await pa.click('[data-cb="chat"]'); await sleep(500);
    check(await vis(pa, "#cbinput") && await vis(pa, "#cbsend") && await vis(pa, "#cbjudge"), "Chat has the box, Send and Call the judge");
    await pa.click("#cbjudge");
    check((await pa.inputValue("#cbinput")) === "@judge ", "Call the judge prefills '@judge '", await pa.inputValue("#cbinput"));
    await pa.fill("#cbinput", "@judge my Mugato is stuck tapped"); await pa.click("#cbsend"); await sleep(1500);
    const mine = (await chats()).filter(e => /my Mugato is stuck tapped/.test(e.text));
    check(mine.length === 1 && mine[0].by === A && mine[0].text === "@judge my Mugato is stuck tapped", "the sent message arrives in /api/events as a chat by the player's seat, verbatim", mine);
    check((await rowsText(pa)).some(t => /TestA.*my Mugato is stuck tapped/.test(t)), "it shows in the sender's own Chat sheet", await rowsText(pa));
    check(await pa.evaluate(() => (document.getElementById("cbinput").value) === ""), "the box is cleared after sending");
    await pa.click("#cbsheet .cb-head button"); await sleep(300);

    // the other seat's phone: the message from TestA raises the badge there; the host reply highlights it
    const badge = p => p.evaluate(() => { const b = document.getElementById("cbbadge"); return { on: b.classList.contains("on"), n: b.textContent, hot: document.querySelector('[data-cb="chat"]').classList.contains("hot") }; });
    await sleep(2800);
    const b1 = await badge(pb);
    check(b1.on && b1.n === "1" && !b1.hot, "another seat's chat while the sheet is closed raises the unread badge (1, no highlight)", b1);
    check(!(await badge(pa)).on, "my own message never badges my own phone", await badge(pa));
    await post("/api/chat", { by: "Claude (host)", text: "Judge here: I untapped your Mugato." });
    await sleep(2800);
    const b2 = await badge(pb);
    check(b2.on && b2.n === "2" && b2.hot, "a reply from Claude (host) bumps the badge and highlights the Chat button", b2);
    check((await badge(pa)).hot, "the host reply highlights the asking seat's phone too");
    await pb.click('[data-cb="chat"]'); await sleep(600);
    const bt = await rowsText(pb);
    check(bt.some(t => /Claude \(host\).*I untapped your Mugato/.test(t)) && bt.some(t => /TestA.*stuck tapped/.test(t)), "the Chat sheet shows who said what, including the host's reply", bt);
    check(await pb.evaluate(() => !!document.querySelector("#cblist .cb-row.judge")), "the host's reply row is highlighted in the sheet");
    const b3 = await badge(pb);
    check(!b3.on && !b3.hot, "opening Chat clears the badge and the highlight", b3);
    // a message arriving while the sheet is open does not badge, and appears live
    await post("/api/chat", { by: A, text: "second one while open" }, seatH(A)); await sleep(2800);
    check((await rowsText(pb)).some(t => /second one while open/.test(t)) && !(await badge(pb)).on, "a message while the Chat sheet is open appears live without a badge");
    await pb.fill("#cbinput", "from B"); await pb.press("#cbinput", "Enter"); await sleep(1500);
    const fromB = (await chats()).filter(e => e.text === "from B");
    check(fromB.length === 1 && fromB[0].by === B, "Enter sends too, as the second seat (by = TestB)", fromB);
    const g1 = await geom(pb);
    check(g1.docW <= g1.vw, "phone: nothing is wider than the screen with the Chat sheet open", g1);
    check(pa.__errors.length + pb.__errors.length + dk.__errors.length === 0, "no page errors", [pa.__errors, pb.__errors, dk.__errors]);
  } catch (e) { check(false, "the test itself crashed", String(e && e.stack || e)); }
  finally { if (browser) await browser.close(); srv.kill("SIGTERM"); try { fs.rmSync(tmp, { recursive: true, force: true }); } catch {} }
  console.log(failed.length ? `\nFAILED ${failed.length}: ${failed.join("; ")}` : "\nall checks passed");
  process.exit(failed.length ? 1 : 0);
})();
