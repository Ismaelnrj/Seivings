// Regenerate: node tests/fixtures/controls/make_tiny_with_traps.js (needs Playwright)
const { chromium } = require('playwright');
const html = (s) => `<html style="color-scheme:${s.dark ? 'dark' : 'light'}"><head><style>
body{margin:0;font-family:${s.font};background:${s.bg};color:${s.fg};font-size:${s.size}px;accent-color:${s.accent}}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:${s.size * 0.6}px 28px;max-width:470px}
.cb{appearance:none;width:${s.box}px;height:${s.box}px;border:2px solid ${s.line};border-radius:${s.radius}px;margin:0 8px 0 0;vertical-align:middle;display:inline-grid;place-content:center}
.cb:checked{background:${s.accent};border-color:${s.accent}}
.cb:checked::before{content:"";width:${s.box * 0.55}px;height:${s.box * 0.3}px;border-left:2px solid #fff;border-bottom:2px solid #fff;transform:rotate(-45deg) translate(1px,-1px)}
label{display:flex;align-items:center}
</style></head><body><div style="padding:18px">
<div style="font-weight:600;margin-bottom:8px">Toppings</div>
<div class="grid">
<label><input class="cb" type="checkbox" checked>Cheese</label><label><input class="cb" type="checkbox">Olives</label>
<label><input class="cb" type="checkbox">Peppers</label><label><input class="cb" type="checkbox" checked>Basil</label>
</div>
<div style="margin-top:14px">★ Starred repositories</div>
<div style="margin-top:8px"><span style="color:#22c55e">●</span> Server online</div>
<div style="margin-top:8px"><span style="display:inline-block;width:${s.size}px;height:${s.size}px;border-radius:50%;border:2px solid ${s.fg};vertical-align:middle"></span> Draft status</div>
<div style="margin-top:14px">Size: <label style="display:inline-flex"><input type="radio" name="s" checked> S</label> <label style="display:inline-flex"><input type="radio" name="s"> M</label> <label style="display:inline-flex"><input type="radio" name="s"> L</label></div>
</div></body></html>`;
const styles = [
  {name: "tiny_windows_11px", dark: false, font: "Segoe UI, Tahoma, sans-serif", bg: "#f0f0f0", fg: "#000", line: "#333", accent: "#0067c0", size: 12, box: 13, radius: 2, dpr: 1},
  {name: "tailwind_dark_2x", dark: true, font: "Inter, system-ui, sans-serif", bg: "#111827", fg: "#f3f4f6", line: "#6b7280", accent: "#6366f1", size: 15, box: 16, radius: 4, dpr: 2},
  {name: "large_purple_light", dark: false, font: "Trebuchet MS, sans-serif", bg: "#ffffff", fg: "#1e1b4b", line: "#a5b4fc", accent: "#7e22ce", size: 18, box: 20, radius: 5, dpr: 1},
];
(async () => {
  const b = await chromium.launch();
  for (const s of styles) {
    const p = await b.newPage({ viewport: { width: 520, height: 330 }, deviceScaleFactor: s.dpr });
    await p.setContent(html(s));
    await p.screenshot({ path: require('path').join(__dirname, `${s.name}.png`) });
    await p.close();
  }
  await b.close();
})();
