(function () {
  document.querySelectorAll("[data-obl]").forEach((b) => b.addEventListener("click", async () => { try { await ci.post(`/app/api/obligation/${b.dataset.obl}`, { status: b.dataset.to }); location.reload(); } catch (e) { ci.toast(e.message, "bad"); } }));
  const raw = document.getElementById("obl-data"); if (!raw) return; const data = JSON.parse(raw.textContent).filter((o) => o.due_date).sort((a, b) => a.due_date.localeCompare(b.due_date));
  const tl = document.getElementById("timeline"), cal = document.getElementById("calendar"); const today = new Date().toISOString().slice(0, 10);
  const col = (o) => (o.status === "done" ? "#9bbf7f" : o.overdue ? "#e2735a" : "#ffcf6b");
  if (tl) {
    if (!data.length) { tl.innerHTML = '<p class="p-8 text-center text-mute">No dated obligations.</p>'; return; }
    const t0 = new Date(data[0].due_date).getTime() - 15 * 864e5, t1 = new Date(data[data.length - 1].due_date).getTime() + 15 * 864e5, W = Math.max(900, data.length * 150), x = (d) => 40 + ((new Date(d).getTime() - t0) / (t1 - t0)) * (W - 80);
    const ticks = []; for (let t = new Date(t0); t < t1; t = new Date(t.getFullYear(), t.getMonth() + 1, 1)) ticks.push(t.toISOString().slice(0, 10));
    tl.innerHTML = `<svg viewBox="0 0 ${W} 300" style="min-width:${W}px" class="w-full" role="img" aria-label="Obligation timeline"><line x1="30" x2="${W - 30}" y1="150" y2="150" stroke="rgba(236,220,184,.3)"/>
      ${ticks.map((t) => `<g><line x1="${x(t)}" x2="${x(t)}" y1="144" y2="156" stroke="rgba(236,220,184,.4)"/><text x="${x(t)}" y="178" fill="#a79c86" font-size="10" text-anchor="middle">${new Date(t).toLocaleDateString(undefined, { month: "short", year: "2-digit" })}</text></g>`).join("")}
      <line x1="${x(today)}" x2="${x(today)}" y1="40" y2="260" stroke="#ffcf6b" stroke-dasharray="4 4" opacity=".6"/><text x="${x(today)}" y="32" fill="#ffcf6b" font-size="10" text-anchor="middle">today</text>
      ${data.map((o, i) => { const up = i % 2 === 0, y = up ? 80 : 220; return `<g><line x1="${x(o.due_date)}" x2="${x(o.due_date)}" y1="150" y2="${y}" stroke="${col(o)}" opacity=".6"/><circle cx="${x(o.due_date)}" cy="150" r="5" fill="${col(o)}" style="filter:drop-shadow(0 0 6px ${col(o)})"/><text x="${x(o.due_date)}" y="${y + (up ? -8 : 16)}" fill="#ecdcb8" font-size="11" text-anchor="middle">${ci.esc(o.kind)}</text><text x="${x(o.due_date)}" y="${y + (up ? -22 : 30)}" fill="#a79c86" font-size="10" text-anchor="middle">${o.due_date}</text></g>`; }).join("")}</svg>`;
  }
  if (cal) {
    let m = new Date(); m = new Date(m.getFullYear(), m.getMonth(), 1);
    const draw = () => { const y = m.getFullYear(), mo = m.getMonth(), first = new Date(y, mo, 1).getDay(), days = new Date(y, mo + 1, 0).getDate(); let cells = "";
      for (let i = 0; i < (first + 6) % 7; i++) cells += "<div></div>";
      for (let d = 1; d <= days; d++) { const iso = `${y}-${String(mo + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`, items = data.filter((o) => o.due_date === iso); cells += `<div class="min-h-[72px] rounded-lg border ${iso === today ? "border-glow" : "border-white/10"} bg-black/20 p-1.5 text-xs"><span class="text-mute">${d}</span>${items.map((o) => `<p class="mt-1 truncate rounded px-1 text-[10px]" style="background:${col(o)}22;color:${col(o)}" title="${ci.esc(o.title)}">${ci.esc(o.kind)}</p>`).join("")}</div>`; }
      cal.innerHTML = `<div class="mb-4 flex items-center justify-between"><button class="btn-line btn-sm" id="pm" aria-label="Previous month">‹</button><h2 class="text-xl text-pale">${m.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</h2><button class="btn-line btn-sm" id="nm" aria-label="Next month">›</button></div><div class="grid grid-cols-7 gap-1.5 text-center text-[10px] uppercase tracking-wider text-mute">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<div>${d}</div>`).join("")}</div><div class="mt-1.5 grid grid-cols-7 gap-1.5">${cells}</div>`;
      document.getElementById("pm").onclick = () => { m = new Date(y, mo - 1, 1); draw(); }; document.getElementById("nm").onclick = () => { m = new Date(y, mo + 1, 1); draw(); }; };
    draw();
  }
})();
