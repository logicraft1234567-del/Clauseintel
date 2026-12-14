// App shell: sidebar (hover-expand on desktop, drawer on touch/mobile), toasts, fetch helpers, store badge.
window.ci = (function () {
  const $ = (s, r = document) => r.querySelector(s);
  const csrf = () => document.querySelector('meta[name="csrf"]')?.content || "";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function toast(text, kind = "ok") {
    const box = $("#toasts"); if (!box) return; const el = document.createElement("div");
    el.className = "glass pointer-events-auto flex items-start gap-3 p-3 text-sm"; el.style.cssText = "transform:translateX(30px);opacity:0;transition:.3s";
    el.innerHTML = `<span class="mt-1.5 h-2 w-2 shrink-0 rounded-full ${kind === "bad" ? "bg-bad" : "bg-glow"}"></span><span class="flex-1">${esc(text)}</span>`;
    box.appendChild(el); requestAnimationFrame(() => { el.style.transform = "none"; el.style.opacity = 1; }); setTimeout(() => { el.style.opacity = 0; setTimeout(() => el.remove(), 300); }, 4800);
  }
  async function post(url, data = {}, json = false) {
    const opt = { method: "POST", headers: { "X-CSRFToken": csrf() } };
    if (json) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(data); } else { const fd = new FormData(); Object.entries(data).forEach(([k, v]) => fd.append(k, v)); opt.body = fd; }
    const r = await fetch(url, opt); let d = null; try { d = await r.json(); } catch {} if (!r.ok) throw new Error(d?.error || `Request failed (${r.status})`); return d;
  }
  async function get(url) { const r = await fetch(url, { headers: { Accept: "application/json" } }); let d = null; try { d = await r.json(); } catch {} if (!r.ok) throw new Error(d?.error || `Request failed (${r.status})`); return d; }

  // sidebar
  const sb = $("#sb"), scrim = $("#sb-scrim"), zone = $("#sb-zone"); let timer; const desk = matchMedia("(min-width:1024px)");
  const open = () => { clearTimeout(timer); if (desk.matches) sb.classList.add("open"); };
  const close = () => { clearTimeout(timer); timer = setTimeout(() => { if (!sb.contains(document.activeElement) || !desk.matches) sb.classList.remove("open"); }, 280); };
  sb.addEventListener("mouseenter", open); sb.addEventListener("mouseleave", close); zone.addEventListener("mouseenter", open); zone.addEventListener("mouseleave", close);
  sb.addEventListener("focusin", open); sb.addEventListener("focusout", (e) => { if (!sb.contains(e.relatedTarget)) close(); });
  const drawer = (on) => { sb.classList.toggle("drawer", on); scrim.classList.toggle("on", on); document.body.style.overflow = on ? "hidden" : ""; $("#sb-open").setAttribute("aria-expanded", on); if (on) sb.querySelector("a")?.focus(); };
  $("#sb-open").addEventListener("click", () => drawer(true)); $("#sb-close").addEventListener("click", () => drawer(false)); scrim.addEventListener("click", () => drawer(false));
  document.addEventListener("keydown", (e) => e.key === "Escape" && drawer(false)); sb.querySelectorAll("a").forEach((a) => a.addEventListener("click", () => drawer(false)));
  let sx = 0; sb.addEventListener("touchstart", (e) => (sx = e.touches[0].clientX), { passive: true }); sb.addEventListener("touchend", (e) => e.changedTouches[0].clientX - sx < -70 && drawer(false));
  desk.addEventListener("change", () => { drawer(false); sb.classList.remove("open"); });

  // flash messages
  const fl = $("#flash"); if (fl) JSON.parse(fl.textContent).forEach((m) => toast(m.t, m.k));
  // graph store status badge (honest about HydraDB vs fallback)
  get("/app/api/graph?status=1").then(({ store }) => { const b = $("#store-badge"), f = $("#fallback-banner"); if (!b) return; b.className = "hidden items-center gap-1.5 md:flex" + (store.fallback ? " text-[#ffd48a]" : ""); b.classList.add("md:flex"); b.textContent = "Graph: " + store.label; b.title = store.reason;
    if (store.fallback) { f.classList.remove("hidden"); f.innerHTML = "HydraDB is not reachable (" + esc(store.reason) + "). The graph is using SelfGraph's embedded SQLite store for development. Run <code>make hydradb</code> to use the real store."; } }).catch(() => {});
  return { toast, post, get, esc, csrf };
})();
