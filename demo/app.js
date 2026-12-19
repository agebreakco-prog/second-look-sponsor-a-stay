/* Second Look - demo app. Everything runs in the browser; payments are simulated. */
(function () {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const RM = n => "RM " + Math.round(n).toLocaleString("en-MY");
  const CLASS_COLORS = ["--c0", "--c1", "--c2", "--c3", "--c4"].map(v => `var(${v})`);
  const POOL_TOTAL = 2000, MATCH_RISK = 0.45, MATCH_CAP_DAY = 100;
  const DEFAULTS = { Type: 1, Age: 3, Breed1: 307, Breed2: 0, Gender: 1, Color1: 1, Color2: 0, Color3: 0, MaturitySize: 2,
    FurLength: 1, Vaccinated: 3, Dewormed: 3, Sterilized: 3, Health: 1, Quantity: 1, Fee: 0, State: 41326,
    VideoAmt: 0, PhotoAmt: 1, rescuer_count: 1, Name: "", Description: "" };
  const LIMITS = { Age: [0, 255], Quantity: [1, 20], Fee: [0, 3000], PhotoAmt: [0, 30], VideoAmt: [0, 10], rescuer_count: [1, 1000] };
  const DESC_TEMPLATE = "\n\nPersonality: friendly, playful and gentle, loves to cuddle. Good with: children and other pets. " +
    "Health: vaccinated and dewormed, healthy and active. Ideal home: a loving family with time for walks and play. " +
    "Please contact us to meet.";

  let model, data, state;
  const store = {
    get() { try { return JSON.parse(localStorage.getItem("secondlook") || "null"); } catch (e) { return null; } },
    set(v) { try { localStorage.setItem("secondlook", JSON.stringify(v)); } catch (e) { /* private mode: in-memory only */ } }
  };
  function fresh() { return { ledger: [], extraPets: [], poolLeft: POOL_TOTAL, matchByDonorDay: {}, recent: [], events: [] }; }

  // ---------- cost settings ----------
  function costs() {
    const n = id => Math.max(0, Number($(id).value) || 0);
    return { dog: n("#c-dog"), cat: n("#c-cat"), vax: n("#c-vax"), dew: n("#c-dew"), ster: n("#c-ster") };
  }
  function goalFor(pet, pred) {
    const c = costs(); const perDay = Number(pet.Type) === 1 ? c.dog : c.cat; const q = Math.max(1, Number(pet.Quantity) || 1);
    const stay = pred.days * perDay * q;
    const vet = [];
    if (Number(pet.Vaccinated) !== 1) vet.push(["vaccination", c.vax * q]);
    if (Number(pet.Dewormed) !== 1) vet.push(["deworming", c.dew * q]);
    if (Number(pet.Sterilized) !== 1 && Number(pet.Age) >= 5) vet.push(["sterilization", c.ster * q]);
    const vetSum = vet.reduce((a, v) => a + v[1], 0);
    return { total: Math.max(10, Math.round((stay + vetSum) / 10) * 10), stay, perDay, vet, q };
  }

  // ---------- pets / board ----------
  function clean(raw) {
    const p = {}; const warns = [];
    for (const k of Object.keys(DEFAULTS)) {
      let v = raw[k];
      if (k === "Name" || k === "Description") { p[k] = v == null ? "" : String(v); continue; }
      if (v === undefined || v === null || v === "" || Number.isNaN(Number(v))) { if (raw[k] !== undefined && raw[k] !== "") warns.push(k); p[k] = DEFAULTS[k]; continue; }
      v = Number(v);
      if (LIMITS[k]) { const [lo, hi] = LIMITS[k]; if (v < lo || v > hi) warns.push(k); v = Math.min(hi, Math.max(lo, v)); }
      p[k] = Math.round(v);
    }
    return { pet: p, warns };
  }
  function allPets() { return data.pets.concat(state.extraPets); }
  function raisedFor(id) {
    const seed = data.pets.find(p => p.id === id) ? seedRaised(id) : 0;
    return seed + state.ledger.filter(l => l.pet === id && l.status === "settled").reduce((a, l) => a + l.amount + l.match, 0);
  }
  function seedRaised(id) { let h = 0; for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return (h % 9) * 15; }
  const breedName = id => (data.breedMap[id] || ["", "Mixed"])[1];

  function avatar(p) {
    const hue = (p.Type == 1 ? 25 : 200) + (p.Color1 * 17) % 60;
    return `<div class="avatar" style="background:hsl(${hue} 45% 42%)" aria-hidden="true">${esc((p.Name || "?").trim().charAt(0).toUpperCase() || "?")}</div>`;
  }

  function renderBoard() {
    const t = $("#f-type").value, sort = $("#f-sort").value;
    let rows = allPets().filter(p => !t || String(p.Type) === t).map(p => {
      const pred = model.predict(p); const goal = goalFor(p, pred); const raised = raisedFor(p.id);
      return { p, pred, goal, raised };
    });
    if (sort === "risk") rows.sort((a, b) => b.pred.days - a.pred.days);
    if (sort === "days") rows.sort((a, b) => a.pred.days - b.pred.days);
    if (sort === "gap") rows.sort((a, b) => a.raised / a.goal.total - b.raised / b.goal.total);
    $("#board-count").textContent = rows.length + " pets";
    $("#board").innerHTML = rows.map(({ p, pred, goal, raised }) => {
      const pct = Math.min(100, 100 * raised / goal.total);
      const high = pred.pNotAdopted >= MATCH_RISK;
      return `<article class="card pet">
        <div class="head">${avatar(p)}<div><h4>${esc(p.Name || "Unnamed")}</h4>
          <div class="meta">${p.Type == 1 ? "Dog" : "Cat"} · ${esc(breedName(p.Breed1))} · ${p.Age} mo · ${esc(data.states[p.State] || "")}</div></div></div>
        <div>${high ? `<span class="badge risk">${Math.round(pred.pNotAdopted * 100)}% risk of 100+ days</span> <span class="badge match">gifts matched 1:1</span>` : `<span class="badge">${Math.round(pred.pNotAdopted * 100)}% risk of 100+ days</span>`}</div>
        <p class="desc">${esc(p.Description)}</p>
        <div class="nums"><span>Expected wait <b>${Math.round(pred.days)} days</b></span><span>${RM(raised)} / ${RM(goal.total)}</span></div>
        <div class="bar"><i style="width:${pct.toFixed(1)}%"></i></div>
        <div class="fine">${RM(goal.perDay)}/day × ${Math.round(pred.days)} d${goal.q > 1 ? " × " + goal.q + " pets" : ""}${goal.vet.length ? " + " + goal.vet.map(v => v[0]).join(", ") : ""}</div>
        <div class="btns">${[10, 25, 50].map(a => `<button class="ghost" data-give="${esc(p.id)}" data-amt="${a}">${RM(a)}</button>`).join("")}</div>
      </article>`;
    }).join("");
  }

  // ---------- checkout + safeguards ----------
  let pay = null;
  function openPay(id, amt) {
    const p = allPets().find(x => x.id === id); if (!p) return;
    const pred = model.predict(p);
    pay = { id, amt, opened: Date.now(), high: pred.pNotAdopted >= MATCH_RISK };
    $("#pay-title").textContent = "Sponsor " + (p.Name || "this pet") + "'s stay";
    $("#pay-sub").textContent = pay.high ? "High-risk pet: your gift is matched 1:1 while the pool lasts." : "Gifts above the goal go to the shelter's general care fund.";
    $("#amounts").innerHTML = [10, 25, 50, 100].map(a => `<button type="button" data-a="${a}" class="${a === amt ? "on" : ""}">${RM(a)}</button>`).join("");
    $("#pay-msg").textContent = ""; $("#pay-hp").value = "";
    $("#modal").hidden = false; $("#pay-ok").focus();
  }
  function checkout({ pet, amount, donor, honeypot, elapsedMs, now = Date.now(), high, session = "you" }) {
    const r = { t: new Date(now).toISOString(), pet, amount, donor: donor || "Anonymous", match: 0, status: "settled", reason: "" };
    state.recent = state.recent.filter(x => now - x.t < 60000);
    if (honeypot) { r.status = "blocked"; r.reason = "honeypot field filled"; }
    else if (elapsedMs < 1500) { r.status = "blocked"; r.reason = "form sent in " + elapsedMs + " ms"; }
    else if (state.recent.filter(x => x.session === session).length >= 3) { r.status = "blocked"; r.reason = "rate limit (3/min)"; }
    else if (state.recent.some(x => x.pet === pet && x.amount === amount && now - x.t < 30000)) { r.status = "held"; r.reason = "duplicate within 30 s"; }
    if (r.status === "settled") {
      const velocity = state.recent.filter(x => x.pet === pet).length;
      const day = r.t.slice(0, 10), key = r.donor + "|" + day;
      const used = state.matchByDonorDay[key] || 0;
      if (high && velocity < 8 && state.poolLeft > 0) {
        r.match = Math.min(amount, state.poolLeft, Math.max(0, MATCH_CAP_DAY - used));
        state.poolLeft -= r.match; state.matchByDonorDay[key] = used + r.match;
      } else if (high && velocity >= 8) r.reason = "match paused: velocity review";
    }
    state.recent.push({ t: now, pet, amount, session });
    state.ledger.unshift(r); store.set(state);
    return r;
  }

  function renderLedger() {
    const s = state.ledger.filter(l => l.status === "settled");
    $("#l-settled").textContent = RM(s.reduce((a, l) => a + l.amount, 0));
    $("#l-matched").textContent = RM(s.reduce((a, l) => a + l.match, 0));
    $("#l-blocked").textContent = state.ledger.length - s.length;
    const nm = id => (allPets().find(p => p.id === id) || {}).Name || id;
    $("#ledger").innerHTML = "<tr><th>Time</th><th>Pet</th><th>Amount</th><th>Match</th><th>Status</th></tr>" +
      state.ledger.slice(0, 60).map(l => `<tr><td>${esc(l.t.slice(11, 19))}</td><td>${esc(nm(l.pet))}</td><td>${RM(l.amount)}</td><td>${l.match ? RM(l.match) : "-"}</td><td class="st-${l.status}">${l.status}${l.reason ? " · " + esc(l.reason) : ""}</td></tr>`).join("");
    $("#pool-left").textContent = RM(state.poolLeft); $("#pool-total").textContent = RM(POOL_TOTAL);
  }

  // ---------- listing doctor ----------
  function formPet() {
    const raw = {}; for (const el of $$("#pet-form [name]")) raw[el.name] = el.value;
    return clean(raw);
  }
  function setForm(p) {
    fillBreeds(Number(p.Type));
    for (const el of $$("#pet-form [name]")) el.value = p[el.name] != null ? p[el.name] : DEFAULTS[el.name];
  }
  function fillBreeds(type) {
    const opts = data.breeds.filter(b => b[1] === type || b[0] === 307).map(b => `<option value="${b[0]}">${esc(b[2])}</option>`).join("");
    const b1 = $("[name=Breed1]"), b2 = $("[name=Breed2]"); const v1 = b1.value, v2 = b2.value;
    b1.innerHTML = opts; b2.innerHTML = `<option value="0">None</option>` + opts;
    b1.value = data.breedMap[v1] && (data.breedMap[v1][0] === type || v1 === "307") ? v1 : (type === 1 ? "307" : "266");
    b2.value = data.breedMap[v2] ? v2 : "0";
  }

  function suggestions(p, base) {
    const out = []; const add = (label, patch, note, evidence) => {
      const q = Object.assign({}, p, patch); const r = model.predict(q);
      const saved = base.days - r.days;
      if (saved >= 1 || evidence) out.push({ label, patch, saved: Math.max(0, saved), note, pred: r, evidence });
    };
    if (p.PhotoAmt === 0) add("Add photos (at least 1, ideally 5: face, full body, playing)", { PhotoAmt: 5 }, "", "Supported: the same rescuer's listings with a photo waited ~11 days less (95% CI ±8)");
    else if (p.PhotoAmt < 5) add(`Add ${5 - p.PhotoAmt} photo${5 - p.PhotoAmt > 1 ? "s" : ""} (aim for 5: face, full body, playing)`, { PhotoAmt: 5 });
    else if (p.PhotoAmt < 8) add(`Add ${8 - p.PhotoAmt} more photos`, { PhotoAmt: 8 });
    if (p.VideoAmt === 0) add("Add a short video", { VideoAmt: 1 });
    if (model.features(p, 0)[model.m.features.indexOf("name_missing")] === 1) add("Give the pet a name", { Name: "Buddy" }, "any real name");
    const words = p.Description.split(/\s+/).filter(Boolean).length;
    if (words < 60) add("Describe personality, health and the ideal home", { Description: p.Description + DESC_TEMPLATE }, "inserts a template to edit");
    const unsure = ["Vaccinated", "Dewormed", "Sterilized"].filter(k => p[k] === 3);
    if (unsure.length) add(`State ${unsure.map(k => k.toLowerCase()).join(", ")} status (only if done)`, Object.fromEntries(unsure.map(k => [k, 1])));
    if (p.Fee > 0) add(`Lower the fee to RM 0 and let sponsors cover it`, { Fee: 0 });
    if (p.Quantity > 1) add(`List the ${p.Quantity} pets separately, each with its own photos`, { Quantity: 1, PhotoAmt: Math.max(p.PhotoAmt, 3), Gender: p.Gender === 3 ? 1 : p.Gender });
    return out.sort((a, b) => b.saved - a.saved);
  }

  let current;
  function analyse() {
    const { pet, warns } = formPet();
    pet.id = "new-" + (pet.Name || "pet").toLowerCase().replace(/\W+/g, "-");
    const pred = model.predict(pet);
    const goal = goalFor(pet, pred);
    current = { pet, pred, goal };
    $("#form-warn").hidden = !warns.length;
    $("#form-warn").textContent = warns.length ? "Adjusted out-of-range values: " + warns.join(", ") : "";
    $("#r-days").textContent = Math.round(pred.days) + " days";
    $("#r-risk").textContent = Math.round(pred.pNotAdopted * 100) + "%";
    $("#r-cost").textContent = RM(goal.stay);
    $(".legend").innerHTML = ["same day", "1-7 d", "8-30 d", "31-90 d", "100+ d"].map((l, i) => `<span>${l} ${Math.round(pred.probs[i] * 100)}%</span>`).join("");
    $("#r-dist").innerHTML = pred.probs.map((p, i) => `<i style="width:${(p * 100).toFixed(1)}%;background:${CLASS_COLORS[i]}" title="${Math.round(p * 100)}%"></i>`).join("");
    const fx = suggestions(pet, pred); current.fixes = fx;
    state.events.push({ t: Date.now(), shown: fx.map(f => f.label) }); state.events = state.events.slice(-200);
    $("#r-fixes").innerHTML = fx.length ? fx.map((f, i) => `<li>${esc(f.label)} <span class="save">-${Math.round(f.saved)} days</span> <span class="muted">(~${RM(f.saved * goal.perDay * goal.q)} of care)</span>${f.note ? ` <small class="muted">${esc(f.note)}</small>` : ""}<button type="button" class="ghost" data-fix="${i}">Apply</button><br><span class="ev ${f.evidence ? "ok" : ""}">${esc(f.evidence || "Model estimate only: not confirmed when comparing the same rescuer's listings")}</span></li>`).join("")
      : `<li class="muted">No single change saves a full day. This listing is already in good shape.</li>`;
    $("#apply-all").hidden = fx.length < 2;
    const words = pred.text.contrib.filter(c => Math.abs(c[1]) > 0.004).sort((a, b) => a[1] - b[1]);
    $("#w-fast").innerHTML = words.filter(w => w[1] < 0).slice(0, 8).map(w => `<span class="chip f">${esc(w[0])}</span>`).join("") || `<span class="muted">-</span>`;
    $("#w-slow").innerHTML = words.filter(w => w[1] > 0).reverse().slice(0, 8).map(w => `<span class="chip s">${esc(w[0])}</span>`).join("") || `<span class="muted">-</span>`;
    $("#r-goal").textContent = RM(goal.total);
    $("#r-goal-break").textContent = `${RM(goal.perDay)}/day × ${Math.round(pred.days)} days${goal.q > 1 ? " × " + goal.q : ""}` + goal.vet.map(v => ` + ${v[0]} ${RM(v[1])}`).join("");
  }
  function applyPatch(patch) {
    const merged = Object.assign({}, formPet().pet, patch);
    setForm(merged); analyse();
  }

  // ---------- batch ----------
  function parseCSV(text) {
    const rows = []; let row = [], f = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
      else if (c === '"') q = true;
      else if (c === ",") { row.push(f); f = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); rows.push(row); row = []; f = ""; }
      else f += c;
    }
    if (f !== "" || row.length) { row.push(f); rows.push(row); }
    return rows.filter(r => r.length > 1 || (r[0] || "").trim() !== "");
  }
  let batchOut = [];
  function runBatch(text, label) {
    const t0 = performance.now();
    const rows = parseCSV(text);
    if (rows.length < 2) { $("#batch-msg").textContent = "No data rows found."; return; }
    const head = rows[0].map(h => h.trim());
    const known = Object.keys(DEFAULTS); const missing = known.filter(k => !head.includes(k));
    let badRows = 0;
    batchOut = rows.slice(1).slice(0, 5000).map((r, i) => {
      const raw = {}; head.forEach((h, j) => raw[h] = r[j]);
      const { pet, warns } = clean(raw); if (warns.length) badRows++;
      const pred = model.predict(pet); const fx = suggestions(pet, pred); const goal = goalFor(pet, pred);
      return { name: pet.Name || raw.PetID || "row " + (i + 1), type: pet.Type == 1 ? "Dog" : "Cat", age: pet.Age, days: pred.days, risk: pred.pNotAdopted,
        fix: fx[0] ? fx[0].label : "-", saved: fx[0] ? fx[0].saved : 0, goal: goal.total, warns: warns.join(" ") };
    }).sort((a, b) => b.risk - a.risk);
    const ms = performance.now() - t0;
    $("#batch-msg").textContent = `${label}: ${batchOut.length} listings scored in ${ms.toFixed(0)} ms in this browser.` +
      (missing.length ? ` Missing columns set to defaults: ${missing.join(", ")}.` : "") + (badRows ? ` ${badRows} rows had out-of-range values (clamped).` : "");
    $("#batch-table").innerHTML = "<tr><th>Pet</th><th>Species</th><th>Age</th><th>Exp. wait</th><th>100+ d risk</th><th>Top fix</th><th>Days saved</th><th>Goal</th></tr>" +
      batchOut.map(b => `<tr><td>${esc(b.name)}</td><td>${b.type}</td><td>${b.age}</td><td>${Math.round(b.days)} d</td><td>${Math.round(b.risk * 100)}%</td><td>${esc(b.fix)}</td><td>${b.saved ? Math.round(b.saved) : "-"}</td><td>${RM(b.goal)}</td></tr>`).join("");
    $("#dl").disabled = false;
  }
  function download(name, rows) {
    const csv = rows.map(r => r.map(v => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // ---------- about ----------
  function renderAbout(loadMs) {
    const m = model.m.metrics;
    const t0 = performance.now(); for (let i = 0; i < 200; i++) model.predict(data.pets[i % data.pets.length]);
    const per = (performance.now() - t0) / 200;
    $("#model-card").innerHTML = [
      ["Model", `Gradient-boosted trees (${model.m.trees.length}) + TF-IDF ridge on the description (${model.m.text.vocab.length} words)`],
      ["Training data", "14,993 PetFinder.my listings (public starter data)"],
      ["Validation", "5-fold GroupKFold by rescuer (no rescuer in train and test)"],
      ["Quadratic weighted kappa", m.qwk.toFixed(3) + " (mean-only baseline 0.000)"],
      ["AUC, not adopted in 100 days", m.auc_not_adopted_100d.toFixed(3)],
      ["Model download", "~220 kB JSON, loaded in " + loadMs.toFixed(0) + " ms"],
      ["Prediction time in this browser", per.toFixed(2) + " ms"],
    ].map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("");
    $("#cost").innerHTML = [
      ["Static hosting (GitHub Pages / Cloudflare Pages)", "$0"],
      ["Model inference (runs on the visitor's device)", "$0"],
      ["Bandwidth: ~0.35 MB × 5 visits × 1,000 users ≈ 1.8 GB", "$0 on free tier (≈$0.15 at $0.08/GB)"],
      ["Payment webhook + ledger (serverless free tier)", "$0 (≈$5/mo flat on paid tier)"],
      ["Total per 1,000 users", "<b>≈ $0 - $0.20</b>"],
      ["Expected gifts per 1,000 users (3% give × RM 30)", "<b>≈ RM 900 (~$200)</b> + matching"],
      ["Payment processor fee (not hosting)", "~3% of each gift, paid from the gift"],
    ].map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join("");
  }

  // ---------- wiring ----------
  function bind() {
    $$(".tabs button").forEach(b => b.addEventListener("click", () => {
      $$(".tabs button").forEach(x => x.classList.toggle("on", x === b));
      $$(".tab").forEach(t => t.classList.toggle("on", t.id === "tab-" + b.dataset.tab));
      if (b.dataset.tab === "ledger") renderLedger();
      if (b.dataset.tab === "board") renderBoard();
    }));
    $("#f-type").addEventListener("change", renderBoard); $("#f-sort").addEventListener("change", renderBoard);
    $("#board").addEventListener("click", e => { const b = e.target.closest("[data-give]"); if (b) openPay(b.dataset.give, Number(b.dataset.amt)); });
    $("#amounts").addEventListener("click", e => { const b = e.target.closest("[data-a]"); if (!b) return; pay.amt = Number(b.dataset.a); $$("#amounts button").forEach(x => x.classList.toggle("on", x === b)); });
    $("#pay-cancel").addEventListener("click", () => { $("#modal").hidden = true; });
    $("#modal").addEventListener("click", e => { if (e.target.id === "modal") $("#modal").hidden = true; });
    document.addEventListener("keydown", e => { if (e.key === "Escape") $("#modal").hidden = true; });
    $("#pay-ok").addEventListener("click", () => {
      const r = checkout({ pet: pay.id, amount: pay.amt, donor: $("#pay-name").value.trim(), honeypot: $("#pay-hp").value, elapsedMs: Date.now() - pay.opened, high: pay.high });
      if (r.status === "settled") {
        $("#pay-msg").innerHTML = `<b>Thank you!</b> ${RM(r.amount)} settled${r.match ? ` + ${RM(r.match)} matched` : ""}${r.reason ? " (" + esc(r.reason) + ")" : ""}.`;
        setTimeout(() => { $("#modal").hidden = true; renderBoard(); renderLedger(); }, 900);
      } else $("#pay-msg").textContent = "Not processed: " + r.reason + ".";
      renderLedger();
    });
    $("#example").addEventListener("change", e => { const p = data.pets.find(x => x.id === e.target.value); if (p) { setForm(p); analyse(); } });
    $("#blank").addEventListener("click", () => { setForm(DEFAULTS); $("#example").value = ""; analyse(); });
    $("[name=Type]").addEventListener("change", e => fillBreeds(Number(e.target.value)));
    let deb; $("#pet-form").addEventListener("input", () => { clearTimeout(deb); deb = setTimeout(analyse, 120); });
    $("#pet-form").addEventListener("change", analyse);
    $("#r-fixes").addEventListener("click", e => { const b = e.target.closest("[data-fix]"); if (!b) return; const f = current.fixes[Number(b.dataset.fix)]; state.events.push({ t: Date.now(), applied: f.label }); store.set(state); applyPatch(f.patch); });
    $("#apply-all").addEventListener("click", () => applyPatch(Object.assign({}, ...current.fixes.map(f => f.patch))));
    $("#publish").addEventListener("click", () => {
      const p = Object.assign({}, current.pet); let id = p.id, n = 1;
      while (allPets().some(x => x.id === id)) id = p.id + "-" + (++n);
      p.id = id; state.extraPets.push(p); store.set(state);
      $("#publish").textContent = "Added. See the sponsor board"; setTimeout(() => $("#publish").textContent = "Add to sponsor board", 2000);
    });
    $("#csv").addEventListener("change", e => { const f = e.target.files[0]; if (!f) return; if (f.size > 20e6) { $("#batch-msg").textContent = "File too large (max 20 MB)."; return; } f.text().then(t => runBatch(t, f.name)); });
    $("#sample").addEventListener("click", () => fetch("sample_listings.csv").then(r => r.text()).then(t => runBatch(t, "sample_listings.csv")));
    $("#dl").addEventListener("click", () => download("second-look-scores.csv", [["pet", "species", "age_months", "expected_days", "risk_100d", "top_fix", "days_saved", "goal_rm", "warnings"]]
      .concat(batchOut.map(b => [b.name, b.type, b.age, b.days.toFixed(1), b.risk.toFixed(3), b.fix, b.saved.toFixed(1), b.goal, b.warns]))));
    $("#ledger-csv").addEventListener("click", () => download("second-look-ledger.csv", [["time", "pet", "amount_rm", "match_rm", "status", "reason", "donor"]].concat(state.ledger.map(l => [l.t, l.pet, l.amount, l.match, l.status, l.reason, l.donor]))));
    $("#reset").addEventListener("click", () => { state = fresh(); store.set(state); renderLedger(); renderBoard(); $("#bot-msg").textContent = ""; });
    $("#bot").addEventListener("click", () => {
      const target = allPets().map(p => [p, model.predict(p)]).sort((a, b) => b[1].pNotAdopted - a[1].pNotAdopted)[0][0];
      const now = Date.now(); const tally = {};
      for (let i = 0; i < 25; i++) {
        const r = checkout({ pet: target.id, amount: 10, donor: "bot" + (i % 3), honeypot: i % 4 === 0 ? "http://spam" : "", elapsedMs: 200 + (i % 5) * 600, now: now + i * 150, high: true, session: "bot-session" });
        const k = r.status + (r.reason ? ": " + r.reason.replace(/\d+ ms/, "<1.5 s") : ""); tally[k] = (tally[k] || 0) + 1;
      }
      $("#bot-msg").innerHTML = "Burst of 25 against " + esc(target.Name) + ": " + Object.entries(tally).map(([k, v]) => `${v} × ${esc(k)}`).join("; ");
      renderLedger();
    });
    $$("#c-dog,#c-cat,#c-vax,#c-dew,#c-ster").forEach(el => el.addEventListener("input", () => { analyse(); renderBoard(); }));
  }

  async function init() {
    const t0 = performance.now();
    const [mj, pj] = await Promise.all([fetch("model.json").then(r => r.json()), fetch("pets.json").then(r => r.json())]);
    const loadMs = performance.now() - t0;
    model = new window.SecondLook.Model(mj); data = pj;
    data.breedMap = Object.fromEntries(data.breeds.map(b => [String(b[0]), [b[1], b[2]]]));
    state = Object.assign(fresh(), store.get() || {});
    $("[name=State]").innerHTML = Object.entries(data.states).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    $("[name=Color1]").innerHTML = Object.entries(data.colors).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    $("#example").innerHTML = `<option value="">Choose a listing...</option>` + data.pets.map(p => `<option value="${esc(p.id)}">${esc(p.Name)} (${p.Type == 1 ? "dog" : "cat"}, ${p.Age} mo)</option>`).join("");
    bind();
    const first = data.pets.slice().sort((a, b) => model.predict(b).days - model.predict(a).days)[3];
    setForm(first); $("#example").value = first.id; analyse();
    renderBoard(); renderLedger(); renderAbout(loadMs);
  }
  init().catch(err => { document.querySelector("main").insertAdjacentHTML("afterbegin", `<div class="warn">Could not load the model (${esc(err.message)}). Serve this folder over http, e.g. <code>python3 -m http.server</code>.</div>`); });
})();
