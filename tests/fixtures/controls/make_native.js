// Regenerate: node tests/fixtures/controls/make_native.js (needs Playwright)
const { chromium } = require('playwright');
const page = (dark) => `<html style="color-scheme:${dark ? 'dark' : 'light'}"><body style="margin:0;font-family:system-ui,sans-serif;background:${dark ? '#0d1117' : '#fff'};color:${dark ? '#e6edf3' : '#1f2328'};font-size:15px">
<style>.sw{display:inline-block;width:36px;height:20px;border-radius:10px;position:relative;vertical-align:middle;margin-left:12px}
.sw::after{content:"";position:absolute;top:2px;width:16px;height:16px;border-radius:50%;background:#fff}
.on{background:#2da44e}.on::after{right:2px}.off{background:${dark ? '#484f58' : '#d0d7de'}}.off::after{left:2px}
label{display:block;margin:10px 0}</style>
<div style="padding:24px;max-width:520px">
<h3 style="margin:0 0 8px">Account preferences</h3>
<label><input type="checkbox" checked> Remember me on this device</label>
<label><input type="checkbox"> Subscribe to the newsletter</label>
<label><input type="checkbox" checked> I accept the terms of service</label>
<div style="margin-top:14px;font-weight:600">Plan</div>
<label><input type="radio" name="p"> Free</label>
<label><input type="radio" name="p" checked> Pro</label>
<label><input type="radio" name="p"> Team</label>
<div style="margin-top:14px;font-weight:600">Display</div>
<div style="margin:10px 0">Dark mode <span class="sw on"></span></div>
<div style="margin:10px 0">Desktop notifications <span class="sw off"></span></div>
</div></body></html>`;
(async () => {
  const b = await chromium.launch();
  for (const dark of [false, true]) for (const dpr of [1, 2]) {
    const p = await b.newPage({ viewport: { width: 640, height: 520 }, deviceScaleFactor: dpr });
    await p.setContent(page(dark));
    await p.screenshot({ path: require('path').join(__dirname, `native_${dark ? 'dark' : 'light'}_${dpr}x.png`) });
    await p.close();
  }
  await b.close();
})();
