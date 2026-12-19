// Second Look - in-browser scorer. Mirrors train_export.py feature code exactly.
// Works in the browser (window.SecondLook) and in Node (module.exports) for parity tests.
(function (root) {
  "use strict";
  const NUM = ["Type", "Age", "Breed1", "Breed2", "Gender", "Color1", "Color2", "Color3",
    "MaturitySize", "FurLength", "Vaccinated", "Dewormed", "Sterilized", "Health",
    "Quantity", "Fee", "State", "VideoAmt", "PhotoAmt"];
  const TOKEN_RE = /[\p{L}\p{N}_]{2,}/gu;          // == sklearn (?u)\b\w\w+\b
  const NAME_BAD_RE = /no name|unknown|^[^\p{L}\p{N}_]*$/iu;

  function Model(json) {
    this.m = json;
    this.vocab = new Map(json.text.vocab.map((w, i) => [w, i]));
  }

  Model.prototype.textScore = function (desc) {
    const t = this.m.text;
    const counts = new Map();
    const toks = (desc || "").toLowerCase().match(TOKEN_RE) || [];
    for (const w of toks) {
      const i = this.vocab.get(w);
      if (i !== undefined) counts.set(i, (counts.get(i) || 0) + 1);
    }
    let norm = 0; const vals = [];
    for (const [i, c] of counts) { const v = (1 + Math.log(c)) * t.idf[i]; vals.push([i, v]); norm += v * v; }
    norm = Math.sqrt(norm) || 1;
    let s = t.intercept; const contrib = [];
    for (const [i, v] of vals) { const c = (v / norm) * t.coef[i]; s += c; contrib.push([t.vocab[i], c]); }
    return { score: s, contrib };
  };

  // pet: object with the NUM fields + Name + Description + rescuer_count
  Model.prototype.features = function (pet, textScore) {
    const L = this.m.lookups, f = {};
    for (const c of NUM) f[c] = Number(pet[c]);
    const desc = pet.Description == null ? "" : String(pet.Description);
    const name = pet.Name == null ? "" : String(pet.Name);
    f.desc_len = [...desc].length;
    f.desc_words = desc.split(/\s+/).filter(Boolean).length;
    f.name_missing = (name.trim() === "" || NAME_BAD_RE.test(name)) ? 1 : 0;
    f.pure_breed = (f.Breed1 !== 307 && f.Breed2 === 0) ? 1 : 0;
    f.fee_per_pet = f.Fee / f.Quantity;
    f.photo_per_pet = f.PhotoAmt / f.Quantity;
    f.rescuer_count = Number(pet.rescuer_count == null ? 1 : pet.rescuer_count);
    f.breed1_freq = L.breed_freq[String(f.Breed1)] || 0;
    f.state_freq = L.state_freq[String(f.State)] || 0;
    const care = [f.Vaccinated, f.Dewormed, f.Sterilized];
    f.care_known = care.filter(v => v === 1).length;
    f.care_unsure = care.filter(v => v === 3).length;
    f.n_excl = (desc.match(/!/g) || []).length;
    f.upper_ratio = (desc.match(/[A-Z]/g) || []).length / (f.desc_len + 1);
    f.text_score = textScore;
    return this.m.features.map(k => f[k]);
  };

  Model.prototype.rawScore = function (x) {
    let s = this.m.base;
    for (const t of this.m.trees) {
      let n = 0;
      while (!t.leaf[n]) {
        const v = x[t.f[n]];
        n = (Number.isNaN(v) ? t.m[n] : v <= t.t[n]) ? t.l[n] : t.r[n];
      }
      s += t.v[n];
    }
    return s;
  };

  Model.prototype.predict = function (pet) {
    const ts = this.textScore(pet.Description);
    const x = this.features(pet, ts.score);
    const score = this.rawScore(x);
    const c = this.m.calib;
    let b = 0; while (b < c.edges.length && score >= c.edges[b]) b++;
    const probs = c.probs[b];
    const days = probs.reduce((a, p, i) => a + p * this.m.class_days[i], 0);
    return { score, probs, days, pNotAdopted: probs[4], pWithinMonth: probs[0] + probs[1] + probs[2], text: ts };
  };

  const api = { Model, NUM };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.SecondLook = api;
})(typeof window !== "undefined" ? window : globalThis);
