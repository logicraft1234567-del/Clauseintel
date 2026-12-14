// Copies GSAP and the self-hosted fonts from node_modules into Django's static folder (no CDN at runtime).
import { cpSync, mkdirSync, readdirSync } from "node:fs";
mkdirSync("core/static/vendor", { recursive: true }); mkdirSync("core/static/fonts", { recursive: true });
for (const f of ["gsap.min.js", "ScrollTrigger.min.js"]) cpSync(`node_modules/gsap/dist/${f}`, `core/static/vendor/${f}`);
for (const [pkg, key] of [["inter", "inter-latin-wght-normal"], ["playfair-display", "playfair-display-latin-wght-normal"], ["playfair-display", "playfair-display-latin-wght-italic"]]) {
  const dir = `node_modules/@fontsource-variable/${pkg}/files`;
  for (const f of readdirSync(dir)) if (f.startsWith(key) && f.endsWith(".woff2")) cpSync(`${dir}/${f}`, `core/static/fonts/${f}`);
}
console.log("vendored");
