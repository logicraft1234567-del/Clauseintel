(function () {
  const $ = (s) => document.querySelector(s); const drop = $("#drop"); if (!drop) { document.querySelector("#demo-btn")?.addEventListener("click", async (e) => { e.target.disabled = true; try { await ci.post("/app/api/demo"); location.href = "/app/contracts/"; } catch (x) { ci.toast(x.message, "bad"); e.target.disabled = false; } }); return; }
  const input = $("#file"), queue = $("#queue"), go = $("#go"), cfg = window.UPLOAD; let files = [];
  const ok = (f) => { const ext = "." + f.name.split(".").pop().toLowerCase(); if (!cfg.exts.includes(ext)) return "unsupported type"; if (f.size > cfg.max * 1048576) return `larger than ${cfg.max} MB`; return null; };
  const render = () => { queue.innerHTML = files.map((f, i) => { const e = ok(f); return `<div class="rounded-xl border ${e ? "border-bad/50" : "border-white/10"} bg-black/25 p-3" data-i="${i}"><div class="flex items-center gap-3"><div class="min-w-0 flex-1"><p class="truncate text-sm text-pale">${ci.esc(f.name)}</p><p class="text-xs ${e ? "text-[#ffb4a3]" : "text-mute"}" data-s>${e ? ci.esc(e) : (f.size / 1024).toFixed(0) + " KB · ready"}</p></div><button type="button" class="text-xs text-mute hover:text-pale" data-rm="${i}" aria-label="Remove ${ci.esc(f.name)}">Remove</button></div><div class="mt-2 hidden h-1.5 rounded-full bg-white/10" data-bar><div class="h-1.5 w-0 rounded-full bg-gradient-to-r from-gold to-glow transition-all" data-fill></div></div></div>`; }).join(""); go.disabled = !files.length || files.some(ok); queue.querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => { files.splice(+b.dataset.rm, 1); render(); })); };
  const add = (list) => { files = files.concat([...list]); render(); };
  drop.addEventListener("click", () => input.click()); drop.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.click())); input.addEventListener("change", () => { add(input.files); input.value = ""; });
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("border-glow", "bg-gold/5"); })); ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("border-glow", "bg-gold/5"); }));
  drop.addEventListener("drop", (e) => add(e.dataTransfer.files));
  go.addEventListener("click", () => {
    go.disabled = true; const fd = new FormData(); files.forEach((f) => fd.append("files", f)); if ($("#sup").value) fd.append("supersedes_id", $("#sup").value);
    queue.querySelectorAll("[data-bar]").forEach((b) => b.classList.remove("hidden"));
    const x = new XMLHttpRequest(); x.open("POST", "/app/api/upload"); x.setRequestHeader("X-CSRFToken", ci.csrf());
    x.upload.onprogress = (e) => { if (e.lengthComputable) queue.querySelectorAll("[data-fill]").forEach((f) => (f.style.width = Math.round((e.loaded / e.total) * 100) + "%")); };
    x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch {} (d.errors || []).forEach((m) => ci.toast(m, "bad")); if (d.uploaded?.length) { ci.toast(`${d.uploaded.length} file(s) uploaded. Processing…`); track(d.uploaded.map((u) => u.id)); files = []; } else if (x.status >= 400 && !(d.errors || []).length) ci.toast(d.error || "Upload failed", "bad"); go.disabled = false; };
    x.onerror = () => { ci.toast("Network error during upload", "bad"); go.disabled = false; }; x.send(fd);
  });
  function track(ids) {
    queue.innerHTML = ids.map((id) => `<div class="rounded-xl border border-white/10 bg-black/25 p-3" data-d="${id}"><p class="text-sm text-pale" data-n>Document ${id}</p><p class="text-xs text-mute" data-st>queued</p></div>`).join("");
    const tick = async () => { try { const { items } = await ci.get("/app/api/doc-status?ids=" + ids.join(",")); let pending = 0;
      items.forEach((it) => { const el = queue.querySelector(`[data-d="${it.id}"]`); if (!el) return; el.querySelector("[data-n]").textContent = it.name; const s = el.querySelector("[data-st]"); s.className = "text-xs " + (it.status === "failed" ? "text-[#ffb4a3]" : it.status === "completed" ? "text-ok" : "text-glow");
        s.innerHTML = it.status === "completed" ? `Completed · ${it.page_count} pages · <a class="underline" href="/app/contracts/${it.id}/">open</a>` : it.status === "failed" ? `Failed: ${ci.esc(it.error || "")} · <a class="underline" href="/app/contracts/">retry from library</a>` : ci.esc(it.stage);
        if (!["completed", "failed"].includes(it.status)) pending++; }); if (pending) setTimeout(tick, 1200); else ci.toast("Processing finished"); } catch { setTimeout(tick, 2500); } };
    tick();
  }
})();
