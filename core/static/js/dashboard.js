(function () {
  const $ = (s) => document.querySelector(s);
  async function demo(btn) { btn.disabled = true; btn.textContent = "Loading…"; try { await ci.post("/app/api/demo"); location.href = "/app/contracts/"; } catch (e) { ci.toast(e.message, "bad"); btn.disabled = false; btn.textContent = "Load demo contracts"; } }
  document.querySelectorAll("#demo-btn").forEach((b) => b.addEventListener("click", () => demo(b)));
  const raw = $("#dash-data"); if (!raw) return; const d = JSON.parse(raw.textContent);
  const COL = { critical: "#e2735a", high: "#e8a838", medium: "#dcb865", low: "#8a7a5c", info: "#4a4032" };
  // donut
  const sev = ["critical", "high", "medium", "low", "info"].map((k) => [k, d.severity[k] || 0]); const tot = sev.reduce((a, b) => a + b[1], 0); const r = 42, c = 2 * Math.PI * r; let off = 0;
  const arcs = sev.filter((s) => s[1]).map(([k, v]) => { const len = (v / tot) * c; const e = `<circle cx="50" cy="50" r="${r}" fill="none" stroke="${COL[k]}" stroke-width="9" stroke-dasharray="${Math.max(len - 1, 0)} ${c}" stroke-dashoffset="${-off}" transform="rotate(-90 50 50)"/>`; off += len; return e; }).join("");
  $("#donut").innerHTML = `<svg viewBox="0 0 100 100" width="150" height="150" role="img" aria-label="Findings by severity"><circle cx="50" cy="50" r="${r}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="9"/>${arcs}<text x="50" y="53" text-anchor="middle" fill="#ecdcb8" font-size="17" font-family="Playfair Display Variable">${tot}</text><text x="50" y="64" text-anchor="middle" fill="#a79c86" font-size="5.5" letter-spacing=".6">FINDINGS</text></svg>
    <ul class="space-y-1.5 text-sm">${sev.map(([k, v]) => `<li class="flex items-center gap-2"><span class="h-2.5 w-2.5 rounded-sm" style="background:${COL[k]}"></span><span class="capitalize text-mute">${k}</span><span class="ml-auto pl-4 text-pale">${v}</span></li>`).join("")}</ul>`;
  // categories
  const mx = Math.max(1, ...d.categories.map((x) => x.value));
  $("#cats").innerHTML = d.categories.length ? d.categories.map((x) => `<div><div class="mb-1 flex justify-between text-xs"><span class="text-pale">${ci.esc(x.name)}</span><span class="text-mute">${x.value}</span></div><div class="h-2 rounded-full bg-white/10"><div class="h-2 rounded-full bg-gradient-to-r from-gold to-glow" style="width:${(x.value / mx) * 100}%"></div></div></div>`).join("") : '<p class="text-sm text-mute">No findings yet.</p>';
  // spark
  const v = d.activity.map((x) => x.n), m2 = Math.max(1, ...v), n = Math.max(v.length - 1, 1); const pts = v.map((y, i) => [(i / n) * 100, 30 - (y / m2) * 26]); const path = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  $("#spark").innerHTML = v.length ? `<svg viewBox="0 0 100 32" preserveAspectRatio="none" class="h-20 w-full" aria-hidden="true"><path d="${path} L100,32 L0,32Z" fill="rgba(255,207,107,.16)"/><path d="${path}" fill="none" stroke="#ffcf6b" stroke-width="1" vector-effect="non-scaling-stroke"/></svg>` : '<p class="text-sm text-mute">No activity yet.</p>';
})();
