// Damage-assignment order for an attacker made of REAL cards (C.R. 510.1c): when more than one creature blocks it and the order can change
// something, the table asks the attacking player here, one blocker at a time (the last one is what is left). The question is in /api/phase
// (`damage_orders`); with no answer the table takes its own order after a while, so the game never waits for good.
//   <script src="/assets/damageorder.js" defer></script>
(() => {
  if (window.__damageOrder) return; window.__damageOrder = true;
  const esc = t => String(t ?? "").replace(/[<>&"']/g, c => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" }[c]));
  const sheet = document.createElement("div");
  sheet.id = "damageOrder";
  sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-label", "Damage order");
  sheet.style.cssText = "position:fixed;left:50%;transform:translateX(-50%);bottom:calc(var(--hud-h,0px) + 8px);z-index:10000;display:none;box-sizing:border-box;" +
    "width:min(520px,calc(100vw - 16px));max-height:calc(100vh - var(--hud-h,0px) - var(--tb-h,0px) - 16px);overflow:auto;background:#14161b;color:#eee;border:2px solid #f5b642;border-radius:14px;" +
    "padding:12px 14px;box-shadow:0 10px 40px rgba(0,0,0,.6);font:15px/1.4 system-ui,-apple-system,sans-serif";
  document.body.appendChild(sheet);
  let shown = "", ask = null, error = "", busy = false;
  // this device's player: its claimed seat, else the page's ?player=. A shared board with neither asks whoever is attacking.
  const who = () => {
    const seat = (window.TableSeat && window.TableSeat.name()) || new URLSearchParams(location.search).get("player") || "";
    return seat === "watcher" ? "-" : seat;
  };
  function draw() {
    if (!ask) { sheet.style.display = "none"; shown = ""; return; }
    const sig = JSON.stringify([ask.id, ask.picked, ask.blockers, ask.power, error, busy]);
    if (sig !== shown) {
      shown = sig;
      const byId = Object.fromEntries(ask.blockers.map(b => [b.id, b]));
      const left = ask.blockers.filter(b => !ask.picked.includes(b.id));
      const label = b => `${esc(b.name)} <span style="opacity:.75">${esc(b.pt)}${b.damage ? ` · ${esc(b.damage)} damage` : ""}</span>`;
      sheet.innerHTML = `<b style="font-size:17px">⚔ ${esc(ask.by)}: damage order</b>
        <div style="margin:4px 0 8px">${esc(ask.attacker)} deals <b>${esc(ask.power)}</b> and is blocked by ${ask.blockers.length}.
          Each blocker gets lethal damage before the next gets any${ask.trample ? "; with trample the rest reaches " + esc(ask.defender) : ""}.</div>
        ${ask.picked.map((id, i) => `<div style="padding:4px 0">${i + 1}. ${label(byId[id])}</div>`).join("")}
        <div style="opacity:.85;margin-top:4px">Tap who is damaged <b>${ask.picked.length ? "next" : "first"}</b>:</div>
        ${left.map(b => `<button type="button" data-pick="${esc(b.id)}" ${busy ? "disabled" : ""} style="display:block;width:100%;min-height:48px;margin-top:8px;padding:10px 12px;` +
          `text-align:left;border-radius:10px;border:1px solid #6b5a2a;background:#2a2e37;color:#eee;font:600 16px system-ui;cursor:pointer">${label(b)}</button>`).join("")}
        <div data-msg style="color:#ffb3b3;margin-top:6px">${esc(error)}</div>
        <div style="opacity:.65;font-size:13px;margin-top:4px">No answer in <span data-secs></span> s: the table takes lethal damage first.</div>`;
    }
    sheet.querySelector("[data-secs]").textContent = ask.seconds_left;
    sheet.style.display = "block";
  }
  async function poll() {
    try {
      const p = await (await fetch("/api/phase", { cache: "no-store" })).json();
      const me = who(), shared = !me && location.pathname === "/board";
      const next = (p.damage_orders || []).find(o => shared || o.by === me) || null;
      if (!next || !ask || next.id !== ask.id || next.picked.length !== ask.picked.length) error = "";
      ask = next; draw();
    } catch {}                                             // (offline for a moment: keep what is shown)
  }
  sheet.addEventListener("click", async ev => {
    const b = ev.target.closest("[data-pick]");
    if (!b || !ask || busy) return;
    busy = true; draw();
    let message = "";
    try {
      const r = await fetch("/api/damage-order", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ by: ask.by, id: ask.id, pick: +b.dataset.pick }) });
      if (!r.ok) { const d = await r.json().catch(() => ({})); message = d.error || "That didn't go through: try again."; }
    } catch { message = "No connection to the table: try again."; }
    await poll();
    busy = false; error = message; draw();
  });
  poll(); setInterval(poll, 1500);
})();
