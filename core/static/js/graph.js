(function () {
  const svg = document.getElementById("gsvg"), NS = "http://www.w3.org/2000/svg", W = 1000, H = 640;
  const STYLE = { Contract: ["#ffcf6b", 15], Organisation: ["#ecdcb8", 12], Person: ["#ecdcb8", 10], Clause: ["#8a7456", 6], Obligation: ["#dcb865", 8], Payment: ["#e8a838", 8], Penalty: ["#e2735a", 9], Deadline: ["#ff9c6e", 8], Renewal: ["#ff9c6e", 9], Termination: ["#e2735a", 9], Service: ["#b9a688", 9], Jurisdiction: ["#b9a688", 8] };
  let G = { nodes: [], edges: [] }, pos = new Map(), view = { x: 0, y: 0, k: 1 }, sel = null, selE = null, hidden = new Set(), query = "", hlN = new Set(), hlE = new Set();
  const saved = sessionStorage.getItem("ci_path"); if (saved) { const p = JSON.parse(saved); hlN = new Set(p.nodes); hlE = new Set(p.edges); sessionStorage.removeItem("ci_path"); }
  const el = (t, a = {}, p) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e; };
  function layout() {
    pos = new Map(); G.nodes.forEach((n, i) => { const a = (i / Math.max(G.nodes.length, 1)) * 6.283, r = 140 + (i % 7) * 30; pos.set(n.id, { x: W / 2 + Math.cos(a) * r, y: H / 2 + Math.sin(a) * r, vx: 0, vy: 0 }); });
    const E = G.edges.filter((e) => pos.has(e.from) && pos.has(e.to)), it = G.nodes.length > 250 ? 90 : 220;
    for (let i = 0; i < it; i++) { const c = 1 - i / it, arr = [...pos.values()];
      for (let a = 0; a < arr.length; a++) for (let b = a + 1; b < arr.length; b++) { const A = arr[a], B = arr[b]; let dx = A.x - B.x, dy = A.y - B.y; const d2 = dx * dx + dy * dy + .01; if (d2 > 90000) continue; const d = Math.sqrt(d2), f = (2600 / d2) * c; dx /= d; dy /= d; A.vx += dx * f; A.vy += dy * f; B.vx -= dx * f; B.vy -= dy * f; }
      for (const e of E) { const A = pos.get(e.from), B = pos.get(e.to), dx = B.x - A.x, dy = B.y - A.y, d = Math.hypot(dx, dy) || 1, f = (d - 70) * .012 * c; A.vx += dx / d * f; A.vy += dy / d * f; B.vx -= dx / d * f; B.vy -= dy / d * f; }
      for (const p of pos.values()) { p.vx += (W / 2 - p.x) * .0016; p.vy += (H / 2 - p.y) * .0016; p.x += Math.max(-12, Math.min(12, p.vx)); p.y += Math.max(-12, Math.min(12, p.vy)); p.vx *= .82; p.vy *= .82; } }
  }
  function fit() { if (!pos.size) return; let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; pos.forEach((p) => { x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y); }); const k = Math.min(2.2, Math.min((W - 120) / Math.max(x1 - x0, 1), (H - 100) / Math.max(y1 - y0, 1))); view = { k, x: W / 2 - ((x0 + x1) / 2) * k, y: H / 2 - ((y0 + y1) / 2) * k }; }
  const neigh = () => { const s = new Set(); if (!sel) return s; s.add(sel); G.edges.forEach((e) => { if (e.from === sel) s.add(e.to); if (e.to === sel) s.add(e.from); }); return s; };
  function draw() {
    svg.innerHTML = ""; svg.setAttribute("viewBox", `0 0 ${W} ${H}`); const defs = el("defs", {}, svg); const rg = el("radialGradient", { id: "gl" }, defs); el("stop", { offset: 0, "stop-color": "#ffcf6b", "stop-opacity": .5 }, rg); el("stop", { offset: 1, "stop-color": "#ffcf6b", "stop-opacity": 0 }, rg);
    const g = el("g", { transform: `translate(${view.x} ${view.y}) scale(${view.k})` }, svg), nb = neigh(), q = query.toLowerCase(), vis = (n) => !hidden.has(n.type);
    const dim = (id) => (hlN.size ? !hlN.has(id) : sel ? !nb.has(id) : false);
    G.edges.forEach((e) => { const a = pos.get(e.from), b = pos.get(e.to), nA = G.nodes.find((n) => n.id === e.from), nB = G.nodes.find((n) => n.id === e.to); if (!a || !b || !nA || !nB || !vis(nA) || !vis(nB)) return; const hl = hlE.has(e.id) || selE === e.id, conf = e.type === "POTENTIALLY_CONFLICTS_WITH";
      el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: conf ? "#e2735a" : hl ? "#ffcf6b" : "#dcb865", "stroke-opacity": dim(e.from) && dim(e.to) ? .06 : hl ? 1 : .32, "stroke-width": (hl ? 2.4 : 1) / Math.sqrt(view.k), "stroke-dasharray": conf ? "5 4" : "" }, g);
      const hit = el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: "transparent", "stroke-width": 10, style: "cursor:pointer" }, g); hit.addEventListener("click", (ev) => { ev.stopPropagation(); selE = e.id; sel = null; show(); draw(); }); el("title", {}, hit).textContent = e.type; });
    G.nodes.forEach((n) => { const p = pos.get(n.id); if (!p || !vis(n)) return; const [c, r] = STYLE[n.type] || ["#b9a688", 7], m = q && n.name.toLowerCase().includes(q), isSel = n.id === sel;
      const gr = el("g", { transform: `translate(${p.x} ${p.y})`, opacity: dim(n.id) && !m ? .18 : 1, style: "cursor:pointer", tabindex: 0, role: "button", "aria-label": `${n.type}: ${n.name}` }, g);
      if (isSel || m || n.type === "Contract" || hlN.has(n.id)) el("circle", { r: r * 2.6, fill: "url(#gl)" }, gr);
      el("circle", { r: m ? r + 3 : r, fill: c, "fill-opacity": .92, stroke: isSel || m ? "#fff" : "rgba(0,0,0,.5)", "stroke-width": isSel || m ? 2 : 1 }, gr);
      if (view.k > 1.15 || isSel || nb.has(n.id) || m || hlN.has(n.id) || n.type === "Contract" || n.type === "Organisation") { const t = el("text", { y: r + 12, "text-anchor": "middle", "font-size": 10 / Math.sqrt(view.k), fill: "#ecdcb8", stroke: "#060504", "stroke-width": 3 / Math.sqrt(view.k), "paint-order": "stroke" }, gr); t.textContent = n.name.length > 28 ? n.name.slice(0, 27) + "…" : n.name; }
      const pick = (ev) => { ev.stopPropagation(); sel = n.id; selE = null; hlN.clear(); hlE.clear(); show(); draw(); }; gr.addEventListener("click", pick); gr.addEventListener("keydown", (ev) => (ev.key === "Enter" || ev.key === " ") && pick(ev)); });
    document.getElementById("gstat").textContent = `${G.nodes.length} entities · ${G.edges.length} relationships`;
  }
  function prov(pr) { const q = pr.quote ? `<blockquote class="quote mt-2 text-sm">${ci.esc(pr.quote)}</blockquote>` : ""; const l = pr.doc_id ? `<a class="mt-2 inline-block text-xs text-glow hover:underline" href="/app/contracts/${pr.doc_id}/?tab=text&page=${pr.page || 1}&hl=${encodeURIComponent((pr.quote || "").slice(0, 90))}">${ci.esc(pr.doc_name)} · page ${pr.page ?? "?"}</a>` : ""; const k = `<p class="mt-2 text-[11px] uppercase tracking-wider text-mute">${ci.esc(pr.basis === "inferred" ? "unverified inference" : pr.kind || "extracted")} · ${ci.esc(pr.extraction || "")}${pr.confidence ? " · conf " + pr.confidence : ""}</p>`; return q + l + k; }
  function show() {
    const d = document.getElementById("detail"), by = Object.fromEntries(G.nodes.map((n) => [n.id, n]));
    if (selE) { const e = G.edges.find((x) => x.id === selE); d.innerHTML = `<h2 class="text-xl text-pale">${ci.esc(e.type.replaceAll("_", " ").toLowerCase())}</h2><p class="mt-2 text-sm text-mute">${ci.esc(by[e.from]?.name)} → ${ci.esc(by[e.to]?.name)}</p>${prov(e.properties)}${e.properties.quote_b ? `<h3 class="mt-4 text-sm text-pale">Second passage</h3><blockquote class="quote mt-2 text-sm">${ci.esc(e.properties.quote_b)}</blockquote>` : ""}<button class="btn-line btn-sm mt-4" id="back">Back</button>`; document.getElementById("back").onclick = () => { selE = null; d.innerHTML = ""; draw(); }; return; }
    if (!sel) return; const n = by[sel], rel = G.edges.filter((e) => e.from === sel || e.to === sel);
    d.innerHTML = `<p class="eyebrow">${ci.esc(n.type)}</p><h2 class="mt-3 text-xl text-pale">${ci.esc(n.name)}</h2>${n.sources ? `<p class="text-xs text-mute">seen in ${n.sources} source(s)</p>` : ""}${prov(n.properties || {})}${n.properties?.risks ? `<p class="mt-3 text-xs text-mute"><b class="text-pale">Risks:</b> ${ci.esc(n.properties.risks.join("; "))}</p>` : ""}${n.properties?.calc_note ? `<p class="mt-3 text-xs text-mute"><b class="text-pale">Date basis:</b> ${ci.esc(n.properties.calc_note)}</p>` : ""}
      <h3 class="mt-5 text-sm text-pale">Relationships (${rel.length})</h3><ul class="mt-2 space-y-1.5">${rel.slice(0, 40).map((e) => { const o = by[e.from === sel ? e.to : e.from]; return `<li><button class="text-left text-xs text-mute hover:text-pale" data-e="${e.id}">${e.from === sel ? "→" : "←"} <span class="text-gold">${ci.esc(e.type)}</span> ${ci.esc(o?.name)}</button></li>`; }).join("")}</ul><button class="btn-line btn-sm mt-4" id="focus">Focus on this entity</button>`;
    d.querySelectorAll("[data-e]").forEach((b) => (b.onclick = () => { selE = b.dataset.e; sel = null; show(); draw(); })); document.getElementById("focus").onclick = () => { const nb = neigh(); hlN = nb; hlE = new Set(rel.map((e) => e.id)); draw(); };
  }
  async function load() {
    try { const a = document.getElementById("asof").value; G = await ci.get("/app/api/graph" + (a ? `?as_of=${a}` : "")); } catch (e) { ci.toast(e.message, "bad"); return; }
    document.getElementById("gempty").classList.toggle("hidden", G.nodes.length > 0); document.getElementById("gempty").classList.toggle("grid", G.nodes.length === 0);
    const types = [...new Set(G.nodes.map((n) => n.type))].sort(); document.getElementById("types").innerHTML = types.map((t) => `<button class="chip border-white/15 text-mute transition" data-t="${t}" aria-pressed="true"><span class="h-2 w-2 rounded-full" style="background:${(STYLE[t] || ["#b9a688"])[0]}"></span>${t}</button>`).join("");
    document.querySelectorAll("[data-t]").forEach((b) => b.addEventListener("click", () => { const t = b.dataset.t; hidden.has(t) ? hidden.delete(t) : hidden.add(t); b.setAttribute("aria-pressed", !hidden.has(t)); b.style.opacity = hidden.has(t) ? .4 : 1; draw(); }));
    document.getElementById("legend").innerHTML = types.map((t) => `<div class="flex items-center gap-2 text-mute"><span class="h-2.5 w-2.5 rounded-full" style="background:${(STYLE[t] || ["#b9a688"])[0]}"></span>${t}</div>`).join(""); layout(); fit(); draw();
  }
  // pan / zoom (pointer events; two-finger pinch on touch)
  const ptr = new Map(); let lastD = null, moved = false;
  const loc = (x, y) => { const r = svg.getBoundingClientRect(); return { x: (x - r.left) / r.width * W, y: (y - r.top) / r.height * H }; };
  const zoomAt = (cx, cy, f) => { const k = Math.max(.3, Math.min(5, view.k * f)), p = loc(cx, cy); view = { k, x: p.x - (p.x - view.x) / view.k * k, y: p.y - (p.y - view.y) / view.k * k }; draw(); };
  svg.addEventListener("wheel", (e) => { e.preventDefault(); zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.12 : .89); }, { passive: false });
  svg.addEventListener("pointerdown", (e) => { ptr.set(e.pointerId, { x: e.clientX, y: e.clientY }); moved = false; });
  svg.addEventListener("pointermove", (e) => { if (!ptr.has(e.pointerId)) return; const pv = ptr.get(e.pointerId); ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptr.size === 1) { const r = svg.getBoundingClientRect(), dx = (e.clientX - pv.x) / r.width * W, dy = (e.clientY - pv.y) / r.height * H; if (Math.abs(dx) + Math.abs(dy) > .6) moved = true; view.x += dx; view.y += dy; draw(); }
    else if (ptr.size === 2) { const [a, b] = [...ptr.values()], d = Math.hypot(a.x - b.x, a.y - b.y); if (lastD) zoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, d / lastD); lastD = d; moved = true; } });
  const up = (e) => { ptr.delete(e.pointerId); if (ptr.size < 2) lastD = null; }; svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
  svg.addEventListener("click", () => { if (!moved) { sel = null; selE = null; hlN.clear(); hlE.clear(); document.getElementById("detail").innerHTML = '<p class="text-sm text-mute">Select a node or relationship.</p>'; draw(); } });
  document.getElementById("zin").onclick = () => zoomAt(innerWidth / 2, innerHeight / 2, 1.3); document.getElementById("zout").onclick = () => zoomAt(innerWidth / 2, innerHeight / 2, .77);
  document.getElementById("reset").onclick = () => { sel = selE = null; hlN.clear(); hlE.clear(); hidden.clear(); document.getElementById("gq").value = ""; query = ""; load(); };
  document.getElementById("gq").addEventListener("input", (e) => { query = e.target.value; draw(); }); document.getElementById("asof").addEventListener("change", load); load();
})();
