(function () {
  const thread = document.getElementById("thread"), form = document.getElementById("ask"), q = document.getElementById("q"); let cid = null;
  const md = (t) => ci.esc(t).replace(/\*\*(.+?)\*\*/g, "<b class='text-pale'>$1</b>").replace(/_(.+?)_/g, "<i>$1</i>").replace(/\[E(\d+)\]/g, "<span class='rounded bg-gold/20 px-1 text-[11px] text-glow'>E$1</span>").replace(/^- /gm, "• ").replace(/\n/g, "<br>");
  const lvl = { supported: "border-ok/40 text-ok", partial: "border-warn/50 text-[#ffd48a]", insufficient: "border-bad/50 text-[#ffb4a3]" };
  const kindLabel = { extracted: "extracted fact", derived: "graph-derived", inferred: "unverified inference", "text-retrieval": "retrieved passage", declared: "declared by uploader" };
  function ans(r) {
    const el = document.createElement("div"); el.className = "max-w-3xl";
    const ev = (r.evidence || []).map((e) => `<li class="rounded-xl border border-white/10 bg-black/25 p-3"><div class="flex flex-wrap items-center gap-2 text-[11px]"><span class="rounded bg-gold/20 px-1.5 text-glow">${e.id}</span><span class="uppercase tracking-wider text-mute">${ci.esc(kindLabel[e.kind] || e.kind)}</span></div><blockquote class="quote mt-2 line-clamp-4 cursor-pointer text-sm" title="Click to expand" onclick="this.classList.toggle('line-clamp-4')">${ci.esc(e.quote)}</blockquote>${e.doc_id ? `<a class="mt-2 inline-block text-xs text-glow hover:underline" href="/app/contracts/${e.doc_id}/?tab=text&page=${e.page || 1}&hl=${encodeURIComponent((e.quote || "").slice(0, 90))}">${ci.esc(e.doc_name)} · page ${e.page ?? "?"}</a>` : ""}</li>`).join("");
    const paths = (r.paths || []).slice(0, 10).map((p) => `<li class="flex items-start gap-2 text-xs text-mute"><span class="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-glow"></span><span>${ci.esc(p.label)}</span></li>`).join("");
    el.innerHTML = `<div class="rounded-2xl border border-white/10 bg-white/[.03] p-4 sm:p-5"><div class="mb-3 flex flex-wrap items-center gap-2"><span class="chip ${lvl[r.support] || ""}">${r.support}</span><span class="chip border-white/15 text-mute">${r.mode === "llm" ? "LLM-written" : "extractive"}</span>${r.documents?.length ? `<span class="text-xs text-mute">${r.documents.length} document(s) consulted</span>` : ""}</div>
      <div class="text-[15px] leading-7 text-ink/95">${md(r.answer)}</div>${r.missing ? `<p class="mt-3 rounded-lg border border-warn/30 bg-warn/10 p-2.5 text-xs text-[#ffd48a]">${ci.esc(r.missing)}</p>` : ""}${r.llm_error ? `<p class="mt-3 text-xs text-[#ffd48a]">LLM unavailable (${ci.esc(r.llm_error)}); showing the extractive answer.</p>` : ""}
      ${paths ? `<details class="mt-4"><summary class="cursor-pointer text-sm text-pale">Relationship paths (${r.paths.length})</summary><ul class="mt-3 space-y-1.5">${paths}</ul><button class="btn-line btn-sm mt-3" data-viewgraph>Highlight in graph</button></details>` : ""}
      ${ev ? `<details class="mt-3" open><summary class="cursor-pointer text-sm text-pale">Evidence (${r.evidence.length})</summary><ul class="mt-3 space-y-2">${ev}</ul></details>` : ""}
      <p class="mt-4 text-[11px] text-mute/80">${ci.esc(r.notes || "")} Graph: ${ci.esc(r.store)} · ${r.latency_ms} ms</p>
      <div class="mt-3 flex gap-2"><button class="btn-line btn-sm" data-copy>Copy answer</button><button class="btn-line btn-sm" data-fb="up" aria-label="Helpful">👍</button><button class="btn-line btn-sm" data-fb="down" aria-label="Not helpful">👎</button></div></div>`;
    el.querySelector("[data-copy]")?.addEventListener("click", () => navigator.clipboard?.writeText(r.answer).then(() => ci.toast("Answer copied")));
    el.querySelectorAll("[data-fb]").forEach((b) => b.addEventListener("click", async () => { if (r.message_id) { await ci.post(`/app/api/feedback/${r.message_id}`, { value: b.dataset.fb }); ci.toast("Thanks for the feedback"); } }));
    el.querySelector("[data-viewgraph]")?.addEventListener("click", () => { sessionStorage.setItem("ci_path", JSON.stringify({ nodes: [...new Set(r.paths.flatMap((p) => p.nodes))], edges: [...new Set(r.paths.flatMap((p) => p.edges))] })); location.href = "/app/graph/"; });
    return el;
  }
  const bubble = (t) => { const e = document.createElement("div"); e.className = "ml-auto max-w-xl rounded-2xl bg-gold/15 px-4 py-2.5 text-sm text-pale"; e.textContent = t; return e; };
  async function ask(text) {
    document.getElementById("intro")?.remove(); thread.appendChild(bubble(text));
    const load = document.createElement("div"); load.className = "max-w-3xl space-y-2"; load.innerHTML = '<div class="skeleton h-4 w-3/4"></div><div class="skeleton h-4 w-1/2"></div><p class="text-xs text-mute">Walking the graph…</p>'; thread.appendChild(load); thread.scrollTop = thread.scrollHeight; document.getElementById("send").disabled = true;
    try { const r = await ci.post("/app/api/ask", { question: text, conversation_id: cid, as_of: document.getElementById("asof").value || null }, true); cid = r.conversation_id; load.replaceWith(ans(r)); }
    catch (e) { load.innerHTML = `<p class="rounded-lg border border-bad/40 bg-bad/10 p-3 text-sm text-[#ffb4a3]">${ci.esc(e.message)}</p>`; }
    document.getElementById("send").disabled = false; thread.scrollTop = thread.scrollHeight;
  }
  form.addEventListener("submit", (e) => { e.preventDefault(); const t = q.value.trim(); if (t.length < 3) return; q.value = ""; ask(t); });
  document.querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", () => ask(b.dataset.q)));
  document.getElementById("new").addEventListener("click", () => { cid = null; thread.innerHTML = ""; q.focus(); });
  document.querySelectorAll("[data-c]").forEach((b) => b.addEventListener("click", async () => { const { messages } = await ci.get("/app/api/conversation/" + b.dataset.c); cid = +b.dataset.c; thread.innerHTML = ""; messages.forEach((m) => thread.appendChild(m.role === "user" ? bubble(m.content) : ans({ ...(m.payload || { answer: m.content, support: "partial", evidence: [], paths: [], documents: [], notes: "", store: "", latency_ms: 0 }), message_id: m.id }))); thread.scrollTop = thread.scrollHeight; }));
})();
