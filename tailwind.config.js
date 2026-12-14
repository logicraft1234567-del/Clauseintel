const c = (n) => `rgb(var(--${n}-rgb) / <alpha-value>)`;
module.exports = {
  content: ["./core/templates/**/*.html", "./core/static/js/**/*.js"],
  theme: {
    extend: {
      colors: { ink: c("text"), mute: c("muted"), pale: c("pale"), gold: c("gold"), glow: c("glow"), bg: c("bg"), ok: c("ok"), warn: c("warn"), bad: c("bad"), line: "rgba(255,255,255,.10)" },
      fontFamily: { display: ["'Playfair Display Variable'", "Georgia", "serif"], sans: ["'Inter Variable'", "system-ui", "sans-serif"] },
    },
  },
};
