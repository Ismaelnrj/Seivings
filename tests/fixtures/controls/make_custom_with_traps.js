// Regenerate: node tests/fixtures/controls/make_custom_with_traps.js (needs Playwright)
const { chromium } = require('playwright');
const check = (c) => `<svg width="70%" height="70%" viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7" stroke="${c}" stroke-width="2.2" fill="none"/></svg>`;
const html = (s) => `<html><head><style>
body{margin:0;font-family:${s.font};background:${s.bg};color:${s.fg};font-size:${s.size}px}
.row{display:flex;align-items:center;gap:${s.size * 0.6}px;margin:${s.size * 0.65}px 0}
.cb{width:${s.box}px;height:${s.box}px;border:1.5px solid ${s.line};border-radius:${s.radius}px;box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;background:${s.bg}}
.cb.on{background:${s.accent};border-color:${s.accent}}
.rd{width:${s.box}px;height:${s.box}px;border:1.5px solid ${s.line};border-radius:50%;box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center}
.rd.on{border:${Math.max(4, s.box / 4)}px solid ${s.accent}}
.icon{width:${s.box}px;height:${s.box}px;display:inline-flex;align-items:center;justify-content:center}
</style></head><body><div style="padding:18px">
<div class="row"><span class="cb on">${check('#fff')}</span><span>Enable two factor authentication</span></div>
<div class="row"><span class="cb"></span><span>Allow public profile</span></div>
<div class="row"><span class="rd on"></span><span>Monthly billing</span></div>
<div class="row"><span class="rd"></span><span>Yearly billing</span></div>
<div class="row"><span class="icon"><svg viewBox="0 0 16 16" width="100%" height="100%"><circle cx="8" cy="8" r="6.5" stroke="${s.fg}" stroke-width="1.5" fill="none"/><circle cx="8" cy="8" r="1.6" fill="${s.fg}"/></svg></span><span>Open issues</span></div>
<div class="row"><span class="icon"><svg viewBox="0 0 16 16" width="100%" height="100%"><rect x="1.5" y="1.5" width="13" height="13" rx="2" stroke="${s.fg}" stroke-width="1.5" fill="none"/><path d="M8 1.5v13M1.5 8h13" stroke="${s.fg}" stroke-width="1.5"/></svg></span><span>Project board</span></div>
<div class="row"><span style="width:${s.box * 1.6}px;height:${s.box * 1.6}px;border-radius:50%;background:${s.accent};color:#fff;display:inline-flex;align-items:center;justify-content:center;font-weight:700">A</span><span>Ana Torres</span></div>
<div class="row"><span>•</span><span>Plain bullet point</span></div>
</div></body></html>`;
const styles = [
  {name: "primer_light_2x", font: "-apple-system, Segoe UI, sans-serif", bg: "#ffffff", fg: "#1f2328", line: "#8c959f", accent: "#0969da", size: 14, box: 16, radius: 3, dpr: 2},
  {name: "material_dark_1x", font: "Roboto, Arial, sans-serif", bg: "#141218", fg: "#e6e0e9", line: "#cac4d0", accent: "#d0bcff", size: 16, box: 18, radius: 2, dpr: 1},
  {name: "bootstrap_gray_1x", font: "Helvetica, Arial, sans-serif", bg: "#f6f8fa", fg: "#212529", line: "#adb5bd", accent: "#0d6efd", size: 16, box: 16, radius: 4, dpr: 1},
  {name: "slate_dark_3x", font: "Inter, system-ui, sans-serif", bg: "#0f172a", fg: "#e2e8f0", line: "#64748b", accent: "#22c55e", size: 15, box: 18, radius: 5, dpr: 3},
];
(async () => {
  const b = await chromium.launch();
  for (const s of styles) {
    const p = await b.newPage({ viewport: { width: s.dpr === 3 ? 380 : 520, height: 460 }, deviceScaleFactor: s.dpr });
    await p.setContent(html(s));
    await p.screenshot({ path: require('path').join(__dirname, `${s.name}.png`) });
    await p.close();
  }
  await b.close();
})();
