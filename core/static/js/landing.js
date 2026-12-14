(function () {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // ---------- gold particle wave terrain ----------
  function wave(c, opts = {}) {
    if (!c) return; const ctx = c.getContext("2d"); const dpr = Math.min(devicePixelRatio || 1, 1.5);
    let w = 0, h = 0, t = Math.random() * 10, vis = true, raf; const COLS = opts.cols || 190, ROWS = opts.rows || 42;
    const bokeh = Array.from({ length: 16 }, () => ({ x: Math.random(), y: .55 + Math.random() * .45, r: 6 + Math.random() * 22, a: .05 + Math.random() * .16, s: .02 + Math.random() * .05 }));
    const size = () => { w = c.clientWidth; h = c.clientHeight; c.width = w * dpr; c.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
    const draw = () => {
      ctx.clearRect(0, 0, w, h);
      for (let r = 0; r < ROWS; r++) {
        const z = r / (ROWS - 1), sc = .16 + z * 1.25, base = h * (.14 + z * .84);
        for (let i = 0; i < COLS; i++) {
          const x = i / (COLS - 1) - .5;
          const hgt = Math.sin(x * 5.2 + t * .55 + z * 3.1) * .55 + Math.sin(x * 11 - t * .42 + z * 5.2) * .22 + Math.sin(x * 2.1 + t * .2) * .4;
          const px = w / 2 + x * w * 1.55 * sc, py = base - hgt * h * .26 * sc;
          if (px < -4 || px > w + 4) continue;
          const tw = .65 + .35 * Math.sin(t * 2 + i * 12.9 + r * 7.1), a = Math.min(1, (.18 + z * 1.0) * tw * (.75 + Math.max(0, hgt) * .45));
          const s = .7 + z * 2.4; ctx.fillStyle = `rgba(${236 - (1 - z) * 20},${190 - (1 - z) * 20},${104},${a.toFixed(3)})`; ctx.fillRect(px, py, s, s);
        }
      }
      ctx.globalCompositeOperation = "lighter";
      for (const b of bokeh) { const g = ctx.createRadialGradient(b.x * w, b.y * h, 0, b.x * w, b.y * h, b.r); g.addColorStop(0, `rgba(255,207,107,${b.a})`); g.addColorStop(1, "rgba(255,207,107,0)"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(b.x * w, b.y * h, b.r, 0, 7); ctx.fill(); b.x = (b.x + b.s * .0006 + 1) % 1; }
      ctx.globalCompositeOperation = "source-over";
    };
    const loop = () => { if (vis) { t += .016; draw(); } raf = requestAnimationFrame(loop); };
    size(); addEventListener("resize", size); new IntersectionObserver((e) => (vis = e[0].isIntersecting)).observe(c);
    reduce ? draw() : loop();
  }

  // ---------- globe: rotating land-dot sphere, orbit ring, connection arcs ----------
  async function globe(c) {
    if (!c) return; const ctx = c.getContext("2d"); const dpr = Math.min(devicePixelRatio || 1, 2);
    const land = await (await fetch(c.dataset.land)).json(); let vis = true, a = 3.4; const tilt = .42;
    const pts = land.map(([lo, la]) => [lo * Math.PI / 180, la * Math.PI / 180]);
    const ocean = Array.from({ length: 420 }, (_, i) => { const y = 1 - (i / 419) * 2, r = Math.sqrt(1 - y * y), th = i * 2.399963; return [Math.atan2(Math.sin(th) * r, Math.cos(th) * r), Math.asin(y)]; });
    const hubs = [[-0.07, .9], [-1.3, .7], [1.9, .55], [2.4, -.5], [-1.0, -.4], [0.5, .15]];
    let w, h, R, cx, cy;
    const size = () => { const b = c.getBoundingClientRect(); w = b.width; h = b.height; c.width = w * dpr; c.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); R = Math.min(w, h) * .41; cx = w / 2; cy = h / 2; };
    const proj = (lo, la) => { const x = Math.cos(la) * Math.sin(lo + a), y = Math.sin(la), z = Math.cos(la) * Math.cos(lo + a); const y2 = y * Math.cos(tilt) - z * Math.sin(tilt), z2 = y * Math.sin(tilt) + z * Math.cos(tilt); return [cx + x * R, cy - y2 * R, z2]; };
    const ring = (front, t) => {
      ctx.save(); ctx.translate(cx, cy); ctx.rotate(-.2); const rx = R * 1.5, ry = R * .34;
      for (const [k, lw, al] of [[1, 2.2, .95], [1.14, 1, .35]]) { ctx.beginPath(); ctx.ellipse(0, 0, rx * k, ry * k, 0, front ? 0 : Math.PI, front ? Math.PI : Math.PI * 2); ctx.strokeStyle = `rgba(255,207,107,${al})`; ctx.lineWidth = lw; ctx.shadowColor = "#ffcf6b"; ctx.shadowBlur = 14; ctx.stroke(); }
      const ang = t * .9, px = Math.cos(ang) * rx, py = Math.sin(ang) * ry; if ((Math.sin(ang) > 0) === front) { ctx.shadowBlur = 22; ctx.fillStyle = "#fff6d8"; ctx.beginPath(); ctx.arc(px, py, 3.2, 0, 7); ctx.fill(); }
      ctx.restore();
    };
    let t = 0;
    const frame = () => {
      ctx.clearRect(0, 0, w, h);
      let g = ctx.createRadialGradient(cx, cy, R * .2, cx, cy, R * 1.9); g.addColorStop(0, "rgba(255,198,90,.26)"); g.addColorStop(.5, "rgba(255,198,90,.06)"); g.addColorStop(1, "rgba(255,198,90,0)"); ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
      ring(false, t);
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fillStyle = "rgba(20,14,6,.55)"; ctx.fill(); ctx.strokeStyle = "rgba(255,207,107,.35)"; ctx.lineWidth = 1; ctx.stroke();
      for (const [lo, la] of ocean) { const [x, y, z] = proj(lo, la); if (z > 0) { ctx.fillStyle = `rgba(230,190,110,${.08 + z * .1})`; ctx.fillRect(x, y, 1, 1); } }
      for (const [lo, la] of pts) { const [x, y, z] = proj(lo, la); if (z > -.02) { const s = .9 + z * 1.5; ctx.fillStyle = `rgba(255,${200 + z * 30 | 0},${110 + z * 40 | 0},${(.28 + z * .72).toFixed(2)})`; ctx.fillRect(x - s / 2, y - s / 2, s, s); } else { ctx.fillStyle = "rgba(230,190,110,.05)"; ctx.fillRect(x, y, 1, 1); } }
      ctx.lineWidth = 1.2; ctx.shadowColor = "#ffcf6b"; ctx.shadowBlur = 8;
      for (let i = 0; i < hubs.length; i++) { const A = proj(hubs[i][0], hubs[i][1]), B = proj(hubs[(i + 2) % hubs.length][0], hubs[(i + 2) % hubs.length][1]); if (A[2] > .05 && B[2] > .05) { const mx = (A[0] + B[0]) / 2, my = (A[1] + B[1]) / 2 - R * .28; ctx.strokeStyle = "rgba(255,230,160,.65)"; ctx.setLineDash([4, 6]); ctx.lineDashOffset = -t * 40; ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.quadraticCurveTo(mx, my, B[0], B[1]); ctx.stroke(); ctx.setLineDash([]); } }
      for (const [lo, la] of hubs) { const [x, y, z] = proj(lo, la); if (z > .05) { ctx.fillStyle = "#fff0b8"; ctx.shadowBlur = 16; ctx.beginPath(); ctx.arc(x, y, 2.4 + Math.sin(t * 3 + lo) * .6, 0, 7); ctx.fill(); } }
      ctx.shadowBlur = 0; ring(true, t);
    };
    size(); addEventListener("resize", size); new IntersectionObserver((e) => (vis = e[0].isIntersecting)).observe(c);
    const loop = () => { if (vis) { a += .0032; t += .016; frame(); } requestAnimationFrame(loop); };
    reduce ? frame() : loop();
  }

  // ---------- intro + entrance + scroll ----------
  function startSite() {
    document.body.style.overflow = "";
    if (reduce || !window.gsap) { $$("[data-hero],[data-hero-card],[data-reveal]").forEach((e) => (e.style.opacity = 1)); $$(".bar").forEach((b) => (b.style.width = b.dataset.w + "%")); $(".ring")?.setAttribute("stroke-dashoffset", 0); $$(".draw").forEach((p) => (p.style.strokeDasharray = "none")); return; }
    gsap.registerPlugin(ScrollTrigger);
    const tl = gsap.timeline({ defaults: { ease: "power3.out" } });
    tl.from("[data-hero-title] > span > span", { yPercent: 110, duration: 1.1, stagger: .14 }, .05)
      .from("[data-hero]", { y: 22, opacity: 0, duration: .9, stagger: .1 }, .25)
      .from("[data-hero-card]", { y: 40, opacity: 0, scale: .97, duration: 1.2 }, .3)
      .from("#hero .btn-gold", { boxShadow: "0 0 0 rgba(255,207,107,0)", duration: 1 }, 1);
    $$("[data-reveal]").forEach((el) => gsap.from(el, { y: 36, opacity: 0, duration: 1, ease: "power3.out", scrollTrigger: { trigger: el, start: "top 88%", once: true } }));
    $$("[data-reveal-group]").forEach((g) => gsap.from(g.children, { y: 30, opacity: 0, duration: .9, stagger: .12, ease: "power3.out", scrollTrigger: { trigger: g, start: "top 85%", once: true } }));
    $$(".draw").forEach((p) => { const L = p.getTotalLength?.() || 300; gsap.set(p, { strokeDasharray: L, strokeDashoffset: L }); gsap.to(p, { strokeDashoffset: 0, duration: 1.8, ease: "power2.inOut", scrollTrigger: { trigger: p, start: "top 90%", once: true } }); });
    $$(".bar").forEach((b) => gsap.to(b, { width: b.dataset.w + "%", duration: 1.4, ease: "power3.out", scrollTrigger: { trigger: b, start: "top 92%", once: true } }));
    const ring = $(".ring"); if (ring) gsap.to(ring, { strokeDashoffset: 0, duration: 1.8, ease: "power3.out", scrollTrigger: { trigger: ring, start: "top 90%", once: true } });
    gsap.to("#hero canvas#wave", { yPercent: 8, ease: "none", scrollTrigger: { trigger: "#hero", start: "top top", end: "bottom top", scrub: true } });
  }

  function intro() {
    const box = $("#intro"), v = $("#intro-video");
    if (!box || reduce || sessionStorage.getItem("ci_intro") || !v) { box && box.remove(); return startSite(); }
    box.hidden = false; document.body.style.overflow = "hidden"; $$("[data-hero],[data-hero-card]").forEach((e) => (e.style.opacity = 0));
    let done = false;
    const end = () => { if (done) return; done = true; sessionStorage.setItem("ci_intro", "1"); $$("[data-hero],[data-hero-card]").forEach((e) => (e.style.opacity = "")); box.style.transition = "opacity .9s ease"; box.style.opacity = 0; setTimeout(() => box.remove(), 950); startSite(); };
    v.addEventListener("ended", end); $("#intro-skip").addEventListener("click", end); setTimeout(end, 7500);
    v.play().catch(end);
  }
  wave($("#wave")); wave($("#wave2"), { cols: 110, rows: 24 }); globe($("#globe")); intro();
})();
