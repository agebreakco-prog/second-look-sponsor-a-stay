// node test_parity.js -> compares JS scorer to Python predictions (parity_fixtures.json)
const fs = require("fs"), path = require("path");
const { Model } = require("./demo/model.js");
const m = new Model(JSON.parse(fs.readFileSync(path.join(__dirname, "demo/model.json"))));
const fx = JSON.parse(fs.readFileSync(path.join(__dirname, "parity_fixtures.json")));
let maxT = 0, maxS = 0;
for (const f of fx) {
  const p = m.predict(f.row);
  maxT = Math.max(maxT, Math.abs(p.text.score - f.text_score));
  maxS = Math.max(maxS, Math.abs(p.score - f.score));
}
const t0 = Date.now(); for (let i = 0; i < 1000; i++) m.predict(fx[i % fx.length].row);
console.log(JSON.stringify({ n: fx.length, max_abs_diff_text: +maxT.toFixed(5), max_abs_diff_score: +maxS.toFixed(5), ms_per_prediction: (Date.now() - t0) / 1000 }));
process.exit(maxS < 0.01 ? 0 : 1);
