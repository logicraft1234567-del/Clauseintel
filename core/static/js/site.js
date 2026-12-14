// Shared public-site behaviour: mobile menu + header background on scroll.
(function () {
  const btn = document.getElementById("menu-btn"), menu = document.getElementById("mobile-menu"), hdr = document.getElementById("site-header");
  const set = (o) => { menu.classList.toggle("hidden", !o); btn.setAttribute("aria-expanded", o); document.body.style.overflow = o ? "hidden" : ""; if (o) menu.querySelector("a,button")?.focus(); else btn.focus(); };
  btn?.addEventListener("click", () => set(true));
  menu?.querySelectorAll("[data-close]").forEach((e) => e.addEventListener("click", () => set(false)));
  document.addEventListener("keydown", (e) => e.key === "Escape" && menu && !menu.classList.contains("hidden") && set(false));
  const onScroll = () => { hdr.style.background = scrollY > 24 ? "rgba(6,5,4,.78)" : "transparent"; hdr.style.backdropFilter = scrollY > 24 ? "blur(14px)" : ""; hdr.style.borderBottom = scrollY > 24 ? "1px solid rgba(255,255,255,.08)" : "1px solid transparent"; };
  onScroll(); addEventListener("scroll", onScroll, { passive: true });
})();
