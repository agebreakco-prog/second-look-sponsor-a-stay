// Capture 1920x1080 frames of the LIVE demo with headless Chromium over CDP (node >= 22, no deps).
// node record_demo.js <chrome-binary> <url> <outdir>
const { spawn } = require("child_process");
const fs = require("fs"), path = require("path"), os = require("os");
const [CHROME, URL, OUT] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "slrec-"));
const PORT = 9333;
const proc = spawn(CHROME, ["--headless", "--no-sandbox", "--disable-gpu", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`, "--hide-scrollbars", "--window-size=1920,1080", "about:blank"], { stdio: "ignore" });

let ws, id = 0; const pending = new Map(); const errors = [];
function send(method, params = {}) {
  return new Promise((res, rej) => { const i = ++id; pending.set(i, { res, rej }); ws.send(JSON.stringify({ id: i, method, params })); });
}
async function evalJs(expr) {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error("eval failed: " + expr.slice(0, 80) + " " + JSON.stringify(r.exceptionDetails).slice(0, 300));
  return r.result.value;
}
let n = 0; const manifest = [];
async function shot(name) {
  const r = await send("Page.captureScreenshot", { format: "png" });
  const f = path.join(OUT, `${String(++n).padStart(2, "0")}_${name}.png`);
  fs.writeFileSync(f, Buffer.from(r.data, "base64")); manifest.push(path.basename(f)); console.log("shot", f);
}

(async () => {
  let target;
  for (let i = 0; i < 50; i++) {
    try { const l = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json(); target = l.find(t => t.type === "page"); if (target) break; } catch (e) { }
    await sleep(200);
  }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.addEventListener("open", r));
  ws.addEventListener("message", ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.rej(new Error(JSON.stringify(m.error))) : p.res(m.result); }
    if (m.method === "Runtime.exceptionThrown") errors.push("exception: " + JSON.stringify(m.params.exceptionDetails).slice(0, 400));
    if (m.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(m.params.type)) errors.push(m.params.type + ": " + JSON.stringify(m.params.args).slice(0, 300));
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") errors.push("log: " + m.params.entry.text + " " + (m.params.entry.url || ""));
  });
  await send("Runtime.enable"); await send("Log.enable"); await send("Page.enable");
  // 1280x720 CSS px at 1.5 scale = 1920x1080 output (page zoom 150%)
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1.5, mobile: false });
  await send("Page.navigate", { url: URL });
  await sleep(4000);
  const click = sel => evalJs(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) throw new Error('missing ${sel.replace(/'/g, "")}'); e.click(); return true})()`);
  const tab = t => click(`.tabs button[data-tab="${t}"]`);
  const top = () => evalJs("window.scrollTo(0,0)");
  const scrollTo = (sel, off = 90) => evalJs(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - ${off}); return true})()`);

  // S1/S2 board
  await shot("board");
  await evalJs(`(()=>{const s=document.querySelector('#f-sort'); s.value='gap'; s.dispatchEvent(new Event('change')); return 1})()`); await sleep(400);
  await shot("board_least_funded");
  await evalJs(`(()=>{const s=document.querySelector('#f-sort'); s.value='risk'; s.dispatchEvent(new Event('change')); return 1})()`); await sleep(400);
  await scrollTo("#board", 20); await sleep(300); await shot("board_cards");
  await top();
  // S3 donate RM 25 to the first (highest-risk) pet
  await click('#board [data-give][data-amt="25"]'); await sleep(500);
  await evalJs(`document.querySelector('#pay-name').value='Demo donor'; 1`);
  await shot("checkout");
  await sleep(1700);
  await click("#pay-ok"); await sleep(700);
  await shot("checkout_thanks");
  await evalJs(`document.querySelector('#modal').hidden=true; 1`); await sleep(400);
  await shot("board_after_gift");
  // S4 listing doctor, fresh input
  await tab("doctor"); await sleep(300); await click("#blank"); await sleep(300);
  await evalJs(`(()=>{const f=document.querySelector('#pet-form'); const set=(n,v)=>{const e=f.querySelector('[name='+n+']'); e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));};
    set('Type','2'); set('Breed1','266'); set('Name','Kopi'); set('Age','14'); set('PhotoAmt','0'); set('Fee','80'); set('Vaccinated','3'); set('Dewormed','3'); set('Sterilized','3');
    set('Description','Kopi is a calm adult cat. Looking for a home.'); return 1})()`);
  await sleep(800); await top(); await shot("doctor_new_cat");
  await scrollTo("#r-fixes", 200); await sleep(300); await shot("doctor_fixes");
  await click('#r-fixes [data-fix="0"]'); await sleep(800); await scrollTo("#r-days", 200); await sleep(300); await shot("doctor_photo_fix");
  await evalJs(`(()=>{const b=document.querySelector('#apply-all'); if(b && !b.hidden) b.click(); else { const f=document.querySelector('#r-fixes [data-fix="0"]'); if(f) f.click(); } return 1})()`); await sleep(800); await shot("doctor_apply_all");
  await click("#publish"); await sleep(800); await shot("doctor_published");
  // S5 batch
  await tab("batch"); await top(); await sleep(300); await click("#sample"); await sleep(1500); await shot("batch");
  // S6 safeguards
  await tab("ledger"); await top(); await sleep(300); await click("#bot"); await sleep(1500); await shot("bot_burst");
  await scrollTo("#ledger", 200); await sleep(300); await shot("ledger");
  // S7 about
  await tab("about"); await top(); await sleep(500); await shot("about");
  await scrollTo("#cost", 120); await sleep(300); await shot("costs");
  const texts = await evalJs(`({days: document.querySelector('#r-days')?.textContent, batch: document.querySelector('#batch-msg')?.textContent, bot: document.querySelector('#bot-msg')?.textContent})`);
  fs.writeFileSync(path.join(OUT, "manifest.json"), JSON.stringify({ shots: manifest, errors, texts }, null, 1));
  console.log("errors:", errors.length ? errors : "none"); console.log(texts);
  ws.close(); proc.kill();
})().catch(e => { console.error(e); try { fs.writeFileSync(path.join(OUT, "manifest.json"), JSON.stringify({ shots: manifest, errors, fatal: String(e) }, null, 1)); } catch (x) { } proc.kill(); process.exit(1); });
