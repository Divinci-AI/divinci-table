// Sideboarding between games, in a real browser at phone size (390x844). A scratch draft server (e2e_serve.py: a finished draft, its own LIVE
// folder, a free loopback port) and a simulated finished game: the host route says Michael's game is over.
//   DRAFT_CARDS_JSON=~/.divinci/star-trek-mtg/cards.json PW=/Users/michael/Documents/server/workspace/clients/tests/node_modules/@playwright/test \
//     node draft/test_sideboard_e2e.cjs
// Never touches ports 8800, 8801, 8820, 8830, 8883 (the draft server binds port 0) and never reads the real live/ folder.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const { chromium } = require(process.env.PW || "@playwright/test");

const results = [];
const check = (ok, what) => { results.push(!!ok); console.log((ok ? "  PASS " : "  FAIL ") + what); };
const MLINK = "http://127.0.0.1:18899/me?player=Michael#key=SCRATCH-KEY-1";
const SLINK = "http://127.0.0.1:18898/me?player=Sam#key=SCRATCH-KEY-2";

(async () => {
  const live = fs.mkdtempSync(path.join(os.tmpdir(), "sb-e2e-"));
  const srv = spawn("python3", [path.join(__dirname, "e2e_serve.py"), live], { stdio: ["ignore", "pipe", "inherit"], env: process.env });
  const info = await new Promise((res, rej) => {
    let buf = "";
    srv.stdout.on("data", d => { buf += d; const l = buf.split("\n")[0]; if (buf.includes("\n")) res(JSON.parse(l)); });
    srv.on("exit", c => rej(new Error("server exited " + c)));
  });
  const BASE = `http://127.0.0.1:${info.port}`;
  const host = (p, body) => fetch(BASE + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(r => r.json());
  const get = p => fetch(BASE + p).then(r => r.json());
  const browser = await chromium.launch({ headless: true });
  try {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(`${BASE}/?k=${info.tokens.Michael}`);
    await page.waitForSelector("body.done #ed #edbar");
    await host("/api/match/publish", { links: { Michael: MLINK, Sam: SLINK }, note: "Your match is ready. Press Join the match." });
    await page.waitForSelector("#rdyb.join", { timeout: 8000 });
    check(!(await page.isVisible("#sbbar")), "game 1 is on: no sideboard banner, and the Join the match button shows");

    await page.evaluate(() => scrollTo(0, 700));                                     // reading the deck, far down the page, when the game ends
    // the table says Michael's game is over
    check((await host("/api/match/game-over", { player: "Michael", game: "e2e-game-1", winner: "Sam" })).new === true, "the host reports Michael's game 1 over");
    await page.waitForSelector("#sbbar", { state: "visible", timeout: 8000 });
    const banner = await page.innerText("#sbbar");
    check(/Game 1 is over: Sam won\. Sideboard, then press Ready\./.test(banner), "banner: \"Game 1 is over: Sam won. Sideboard, then press Ready.\"");
    check(/No changes since game 1 yet/.test(banner), "…and says nothing has changed yet");
    check(!(await page.isVisible("#rdyb.join")), "the old table's Join the match button is gone while sideboarding");
    check((await page.innerText("#rdyb")).trim() === "Ready for game 2", "the ready button says \"Ready for game 2\"");
    const geo = await page.evaluate(() => {
      const r = document.querySelector("#rdyb").getBoundingClientRect(), b = document.querySelector("#sbbar").getBoundingClientRect();
      const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return { sw: document.documentElement.scrollWidth, iw: innerWidth, rl: r.left, rr: r.right, rb: r.bottom, ih: innerHeight, bl: b.left, br: b.right, covered: !(top && (top.id === "rdyb" || top.closest("#rdyb"))) };
    });
    check(geo.sw <= geo.iw, `no sideways scroll at 390 px wide (scrollWidth ${geo.sw})`);
    check(geo.rl >= 0 && geo.rr <= geo.iw && geo.rb <= geo.ih && !geo.covered, "the Ready button is inside the phone screen and nothing covers it");
    check(geo.bl >= 0 && geo.br <= geo.iw, "the banner fits the phone width");
    check((await page.evaluate(() => scrollY)) === 0, "the page is scrolled to the top so the banner is seen");

    if (process.env.SB_SHOT) await page.screenshot({ path: process.env.SB_SHOT });   // (optional, for a human to look at: written wherever asked, never into the repo)
    // sideboard: +2 Forest, and one spell out
    await page.tap('[data-act="badd"][data-b="Forest"]'); await page.tap('[data-act="badd"][data-b="Forest"]');
    const outName = await page.evaluate(() => document.querySelector("#ed .er.in .nm").firstChild.textContent.trim());
    await page.tap("#ed .er.in .pm[data-act='sub']");
    await page.waitForFunction(() => /saved/.test(document.getElementById("sv").textContent));
    await page.waitForTimeout(600);
    await page.waitForFunction(() => /saved ✓/.test(document.getElementById("sv").textContent));
    const diff = await page.innerText("#sbbar .sbd");
    check(/\+2 Forest/.test(diff) && new RegExp("−1 " + outName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).test(diff), `the changes line shows "+2 Forest" and "−1 ${outName}": ${diff}`);
    const txt = fs.readFileSync(path.join(live, "deck-michael.txt"), "utf8").split("\n").filter(Boolean);
    const total = txt.reduce((a, l) => a + parseInt(l, 10), 0);
    check(total === 41, `the deck file the launcher reads already holds the new deck (${total} cards)`);
    check(/^(\d+) Forest$/m.test(txt.join("\n")), "…with the Forest swap in it");
    await page.tap('#sbbar [data-jump="sbpool"]');
    check((await page.evaluate(() => document.getElementById("sbpool").getBoundingClientRect().top)) < 200, "\"My pool\" scrolls the pool to the top of the screen");

    // ready for game 2
    await page.tap("#rdyb");
    await page.waitForSelector('[data-rdy="ready-yes"]');
    check(/Ready for game 2 with 41 cards\?/.test(await page.innerText("#rdymsg")), "the confirm step stays: \"Ready for game 2 with 41 cards?\"");
    await page.tap('[data-rdy="ready-yes"]');
    await page.waitForFunction(() => /Ready for game 2 ✓/.test(document.getElementById("rdymsg").textContent));
    const st = await get("/api/ready/state");
    check(st.players.Michael.ready === true && st.players.Sam.ready === false, "the server has Michael ready for game 2 (and nobody else)");
    await page.tap('[data-rdy="unready"]');
    await page.waitForFunction(() => document.getElementById("rdyb"));
    check((await get("/api/ready/state")).players.Michael.ready === false, "Unready works");

    // Sam's own page knows nothing of it
    const sam = await get(`/api/match?k=${info.tokens.Sam}`);
    check(sam.sideboard.open === false && !JSON.stringify(sam).includes("played"), "Sam's page is not in a sideboard and carries none of Michael's deck");

    // the launcher starts game 2: its fresh link closes the sideboard
    await host("/api/match/publish", { links: { Michael: MLINK.replace("KEY-1", "KEY-3"), Sam: SLINK }, note: "Your match is ready. Press Join the match." });
    await page.waitForSelector("#rdyb.join", { timeout: 8000 });
    check(!(await page.isVisible("#sbbar")), "game 2's link closes the sideboard and Join the match is back");
    check(errors.length === 0, "no page errors" + (errors.length ? ": " + errors[0] : ""));
  } finally {
    await browser.close();
    srv.kill();
    fs.rmSync(live, { recursive: true, force: true });
  }
  const bad = results.filter(x => !x).length;
  console.log(`\n${results.length - bad} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
